"""Resolve proposed picture boundaries, printed folios and publisher geometry."""

from collections import defaultdict


def figure_publisher_frame(db,target,work):
    """Compose the pinned publisher reading, view corrections and inspected signature-list roles."""
    from ndl.compare_document_ocr import _figure_audit_receipt,box_iou
    receipt,_=figure_source_frame(db,target,'publisher_layout','work publisher forecast batch v1')
    batch=_figure_audit_receipt(db,receipt['base_batch'])
    correction=_figure_audit_receipt(db,receipt['correction'])
    if ((batch['stage'],batch['meta']['work'])!=('work publisher spread entry batch v1',work)
            or (correction['stage'],correction['meta']['work'],correction['pilot'])!=
               ('publisher spread photographic edge correction census v1',work,batch['pilot'])):
        raise ValueError('Publisher forecast cites another source or geometry version')
    page=target['address']%10000
    matches=[r for r in batch['pages'] if r[:4]==[page,target['layout'],target['frame'],target['source']]]
    if len(matches)!=1:raise ValueError('Publisher forecast differs from the pinned original scan')
    _,_,frame,source,ruled,carry,headings,views,entries,reading,passages,archive,alternates=matches[0]
    def normalize(box):
        if not (0<=box[0]<box[2]<=960 and 0<=box[1]<box[3]<=742):
            raise ValueError('Publisher view lies outside the original raster')
        return [round(10000*v/d) for v,d in zip(box,(960,742,960,742),strict=True)]
    updates=[r for r in correction['pages'] if r[:2]==[page,frame]]
    corrected=updates[0][3] if updates else views
    if updates and (len(updates)!=1 or updates[0][2]!=views):
        raise ValueError('Publisher geometry correction differs from the original publisher row')
    by_box={tuple(view):entry for view,entry in zip(views,entries,strict=True)}
    view_entries=[]
    for view in corrected:
        entry=by_box.get(tuple(view))
        if entry is None:
            related={e for b,e in by_box.items() if box_iou(view,b)>=.20}
            # New or split views can cross a publisher entry boundary. Leave these open.
            spatial={sum(h[0]>=x for h in headings) for x in (view[0],view[2])}
            entry=next(iter(spatial)) if len(spatial)==1 and (not related or spatial==related) else None
        view_entries.append(entry)
    signatures=receipt['signature_list']
    if signatures:
        proof=_figure_audit_receipt(db,signatures['proof'])
        lists=[w for row in proof['pages'] if row[:2]==[page,frame] and row[3:5]==[archive,reading]
               for w in row[6] if w['entry']==signatures['entry'] and w['primary_offsets']==signatures['primary_offsets']]
        if (proof['stage']!='work publisher signature list and pictured form comparison v1' or proof['meta']['work']!=work
                or len(lists)!=1 or signatures['pictured_form'] not in {v[0] for v in lists[0]['forms']}
                or not any(p[0]==signatures['primary_offsets'] and p[1]==signatures['entry'] for p in passages)):
            raise ValueError('Printed signature list differs from the witnessed entry')
        signatures=dict(signatures,forms=lists[0]['forms'],anchor=lists[0]['anchor'],
                        matched_views=[normalize(views[i]) for i in signatures['zero_based_forecast_views']])
    return dict(views=list(map(normalize,corrected)),view_entries=view_entries,primary_reading=reading,
                archive_reading=archive,primary_roles=passages,archive_roles=alternates,signature_list=signatures,
                markers=headings,ruled_leaves=ruled,previous_entry=carry,base_batch=receipt['base_batch'],
                correction=receipt['correction'])


