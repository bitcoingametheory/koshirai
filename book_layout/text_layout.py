"""Locate the source text and determine its layout and reading order."""

from book_layout.runtime import edition_id
import math
import re
from collections import Counter, defaultdict
from book_layout.runtime import file_hash
from pathlib import Path

FOLIO_MARGIN_RULE = 'Meibutsuchō folio margin geometry'
FOLIO_MARGIN_STAGE = 'work paired folio geometry candidate v1'


def figure_mark_hypotheses(work,spans,text):
    """Freeze at most two readings of small isolated OCR marks in this edition."""
    if work!=edition_id('FOLIO_CATALOGUE'):return []
    result=[]
    for span in spans:
        rect=span.get('rect');offsets=span.get('offsets')
        if not rect or not offsets or len(rect)!=4 or len(offsets)!=2:continue
        l,t,r,b=rect;literal=text[slice(*offsets)]
        if (not (0<=l<r<=10000 and 0<=t<b<=10000) or r-l>150 or b-t>160 or
                not re.fullmatch(r'[A-Za-z.·・]',literal)):continue
        result.append(dict(id=span['id'],rect=list(rect),offsets=list(offsets),
                           readings=[dict(kind='selected glyph',literal=literal),dict(kind='non-text mark',literal=literal)]))
    return result if len(result)<=8 else []


def figure_confirmed_marks(hypotheses,votes,owners):
    """Require two independent structured observations at the frozen coordinates."""
    from book_layout.runtime import box_iou
    if set(votes)!={'sol','terra'} or set(owners)!={'sol','terra'}:return {}
    confirmed={}
    for h in hypotheses:
        sid=h['id'];found=[];marks=[]
        for role in ('sol','terra'):
            rows=[r for r in votes[role] if r.get('id')==sid]
            if len(rows)!=1 or owners[role].get(sid)!=():break
            row=rows[0];box=row.get('rect')
            if (row.get('kind') not in ('non-text mark','selected glyph') or row.get('certain') is not True or not box or
                    len(box)!=4 or not all(type(v) is int for v in box) or
                    not (0<=box[0]<box[2]<=10000 and 0<=box[1]<box[3]<=10000) or
                    box_iou(h['rect'],box)<.30):break
            found.append(box)
            if row['kind']=='non-text mark':marks.append(role)
        if len(found)==2 and marks and box_iou(*found)>=.30:confirmed[sid]=marks
    return confirmed


def figure_mark_role_order(layout,given,folios,misplaced,floating):
    """Float only this reader's independently confirmed marks, preserving every ID."""
    import copy
    order=layout.get('primary_order',[])
    if sorted(given)!=sorted(order) or set(misplaced)-set(floating):return False
    reduced=copy.deepcopy(layout)
    reduced['primary_order']=[k for k in order if k not in floating]
    reduced['bands']=[dict(b,order=[k for k in b['order'] if k not in floating]) for b in reduced.get('bands',[])]
    return figure_text_order_matches(reduced,[k for k in given if k not in floating],folios)


def _selected_line_positions(payload, text, frame_size):
    """Locate exact selected OCR offsets on their original, including repeated ordered lines."""
    size=[payload.get('image_width'),payload.get('image_height')]
    basis=(payload.get('engine') or {}).get('coordinate_basis')
    normalized=basis=='Vision normalized image coordinates; bottom-left origin'
    measured=all(type(v) is int and v>0 for v in size)
    if (payload.get('text')!=text or not measured and not normalized or
            measured and abs(size[0]*frame_size[1]/size[1]-frame_size[0])>max(2,frame_size[0]*0.002)):
        return {}
    lines=payload.get('lines') or []
    records=[]
    for line in lines:
        if not isinstance(line,dict):continue
        value=line.get('text') or line.get('t') or line.get('contenttext')
        candidates=line.get('candidates')
        if not value and normalized and isinstance(candidates,list) and candidates and isinstance(candidates[0],dict):
            value=candidates[0].get('text')
        records.append((line,value))
    records=[(line,value) for line,value in records if isinstance(value,str) and value]
    ordered=records and '\n'.join(value for _,value in records)==text
    positions=defaultdict(set)
    start=0
    for line,value in records:
        offset=start if ordered else text.find(value)
        start+=len(value)+1
        if offset<0 or (not ordered and text.find(value,offset+1)>=0):
            continue
        box=_ndl_line_box(line,size if measured else None,coordinate_basis=basis)
        if box:
            rect=tuple(round(10000*v) for v in box)
            if rect[0]<rect[2] and rect[1]<rect[3]:
                positions[(offset,offset+len(value))].add(rect)
    return positions


