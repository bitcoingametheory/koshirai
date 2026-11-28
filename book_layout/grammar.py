"""Learn source sections from prior publisher evidence and independently checked frames."""

from book_layout.runtime import edition_id
from collections import Counter, defaultdict
import re
from statistics import median

from book_layout.runtime import digest

STAGE = 'work publisher grammar calibration v1'
RULE = 'publisher sections and repeat designs'
GLOSSARY_STAGE = 'work publisher glossary row calibration v1'
_TERMINOLOGY = re.compile(r'glossar|terminology|用語|術語', re.I)
_FRONT = re.compile(r'contents|preface|title_page|cover|目次|凡例|序文', re.I)

FUJISHIRO = (edition_id('SHINTO'), edition_id('KOTO'))
_SMITH_SECTIONS = {
    'Preface': r'^[ \t]*はしがき[ \t]*$',
    'Editorial guide': r'^[ \t]*凡例[ \t]*$',
    'Contents': r'^[ \t―ー\-]*(?:次目篇刀[古新]|[古新]刀篇目次)[ \t―ー\-]*$',
    'Index of smiths': r'^[ \t]*(?:引索工刀名著|著名刀工索引)[ \t]*$',
    'Illustrated smith entries': r'^日本刀工[辭辞]典[古新]刀篇|^【[ぁ-ゖ][ー―\-ぁ-ゖ]*】',
    'Colophon': r'^昭和[^\n]{1,24}年[^\n]{1,24}印刷',
}


def smith_section_marks(body):
    """Preserve original running heads, including reversed horizontal contents lettering."""
    marks = []
    for section, pattern in _SMITH_SECTIONS.items():
        match = re.search(pattern, body, re.MULTILINE)
        if match:
            marks.append(dict(kind='publisher section', classification='printed section witness',
                              section=section, literal=match[0], offsets=list(match.span())))
    return marks


def smith_section_sequence(landmarks, pages):
    """Prieto et al. §3.2, adapted to ordered editorial sections with optional transitions.

    Score a page by its observed labels. Keep a section only if all optimal paths agree.
    Unmarked gaps may contain transitions. Covers and back matter can remain unassigned.
    """
    if not pages:
        return []
    labels = [None, *_SMITH_SECTIONS, None]
    witnesses = defaultdict(list)
    for mark in landmarks.values():
        for row in mark.get('candidates', ()):
            if row.get('section') in _SMITH_SECTIONS:
                witnesses[row['address'] % 10000].append(row)
    numbers = list(range(min(pages), max(pages)+1))
    weights = [[int(any(r['section']==s for r in witnesses[p])) for s in labels] for p in numbers]
    def prefix_scores(rows):
        previous = [0]*len(labels)
        scores = []
        for row in rows:
            previous = [max(previous[:i+1])+weight for i,weight in enumerate(row)]
            scores.append(previous)
        return scores
    forward = prefix_scores(weights)
    backward = prefix_scores([row[::-1] for row in reversed(weights)])
    best = max(forward[-1])
    sections = []
    for p, left, right, weight in zip(numbers, forward, reversed(backward), weights):
        winners = [s for s,a,b,c in zip(labels,left,reversed(right),weight) if a+b-c==best]
        if len(winners)!=1 or not winners[0]:
            continue
        title = winners[0]
        if not sections or sections[-1]['title']!=title or sections[-1]['end_page']!=p-1:
            sections.append(dict(page=p,end_page=p,title=title,status='candidate',witnesses=[]))
        sections[-1]['end_page']=p
        sections[-1]['witnesses'].extend([p,r['offsets']] for r in witnesses[p] if r['section']==title)
    return sections


