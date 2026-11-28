"""Advance the single active source through frozen guesses, checks, repairs and qualification."""

from book_layout.runtime import edition_id
import json
import os
import time
from book_layout.grammar import RULE as PUBLISHER_GRAMMAR_RULE
from book_layout.learning import (
    _learn_pictured_writing, _learn_print_edges, _test_print_owners,
    _test_print_repairs, source_rule_revision,
)
from pathlib import Path
from book_layout.learning import branch_passage_fit
from book_layout.sources import load_source_frames
from book_layout.agreement import PASS_RESULTS, bounded_owners, check_disposition


def bind_branch_rules(pool,history,enrolled=(),*,db=None):
    """Restore only the deepest tested ancestor for each original in this edition."""
    rules={(tuple(f['pattern']),f['field']):f['rule'] for f in enrolled}
    for e in history:
        if fit:=e.get('branch_fit'):
            rules[tuple(fit['pattern']),fit['field']]=fit['rule']
    if db is not None and rules and pool:
        from ndl.compare_document_ocr import _figure_audit_receipt
        from collections import defaultdict
        groups=defaultdict(set)
        for frame,(_,_,_,target,_) in pool.items():
            path=target.get('discovery_pattern',[])
            for depth in range(1,len(path)+1):groups[tuple(path[:depth])].add(frame)
        current={path[0] for path in groups}
        if len(current)==1:
            snapshot=_figure_audit_receipt(db,next(iter(current)))
            old_docs={}
            for (path,field),rule in list(rules.items()):
                if path[0] in current:continue
                if path[0] not in old_docs:old_docs[path[0]]=_figure_audit_receipt(db,path[0])
                old=old_docs[path[0]]
                if old['pilot']!=snapshot['pilot'] or any(old['meta'].get(k)!=snapshot['meta'].get(k) for k in ('work','layout_pilot')):continue
                domain={row[0] for row in old['pages'] if isinstance(row[2],list) and tuple(row[2][:len(path)-1])==path[1:]}
                # Transfer across a new hierarchy only when the physical source frames match exactly.
                for branch,frames in groups.items():
                    if frames==domain:rules.setdefault((branch,field),rule)
    for _,_,_,target,_ in pool.values():
        path=tuple(target.get('discovery_pattern',()))
        for field in ('branch_panel_repair','branch_link_rule'):
            target.pop(field,None)
            for length in range(len(path),0,-1):
                if (path[:length],field) in rules:
                    target[field]=rules[path[:length],field]
                    break


def discovery_frame(db, pool, possible, history, streak):
    """Select one uncovered layout for learning, protecting ten prespecified random frames."""
    from book_layout.sampling import discovery_pattern_order
    if streak or len(possible)<=10:
        return None
    # The rank was frozen from source identity and frame hash before either reviewer saw the page.
    by_rank=sorted(possible,key=lambda item:(item[1],item[3]['frame']))
    protected={item[3]['frame'] for item in by_rank[:10]}
    examined={tuple(e['discovery_pattern']) for e in history if e.get('discovery_pattern')
              and e['action'] in ('checked','qualified')}
    available={t['frame'] for _,_,_,t,_ in possible if t.get('discovery_pattern')
               and tuple(t['discovery_pattern']) not in examined and t['frame'] not in protected}
    if not available:
        return None
    ordered,census=discovery_pattern_order(db,pool,available)
    if not ordered:return None
    chosen=ordered[0]
    mark=census.get('landmarks',{}).get(chosen,{})
    if mark:
        pool[chosen][3]['discovery_question']='Does the print show a contents listing, a section opening, a running heading, or ordinary prose here? Locate the evidence.'
        return chosen
    if db is None:return chosen
    from ndl.compare_document_ocr import _figure_audit_receipt
    from book_layout.learning import repaired_print_panels
    from book_layout.print_geometry import CATALOGUE_RULES
    path=pool[chosen][3]['discovery_pattern']
    inherited=next((e['panel_fit']['rule'] for e in reversed(history) if e.get('panel_fit')),None)
    cached={}
    for frame in [v for v in ordered if pool[v][3]['discovery_pattern']==path][:12]:
        target=pool[frame][3];rule=target.get('branch_panel_repair',inherited)
        if not rule or rule in ('publisher','paper boundaries',*CATALOGUE_RULES):continue
        key=target['layout']
        if key not in cached:
            cached[key]={r[2]:[d[2:6] for d in r[4] if d[0]==6] for r in _figure_audit_receipt(db,key)['pages']}
        boxes=cached[key].get(frame,[])
        if repaired_print_panels(boxes,boxes,rule)!=[list(b) for b in sorted(set(map(tuple,boxes)))]:
            target['discovery_question']='Do the disputed detector boxes enclose independent pictures, touching pictures, or other printed marks? Locate the evidence.'
            return frame
    return chosen


