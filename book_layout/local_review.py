"""Verify whole pages against independent source registers and native optical geometry."""

from __future__ import annotations

import hashlib
from collections import defaultdict

import numpy as np


def _local_text_overlap(a, b):
    area = min((a[2]-a[0])*(a[3]-a[1]),(b[2]-b[0])*(b[3]-b[1]))
    overlap = max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return overlap/area if area>0 else 0


def local_layout_vote(db, focus, *, diagnostic=False):
    """Verify an exact target with independent source registers and fresh optical geometry."""
    from db.l1_linkage import _paddle_geometry
    from book_layout.runtime import digest
    from book_layout.panels import figure_panel_groups
    from kanji_readers.layout.reference_illustrated import english_reference
    from ndl.compare_document_ocr import _figure_audit_frame, _figure_audit_receipt, _figure_patch_pixels, box_iou

    vote = dict(complete=False,picture='unknown',links=[],unresolved=[],proofs=[])

    def hold(reason):
        vote['unresolved'].append(reason)
        return vote

    target = focus['target']
    addr = focus['work_id']*10_000+focus['page']
    located = db.execute("""SELECT encode(source,'hex'),encode(text_sha,'hex'),original_page,
        dictionary_shadow.page_text_v1(%s) FROM dictionary_shadow.page_locator_v1 WHERE id=%s""",(addr,addr)).fetchone()
    if (not located or target['address']!=addr or located[:3]!=(target['source'],focus['text_sha256'],target['physical_page'])
            or target['frame']!=focus['frame']):
        return hold('Target differs from selected original or OCR')
    source,text_sha,physical,text = located
    text = text or ''
    if text_sha and hashlib.sha256(text.encode()).hexdigest()!=text_sha:
        return hold('Selected OCR checksum differs')
    layout = _figure_audit_receipt(db,target['layout'])
    matches = [row for row in layout['pages'] if row[0]==physical and addr in row[1] and row[2]==target['frame']]
    if layout['source']!=source or len(matches)!=1:
        return hold('Target layout does not pin one exact original page')
    _,_,frame,size,detections,_ = matches[0]
    groups = figure_panel_groups([row[2:6] for row in detections if row[0]==6],focus.get('geometry',()),db=db,target=target)
    boxes = sorted(set().union(*groups.values()))
    if (tuple(target['rect']) not in groups.get(tuple(target.get('original_rect',target['rect'])),())
            or focus['panels']!={f'F{i}':list(box) for i,box in enumerate(boxes,1)}):
        return hold('Target or competing panels differ from the selected layout')
    vote['proofs'].append(dict(kind='original layout',receipt=target['layout'],source=source,frame=frame,physical_page=physical))

    if not focus['work'].startswith('book:EnglishReference:'):
        stage = f"source-verified numbered oshigata {focus['page']}"
        records = db.execute("""SELECT run_sha FROM dictionary_shadow.figure_scan_index_v1
            WHERE pilot=%s AND source=%s AND stage=%s""",(layout['pilot'],source,stage)).fetchall()
        for key, in records:
            doc = _figure_audit_receipt(db,key)
            meta = doc['meta']
            if (meta['work'],meta['layout'],meta['frame_sha'],meta['text_sha']) != (focus['work'],target['layout'],frame,text_sha):
                continue
            checked = [row for row in doc['pages'] if row['figure_rectangle']==target['rect']]
            if checked:
                _,image,_ = _figure_audit_frame(db,source,physical,layout,frame,size,native=True)
                patch = _figure_patch_pixels(image.size,target['rect'])
                vote['proofs'].append(dict(kind='exact numbered source evidence',receipt=key,
                                           target_crop=hashlib.sha256(image.crop(patch).tobytes()).hexdigest()))
                vote['picture'] = 'present'
                return hold('Numbered register confirms individual references without enumerating all related passages and owners')
        return hold('No independent complete source register for this original')

    page = db.execute("""SELECT page_json::jsonb FROM catalogue.english_reference_pages WHERE sha256=%s AND leaf=%s""",
                      (source,focus['page']-1)).fetchone()
    replay = db.execute("""SELECT run_sha FROM dictionary_shadow.figure_scan_index_v1
        WHERE pilot=%s AND source=%s AND stage='English reference printed figure source replay'""",
        (layout['pilot'],source)).fetchone()
    if not page or not replay:
        return hold('No independently inspected English reference source page register')
    page = page[0]
    saved = _figure_audit_receipt(db,replay[0])
    if (page['source_image_sha256'],saved['meta']['page'],saved['meta']['work'],saved['meta']['text_sha']) != (
            source,focus['page'],focus['work'],text_sha):
        return hold('English reference register differs from the selected original')
    _,image,_ = _figure_audit_frame(db,source,physical,layout,frame,size,native=True)
    patch = _figure_patch_pixels(image.size,target['rect'])
    vote['proofs'].append(dict(kind='independent English reference page and crop replay',receipt=replay[0],
                               register_sha256=digest(page),target_crop=hashlib.sha256(image.crop(patch).tobytes()).hexdigest()))
    dims=page.get('dimensions_px') or saved['meta']['physical_dimensions']
    if page.get('page_visual_review') is not True or dims!=list(image.size) or dims!=saved['meta']['physical_dimensions']:
        return hold('English reference page lacks a checked native coordinate system')
    try:
        graph = english_reference(page,dimensions=dims)
    except (KeyError,ValueError) as exc:
        return hold('The independent page register has unresolved source structure: '+str(exc)[:160])
    node_by_id = {node['id']:node for node in graph['images'] if node['bbox'] and not node.get('holds')}
    aliases = {key:parent['id'] for key,node in node_by_id.items()
               if (parent := node_by_id.get(node['panel_parent'])) and parent['bbox']==node['bbox']}
    registered = [node for key,node in node_by_id.items() if key not in aliases]
    overlaps = [node for node in registered if _local_text_overlap(patch,node['bbox'])>=0.5]
    if overlaps:
        vote['picture'] = 'present'
    else:
        return hold('No independently registered illustration matches the target pixels')
    mappings = {}
    target_id = None
    for node in registered:
        b = node['bbox']
        ranked = [(box_iou(_figure_patch_pixels(image.size,box),b),box) for box in boxes]
        qualified = sorted((iou,box) for iou,box in ranked if iou>=0.72)
        if qualified and (len(qualified)==1 or qualified[-1][0]-qualified[-2][0]>=0.1):
            mappings[node['id']] = qualified[-1][1]
            if mappings[node['id']]==tuple(target['rect']):
                if target_id is not None:
                    return hold('More than one registered illustration maps to the focused box')
                target_id = node['id']
    if target_id is None:
        hold('Focused box merges, clips or ambiguously maps independent illustration boundaries')
    if graph['holds'] or (page.get('layout_notes') and page.get('review_status')!='single_bounded_source_pass'):
        hold('The independent register leaves a page, panel, passage or cross-reference hold')
    if page.get('review_status')!='single_bounded_source_pass' or (page.get('coverage',{}).get('unrepresented_region_ids')!=[] and _english_reference_inventory(page) is None):
        hold('No exhaustive reviewed text-region inventory in the independent register')
    if vote['unresolved'] and not diagnostic:
        return vote

    try:
        paddle,locate = _paddle_geometry()
        optical = locate(image)
    except (ImportError,OSError,RuntimeError,ValueError) as exc:
        return hold('Fresh Paddle geometry unavailable: '+str(exc)[:160])
    if optical['dimensions']!=list(image.size):
        return hold('Paddle geometry changed the original coordinate system')
    raw_lines = [row['box'] for row in optical['lines']]
    vote['proofs'].append(dict(kind='Paddle geometry on reopened original',model=paddle,lines=len(raw_lines),
                               geometry_sha256=digest(optical)))

    paragraph_by_id = {p['id']:p for p in graph['paragraphs']}
    edges = {}
    for edge in graph['relations']:
        if 'paragraph_id' in edge:
            owner = edge['image_id']
            edges.setdefault(edge['paragraph_id'],set()).add(aliases.get(owner,owner))
        else:
            hold('Typed caption or table relation requires an independent exact-span mapping')
    caption_ids = {pid for pid,owners in edges.items() if target_id in owners}
    links = {}
    verified_regions = [p['bbox'] for p in paragraph_by_id.values() if p['bbox']]
    if any(not any(_local_text_overlap(line,region)>=0.65 for region in verified_regions) for line in raw_lines):
        hold('Fresh Paddle found text geometry outside the independent registered reading')
    if not caption_ids:
        hold('Independent register has no exact passage edge for the focused illustration')
    citation_proofs = []
    for pid in sorted(caption_ids):
        paragraph = paragraph_by_id.get(pid)
        if (not paragraph or paragraph['holds'] or not paragraph['bbox'] or not paragraph['text'].strip()
                or paragraph['review_state']!='source_pixels_checked_in_single_pass' or not edges[pid]<=mappings.keys()):
            hold('A printed passage or its complete owner set lacks checked evidence: '+pid)
            continue
        candidates = [span for span in focus['spans'] if span['rect'] and
                      text[slice(*span['offsets'])].strip()==paragraph['text'].strip() and
                      _local_text_overlap(_figure_patch_pixels(image.size,span['rect']),paragraph['bbox'])>=0.5]
        candidate = candidates[0] if len(candidates)==1 else None
        registered_box = _figure_patch_pixels(image.size,candidate['rect']) if candidate else None
        if not candidate or not any(_local_text_overlap(line,paragraph['bbox'])>=0.55 and
                                    _local_text_overlap(line,registered_box)>=0.55 for line in raw_lines):
            hold('No unique geometrically checked selected OCR span for '+pid)
            continue
        offsets = tuple(candidate['offsets'])
        owners = sorted({mappings[owner] for owner in edges[pid]})
        if len(owners)!=len(edges[pid]):
            hold('The selected boxes collapse distinct co-owners for '+pid)
            continue
        if offsets in links and links[offsets]!=owners:
            hold('Independent passages disagree on owners at the same offsets')
            continue
        links[offsets] = owners
        citation_proofs.append([pid,list(offsets),sorted(edges[pid])])
    if citation_proofs:
        vote['proofs'].append(dict(kind='independent checked source passage edges',edges=citation_proofs))
    if any(span['rect'] is None for span in focus['spans']):
        hold('An OCR span lacks source geometry')
    text_regions = [r for r in page.get('regions',[]) if r.get('bbox_px') and (r.get('text') or r.get('ocr_witness_text'))]
    harmless = {'page_heading','page_number','footer','running_header','running_footer'}
    described = [paragraph_by_id[pid]['bbox'] for pid in edges if pid in paragraph_by_id and paragraph_by_id[pid]['bbox']]
    if any(r['kind'] not in harmless and not
           any(_local_text_overlap(r['bbox_px'],box)>=0.65 for box in described) for r in text_regions):
        hold('Page text has no complete picture-ownership or cross-reference disposition')
    vote['links'] = [dict(offsets=list(offsets),owners=[list(owner) for owner in owners]) for offsets,owners in sorted(links.items())]
    vote['complete'] = vote['picture']=='present' and bool(vote['links']) and not vote['unresolved']
    return vote