def neutral_text_shape(detections):
    """Mask figure detections and text classes before extracting target-page geometry."""
    boxes = [d[2:6] for d in detections if d[0] != 6]
    counts = [0]*8
    for l,t,r,b in boxes:
        counts[4*int(t+b>=10000)+min(3,(l+r)//5000)] += 1
    n = max(1,len(boxes))
    spread = min(sum(counts[i] for i in (0,1,4,5)),sum(counts[i] for i in (2,3,6,7))) >= 3
    vertical = sum(b-t>2*(r-l) for l,t,r,b in boxes)
    return [round(100*c/n) for c in counts]+[min(100,2*len(boxes)), round(100*vertical/n), int(spread)]


def _section(chapters, page):
    return next((x for x in reversed(chapters) if x['page']<=page), None)


def _nearest(rows, shape):
    if not rows:
        return None
    return min(rows,key=lambda r:(sum(abs(a-b) for a,b in zip(r['shape'],shape)),r['page']))['design']


def _candidate(model,page,shape):
    chapter = _section(model['sections'],page)
    start = chapter['page'] if chapter else None
    anchors = [r for r in model['anchors'] if r['chapter']==start]
    before = next((r for r in reversed(anchors) if r['page']<page), None)
    after = next((r for r in anchors if r['page']>page), None)
    design = None
    if before and after and before['design']==after['design']:
        if before['shape'][-1]==after['shape'][-1]==shape[-1]:
            design = before['design']
    return chapter, design


def fit_publisher_grammar(work, metadata, evidence):
    """Freeze distinct fit/check frames and validate named, contiguous publisher patterns."""
    rows = sorted(evidence,key=lambda x:x['page'])
    if len({r['frame'] for r in rows})!=len(rows) or len({r['page'] for r in rows})!=len(rows):
        raise ValueError('Grammar controls must have distinct original frames and source pages')
    metadata_pages = set(metadata.get('metadata_frames',()))
    held = [r for r in rows if r['frame'] not in metadata_pages and
            int(digest([work,r['frame'],'publisher grammar split v1'])[:8],16)%4==0]
    checks = {r['frame'] for r in held}
    fit = [r for r in rows if r['frame'] not in checks]
    model = dict(work=work, sections=metadata['sections'], anchors=[], supported=[], supported_sections=[])
    for r in fit:
        ch = _section(model['sections'],r['page'])
        model['anchors'].append(dict(page=r['page'],frame=r['frame'],design=r['design'],shape=r['shape'],
                                     chapter=ch['page'] if ch else None))
    assessed=[]
    for r in held:
        ch,design = _candidate(model,r['page'],r['shape'])
        assessed.append(dict(page=r['page'],frame=r['frame'],truth=r['design'],forecast=design,
                             baseline=_nearest(fit,r['shape']),chapter=ch['page'] if ch else None,
                             chapter_truth=r.get('chapter_truth')))
    by_design = defaultdict(list)
    for r in assessed:
        by_design[r['forecast']].append(r)
    model['supported'] = sorted(k for k, group in by_design.items() if k and len(group)>=2 and
                                all(r['truth']==k for r in group))
    for section in model['sections']:
        p=section['page']
        known=[r for r in assessed if r['chapter']==p and r['chapter_truth']]
        if len(known)>=2 and all(r['chapter_truth']==section['kind'] for r in known):
            model['supported_sections'].append(p)
    model['fit_frames'] = [r['frame'] for r in fit]
    return model, assessed


def predict_publisher_grammar(model,page,frame,shape):
    """Apply checked edition rules without admitting this frame's own semantic answers."""
    chapter,design = _candidate(model,page,shape)
    trained=frame in model['fit_frames']
    validated=not trained and design is not None and design in model['supported']
    section_checked=not trained and chapter and chapter['page'] in model['supported_sections']
    sequence={
        'vertical register': ['entry title','commentary'],
        'illustrated smith entries': ['entry heading','classification','profile','illustrations'],
        'glossary definitions': ['term','definition'],
        'illustrated terminology': ['term','definition','diagram'],
        'feature attribution': ['sword feature','attributed school or smith'],
        'plate catalogue': ['illustration','associated source passages'],
        'contents': ['section heading','page reference'],
        'front matter': [],
        'prose': ['heading','prose'],
    }.get(design,[])
    route=None
    if validated and design=='vertical register':
        route='right-to-left leaves' if shape[-1] else 'right-to-left register'
    return dict(section=chapter['title'] if chapter else None,section_validated=bool(section_checked),
                design=design,sequence=sequence,validated=validated,
                route=route,
                hold=None if validated else 'training frame' if trained else 'layout transition or unsupported repetition')


def bound_publisher_grammar(db, target, work, page, frame, detections, pilot):
    from ndl.compare_document_ocr import _figure_audit_receipt
    key=target['publisher_grammar']
    proof=_figure_audit_receipt(db,key)
    meta=proof['meta']
    if (proof['stage'],meta['work'],meta['layout_pilot'])!=(STAGE,work,pilot):
        raise ValueError('Publisher grammar belongs to another work or layout selection')
    if not meta['source_window'][0]<=page<=meta['source_window'][1]:
        raise ValueError('Page lies outside the publisher grammar source window')
    if meta['model']['work']!=work:
        raise ValueError('Publisher grammar model belongs to another work')
    result=dict(predict_publisher_grammar(meta['model'],page,frame,neutral_text_shape(detections)),receipt=key)
    if key_rows:=target.get('publisher_row_grammar'):
        rows=_figure_audit_receipt(db,key_rows)
        if (rows['pilot'],rows['stage'],rows['source'],rows['meta']['work'])!=(proof['pilot'],GLOSSARY_STAGE,key,work):
            raise ValueError('Glossary rows belong to another publisher grammar')
        result['term_definition_model']=rows['meta']['model']
    return result


def chronology_leaves(regions,table=None,original=None):
    """Locate a printed 年代表 heading or repeated era-year cells separately on each leaf."""
    from statistics import median
    table=table or {}
    if table and table.get('source_sha256')!=original:
        raise ValueError('Table geometry belongs to a different original')
    result=[];membership=defaultdict(set);leaf_bands=defaultdict(list);blank=defaultdict(list)
    for band in table.get('bands',[]):
        side=band.get('side',band.get('half'))
        if side not in ('right','left'):continue
        columns=[[c['region_id'] for c in col.get('cells',[]) if c.get('region_id')] for col in band.get('columns',[])]
        for column in columns:
            for rid in column:membership[rid].add(side)
        if band.get('role') in (None,'chronology') and columns and band.get('bbox'):
            leaf_bands[side].append(dict(id=band['id'],bounds=band['bbox'],columns=columns))
        elif band.get('role')=='blank_ruled_band' and band.get('bbox'):
            blank[side].append(band['bbox'])
    positioned=defaultdict(list);conflicts=defaultdict(list)
    for r in regions:
        box=r.get('bbox_xyxy_original_px');literal=(r.get('text_ocr_verbatim') or '').strip()
        if not literal or not box or len(box)!=4:continue
        rid=r['region_id'];side=r.get('page_side');x,y=(box[0]+box[2])/2,(box[1]+box[3])/2
        inside={leaf for leaf,bands in leaf_bands.items() for b in bands for l,t,h,v in [b['bounds']] if l<=x<=h and t<=y<=v}
        sides=inside or membership.get(rid) or {side}
        if len(sides)!=1:continue
        leaf=next(iter(sides))
        if leaf!=side:conflicts[leaf].append(rid)
        positioned[leaf].append((r,literal,box))
    for side in ('right','left'):
        rows=positioned[side]
        title=[r['region_id'] for r,s,_ in rows if s=='年代表']
        if not title:
            glyphs=sorted([(b[1],b,r['region_id'],s) for r,s,b in rows if s in ('年','代','表')])
            if (len(glyphs)==3 and ''.join(s for _,_,_,s in glyphs)=='年代表'
                    and max(b[0] for _,b,_,_ in glyphs)<min(b[2] for _,b,_,_ in glyphs)):
                title=[rid for _,_,rid,_ in glyphs]
        dates=[(r,s,b) for r,s,b in rows if re.search(r'[元一二三四五六七八九十]年[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥]',s)]
        # Requiring three different dates in physically distinct columns excludes a dated signature.
        columns=[]
        for _,_,b in sorted(dates,key=lambda row:row[2][0]):
            if not columns or b[0]>=columns[-1]:
                columns.append(b[2])
        if title or (len(columns)>=3 and len({s for _,s,_ in dates})>=3):
            bands=[]
            height=median(b[3]-b[1] for _,_,b in dates) if dates else 0
            for r,_,b in sorted(dates,key=lambda row:sum(row[2][1::2])):
                y=(b[1]+b[3])/2
                if not bands or y-bands[-1][0]>height:
                    bands.append((y,[]))
                bands[-1][1].append((-(b[0]+b[2]),r['region_id']))
            ordered=[[rid for _,rid in sorted(cells)] for _,cells in bands]
            parents={r['prior_semantic_owner_witness'] for r,_,_ in dates if r.get('prior_semantic_owner_witness')}
            members=[r['region_id'] for r,_,_ in rows if r.get('prior_semantic_owner_witness') in parents]
            result.append(dict(leaf=side,title='年代表',kind='opening' if title else 'calendar table',
                               region_ids=title or [rid for band in ordered for rid in band],date_bands=ordered,
                               member_candidates=members or title,heading_witnesses=sorted(parents),
                               registered_bands=leaf_bands[side],blank_bands=blank[side],changed_leaf_regions=conflicts[side]))
    return result


def calendar_picture_boxes(panels,sections,size,protected=()):
    """Recognize large table detections from multiple source-bound rows on the same leaf."""
    footprints=[]
    for section in sections:
        bands=[b['bounds'] for b in section['registered_bands']]
        if section['kind']=='calendar table' and len(bands)>=2:
            extent=bands+section.get('blank_bands',[])
            footprints.append((bands,[min(b[0] for b in extent),min(b[1] for b in extent),
                                      max(b[2] for b in extent),max(b[3] for b in extent)]))
    removed={}
    for key,box in panels.items():
        x,y,r,b=(v*d/10000 for v,d in zip(box,size*2))
        if any(max(x,l)<min(r,u) and max(y,t)<min(b,v) for l,t,u,v in protected):continue
        area=0;crosses=False
        for bands,(l,t,u,v) in footprints:
            width=max(0,min(r,u)-max(x,l))
            if width:
                crosses|=sum(min(b,band[3])-max(y,band[1])>.5*(band[3]-band[1]) for band in bands)>=2
                area+=width*max(0,min(b,v)-max(y,t))
        if crosses and area>=(r-x)*(b-y)*.78:removed[key]=box
    return removed


def printed_section(lines):
    """Find an explicit heading in positioned OCR; repeated running heads supply one section."""
    kinds = {
        'terminology': r'glossary(?: of [\w -]{1,65})?|(?:sword(?: and appraisal)? )?terminology|用語集?|術語集?',
        'index': r'(?:general |subject |name )?index|索引|人名索引',
        'contents': r'(?:table of )?contents|目次|目録',
        'plates': r'(?:photographic |illustrated )?plates|図版|圖版|押形集',
        'workmanship': r'workmanship(?: of [\w -]{1,65})?|作風',
    }
    candidates=[]
    for sid,raw,box in lines:
        if not box or not raw or len(raw)>120:
            continue
        label=' '.join(raw.split()).strip(' •◇♢◊—–-')
        label=re.sub(r'^(?:chapter|part)\s+(?:[ivxlcdm]+|[0-9]+)[ .:—–-]+','',label,flags=re.I)
        x,y,r,b=box
        if y>3400 and (x<6200 or b-y<=2*(r-x)):
            continue
        for kind,pattern in kinds.items():
            if re.fullmatch(pattern,label,flags=re.I):
                candidates.append((kind,raw.strip(),sid,box))
    return candidates[0] if len(candidates)==1 else None


def _observed_sections(db, manifest, work, frames):
    """Read earlier optical exposures only. Bind the heading to selected OCR offsets and original bytes."""
    result=[];seen=set();active=None
    for page,frame,source,forecast,spans,body in db.execute("""SELECT DISTINCT ON ((e.evidence->>'page')::int)
          (e.evidence->>'page')::int,e.evidence->>'frame',encode(loc.source,'hex'),f.run_sha,
          f.result#>'{meta,spans}',dictionary_shadow.page_text_v1(loc.id)
        FROM registry.events e JOIN ocr_shadow.reader_audit_v1 f ON f.run_sha=e.evidence->>'forecast'
        JOIN dictionary_shadow.page_locator_v1 loc ON loc.id=(f.result#>>'{meta,target,address}')::bigint
          AND encode(loc.text_sha,'hex')=f.result#>>'{meta,text_sha256}'
          AND encode(loc.source,'hex')=f.result#>>'{meta,target,source}'
        WHERE e.kind='figure_layout_cursor' AND e.evidence->>'manifest'=%s AND e.evidence->>'work'=%s
          AND e.evidence->>'action' IN ('checked','qualified') ORDER BY 1,e.id DESC""",(manifest,work)):
        pin=frames.get(page)
        if not pin or (pin['frame'],pin['source'])!=(frame,source) or not body:
            continue
        heading=printed_section((v['id'],body[slice(*v['offsets'])],v.get('rect')) for v in (spans or []))
        if heading:
            seen.add(frame)
        if heading and heading[0]!=active:
            active,title,region,rect=heading
            result.append(dict(page=page,title=title,kind=active,source=source,frame=frame,region=region,
                               rect=rect,forecast=forecast))
    return result, sorted(seen)


def _edition(db,work,frames,manifest=None):
    """Bind volume metadata and original publisher contents independently from target pages."""
    name=work['work']; title=name; refs=[]; summary=''
    check=work.get('check')
    if check:
        row=db.execute('SELECT purpose,output FROM library.results WHERE id=%s',(check,)).fetchone()
        if row and row[0]=='catalogue-edge-reconciliation:'+name:
            summary=row[1].get('summary','');refs.append(check)
    if name.startswith('book:NDL:'):
        row=db.execute('SELECT title FROM catalogue.ndl_volumes WHERE pid=%s',(name.rsplit(':',1)[-1],)).fetchone()
        if row and row[0]:title=row[0]
    sections=[];metadata_frames=[]
    if name.startswith('book:EnglishReference:'):
        design='monograph'
        for leaf,source,page in db.execute("""SELECT leaf,sha256,page_json::jsonb FROM catalogue.english_reference_pages
              WHERE leaf BETWEEN 0 AND 15 ORDER BY leaf"""):
            pin=frames.get(leaf+1)
            if not (pin and pin['source']==source==page.get('source_image_sha256') and page.get('page_visual_review') is True
                    and any(x.get('title')=='CONTENTS' for x in page.get('sections',()))):continue
            title=next((x.get('title') for x in page.get('heading_hierarchy',[]) if x.get('title')),None) or title
            for row in page['regions']:
                match=re.fullmatch(r'Chapter\s+[IVX]+\s+(.+?)\s+(\d+)',row.get('text') or '',re.I)
                if not match:continue
                label,printed=match.groups()
                matches=db.execute('SELECT leaf FROM catalogue.english_reference_pages WHERE label=%s',(printed,)).fetchall()
                if len(matches)!=1 or matches[0][0]+1 not in frames:continue
                kind=('terminology' if _TERMINOLOGY.search(label) else 'workmanship' if 'WORKMANSHIP' in label else 'history')
                sections.append(dict(page=matches[0][0]+1,title=label,kind=kind,
                                     source=source,frame=pin['frame'],region=row['region_id']))
                metadata_frames.append(pin['frame'])
    else:
        if manifest and frames:
            sections,metadata_frames=_observed_sections(db,manifest,name,frames)
        edition=title+' '+summary
        design=('register' if re.search(r'名物帳|famous swords register',edition,re.I) else
                'smith dictionary' if re.search(r'刀工辞典|alphabetical dictionary of smiths',edition,re.I) else 'unknown')
    return dict(title=title,refs=refs,design=design,sections=sorted(sections,key=lambda r:r['page']),
                metadata_frames=sorted(set(metadata_frames)))


def _inventory_keys(db,manifest,name):
    return [key for key, in db.execute("""SELECT i.run_sha FROM dictionary_shadow.figure_scan_index_v1 i
          JOIN ocr_shadow.reader_audit_v1 r USING(run_sha)
          WHERE i.pilot=%s AND i.stage='work whole page layout verdict v1' AND r.result#>>'{meta,work}'=%s ORDER BY i.run_sha""",
          (manifest,name))]


def _paired_controls(db,manifest,name,frames,edition,keys=None):
    from ndl.compare_document_ocr import _figure_audit_receipt
    seen=set()
    for key in keys if keys is not None else _inventory_keys(db,manifest,name):
        doc=_figure_audit_receipt(db,key);meta=doc['meta'];page=meta['page'];pin=frames.get(page)
        if not pin or page in seen or (meta['frame'],meta['source'])!=(pin['frame'],pin['source']):continue
        verdict=doc['pages'][0]; roles=[]; sessions=set(); witnesses=[]
        for role in ('sol','terra'):
            ids=verdict.get('readers',{}).get(role)
            if not ids:break
            value=_figure_audit_receipt(db,ids[0]);m=value['meta'];tel=m['telemetry'];packing=m['packing']
            if ((value['pilot'],value['stage'],m['work'],m['role'],m['forecast'])!=
                    (manifest,'work complete page inventory reader v1',name,role,meta['focus_epoch'])
                    or (packing['source'],packing['frame'])!=(pin['source'],pin['frame']) or not tel.get('session')
                    or tel.get('abstention') or not value['pages'] or not value['pages'][0]['complete']):break
            answer=value['pages'][0];roles.append(answer);sessions.add(tel['session']);witnesses.append(ids[0])
        if len(sessions)!=2 or len({r.get('direction') for r in roles})!=1 or len({len(r['views']) for r in roles})!=1:continue
        v=roles[0];design=None
        if v.get('direction')=='vertical-rtl':
            if v['views']:
                if edition['design']=='smith dictionary' and all(r.get('headings') for r in roles):design='illustrated smith entries'
                else:design='plate catalogue'
            elif edition['design']=='register' and page>=12:design='vertical register'
        if design:
            seen.add(page)
            yield dict(page=page,frame=pin['frame'],shape=pin['shape'],design=design,witnesses=[key,*witnesses])


def _local_controls(db,work,frames,edition):
    for leaf,source,kind,sections,illustrations,key in db.execute("""SELECT p.leaf,p.sha256,
             p.page_json::jsonb->>'page_type',
             jsonb_path_query_array(p.page_json::jsonb,'$.sections[*].title'),
             jsonb_array_length(COALESCE(NULLIF(p.page_json::jsonb->'figures','null'),'[]')),i.run_sha
             FROM catalogue.english_reference_pages p
             JOIN dictionary_shadow.figure_scan_index_v1 i ON i.source=p.sha256 AND i.pilot=%s
             AND i.stage='English reference printed figure source replay'
             WHERE p.page_json::jsonb->>'review_status' IN ('single_bounded_source_pass','independently_reviewed')
             AND (p.page_json::jsonb->>'page_visual_review')::boolean IS TRUE
             AND p.page_json::jsonb->>'source_image_sha256'=p.sha256 ORDER BY p.leaf""",
             (next(iter(frames.values()))['pilot'],)):
        page=leaf+1;pin=frames.get(page)
        if not pin or pin['source']!=source:continue
        kind=kind or ''
        chapter_truth=None
        if _TERMINOLOGY.search(kind) or 'pattern_definitions' in kind:
            design='illustrated terminology' if illustrations else 'glossary definitions'
            chapter_truth='terminology'
        elif re.search(r'feature_and_attribution|attribution_text',kind):
            design='feature attribution'
        elif any(s=='CONTENTS' for s in sections):design='contents'
        elif any(isinstance(s,str) and _FRONT.search(s) for s in sections):design='front matter'
        elif 'grid' in kind or 'diagrams' in kind or 'panels' in kind:design='plate catalogue'
        elif 'prose' in kind:design='prose'
        else:continue
        yield dict(page=page,frame=pin['frame'],shape=pin['shape'],design=design,witnesses=[key],
                   chapter_truth=chapter_truth)


def learn_publisher_grammar(db,manifest,work,frames,*,keys=None,cache_key=None):
    """Publish the one-work shadow grammar and its fit/holdout receipts; never dispatch a reader."""
    from ndl.compare_document_ocr import _figure_review_store
    meta=_edition(db,work,frames,manifest)
    name=work['work']
    evidence=list(_local_controls(db,work,frames,meta) if name.startswith('book:EnglishReference:') else
                  _paired_controls(db,manifest,name,frames,meta,keys))
    model, checks = fit_publisher_grammar(name,meta,evidence)
    trial=dict(controls=len(evidence),checks=len(checks),baseline_correct=sum(r['baseline']==r['truth'] for r in checks),
               candidate_correct=sum(r['forecast']==r['truth'] and r['forecast'] in model['supported'] for r in checks),
               candidate_abstentions=sum(r['forecast'] not in model['supported'] for r in checks),
               baseline_on_supported=sum(r['baseline']==r['truth'] and r['forecast'] in model['supported'] for r in checks))
    source=cache_key or digest([manifest,meta,model,evidence,checks])
    receipt=_figure_review_store(db,manifest,source,STAGE,dict(work=name,model=model,edition=meta,trial=trial,
        layout_pilot=next(iter(frames.values()))['pilot'] if frames else None,
        source_window=[min(frames),max(frames)] if frames else None,zero_streak_credit=True),
        [dict(row,split='fit' if row['frame'] in model['fit_frames'] else 'holdout') for row in evidence]+checks)
    return receipt, trial


def enroll_publisher_grammar(db,manifest,work,receipt):
    """Register only supported independent source rules in the existing revision owner."""
    from book_layout.runtime import Jsonb
    from ndl.compare_document_ocr import _figure_audit_receipt
    proof=_figure_audit_receipt(db,receipt); meta=proof['meta']; model=meta['model']
    if (proof['pilot'],proof['stage'],meta['work'],model['work'])!=(manifest,STAGE,work,work):
        raise ValueError('Publisher grammar input belongs to another source')
    if not (model['supported'] or model['supported_sections']):
        return None
    with db.transaction():
        db.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(f'{manifest}:{work}:{RULE}',))
        prior=db.execute("""SELECT evidence->>'receipt' FROM registry.events WHERE kind='figure_layout_source_rule'
            AND evidence->>'manifest'=%s AND evidence->>'work'=%s AND evidence->>'rule'=%s ORDER BY id DESC LIMIT 1""",
            (manifest,work,RULE)).fetchone()
        if prior:return prior[0]
        db.execute("INSERT INTO registry.events(kind,evidence) VALUES ('figure_layout_source_rule',%s)",
                   (Jsonb(dict(manifest=manifest,work=work,rule=RULE,receipt=receipt,zero_streak_credit=True)),))
    return receipt


def source_publisher_grammar(db,manifest,work,frames):
    """Reuse an evaluation of this exact source, layout selection and available witness set."""
    if not frames:
        return None
    name=work['work']; pilot=next(iter(frames.values()))['pilot']
    local=name.startswith('book:EnglishReference:')
    keys=_inventory_keys(db,manifest,name) if not local else [key for key, in db.execute(
        """SELECT run_sha FROM dictionary_shadow.figure_scan_index_v1 i
            JOIN catalogue.english_reference_pages p ON p.sha256=i.source
            WHERE i.pilot=%s AND i.stage='English reference printed figure source replay' ORDER BY run_sha""",(pilot,))]
    if len(keys)<4:
        return None
    cache_key=digest([STAGE,'printed headings v1',manifest,name,pilot,work.get('check'),keys])
    cached=db.execute("""SELECT run_sha FROM dictionary_shadow.figure_scan_index_v1
                        WHERE pilot=%s AND source=%s AND stage=%s""",(manifest,cache_key,STAGE)).fetchone()
    receipt=cached[0] if cached else learn_publisher_grammar(db,manifest,work,frames,keys=keys,cache_key=cache_key)[0]
    return enroll_publisher_grammar(db,manifest,name,receipt)


def _glossary_columns(rectangles):
    boxes=sorted({tuple(r) for r in rectangles if r and 0<=r[0]<r[2]<=10000 and
                  0<=r[1]<r[3]<=10000 and r[2]-r[0]>2*(r[3]-r[1])},key=lambda r:(r[1],r[0]))
    left=[r for r in boxes if r[2]<=5200 and r[0]+r[2]<10000]
    right=[r for r in boxes if r[0]>=4700 and r[0]+r[2]>=10000]
    return [left,right] if min(len(left),len(right))>=6 else [boxes]


def _glossary_breaks(rectangles):
    for lines in _glossary_columns(rectangles):
        if len(lines)<6:
            continue
        height=median(b-t for _,t,_,b in lines)
        width=median(r-l for l,_,r,_ in lines)
        yield lines, [(n,(b[1]-a[3])/height,abs(b[0]-a[0])/height,(b[2]-b[0])/width)
                      for n,(a,b) in enumerate(zip(lines,lines[1:]),1)]


def glossary_rows(model,page,frame,rectangles):
    """Forecast ordered line-level fields using only neutral source geometry."""
    window=model.get('window')
    if not window or frame in model.get('fit_frames',()) or not window[0]<page<window[1]:
        return []
    low,high=model['gap']
    rows=[]
    for lines,breaks in _glossary_breaks(rectangles):
        starts={n for n,gap,indent,width in breaks if low<=gap<=high and indent<=.18 and .75<=width<=1.16}
        for n in sorted(starts):
            fields=[dict(kind='inline term and definition opening',rect=list(lines[n]))]
            # A line box alone cannot locate the bold term or establish full passage extent.
            for m,gap,indent,_ in breaks[n:]:
                if m in starts or not -.2<=gap<=.43 or indent>.35 or len(fields)>=12:
                    break
                fields.append(dict(kind='candidate definition continuation',rect=list(lines[m])))
            rows.append(dict(fields=fields))
    return rows


def fit_glossary_rows(fit,holdout):
    """Learn a repeated line gap from disjoint historical frames. Keep incomplete rows candidate-only."""
    from book_layout.runtime import box_iou
    if {r['frame'] for r in fit}&{r['frame'] for r in holdout}:
        raise ValueError('A glossary holdout frame overlaps its fit')
    def hits(found,truth):
        pairs=[(a,b) for a in found for b in truth if box_iou(a,b)>=.65]
        counts=Counter(a for a,b in pairs);expected=Counter(b for a,b in pairs)
        return {a for a,b in pairs if counts[a]==expected[b]==1}
    positives=[r for r in fit if r['opening_rects']]
    if len(positives)<2:
        return {}, []
    samples=[]
    for row in positives:
        found=hits(set(map(tuple,row['rects'])),set(map(tuple,row['opening_rects'])))
        samples.extend(gap for lines,breaks in _glossary_breaks(row['rects']) for n,gap,indent,width in breaks
                       if lines[n] in found and indent<=.18 and .75<=width<=1.16)
    if len(samples)<5:
        return {}, []
    # Median limits outliers caused by title spacing. The range is in local line heights.
    middle=median(samples)
    model=dict(window=[min(r['page'] for r in positives),max(r['page'] for r in positives)],
               fit_frames=sorted(r['frame'] for r in fit),
               gap=[round(max(0,middle-.18),3),round(middle+.22,3)])
    results=[]
    for r in holdout:
        found={tuple(q['fields'][0]['rect']) for q in glossary_rows(model,r['page'],r['frame'],r['rects'])}
        truth=set(map(tuple,r['opening_rects']))
        baseline={lines[n] for lines,breaks in _glossary_breaks(r['rects'])
                  for n,gap,indent,width in breaks if gap>.23 and indent<.3 and width>.4}
        matched=len(hits(found,truth));baseline_matched=len(hits(baseline,truth))
        results.append(dict(page=r['page'],frame=r['frame'],truth=len(truth),matched=matched,
                            other=len(found)-matched,baseline_matched=baseline_matched,baseline_other=len(baseline)-baseline_matched,
                            witness=r['witness']))
    return model,results