def figure_qualification_replay(db,manifest,history,last):
    """Reopen the ordered forecasts, whole-page decisions and original frames before promoting a work."""
    from db.l1_linkage import _image_whole_reader_pair
    from book_layout.runtime import digest
    from ndl.compare_document_ocr import _figure_audit_frame,_figure_audit_receipt as get,_figure_review_store
    from book_layout.local_review import local_whole_layout_vote, local_whole_calibration_frames
    from book_layout.sampling import edition_state
    trials=[e for e in history if e['action'] in ('checked','qualified') and e.get('window')==last['window']][-9:]+[last]
    frames=[e['frame'] for e in trials];rev=last['revision']
    census=edition_state(db,last['work'],manifest,last)['census']
    issue=None;completed=[];layouts=[]
    retired={k for k, in db.execute("""SELECT p->>0 FROM dictionary_shadow.figure_scan_index_v1 i
        JOIN ocr_shadow.reader_audit_v1 r USING(run_sha), LATERAL jsonb_array_elements(r.result->'pages') p
        WHERE i.pilot=%s AND i.stage='work whole page verdict supersession v1'""",(manifest,))}
    if (len(set(frames))!=10 or set(frames)&local_whole_calibration_frames(db,manifest) or
        any(e['result'] not in PASS_RESULTS or e['streak']!=i or e['revision']!=rev or e['proof'] in retired or e['calibration']
            for i,e in enumerate(trials,1))):issue='Repeated, superseded or interrupted trials'
    for e in trials:
        if issue:break
        forecast=get(db,e['forecast']);f=forecast['meta'];t=f['target'];layout=get(db,t['layout']);batch=get(db,e['round_receipt'])
        report=get(db,e['proof']);frame=e['frame']
        loc=db.execute("""SELECT encode(source,'hex'),original_page,encode(text_sha,'hex') FROM
            dictionary_shadow.page_locator_v1 WHERE id=%s""",(t['address'],)).fetchone()
        if (f['work']!=last['work'] or f['frame']!=frame or f['revision']!=rev or f['calibration'] or
            not census or t.get('discovery_pattern',[])[:1]!=[census] or
            not t.get('whole_build') or t.get('selection')=='pattern discovery' or not t.get('whole_page') or batch['pages'][e['round_index']][:2]!=[e['forecast'],frame]
            or (forecast['pilot'],batch['pilot'],report['pilot'])!=(manifest,)*3 or
            loc!=(t['source'],t['physical_page'],f['text_sha256'])):issue='Frozen trial or selected original differs';break
        page=next((p for p in layout['pages'] if p[2]==frame and t['address'] in p[1] and p[0]==t['physical_page']),None)
        if layout['source']!=t['source'] or not page:issue='Original geometry differs';break
        _figure_audit_frame(db,t['source'],t['physical_page'],layout,frame,page[3])
        if report['stage']=='local figure layout sample v1':
            repeat=local_whole_layout_vote(db,f)
            if not repeat['complete'] or repeat!=report['meta']:issue='Independent local register differs';break
        elif report['stage']=='work whole page layout verdict v1':
            m=report['meta'];d=report['pages'][0]
            if (d['result']!=e['result'] or d['failures'] or m.get('whole_build')!=t['whole_build'] or
                (m['work'],m['frame'],m['focus_epoch'])!=(f['work'],frame,e['forecast']) or m['sample']!=t):
                issue='Whole-page verdict differs';break
            pair=_image_whole_reader_pair(db,manifest,e['forecast'],f,d)
            if not pair:issue='Independent optical provenance differs';break
            answers={};mark_reads={}
            mark_bounds=d.get('bounds',{}).get('non_text_marks',{})
            for role in ('sol','terra'):
                pins=pair[1][role];answer=get(db,pins['receipt'])['pages'][0]
                answers[role]=answer
                if not answer['complete'] or set(answer['misplaced'])-set(mark_bounds.get(role,[])) or answer['omitted'] or answer.get('bad_crops') or not answer.get('candidate_scope_complete'):
                    issue='An optical witness has incomplete coverage';break
                for k in d['readers'][role]:
                    doc=get(db,k);observation=doc['meta']
                    if mark_bounds and doc['stage']=='work complete page mark geometry reader v1':
                        session=observation['telemetry'].get('session')
                        if role in mark_reads or not session or pins['model']!=observation['telemetry'].get('model'):
                            issue='Mark witness differs from the registered reviewer';break
                        marks=doc['pages'][0]['marks'] if doc['pages'] else []
                        mark_reads[role]=(session,[dict(z,rect=[10*z['rect'][j] for j in ('left','top','right','bottom')]) for z in marks])
                    if (observation['frame'],observation['role'],observation['forecast'])!=(frame,role,e['forecast']):
                        issue='A supporting observation belongs to another page';break
            if not issue and mark_bounds:
                from book_layout.text_layout import figure_confirmed_marks,figure_mark_role_order
                owners={role:{sid:tuple(g['owners']) for g in a['groups'] for sid in g['passages']} for role,a in answers.items()}
                confirmed=figure_confirmed_marks(f.get('mark_hypotheses',[]),{r:v[1] for r,v in mark_reads.items()},owners)
                if len({v[0] for v in mark_reads.values()})!=2:issue='Missing independent mark receipts';break
                for role,a in answers.items():
                    floating={sid for sid,readers in confirmed.items() if role in readers}
                    folios=a.get('folios')
                    if folios is not None:folios=[dict(z,rect=[10*z['rect'][j] for j in ('left','top','right','bottom')]) for z in folios]
                    if not set(mark_bounds.get(role,[]))<=floating or not figure_mark_role_order(
                            f['text_layout'],a['primary_order'],folios,a['misplaced'],floating):
                        issue='Bounded mark or strict passage order differs on replay';break
            if not issue:
                catalog={s['id']:s for s in [*f['spans'],*f.get('source_passages',[])]}
                recorded=d.get('bounds',{})
                if (bounded_owners(f,catalog,answers)!=recorded.get('owners',{}) or
                        bool(recorded)!=(e['result']=='bounded')):
                    issue='The bounded alternatives differ from the original independent decisions';break
        else:issue='Unexpected verdict stage';break
        if not issue:
            completed.append(frame)
            layouts.append([bool(f['panels']),t.get('layout_family'),len(f['panels']),len(f['spans'])])
    rows=[[e['frame'],e['forecast'],e['proof']] for e in trials]
    key=_figure_review_store(db,manifest,digest([rows,census,'qualification replay v1']),'work whole qualification replay v1',
        dict(work=last['work'],revision=rev,edition_census=census,passed=issue is None,reopened=len(completed),issue=issue,checked_layouts=layouts,
             exact=sum(e['result']=='exact' for e in trials),bounded=sum(e['result']=='bounded' for e in trials)),rows)
    return key,issue


