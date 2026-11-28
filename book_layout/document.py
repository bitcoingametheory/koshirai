"""Infer a document tree from native lines and regions. Input IDs carry no layout meaning."""

from collections import Counter, defaultdict
from math import isfinite
from pathlib import Path
import json
import re
from statistics import median
import unicodedata

_JAPANESE = re.compile(r'[ぁ-ヿ一-鿿]')
_NUMBERED = re.compile(r'^(\d+(?:\.\d+)*)(?:[.)]\s*|\s+)(?=\S)')
_OPENING = re.compile(r'^(chapter|part|appendix)\s+[\dIVXLCDM]+\b|^第[〇一二三四五六七八九十百\d]+[章節部篇]', re.I)
_FIGURE = re.compile(r'(?<!\w)(fig(?:ure)?\.?|plate|table)\s*(\d+(?:[.-]\d+)*[a-z]?)\b|([図圖表])\s*([0-9０-９]+)', re.I)
_LEADER = re.compile(r'(?:[.・…]\s*){3,}')
_TOC_LINE = re.compile(r'^(.+?)(?:(?:\s*[.…・]){2,}\s*|\s+)([0-9]{1,4})\s*$')
_ENTRY = re.compile(r'^[◇◆◊【]')
_CLAIM_OPEN = re.compile(r'^(?:what is claimed is|the invention claimed is|claims)\s*[:.]?$', re.I)
_CLAIM_REF = re.compile(r'\bclaims?\s+(\d+)', re.I)


def _key(text):
    return ''.join(c for c in unicodedata.normalize('NFKC', text).casefold() if c.isalnum())


def pdf_pages(path):
    """Coordinates are unrotated PDF points relative to the visible page's upper left."""
    import pymupdf
    with open(path, 'rb') as stream:
        from hashlib import file_digest
        original = file_digest(stream, 'sha256').hexdigest()
    pages = []
    with pymupdf.open(path) as doc:
        for scan, page in enumerate(doc, 1):
            width, height = page.cropbox.width, page.cropbox.height
            regions = []
            flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
            for block in page.get_text('dict', flags=flags)['blocks']:
                for index, line in enumerate(block.get('lines', [])):
                    spans = [s for s in line['spans'] if s['text']]
                    if not spans:
                        continue
                    style = max(spans, key=lambda s: len(s['text'].strip()))
                    regions.append(dict(id=f"b{block['number']}l{index}", kind='line', bbox=line['bbox'],
                                        text=''.join(s['text'] for s in spans), size=style['size'],
                                        font=style['font'], bold=bool(style['flags'] & 16),
                                        mode='vertical' if line['wmode'] or abs(line['dir'][1])>.8 else 'horizontal',
                                        block=block['number']))
            offset=0;native_text=[]
            for r in regions:
                r['offsets']=[offset,offset+len(r['text'])]
                native_text.append(r['text'])
                offset+=len(r['text'])+1
            for index, im in enumerate(page.get_image_info()):
                box = im['bbox']
                background = (box[2]-box[0])*(box[3]-box[1]) >= .90*width*height
                regions.append(dict(id=f'image{index}', kind='page_image' if background else 'image', bbox=box))
            for index, box in enumerate(page.cluster_drawings()):
                if box.width >= 12 and box.height >= 12:
                    regions.append(dict(id=f'drawing{index}',kind='graphic',bbox=list(box)))
            pages.append(dict(scan=scan,source=original,dimensions=[width,height],unit='pt',
                              rotation=page.rotation,selected_ocr='\n'.join(native_text),regions=regions))
    return pages


def load_pages(path):
    with Path(path).open('rb') as stream:
        header = stream.read(5)
        if header[:2] == b'\x1f\x8b':
            import gzip
            stream.seek(0)
            with gzip.GzipFile(fileobj=stream) as archive:
                return json.load(archive)['pages']
        if header==b'%PDF-':
            return pdf_pages(path)
        stream.seek(0)
        return json.load(stream)['pages']