def figure_painted_pdf_lines(db,target,layout):
    """Recover painted line coordinates from the selected digital PDF, including its folios."""
    import pymupdf
    from ndl.compare_document_ocr import _figure_audit_receipt
    screen=_figure_audit_receipt(db,layout['meta']['source_screen'])
    path=Path(screen['meta']['path'])
    if screen['source']!=target['source'] or file_hash(path)!=target['source']:
        raise ValueError('Painted line source differs from the selected original')
    with pymupdf.open(path) as document:
        page=document[target['physical_page']-1]
        if page.rotation or page.cropbox!=page.mediabox or not _visible_painted_page(page):return []
        w,h=page.rect.width,page.rect.height
        return [(text,[round(10000*v/d) for v,d in zip(line['bbox'],(w,h,w,h))])
                for block in page.get_text('dict',flags=0)['blocks'] for line in block.get('lines',[])
                if (text:=''.join(span['text'] for span in line['spans'])).strip()]


def figure_text_order_matches(layout, given, folios=None):
    """Compare all printed IDs while allowing a verified folio to attach anywhere on its own leaf."""
    from book_layout.runtime import box_iou
    expected=layout.get('primary_order',[]);aliases=layout.get('duplicate_occurrences',{})
    if sorted(given)!=sorted(expected):return False
    def physical(order):return list(dict.fromkeys(aliases.get(k,k) for k in order))
    if 'folio_attachments' not in layout:return physical(given)==physical(expected)
    if folios is None:return False
    attachments=layout['folio_attachments'];observed={g['id']:g for g in folios}
    if observed.keys()!=attachments.keys() or len(observed)!=len(folios):return False
    for key,known in attachments.items():
        v=observed[key];box=v.get('rect');leaf=known['leaf']
        if (v.get('leaf')!=leaf or not box or not (0<=box[0]<box[2]<=10000 and 0<=box[1]<box[3]<=10000)
                or (box[2]>5000 if leaf=='left' else box[0]<5000) or box_iou(known['rect'],box)<.30):return False
    leaves={k:band['leaf'] for band in layout['bands'] for k in band['order']}
    if leaves.keys()!=set(expected):return False
    serial=[leaves[k]=='left' for k in given]
    if serial!=sorted(serial):return False
    excluded={aliases.get(k,k) for k in attachments}
    return [k for k in physical(given) if k not in excluded]==[k for k in physical(expected) if k not in excluded]


def figure_folio_geometry(spans,text,known,geometry):
    """Propose one short marginal occurrence on a missing leaf, retaining its OCR."""
    if (not isinstance(geometry,dict) or set(geometry)!={'left','right'} or any(
            not isinstance(limits,(list,tuple)) or len(limits)!=4 or any(
                not isinstance(pair,(tuple,list)) or len(pair)!=2 or any(type(v) is not int for v in pair)
                or not 0<=pair[0]<pair[1]<=10000 for pair in limits) for limits in geometry.values())):
        raise ValueError('Folio geometry needs bounded center, top, width and height for both leaves')
    result=dict(known)
    for leaf,limits in geometry.items():
        if any(folio['leaf']==leaf for folio in known.values()):
            continue
        candidates=[]
        for row in spans:
            rect=row.get('rect')
            if not rect or row['id'] in known:
                continue
            l,t,r,b=rect;center=(l+r)/2
            if not (0<=l<r<=10000 and 0<=t<b<=10000 and (r<=5000 if leaf=='left' else l>=5000)):
                continue
            value=''.join(text[slice(*row['offsets'])].split())
            if (2<=len(value)<=5 and re.search(r'[〇○零一二三四五六七八九十百0-9]',value)
                    and all(lo<=v<=hi for (lo,hi),v in zip(limits,(center,t,r-l,b-t)))):
                candidates.append((row['id'],rect))
        if len(candidates)==1:
            sid,rect=candidates[0];result[sid]=dict(leaf=leaf,rect=rect)
    return result