def figure_panel_groups(boxes, geometry, *, db=None, target=None):
    """Map each original detector box to candidate panels under one frozen geometry rule."""
    from book_layout.runtime import box_iou
    boxes=sorted(set(map(tuple,boxes)))
    if not geometry: return {b:(b,) for b in boxes}
    representatives=[]
    aliases={}
    parts={}
    for box in boxes:
        owner=next((r for r in representatives if 'deduplicate' in geometry and box_iou(r,box)>=.95),None)
        if owner is None:
            representatives.append(box)
            owner=box
        aliases[box]=owner
    def covers(outer,inner):
        return (max(0,min(outer[2],inner[2])-max(outer[0],inner[0]))*
                max(0,min(outer[3],inner[3])-max(outer[1],inner[1]))>=
                .97*(inner[2]-inner[0])*(inner[3]-inner[1]))
    for box in representatives:
        x,y,r,b=box
        area=(r-x)*(b-y)
        nested='nested split' in geometry or 'caption split' in geometry
        def caption_panel(p):
            a,t,c,d=p
            return ('caption split' in geometry and x<=a<c<=r and y<=t<=y+.08*(b-y)
                    and b<d<=b+.16*(b-y) and max(a-x,r-c)>.20*(r-x))
        children=[p for p in representatives if .08*area<=(p[2]-p[0])*(p[3]-p[1])<=.65*area
                  and ((covers(box,p) or caption_panel(p)) if nested else x<=p[0]<p[2]<=r and y<=p[1]<p[3]<=b)
                  ] if nested or 'split' in geometry else []
        if nested:
            children=[p for p in children if not any(q!=p and covers(q,p) and not covers(p,q) for q in children)]
        parts[box]=(tuple(children) if len(children)>=2 and
                    all(box_iou(p,q)<.05 for i,p in enumerate(children) for q in children[i+1:]) else (box,))
    # A partial view can clip either end or side of an otherwise aligned plate.
    # Redirect only to an undivided outline. Descending area resolves chains without cycles.
    complete={}
    area_of=lambda p:(p[2]-p[0])*(p[3]-p[1])
    if 'complete outline' in geometry:
        for p in sorted(representatives,key=area_of,reverse=True):
            if parts[p]!=(p,): continue
            matches=[]
            for outer in representatives:
                if parts[outer]!=(outer,) or not .52<=area_of(p)/area_of(outer)<=.91: continue
                overlaps=[max(0,min(p[i+2],outer[i+2])-max(p[i],outer[i])) for i in (0,1)]
                if overlaps[0]*overlaps[1]>=.96*area_of(p) and any(
                        overlaps[i]>=.92*(max(p[i+2],outer[i+2])-min(p[i],outer[i])) for i in (0,1)):
                    matches.append(complete.get(outer,outer))
            if len(set(matches))==1: complete[p]=matches[0]
    def leaves(box):
        return {complete.get(box,box)} if parts[box]==(box,) else {v for p in parts[box] for v in leaves(p)}
    groups={box:tuple(sorted(leaves(owner))) for box,owner in aliases.items()}
    adjustments={}
    for mode,field,stage in (('aligned print tops','plate_bounds','work pale boundary source batch v1'),
                             ('separate lower captions','plate_bottoms','work printed plate bottom source batch v1'),
                             ('paired photographs','paired_plates','work paired plate source batch v1')):
        if mode not in geometry or not target or not target.get(field): continue
        found,registered=figure_source_frame(db,target,field,stage)
        for i in registered:
            rect,new=found[i]; raw=tuple(rect)
            if raw not in groups: raise ValueError('Optical correction refers to another detector rectangle')
            if field=='plate_bounds':
                if not 0<=new<raw[1] or not 150<=raw[1]-new<=1450: raise ValueError('Invalid aligned top')
                new=[raw[0],new,raw[2],raw[3]]
            elif field=='plate_bottoms':
                if not raw[1]+3000<=new or not 120<=raw[3]-new<=850:
                    raise ValueError('Invalid photographic bottom')
                new=[*adjustments.get(raw,raw)[:3],new]
            elif not (raw[0]-50<=new[0]<new[2]<=raw[2]+50 and raw[1]-50<=new[1]<new[3]<=raw[3]+50):
                raise ValueError('Photographic pair exceeds the calibrated enclosing rectangle')
            adjustments[raw]=tuple(new)
    if adjustments:
        groups={raw:tuple(sorted({adjustments.get(p,p) for p in group})) for raw,group in groups.items()}
    if 'photograph detail aliases' in geometry and target and target.get('plate_details'):
        found,registered=figure_source_frame(db,target,'plate_details','work photograph detail source batch v1')
        panels=set().union(*groups.values())
        details={}
        for i in registered:
            raw_detail,raw_outer,status=found[i]
            detail,outer=tuple(raw_detail),tuple(raw_outer)
            if (status not in ('exposed continuity','unverified continuity prediction')
                    or detail not in panels or outer not in panels or not covers(outer,detail)
                    or not .25<=(detail[2]-detail[0])/(outer[2]-outer[0])<=.75
                    or outer[3]-detail[3]<650 or (detail in details and details[detail]!=outer)):
                raise ValueError('Photograph detail evidence differs from the current panels')
            details[detail]=outer
        if set(details).intersection(details.values()):
            raise ValueError('Photograph detail cannot be its own enclosing print or alias through another detail')
        groups={raw:tuple(sorted({details.get(p,p) for p in group})) for raw,group in groups.items()}
    if 'contained photographic edges' in geometry and target and target.get('print_edges'):
        found,registered=figure_source_frame(db,target,'print_edges','work contained print edge batch v1')
        panels={p for parts in groups.values() for p in parts}
        expanded={}
        for index in registered:
            old,new=map(tuple,found[index])
            delta=[(b-a)*(1 if i>=2 else -1) for i,(a,b) in enumerate(zip(old,new))]
            if (len(old)!=4 or len(new)!=4 or any(v<0 or v>10000 for v in new)
                    or sum(v>0 for v in delta)!=1 or any(v<0 or v>110 for v in delta) or old in expanded):
                raise ValueError('Optical edge must expand exactly one side by a bounded distance')
            if old in panels: expanded[old]=new
        safe={old:new for old,new in expanded.items() if not any(
            box_iou(old,p)==0 and box_iou(new,expanded.get(p,p))>0 for p in panels)}
        groups={raw:tuple(sorted({safe.get(p,p) for p in parts})) for raw,parts in groups.items()}
    return groups