def _gap_order(lines, axis, vertical):
    """Cut at an empty interval. A full-width heading can separate two column bands."""
    if len(lines)<2:
        return lines
    sorted_lines = sorted(lines,key=lambda r:r['bbox'][axis])
    edge = sorted_lines[0]['bbox'][axis+2]
    cuts = []
    thickness = median(r['_size'] for r in lines)
    minimum = max(1.6*thickness, 1) if axis==0 else max(.45*thickness, 1)
    for i,row in enumerate(sorted_lines[1:],1):
        gap = row['bbox'][axis]-edge
        if gap>=minimum:
            cuts.append((gap,i))
        edge=max(edge,row['bbox'][axis+2])
    if not cuts:
        return None
    _,i=max(cuts)
    groups=[sorted_lines[:i],sorted_lines[i:]]
    if vertical and axis==0:
        groups.reverse()
    return [r for group in groups for r in _order(group,vertical)]


def _order(lines, vertical):
    for axis in (0,1):
        cut=_gap_order(lines,axis,vertical)
        if cut is not None:
            return cut
    if vertical:
        # Same native column can contain several short vertical fragments.
        tolerance=max(1,median(r['_size'] for r in lines)*.65)
        return sorted(lines,key=lambda r:(-round(r['bbox'][2]/tolerance),
                                          r['bbox'][1]))
    return sorted(lines,key=lambda r:(r['bbox'][1],r['bbox'][0]))



def _page_order(lines, vertical, width):
    if vertical or not lines:
        return _order(lines,vertical)
    middle=width/2
    substantive=[r for r in lines if len(r['text'].strip())>=12]
    left=[r for r in substantive if r['bbox'][2]<=middle]
    right=[r for r in substantive if r['bbox'][0]>=middle]
    if min(len(left),len(right))<3 or len(left)+len(right)<.8*len(substantive):
        return _order(lines,False)
    # A full-width title or caption divides the page into bands. Narrow gutter
    # marks and printed line numbers do not interrupt reading down a column.
    spanning=sorted((r for r in lines if r['bbox'][0]<middle<r['bbox'][2] and
                     r['bbox'][2]-r['bbox'][0]>.34*width),key=lambda r:r['bbox'][1])
    centers=[(r['bbox'][1]+r['bbox'][3])/2 for r in spanning]
    from bisect import bisect_right
    bands=defaultdict(lambda:[[],[]])
    anchors={r['id'] for r in spanning}
    for r in lines:
        if r['id'] in anchors:
            continue
        a,b,c,d=r['bbox']
        bands[bisect_right(centers,(b+d)/2)][int((a+c)/2>=middle)].append(r)
    ordered=[]
    for i in range(len(spanning)+1):
        for col in bands[i]:
            ordered.extend(_order(col,False))
        if i<len(spanning):
            ordered.append(spanning[i])
    return ordered

def _prepare(pages):
    if not pages:
        raise ValueError('No physical pages supplied')
    last=0
    for page in pages:
        scan=page['scan']
        if type(scan) is not int or scan<=last or not page['source']:
            raise ValueError('Expected source identity and increasing positive scan numbers')
        last=scan
        width,height=page['dimensions']
        if any(not isfinite(d) or d<=0 for d in (width,height)):
            raise ValueError(f'Invalid page dimensions on scan {scan}')
        ids=set()
        for r in page['regions']:
            if not isinstance(r['id'],str) or not r['id'] or r['id'] in ids:
                raise ValueError(f'Missing or duplicate region ID on scan {scan}')
            ids.add(r['id'])
            box=r.get('bbox')
            if box is None:
                continue
            if len(box)!=4 or not all(isfinite(v) for v in box) or box[2]<=box[0] or box[3]<=box[1]:
                raise ValueError(f"Invalid rectangle on scan {scan}, region {r['id']}")
            if not r.get('text','').strip():
                continue
            w,h=box[2]-box[0],box[3]-box[1]
            vertical=r.get('mode')=='vertical' or (not r.get('mode') and h>1.7*w and _JAPANESE.search(r['text']))
            r['mode']='vertical' if vertical else 'horizontal'
            r['_size']=r.get('size') or (w if vertical else h)
            if not isfinite(r['_size']) or r['_size']<=0:
                raise ValueError(f"Invalid text size on scan {scan}, region {r['id']}")
            r['_style']=(round(r['_size']/min(width,height)*1000),r.get('font',''),bool(r.get('bold')))
        lines=[r for r in page['regions'] if '_size' in r]
        page['_vertical']=sum(len(r['text']) for r in lines if r['mode']=='vertical')>sum(len(r['text']) for r in lines if r['mode']=='horizontal')
        page['_lines']=_page_order(lines,page['_vertical'],width)
        if not lines and page.get('selected_ocr'):
            offset=0
            for i,line in enumerate(page['selected_ocr'].splitlines(keepends=True)):
                t=line.rstrip('\r\n')
                if t.strip():
                    identifier=f'selected:{i}'
                    if identifier in ids:
                        raise ValueError('Selected OCR line ID collision')
                    r=dict(id=identifier,kind='unpositioned_line',text=t,bbox=None,
                           offsets=[offset,offset+len(t)],_style=(0,'',False))
                    page['regions'].append(r)
                    page['_lines'].append(r)
                offset+=len(line)