def _bilingual_index_columns(spans,text):
    """Recognize aligned columns of romanized headings, Japanese spellings and printed references."""
    columns=defaultdict(list)
    for span in spans:
        box=span.get('rect')
        if not box:return []
        x,y,r,b=box
        if not 0<=x<r<=10000 or not 0<=y<b<=10000 or r-x<1.35*(b-y):return []
        columns[x].append(span)
    if not 1<=len(columns)<=4:return []
    bands=[];end=0
    for x,rows in sorted(columns.items()):
        rows.sort(key=lambda s:s['rect'][1])
        boxes=[row['rect'] for row in rows]
        if len(rows)<3 or x<end or any(a[3]-b[1]>.10*min(a[3]-a[1],b[3]-b[1]) for a,b in zip(boxes,boxes[1:])):return []
        labels=[text[slice(*s['offsets'])].strip() for s in rows]
        if sum(bool(re.match(r'[A-Za-zÀ-žḀ-ỿ][^()（）]*[(（][^()（）]*[一-鿿ぁ-ヿ][^()（）]*[)）].*\d',s)) for s in labels)<.8*len(rows):
            return []
        end=max(s['rect'][2] for s in rows)
        bands.append(dict(leaf='whole',direction='horizontal-ltr',rect=[x,rows[0]['rect'][1],end,rows[-1]['rect'][3]],
                          order=[s['id'] for s in rows]))
    return bands