def figure_source_frame(db,target,field,stage):
    """Restore this physical scan's optical observations from its immutable source batch."""
    from ndl.compare_document_ocr import _figure_audit_receipt
    doc=_figure_audit_receipt(db,target[field])
    rows=[row for row in doc['pages'] if row[1:4]==[target['layout'],target['physical_page'],target['frame']]
          and target['address']%10000 in row[0]]
    if doc['stage']!=stage or len(rows)!=1: raise ValueError('Optical evidence differs from the frozen original frame')
    return rows[0][4:]


def figure_geometry_feedback(focus, decision):
    """Activate only modes that reproduce an independently proposed repair in this work."""
    from book_layout.runtime import box_iou
    if decision.get('geometry')!='source-reopened proposal' or not decision.get('boxes'):
        return set()
    raw=tuple(focus['target']['rect'])
    boxes=list(map(tuple,focus['panels'].values()))
    proposed=decision['boxes']
    modes=set()
    for split in ('split','nested split','caption split') if len(proposed)>1 else ():
        candidates=figure_panel_groups(boxes,['deduplicate',split])[raw]
        matches=[{i for i,p in enumerate(proposed) if box_iou(c,p)>=.85} for c in candidates]
        if len(candidates)==len(proposed) and all(len(s)==1 for s in matches) and len(set.union(*matches))==len(proposed):
            modes.add(split)
            break
    if any(sum(box_iou(p,b)>=.95 for b in boxes)>=2 for p in proposed):
        modes.add('deduplicate')
    if len(proposed)==1 and box_iou(raw,proposed[0])<.90:
        outlines=figure_panel_groups(boxes,['deduplicate','split','complete outline'])[raw]
        if len(outlines)==1 and box_iou(outlines[0],proposed[0])>=.95:
            modes.add('complete outline')
    return modes


def figure_printed_folios(spans,text):
    """Read positioned digit strings at the foot of each outer margin on a scanned spread."""
    digits=str.maketrans('〇一二三四五六七八九','0123456789')
    for s in spans:
        box=s['rect']
        if box and box[1]>=6500 and (box[2]<1900 or box[0]>8200):
            word=text[slice(*s['offsets'])].strip().translate(digits)
            if 1<=len(word)<=4 and word.isdecimal():
                yield 'left' if box[2]<1900 else 'right',int(word),box