def _fit(pages):
    styles=Counter()
    edges=defaultdict(set)
    edge_count=Counter()
    printed=defaultdict(set)
    markers=defaultdict(set)
    boxes=defaultdict(list)
    for page in pages:
        scan=page['scan'];w,h=page['dimensions']
        for r in page['_lines']:
            t=r['text'].strip()
            styles[r['_style']]+=len(t)
            if m:=_ENTRY.match(t):
                markers[m[0]].add(scan)
            if not r.get('bbox'):
                continue
            x,y,right,bottom=r['bbox']
            boxes[scan%2].append([x/w,y/h,right/w,bottom/h])
            if y/h<=.15 or bottom/h>=.85 or (page['_vertical'] and (x/w<.12 or right/w>.88)):
                sig=(_key(t),round((y+bottom)/h*20),round((x+right)/w*10))
                edges[sig].add(scan)
                edge_count[sig]+=1
                r['_edge']=sig
                if re.fullmatch(r'\d{1,4}',t):
                    printed[int(t)-scan].add(scan)
    styled=Counter({s:n for s,n in styles.items() if s[0]})
    normal=styled.most_common(1)[0][0][0] if styled else 0
    # An edge line repeated within a single page cannot establish running furniture.
    headers={k for k,v in edges.items() if k[0] and len(v)>=3 and edge_count[k]<=len(v)*2}
    offsets={delta:sorted(scans) for delta,scans in printed.items() if len(scans)>=3}
    margins={}
    for parity,rows in boxes.items():
        margins[str(parity)]=[round(sorted(row[i] for row in rows)[int((len(rows)-1)*q)],4)
                              for i,q in enumerate((.05,.05,.95,.95))]
    return normal,headers,offsets,{m for m,scans in markers.items() if len(scans)>=2},margins


def _contents(pages,offsets):
    """Read printed contents and confirm the same heading on the indicated physical scan."""
    matches=defaultdict(list)
    positions={p['scan']:p for p in pages}
    active=False
    for page in pages:
        lines=page['_lines']
        has_title=any(_key(r['text']) in ('contents','tableofcontents','shortcontents','目次','目録') for r in lines)
        rows=[(r,m) for r in lines if (m:=_TOC_LINE.match(r['text'].strip()))]
        active=has_title or (active and len(rows)>=2)
        if not active:
            continue
        for row,m in rows:
            row['_contents_row']=True
            for delta in offsets:
                target=int(m[2])-delta
                if target<=page['scan'] or target not in positions:
                    continue
                for r in positions[target]['_lines']:
                    if _key(r['text'])==_key(m[1]):
                        matches[target,r['id']].append([page['scan'],row['id'],int(m[2])])
    return matches


def _figure_refs(text):
    for match in _FIGURE.finditer(text):
        kind=match[1] or match[3]
        label='table' if kind.lower() in ('table','表') else 'plate' if kind.lower()=='plate' else 'figure'
        yield (label,unicodedata.normalize('NFKC',match[2] or match[4]).lower()),list(match.span())