def figure_text_layout(spans, supplemental, text, *, spread=False, selected_available=True, leaf_folios=False, vertical_rtl=False,
                       folio_geometry=None, native_pdf_index=False):
    """Forecast physical order from positioned lines while preserving selected OCR occurrence order."""
    import unicodedata
    from book_layout.runtime import box_iou

    def orientation(box):
        w,h=box[2]-box[0],box[3]-box[1]
        return 'vertical' if h>=1.35*w else 'horizontal' if w>=1.35*h else 'unknown'

    def has_position(row):
        box=row.get('rect')
        return box and 0<=box[0]<box[2]<=10000 and 0<=box[1]<box[3]<=10000

    def literal(row):
        return row['literal'] if 'literal' in row else text[slice(*row['offsets'])]

    def aligned(rows, axis):
        groups=[]
        for row in rows:
            start,end=row['rect'][axis::2]
            for group in groups:
                a,b=group[0]['rect'][axis::2]
                ref=group[0]['rect'];box=row['rect']
                stacked=spread and axis==0 and (box[1]>=ref[3] or ref[1]>=box[3])
                if leaf_folios and axis==0:
                    broad,narrow=sorted((ref,box),key=lambda b:b[2]-b[0],reverse=True)
                    width=narrow[2]-narrow[0]
                    # A broad OCR observation can bleed into the next, shorter printed column.
                    if (broad[2]-broad[0]>=2*width and broad[3]-broad[1]>=2*(narrow[3]-narrow[1])
                            and narrow[0]<broad[0]<narrow[2] and broad[2]-narrow[2]>=max(165,1.40*width)
                            and abs(broad[1]-narrow[1])<=100):continue
                if min(end,b)-max(start,a)>=(.40 if stacked else .65)*min(end-start,b-a):
                    group.append(row)
                    break
            else:
                groups.append([row])
        return [row for group in groups for row in sorted(group,key=lambda s:s['rect'][1-axis])]

    def ordered(rows):
        placed=[s for s in rows if has_position(s)]
        unplaced=[s['id'] for s in rows if not has_position(s)]
        leaves=defaultdict(list);holds=set()
        for s in placed:
            x,_,r,_=s['rect']
            if spread and x<5000<r:
                holds.add(s['id']);continue
            leaves['right' if spread and x>=5000 else 'left' if spread else 'whole'].append(s)
        result=[];body=Counter();directions=set();duplicates={}
        for leaf in ('right','left','whole'):
            banks=[]
            for s in sorted(leaves[leaf],key=lambda s:(s['rect'][1],s['rect'][0])):
                if banks and s['rect'][1]<=banks[-1][0]:
                    end,group=banks[-1];group.append(s);banks[-1]=(max(end,s['rect'][3]),group)
                else:banks.append((s['rect'][3],[s]))
            for _,group in banks:
                kinds={orientation(s['rect']) for s in group}-{'unknown'}
                letters=[c for s in group for c in literal(s) if c.isalpha()]
                for s in group:
                    count=sum(c.isalpha() for c in literal(s))
                    if count>=3:body[orientation(s['rect'])]+=count
                heading='unknown'
                if kinds=={'vertical'} and (spread or vertical_rtl or letters and 2*sum(unicodedata.name(c,'').startswith(
                        ('CJK','HIRAGANA','KATAKANA')) for c in letters)>=len(letters)):
                    heading='vertical-rtl'
                    group=aligned(sorted(group,key=lambda s:-sum(s['rect'][::2])),0)
                elif kinds=={'horizontal'}:
                    ltr=letters and all(unicodedata.bidirectional(c)=='L' and 'LATIN' in unicodedata.name(c,'') for c in letters)
                    heading='horizontal-ltr' if ltr else 'horizontal-unknown'
                    group.sort(key=lambda s:(s['rect'][1],s['rect'][0]))
                    if ltr:
                        group=aligned(group,1)
                if heading in ('horizontal-ltr','vertical-rtl'):directions.add(heading)
                if heading in ('unknown','horizontal-unknown') and len(group)>1:
                    holds.update(s['id'] for s in group)
                for i,s in enumerate(group):
                    for other in group[i+1:]:
                        overlap=box_iou(s['rect'],other['rect'])
                        if overlap>=.95 and ''.join(literal(s).split())==''.join(literal(other).split()):
                            duplicates[other['id']]=duplicates.get(s['id'],s['id'])
                        elif overlap>=.55:
                            holds.update((s['id'],other['id']))
                rect=[min(s['rect'][0] for s in group),min(s['rect'][1] for s in group),
                      max(s['rect'][2] for s in group),max(s['rect'][3] for s in group)]
                result.append(dict(leaf=leaf,direction=heading,rect=rect,order=[s['id'] for s in group if s['id'] not in holds]))
        vertical,horizontal=body['vertical'],body['horizontal']
        if vertical and horizontal and 5*min(vertical,horizontal)>=vertical+horizontal:direction='mixed'
        elif vertical>horizontal:direction='vertical-rtl' if 'vertical-rtl' in directions else 'unknown'
        elif horizontal>vertical:direction='horizontal-ltr' if 'horizontal-ltr' in directions else 'unknown'
        else:direction=next(iter(directions)) if len(directions)==1 else 'unknown' if rows else 'blank'
        return result,len(placed),unplaced,[s['id'] for s in rows if s['id'] in holds],direction,duplicates

    bands=_bilingual_index_columns(spans,text) if native_pdf_index and not spread and not supplemental else []
    if bands:
        positioned,unpositioned,holds,direction,duplicates=len(spans),[],[],'horizontal-ltr',{}
    else:
        bands,positioned,unpositioned,holds,direction,duplicates=ordered(spans)
    other,supplementary_positioned,supplementary_unpositioned,supplementary_holds,_,_=ordered(supplemental)
    folios={}
    if leaf_folios:
        def marginal_number(s):
            if not has_position(s):return None
            l,t,r,b=s['rect'];x=(l+r)/2
            if (r-l<=175 and 140<=b-t<=650 and 6375<=t<=7600 and
                    (1600<=x<=2225 or 7900<=x<=8775) and
                    re.fullmatch(r'[〇○零一二三四五六七八九十百0123456789]{1,4}', ''.join(literal(s).split()))):
                return dict(leaf='right' if x>=5000 else 'left',rect=s['rect'])
        folios={s['id']:position for s in spans if (position:=marginal_number(s))}
        if folio_geometry is not None:
            folios=figure_folio_geometry(spans,text,folios,folio_geometry)
        archive={s['id']:position for s in supplemental if (position:=marginal_number(s))}
        for leaf in ('right','left'):
            if any(v['leaf']==leaf for v in folios.values()):continue
            matches=[(key,v) for key,v in archive.items() if v['leaf']==leaf]
            if len(matches)==1:folios.update(matches)
    return dict(direction='unknown' if not selected_available or not spans and supplemental else direction,duplicate_occurrences=duplicates,
                selected_available=selected_available,
                primary_order=[key for band in bands for key in band['order']],occurrence_order=[s['id'] for s in spans],
                positioned=positioned,total=len(spans),unpositioned=unpositioned,order_holds=holds,bands=bands,
                supplementary_order=[key for band in other for key in band['order']],supplementary_order_holds=supplementary_holds,
                supplementary_positioned=supplementary_positioned,supplementary_total=len(supplemental),
                supplementary_unpositioned=supplementary_unpositioned,
                **({'folio_attachments':folios} if leaf_folios else {}))


