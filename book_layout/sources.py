"""Load one work's page frames, authorized reading routes and registered layout rules."""
from book_layout.runtime import edition_id
from collections import defaultdict
import re
from time import monotonic
from itertools import groupby

from book_layout.runtime import Jsonb, digest
from book_layout.grammar import GLOSSARY_STAGE, RULE, STAGE, neutral_text_shape, predict_publisher_grammar, source_publisher_grammar
from book_layout.grammar import FUJISHIRO, chronology_leaves, smith_section_marks, smith_section_sequence
from book_layout.learning import _page_family_signal, _work_page_families
from book_layout.sampling import DISCOVERY_STAGE, NUMBERED_HEADINGS, source_discovery_census
from book_layout.text_layout import FOLIO_MARGIN_RULE, FOLIO_MARGIN_STAGE

_STRUCTURE = re.compile(r'(?:table of contents|contents|目次|目録|glossary(?: of [\w -]{1,65})?|terminology|用語集?|術語集?|(?:general |subject |name )?index|人名索引|索引|(?:photographic |illustrated )?plates|図版|圖版|押形集)', re.I)
_CHAPTER = re.compile(r'(?:chapter|part(?![a-z]))(?:\s*[ivxlcdm0-9]+)?(?:\s*[:. —–-]+\s*|\s+)?(.*)|第[一二三四五六七八九十百〇零0-9]+[章篇部節].*', re.I)
_FOLIO = re.compile(r'(?:\s+|[.・…]{2,}\s*)([0-9]{1,4}|[ivxlcdm]{1,8})\s*$', re.I)


def _numbered_heading(text):
    from book_layout.runtime import printed_number as _number
    japanese=re.match(r'第([〇零一二三四五六七八九十0-9]+)([章部篇])',text)
    if japanese:
        try:return ('chapter' if japanese[2]=='章' else 'part'),int(_number(japanese[1]))
        except (ValueError, ArithmeticError):return None
    english=re.match(r'(chapter|part)\s+([0-9]+|X{0,3}(?:IX|IV|V?I{0,3}))\b',text,re.I)
    if english and (n:=english[2].upper()):
        values=[{'X':10,'V':5,'I':1}[ch] for ch in n] if not n.isdecimal() else []
        return english[1].lower(),sum(-x if x<y else x for x,y in zip(values,[*values[1:],0])) if values else int(n)


def _structural_lines(body):
    """Bounded OCR candidates; typography alone cannot prove an opening."""
    lines=[];offset=0
    for line in body.splitlines(keepends=True):
        raw=line.rstrip('\r\n'); literal=raw.strip()
        start=offset+len(raw)-len(raw.lstrip());offset+=len(line)
        if literal and len(literal)<=120:lines.append((literal,start,start+len(literal)))
    dense=sum(bool(_FOLIO.search(line)) for line,_,_ in lines)>=5
    found=[]
    for literal,start,end in lines:
        folio=_FOLIO.search(literal)
        if folio and re.fullmatch(r'(?:chapter|part)',literal[:folio.start()].strip(),re.I):folio=None
        label=literal[:folio.start()].rstrip(' .・…') if folio else literal
        match=_CHAPTER.fullmatch(label)
        chapter=bool(match and (match.group(1) is None or not match.group(1) or match.group(1).isupper()))
        named=bool(_STRUCTURE.fullmatch(label))
        if not (chapter or named) or label.casefold() in ('chapter','part') and not _numbered_heading(literal):continue
        found.append(dict(kind='chapter' if chapter else 'structural label',
                          classification='contents listing candidate' if folio or (dense and label.casefold() not in ('contents','table of contents','目次','目録')) else 'opening or running heading candidate',
                          literal=literal,offsets=[start,end],printed_folio=folio.group(1) if folio else None))
        if len(found)>=12:break
    ordinals=defaultdict(set)
    for row in found:
        if tag:=_numbered_heading(row['literal']):ordinals[tag[0]].add(tag[1])
    for row in found:
        tag=_numbered_heading(row['literal'])
        if tag and (len(ordinals[tag[0]])>1 or re.search(r'[…⋯・.]{2,}',row['literal'])):
            row['classification']='contents listing candidate'
    return found


def _source_structural_landmarks(db,work,layouts):
    """Inspect selected OCR across the edition, including pages without geometry."""
    frames={address:frame for _,_,_,_,address,frame,_ in layouts}
    wid=work['work_id'];landmarks={}
    for address,source,reading,text_sha,body in db.execute("""SELECT id,encode(source,'hex'),encode(reading,'hex'),
            encode(text_sha,'hex'),dictionary_shadow.page_text_v1(id)
        FROM dictionary_shadow.page_locator_v1 WHERE id BETWEEN %s AND %s ORDER BY id""",
        (wid*10000+1,wid*10000+9999)):
        if not body:continue
        rows=_structural_lines(body)
        if work['work'] in FUJISHIRO:
            rows.extend(smith_section_marks(body))
        if not rows:continue
        for row in rows:
            row.update(edition=work['work'],address=address,source=source,reading_sha256=reading,text_sha256=text_sha)
        key=frames.get(address,'address:'+str(address))
        landmarks[key]=dict(title='Printed structural label (candidate)',candidates=rows)
    return landmarks


def _merge_structural_landmarks(landmarks,mechanical):
    for frame,value in mechanical.items():
        if frame in landmarks:landmarks[frame]['candidates']=value['candidates']
        else:landmarks[frame]=value


def _candidate_section_spans(landmarks):
    """Bound repeated running heads and consecutive numbered openings from this edition."""
    headings=defaultdict(list)
    listings=defaultdict(list);openings=defaultdict(list)
    for item in landmarks.values():
        for row in item.get('candidates',()):
            tag=_numbered_heading(row['literal'])
            if tag:
                if row['classification']=='contents listing candidate':listings[tag].append(row['address'])
                else:openings[tag[0]].append((row['address'],tag[1],row))
            elif row['classification']=='opening or running heading candidate' and row['kind']!='chapter':
                headings[row['literal'].casefold()].append(row)
    spans=[]
    for rows in headings.values():
        pages={row['address']:row for row in rows}
        for _,same in groupby(enumerate(sorted(pages)),key=lambda x:x[1]-x[0]):
            run=[p for _,p in same]
            if len(run)>=2:spans.append(dict(page=run[0]%10000,end_page=run[-1]%10000,title=pages[run[0]]['literal'],status='candidate'))
    for unit,rows in openings.items():
        runs=[list(same) for _,same in groupby(sorted(rows,key=lambda r:r[:2]),key=lambda r:r[1])]
        for i,(run,following) in enumerate(zip(runs,runs[1:])):
            start,n,row=run[0];stop,m,next_row=following[0]
            if m!=n+1 or stop-run[-1][0]<2:continue
            contents=[min((a for a in listings[unit,k] if a<p),default=None) for k,p in ((n,start),(m,stop))]
            third=(i>0 and runs[i-1][0][1]==n-1) or (i+2<len(runs) and runs[i+2][0][1]==m+1)
            if not (all(contents) or third):continue
            spans.append(dict(page=start%10000,end_page=stop%10000-1,kind=unit,title=row['literal'],ordinal=n,status='candidate',
                witnesses=[[p,r['offsets']] for p,r in ((start,row),(stop,next_row))],contents_addresses=contents))
    parts=sorted(r['page'] for r in spans if r.get('kind')=='part')
    for row in spans:
        if row.get('kind')=='chapter':
            row['end_page']=min([row['end_page'],*[p-1 for p in parts if p>row['page']]])
    return spans