def _nearby(r,pictures,page):
    x,y,right,bottom=r['bbox'];w,h=page['dimensions']
    choices=[]
    for im in pictures:
        l,t,u,b=im['bbox']
        if min(right,u)<=max(x,l):
            continue
        distance=max(t-bottom,y-b,0)/h
        if distance<=.14:
            choices.append((distance,im['id']))
    if not choices:
        return []
    best=min(d for d,_ in choices)
    return [key for d,key in sorted(choices) if d<=best+.018]



def _picture_group(caption, candidates, page):
    """Combine components beside the same caption on the same side of its baseline."""
    if not candidates:
        return None
    boxes={r['id']:r['bbox'] for r in page['regions'] if r.get('bbox')}
    x,y,right,bottom=caption['bbox']
    seed=boxes[candidates[0]]
    above=(seed[1]+seed[3])/2<(y+bottom)/2
    members=[i for i in candidates if ((boxes[i][1]+boxes[i][3])/2<(y+bottom)/2)==above and
             min(seed[3],boxes[i][3])>=max(seed[1],boxes[i][1])-.01*page['dimensions'][1]]
    group=[boxes[i] for i in members]
    bounds=[min(b[0] for b in group),min(b[1] for b in group),
            max(b[2] for b in group),max(b[3] for b in group)]
    return dict(bbox=bounds,components=members,basis='caption alignment and neighboring graphic components')


def _edition_id(pages):
    from hashlib import sha256
    return sha256(json.dumps([(p['scan'],p['source'],p.get('frame'),p['dimensions'],p.get('unit'),p.get('rotation',0)) for p in pages],ensure_ascii=False).encode()).hexdigest()


def _feedback(pages, calibration, edition):
    """Change a style only on a source-bound contradiction. Preserve conflicts and missing observations."""
    if not calibration:
        return {},[]
    if calibration.get('edition')!=edition:
        raise ValueError('Calibration belongs to a different edition')
    regions={(p['scan'],r['id']):(p,r) for p in pages for r in p['_lines']}
    sources={p['scan']:p['source'] for p in pages}
    votes=defaultdict(set);changes=set();record=[]
    for obs in calibration['observations']:
        if sources.get(obs['scan'])!=obs['source']:
            raise ValueError('Calibration source differs from forecast')
        if obs['status']=='missing':
            record.append(dict(obs,disposition='retain prediction'));continue
        if obs['status']!='observed' or obs['field']!='heading_level' or not obs.get('receipt'):
            raise ValueError('Expected a witnessed heading level with a receipt')
        _,r=regions[obs['scan'],obs['region']]
        if not r.get('font') or not r.get('size'):
            record.append(dict(obs,disposition='no measured font style'));continue
        level=obs['expected']
        if level is not None and (type(level)!=int or not 1<=level<=12):
            raise ValueError('Invalid observed heading level')
        style=r['_style']
        votes[style].add(level)
        if obs['predicted']!=level:changes.add(style)
        record.append(dict(obs,style=style))
    overrides={style:next(iter(votes[style])) for style in changes if len(votes[style])==1}
    for row in record:
        if 'style' in row:
            style=row['style']
            row['disposition']='conflicting readings' if len(votes[style])>1 else 'apply style' if style in overrides else 'retain prediction'
    return overrides,record

def infer_book(observations,calibration=None):
    """Infer against a complete ordered edition. Keep input region identities and all exceptions."""
    observations=list(observations)
    result=_infer_book(observations,None)
    if not calibration:
        return result
    history=[]
    rounds=calibration.get('rounds',[calibration])
    for revision in rounds:
        if revision['edition']!=result['edition'] or revision['forecast']!=result['forecast']:
            raise ValueError('Calibration does not name the frozen forecast for this edition')
        levels={tuple(s['start']):s['level'] for s in result['sections']}
        for o in revision['observations']:
            if o['status']=='observed' and o['predicted']!=levels.get((o['scan'],o['region'])):
                raise ValueError('Observed correction differs from the frozen prediction')
        history.extend(revision['observations'])
        parent=result['forecast']
        previous_parent=result['parent_forecast']
        result=_infer_book(observations,dict(edition=result['edition'],observations=history))
        result['parent_forecast']=parent if result['forecast']!=parent else previous_parent
    return result