def _pdf_white_backing(page,paints):
    """Identify white rectangles that cannot conceal earlier painted glyphs."""
    from pymupdf import Rect
    paths={i for i,(kind,_) in enumerate(paints) if kind=='fill-path'}
    if not paths:
        return set()
    glyphs=[(span['seqno'],Rect(c[3])) for span in page.get_texttrace() for c in span['chars']]
    return {draw['seqno'] for draw in page.get_drawings() if draw['seqno'] in paths and draw['type']=='f'
            and draw.get('fill')==(1.,1.,1.) and draw.get('fill_opacity')==1.
            and len(draw['items'])==1 and draw['items'][0][0]=='re'
            and not any(seq<draw['seqno'] and box.intersects(draw['rect']) for seq,box in glyphs)}


def _registered_japanese_lines(db, target, path, source_lines, indices):
    """Reopen paired Japanese line readings and match each needed line to one original crop."""
    from difflib import SequenceMatcher
    import pymupdf
    from db.l1_linkage import _japanese_raster
    from book_layout.runtime import canonical
    from book_layout.runtime import box_iou

    source,number=target['source'],target['physical_page']
    saved=db.execute("""SELECT r.id,r.output FROM library.selections s JOIN library.results r ON r.id=s.result_id
        WHERE s.purpose=%s""",(f'local-paired:{source}:{number}:japanese',)).fetchone()
    if not saved:return None
    receipt,doc=saved
    location=doc['location']
    if (location['source'],location['page'])!=(source,number):return None
    row=db.execute('SELECT payload FROM library.result_rows WHERE result_id=%s AND ordinal=%s',
                   (location['l1'],number)).fetchone()
    if not row:return None
    with pymupdf.open(path) as pdf:
        page=pdf[number-1]
        if any(line['dir']!=(1.,0.) for block in page.get_text('dict')['blocks'] for line in block.get('lines',[])):
            return None
        raster=_japanese_raster(path,page,None,row[0],number)
    boxes=[[round(v*10000/d) for v,d in zip(line['box'],raster.size*2)] for line in doc['lines']]
    matched={}
    for i in indices:
        value,box=source_lines[i]
        candidates=[j for j,b in enumerate(boxes) if box_iou(box,b)>=.55]
        if len(candidates)!=1 or candidates[0] in matched.values():return None
        j=candidates[0];line=doc['lines'][j];readers=line['readers']
        models=[k for k in readers if k.startswith('ndl_print') or k=='koten']
        if len(models)!=2 or 'koten' not in models:return None
        crop=raster.crop(line['box']).convert('RGB')
        pixels=hashlib.sha256(canonical(dict(mode='RGB',size=crop.size))+crop.tobytes()).hexdigest()
        for model in models:
            if line.get('reader_pixels',{}).get(model)!=pixels:return None
            reading=''.join(line['texts'][model].split()).casefold()
            if SequenceMatcher(None,value,reading,autojunk=False).ratio()<(.99 if len(value)<4 else .78):
                return None
        matched[i]=j
    return dict(receipt=receipt,lines=sorted(matched.items()))