def _edition_sections(db,work,layouts,sections,landmarks):
    """Resolve printed contents references against this edition's folios and selected OCR."""
    _merge_structural_landmarks(landmarks,_source_structural_landmarks(db,work,layouts))
    if work['work'] in FUJISHIRO:
        ordered=smith_section_sequence(landmarks,[address%10000 for *_,address,frame,det in layouts])
        if ordered:return ordered
    if not work['work'].startswith('book:EnglishReference:'):
        return [*sections,*[s for s in _candidate_section_spans(landmarks) if not any(
            k['page']<=s['end_page'] and s['page']<=k.get('end_page',k['page']) for k in sections)]]
    wid=work['work_id'];frames={address%10000:frame for _,_,_,_,address,frame,_ in layouts}
    by_folio=defaultdict(list)
    for page,folio,body,sha in db.execute("""SELECT n.leaf+1,n.label,dictionary_shadow.page_text_v1(l.id),encode(l.text_sha,'hex')
            FROM catalogue.english_reference_pages n JOIN dictionary_shadow.page_locator_v1 l ON l.id=%s+n.leaf+1
            AND n.sha256=encode(l.source,'hex') WHERE n.label ~ '^[0-9]+$'""",(wid*10000,)):
        by_folio[folio].append((page,body or '',sha))
    headings=defaultdict(list)
    norm=lambda v:' '.join(v.casefold().split())
    for leaf,source,regions in db.execute("""SELECT n.leaf,n.sha256,n.page_json::jsonb->'regions'
            FROM catalogue.english_reference_pages n JOIN dictionary_shadow.page_locator_v1 l ON l.id=%s+n.leaf+1
            AND n.sha256=encode(l.source,'hex') WHERE n.leaf<16 AND n.page_json::jsonb->>'page_visual_review'='true'
            AND n.page_json::jsonb->'sections' @> '[{"title":"CONTENTS"}]' ORDER BY n.leaf""",(wid*10000,)):
        frame=frames.get(leaf+1)
        if not frame:continue
        printed=[(r.get('text') or '',[r['region_id']]) for r in regions if r.get('region_id')]
        # Some editions split chapter numeral, title and page reference into separate printed regions.
        pieces=[r for r in regions if r.get('region_id','').startswith('chapter_') and r.get('text')]
        if pieces:printed.append((' '.join(r['text'] for r in pieces),[r['region_id'] for r in pieces]))
        for line,ids in printed:
            m=re.fullmatch(r'(.+?)\s+(\d{1,3})',line.strip())
            if not m or len(by_folio[m[2]])!=1:continue
            title=m[1].strip(' .·…');chapter=re.fullmatch(r'chapter\s+([ivxlcdm]+)\s+(.+)',title,re.I)
            page,body,sha=by_folio[m[2]][0]
            anchor=dict(page=page,printed_folio=m[2],contents_page=leaf+1,source=source,frame=frame,regions=ids)
            if chapter:
                headings[page].append(dict(anchor,title=chapter[2],chapter=chapter[2],kind='chapter',status='printed contents'))
                continue
            if len(title)<4:continue
            matches=[z for z in re.finditer(r'[^\r\n]+',body) if norm(z[0])==norm(title)]
            if len(matches)!=1:continue
            z=matches[0]
            headings[page].append(dict(anchor,title=title,kind='section',status='contents and selected heading',
                                       opening_text_sha256=sha,opening_offsets=[z.start(),z.end()]))
    structure=[];chapter=None
    for page,rows in sorted(headings.items()):
        parent=next((r for r in rows if r['kind']=='chapter'),None)
        if parent:
            rest=[r for r in rows if r is not parent]
            if rest:parent=dict(parent,starts=rest)
            structure.append(parent);chapter=parent['title']
        else:
            # Multiple subentries beginning on the same page have no unique whole-page boundary.
            labels={norm(r['title']) for r in rows}
            if labels=={'glossary'}:chapter=None
            if len(labels)==1:structure.append(dict(rows[0],chapter=chapter))
            elif rows:structure.append(dict(page=page,title=None,chapter=chapter,starts=rows,status='several entries on page'))
    if not structure:return sections or _candidate_section_spans(landmarks)
    for row,following in zip(structure,structure[1:]):row['end_page']=following['page']-1
    last=structure[-1];last['end_page']=last['page']
    if norm(last.get('title') or '')=='glossary':
        # Learn the repeated term/definition lines from the printed glossary opening.
        row=re.compile(r'^[a-z][a-z -]{1,27} +(A |An |The |[A-Z][a-z]+ )')
        pages={p:(body,sha) for group in by_folio.values() for p,body,sha in group}
        hits=lambda body:sum(bool(row.match(line)) for line in body.splitlines())
        threshold=max(4,hits(pages[last['page']][0])//2)
        evidence=[]
        for page in range(last['page']+1,max(pages)+1):
            if page not in pages:break
            body,sha=pages[page];count=hits(body)
            if count<threshold:break
            evidence.append([page,count,sha])
        if evidence:structure.append(dict(page=evidence[0][0],end_page=evidence[-1][0],title='Glossary',
            status='candidate',opening_page=last['page'],minimum_definition_lines=threshold,line_counts=evidence))
    return structure


def _source_layout_rows(db,pilot,wid,*,with_size=False):
    for source,stage,layout,rows in db.execute("""SELECT i.source,i.stage,i.run_sha,r.result->'pages'
        FROM dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 r USING(run_sha)
        WHERE i.pilot=%s AND i.stage ~ '^NDL layout pages [0-9]+ [0-9]+$' AND i.source IN
        (SELECT encode(source,'hex') FROM dictionary_shadow.page_locator_v1 WHERE id BETWEEN %s AND %s)
        ORDER BY i.source,i.stage""",(pilot,wid*10000+1,wid*10000+9999)):
        for physical,addresses,frame,size,det,_ in rows:
            selected=[a for a in addresses if a//10000==wid]
            for address in sorted(selected) if with_size else sorted(selected)[:1]:
                row=(source,stage,layout,physical,address,frame,det)
                yield (*row,size) if with_size else row


def _source_characters(db,wid):
    return dict(db.execute("""SELECT id,COALESCE(length(dictionary_shadow.page_text_v1(id)),0)
        FROM dictionary_shadow.page_locator_v1 WHERE id BETWEEN %s AND %s""",
        (wid*10000+1,wid*10000+9999)))


def _discovery_evidence(db,manifest,name,candidates,grammar):
    from ndl.compare_document_ocr import _figure_audit_receipt
    sections=[];landmarks={};designs={};earlier=set();glossary_key=None
    if not grammar:
        return sections,landmarks,designs,earlier,glossary_key
    proof=_figure_audit_receipt(db,grammar)
    if (proof['pilot'],proof['stage'],proof['meta']['work'])!=(manifest,STAGE,name):
        raise ValueError('Publisher grammar belongs to another edition')
    model=proof['meta']['model'];supported=model['supported_sections']
    sections=[s if s['page'] in supported else dict(page=s['page'],title=None) for s in model['sections']]
    observed={r['frame']:r['design'] for r in proof['pages'] if r.get('design') in model['supported']}
    for frame,(page,det,_) in candidates.items():
        prediction=predict_publisher_grammar(model,page,frame,neutral_text_shape(det))
        if prediction['validated']:
            designs[frame]=(prediction['design'],prediction['route'])
        elif frame in observed:
            designs[frame]=(observed[frame],None)
    for s in model['sections']:
        if s.get('source') and not s.get('forecast'):
            landmarks.setdefault(s['frame'],dict(title='Contents',source=s['source'],regions=[]))['regions'].append(s['region'])
    earlier.update(proof['meta']['edition']['metadata_frames'])
    earlier.update(r['frame'] for r in proof['pages'])
    glossary=db.execute("""SELECT run_sha FROM dictionary_shadow.figure_scan_index_v1
        WHERE pilot=%s AND source=%s AND stage=%s""",(manifest,grammar,GLOSSARY_STAGE)).fetchone()
    if glossary:
        glossary_key=glossary[0];rows=_figure_audit_receipt(db,glossary_key)
        if (rows['pilot'],rows['stage'],rows['source'],rows['meta']['work'])!=(manifest,GLOSSARY_STAGE,grammar,name):
            raise ValueError('Glossary controls belong to another edition or grammar')
        earlier.update(r['frame'] for r in rows['pages'])
        first,last=rows['meta']['model']['window']
        for r in rows['pages']:
            if first<=r['page']<=last and (r['split']=='fit' or r.get('truth',0)>0):
                landmarks.setdefault(r['frame'],dict(title='Term and definition (candidate)',receipt=glossary_key,page=r['page']))
    return sections,landmarks,designs,earlier,glossary_key


def _select_discovery(db,manifest,pilot,work,census,grammar,frames):
    name=work['work']
    selected=db.execute("""SELECT evidence->>'receipt' FROM registry.events WHERE kind='figure_layout_pattern_census'
        AND evidence->>'manifest'=%s AND evidence->>'work'=%s ORDER BY id DESC LIMIT 1""",(manifest,name)).fetchone()
    if not selected or selected[0]!=census:
        db.execute("""INSERT INTO registry.events(kind,evidence) VALUES('figure_layout_pattern_census',%s)""",
            (Jsonb(dict(manifest=manifest,work=name,layout_pilot=pilot,receipt=census,grammar=grammar,frames=frames,
                       declared_pages=work['stats']['pages'],geometry='present' if frames else 'no selected geometry')),))


def _selected_discovery(db,manifest,pilot,names):
    if not names:
        return {}
    return dict(db.execute("""SELECT s.work,(r.result#>>'{meta,frames}')::int FROM (
        SELECT DISTINCT ON (evidence->>'work') evidence->>'work' AS work,evidence->>'receipt' AS receipt
        FROM registry.events WHERE kind='figure_layout_pattern_census' AND evidence->>'manifest'=%s
        AND evidence->>'work'=ANY(%s) ORDER BY evidence->>'work',id DESC) s
        JOIN ocr_shadow.reader_audit_v1 r ON r.run_sha=s.receipt
        WHERE r.result->>'stage'=%s AND r.result->>'pilot'=%s AND r.result#>>'{meta,layout_pilot}'=%s
        AND r.result#>>'{meta,work}'=s.work AND (s.work<>ALL(%s) OR
            jsonb_path_exists(r.result#>'{meta,landmarks}', '$.*.candidates[*] ? (@.kind == "publisher section")'))
        AND (r.result#>>'{meta,numbered_headings}'=%s OR NOT
            jsonb_path_exists(r.result#>'{meta,landmarks}', '$.*.candidates[*] ? (@.kind == "chapter")'))""",
        (manifest,names,DISCOVERY_STAGE,manifest,pilot,list(FUJISHIRO),NUMBERED_HEADINGS)))


def prepare_discovery_censuses(db,manifest,pilot,limit=12,*,seconds=30):
    """Resume the next mechanical censuses in original rank order, with one source per transaction."""
    from psycopg.errors import QueryCanceled
    from ndl.compare_document_ocr import _figure_audit_receipt

    if type(limit) is not int or not 0<=limit<=256 or not 0<seconds<=120:
        raise ValueError('Census batch needs 0–256 works and at most 120 seconds')
    started=monotonic()
    roster=sorted(_figure_audit_receipt(db,manifest)['pages'],key=lambda w:(w['rank'],w['work_id']))
    if limit and not db.execute("""SELECT 1 FROM dictionary_shadow.figure_scan_index_v1
            WHERE pilot=%s AND stage ~ '^NDL layout pages [0-9]+ [0-9]+$' LIMIT 1""",(pilot,)).fetchone():
        raise ValueError('No selected page layouts exist for this pilot')
    selected=_selected_discovery(db,manifest,pilot,[w['work'] for w in roster])
    prepared=[];contended=0
    for work in roster:
        name=work['work'];wid=work['work_id'];remaining=seconds-(monotonic()-started)
        if len(prepared)>=limit or remaining<=0:
            break
        if name in selected:
            continue
        try:
            with db.transaction():
                db.execute("SELECT set_config('statement_timeout',%s,true)",(f'{max(1,int(remaining*1000))}ms',))
                locked,=db.execute('SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0))',
                                    ('pattern census '+manifest+name,)).fetchone()
                if not locked:
                    contended+=1
                    continue
                existing=_selected_discovery(db,manifest,pilot,[name])
                if existing:
                    selected.update(existing)
                    continue
                grammar=db.execute("""SELECT evidence->>'receipt' FROM registry.events WHERE kind='figure_layout_source_rule'
                    AND evidence->>'manifest'=%s AND evidence->>'work'=%s AND evidence->>'rule'=%s ORDER BY id DESC LIMIT 1""",
                    (manifest,name,RULE)).fetchone()
                key=grammar[0] if grammar else None
                layouts=list(_source_layout_rows(db,pilot,wid));characters=_source_characters(db,wid) if layouts else {}
                candidates={frame:(address%10000,det,characters.get(address,0))
                            for _,_,_,_,address,frame,det in layouts}
                sections,landmarks,designs,_,_=_discovery_evidence(db,manifest,name,candidates,key)
                sections=_edition_sections(db,work,layouts,sections,landmarks)
                remaining=seconds-(monotonic()-started)
                if remaining<=0:
                    break
                db.execute("SELECT set_config('statement_timeout',%s,true)",(f'{max(1,int(remaining*1000))}ms',))
                census,patterns=source_discovery_census(db,manifest,pilot,name,candidates,sections,landmarks,designs)
                _select_discovery(db,manifest,pilot,work,census,key,len(patterns))
            selected[name]=len(patterns)
            prepared.append(dict(work=name,rank=work['rank'],receipt=census,frames=len(patterns)))
        except QueryCanceled:
            break
    return dict(manifest=manifest,layout_pilot=pilot,prepared=prepared,contended=contended,
                seconds=round(monotonic()-started,3),works=len(roster),ready=len(selected),pending=len(roster)-len(selected),
                no_geometry=sum(n==0 for n in selected.values()),distinct_frames=sum(selected.values()),
                declared_pages=sum(w['stats']['pages'] for w in roster))


def load_source_frames(db, work, manifest, pilot, plan_key, eligible, named, by_source_local, earlier, *, whole):
    from ndl.compare_document_ocr import _figure_audit_receipt

    name, wid = work['work'], work['work_id']
    allowed=None if name in eligible and name not in named else set(named.get(name,()))
    pool={};families_input={};grammar_input={};discovery_input={};source_layouts=[]
    bounds=defaultdict(dict);geometry_refs={}
    stages={'registered passage aliases':('work registered passage alias calibration v1',None),
            'registered external captions':('work registered external caption source calibration v1',None),
            'aligned print tops':('work pale boundary source census v1','plate_bounds'),
            'photograph detail aliases':('work photograph detail source census v1','plate_details'),
            'contained photographic edges':('work contained print edge source census v1','print_edges'),
            'separate lower captions':('work printed plate bottom source census v1','plate_bottoms'),
            'paired photographs':('work paired plate source census v1','paired_plates'),
            'photographed inscription':('work tonal plate source census v1','tonal_plates'),
            'separate inscription panels':('work tonal plate source census v1','tonal_plates'),
            'lower plate captions':('work tonal plate source census v1','tonal_plates'),
            'archived source OCR':('work archived OCR source census v1','archived_passages'),
            'caption endpoints':('work archived OCR source census v1','archived_passages'),
            'separate printed quotations':('work archived OCR source census v1','archived_passages'),
            'printed quotation heading':('work printed quotation heading source census v1','quotation_headings')}
    if whole:
        stages[RULE]=(STAGE,None)
        stages['verified edition branch repairs']=('work tested edition branch repairs v1',None)
        stages['publisher spread views']=('work publisher forecast census v1','publisher_layout')
        stages['direct pictured passages']=('work publisher direct passage calibration v1',None)
        stages['selected normalized text']=('source normalized selected OCR replay v1',None)
        stages['small printed specifications']=('work gap print source calibration v1',None)
        stages['Meibutsuchō leaf body order']=('work two-leaf reading order calibration v1',None)
        stages[FOLIO_MARGIN_RULE]=(FOLIO_MARGIN_STAGE,None)
        stages['isolated print quotations']=('work tested isolated print quotations v1',None)
        stages['measured plate entries']=('work tested measured plate convention v1',None)
        stages['independently checked print edges']=('work independent verification of per-picture source crops v1',None)
        stages['located printed folios']=('work located omitted folio witnesses v1',None)
        stages['calibrated paper prints']=('work calibrated paper print model v1',None)
        stages['calibrated catalogue faces']=('work ruled catalogue calibration v1',None)
        stages['writing on photographed faces']=('work pictured writing convention v2',None)
    registered=dict(db.execute("""SELECT DISTINCT ON (evidence->>'rule') evidence->>'rule',evidence->>'receipt'
            FROM registry.events WHERE kind='figure_layout_source_rule' AND evidence->>'manifest'=%s
            AND evidence->>'work'=%s AND evidence->>'rule'=ANY(%s) ORDER BY evidence->>'rule',id DESC""",
            (manifest,name,list(stages))).fetchall())
    for mode,receipt in registered.items():
        stage,field=stages[mode]
        overlay=_figure_audit_receipt(db,receipt)
        if (overlay['pilot'],overlay['stage'],overlay['meta']['work'])!=(manifest,stage,name):
            raise ValueError('Registered optical evidence belongs to another work')
        geometry_refs[mode]=receipt
        if mode==FOLIO_MARGIN_RULE:earlier.update(r['frame'] for r in overlay['pages'])
        if mode in ('located printed folios','independently checked print edges'):
            for i,r in enumerate(overlay['pages']):
                earlier.add(r['frame'])
                if mode=='located printed folios':
                    bounds[r['frame']].setdefault('located_folios',[receipt,[]])[1].append(i)
                elif r['judge_after'] and not r['judge_before']:
                    bounds[r['frame']].setdefault('checked_print_edges',[receipt,[]])[1].append(i)
        if field is None:continue
        for key in overlay['pages']:
            for row in _figure_audit_receipt(db,key)['pages']:
                if ((row[4][-1] or mode=='separate printed quotations') if field=='archived_passages'
                    else row[5 if field=='plate_bounds' else 4]):
                    bounds[row[3]][field]=key
    digital=set()
    if whole and allowed is not None:
        digital={s for s, in db.execute("""SELECT DISTINCT encode(loc.source,'hex') FROM dictionary_shadow.page_locator_v1 loc
            JOIN library.results doc ON doc.id=encode(loc.reading,'hex')
            JOIN library.result_rows rr ON rr.result_id=doc.id AND rr.ordinal=loc.original_page
            WHERE loc.id BETWEEN %s AND %s AND loc.storage='R' AND loc.donor IS NULL AND doc.output->>'media_kind'='PDF'
            AND doc.output->>'source_sha256'=encode(loc.source,'hex') AND rr.payload#>>'{engine,name}' IN ('PyMuPDF','PyMuPDF-native')""",
            (wid*10000+1,wid*10000+9999))}
    held_source=not digital and not allowed and allowed is not None and not db.execute(
            "SELECT 1 FROM dictionary_shadow.page_locator_v1 WHERE id BETWEEN %s AND %s AND encode(source,'hex')=ANY(%s) LIMIT 1",
            (wid*10000+1,wid*10000+9999,sorted(by_source_local))).fetchone()
    characters=_source_characters(db,wid) if whole else {}
    for source,stage,layout,physical,address,frame,det in _source_layout_rows(db,pilot,wid):
        source_layouts.append((source,stage,layout,physical,address,frame,det))
        page=address%10000
        boxes={tuple(d[2:6]) for d in det if d[0]==6}
        if whole:families_input[frame]=(_page_family_signal(det),sorted(boxes))
        if not boxes and not whole:continue
        if whole:
            rank=digest([plan_key,name,frame]);box=min(boxes) if boxes else None
        else:rank,box=min((digest([plan_key,frame,b]),b) for b in boxes)
        target=dict(draw=plan_key,rank=rank,source=source,physical_page=physical,rect=list(box) if box else None,layout=layout,
                    frame=frame,address=address)
        target.update(bounds.get(frame,{}))
        if whole:
            target['whole_page']=True
            links={r:registered[r] for r in ('measured plate entries','isolated print quotations') if r in registered}
            if links:target['edition_link_rules']=links
            if 'calibrated paper prints' in registered:target['paper_print_model']=registered['calibrated paper prints']
            if FOLIO_MARGIN_RULE in registered:target['folio_geometry']=registered[FOLIO_MARGIN_RULE]
            discovery_input[frame]=(page,det,characters.get(address,0))
            if RULE not in registered:
                grammar_input[page]=dict(pilot=pilot,source=source,frame=frame,shape=neutral_text_shape(det))
        if source in digital:target['native_pdf_text']=True
        if 'small printed specifications' in registered:
            target.update(small_print_manifest=manifest,small_print_rule=registered['small printed specifications'])
        hosted=(page in allowed if allowed is not None else bool(db.execute("""SELECT 1 FROM ndl.pages
            WHERE pid=%s AND koma=%s AND source_sha256=%s LIMIT 1""",(name.split(':')[-1],page,source)).fetchone()))
        pool[frame]=(0 if page in named.get(name,()) else 1,rank,stage,target,hosted)
    family_receipt=None
    if whole:
        grammar=registered.get(RULE) or source_publisher_grammar(db,manifest,work,grammar_input)
        if grammar:
            registered[RULE]=geometry_refs[RULE]=grammar
        sections,landmarks,designs,seen,glossary=_discovery_evidence(db,manifest,name,discovery_input,grammar)
        sections=_edition_sections(db,work,source_layouts,sections,landmarks)
        earlier.update(seen)
        for _,_,_,target,_ in pool.values():
            if grammar:target['publisher_grammar']=grammar
            if glossary:target['publisher_row_grammar']=glossary
        if discovery_input:
            with db.transaction():
                db.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',('pattern census '+manifest+name,))
                census,patterns=source_discovery_census(db,manifest,pilot,name,discovery_input,sections,landmarks,designs)
                _select_discovery(db,manifest,pilot,work,census,grammar,len(patterns))
            for frame,pattern in patterns.items():
                target=pool[frame][3]
                target['discovery_pattern']=pattern
                if name in FUJISHIRO:
                    page=target['address']%10000
                    section=next((s['title'] for s in sections if s['page']<=page<=s.get('end_page',s['page'])),None)
                    target['publisher_section']=section
        family_receipt,nominated,trained=_work_page_families(db,manifest,name,families_input,earlier)
        earlier.update(trained)
        for frame,(index,_) in nominated.items():pool[frame][3]['layout_family']=[family_receipt,index]
    return pool, registered, geometry_refs, family_receipt, held_source

BENCHMARK_WORKS = (*FUJISHIRO, edition_id('ENGLISH_EDITION'))


def _chapter_ranges(sections, last_scan):
    """Bound a chapter by the next top-level opening; subsections keep their own ranges."""
    openings=[r for r in sections if r.get('kind')=='chapter' or
              r.get('kind')=='section' and (r.get('title') or '').casefold() in
              ('glossary','bibliography','index','references')]
    return [dict(title=r['title'],start=r['page'],end=openings[i+1]['page']-1 if i+1<len(openings) else last_scan,
                 boundary='next top-level opening' if i+1<len(openings) else 'end of selected edition',
                 contents_page=r.get('contents_page'),contents_source=r.get('source'))
            for i,r in enumerate(openings) if r.get('kind')=='chapter']


def _unique_page_offsets(body, literal):
    start=body.find(literal) if literal else -1
    if start>=0 and body.find(literal,start+1)<0:
        return [start,start+len(literal)]
    return None


def selected_edition_pages(db,manifest,work,pages=None,*,include_reviews=False):
    """Read positioned source records and typed relationships on the selected physical originals."""
    from hashlib import sha256
    from ndl.compare_document_ocr import _figure_audit_receipt
    typed=work in BENCHMARK_WORKS
    if work.startswith('book:NDL:') and not typed:
        wanted=pages if pages else [1]
        records=list(_ndl_compositions(db,work.rsplit(':',1)[1],wanted))
        typed=len(records)==len(wanted) and all(isinstance(p,dict) and p.get('source',{}).get('dimensions')
                                                for _,_,_,p in records)
    if not typed:
        from .document import infer_book
        result=infer_book(corpus_observations(db,manifest,work))
        wanted=None if pages is None else set(pages)
        found=[p for p in result['pages'] if wanted is None or p['scan'] in wanted]
        if wanted is not None and {p['scan'] for p in found}!=wanted:
            raise ValueError('Requested scan absent from selected edition')
        for page in found:
            yield dict(work=work,page=page['scan'],edition_sections=result['sections'],**page)
        return
    record=next(w for w in _figure_audit_receipt(db,manifest)['pages'] if w['work']==work)
    wid=record['work_id']
    census=db.execute("""SELECT evidence->>'receipt' FROM registry.events WHERE kind='figure_layout_pattern_census'
        AND evidence->>'manifest'=%s AND evidence->>'work'=%s ORDER BY id DESC LIMIT 1""",(manifest,work)).fetchone()[0]
    hierarchy=_figure_audit_receipt(db,census)
    frames={p:(f,path) for f,p,path in hierarchy['pages']}
    selected={r[0]:r[1:] for r in db.execute("""SELECT id%%10000,encode(source,'hex'),encode(text_sha,'hex'),
        dictionary_shadow.page_text_v1(id) FROM dictionary_shadow.page_locator_v1 WHERE id BETWEEN %s AND %s""",
        (wid*10000+1,wid*10000+9999))}
    sections=hierarchy['meta'].get('section_sources',[])
    chapters=_chapter_ranges(sections,max(frames)) if frames else []
    wanted=set(frames) if pages is None else set(pages)
    if not wanted<=frames.keys() or not wanted<=selected.keys():
        raise ValueError('Requested page absent from selected hierarchy or OCR')
    regions={addr%10000:(source,layout,frame,det) for source,_,layout,_,addr,frame,det in
             _source_layout_rows(db,hierarchy['meta']['layout_pilot'],wid) if addr%10000 in wanted}
    reader=_ndl_composition_pages if work.startswith('book:NDL:') else _english_reference_pages
    bindings={p:(frames[p][0],*selected[p][:2]) for p in wanted}
    reviews=_registered_reviews(db,manifest,work,bindings) if include_reviews else {}
    observed=defaultdict(list)
    for (item,) in db.execute("SELECT evidence FROM registry.events WHERE kind='figure_layout_semantic_observation' AND evidence->>'manifest'=%s AND evidence->>'work'=%s ORDER BY id",(manifest,work)):
        at=item['page']
        if at in wanted and item['original']==selected[at][0] and all(selected.get(s,(None,))[0]==sha for s,sha in item['witnesses']):
            observed[at].append(item)

    seen=set()
    for page,source,values in reader(db,work,wanted,hierarchy['meta']['layout_pilot']):
        original,text_sha,body=selected[page]
        layout_source,layout,frame,det=regions[page]
        if (page in seen or source!=original or layout_source!=original or frame!=frames[page][0]
                or sha256((body or '').encode()).hexdigest()!=text_sha):
            raise ValueError(f'Original, OCR or geometry differs on {work} scan {page}')
        seen.add(page)
        for passage in values.get('source_passages',[]):
            passage['selected_offsets']=_unique_page_offsets(body or '',passage['literal'])
        if page in observed:values['observed_semantics']=observed[page]
        if 'numbered_caption_candidates' in values:
            by_id={r['region_id']:r for r in values['regions']}
            positions={key:_unique_page_offsets(body or '',r.get('text') or r.get('ocr_witness_text'))
                       for key,r in by_id.items()}
            for claim in values['numbered_caption_candidates']:
                claim['selected_offsets']=[[positions[key][0]+a,positions[key][0]+b] if positions[key] else None
                                           for key,a,b in claim['spans']]
        if include_reviews:
            from .agreement import verified_picture_passages
            values['independent_reviews']=reviews.get(page,[])
            values['verified_picture_passages']=verified_picture_passages(reviews.get(page,[]),original)
        boxes=[b[2:6] for b in det if b[0]==6]
        yield dict(work=work,page=page,original=original,frame=frame,layout=layout,text_sha256=text_sha,
                   selected_ocr=body or '',census=census,section_path=frames[page][1],
                   parent_chapter=next((c for c in chapters if c['start']<=page<=c['end']),None),
                   edition_sections=[s for s in sections
                       if s.get('page',0)<=page<=s.get('end_page',s.get('page',0))],
                   detector_pictures=boxes,picture_inscriptions=source_picture_inscriptions(values,boxes),**values)
    if seen!=wanted:
        raise ValueError(f'Original register missing on scans {sorted(wanted-seen)}')


def _registered_reviews(db,manifest,work,bindings,*,complete_only=False):
    from ndl.compare_document_ocr import _figure_audit_receipt
    reviews=defaultdict(list)
    wanted=bindings
    from .agreement import reviewed_passages
    for key,epoch,frame,page in db.execute('''SELECT i.run_sha,r.result#>>'{meta,focus_epoch}',
            r.result#>>'{meta,frame}',(r.result#>>'{meta,page}')::int
        FROM dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 r USING(run_sha)
        WHERE i.pilot=%s AND i.stage='work whole page layout verdict v1' AND r.result#>>'{meta,work}'=%s
            AND (r.result#>>'{meta,page}')::int=ANY(%s)
            AND (NOT %s OR coalesce(r.result#>'{pages,0,complete_image_passages}','{}'::jsonb) <> '{}'::jsonb)
            ORDER BY i.run_sha''',(manifest,work,sorted(wanted),complete_only)):
        focus=_figure_audit_receipt(db,epoch)['meta']
        if (frame,focus['target']['source'],focus['text_sha256'])!=bindings.get(page):
            continue
        vote=_figure_audit_receipt(db,key)['pages'][0]
        reviews[page].append(dict(verdict=key,**reviewed_passages(db,manifest,epoch,focus,vote)))
    return reviews


def source_picture_inscriptions(page,boxes):
    """Locate previously read inscription windows on this scan's proposed photographs."""
    from book_layout.runtime import box_iou
    pictures={p['id']:p for p in page['images']}
    paragraphs={p['id']:p for p in page['image_paragraphs']}
    w,h=page['dimensions']
    matches=[]
    for edge in page['relations']:
        if edge['scope']!='direct_visible_image_inscription':
            continue
        image=pictures[edge['image_id']];reading=paragraphs[edge['paragraph_id']]
        if image.get('image_type')!='photographic_tang_inscription_window' or not image.get('bbox'):
            continue
        window=[round(10000*x/d) for x,d in zip(image['bbox'],(w,h,w,h),strict=True)]
        candidates=[i for i,b in enumerate(boxes) if box_iou(b,window)>=.60]
        matches.append(dict(image_id=image['id'],paragraph_id=reading['id'],native_bbox=image['bbox'],
            literal=reading['text'],reading_state=reading.get('review_state','unrecorded'),candidates=candidates))
    # Two separately recorded windows can match a compound detection. Keep their original identities.
    return matches


def _composition_payload(codec,body,pin,original):
    import hashlib,json,zlib
    if codec not in ('zlib','raw','identity'):
        raise ValueError('Unknown NDL composition codec')
    raw=zlib.decompress(body) if codec=='zlib' else bytes(body)
    if hashlib.sha256(raw).hexdigest()!=pin:
        raise ValueError('NDL source composition checksum differs')
    doc=json.loads(raw)
    if doc['source']['raw_sha256']!=original:
        raise ValueError('NDL composition belongs to a different original')
    return doc


def _ndl_compositions(db,pid,wanted):
    for page,pin,codec,body,original in db.execute("""SELECT c.koma,c.document_sha256,b.codec,b.body,p.source_sha256
        FROM ndl.current_composition c JOIN ndl.documents b ON b.sha256=c.document_sha256
        JOIN ndl.pages p USING(pid,koma) JOIN library.result_rows l0 ON l0.record_key=p.source_sha256
        AND l0.result_id=(SELECT result_id FROM library.selections WHERE purpose='raw-content') WHERE c.pid=%s AND c.koma=ANY(%s) ORDER BY c.koma""",(pid,sorted(wanted))):
        doc=_composition_payload(codec,body,pin,original)
        if (doc['pid'],doc['koma'])!=(pid,page):
            raise ValueError('NDL composition belongs to another edition or scan')
        yield page,pin,original,doc['payload']


def _ndl_composition_pages(db,work,wanted,pilot):
    import hashlib
    from kanji_readers.layout.reference_illustrated import active_relations
    pid=work.rsplit(':',1)[1]
    passages=defaultdict(list);pictures=defaultdict(list)
    for kind,page,identifier,original,row in db.execute('''SELECT 'text',t.koma,t.id,p.source_sha256,t.body_json::jsonb
        FROM ndl.text_passages t JOIN ndl.pages p USING(pid,koma) WHERE t.pid=%s AND t.koma=ANY(%s)
        UNION ALL SELECT 'image',i.koma,i.id,i.source_sha256,i.body_json::jsonb FROM ndl.image_regions i
        WHERE i.pid=%s AND i.koma=ANY(%s) ORDER BY 2,1,3''',(pid,sorted(wanted),pid,sorted(wanted))):
        if kind=='text':
            if (row['source_sha256'],row['literal_sha256'])!=(original,hashlib.sha256(row['literal'].encode()).hexdigest()):
                raise ValueError(f'Passage source or literal changed: {identifier}')
            passages[page].append(row)
        else:
            if row['source']['sha256']!=original:raise ValueError(f'Picture source changed: {identifier}')
            pictures[page].append(row)
    for page,pin,original,p in _ndl_compositions(db,pid,wanted):
        g=p.get('illustrated_graph') or {}
        if g and (g['source_sha256']!=original or g['dimensions']!=p['source']['dimensions']):
            raise ValueError('NDL composition or illustrated graph belongs to a different source')
        if any(r['source']['sha256']!=original for r in pictures[page]) or any(r['source_sha256']!=original for r in passages[page]):
            raise ValueError('Typed passage or picture belongs to another scan')
        links=active_relations(g) if g else []
        yield page,original,dict(register=pin,dimensions=p['source']['dimensions'],headings=p.get('sections',[]),
            source_passages=passages[page],native_image_regions=pictures[page],
            paragraphs=p.get('reading_units',[]),regions=p.get('regions',[]),paragraph_groups=p.get('paragraph_groups',[]),
            leaf_sections=chronology_leaves(p.get('regions',[]),p.get('table_layout'),original),
            images=g.get('images',[]),image_paragraphs=g.get('paragraphs',[]),relations=links,
            example_groups=g.get('example_groups',[]),reading_order=p.get('reading_order_status'),
            holds=dict(source=p.get('effective_holds',p.get('holds',[])),illustrations=g.get('holds',[])),
            coverage=g.get('status','no illustrated graph for this scan'))


def _printed_figure_claims(page, paragraphs, related):
    """Bind a saved figure reference to the named paragraph and its exact substring."""
    claims=[]
    here=page['bookreader_index']
    for fig in page.get('figures',[]):
        for field in ('description_links','description_spans'):
            for link in fig.get(field) or []:
                leaf=link.get('bookreader_index',here)
                original,targets=(page['source_image_sha256'],paragraphs) if leaf==here else related(leaf)
                ids=link.get('target_paragraph_ids') or [link.get('paragraph_id') or link.get('target_paragraph_id')]
                for pid in ids:
                    text=targets.get(pid)
                    span=link.get('source_span') or [link.get('start'),link.get('end')]
                    literal=link.get('text',link.get('literal_text'))
                    status='target paragraph present'
                    if link.get('association_mode')=='source_silent' and pid is None and not literal:
                        status='explicit source silence at this scope'
                    elif text is None:
                        status='target paragraph unresolved'
                    elif span!=[None,None]:
                        if (len(span)==2 and all(type(i) is int for i in span) and
                                0<=span[0]<span[1]<=len(text) and literal in (None,text[span[0]:span[1]])):
                            literal=text[span[0]:span[1]];status='exact source substring'
                        else:
                            status='substring differs from source'
                    claims.append(dict(figure=fig['figure_id'],source_field=field,scope=link.get('association_mode'),
                        evidence=link.get('evidence'),target_scan=leaf+1,target_original=original,paragraph_id=pid,
                        offsets=span,literal=literal,status=status))
    return claims


def _english_reference_pages(db,work,wanted,pilot):
    from kanji_readers.layout.reference_illustrated import active_relations,english_reference
    from kanji_readers.books.english_reference_severity_reviews import reviewed_regions
    from functools import lru_cache
    from .passages import numbered_figure_captions
    from kanji_readers.books.english_reference_severity_reviews import reviewed_paragraph
    @lru_cache(maxsize=16)
    def related(leaf):
        row=db.execute('''SELECT n.sha256,n.page_json::jsonb,n.overlay_json::jsonb FROM catalogue.english_reference_pages n
            JOIN dictionary_shadow.figure_scan_index_v1 i ON i.source=n.sha256
            WHERE n.leaf=%s AND i.pilot=%s AND i.stage='English reference printed figure source replay' ''',(leaf,pilot)).fetchone()
        if not row:return None,{}
        source,record,overlay=row
        if record['source_image_sha256']!=source or record['bookreader_index']!=leaf:
            raise ValueError('Cross-page paragraph register differs from referenced original')
        corrections={p['paragraph_id']:p for p in (overlay or {}).get('text_corrections',[])}
        return source,{p['paragraph_id']:(reviewed_paragraph(p,corrections[p['paragraph_id']])
            if p['paragraph_id'] in corrections else p).get('literal_text','') for p in record.get('paragraphs',[])}
    leaves=sorted(p-1 for p in wanted)
    links=defaultdict(dict)
    checks=defaultdict(dict)
    for leaf,source,fid,claims,pixel,render,captions,scope,inspection in db.execute("""SELECT leaf,source,figure,text_links,pixel_check,render_receipt,reopened_captions,inspected_caption_and_scope,inspection_receipt
        FROM dictionary_shadow.english_reference_replayed_rectangles_v1 WHERE active AND leaf=ANY(%s)""",(leaves,)):
        if claims:links[(leaf,source)][fid]=claims
        checks[(leaf,source)][fid]=dict(pixel_check=pixel,render_receipt=render,reopened_captions=captions,
            inspected_caption_and_scope=scope,inspection_receipt=inspection)
    for leaf,original,page,overlay,accepted,key,proof in db.execute("""SELECT n.leaf,n.sha256,n.page_json::jsonb,
        n.overlay_json::jsonb,n.composite_json::jsonb->'acceptance',i.run_sha,r.result->'meta'
        FROM catalogue.english_reference_pages n JOIN dictionary_shadow.figure_scan_index_v1 i ON i.source=n.sha256
        JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) WHERE i.pilot=%s AND i.stage='English reference printed figure source replay'
        AND n.leaf=ANY(%s) ORDER BY n.leaf""",(pilot,leaves)):
        if (page['source_image_sha256']!=original or accepted['source_image_sha256']!=original or
                (proof['work'],proof['leaf'],proof['page'])!=(work,leaf,leaf+1)):
            raise ValueError('English reference projection belongs to another physical original')
        associations={fig['figure_id']:{**(fig.get('description_link') or {}),**links[(leaf,original)][fig['figure_id']]}
                      for fig in page.get('figures',[]) if fig['figure_id'] in links[(leaf,original)]}
        dims=proof['physical_dimensions']
        if page.get('dimensions_px') and page['dimensions_px']!=dims:raise ValueError('English reference native dimensions differ')
        g=english_reference(page,associations,overlay=overlay,dimensions=dims)
        reg=reviewed_regions(page,overlay or {})
        order=page.get('reading_order_reference',page.get('reading_order',[]))
        yield leaf+1,original,dict(register=key,record_sha256=g['page_record_sha256'],dimensions=dims,
            headings=page.get('sections',[]),paragraphs=g['paragraphs'],regions=reg,paragraph_groups=[],
            images=g['images'],image_paragraphs=g['paragraphs'],captions=g['captions'],table_rows=g['table_rows'],
            picture_reviews=checks[(leaf,original)],historical_passage_claims=_printed_figure_claims(
                page,{p['original_id']:p['text'] for p in g['paragraphs']},related),
            relations=active_relations(g),example_groups=[],reading_order=order,
            numbered_caption_candidates=numbered_figure_captions(g['images'],reg,order,dims),
            holds=dict(source=g['holds'],formatting=accepted['remaining_formatting_risk']),coverage=page.get('review_status'))


def corpus_observations(db,manifest,work):
    """Project stored measurements into the book-independent input. Exclude hierarchy and reviewer labels."""
    from hashlib import sha256
    from ndl.compare_document_ocr import _figure_audit_receipt
    from db.l1_linkage import _figure_ocr_lines
    order=_figure_audit_receipt(db,manifest)
    record=next((w for w in order['pages'] if w['work']==work),None)
    if record is None:
        raise ValueError('Work absent from manifest: '+work)
    wid=record['work_id']
    pilot=order['pilot']
    selected={addr%10000:(src,reading,body) for addr,src,reading,body in db.execute("""
        SELECT id,encode(source,'hex'),encode(text_sha,'hex'),dictionary_shadow.page_text_v1(id)
        FROM dictionary_shadow.page_locator_v1 WHERE id BETWEEN %s AND %s ORDER BY id""",
        (wid*10000+1,wid*10000+9999))}
    layouts={}
    for src,_,key,physical,addr,frame,det,size in _source_layout_rows(db,pilot,wid,with_size=True):
        scan=addr%10000
        if selected[scan][0]!=src:
            raise ValueError(f'Layout original differs on scan {scan}')
        value=(physical,frame,size,det,key)
        if scan in layouts and layouts[scan][:-1]!=value[:-1]:
            raise ValueError(f'Competing layout frames for scan {scan}')
        layouts[scan]=value
    section_starts=defaultdict(list)
    record=db.execute('''SELECT evidence->>'receipt' FROM registry.events WHERE kind='figure_layout_pattern_census'
        AND evidence->>'manifest'=%s AND evidence->>'work'=%s ORDER BY id DESC LIMIT 1''',(manifest,work)).fetchone()
    if record:
        observed=_figure_audit_receipt(db,record[0])['meta'].get('section_sources',[])
        chapters={c['start']:c['end'] for c in _chapter_ranges(observed,max(selected,default=0))}
        for i,s in enumerate(observed):
            start=s['page']
            if start not in selected:
                continue
            if 'contents_page' in s and s.get('source')!=selected.get(s['contents_page'],(None,))[0]:
                raise ValueError('Contents belongs to another selected source')
            section_starts[start].append(dict(id=f'section:{i}',title=s['title'],
                level=2 if s.get('kind')=='section' and s.get('chapter')!=s['title'] and s.get('chapter') else 1,
                end_scan=chapters.get(start,s.get('end_page',start)) if s.get('kind')=='chapter' else s.get('end_page',start),
                receipt=record[0],witness=s))
    positioned={}
    if work.startswith('book:NDL:'):
        for scan,key,src,p in _ndl_compositions(db,work.rsplit(':',1)[1],selected):
            if not p:
                continue
            if (dims:=(p.get('source') or {}).get('dimensions')):
                positioned[scan]=(src,key,dims,p.get('regions',[]),'native_px')
            elif p.get('blocks') and p.get('coordinate_basis') and scan in layouts:
                from kanji_readers.layout.reference_layout_pipeline import source_regions
                if p.get('source_image_sha256') and p['source_image_sha256']!=src:
                    raise ValueError('Optical block register belongs to another original')
                dims=layouts[scan][2]
                regions=[dict(region_id=r['id'],bbox_px=r['bbox_native'],text=r['text_literal'],
                              reading_direction='vertical' if r['source_witness'].get('text_direction')=='topToBottom' else None)
                         for r in source_regions(p,dims)]
                positioned[scan]=(src,key,dims,regions,'frame_px')
    elif work==BENCHMARK_WORKS[-1]:
        from kanji_readers.books.english_reference_severity_reviews import reviewed_regions
        for leaf,src,page,overlay,dimensions in db.execute("""SELECT n.leaf,n.sha256,n.page_json::jsonb,n.overlay_json::jsonb,
                r.result#>'{meta,physical_dimensions}' FROM catalogue.english_reference_pages n
                JOIN dictionary_shadow.figure_scan_index_v1 i ON i.source=n.sha256 AND i.pilot=%s
                AND i.stage='English reference printed figure source replay' JOIN ocr_shadow.reader_audit_v1 r USING(run_sha)
                WHERE n.leaf=ANY(%s)""",(pilot,[n-1 for n in selected])):
            if page['source_image_sha256']!=src or page['bookreader_index']!=leaf:
                raise ValueError('English region register differs from original')
            if page.get('dimensions_px') and page['dimensions_px']!=dimensions:
                raise ValueError('Two original coordinate registers disagree')
            positioned[leaf+1]=(src,digest([page,overlay]),dimensions,reviewed_regions(page,overlay or {}),'native_px')
    from .agreement import verified_picture_passages
    bindings={scan:(layout[1],*selected[scan][:2]) for scan,layout in layouts.items()}
    reviews=_registered_reviews(db,manifest,work,bindings,complete_only=True)
    for scan,(src,text_hash,body) in selected.items():
        body=body or ''
        if sha256(body.encode()).hexdigest()!=text_hash:
            raise ValueError(f'Selected text hash differs on scan {scan}')
        layout=layouts.get(scan)
        native=positioned.pop(scan,None)
        if native and native[0]!=src:
            raise ValueError(f'Positioned OCR original differs on scan {scan}')
        size=native[2] if native else layout[2] if layout else [1,1]
        regions=[]
        if native:
            from collections import Counter
            frequencies=Counter(str(r['region_id']) for r in native[3])
            for index,r in enumerate(native[3]):
                box=r.get('bbox_xyxy_original_px') or r.get('bbox_px')
                text=r.get('text_effective_ja') or r.get('text') or r.get('ocr_witness_text') or ''
                kind=r.get('kind','line')
                invalid=box and (len(box)!=4 or box[0]>=box[2] or box[1]>=box[3])
                geometry={'unusable_source_bbox':box} if invalid else {}
                if invalid:
                    box=None
                raw_id=str(r['region_id'])
                ident=raw_id if frequencies[raw_id]==1 else f'occurrence:{index}:{raw_id}'
                regions.append(dict(id=ident,source_region_id=raw_id,kind=kind,bbox=box,text=text,**geometry,
                                    mode=r.get('reading_direction') if r.get('reading_direction') in ('horizontal','vertical') else None))
        if layout:
            physical,frame,_,det,key=layout
            if not native:
                _,witnesses=_figure_ocr_lines(db,dict(source=src,work=work,page=scan,work_id=wid,
                                               physical_page=physical,native_size=size))
                for engine,proof,i,box,text in witnesses:
                    regions.append(dict(id=f'ocr:{proof}:{i}',kind='line',bbox=box,text=text,engine=engine))
            for i,d in enumerate(det):
                if d[0]!=6 and native:
                    continue
                box=[v*size[j%2]/10000 for j,v in enumerate(d[2:6])]
                if box[2]>box[0] and box[3]>box[1]:
                    regions.append(dict(id=f'det:{i}',kind='image' if d[0]==6 else 'detector_region',
                                        bbox=box,detector_class=d[0]))
        for r in regions:
            if r.get('text'):
                r['offsets']=_unique_page_offsets(body,r['text'])
        yield dict(scan=scan,source=src,dimensions=size,unit=native[4] if native else 'frame_px' if layout else 'unpositioned',
                   text_sha256=text_hash,selected_ocr=body,section_openings=section_starts[scan],frame=layout[1] if layout else None,
                   layout=layout[-1] if layout else None,register=native[1] if native else None,regions=regions,
                   verified_picture_passages=verified_picture_passages(reviews.get(scan,[]),src))


def edition_registers(db, manifest, work):
    """Load the selected text and picture relationships on editions with source registers."""
    if work in BENCHMARK_WORKS:
        return [semantic_register(page) for page in selected_edition_pages(db,manifest,work)]
    return None


def semantic_register(page):
    """Project selected source identities and typed relationships into portable, addressable evidence."""
    from collections import defaultdict
    scan=page['page']
    nodes={}; facts=[]; groups=defaultdict(list)
    def put(kind, key, text='', rect=None, regions=(), role='', **meta):
        ident=kind+'/'+str(key)
        node=dict(kind=kind,role=role or kind)
        if text: node['text']=text
        if rect: node['bbox']=rect
        if regions: node['regions']=list(regions)
        node.update((k,v) for k,v in meta.items() if v is not None and v!=[])
        if ident in nodes and nodes[ident]!=node:
            raise ValueError(f'Different source records for {ident} on scan {scan}')
        nodes[ident]=node
        return ident

    def link(origin,relation,targets,basis):
        if targets: facts.append([origin,relation,targets,basis])

    def grouped(origin,relation,target,basis):
        values=groups[origin,relation,basis]
        if target not in values: values.append(target)

    headings_by_region=defaultdict(set)
    for h in page['headings']:
        if h.get('role')=='generated_navigation': continue
        key=h.get('heading_id') or h.get('section_id')
        if not key: continue
        regions=h.get('source_region_ids') or h.get('heading_region_ids') or []
        hid=put('heading',key,h.get('text_source_reading') or h.get('text') or h.get('title'),regions=regions,
                role=h.get('role') or 'heading',parent_id=h.get('parent_heading_id') or h.get('parent_section_id'))
        for rg in regions: headings_by_region[rg].add(hid)
    for g in page.get('example_groups',[]):
        key=put('entry',g['id'],regions=g.get('source_region_ids'),role=g.get('scope_kind'),side=g.get('leaf_side'))
        if g.get('heading_id'): link(key,'entry_heading',['heading/'+g['heading_id']],'registered entry heading')
    image_ids={}; paragraph_ids={}
    for p in [*page['paragraphs'],*page.get('image_paragraphs',[])]:
        key=p.get('id') or p['unit_id']
        if key in paragraph_ids: continue
        literal=p.get('text') or p.get('ja') or ''
        ident=put('paragraph',key,literal,p.get('bbox'),p.get('source_region_ids'),p.get('role'),section_key=p.get('section_id'),
                  entry_key=p.get('entry_id'),source_id=p.get('original_id'),lineage=p.get('review_state'),
                  source_order=p.get('source_order'),style_runs=p.get('style_runs'))
        paragraph_ids[key]=ident
        if p.get('original_id'):paragraph_ids[p['original_id']]=ident
        if p.get('example_group_id'):link(ident,'paragraph_entry',['entry/'+p['example_group_id']],'registered example group')
    for g in page['paragraph_groups']:
        for k in g.get('paragraph_ids',[]):
            if k not in paragraph_ids:continue
            if g.get('section_id'):link(paragraph_ids[k],'paragraph_heading',['heading/'+g['section_id']],'registered paragraph group')
            if g.get('example_group_id'):link(paragraph_ids[k],'paragraph_entry',['entry/'+g['example_group_id']],'registered example group')
    for s in page.get('source_passages',[]):
        key=s.get('source_node_id') or s['id']
        if key not in paragraph_ids:
            paragraph_ids[key]=put('paragraph',key,s.get('literal'),s.get('bbox_native'),s.get('source_region_ids'),s['role'])
        if s.get('example_group_id'):link(paragraph_ids[key],'paragraph_entry',['entry/'+s['example_group_id']],'registered example group')
    for i in [*page.get('native_image_regions',[]),*page['images']]:
        if i['id'] in image_ids:continue
        ident=put('picture',i['id'],rect=i.get('bbox_native') or i.get('bbox'),role=i.get('depiction_type') or i.get('panel_kind'),
                  lineage=i.get('review_state'),side=i.get('leaf_side'),context_window=(True if i['id'].endswith(':context-window') else None))
        image_ids[i['id']]=ident
        if i.get('original_id'):image_ids[i['original_id']]=ident
        if i.get('panel_parent'):link(ident,'panel_parent',['picture/'+i['panel_parent']],'registered printed panel')
        if i.get('example_group_id'):link(ident,'picture_entry',['entry/'+i['example_group_id']],'registered example group')
        for ctx in i.get('context',[]):
            if ctx.get('role')!='entry_or_plate_heading':continue
            for key in sorted({h for rg in ctx.get('source_region_ids',[]) for h in headings_by_region[rg]}):
                link(ident,'picture_entry',[key],'source image context identifies heading region')
    for cap in page.get('captions',[]):
        key=put('caption',cap['id'],cap.get('text'),cap.get('bbox'))
        img=image_ids.get(cap['owner_image_id'])
        if img:
            link(key,'caption_picture',[img],'printed caption register')
            grouped(img,'captioned_by',key,'printed caption register')
    for edge in page['relations']:
        pic=image_ids.get(edge['image_id']);par=paragraph_ids.get(edge['paragraph_id'])
        if not pic or not par:continue
        scope=edge['scope']
        relation=('inscribed_by' if 'inscription' in scope else 'captioned_by' if 'caption' in scope
                  else 'entry_passages' if 'entry' in scope else 'described_by')
        grouped(pic,relation,par,scope)
        if relation in ('inscribed_by','captioned_by'):
            grouped(par,'inscription_picture' if relation=='inscribed_by' else 'caption_picture',pic,scope)
    for claim in page.get('historical_passage_claims',[]):
        if claim['status']!='exact source substring':continue
        pic=image_ids.get(claim['figure'])
        if not pic:continue
        dest=claim['target_scan'];start,end=claim['offsets']
        key=put('reference',str((claim['figure'],dest,claim['paragraph_id'],start,end)),claim['literal'],
                role=claim.get('scope'),target_scan=dest,target_sha256=claim['target_original'],span=[start,end])
        grouped(pic,'described_by',key,'source-bound description substring')
        target='source_paragraph/'+claim['paragraph_id']
        link(key,'reference_paragraph',[[dest,target]],'exact characters in target paragraph')
    for t in page.get('table_rows',[]):
        table='table/'+t['table_id']
        if table not in nodes:put('table',t['table_id'])
        row=put('table_row',t['id'],t.get('text'),t.get('bbox'))
        link(row,'row_table',[table],'registered table and row identifiers')
    for leaf in page.get('leaf_sections',[]):
        key=put('leaf',leaf['leaf'],regions=leaf.get('region_ids'),side=leaf['leaf'])
        title=leaf.get('title')
        if title:
            section=put('leaf_section',leaf['leaf']+'/'+title,title,regions=leaf.get('region_ids'),side=leaf['leaf'])
            link(key,'leaf_section',[section],'source-bound printed table or heading')
    for (key,rel,basis),values in groups.items():link(key,rel,values,basis)
    for observation in page.get('observed_semantics',[]):
        if observation['original']!=page['original']:raise ValueError('Visual observation belongs to another original')
        for key,reading in observation['nodes'].items():
            if key in nodes and nodes[key]!=reading:raise ValueError('Conflicting visual reading identifier')
            nodes[key]=reading
        facts.extend(observation['facts'])

    return dict(original=page['original'],register=page['register'],nodes=nodes,facts=facts)