def _infer_book(observations,calibration):
    pages=[dict(p,regions=[dict(r) for r in p['regions']]) for p in observations]
    _prepare(pages)
    edition=_edition_id(pages)
    overrides,review=_feedback(pages,calibration,edition)
    normal,headers,offsets,entry_marks,margins=_fit(pages)
    contents=_contents(pages,offsets)
    style_votes=Counter(r['_style'] for p in pages for r in p['_lines'] if r.get('size') and
                        (r['_style'][0]>normal*1.12 or r['_style'][2] and r['_style'][0]>normal)
                        and 1<len(r['text'].strip())<=130 and r.get('_edge') not in headers)
    interior_display={(r['_style'],_key(r['text'])) for p in pages for r in p['_lines']
                      if r['_style'] in style_votes and r.get('_edge') not in headers}
    levels={n:i+1 for i,n in enumerate(sorted({s[0] for s,k in style_votes.items() if k>=2},reverse=True))}
    sections=[];stack=[];labels=defaultdict(list);mentions=[];entry=None;captions={}
    entries={};designs=defaultdict(Counter);registered=[];source_sections=[]
    claim_open=False;claims=defaultdict(list);dependencies=[]
    previous_scan=None
    for p in pages:
        scan=p['scan'];lines=p.pop('_lines')
        discontinuity=previous_scan is not None and scan!=previous_scan+1
        if discontinuity:
            for open_section in stack:
                open_section['end_uncertain_after']=previous_scan
            stack.clear();entry=None;claim_open=False
        previous_scan=scan
        vertical=p.pop('_vertical')
        p['writing_mode']=('vertical-rl' if vertical else 'horizontal-lr') if any(r.get('bbox') for r in lines) else 'unobserved'
        pictures=[r for r in p['regions'] if r['kind'] in ('image','graphic','table') and r.get('bbox')]
        p['reading_order']=[r['id'] for r in lines];p['paragraphs']=[];p['relations']=[];p['figures']=[]
        last_scopes=[r['start'] for r in registered]
        registered=[s for s in registered if s['end_scan']>=scan]
        for opening in p.get('section_openings',[]):
            if opening['end_scan']<scan or not opening['receipt']:
                raise ValueError('Invalid registered section interval')
            parents=[r['start'] for r in registered if r['level']==opening['level']-1]
            section=dict(start=[scan,opening['id']],parent_candidates=parents,**opening)
            registered.append(section);source_sections.append(section)
        p['registered_sections']=[s['start'] for s in registered]
        if p['registered_sections']!=last_scopes:
            entry=None
        inherited_entry=entry
        active_caption=None;table_label=None
        prev=None
        for r in lines:
            t=r['text'].strip();pos=[scan,r['id']];style=r['_style']
            number=_NUMBERED.match(t)
            folio=t.isdecimal() and len(t)<=4 and scan in offsets.get(int(t)-scan,[]) and '_edge' in r
            furniture=r.get('_edge') in headers and (style,_key(t)) not in interior_display
            refs=list(_figure_refs(r['text']))
            caption=bool(refs and not r['text'][:refs[0][1][0]].strip() and
                         not re.match(r'\s+(?:shows?|illustrates?|gives?|is|are|depicts?)\b',r['text'][refs[0][1][1]:],re.I))
            witnesses=contents.get((scan,r['id']),[])
            navigation=bool(r.get('_contents_row') or _LEADER.search(t))
            cross_reference=bool(re.search(r'\bpage\s+\d+[]),.]',t,re.I))
            level=None
            if witnesses or (not furniture and not caption and not navigation and not cross_reference and len(t)<=130 and not folio):
                if number and (witnesses or style in style_votes or r['kind'] in ('heading','title')):
                    level=1+number[1].count('.')
                elif _OPENING.match(t) or witnesses:
                    level=levels.get(style[0],1)
                elif style in style_votes and style[0] in levels:
                    level=levels[style[0]]
                elif r['kind'] in ('heading','title','section_heading','chapter_heading'):
                    level=1
            claim_start=number and claim_open and re.match(r'^\d+\.\s+\S',t)
            if _CLAIM_OPEN.fullmatch(t) and (t.lower().strip(':.')!='claims' or any(_CLAIM_REF.search(q['text']) for q in lines)):
                level=1;claim_open=True
            elif claim_start:
                level=None
            if style in overrides and not (caption or folio or furniture or claim_start):
                level=overrides[style]
            if level:
                while stack and stack[-1]['level']>=level:
                    stack.pop()['end_before']=pos
                section=dict(start=pos,title=t,level=level,parent=stack[-1]['start'] if stack else None,
                             basis='printed contents and folio' if witnesses else 'numbered opening' if number or _OPENING.match(t) else 'retained heading region' if style not in style_votes else 'repeated display style',
                             contents=witnesses,end_before=None)
                sections.append(section);stack.append(section);entry=None;role='heading'
            elif folio or furniture:
                role='folio' if folio else 'running_text'
            elif navigation:
                role='navigation_reference'
            elif caption:
                role='caption'
                choices=_nearby(r,pictures,p) if r.get('bbox') else []
                if group:=_picture_group(r,choices,p):
                    p['figures'].append(dict(caption=pos,**group))
                label=refs[0][0];labels[label].append((pos,choices))
                table_label=r if label[0]=='table' else None
                active_caption=dict(start=pos,lines=[pos],references=[],block=r.get('block'))
                captions[tuple(pos)]=active_caption
                p['relations'].append(dict(kind='caption_candidate',passage=pos,span=refs[0][1],
                    pictures=[[scan,i] for i in choices],state='same-column geometry' if len(choices)==1 else 'ambiguous' if choices else 'missing picture'))
            elif (active_caption and r.get('block') is not None and active_caption['block']==r['block']
                  and not (table_label and r.get('size') and table_label.get('size') and
                           r['size']>1.08*table_label['size'] and r['bbox'][0]<table_label['bbox'][0]-table_label['size'])):
                role='caption_continuation'
                active_caption['lines'].append(pos)
            elif claim_start or t[:1] in entry_marks:
                entry=pos;role='entry'
                item=dict(start=pos,section=stack[-1]['start'] if stack else None,passages=[])
                entries[tuple(pos)]=item
                if claim_start:
                    item.update(kind='claim',number=int(number[1]))
                    claims[item['number']].append(pos)
            else:
                role='body'
            if role in ('entry','body') and entry and entries[tuple(entry)].get('kind')=='claim':
                for reference in _CLAIM_REF.finditer(r['text']):
                    dependencies.append((p,entry,pos,list(reference.span()),int(reference[1])))
            if role not in ('caption','caption_continuation'):
                active_caption=None
            if r.get('bbox') and (bounds:=margins.get(str(scan%2))):
                w,h=p['dimensions'];x,y,u,b=r['bbox']
                if x/w<bounds[0] or y/h<bounds[1] or u/w>bounds[2] or b/h>bounds[3]:
                    r['outside_expected_margin']=True
            r['role']=role;r['section']=stack[-1]['start'] if stack else None;r['entry']=entry if role in ('body','caption','entry') else None
            if role=='body':
                owns=(r['section'],entry)
                same_block=r.get('block') is not None and prev and r['block']==prev.get('block')
                # Source block IDs group native lines. A standalone OCR region stays independently citable.
                if not (prev and prev['role']=='body' and same_block and (prev['section'],prev['entry'])==owns):
                    p['paragraphs'].append(dict(start=pos,section=r['section'],entry=entry,lines=[]))
                para=p['paragraphs'][-1]
                para['lines'].append(r['id'])
                if entry and para['start']==pos:
                    entries[tuple(entry)]['passages'].append(pos)
                mentions.extend((p,pos,para['start'],label,span) for label,span in refs)
            prev=r
        deepest=max((s['level'] for s in registered),default=0)
        candidates=[s['start'] for s in registered if s['level']==deepest]
        for row in (*p['regions'],*p['paragraphs']):
            if row.get('section') is None and len(candidates)==1:
                row['section']=candidates[0]
                row['section_basis']='registered page interval'
            elif len(candidates)>1:
                row['registered_section_candidates']=candidates
        mode=p['writing_mode']
        ordered=[r for r in lines if r.get('bbox') and r['role'] in ('entry','heading','body')]
        for image in pictures:
            box=image['bbox']
            vertical=mode=='vertical-rl'
            coordinate=-(box[0]+box[2])/2 if vertical else box[1]
            local=[(-(r['bbox'][0]+r['bbox'][2])/2 if vertical else r['bbox'][1],r) for r in ordered]
            preceding=[(t,r) for t,r in local if t<=coordinate and r['role'] in ('heading','entry')]
            owner=max(preceding,key=lambda pair:pair[0])[1]['entry'] if preceding else inherited_entry
            if owner:
                p['relations'].append(dict(kind='entry_context_candidate',picture=[scan,image['id']],entry=owner,
                                           state='entry-wide scope; individual passage ownership unverified'))
        if mode=='vertical-rl':
            from .passages import paragraph_chains
            spans=[];roles={}
            for r in ordered:
                if r['mode']!='vertical' or r['role']!='body' or not r.get('entry'):
                    continue
                rect=[round(v*10000/p['dimensions'][i%2]) for i,v in enumerate(r['bbox'])]
                spans.append(dict(id=r['id'],rect=rect,source_reading=r.get('engine',p.get('register'))))
                roles[r['id']]=dict(role='entry text',entry=tuple(r['entry']))
            p['vertical_line_chains']=paragraph_chains(spans,roles)
        p['layout_family']=mode+(' illustrated' if pictures else ' text' if lines else ' unobserved')
        scope={tuple(r['section'] or []) for r in lines} or {()}
        for sec in ({tuple(a) for a in p['registered_sections']} or scope):
            designs[sec][p['layout_family']]+=1
        caption_owners=defaultdict(list)
        for edge in p['relations']:
            if edge['kind']=='caption_candidate':
                for _,image_id in edge['pictures']:
                    caption_owners[image_id].append(edge['passage'])
        contexts={e['picture'][1]:e['entry'] for e in p['relations'] if e['kind']=='entry_context_candidate'}
        by_box=defaultdict(list)
        for index,reviewed in enumerate(p.get('verified_picture_passages',[])):
            if reviewed['original']!=p['source']:
                raise ValueError('Prior ownership reading belongs to another physical source')
            by_box[tuple(reviewed['rect_per_10000'])].append(index)
        p['picture_links']=[]
        for image in pictures:
            rect=tuple(round(v*10000/p['dimensions'][i%2]) for i,v in enumerate(image['bbox']))
            image_id=image['id'];known=by_box.get(rect,[])
            p['picture_links'].append(dict(image=image_id,captions=caption_owners[image_id],entry=contexts.get(image_id),
                verified_sets=known,state='see prior source readings' if known else 'caption candidate' if caption_owners[image_id]
                else 'entry context only' if image_id in contexts else 'unknown'))
        p['holds']=['Physical scans missing before this page'] if discontinuity else []
        if not any(r.get('bbox') for r in lines):
            p['holds'].append('No positioned text available for structure')
        if any(r.get('text') and not r.get('bbox') for r in p['regions']):p['holds'].append('Text lacks source geometry')
        for r in p['regions']:
            for k in ('_style','_size','_edge','_contents_row'):r.pop(k,None)
    for p,pos,paragraph,label,span in mentions:
        matches=labels.get(label,[])
        if len(matches)==1:
            refs=captions[tuple(matches[0][0])]['references']
            if paragraph not in refs:
                refs.append(paragraph)
        p['relations'].append(dict(kind='printed_reference',passage=pos,span=span,
            captions=[c for c,_ in matches],state='unique printed label' if len(matches)==1 else 'ambiguous' if matches else 'missing caption'))
    for previous,current in zip(pages,pages[1:]):
        if current['scan']!=previous['scan']+1 or not previous['paragraphs'] or not current['paragraphs']:
            continue
        tail,head=previous['paragraphs'][-1],current['paragraphs'][0]
        if tail['section']!=head['section'] or tail['entry']!=head['entry']:
            continue
        ends=[]
        for page,para,reverse in ((previous,tail,True),(current,head,False)):
            by_id={r['id']:r for r in page['regions']}
            order=reversed(page['reading_order']) if reverse else page['reading_order']
            r=next((by_id[i] for i in order if by_id[i]['role'] not in ('folio','running_text')),None)
            if r and r['id']==para['lines'][-1 if reverse else 0]:
                ends.append(r)
        if len(ends)==2:
            last,first=(r['text'].strip() for r in ends)
            if first and last and (last[-1] in '-‐' or first[0].islower() and last[-1] not in '.!?:。！？'):
                current['relations'].append(dict(kind='paragraph_continuation_candidate',previous=tail['start'],
                            passage=head['start'],state='open sentence across adjacent scans'))
    for page,origin,passage,span,number in dependencies:
        targets=claims.get(number,[])
        page['relations'].append(dict(kind='claim_reference',entry=origin,passage=passage,span=span,
                                      number=number,targets=targets,state='unique printed claim' if len(targets)==1 else 'unresolved'))
    for c in captions.values():
        c.pop('block')
    result=dict(schema='book-layout-v1',edition=edition,entries=list(entries.values()),
                captions=list(captions.values()),registered_sections=source_sections,
                section_layouts=[dict(section=list(k) or None,scans_by_design=dict(v)) for k,v in sorted(designs.items())],
                rules=dict(body_size_per_thousand=normal,display_levels=levels,
                recurring_edge_positions=sorted(headers),folio_offsets=offsets,entry_marks=sorted(entry_marks),
                expected_margins=margins),sections=sections,pages=pages)
    from hashlib import sha256
    result['forecast']=sha256(json.dumps(result,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()
    result['parent_forecast']=None
    result['calibration']=review
    return result


def compare_books(before,after,evidence):
    """Compare two frozen trees on the same source questions, excluding calibration scans."""
    edition=_edition_id(before['pages'])
    if _edition_id(after['pages'])!=edition or evidence['edition']!=edition:
        raise ValueError('The forecasts and observations must refer to the same ordered originals')
    def indices(book):
        return ({p['scan']:p for p in book['pages']},{tuple(s['start']):s['level'] for s in book['sections']},
                {tuple(c['start']):c for c in book.get('captions',[])})
    predictors=[indices(b) for b in (before,after)]
    training={o['scan'] for b in (before,after) for o in b.get('calibration',[]) if o['status']=='observed'}
    counts=Counter();rows=[];seen=set()
    for o in evidence['observations']:
        scan,region,field=o['scan'],o['region'],o['field']
        key=(scan,region,field,o.get('other'))
        if key in seen:
            raise ValueError('Combine readings into one observation per question')
        seen.add(key)
        row=dict(o);rows.append(row)
        page=predictors[0][0].get(scan)
        if not page or page['source']!=o['source']:
            raise ValueError('Observation belongs to another original')
        if o['status']=='missing' or scan in training:
            row['disposition']='missing observation' if o['status']=='missing' else 'calibration'
            counts[row['disposition']]+=1
            continue
        if o['status']!='observed' or not o.get('receipt'):
            raise ValueError('Observed answers require their evidence receipt')
        guesses=[]
        for pages,sections,captions in predictors:
            p=pages[scan];pos=(scan,region)
            if field=='heading_level':
                if region not in p['reading_order']:
                    guess='missing region'
                else:
                    guess=sections.get(pos)
            elif field=='precedes':
                order=p['reading_order'];other=o['other']
                guess=order.index(region)<order.index(other) if region in order and other in order else None
            elif field in ('caption_lines','related_passages'):
                c=captions.get(pos)
                guess=(c['lines'] if field=='caption_lines' else sorted(c['lines']+c['references'])) if c else None
            else:
                raise ValueError('Unsupported observation field: '+field)
            guesses.append(guess)
        expected=sorted(o['expected']) if field=='related_passages' else o['expected']
        a,b=[g==expected for g in guesses]
        counts.update(judged=1,before=int(a),after=int(b),regressions=int(a and not b),gains=int(b and not a))
        row.update(before=guesses[0],after=guesses[1],disposition='regression' if a and not b else 'gain' if b and not a else 'unchanged')
    return dict(edition=edition,counts=dict(counts),questions=rows)