def _independent_pdf_text(db,focus,layout,page_row,text,vote):
    """Check a locally rendered text-only PDF against Poppler's layout and optical words."""
    import subprocess
    import unicodedata
    import xml.etree.ElementTree as ET
    from difflib import SequenceMatcher
    import pymupdf
    from db.l1_linkage import _tesseract_reader
    from book_layout.runtime import digest
    from ndl.compare_document_ocr import _figure_audit_frame,_figure_audit_receipt,box_iou
    t=focus['target'];number=t['physical_page'];frame=t['frame']
    screen=_figure_audit_receipt(db,layout['meta']['source_screen'])
    def hold(reason):
        vote['unresolved'].append(reason)
        return vote
    if screen['source']!=t['source']:return hold('PDF source differs')
    path=screen['meta']['path']
    with pymupdf.open(path) as doc:
        page=doc[number-1]
        paints=page.get_bboxlog();backing=_pdf_white_backing(page,paints)
        if (page.rotation or page.cropbox!=page.mediabox or page.first_annot or page.first_widget or
            any(k!='fill-text' and i not in backing for i,(k,_) in enumerate(paints))
            or any('Type3' in f[2] for f in page.get_fonts())
            or any(s['opacity']<.99 or s['type']!=0 for s in page.get_texttrace())):
            return hold('The PDF paints more than ordinary opaque text on this page')
    def script(c):return unicodedata.name(c,'').split(' ',1)[0]
    japanese={'CJK','HIRAGANA','KATAKANA','KATAKANA-HIRAGANA','IDEOGRAPHIC'}
    if not text.strip() or any(c.isalpha() and script(c) not in japanese|{'LATIN'} for c in text):
        return hold('A separate optical route is needed for this script or blank page')
    _,image,_=_figure_audit_frame(db,t['source'],number,layout,frame,page_row[3],native=True)
    xml=subprocess.check_output(['pdftotext','-f',str(number),'-l',str(number),'-bbox-layout',path,'-'],timeout=30)
    pages=ET.fromstring(xml).findall('.//{*}page')
    if len(pages)!=1:return hold('Poppler did not return exactly one page')
    page=pages[0];w,h=(float(page.get(k)) for k in ('width','height'))
    def bounds(el):
        return [round(10000*float(el.get(k))/d) for k,d in zip(('xMin','yMin','xMax','yMax'),(w,h,w,h))]
    def literal(s):return ''.join(s.split()).casefold()
    source_lines=[(literal(''.join(x.itertext())),bounds(x)) for x in page.findall('.//{*}line')]
    spans=focus['spans'];order=[];words=[[] for _ in source_lines]
    for value,b in source_lines:
        choices=[s['id'] for s in spans if s.get('rect') and literal(text[slice(*s['offsets'])])==value and box_iou(b,s['rect'])>=.75]
        if len(choices)!=1:return hold('A painted line has no unique selected passage and matching position')
        order.append(choices[0])
    if len(set(order))!=len(order) or set(order)!={s['id'] for s in spans}:
        return hold('The selected and painted line inventories differ')
    japanese_indices={i for i,(literal_value,_) in enumerate(source_lines) if any(script(c) in japanese for c in literal_value)}
    paired=_registered_japanese_lines(db,t,path,source_lines,japanese_indices) if japanese_indices else None
    if japanese_indices and not paired:return hold('A Japanese line lacks unique paired optical readings on its original crop')
    model=None;optical={'lines':[]}
    if len(japanese_indices)<len(source_lines):
        model,read=_tesseract_reader('eng');optical=read(image)
    for line in optical['lines']:
        for word in line['words']:
            a,b,c,d=word['box'];cx=5000*(a+c)/image.width;cy=5000*(b+d)/image.height
            match=[i for i,(_,r) in enumerate(source_lines) if r[0]-20<=cx<=r[2]+20 and r[1]<=cy<=r[3]]
            if len(match)!=1:return hold('An optical word cannot be placed in one painted line')
            words[match[0]].append((cx,word['text']))
    for i,(observed,(value,_)) in enumerate(zip(words,source_lines)):
        if i in japanese_indices:continue
        reading=literal(''.join(s for _,s in sorted(observed)))
        if not reading or SequenceMatcher(None,value,reading,autojunk=False).ratio() < (.99 if len(value)<4 else .78):
            return hold('Independent optical words do not cover one painted line')
    ink=np.asarray(image.convert('L'))<200
    word_boxes=[bounds(el) for el in page.findall('.//{*}word')]
    def clear_words(px,py):
        for x,y,r,b in word_boxes:
            xx=max(0,x*image.width//10000-px);yy=max(0,y*image.height//10000-py)
            ink[yy:min(image.height,(b*image.height+9999)//10000+py),
                xx:min(image.width,(r*image.width+9999)//10000+px)]=False
    clear_words(2,2)
    fringe=0
    if backing and ink.any():
        # The only other paints are white backing. Account for font edges falling
        # one PDF point beyond the text object's advance box at this render scale.
        from math import ceil
        fringe=int(ink.sum())
        clear_words(ceil(image.width/w),ceil(image.height/h))
    if ink.any():return hold('Original ink remains outside the painted word rectangles')
    vote.update(complete=True,picture='absent',text_layout=dict(direction='horizontal-ltr',primary_order=order,positioned=len(order),total=len(order)))
    vote['proofs'].append(dict(kind='painted PDF, Poppler and independent optical words',source=t['source'],physical_page=number,
        frame=frame,layout=t['layout'],xml_sha256=hashlib.sha256(xml).hexdigest(),optical_sha256=digest(optical),model=model,
        checked_lines=len(order),outside_ink=0,
        **({'paired_japanese':paired} if paired else {}),
        **({'white_backing_rectangles':len(backing),'word_fringe_pixels':fringe} if backing else {})))
    return vote


def local_page_agrees(focus, vote):
    """Compare a frozen prediction to the independent inventory, including all passage owners."""
    from book_layout.passages import figure_passage_key
    def owners(links):
        return {(figure_passage_key(s),tuple(sorted(map(tuple,s['owners'])))) for s in links}
    pred=focus.get('text_layout') or {};read=vote.get('text_layout') or {}
    return bool(vote['complete'] and vote['proofs'] and not vote['unresolved']
                and not (focus.get('region_register') or {}).get('holds') and pred.get('selected_available')
                and not pred['order_holds'] and not pred['unpositioned'] and read.get('direction')==pred['direction']!='unknown'
                and read.get('primary_order')==pred['primary_order'] and read.get('positioned')==pred['total']==read.get('total')
                and sorted(focus['panels'].values())==vote['panels'] and owners(vote['links']+vote['source_links'])==
                owners(focus['predicted_links']+focus.get('predicted_source_links',[])))


def _english_reference_inventory(page):
    """Recover an explicit physical picture count when the saved review also covers its text."""
    import re
    cov=page.get('coverage') or {}
    if cov.get('unrepresented_region_ids')==[] and type(cov.get('reading_order_regions')) is int:
        if type(cov.get('images')) is int:
            return cov['images']
    inventory=page.get('visual_region_inventory') or {}
    lines=[r['region_id'] for r in page.get('regions',[]) if r.get('region_id','').startswith('ppocr')]
    if (len(lines)==len(set(lines))==inventory.get('ocr_line_count')
            and type(inventory.get('independent_image_count')) is int):
        return inventory['independent_image_count']
    review=page.get('census_review') or {}
    if review.get('all_ocr_regions_represented') is not True:
        return None
    note=(review.get('source_silence') or {}).get('images','')
    if not isinstance(note,str):
        return None
    counts='zero one two three four five six seven eight nine ten eleven twelve'.split()
    number='(\\d+|'+'|'.join(counts)+')'
    match=re.fullmatch(number+r' (?:panels?|figures?|images?) on i(\d+)(?:, '+number+r' on i(\d+))?',note.strip(),re.I)
    if match:
        for n,leaf in zip(match.groups()[::2],match.groups()[1::2]):
            if leaf and int(leaf)==page['bookreader_index']:
                return int(n) if n.isdigit() else counts.index(n.lower())
    return None


def compare_native_subjects(db,focus,previous):
    """Test both frozen crop extents against the subjects and neighbors visible to each reader."""
    from book_layout.agreement import subject_fits
    from ndl.compare_document_ocr import _figure_audit_receipt,box_iou
    docs=defaultdict(list)
    for key, in db.execute("""SELECT i.run_sha FROM dictionary_shadow.figure_scan_index_v1 i
            JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) WHERE i.stage='work complete page inventory reader v1'
            AND r.result#>>'{meta,forecast}'=%s ORDER BY i.run_sha""",(previous,)):
        record=_figure_audit_receipt(db,key);m=record['meta'];pack=m['packing']
        if (m['work'],pack['source'],pack['frame'])==(focus['work'],focus['target']['source'],focus['frame']):
            docs[m['role']].append((key,m['telemetry'].get('session'),record['pages']))
    def rectangle(v):
        b=[v[k]*10 for k in ('left','top','right','bottom')] if v else []
        return b if len(b)==4 and 0<=b[0]<b[2]<=10000 and 0<=b[1]<b[3]<=10000 else None
    result={}
    for panel,before in focus['panels'].items():
        proposal=focus.get('native_subject_candidates',{}).get(panel,{})
        after=proposal.get('proposed',before);checks={}
        for role in ('sol','terra'):
            if len(docs[role])!=1:continue
            key,session,rows=docs[role][0]
            if not session or len(rows)!=1 or not rows[0].get('complete'):continue
            views=rows[0].get('views',[]);boxes=[rectangle(v.get('rect')) for v in views]
            subjects=[rectangle(v.get('subject')) if v.get('subject_located') else None for v in views]
            if not views or not all(boxes) or not all(subjects):continue
            rank=sorted(((box_iou(before,b),i) for i,b in enumerate(boxes)),reverse=True)
            if rank[0][0]<.35 or len(rank)>1 and rank[0][0]-rank[1][0]<.15:continue
            j=rank[0][1];others=subjects[:j]+subjects[j+1:]
            checks[role]=dict(receipt=key,session=session,subject=subjects[j],
                              before=subject_fits(before,subjects[j],others),after=subject_fits(after,subjects[j],others))
        both=(len(checks)==2 and checks['sol']['session']!=checks['terra']['session'] and
              box_iou(checks['sol']['subject'],checks['terra']['subject'])>=.60)
        result[panel]=dict(roles=checks,before=all(v['before'] for v in checks.values()) if both else None,
                           after=all(v['after'] for v in checks.values()) if both else None)
    return result


def check_calendar_bands(image,focus):
    """Check frozen date rows against long horizontal rules detected on each original leaf."""
    import cv2
    import numpy as np
    from statistics import median
    register=focus['region_register']
    if list(image.size)!=register['dimensions']:
        raise ValueError('Calendar check has different original dimensions')
    reduced=image.convert('L')
    reduced.thumbnail((1850,1850))
    gray=np.asarray(reduced)
    h,w=gray.shape
    spans={s['id']:s for s in [*focus['spans'],*focus.get('source_passages',[])]}
    checks=[]
    for section in focus['leaf_sections']:
        if section['kind']!='calendar table':continue
        x0=w//2 if section['leaf']=='right' else 0
        x1=x0+w//2
        if boxes:=[b['bounds'] for b in section.get('registered_bands',[])]:
            x0=max(0,round(w*min(b[0] for b in boxes)/image.width-.04*w))
            x1=min(w,round(w*max(b[2] for b in boxes)/image.width+.04*w))
        leaf=gray[:,x0:x1];width=leaf.shape[1]
        # A row of closely spaced glyphs can also produce a Hough line. Require continuous ink.
        candidates={}
        for slope in np.arange(-.03,.031,.003):
            matrix=np.float32([[1,0,0],[-slope,1,slope*width/2]])
            aligned=cv2.warpAffine(leaf,matrix,(width,h),borderValue=255)
            dark=cv2.subtract(cv2.blur(aligned,(1,11)),aligned)>23
            ink=cv2.dilate(dark.astype('uint8'),np.ones((3,1),'uint8'))
            ink=cv2.morphologyEx(ink,cv2.MORPH_CLOSE,np.ones((1,5),'uint8'))
            line=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,max(3,round(.22*width))),'uint8'))
            for y in np.flatnonzero(line.sum(axis=1)>.34*width):
                runs=np.flatnonzero(np.diff(np.r_[0,line[y],0])).reshape(-1,2)
                left,right=max(runs,key=lambda r:r[1]-r[0])
                if right-left>.34*width and (y not in candidates or right-left>candidates[y][0]):
                    candidates[y]=(int(right-left),int(left+x0),int(right+x0))
        groups=[]
        for y in sorted(candidates):
            if not groups or y-groups[-1][-1]>.009*h:groups.append([])
            groups[-1].append(y)
        rules={}
        for group in groups:
            y=max(group,key=lambda y:(candidates[y][0],-abs(y-median(group))))
            rules[round(y*10000/h)]=[round(v*10000/w) for v in candidates[y][1:]]
        bands=[[spans.get(register['mapped'].get(rid),{}).get('rect') for rid in ids] for ids in section['date_bands']]
        rows=[None]*len(bands)
        if len(bands)>=2 and all(b and all(b) for b in bands):
            centres=[median((r[1]+r[3])/2 for r in band) for band in bands]
            pitch=median(b-a for a,b in zip(centres,centres[1:]))
            mids=[centres[0]-pitch/2,*[(a+b)/2 for a,b in zip(centres,centres[1:])],centres[-1]+pitch/2]
            edges=[min((y for y in rules if abs(y-mid)<.24*pitch),key=lambda y:abs(y-mid),default=None) for mid in mids]
            for i,(a,b) in enumerate(zip(edges,edges[1:])):
                if a is not None and b is not None and all(a<(r[1]+r[3])/2<b and all(
                        rules[y][0]-100<=(r[0]+r[2])/2<=rules[y][1]+100 for y in (a,b)) for r in bands[i]):
                    rows[i]=[a,b]
        checks.append(dict(leaf=section['leaf'],rule_y_per_10000=sorted(rules),rule_extents=[[y,*rules[y]] for y in sorted(rules)],
                           date_rows=rows,matched=bool(rows and all(rows)),region_count=sum(map(len,bands))))
    return checks


def local_whole_layout_vote(db, focus, *, diagnostic=False):
    """Translate a checked native page register into an independent whole-page vote."""
    from db.l1_linkage import _paddle_geometry
    from book_layout.runtime import digest
    from kanji_readers.layout.reference_illustrated import english_reference
    from ndl.compare_document_ocr import _figure_audit_frame, _figure_audit_receipt, _figure_patch_pixels, box_iou

    vote = dict(complete=False, picture='unknown', panels=[], links=[], source_links=[], text_layout=None,
                unresolved=[], proofs=[])

    def hold(reason):
        vote['unresolved'].append(reason)
        return vote

    if focus.get('previous_forecast') and focus.get('native_subject_candidates'):
        vote['proofs'].append(dict(kind='paired subject extent comparison',previous=focus['previous_forecast'],
                                   pictures=compare_native_subjects(db,focus,focus['previous_forecast'])))
    if any(s['kind']=='calendar table' for s in focus.get('leaf_sections',())):
        target=focus['target'];layout=_figure_audit_receipt(db,target['layout'])
        row,=[r for r in layout['pages'] if target['address'] in r[1]]
        if (layout['source'],row[0],row[2])!=(target['source'],target['physical_page'],focus['frame']):
            raise ValueError('Calendar check belongs to another physical frame')
        _,native,_=_figure_audit_frame(db,target['source'],row[0],layout,row[2],row[3],native=True)
        vote['proofs'].append(dict(kind='original ruled calendar bands',source=target['source'],
                                   checks=check_calendar_bands(native,focus)))
    if (register:=focus.get('region_register')) and register['holds']:
        vote['unresolved_regions']=register['holds']
        return hold('Retained text regions need an independent reading at their original coordinates')
    if not focus['work'].startswith('book:EnglishReference:') and not focus['target'].get('native_pdf_text'):
        return hold('No local register independently covers all pictures, passage ownership and text order for this work')
    target = focus['target']
    addr = focus['work_id']*10_000+focus['page']
    located = db.execute("""SELECT encode(source,'hex'),encode(text_sha,'hex'),original_page,
        dictionary_shadow.page_text_v1(id) FROM dictionary_shadow.page_locator_v1 WHERE id=%s""",(addr,)).fetchone()
    if (not target.get('whole_page') or not located or target['address']!=addr or target['frame']!=focus['frame']
            or located[:3]!=(target['source'],focus['text_sha256'],target['physical_page']) or not located[1]):
        return hold('Whole page differs from the selected original or OCR')
    source,text_sha,physical,text = located
    text = text or ''
    if hashlib.sha256(text.encode()).hexdigest()!=text_sha:
        return hold('Selected OCR checksum differs')
    layout = _figure_audit_receipt(db,target['layout'])
    matches = [row for row in layout['pages'] if row[0]==physical and addr in row[1] and row[2]==focus['frame']]
    if layout['source']!=source or len(matches)!=1:
        return hold('Whole-page layout does not identify one physical original')
    frame,size=matches[0][2:4]
    if target.get('native_pdf_text'):
        import subprocess
        import xml.etree.ElementTree as ET
        try:return _independent_pdf_text(db,focus,layout,matches[0],text,vote)
        except (OSError,RuntimeError,ValueError,ET.ParseError,subprocess.SubprocessError) as exc:
            return hold('Independent PDF inspection unavailable: '+str(exc)[:160])
    record=db.execute("""SELECT p.page_json::jsonb,i.run_sha FROM catalogue.english_reference_pages p
        JOIN dictionary_shadow.figure_scan_index_v1 i ON i.source=p.sha256 AND i.pilot=%s
          AND i.stage='English reference printed figure source replay' WHERE p.sha256=%s AND p.leaf=%s""",
        (layout['pilot'],source,focus['page']-1)).fetchone()
    if not record:
        return hold('No source-bound whole-page register')
    page,key=record
    saved=_figure_audit_receipt(db,key)
    if ((saved['source'],saved['meta']['work'],saved['meta']['page'],saved['meta']['text_sha'],page['source_image_sha256'])
            !=(source,focus['work'],focus['page'],text_sha,source) or page.get('page_visual_review') is not True):
        return hold('Independent register differs from the exact reviewed page')
    vote['proofs'].append(dict(kind='English reference independent page review',receipt=key,source=source,frame=frame,
        physical_page=physical,layout=target['layout'],register_sha256=digest(page),text_sha256=text_sha))

    census=page.get('image_census',{});coverage=page.get('coverage',{})
    silent=(page.get('review_status')=='reviewed_source_silent' and census.get('reviewed') is True
            and census.get('source_silent') is True and census.get('count')==0
            and not any(page.get(k) for k in ('regions','paragraphs','figures','tables','images','graphics')))
    count=_english_reference_inventory(page)
    full=page.get('review_status')=='single_bounded_source_pass' and count is not None
    front=(page.get('review_status')=='independently_reviewed' and census.get('reviewed') is True
           and census.get('source_silent_for_other_illustrations') is True and census.get('visible_independent_images')==0
           and coverage.get('native_page_pixels_inspected') is True and coverage.get('text_regions_reviewed') is True)
    if not (silent or full or front):
        return hold('Register does not explicitly cover all picture and physical text regions')
    try:
        graph=english_reference(page,dimensions=saved['meta']['physical_dimensions'])
    except (KeyError,ValueError) as exc:
        return hold('Independent register cannot resolve full-page structure: '+str(exc)[:160])
    if graph['holds'] or coverage.get('unreadable_spans'):
        hold('Independent page register records unresolved regions or source relationships')
    if focus.get('source_passages'):
        hold('Supplementary passages lack an independent reading-order and ownership mapping')
    nodes={n['id']:n for n in graph['images']}
    alias={k:p['id'] for k,n in nodes.items() if (p:=nodes.get(n['panel_parent'])) and p['bbox']==n['bbox']}
    images={k:n['bbox'] for k,n in nodes.items() if k not in alias}
    size_native=graph['dimensions']
    if size_native!=saved['meta']['physical_dimensions']:
        return hold('Page dimensions differ from original source replay')
    if not size_native or len(size_native)!=2 or min(size_native)<=0:
        return hold('Register lacks original native dimensions')
    w,h=size_native
    def valid(box):
        return (isinstance(box,(tuple,list)) and len(box)==4 and 0<=box[0]<box[2]<=w and 0<=box[1]<box[3]<=h)
    if (any(n.get('holds') or not valid(n['bbox']) or n['panel_parent'] and n['id'] not in alias for n in nodes.values())
            or len({tuple(b) for b in images.values()})!=len(images)
            or len(images)!=(count if full else 0)):
        return hold('Picture register has unresolved, count-mismatched or compound geometry')
    normalized={k:[round(10000*x/d) for x,d in zip(box,(w,h,w,h),strict=True)] for k,box in images.items()}
    vote['panels']=sorted(normalized.values())
    vote['picture']='present' if images else 'absent'

    regions={r['region_id']:r for r in page['regions']}
    text_regions={k:r for k,r in regions.items() if (r.get('text') or r.get('ocr_witness_text') or '').strip()}
    order=page.get('reading_order_reference',page.get('reading_order',[]))
    if (len(regions)!=len(page['regions']) or len(set(order))!=len(order) or not text_regions.keys()<=set(order)
            or any(not valid(r.get('bbox_px')) for r in text_regions.values())):
        return hold('Independent register does not order and position all text regions')
    span_map={};differences=[]
    for s in focus['spans']:
        start,end=s['offsets']
        if not (0<=start<end<=len(text)) or not s.get('rect'):
            continue
        box=_figure_patch_pixels(size_native,s['rect']); literal=' '.join(text[start:end].split())
        matches=[]
        for k,r in text_regions.items():
            overlap=box_iou(box,r['bbox_px'])
            witness=' '.join((r.get('text') or r.get('ocr_witness_text')).split())
            same=literal==witness
            typography=literal.replace('’',"'")==witness.replace('’',"'")
            if overlap>=.85 or typography and overlap>=.60:
                matches.append((k,same))
        if len(matches)==1 and matches[0][0] not in span_map:
            key,same=matches[0];span_map[key]=s
            if not same:differences.append([s['id'],key])
    if len(span_map)!=len(focus['spans']) or span_map.keys()!=text_regions.keys() or bool(text.strip())!=bool(text_regions):
        hold('The selected OCR does not map uniquely to every independently positioned text region')
    direction='blank' if silent else 'horizontal-ltr' if text_regions else 'unknown'
    vote['text_layout']=dict(direction=direction, primary_order=[span_map[k]['id'] for k in order if k in span_map],
                             positioned=len(span_map),total=len(focus['spans']))
    vote['proofs'].append(dict(kind='independent reading order',region_count=len(text_regions),
        mapped=len(span_map),order_sha256=digest(order),spelling_disputes=differences))

    originals={p['paragraph_id']:p for p in page.get('paragraphs',[])}
    paragraphs={p['id']:p for p in graph['paragraphs']}
    edges={};cited=set()
    for rel in graph['relations']:
        owner=alias.get(rel['image_id'],rel['image_id']);p=paragraphs.get(rel.get('paragraph_id'))
        if (owner not in normalized or not p or p['holds'] or rel.get('holds') or 'start' in rel or 'end' in rel
                or p['review_state']!='source_pixels_checked_in_single_pass'):
            hold('An independent picture relation lacks an exhaustive, unambiguous text span')
            continue
        members=set(originals[p['original_id']].get('region_ids',[]))
        if not members or not members<=span_map.keys():
            hold('A registered owner cannot be mapped onto all its selected OCR spans')
            continue
        cited.add(owner)
        for k in members:
            edges.setdefault(k,set()).add(owner)
    if set(images)!=cited:
        hold('The register does not independently account for every picture’s related passages')
    if images and any(r['kind'] in ('figure_caption','caption','figure_marker','printed_caption','inscription') and k not in edges
                      for k,r in text_regions.items()):
        hold('A source caption, picture marker or inscription lacks a checked owner')
    vote['links']=[dict(offsets=span_map[k]['offsets'],owners=sorted(normalized[i] for i in owners))
                   for k,owners in sorted(edges.items(),key=lambda item:span_map[item[0]]['offsets'])]
    if vote['unresolved'] and not diagnostic:
        return vote
    try:
        _,image,_=_figure_audit_frame(db,source,physical,layout,frame,size,native=True)
        if list(image.size)!=size_native:
            return hold('Native pixels differ from the independent register dimensions')
        paddle,locate=_paddle_geometry();optical=locate(image)
    except (ImportError,OSError,RuntimeError,ValueError) as exc:
        return hold('Native original or independent text geometry unavailable: '+str(exc)[:160])
    lines=[x['box'] for x in optical['lines']]
    registered=[r['bbox_px'] for r in text_regions.values()]
    if (optical['dimensions']!=size_native
            or any(not any(_local_text_overlap(b,r)>=.65 for r in registered) for b in lines)
            or any(not any(_local_text_overlap(b,r)>=.55 for b in lines) for r in registered)):
        hold('Native Paddle and the independently ordered text inventory differ')
    vote['proofs'].append(dict(kind='Paddle geometry on reopened original',model=paddle,lines=len(lines),
        geometry_sha256=digest(optical),native_dimensions=size_native,pixels_sha256=hashlib.sha256(image.tobytes()).hexdigest()))
    vote['complete']=not vote['unresolved'] and direction!='unknown'
    return vote


def local_whole_calibration_frames(db, manifest):
    """Return exact historical local-calibration frames to exclude from fresh draws."""
    return {frame for frame, in db.execute("""SELECT DISTINCT p->>'frame'
        FROM dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 r USING(run_sha)
        CROSS JOIN LATERAL jsonb_array_elements(r.result->'pages') AS rows(p)
        WHERE i.pilot=%s AND i.stage IN ('work local independent whole page calibration v1','work whole page text layout calibration v1')
          AND r.result#>>'{meta,zero_streak_credit}'='true' AND jsonb_typeof(p->'frame')='string'""",(manifest,))}