def figure_folio_boxes(boxes,folios,page,model):
    """The candidate must coincide with the expected printed numeral or its narrow margin column."""
    from book_layout.runtime import box_iou
    excluded=set()
    for side,value,b in folios:
        if side not in model or value!=2*page+model[side]: continue
        x,y=(b[0]+b[2])/2,(b[1]+b[3])/2
        for p in boxes:
            if box_iou(p,b)>=.75 or (p[2]-p[0]<=220 and p[1]<3500 and
                    p[0]<=x<=p[2] and p[1]<=y<=p[3] and abs(p[3]-b[3])<=160):
                excluded.add(tuple(p))
    return excluded


def figure_learn_folios(db,work,history,heldout):
    """Require a repeated pagination offset and two independently observed non-picture targets."""
    from book_layout.forecast import figure_layout_forecast
    from ndl.compare_document_ocr import _figure_audit_receipt
    counts=defaultdict(set)
    samples=[]
    for e in history:
        if e['action']!='checked' or e['frame'] in heldout: continue
        report=_figure_audit_receipt(db,e['proof'])
        if report['stage']!='work figure layout sample v1': continue
        f=_figure_audit_receipt(db,e['forecast'])['meta']
        text=db.execute('SELECT dictionary_shadow.page_text_v1(%s)',(f['target']['address'],)).fetchone()[0] or ''
        marks=list(figure_printed_folios(f['spans'],text))
        picture=report['meta'].get('sample_picture',{}).get('picture')
        if not marks and picture=='no picture':
            stage,=db.execute('SELECT stage FROM dictionary_shadow.figure_scan_index_v1 WHERE run_sha=%s',(f['target']['layout'],)).fetchone()
            raw=figure_layout_forecast(db,work,f['target'],stage,'registered','folio calibration',True)
            marks=list(figure_printed_folios(raw['spans'],text))
        for side,num,b in marks: counts[side,num-2*f['page']].add(f['frame'])
        samples.append((e['proof'],f['frame'],f['page'],f['target']['rect'],marks,picture))
    model={}
    for (side,offset),frames in counts.items():
        total=set().union(*(v for (s,_),v in counts.items() if s==side))
        if len(frames)>=3 and len(frames)>=.8*len(total):
            if side in model: return {},[]
            model[side]=offset
    matched=[(proof,frame,picture) for proof,frame,p,rect,marks,picture in samples
             if figure_folio_boxes([rect],marks,p,model)]
    negative={frame:proof for proof,frame,picture in matched if picture=='no picture'}
    if len(negative)>=2 and not any(picture=='picture present' for _,_,picture in matched):
        return model,sorted(negative.values())
    return {},[]


def native_subject_candidates(db,work,page,source,panels,size):
    """Propose lateral extensions where one retained full-height subject encloses a narrow view."""
    from book_layout.runtime import digest
    shapes=defaultdict(list)
    for rid,record in db.execute("""SELECT id,body_json::jsonb FROM ndl.image_regions
            WHERE pid=%s AND koma=%s AND source_sha256=%s ORDER BY id""",(work.rsplit(':',1)[1],page,source)):
        if record.get('source',{}).get('sha256')!=source:raise ValueError('Native picture refers to another original')
        box=record.get('bbox_native')
        if not box or len(box)!=4 or not (0<=box[0]<box[2]<=size[0] and 0<=box[1]<box[3]<=size[1]):continue
        rect=tuple(round(v*10000/d) for v,d in zip(box,size*2))
        shapes[rect].append([rid,digest(record)])
    def area(a,b):
        return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    result={}
    for key,c in panels.items():
        w,h=c[2]-c[0],c[3]-c[1]
        if h<2*w:continue
        matches=[s for s in shapes if 1.10*w<=s[2]-s[0]<=2.45*w and max(abs(c[1]-s[1]),abs(c[3]-s[3]))<=.10*h
                 and area(s,c)>=.82*w*h]
        if len(matches)!=1:continue
        s=matches[0];union=[min(c[0],s[0]),min(c[1],s[1]),max(c[2],s[2]),max(c[3],s[3])]
        if any(area(union,b)-area(c,b)>.02*area(b,b) for b in [*shapes,*map(tuple,panels.values())] if b!=s and b!=tuple(c)):continue
        result[key]=dict(before=c,proposed=union,native=list(s),witnesses=shapes[s])
    return result