def figure_layout_controller(manifest, pilot, deadline):
    """Resume the current forecast, record its independent check, then choose one new page."""
    from collections import defaultdict
    from db.library_store import connect,Jsonb
    from book_layout.forecast import figure_layout_forecast, figure_layout_project, figure_layout_score
    from book_layout.panels import figure_geometry_feedback, figure_learn_folios
    from book_layout.passages import figure_entry_feedback, figure_entry_panel_witnesses
    from book_layout.sampling import figure_layout_cursor, figure_layout_focus
    from book_layout.runtime import digest
    from ndl.compare_document_ocr import _figure_audit_receipt,_figure_review_store
    from book_layout.review import figure_unpositioned_labels, figure_whole_build
    from book_layout.local_review import local_layout_vote, local_whole_layout_vote, local_whole_calibration_frames
    with connect() as db:
        if not db.execute("SELECT pg_try_advisory_lock(hashtextextended(%s,0))",('layout controller '+manifest,)).fetchone()[0]:
            return 0
        roster=_figure_audit_receipt(db,manifest)['pages']
        sources={w['work']:w for w in roster}
        families=dict(db.execute("SELECT 'book:NDL:'||pid,work_id::text FROM catalogue.ndl_volumes WHERE work_id IS NOT NULL AND work_id::text<>''"))
        window=db.execute("""SELECT evidence->>'ceiling',evidence->>'window' FROM registry.events
            WHERE kind='figure_layout_native_window' AND evidence->>'manifest'=%s ORDER BY id DESC LIMIT 1""",(manifest,)).fetchone()
        whole=bool(window and window[1] and window[1].startswith('source-layout-full-'))
        build=figure_whole_build() if whole else None
        manager=None
        if whole and os.environ.get('SWORD_FIGURE_OWNER'):
            grant_window=db.execute("""SELECT evidence FROM registry.events WHERE kind='figure_layout_native_window'
                AND evidence->>'window'=%s AND evidence->>'manifest'=%s ORDER BY id DESC LIMIT 1""",(window[1],manifest)).fetchone()[0]
            manager=dict(owner=os.environ['SWORD_FIGURE_OWNER'],task=grant_window['task'],threshold_start=grant_window['baseline'],
                absolute_ceiling=grant_window['ceiling'],validation_reserve=65536,sol_dispatch='direct',sol_batch_tokens=80000,
                sol_request_reserve=40000,sol_timeout_seconds=100,deadline=deadline,
                work_directory=str(Path(os.environ['BOOK_LAYOUT_WORK_DIRECTORY'])/('window-'+str(grant_window['baseline']))))
        histories=defaultdict(list)
        for event, in db.execute("SELECT evidence FROM registry.events WHERE kind='figure_layout_cursor' AND evidence->>'manifest'=%s ORDER BY id",(manifest,)):
            histories[event.get('work')].append(event)
        plan_key=digest([manifest,window[1],'random original frames']) if whole else digest([manifest,'one fresh page per check v1'])
        grant=db.execute("""SELECT r.result->'meta'->'grant_scope',r.result->'pages' FROM dictionary_shadow.figure_scan_index_v1 i
            JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) WHERE i.pilot=%s AND i.stage='work figure hosted eligibility v1'
            ORDER BY jsonb_array_length(r.result->'pages') DESC,i.run_sha LIMIT 1""",(manifest,)).fetchone()
        if not grant:
            raise ValueError('Missing hosted scope')
        named=grant[0]['named_pages']; eligible=dict(grant[1])
        def record(action,work,**details):
            event=dict(manifest=manifest,action=action,work=work,**details)
            if whole:event['window']=window[1]
            with db.transaction():
                if event.get('abandoned_round'):
                    db.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',('layout exposure '+manifest,))
                    retire_tail(event,bind=True)
                db.execute("INSERT INTO registry.events(kind,evidence) VALUES('figure_layout_cursor',%s)",(Jsonb(event),))
            histories[work].append(event)
            print(json.dumps({k:v for k,v in event.items() if k!='manifest'}),flush=True)
            return event
        by_source_local={s for s, in db.execute("""SELECT DISTINCT source FROM dictionary_shadow.figure_scan_index_v1
            WHERE pilot=%s AND (stage LIKE 'source-verified numbered oshigata %%' OR stage='English reference printed figure source replay')""",(pilot,))}
        exposed_shinto_scans=set(json.loads(os.environ['BOOK_LAYOUT_EXPOSED_SHINTO_SCANS']))
        heldout={r[5] for r in _figure_audit_receipt(db,os.environ['BOOK_LAYOUT_HOLDOUT_RECEIPT'])['pages']}
        earlier={frame for frame, in db.execute("""SELECT DISTINCT r.result#>>'{meta,frame}'
            FROM dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 r USING(run_sha)
            WHERE i.pilot=%s AND i.stage=ANY(%s)""",(manifest,['work figure association v1','work figure reviewer v1']))}
        if whole:
            earlier.update(local_whole_calibration_frames(db,manifest))
            # Keep all earlier reader exposures out of prospective scoring, even when an earlier test stopped mid-round.
            earlier.update(f for f, in db.execute("""SELECT DISTINCT r.result#>>'{meta,frame}' FROM dictionary_shadow.figure_scan_index_v1 i
                JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) WHERE i.pilot=%s AND r.result#>>'{meta,frame}' IS NOT NULL AND
                (i.stage LIKE '%%optical vote%%' OR i.stage LIKE 'work complete page %% reader v1' OR
                 i.stage IN ('work figure blind tile v2','work figure layout sample v1','work whole page layout verdict v1'))""",(manifest,)))
            for pages, in db.execute("""SELECT r.result->'pages' FROM dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 r USING(run_sha)
                WHERE i.pilot=%s AND i.stage IN ('work publisher spread entries blind forecast v1','publisher pattern independent ten freeze v1')""",(manifest,)):
                earlier.update(r['frame'] for r in pages)
        def retire_tail(event,bind=False):
            if not event.get('abandoned_round'): return
            if 'retired_exposed' in event:
                earlier.update(event['retired_exposed'])
                return
            rows=_figure_audit_receipt(db,event['abandoned_round'])['pages'][event.get('retire_from',event['round_index']+1):]
            if bind:
                claimed={key for key, in db.execute("""SELECT DISTINCT evidence->>'focus' FROM registry.events
                    WHERE kind='figure_reviewer_dispatch' AND evidence->>'manifest'=%s AND evidence->>'focus'=ANY(%s)""",
                    (manifest,[key for key,frame,hosted in rows]))}
                rows=[r for r in rows if not r[2] or r[0] in claimed]
                event['retired_exposed']=sorted({r[1] for r in rows})
            earlier.update(frame for key,frame,hosted in rows)
        for events in histories.values():
            for event in events:
                retire_tail(event)
        def start_page(name, batch, index, streak):
            forecast,frame,hosted=_figure_audit_receipt(db,batch)['pages'][index]
            f=_figure_audit_receipt(db,forecast)['meta']
            return record('frozen',name,forecast=forecast,frame=frame,page=f['page'],streak=streak,
                          revision=f['revision'],rule=f['rule'],hosted=hosted,calibration=f['calibration'],
                          **({'discovery_pattern':f['target']['discovery_pattern']} if f['target'].get('selection')=='pattern discovery' else {}),
                          geometry=f.get('geometry',[]),folio_model=f.get('folio_model',{}),round_receipt=batch,round_index=index)
        cache_name=None
        next_rule_poll=0;rule_tip=None
        examined_ahead=set()
        state=figure_layout_cursor(db,manifest)
        while time.time()+5<deadline:
            name=state.get('work')
            if state.get('action')=='roster exhausted':
                if not whole:return 0
                changed=db.execute("""SELECT 1 FROM registry.events WHERE kind='figure_layout_source_rule'
                    AND evidence->>'manifest'=%s AND id>(SELECT max(id) FROM registry.events WHERE
                    kind='figure_layout_cursor' AND evidence->>'window'=%s AND evidence->>'action'='roster exhausted') LIMIT 1""",
                    (manifest,window[1])).fetchone()
                if not changed:
                    time.sleep(min(60,max(0,deadline-time.time())))
                    continue
            closed={'applied','exhausted','independent check held','method unresolved','exhaustively checked short work'}
            if not name or state['action'] in closed:
                retired={source:next((e for e in reversed(events) if e['action'] in closed and (not whole or e.get('window')==window[1])),{})
                         for source,events in histories.items()}
                remaining=[w for w in roster if not retired.get(w['work'])]
                reopened=set()
                if whole:
                    reopened={w for w, in db.execute("""SELECT d.evidence->>'work' FROM registry.events d WHERE
                        d.kind='figure_layout_source_rule' AND d.evidence->>'manifest'=%s AND d.evidence->>'work'=ANY(%s)
                        AND d.id>(SELECT max(c.id) FROM registry.events c WHERE c.kind='figure_layout_cursor' AND
                        c.evidence->>'manifest'=%s AND c.evidence->>'work'=d.evidence->>'work'
                        AND c.evidence->>'action' IN ('independent check held','method unresolved'))""",
                        (manifest,[w for w,v in retired.items() if v.get('action') in ('independent check held','method unresolved')],manifest))}
                    remaining.extend(sources[w] for w in reopened if w in sources)
                if whole and state['action']=='applied' and families.get(name):
                    remaining.extend(w for w in roster if families.get(w['work'])==families[name] and
                        retired.get(w['work'],{}).get('action')=='method unresolved' and not any(
                        e.get('related_qualification')==state['receipt'] for e in histories[w['work']]))
                if not remaining:
                    state=record('roster exhausted',None)
                    continue
                publisher=sources.get(name,{}).get('stats',{}).get('publisher')
                priority=db.execute("""SELECT r.run_sha,r.result->'pages' FROM registry.events e
                    JOIN ocr_shadow.reader_audit_v1 r ON r.run_sha=e.evidence->>'receipt'
                    WHERE e.kind='figure_layout_source_priority' AND e.evidence->>'window'=%s
                    AND r.result->>'pilot'=%s AND r.result#>>'{meta,layout_pilot}'=%s
                    AND r.result->>'stage'='work all-page local text review priority v1'
                    ORDER BY e.id DESC LIMIT 1""",(window[1],manifest,pilot)).fetchone() if whole else None
                local_priority={r['work'] for r in priority[1]} if priority else set()
                def closeness(w):
                    other=w['work']
                    translation={name,other}=={edition_id('ENGLISH_EDITION'),edition_id('PARALLEL_EDITION')}
                    family=families.get(name) and families.get(name)==families.get(other)
                    same_publisher=publisher and publisher==w['stats'].get('publisher')
                    related=translation or family
                    return (other not in reopened,not related,other not in local_priority,not (related or same_publisher),w['rank'])
                name=min(remaining,key=closeness)['work']
                inherited=None
                if whole and families.get(name):
                    for family,events in histories.items():
                        if family==name or families.get(family)!=families[name]:continue
                        fit=next((e['panel_fit'] for e in reversed(events) if e.get('panel_fit') and
                                  e['panel_fit'].get('scope')!='per work' and e['panel_fit'].get('holdout_gain',0)>0),None)
                        if fit:
                            inherited=dict(rule=fit['rule'],learned_from=family,holdout=fit['holdout']);break
                related=state.get('receipt') if state.get('action')=='applied' else None
                state=record('started',name,rule='registered',streak=0,revision=digest([plan_key,name,'registered',inherited,related]),
                             related_qualification=related,**({'order_receipt':priority[0]} if name in local_priority else {}),
                             **({'panel_fit':inherited} if inherited else {}))
            work=sources[name]
            if time.monotonic()>=next_rule_poll:
                tip=db.execute("""SELECT max(id) FROM registry.events WHERE kind IN ('figure_layout_source_rule','figure_layout_pattern_census')
                    AND evidence->>'manifest'=%s AND evidence->>'work'=%s""",(manifest,name)).fetchone()
                if tip!=rule_tip: cache_name=None
                rule_tip=tip;next_rule_poll=time.monotonic()+30
            if name!=cache_name:
                pool, registered, geometry_refs, family_receipt, held_source = load_source_frames(
                    db, work, manifest, pilot, plan_key, eligible, named, by_source_local, earlier, whole=whole)
                if held_source:
                    state=record('independent check held' if whole else 'exhausted',name,streak=0,tested=0,
                        reason='no hosted pages or independent local passage register',checked_layouts=len(pool),
                        layout_family_receipt=family_receipt,proposal_count=work['stats']['regions'])
                    continue
                for e in histories[name]:
                    if e['action']!='checked' or e['frame'] in heldout: continue
                    historical=_figure_audit_receipt(db,e['proof'])
                    if historical['stage']!='work figure layout sample v1': continue
                    old_focus=_figure_audit_receipt(db,e['forecast'])['meta']
                    for mode in figure_geometry_feedback(old_focus,historical['pages'][0].get('decisions',[{}])[0]):
                        geometry_refs[mode]=e['proof']
                proof=registered.get('verified edition branch repairs')
                enrolled=_figure_audit_receipt(db,proof)['pages'] if proof else []
                bind_branch_rules(pool,histories[name],enrolled,db=db)
                census=next((t['discovery_pattern'][0] for _,_,_,t,_ in pool.values() if t.get('discovery_pattern')),None)
                cache_name=name
            if update:=source_rule_revision(state,histories[name],registered,census=census):
                if whole and 'writing on photographed faces' in registered:update['pictured_writing']=registered['writing on photographed faces']
                if whole and 'calibrated catalogue faces' in registered:
                    update['panel_fit']=dict(_figure_audit_receipt(db,registered['calibrated catalogue faces'])['meta']['panel_fit'])
                state=record('revised',name,**update)
            recipe='source pattern discovery then random whole page '+build if whole else 'ordered ten and source geometry v3'
            adopting=not any(e.get('recipe')==recipe for e in histories[name])
            if adopting and state.get('action')=='frozen' and not whole:
                # Close a ready verdict first. An unanswered old round can retire with its exposure trace.
                adopting=bool(state.get('round_receipt')) and not db.execute("""SELECT 1 FROM
                    dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 r USING(run_sha)
                    WHERE i.pilot=%s AND i.stage='work figure layout sample v1'
                    AND r.result#>>'{meta,focus_epoch}'=%s LIMIT 1""",(manifest,state['forecast'])).fetchone()
            if whole and adopting:
                retired=dict(abandoned_round=state['round_receipt'],round_index=state['round_index']-int(state['action']=='frozen')) if state.get('round_receipt') else {}
                modes=sorted(set(state.get('geometry',()))|registered.keys())
                writing=_learn_pictured_writing(db,manifest,name)
                previous=next((e['panel_fit']['rule'] for e in reversed(histories[name]) if e.get('panel_fit')),'publisher')
                fit=_test_print_repairs(db,manifest,name,state['revision'],previous)
                ownership=_test_print_owners(db,manifest,work,state['rule'])
                state=record('revised',name,rule=ownership['rule'] if ownership else state['rule'],geometry=modes,folio_model=state.get('folio_model',{}),
                             recipe=recipe,pictured_writing=writing,panel_fit=fit,owner_fit=ownership,previous=state['revision'],
                             revision=digest([plan_key,state['revision'],recipe,writing,fit,ownership,family_receipt]),streak=0,**retired)
            elif adopting and state['action']!='qualified':
                modes=set(state.get('geometry',()))
                entry_gains=entry_losses=0
                entry_proofs=[]
                for old in histories[name]:
                    if old['action']!='checked' or old['frame'] in heldout: continue
                    report=_figure_audit_receipt(db,old['proof'])
                    if report['stage']!='work figure layout sample v1': continue
                    observation=report['pages'][0]
                    previous=_figure_audit_receipt(db,old['forecast'])['meta']
                    text,=db.execute('SELECT dictionary_shadow.page_text_v1(%s)',(previous['target']['address'],)).fetchone()
                    gain,loss,positive=figure_entry_feedback(previous,observation,text or '')
                    entry_gains+=gain; entry_losses+=loss
                    if positive: entry_proofs.append(old['proof'])
                evidence=sorted({p for mode,p in geometry_refs.items() if mode not in modes})
                modes.update(geometry_refs)
                rule='headed columns' if len(set(entry_proofs))>=2 and not entry_losses else state['rule']
                previous_batch=dict(abandoned_round=state['round_receipt'],round_index=state['round_index']-int(state['action']=='frozen')) if state.get('round_receipt') else {}
                state=record('revised',name,rule=rule,streak=0,recipe=recipe,geometry=sorted(modes),proofs=evidence,
                             entry_trial=dict(gains=entry_gains,losses=entry_losses,positive_pages=entry_proofs),
                             previous=state['revision'],revision=digest([state['revision'],recipe,sorted(modes),evidence,entry_proofs,rule]),**previous_batch)
            if state['action']=='strategy review':
                if whole:
                    previous=next((e['panel_fit']['rule'] for e in reversed(histories[name]) if e.get('panel_fit')),'publisher')
                    fit=_test_print_repairs(db,manifest,name,state['revision'],previous,manager)
                    ownership=_test_print_owners(db,manifest,work,state['rule'])
                    writing=None if any(e.get('pictured_writing') for e in histories[name]) else _learn_pictured_writing(db,manifest,name)
                    trials=sum(e.get('verification_method')=='leaf detail' for e in histories[name])
                    if state.get('discovery_census') and not (fit or ownership or writing):
                        state=record('discovery assessed',name,rule=state['rule'],geometry=state['geometry'],
                            folio_model=state['folio_model'],streak=0,revision=state['revision'],
                            discovery_census=state['discovery_census'],reason='No repair improved the independent controls',
                            failed_forecasts=state['failed_forecasts'])
                    elif fit or ownership or writing or not trials:
                        method='learned figure geometry' if fit else 'direct printed passages' if ownership else 'pictured writing' if writing else 'leaf detail'
                        state=record('revised',name,previous=state['revision'],rule=ownership['rule'] if ownership else state['rule'],geometry=state['geometry'],
                            folio_model=state['folio_model'],streak=0,verification_method=method,
                            revision=digest([state['revision'],method,fit,ownership,writing]),panel_fit=fit,owner_fit=ownership,
                            pictured_writing=writing,failed_forecasts=state['failed_forecasts'])
                    else:
                        state=record('method unresolved',name,window=window[1],revision=state['revision'],streak=0,
                            failed_forecasts=state['failed_forecasts'],reason='Repeated misses after separate leaf inspection; no geometry change passed disjoint controls')
                    continue
                time.sleep(min(10,max(0,deadline-time.time())))
                continue
            if whole and state['action']=='checked' and not state['streak']:
                # Consume a manager request only after the entire precommitted batch has been scored.
                batch=state.get('round_receipt')
                if not batch or state['round_index']+1>=len(_figure_audit_receipt(db,batch)['pages']):
                    handled={e['master_request'] for e in histories[name] if e.get('master_request')}
                    requests=db.execute("""SELECT evidence FROM registry.events WHERE kind='figure_layout_master_request'
                        AND evidence->>'window'=%s AND evidence->>'work'=%s AND evidence->>'revision'=%s ORDER BY id""",
                        (window[1],name,state['revision'])).fetchall()
                    request=next((r for r, in requests if r['key'] not in handled),None)
                    if request:
                        prefix=request['pattern']
                        frames=sorted(frame for frame,(_,_,_,target,_) in pool.items()
                                      if target.get('discovery_pattern',[])[:len(prefix)]==prefix)
                        fit=None;field=None
                        outcome='requires an independent source-order comparison'
                        if not frames:outcome='the selected edition hierarchy has changed'
                        elif request['cause'] in ('picture count','picture edges'):
                            field='branch_panel_repair'
                            first=pool[frames[0]][3]
                            inherited=next((e['panel_fit']['rule'] for e in reversed(histories[name]) if e.get('panel_fit')),'publisher')
                            baseline=first.get('branch_panel_repair',inherited)
                            # Descendants with a different rule keep their own validation and precedence.
                            frames=[f for f in frames if pool[f][3].get('branch_panel_repair',inherited)==baseline]
                            fit=_test_print_repairs(db,manifest,name,state['revision'],baseline,frames=frames)
                            outcome='supported on disjoint pages' if fit else 'no tested geometric change cleared independent controls'
                        elif request['cause'] in ('passage coverage','passage ownership'):
                            field='branch_link_rule'
                            baseline=pool[frames[0]][3].get(field,state['rule'])
                            fit=branch_passage_fit(db,manifest,[f for f in frames if pool[f][3].get(field,state['rule'])==baseline],baseline)
                            outcome='fewer owner errors on disjoint pages' if fit else 'insufficient independent support for a passage change'
                        details=dict(master_request=request['key'],pattern=prefix,failed_forecasts=request['forecasts'],
                                     outcome=outcome,streak=0,**{k:state[k] for k in ('rule','geometry','folio_model','revision')})
                        if state.get('discovery_pattern'):details['discovery_pattern']=state['discovery_pattern']
                        if fit:
                            details.update(branch_fit=dict(fit,pattern=prefix,field=field),previous=state['revision'],
                                           revision=digest([state['revision'],prefix,fit]))
                        state=record('branch repair assessed',name,**details)
                        if fit:bind_branch_rules(pool,histories[name],enrolled,db=db)
                        continue
            if state['action']=='checked' and not state.get('calibration'):
                recent_work=[e for e in reversed(histories[name]) if e.get('window')==window[1] and e['action']=='checked'][:6] if whole else []
                if len(recent_work)==6 and all('picture boundaries' in e.get('result','') for e in recent_work) and not any(
                        e.get('panel_fit') for e in histories[name]):
                    evidence=dict(revision=state['revision'],rule=state['rule'],geometry=state['geometry'],folio_model=state['folio_model'])
                    if state.get('round_receipt'):evidence.update(abandoned_round=state['round_receipt'],round_index=state['round_index'])
                    state=record('strategy review',name,**evidence,streak=0,failed_forecasts=[e['forecast'] for e in recent_work])
                    if PUBLISHER_GRAMMAR_RULE not in registered:cache_name=None
                    continue
                # Score the revision that made the prediction, even if this verdict revised it.
                recent=db.execute("""SELECT e.evidence,e.evidence->>'frame',e.evidence->>'forecast',v.result#>'{pages,0,failures}'
                    FROM registry.events e JOIN ocr_shadow.reader_audit_v1 f ON f.run_sha=e.evidence->>'forecast'
                    LEFT JOIN ocr_shadow.reader_audit_v1 v ON v.run_sha=e.evidence->>'proof'
                    WHERE e.kind='figure_layout_cursor' AND e.evidence->>'manifest'=%s AND e.evidence->>'work'=%s
                    AND e.evidence->>'action' IN ('checked','qualified') AND f.result#>>'{meta,revision}'=%s
                    AND f.result#>'{meta,calibration}'='false'::jsonb AND e.evidence->>'calibration'='false' ORDER BY e.id DESC LIMIT 10""",
                    (manifest,name,state['revision'])).fetchall()
                misses=[r for r in recent if r[0].get('disposition',check_disposition(r[0]['result'],r[3]))=='contradicted']
                if len({r[1] for r in recent})==10 and (len(misses)==10 or whole and not state['streak'] and len(misses)>=8):
                    evidence={k:state[k] for k in ('revision','rule','geometry','folio_model')}
                    if state.get('round_receipt'):
                        evidence.update(abandoned_round=state['round_receipt'],round_index=state['round_index'])
                    state=record('strategy review',name,**evidence,streak=0,failed_forecasts=[r[2] for r in misses])
                    if whole and PUBLISHER_GRAMMAR_RULE not in registered:cache_name=None
                    continue
            if state['action']=='qualified':
                receipt=figure_layout_project(db,manifest,work,pool,state,deadline)
                if receipt:
                    state=record('applied',name,streak=10,revision=state['revision'],receipt=receipt)
                continue
            if state['action']=='frozen':
                focus=figure_layout_focus(db,manifest)
                epoch=focus['epoch']; proof=None; local=None; extra=None; learned=set(); control=None; ahead=None
                if state['hosted']:
                    future={}
                    if state.get('round_receipt') and not whole:
                        rows=_figure_audit_receipt(db,state['round_receipt'])['pages']
                        future={key:i for i,(key,frame,hosted) in enumerate(rows) if i>state['round_index']
                                and hosted and frame not in heldout and key not in examined_ahead}
                    row=db.execute("""SELECT i.run_sha,r.result#>>'{meta,focus_epoch}' FROM dictionary_shadow.figure_scan_index_v1 i
                        JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) WHERE i.pilot=%s AND i.stage=%s
                        AND r.result#>>'{meta,focus_epoch}'=ANY(%s) AND (r.result#>>'{meta,focus_epoch}'=%s
                        OR r.result#>>'{meta,sample_picture,picture}'='no picture'
                        OR r.result#>>'{pages,0,decisions,0,geometry}'='source-reopened proposal'
                        OR r.result#>>'{pages,0,early_screen,status}'='contradiction')
                        ORDER BY array_position(%s,r.result#>>'{meta,focus_epoch}'),i.run_sha LIMIT 1""",
                        (manifest,'work whole page layout verdict v1' if whole else 'work figure layout sample v1',[epoch,*future],epoch,[epoch,*future])).fetchone()
                    if row:
                        if row[1]!=epoch:
                            epoch=row[1]; ahead=future[epoch]
                            focus=figure_layout_focus(db,manifest,epoch)
                            examined_ahead.add(epoch)
                        proof=row[0]; report=_figure_audit_receipt(db,proof); doc=report['pages'][0]
                        control=report['meta'].get('folio_control',{}).get('picture')
                        extra=None if whole else figure_unpositioned_labels(db,manifest,focus,proof,doc)
                        votes=[doc.get('association_sets',{}).get(role,{}) for role in ('sol','terra')]
                        geometry='sound' if doc.get('decisions',[{}])[0].get('geometry')=='no change supported' else 'open'
                        learned=figure_geometry_feedback(focus,doc.get('decisions',[{}])[0])
                    else:
                        held=db.execute("""SELECT id FROM registry.events WHERE kind IN ('figure_reviewer_local_hold','figure_reviewer_batch_deferred')
                            AND evidence->>'manifest'=%s AND (%s::text IS NULL OR evidence->>'absolute_ceiling'=%s)
                            AND (evidence->>'focus'=%s OR evidence->>'batch'=%s AND kind='figure_reviewer_batch_deferred')
                            ORDER BY id DESC LIMIT 1""",(manifest,window and window[0],window and window[0],epoch,next(b['sha'] for b in work['batches'] if b['first_page']<=focus['page']<=b['last_page']))).fetchone()
                        if not held:
                            held=db.execute("""SELECT id FROM registry.events WHERE kind='figure_reviewer_exit'
                                AND evidence->>'manifest'=%s AND evidence->>'reason'='budget/reserve'
                                AND id>(SELECT max(id) FROM registry.events WHERE kind='figure_reviewer_dispatch'
                                    AND evidence->>'manifest'=%s AND evidence->>'focus'=%s) ORDER BY id DESC LIMIT 1""",
                                (manifest,manifest,epoch)).fetchone()
                        if not held:
                            time.sleep(min(2,max(0,deadline-time.time())))
                            continue
                        local={'complete':False,'unresolved':['hosted packet held'],'proofs':[held[0]]}
                else:
                    local=local_whole_layout_vote(db,focus) if whole else local_layout_vote(db,focus)
                if local is not None:
                    proof=_figure_review_store(db,manifest,epoch,'local figure layout sample v1',local,[])
                    votes=[local]; geometry='sound' if local.get('complete') else 'open'
                if whole:
                    result,improvement='independent whole-page check unavailable',None
                    if local is not None and local.get('complete') and local.get('proofs'):
                        from book_layout.local_review import local_page_agrees
                        result='exact' if local_page_agrees(focus,local) else 'independent page register differs'
                    elif local is None:
                        result=(doc['result'] if focus.get('text_layout') and focus['target'].get('whole_build')==report['meta'].get('whole_build')==build
                                else 'obsolete whole-page evidence');errors=doc.get('passage_errors',{})
                        if result not in (*PASS_RESULTS,'obsolete whole-page evidence') and errors and not focus.get('branch_link_rule'):
                            from book_layout.passages import PARAGRAPH_RULE
                            candidate=min((r for r in errors if r!=PARAGRAPH_RULE),key=errors.get);current=focus['rule']
                            if errors[candidate]<errors[current]:
                                prior=db.execute("""SELECT r.result#>'{pages,0,passage_errors}' FROM registry.events e
                                    JOIN ocr_shadow.reader_audit_v1 r ON r.run_sha=e.evidence->>'proof'
                                    WHERE e.kind='figure_layout_cursor' AND e.evidence->>'work'=%s AND e.evidence->>'manifest'=%s
                                    AND e.evidence->>'action'='checked' AND r.result->>'stage'='work whole page layout verdict v1'
                                    AND r.result#>>'{meta,hypothesis,revision}'=%s AND (r.result#>'{pages,0,passage_errors}') ? %s
                                    ORDER BY e.id DESC LIMIT 8""",(name,manifest,focus['revision'],candidate)).fetchall()
                                support=[p for p, in prior if current in p]
                                if len(support)>=2 and sum(p[current]-p[candidate] for p in support)>0 and all(
                                        p[current] or not p[candidate] for p in support):improvement=candidate
                else:result,improvement=figure_layout_score(focus,votes,geometry)
                folio=focus.get('folio_model',{})
                folio_proofs=[]
                if focus.get('folio_control') and control!='no picture':
                    result,improvement='folio exclusion unverified',None
                    if control=='picture present': folio={}
                elif (not folio and result=='both readers report no picture' and focus['frame'] not in heldout
                      and not any(e.get('result')=='folio exclusion unverified' for e in histories[name])):
                    trial=dict(action='checked',frame=focus['frame'],forecast=epoch,proof=proof)
                    folio,folio_proofs=figure_learn_folios(db,work,[*histories[name],trial],heldout)
                owner_proofs=[]
                if (not improvement and result!='folio exclusion unverified' and focus['rule']=='headed columns' and focus['frame'] not in heldout and
                        not any(e.get('owner_proofs') for e in histories[name])):
                    owner_proofs=figure_entry_panel_witnesses(db,manifest,name,heldout)
                    if owner_proofs: improvement='bounded entry panels'
                recovered_geometry=sorted({p for mode,p in geometry_refs.items() if mode not in focus.get('geometry',())})
                learned.update(geometry_refs)
                failures = (doc.get('failures', []) if whole and local is None else [])
                if control=='picture present' and result=='folio exclusion unverified':
                    failures=[*failures,'pictured subject at predicted folio']
                disposition = check_disposition(result, failures)
                if focus['frame'] in heldout or disposition=='needs evidence':
                    recovered_geometry=[]
                    improvement=None
                    learned.clear()
                    folio=focus.get('folio_model',{})
                edge_fit=(_learn_print_edges(db,manifest,focus,proof) if whole and local is None and result.endswith('picture boundaries')
                          and not focus['calibration'] and not focus['target'].get('panel_repair') else None)
                modes=set(focus.get('geometry',()))
                changed=bool(edge_fit or improvement or learned-modes or folio!=focus.get('folio_model',{}))
                if ahead is not None and not changed: continue
                modes=sorted(modes|learned)
                rule=improvement or focus['rule']
                revision=digest([focus['revision'],proof,rule,modes,folio,*owner_proofs,*recovered_geometry,*([edge_fit] if edge_fit else [])]) if changed else focus['revision']
                calibration=focus['calibration'] or whole and focus['frame'] in local_whole_calibration_frames(db,manifest)
                streak=state['streak']+1 if result in PASS_RESULTS and not (calibration or changed) else 0
                fields=dict(forecast=epoch,frame=focus['frame'],page=focus['page'],result=result,proof=proof,disposition=disposition,
                            rule=rule,revision=revision,streak=streak,calibration=calibration,geometry=modes,
                            folio_model=folio)
                if disposition=='needs evidence':
                    fields['missing_observation']=(local or {}).get('unresolved') or failures or [result]
                if focus['target'].get('selection')=='pattern discovery':
                    fields['discovery_pattern']=focus['target']['discovery_pattern']
                if edge_fit:fields['print_edge_fit']=edge_fit
                if folio_proofs: fields['folio_proofs']=folio_proofs
                if owner_proofs: fields['owner_proofs']=owner_proofs
                if recovered_geometry: fields['geometry_proofs']=recovered_geometry
                if state.get('round_receipt'):
                    fields.update(round_index=state['round_index'])
                    if ahead is not None:
                        fields.update(round_index=ahead,retire_from=state['round_index'],checked_ahead_of=state['forecast'])
                    fields['abandoned_round' if changed else 'round_receipt']=state['round_receipt']
                if extra: fields['supplemental_lines']=extra
                if whole and streak==10:
                    key,issue=figure_qualification_replay(db,manifest,histories[name],dict(fields,work=name,window=window[1]))
                    fields['qualification_replay']=key
                    if issue:
                        streak=0
                        fields.update(streak=0,result='qualification replay: '+issue)
                state=record('qualified' if streak==10 else 'checked',name,**fields)
                continue
            if state.get('round_receipt') and state['action']=='checked':
                index=state['round_index']+1
                if index<len(_figure_audit_receipt(db,state['round_receipt'])['pages']):
                    state=start_page(name,state['round_receipt'],index,state['streak'])
                    continue
            seen={e['frame'] for e in histories[name] if e['action'] in ('checked','qualified')}
            possible=[v for f,v in pool.items() if f not in seen and (not whole or
                      (f not in earlier and f not in heldout and (name!=edition_id('SHINTO') or v[3]['address']%10000 not in
                       exposed_shinto_scans)))]
            short=whole and work['stats']['pages']<10
            if whole and not short and possible and len(possible)<10-state['streak']:
                state=record('exhausted',name,streak=state['streak'],tested=len(seen),remaining=len(possible),
                             reason='insufficient fresh independent frames for a ten-page streak')
                continue
            if not possible:
                complete_short=short and work['stats']['pages']==len(pool)==state['streak']
                state=record('exhaustively checked short work' if complete_short else 'exhausted',name,streak=state['streak'],
                             tested=len(seen),unseen_image_pages=work['stats']['pages']-len(pool),
                             reason='all declared pages passed independently' if complete_short else 'no further distinct eligible frames')
                continue
            with db.transaction():
                rows=[]
                def draw_order(item):
                    priority,rank,stage,target,hosted=item
                    if whole:return (1,rank)
                    return (0 if priority==0 else 2 if target['frame'] in earlier or target['frame'] in heldout else 1,rank)
                # Fixed hash order survives checkpoints. Keep untested forecasts small while a new rule is still failing.
                batch_size=min(10-state['streak'],2 if state['streak']<2 else 4 if state['streak']<4 else 10) if whole else 10-state['streak']
                representative=discovery_frame(db,pool,possible,histories[name],state['streak']) if whole and not short else None
                if not representative and state['action'] in ('checked','branch repair assessed') and (pattern:=state.get('discovery_pattern')):
                    failures=[e['forecast'] for e in histories[name] if e['action']=='checked' and
                              e.get('discovery_pattern',[None])[0]==pattern[0] and
                              e.get('disposition',check_disposition(e['result']))=='contradicted']
                    if failures and not any(e.get('discovery_census')==pattern[0] and e['action']=='strategy review'
                                            for e in histories[name]):
                        state=record('strategy review',name,**{k:state[k] for k in ('rule','geometry','folio_model','revision')},
                                     streak=0,discovery_census=pattern[0],failed_forecasts=failures)
                        continue
                batch_items=[pool[representative]] if representative else sorted(possible,key=draw_order)[:batch_size]
                for item in batch_items:
                    priority,rank,stage,target,hosted=item
                    if whole:
                        selection='pattern discovery' if representative else 'short work census' if short else 'random verification'
                        target=dict(target,selection=selection,whole_build=build,edge_inspection=True,leaf_detail=any(e.get('verification_method')=='leaf detail' for e in histories[name]))
                        writing=next((e['pictured_writing'] for e in reversed(histories[name]) if e.get('pictured_writing')),None)
                        if writing:target['pictured_writing']=writing
                        panel_fit=next((e['panel_fit'] for e in reversed(histories[name]) if e.get('panel_fit')),None)
                        if panel_fit:target['panel_repair']=panel_fit['rule']
                        fit=next((e['print_edge_fit'] for e in reversed(histories[name]) if e.get('print_edge_fit')),None)
                        if fit and not panel_fit:target=dict(target,print_edge_adjustment=fit['offsets'])
                    f=figure_layout_forecast(db,work,target,stage,state['rule'],state['revision'],
                        bool(representative) or draw_order(item)[0]!=1,all_panels=whole,geometry=state.get('geometry',()),folio=state.get('folio_model'))
                    forecast=_figure_review_store(db,manifest,digest(f),'frozen figure passage forecast v1',f,[])
                    rows.append([forecast,f['frame'],hosted])
                batch=_figure_review_store(db,manifest,digest(rows),'frozen work layout batch v1',
                    dict(work=name,revision=state['revision']),rows)
                state=start_page(name,batch,0,state['streak'])
    return 0