def _ndl_line_box(line,dimensions=None,*,coordinate_basis=None):
    b=line.get('bounding_box')
    if not isinstance(b,dict):
        points=line.get('boundingBox',line.get('b'))
        if points is None and all(k in line for k in ('xmin','ymin','xmax','ymax')):
            points=[[line['xmin'],line['ymin']],[line['xmin'],line['ymax']],[line['xmax'],line['ymin']],[line['xmax'],line['ymax']]]
        if not dimensions or not all(type(v) in (int,float) and v>0 for v in dimensions) or not isinstance(points,list) or len(points)!=4:return None
        if not all(isinstance(p,list) and len(p)==2 and all(type(v) in (int,float) and math.isfinite(v) for v in p) for p in points):return None
        w,h=dimensions;left=top=0
        tile=line.get('tile_bbox')
        if tile is not None:
            if not isinstance(tile,list) or len(tile)!=4 or not all(type(v) is int for v in tile) or not (0<=tile[0]<tile[2]<=w and 0<=tile[1]<tile[3]<=h):return None
            left,top=tile[:2]
            if not all(0<=p[0]<=tile[2]-left and 0<=p[1]<=tile[3]-top for p in points):return None
        x1=(min(p[0] for p in points)+left)/w;x2=(max(p[0] for p in points)+left)/w;y1=(min(p[1] for p in points)+top)/h;y2=(max(p[1] for p in points)+top)/h
        return [x1,y1,x2,y2] if 0<=x1<x2<=1 and 0<=y1<y2<=1 else None
    values=[b.get(k) for k in ('x','y','width','height')]
    if not all(type(v) in (int,float) and math.isfinite(v) for v in values):return None
    x,y,w,h=values
    if not (w>0 and h>0 and 0<=x<x+w<=1.000001 and 0<=y<y+h<=1.000001):return None
    return [x,1-y-h,x+w,1-y] if coordinate_basis in ('Vision normalized image coordinates; bottom-left origin',
                                                'Vision normalized analysis image; bottom-left origin') else [x,y,x+w,y+h]


def _visible_painted_page(frame):
    """Require opaque text and exclude overlapping scan overlays or later paints."""
    import pymupdf
    spans=[s for s in frame.get_texttrace() if s['chars']]
    if not spans or any(s['type']!=0 or s['opacity']<.99 for s in spans):return False
    from .local_review import _pdf_white_backing
    objects=frame.get_bboxlog()
    backing=_pdf_white_backing(frame,objects)
    if any(i not in backing and kind in ('fill-image','fill-path','fill-shade') and i>s['seqno'] and pymupdf.Rect(box).intersects(s['bbox'])
           for i,(kind,box) in enumerate(objects) for s in spans):return False
    return not any(pymupdf.Rect(im['bbox']).intersects(s['bbox']) for im in frame.get_image_info() for s in spans)
