"""Freeze the source, random frame order and current PostgreSQL cursor."""

from collections import Counter, defaultdict
from statistics import median
from book_layout.runtime import digest

DISCOVERY_STAGE = 'work discovery pattern census v3'
_TREE_V2 = 'work discovery pattern census v2'
_LEGACY_DISCOVERY_STAGE = 'work discovery pattern census v1'
NUMBERED_HEADINGS = 'consecutive edition openings v1'
_PATTERN_LEVELS = ('part','chapter','section','layout','design','geometry','reading order','arrangement')


def _discovery_shape(detections, characters):
    figures={tuple(d[2:6]) for d in detections if d[0]==6}
    body={tuple(d[2:6]) for d in detections if d[0] in (0,1,14)}
    area=lambda r:(r[2]-r[0])*(r[3]-r[1])
    cells={(min(3,(l+r)//5000),min(3,(t+b)//5000)) for l,t,r,b in figures if area((l,t,r,b))>=1000000}
    grid=len(cells)>=4 and len({x for x,y in cells})>=2 and len({y for x,y in cells})>=2
    table=any(d[0] in (11,15) and area(d[2:6])>=3000000 for d in detections)
    # The selected text count covers layouts where the detector finds only headings or captions.
    mass=sum(map(area,body))
    text=characters>=180 or len(body)>=5 or mass>=9000000
    vertical=sum(b-t>1.5*(r-l) for l,t,r,b in body)
    horizontal=sum(r-l>1.5*(b-t) for l,t,r,b in body)
    orientation=('vertical' if vertical>2*horizontal else 'horizontal' if horizontal>2*vertical else
                 'mixed' if vertical and horizontal else 'undetermined')
    n=len(figures)
    picture_area=min(100,round(sum(map(area,figures))/1000000))
    if table or grid:
        parent='table or grid'
        child='table/chart proposals' if table else 'picture grid'
    elif n:
        parent='text and figures' if text else 'plates'
        child=('one figure' if n==1 else 'two figures' if n==2 else 'three to five figures' if n<=5 else 'six or more figures')
    elif text:
        parent='text'
        child=orientation
    else:
        parent='sparse or undetected'
        child='some OCR or marks' if characters or detections else 'no proposals'
    arrangement=None
    if len(cells)>=2:
        across=len({x for x,y in cells})>=2;down=len({y for x,y in cells})>=2
        arrangement='rows and columns' if across and down else 'side by side' if across else 'stacked'
    return parent,child,arrangement,[min(100,characters//25),min(100,len(body)*5),picture_area,min(100,n*10)]


def _discovery_tree(label,kind,members,level=0,path=()):
    common=[]
    for depth in range(level,len(_PATTERN_LEVELS)):
        name=_PATTERN_LEVELS[depth]
        values=Counter(row[2][depth] for row in members)
        groups=defaultdict(list)
        for row in members:
            value=row[2][depth]
            if name=='arrangement' and values[value]<2:
                value=None
            groups[value].append(row)
        if len(groups)>1:
            children=[];rows=[]
            for value,group in sorted(groups.items(),key=lambda item:(-len(item[1]),item[0] is None,item[0] or '')):
                child_label=value or f'{name} unresolved'
                child,ordered=_discovery_tree(child_label,name,group,depth+1,(*path,child_label))
                children.append(child);rows.extend(ordered)
            break
        if len(values)==1 and (value:=next(iter(values))) and (name!='arrangement' or len(members)>=2):
            common.append([name,value])
    else:
        children=[];rows=[]
        if members:
            center=[median(col) for col in zip(*(shape for _,_,_,shape in members))]
            middle=median(page for _,page,_,_ in members)
            ranked=sorted(members,key=lambda r:(sum(abs(a-b) for a,b in zip(r[3],center)),abs(r[1]-middle),r[1],r[0]))
            rows=[[frame,page,list(path)] for frame,page,_,_ in ranked]
    node=dict(label=label,kind=kind,count=len(members),representative=rows[0][0] if rows else None,children=children)
    if common:node['common']=common
    return node,rows


def source_discovery_census(db,manifest,pilot,work,candidates,sections=(),landmarks=None,designs=None):
    """Save source-wide counts with partitions down to each distinct observed subtype."""
    from ndl.compare_document_ocr import _figure_review_store

    members=[];totals=Counter()
    known=sorted(sections,key=lambda x:x['page'])
    boundaries=[s for s in known if 'ordinal' not in s]
    numbered=[s for s in known if 'ordinal' in s]
    landmarks=landmarks or {};designs=designs or {}
    section_counts=Counter()
    for frame,(page,detections,characters) in candidates.items():
        parent,geometry,arrangement,shape=_discovery_shape(detections,characters)
        start=next((s for s in reversed(boundaries) if s['page']<=page),{})
        section=start.get('title') if page<=start.get('end_page',page) else None
        chapter=start.get('chapter') if page<=start.get('end_page',page) else None
        if chapter==section:section=None
        if section and start.get('status')=='candidate':section+=' (candidate)'
        ancestry={s['kind']:s['title']+' (candidate)' for s in numbered if s['page']<=page<=s['end_page']}
        part=ancestry.get('part');chapter=chapter or ancestry.get('chapter')
        landmark=landmarks.get(frame,{})
        title=landmark.get('title')
        if title=='Contents':section='Contents'
        elif not section and not chapter:
            openings={r['literal'] for r in landmark.get('candidates',[])
                      if r['classification']=='opening or running heading candidate'}
            if len(openings)==1:section=next(iter(openings))+' (candidate)'
        section_counts[section or 'unassigned']+=1
        design,reading=designs.get(frame,(None,None))
        if title and not landmark.get('candidates') and title!='Contents':design=title
        elif title=='Term and definition (candidate)':design=title
        members.append((frame,page,(part,chapter,section,parent,design,geometry,reading,arrangement),shape))
        totals[parent]+=1
    tree,rows=_discovery_tree(work,'work',members)
    meta=dict(work=work,layout_pilot=pilot,frames=len(rows),parents=dict(totals),tree=tree,
              sections=dict(section_counts),section_sources=known,landmarks=landmarks,
              basis='edition contents and printed section evidence, followed by page geometry and local layout variants')
    if any(r['kind']=='chapter' for mark in landmarks.values() for r in mark.get('candidates',())):
        meta['numbered_headings']=NUMBERED_HEADINGS
    key=digest([DISCOVERY_STAGE,meta,rows])
    receipt=_figure_review_store(db,manifest,key,DISCOVERY_STAGE,meta,rows)
    return receipt,{frame:[receipt,*path] for frame,_,path in rows}


def discovery_pattern_order(db,pool,available=None):
    """Order allowed frames by all-source prevalence, covering variants before repeats."""
    from ndl.compare_document_ocr import _figure_audit_receipt

    allowed=set(pool) if available is None else set(pool).intersection(available)
    pointers={row[3]['discovery_pattern'][0] for row in pool.values() if row[3].get('discovery_pattern')}
    if not pointers:
        return sorted(allowed,key=lambda f:(pool[f][3]['address'],f)),dict(receipt=None,basis='physical order')
    if len(pointers)!=1:
        raise ValueError('Discovery may order only one publication at a time')
    receipt=pointers.pop()
    doc=_figure_audit_receipt(db,receipt)
    if doc['stage'] not in (DISCOVERY_STAGE,_TREE_V2,_LEGACY_DISCOVERY_STAGE):
        raise ValueError('Discovery points to another audit stage')
    seen=set();first=[];later=[];excluded=allowed.copy()
    for frame,page,*node in doc['pages']:
        if frame not in allowed:
            continue
        path=node[:2] if doc['stage']==_LEGACY_DISCOVERY_STAGE else node[0]
        if pool[frame][3].get('discovery_pattern')!=[receipt,*path] or pool[frame][3]['address']%10000!=page:
            raise ValueError('Discovery frame differs from its source census')
        excluded.discard(frame)
        (later if tuple(path) in seen else first).append(frame)
        seen.add(tuple(path))
    order=first+later+sorted(excluded,key=lambda f:(pool[f][3]['address'],f))
    if doc['stage']==DISCOVERY_STAGE:
        landmarks=doc['meta'].get('landmarks',{})
        def structural_rank(frame):
            mark=landmarks.get(frame,{})
            if mark.get('title')=='Contents':return 0
            rows=mark.get('candidates',())
            if any(r['classification']=='contents listing candidate' for r in rows):return 1
            return 2 if rows else 3
        order.sort(key=structural_rank)
    return order,dict(doc['meta'],receipt=receipt)


def latest_layout_comparison(db,manifest,window):
    """Return the durable paired comparison and live counts of first completions in this window."""
    last=db.execute("""SELECT id,evidence->>'receipt',created_at::text,evidence->'answers' FROM registry.events
        WHERE kind='figure_layout_comparison' AND evidence->>'manifest'=%s ORDER BY id DESC LIMIT 1""",(manifest,)).fetchone()
    counts=db.execute("""WITH first_pass AS (SELECT min(created_at) at FROM registry.events
        WHERE kind='figure_layout_cursor' AND evidence->>'manifest'=%s AND evidence->>'window'=%s
        AND evidence->>'action' IN ('qualified','exhaustively checked short work') GROUP BY evidence->>'work')
        SELECT count(*) FILTER (WHERE at>=now()-interval '1 hour'),count(*) FILTER (
        WHERE at>=now()-interval '2 hours' AND at<now()-interval '1 hour') FROM first_pass""",(manifest,window)).fetchone()
    return dict(receipt=last[1] if last else None,recorded=last[2] if last else None,
                completed_last_hour=counts[0],completed_previous_hour=counts[1],answers=(last[3] or {}) if last else {})


def benchmark_manuals(root):
    from pathlib import Path
    return {name:Path(root)/name for name in ('llms.txt','README.md')}


def benchmark_report(db, manifest, folder=None):
    """Refresh the private benchmark export from selected receipts and the canonical public manuals."""
    import os
    from pathlib import Path
    from tempfile import NamedTemporaryFile
    from ndl.compare_document_ocr import _figure_audit_receipt
    folder=Path(folder or os.environ['BOOK_LAYOUT_PRIVATE_REPORT_DIRECTORY']).resolve()
    public=Path(__file__).resolve().parent.parent
    if folder.is_relative_to(public):
        raise ValueError('Choose a private report directory outside the package checkout')
    manuals=benchmark_manuals(Path(__file__).resolve().parent)
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",('book benchmark report '+manifest,))
    rows=db.execute("""SELECT DISTINCT ON(evidence->>'topic') evidence->>'topic',evidence->>'receipt'
        FROM registry.events WHERE kind='figure_layout_benchmark' AND evidence->>'manifest'=%s
        ORDER BY evidence->>'topic',id DESC""",(manifest,)).fetchall()
    if not rows:
        raise ValueError('No benchmark results have been registered for this manifest')
    folder.mkdir(exist_ok=True,parents=True)
    for name,source in manuals.items():
        if not source.is_file():
            raise FileNotFoundError(f'Install the local Koshirai checkout at {source.parent} to synchronize {name}')
        dest=folder/name
        if not dest.exists() and not dest.is_symlink():
            dest.symlink_to(os.path.relpath(source,folder))
        if not dest.samefile(source):
            raise ValueError(f'Benchmark manual differs from Koshirai: {dest}')
    sections=[];exports={}
    for topic,pin in rows:
        doc=_figure_audit_receipt(db,pin)
        if doc['pilot']!=manifest or doc['stage']!='edition benchmark finding v1' or doc['meta']['topic']!=topic:
            raise ValueError('Benchmark selection differs from its frozen evidence')
        sections.append((doc['meta']['order'],topic,doc['meta']['markdown'],pin))
        for item in doc['pages']:
            if not isinstance(item,dict) or item.get('kind')!='printer heading replay':
                continue
            from hashlib import sha256
            content=item['content']
            checksum=sha256(content.encode()).hexdigest()
            if checksum!=item['sha256']:
                raise ValueError('Held observations differ from the selected receipt')
            exports[folder/('printer-heading-check-'+checksum[:10]+'.json')]=content
    body='# Book layout benchmark\n\nThe shared parser manuals are [README.md](README.md) and [llms.txt](llms.txt).\n'
    for _,topic,markdown,pin in sorted(sections):
        body+=f'\n## {topic}\n\n{markdown.strip()}\n\nEvidence `{pin}`.\n'
    output=folder/'RESULTS.md'
    exports[output]=body
    for target,content in exports.items():
        if target.exists() and target.read_text()==content:
            continue
        with NamedTemporaryFile('w',dir=folder,delete=False) as tmp:
            tmp.write(content)
        try:os.replace(tmp.name,target)
        finally:Path(tmp.name).unlink(missing_ok=True)
    return dict(path=str(output),topics=len(rows),selection=digest(sorted(rows)))


def edition_state(db,work,manifest=None,cursor=None):
    """Reopen the selected edition hierarchy and the exact place in its frozen test."""
    if cursor is None:
        row=db.execute("""SELECT evidence FROM registry.events WHERE kind='figure_layout_cursor'
            AND evidence->>'work'=%s AND (%s::text IS NULL OR evidence->>'manifest'=%s) ORDER BY id DESC LIMIT 1""",
            (work,manifest,manifest)).fetchone()
        cursor=row[0] if row else {}
    manifest=manifest or cursor.get('manifest')
    selected=db.execute("""SELECT evidence->>'receipt',evidence->>'grammar' FROM registry.events
        WHERE kind='figure_layout_pattern_census' AND evidence->>'work'=%s
        AND (%s::text IS NULL OR evidence->>'manifest'=%s) ORDER BY id DESC LIMIT 1""",(work,manifest,manifest)).fetchone()
    rules=db.execute("""SELECT id FROM registry.events WHERE kind='figure_layout_cursor' AND evidence ? 'source_rules'
        AND evidence->>'work'=%s AND (%s::text IS NULL OR evidence->>'manifest'=%s) ORDER BY id DESC LIMIT 1""",
        (work,manifest,manifest)).fetchone()
    state={k:cursor.get(k) for k in ('page','action','forecast','rule','revision','streak','round_receipt','round_index')}
    state.update(work=work,census=selected[0] if selected else None,grammar=selected[1] if selected else None,
                 source_rule_event=rules[0] if rules else None)
    if work and not state['forecast']:
        latest=db.execute('''SELECT evidence FROM registry.events WHERE kind='figure_layout_cursor'
            AND evidence->>'work'=%s AND evidence->>'manifest'=%s AND evidence->>'forecast' IS NOT NULL
            ORDER BY id DESC LIMIT 1''',(work,manifest)).fetchone()
        if latest:
            state['last_test']={k:latest[0].get(k) for k in ('page','revision','forecast','round_receipt','round_index','proof')}
    if state['forecast']:
        row=db.execute("SELECT result#>'{meta,target,discovery_pattern}' FROM ocr_shadow.reader_audit_v1 WHERE run_sha=%s",(state['forecast'],)).fetchone()
        state['frozen_pattern']=row[0] if row else None
    if work and manifest:
        from book_layout.agreement import check_disposition
        recoveries={r['forecast']:r for r, in db.execute("""SELECT d.result->'meta' FROM dictionary_shadow.figure_scan_index_v1 i
            JOIN ocr_shadow.reader_audit_v1 d USING(run_sha) WHERE i.pilot=%s AND i.stage='work frozen observation recovery v1'
            AND d.result#>>'{meta,work}'=%s ORDER BY d.result#>>'{meta,forecast}'""",(manifest,work))
            if r.get('disposition') in ('confirmed','contradicted')}
        superseded={key for key, in db.execute("""SELECT p->>0 FROM dictionary_shadow.figure_scan_index_v1 i
            JOIN ocr_shadow.reader_audit_v1 r USING(run_sha), LATERAL jsonb_array_elements(r.result->'pages') p
            WHERE i.pilot=%s AND i.stage='work whole page verdict supersession v1'""",(manifest,))}
        pending={}
        for event,failures,missing in db.execute("""SELECT e.evidence,d.result#>'{pages,0,failures}',d.result#>'{meta,unresolved}'
            FROM registry.events e JOIN ocr_shadow.reader_audit_v1 d ON d.run_sha=e.evidence->>'proof'
            WHERE e.kind='figure_layout_cursor' AND e.evidence->>'manifest'=%s AND e.evidence->>'work'=%s
            AND e.evidence->>'action'='checked' AND d.result->>'stage' IN ('work whole page layout verdict v1','local figure layout sample v1')
            ORDER BY e.id""",(manifest,work)):
            key=event['forecast']
            if key in recoveries or event['proof'] in superseded:
                continue
            if event.get('disposition',check_disposition(event['result'],failures))=='needs evidence':
                pending[key]=dict(page=event['page'],forecast=key,proof=event['proof'],reason=missing or failures or [event['result']])
            else:
                pending.pop(key,None)
        state['observation_repair']=dict(pending=len(pending),first=next(iter(pending.values()),None))
    return state


def freeze_retained_owners(db, manifest, epoch, f, layout):
    """Freeze a question on selected, already positioned text before opening the independent answers."""
    from .control import bind_branch_rules
    from .forecast import retained_owner_forecast
    from .learning import source_rule_revision
    from .grammar import FUJISHIRO
    from .review import figure_whole_build
    from ndl.compare_document_ocr import _figure_audit_receipt as get, _figure_review_store as save
    work,frame,t=f['work'],f['frame'],f['target']
    if work not in FUJISHIRO or not f.get('publisher_context') or not f['panels']:
        raise ValueError('This trial needs an illustrated Fujishiro entry with its saved text roles')
    census=db.execute("""SELECT evidence->>'receipt' FROM registry.events WHERE kind='figure_layout_pattern_census'
        AND evidence->>'manifest'=%s AND evidence->>'work'=%s ORDER BY id DESC LIMIT 1""",(manifest,work)).fetchone()[0]
    book=get(db,census)
    pool={fr:(0,0,None,dict(discovery_pattern=[census,*path]),False) for fr,_,path in book['pages']}
    if (frame not in pool or not any(s['title']=='Illustrated smith entries' and s['page']<=f['page']<=s['end_page']
                                     for s in book['meta']['section_sources'])):
        raise ValueError('This scan is outside the selected illustrated entries')
    rules=dict(db.execute("""SELECT DISTINCT ON (evidence->>'rule') evidence->>'rule',evidence->>'receipt'
        FROM registry.events WHERE kind='figure_layout_source_rule' AND evidence->>'manifest'=%s AND evidence->>'work'=%s
        ORDER BY evidence->>'rule',id DESC""",(manifest,work)))
    history=[e for e, in db.execute("""SELECT evidence FROM registry.events WHERE kind='figure_layout_cursor'
        AND evidence->>'manifest'=%s AND evidence->>'work'=%s AND (evidence?'rule' OR evidence?'branch_fit') ORDER BY id""",(manifest,work))]
    state=next(e for e in reversed(history) if e.get('rule') and e.get('revision'))
    revision=source_rule_revision(state,history,rules,census=census) or state
    overlay=rules.get('verified edition branch repairs')
    bind_branch_rules(pool,history,get(db,overlay)['pages'] if overlay else [],db=db)
    row=db.execute("""SELECT encode(source,'hex'), original_page, encode(text_sha,'hex'), dictionary_shadow.page_text_v1(id)
        FROM dictionary_shadow.page_locator_v1 WHERE id=%s""",(t['address'],)).fetchone()
    if (not row or row[:3]!=(t['source'],t['physical_page'],f['text_sha256'])
            or not any(r[0]==t['physical_page'] and r[2]==frame and t['address'] in r[1] for r in layout['pages'])):
        raise ValueError('Selected text or rectangle register changed')
    base=pool[frame][3].get('branch_link_rule',revision['rule'])
    proposal=retained_owner_forecast(f,row[3],rules,base)
    meta=dict(forecast=epoch,work=work,frame=frame,page=f['page'],original=t['source'],layout=t['layout'],text_sha256=row[2],
              section='Illustrated smith entries',census=census,edition_rules=rules,revision=revision['revision'],
              build=figure_whole_build(),primary=base,zero_streak_credit=True)
    pin=save(db,manifest,digest([meta,proposal]),'work retained semantic forecast v1',meta,[proposal])
    return dict(receipt=pin,**meta,**proposal)


def inspect_page(db, work, page, *, recheck=False, reforecast=False, semantics=False, compare=False, forecast=None, comparison=None):
    """Reopen the latest scored forecast and its independent readings on one physical page."""
    from ndl.compare_document_ocr import _figure_audit_receipt as receipt
    item = db.execute("""SELECT evidence FROM registry.events WHERE kind='figure_layout_cursor'
        AND evidence->>'work'=%s AND evidence->>'page'=%s AND evidence->>'action' IN ('checked','qualified')
        AND (%s::text IS NULL OR evidence->>'forecast'=%s) ORDER BY id DESC LIMIT 1""",
        (work,str(page),forecast,forecast)).fetchone()
    if not item:
        raise ValueError(f'No completed check for {work}, page {page}')
    event = item[0]
    focus = receipt(db,event['forecast'])['meta']
    target = focus['target']
    layout = receipt(db,target['layout'])
    source = receipt(db,layout['meta']['source_screen'])
    if source['source'] != target['source'] or focus['frame'] != event['frame']:
        raise ValueError('Source or frame differs from the scored forecast')
    if (semantics or recheck or reforecast or compare) and db.execute("""SELECT 1 FROM dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 r USING(run_sha),
                LATERAL jsonb_array_elements(r.result->'pages') p WHERE i.pilot=%s
                AND i.stage='work whole page verdict supersession v1' AND p->>0=%s LIMIT 1""",
                (event['manifest'],event['proof'])).fetchone():
        return dict(status='superseded verdict',forecast=event['forecast'],verdict=event['proof'])
    if reforecast:
        from book_layout.forecast import figure_layout_forecast
        from book_layout.local_review import local_whole_layout_vote
        from book_layout.review import figure_whole_build
        from ndl.compare_document_ocr import _figure_review_store
        if not target.get('whole_page'):
            raise ValueError('A whole-page comparison requires a frozen whole-page forecast')
        build=figure_whole_build()
        replay_target=dict(target,whole_build=build,selection='directed same-frame replay')
        if not replay_target.get('publisher_grammar'):
            state=edition_state(db,work,event['manifest'])
            if state['grammar']:replay_target['publisher_grammar']=state['grammar']
        checked=db.execute("""SELECT evidence->>'receipt' FROM registry.events WHERE kind='figure_layout_source_rule'
            AND evidence->>'manifest'=%s AND evidence->>'work'=%s AND evidence->>'rule'='independently checked print edges'
            ORDER BY id DESC LIMIT 1""",(event['manifest'],work)).fetchone()
        if checked:
            rows=receipt(db,checked[0])['pages']
            indices=[i for i,r in enumerate(rows) if r['frame']==focus['frame'] and r['judge_after'] and not r['judge_before']]
            if indices:replay_target['checked_print_edges']=[checked[0],indices]
        revision=digest([focus['revision'],build,replay_target.get('publisher_grammar')])
        new=figure_layout_forecast(db,dict(work=work,work_id=focus['work_id']),replay_target,layout['stage'],
                                  focus['rule'],revision,True,all_panels=True,geometry=focus.get('geometry',()),
                                  folio=focus.get('folio_model'))
        new['previous_forecast']=event['forecast']
        key=_figure_review_store(db,event['manifest'],digest(new),'frozen figure passage forecast v1',new,[])
        reg=new.get('region_register',{})
        vote=local_whole_layout_vote(db,new,diagnostic=True)
        paired=dict(previous=event['forecast'],forecast=key,original=target['source'],fresh_streak_credit=0)
        evidence=_figure_review_store(db,event['manifest'],digest([paired,vote]),'directed whole-page forecast comparison v1',paired,[vote])
        return dict(work=work,page=page,original=target['source'],previous=event['forecast'],forecast=key,
                    comparison=evidence,local_proofs=vote['proofs'],local_unresolved=vote['unresolved'],
                    fresh_streak_credit=0,unchanged_pictures=new['panels']==focus['panels'],
                    primary=[len(v['spans']) for v in (focus,new)],
                    supplementary=[len(v.get('source_passages',[])) for v in (focus,new)],
                    register=reg.get('reading'),registered=reg.get('provided'),unresolved=reg.get('holds',[]),
                    proposed_subjects=new.get('native_subject_candidates',{}),table_detections=new.get('table_detections',{}),
                    leaf_sections=new.get('leaf_sections',[]))
    if compare:
        return freeze_retained_owners(db,event['manifest'],event['forecast'],focus,layout)
    proof=receipt(db,event['proof'])
    vote=proof['pages'][0] if proof['pages'] else proof['meta']
    if semantics:
        from book_layout.agreement import reviewed_passages
        return reviewed_passages(db,proof['pilot'],event['forecast'],focus,vote,comparison)
    if recheck:
        from book_layout.agreement import check_disposition
        from book_layout.local_review import local_page_agrees, local_whole_layout_vote, local_layout_vote
        from ndl.compare_document_ocr import _figure_review_store
        if check_disposition(event['result'],vote.get('failures',[]))!='needs evidence':
            raise ValueError('The saved observation already has a verdict')
        key=event['forecast']
        recovered=db.execute('''SELECT i.run_sha,r.result->'meta' FROM dictionary_shadow.figure_scan_index_v1 i
            JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) WHERE i.pilot=%s AND i.stage='work frozen observation recovery v1'
            AND r.result#>>'{meta,forecast}'=%s AND r.result#>>'{meta,frame}'=%s AND r.result#>>'{meta,prior}'=%s
            AND r.result#>>'{meta,disposition}' IN ('confirmed','contradicted') ORDER BY i.run_sha''',
            (proof['pilot'],key,focus['frame'],event['proof'])).fetchall()
        if recovered and len({r[1]['disposition'] for r in recovered})==1:
            return dict(recovered[0][1],receipt=recovered[0][0],corroborating_receipts=[r[0] for r in recovered[1:]])
        if (proof['stage']=='local figure layout sample v1'
                and 'hosted packet held' not in vote.get('unresolved',[])):
            if target.get('whole_page'):
                check=local_whole_layout_vote(db,dict(focus,epoch=key))
                result='independent whole-page check unavailable'
                if check['complete'] and check['proofs']:
                    result='exact' if local_page_agrees(focus,check) else 'independent page register differs'
            else:
                from .forecast import figure_layout_score
                check=local_layout_vote(db,dict(focus,epoch=key))
                result,_=figure_layout_score(focus,[check],'sound' if check['complete'] else 'open')
        else:
            recovered=db.execute("""SELECT i.run_sha,r.result#>'{pages,0}' FROM dictionary_shadow.figure_scan_index_v1 i
                JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) WHERE i.pilot=%s AND i.source=%s
                AND i.stage='work whole page layout verdict v1' AND r.result#>>'{meta,frame}'=%s
                AND r.result#>>'{meta,whole_build}'=%s AND r.result#>>'{meta,work}'=%s
                AND r.result#>>'{meta,focus_epoch}'=%s""",(proof['pilot'],key,focus['frame'],target.get('whole_build'),work,key)).fetchone()
            observed=recovered[1] if recovered else vote
            check=dict(proof=recovered[0] if recovered else event['proof'],
                       missing=observed.get('failures') or observed.get('unresolved',[]))
            result=recovered[1]['result'] if recovered else event['result']
        replay=dict(work=work,page=page,frame=focus['frame'],forecast=key,prior=event['proof'],
                    result=result,disposition=check_disposition(result,check.get('missing',[])),
                    observation=check,zero_streak_credit=True)
        return dict(replay,receipt=_figure_review_store(db,proof['pilot'],digest(replay),
                    'work frozen observation recovery v1',replay,[]))
    candidates=[dict(receipt=key,stage=stage,observation=observation) for key,stage,observation in db.execute("""
        SELECT i.run_sha,i.stage,v FROM dictionary_shadow.figure_scan_index_v1 i
        JOIN ocr_shadow.reader_audit_v1 r USING(run_sha), LATERAL jsonb_array_elements(r.result->'pages') v
        WHERE i.pilot=%s AND i.stage LIKE 'work page-bound %%' AND r.result#>>'{meta,work}'=%s AND v->>'frame'=%s
          AND v->>'source'=%s AND v->>'layout'=%s AND v->>'page'=%s ORDER BY i.run_sha""",
        (proof['pilot'],work,event['frame'],target['source'],target['layout'],str(page)))]
    return dict(work=work,page=page,physical_page=target['physical_page'],original=source['meta']['path'],
        original_sha256=target['source'],frame=event['frame'],forecast=event['forecast'],verdict=event['proof'],
        revision=event['revision'],result=event['result'],streak_at_check=event['streak'],
        rectangle_units='0..10000 from top left of the original',pictures=focus['panels'],
        predicted_choices=focus.get('owner_pairs',{}),reviewed_bounds=vote.get('bounds',{}),
        agreed_passages=vote.get('agreed_passages',{}),readers=vote.get('readers',{}),
        selection=target.get('selection'),pattern=target.get('discovery_pattern'),publisher_grammar=focus.get('publisher_grammar'),
        page_evidence=candidates,
        primary_passages=focus['spans'],supplementary_passages=focus.get('source_passages',[]),
        failures=vote.get('failures',vote.get('unresolved',[])),
        semantic_contrast=focus.get('semantic_contrast'),missing_observation=event.get('missing_observation'))


def _layout_slot(rule, page, pages):
    if rule=='page side':
        return str(page%2)
    if rule=='section and side':
        return f'{min(3,4*(page-1)//pages)}:{page%2}'
    return '*'


def figure_layout_prediction(work_row, page):
    slot=_layout_slot(work_row['rule'],page,work_row['pages'])
    anchor=work_row['anchors'].get(slot,work_row['anchors'].get('*'))
    return dict(rule=work_row['rule'],revision=work_row['revision'],
                reference=anchor[1] if anchor else None,prediction=anchor[0] if anchor else None)


def _layout_signature(detections):
    figures={tuple(d[2:6]) for d in detections if d[0]==6}
    captions={tuple(d[2:6]) for d in detections if d[0]==2}
    if not figures:
        return (0,len(captions),-1,-1)
    x,y,r,b=max(sorted(figures),key=lambda box:(box[2]-box[0])*(box[3]-box[1]))
    return (len(figures),len(captions),min(2,3*(x+r)//20000),min(2,3*(y+b)//20000))


def _layout_fit(wid, pages, examples, related, version):
    """Select revisions on development errors and a fresh gate for each challenger."""
    def prototype(records):
        if not records:
            return None
        votes=Counter(r[2] for r in records)
        label=min(votes,key=lambda s:(-votes[s],s))
        return [list(label),min(r[3] for r in records if r[2]==label)]

    train=[r for r in examples if r[1]<45]
    develop=[r for r in examples if 45<=r[1]<60]
    base=prototype(train)
    chosen=dict(rule='work majority',pages=pages,anchors={'*':base},revision=digest([version,wid,'work majority',base]))
    def correct(model, records):
        return sum(figure_layout_prediction(model,r[0])['prediction']==list(r[2]) for r in records)
    attempts=[]
    for ix,rule in enumerate(('page side','section and side','related volume')):
        slots=defaultdict(list)
        for r in train:
            slots[_layout_slot(rule,r[0],pages)].append(r)
        anchors=({'*':related} if rule=='related volume' else
                 {'*':base,**{s:prototype(group) for s,group in sorted(slots.items())}})
        if not any(anchors.values()) or anchors==chosen['anchors'] or correct(chosen,develop)==len(develop):
            continue
        candidate=dict(rule=rule,pages=pages,anchors=anchors,revision=digest([version,wid,rule,anchors]))
        gate=[r for r in examples if 60+8*ix<=r[1]<68+8*ix]
        old,new=correct(chosen,develop),correct(candidate,develop)
        before,after=correct(chosen,gate),correct(candidate,gate)
        accepted=new>old and after>before
        attempts.append([rule,len(develop),old,new,len(gate),before,after,accepted])
        if accepted:
            chosen=candidate
    holdout=[r for r in examples if r[1]>=84]
    return dict(chosen,attempts=attempts,training=len(train),verification=[correct(chosen,holdout),len(holdout)])


def figure_layout_trial(db, manifest):
    """Replay the mechanical layout forecast. Keep the frozen crop draw outside all training and gates."""
    from db.library_store import connect
    from ndl.compare_document_ocr import _figure_audit_receipt, _figure_review_store
    stage='per-work layout hypothesis v1'
    draw=db.execute("""SELECT run_sha FROM dictionary_shadow.figure_scan_index_v1
        WHERE pilot=%s AND stage='all candidate figures blind spot check v1'""",(manifest,)).fetchone()
    if not draw:
        raise ValueError('Missing independent figure draw')
    roster=_figure_audit_receipt(db,manifest)
    volumes={f'book:NDL:{pid}':group for pid,group in db.execute("""SELECT pid,work_id::text
        FROM catalogue.ndl_volumes WHERE work_id IS NOT NULL AND work_id::text<>''""")}
    version=digest([stage,manifest,draw[0],sorted(volumes.items()),'scene signature v1'])
    saved=db.execute("""SELECT run_sha FROM dictionary_shadow.figure_scan_index_v1
        WHERE pilot=%s AND source=%s AND stage=%s""",(manifest,version,stage)).fetchone()
    if saved:
        return saved[0],dict(_figure_audit_receipt(db,saved[0])['pages'])
    frozen={r[5] for r in _figure_audit_receipt(db,draw[0])['pages']}
    pilot=_figure_audit_receipt(db,roster['meta']['parent_layout'])['pilot']
    by_work=defaultdict(dict)
    layouts=[]
    with db.cursor() as cur:
        for receipt,rows in cur.stream("""SELECT i.run_sha,r.result->'pages'
            FROM dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 r USING(run_sha)
            WHERE i.pilot=%s AND i.stage ~ '^NDL layout pages [0-9]+ [0-9]+$' ORDER BY i.source,i.stage""",(pilot,)):
            layouts.append(receipt)
            for physical,addresses,frame,size,det,_ in rows:
                if frame in frozen:
                    continue
                signature=_layout_signature(det)
                fold=int(frame[:12],16)%100
                for address in addresses:
                    wid,page=divmod(address,10000)
                    by_work[wid].setdefault(frame,(page,fold,signature,[receipt,physical]))
    parent=_figure_audit_receipt(db,roster['meta']['parent_layout'])['meta']
    if digest(layouts)!=parent['receipts_root']:
        raise ValueError('Layout forecast inputs differ from the selected release')
    # Only training frames from a different volume of the same registered NDL work can supply a donor.
    family=defaultdict(list)
    for work in roster['pages']:
        wid=work['work_id']
        if group:=volumes.get(work['work']):
            family[group].append(wid)
    results=[]
    for work in roster['pages']:
        wid=work['work_id']; group=volumes.get(work['work'])
        donor=[r for other in family.get(group,()) if other!=wid for r in by_work[other].values() if r[1]<45]
        related=None
        if donor:
            counts=Counter(r[2] for r in donor)
            label=min(counts,key=lambda s:(-counts[s],s))
            related=[list(label),min(r[3] for r in donor if r[2]==label)]
        results.append([wid,_layout_fit(wid,work['stats']['pages'],list(by_work[wid].values()),related,version)])
    scores=Counter()
    for _,w in results:
        scores.update(works=1,attempts=len(w['attempts']),promoted=sum(a[-1] for a in w['attempts']),
                      correct=w['verification'][0],tested=w['verification'][1],untested=int(not w['verification'][1]))
    meta=dict(draw=draw[0],layout=roster['meta']['parent_layout'],counts=dict(scores),
              signature=['distinct figures','distinct captions','largest figure column third','largest figure row third'],
              score='Exact detector signature on independent frames. Source pixels, OCR and caption ownership require separate checks.',
              attempt_fields=['rule','development pages','old correct','new correct','fresh gate pages','old correct','new correct','promoted'],
              split='Frame hash modulo 100: fit 0–44, develop 45–59, three disjoint gates 60–83, report 84–99. Exclude every frame in the independent crop draw.')
    with connect() as writer:
        key=_figure_review_store(writer,manifest,version,stage,meta,results)
    return key,dict(results)


def figure_layout_cursor(db, manifest):
    row=db.execute("""SELECT evidence FROM registry.events WHERE kind='figure_layout_cursor'
        AND evidence->>'manifest'=%s ORDER BY id DESC LIMIT 1""",(manifest,)).fetchone()
    return row[0] if row else {}


def _layout_round_rows(db, state):
    from ndl.compare_document_ocr import _figure_audit_receipt
    if not state.get('round_receipt'):
        return [[state['forecast'],state['frame'],state.get('hosted',False)]]
    doc=_figure_audit_receipt(db,state['round_receipt'])
    if (doc['stage']!='frozen work layout batch v1' or doc['pilot']!=state['manifest'] or
            (doc['meta']['work'],doc['meta']['revision'])!=(state['work'],state['revision'])):
        raise ValueError('Layout batch differs from the active source or revision')
    rows=doc['pages'][state['round_index']:]
    if not rows or rows[0][:2]!=[state['forecast'],state['frame']]:
        raise ValueError('Cursor differs from its ordered frozen batch')
    return rows


def figure_layout_pending(db, manifest):
    from ndl.compare_document_ocr import _figure_audit_receipt
    state=figure_layout_cursor(db,manifest)
    if state.get('action')!='frozen':
        return []
    return [dict(_figure_audit_receipt(db,key)['meta'],epoch=key)
            for key,frame,hosted in _layout_round_rows(db,state)]


def figure_layout_focus(db, manifest, expected_epoch=None):
    from ndl.compare_document_ocr import _figure_audit_receipt
    state=figure_layout_cursor(db,manifest)
    if state.get('action')=='frozen':
        key=expected_epoch or state['forecast']
        if key!=state['forecast'] and not any(row[0]==key for row in _layout_round_rows(db,state)):
            return None
        return dict(_figure_audit_receipt(db,key)['meta'],epoch=key)
