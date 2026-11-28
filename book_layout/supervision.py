"""Supervise the timed run, native ledger and source-by-source throughput."""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path


def figure_batch_observation(db, manifest):
    """Separate paid control experiments, production reading attempts and completed page decisions."""
    from book_layout.runtime import digest
    role_rows = db.execute("""WITH tiles AS MATERIALIZED (
        SELECT r.result->'meta' m,r.result#>>'{pages,0,complete}' completed FROM dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 r USING(run_sha)
        WHERE i.pilot=%s AND (i.stage='work figure blind tile v2' AND r.result#>>'{meta,raster}' NOT LIKE '%%benchmark%%'
            OR i.stage LIKE 'work complete page %% reader v1'))
        SELECT m->>'role',count(*),count(*) FILTER (WHERE m->>'coverage'='reviewed' OR completed='true'),
        count(DISTINCT coalesce(m->>'packet',m#>>'{telemetry,packet}')),
        count(DISTINCT m->>'work'),count(DISTINCT (m->>'work',m->>'page')) FROM tiles
        GROUP BY GROUPING SETS ((m->>'role'),())""",(manifest,)).fetchall()
    totals = {role or 'both':dict(zip(('tiles','reviewed','packets','works','pages'),values))
              for role,*values in role_rows}
    stages = dict(db.execute("""SELECT stage,count(*) FROM dictionary_shadow.figure_scan_index_v1
        WHERE pilot=%s GROUP BY stage""",(manifest,)))
    page_states = dict(db.execute("""WITH pages AS (SELECT r.result#>>'{meta,work}',r.result#>>'{meta,page}',
        CASE WHEN bool_or(r.result#>>'{meta,blind_coverage}'='reviewed') THEN 'reviewed'
             WHEN bool_or(r.result#>>'{meta,blind_coverage}'='open') THEN 'open' ELSE 'held' END AS state
        FROM dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 r USING(run_sha)
        WHERE i.pilot=%s AND i.stage='work figure reviewer v2' GROUP BY 1,2)
        SELECT state,count(*) FROM pages GROUP BY state""",(manifest,)))
    association = dict(db.execute("""SELECT r.result#>>'{meta,association_coverage}',count(DISTINCT
        (r.result#>>'{meta,work}',r.result#>>'{meta,page}')) FROM dictionary_shadow.figure_scan_index_v1 i
        JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) WHERE i.pilot=%s AND i.stage='work figure association v1'
        GROUP BY 1""",(manifest,)))
    image_counts = {k:int(n) for k,n in db.execute("""SELECT k,sum(v::int) FROM dictionary_shadow.figure_scan_index_v1 i
        JOIN ocr_shadow.reader_audit_v1 r USING(run_sha), LATERAL jsonb_each_text(r.result#>'{meta,association_counts}') a(k,v)
        WHERE i.pilot=%s AND i.stage='work figure association v1' GROUP BY k""",(manifest,))}
    outcomes = [list(row) for row in db.execute("""SELECT c->>'geometry',c->>'relation',count(*)
        FROM dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 r USING(run_sha),
        LATERAL jsonb_array_elements(r.result->'pages') g,LATERAL jsonb_array_elements(g->'decisions') c
        WHERE i.pilot=%s AND i.stage='work figure association v1' GROUP BY 1,2 ORDER BY 1,2""",(manifest,))]
    matched = db.execute("""SELECT count(*),coalesce(sum((r.result#>>'{meta,equal}')::int),0),
        coalesce(sum((r.result#>>'{meta,read_pairs}')::int),0) FROM dictionary_shadow.figure_scan_index_v1 i
        JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) JOIN ocr_shadow.reader_audit_v1 s ON s.run_sha=r.result#>>'{meta,sol}'
        WHERE i.pilot=%s AND i.stage='work figure character agreement v1' AND s.result#>>'{meta,raster}' NOT LIKE '%%benchmark%%'""",(manifest,)).fetchone()
    recoveries = [list(row) for row in db.execute("""SELECT r.result#>>'{meta,work}',r.result#>>'{meta,page}',i.stage,i.run_sha
        FROM dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 r USING(run_sha)
        WHERE i.pilot=%s AND i.stage=ANY(%s) ORDER BY 1,3""",(manifest,['work figure packing recovery first v1','work figure packing recovery repeated v1']))]
    disputes=[dict(work=w,receipt=rid,disputed=n) for w,rid,n in db.execute("""WITH issues AS (
        SELECT DISTINCT ON (r.result#>>'{meta,work}') r.result#>>'{meta,work}' w,i.run_sha,
        (r.result#>>'{meta,read_pairs}')::int-(r.result#>>'{meta,equal}')::int n
        FROM dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 r USING(run_sha)
        JOIN ocr_shadow.reader_audit_v1 s ON s.run_sha=r.result#>>'{meta,sol}' WHERE i.pilot=%s
        AND i.stage='work figure character agreement v1' AND s.result#>>'{meta,raster}' NOT LIKE '%%benchmark%%'
        ORDER BY 1,3 DESC,2) SELECT * FROM issues WHERE n>0 ORDER BY n DESC,w LIMIT 2""",(manifest,))]
    return dict(readers=totals,page_states=page_states,association_pages=association,image_counts=image_counts,decisions=outcomes,disputes=disputes,comparison=dict(zip(('attempts','equal','read_pairs'),matched)),
                stages=stages,packing_recoveries=len(recoveries),packing_sources_sha=digest(recoveries))


def reviewer_pace_wait(ledger,task,role,remaining,deadline,now):
    """Spread the remaining paid checks through the deadline using actual recent native charges."""
    if remaining<=0 or deadline-now<=900:return 0
    rows=ledger.execute("""SELECT strftime('%s',at),input+output FROM progress_events
        WHERE task=? AND at>=datetime(?,'unixepoch') AND next_action LIKE ? ORDER BY at,id""",
        (task,int(now)-900,'Figure '+role+' observation for batch %')).fetchall()
    if not rows:return 0
    used=sum(n for _,n in rows)
    allowance=(remaining+used)*900/(deadline-now+900)
    if used<allowance:return 0
    # Wake when enough actual calls age out, rechecking the live ledger before any new call.
    for stamp,n in rows:
        used-=n
        if used<allowance:return max(1,min(60,int(stamp)+901-int(now)))
    return 0


def repeated_branch_failure(trials, handled=()):
    """Return the deepest repeated failure among distinct pages since the last full pass."""
    from collections import defaultdict
    from book_layout.agreement import check_disposition
    methods={
        'picture count':'picture count', 'picture boundaries':'picture edges',
        'picture subject clipped or neighboring subject included':'picture edges',
        'unusable picture crop':'picture edges', 'incomplete passage coverage':'passage coverage',
        'passage ownership':'passage ownership', 'passage owners outside the frozen bound':'passage ownership',
        'text geometry or reading order':'text order',
    }
    groups=defaultdict(dict)
    for event,pattern,failures in trials:
        if event['result'] in ('exact','bounded'):
            # A good glossary page cannot resolve a recurring error on an illustration plate.
            for key in list(groups):
                if list(key[0])==list((pattern or [])[:len(key[0])]):del groups[key]
            continue
        if not pattern or check_disposition(event['result'], failures)!='contradicted':
            continue
        for reason in failures or [event['result']]:
            if check_disposition(reason)=='needs evidence':
                continue
            reason=methods.get(reason.removeprefix('sol ').removeprefix('terra '))
            if reason:
                for end in range(min(2,len(pattern)),len(pattern)+1):
                    groups[tuple(pattern[:end]),reason][event['frame']]=event['forecast']
    ready=[key for key,examples in groups.items() if len(examples)>=3 and key not in handled]
    if not ready:return None
    branch,cause=min(ready,key=lambda key:(-len(key[0]),-len(groups[key]),key))
    return dict(pattern=list(branch),cause=cause,forecasts=list(groups[branch,cause].values()))


def layout_master_check(db,manifest,window,cursor,previous):
    """Measure new scored evidence and route a recurrent source-bound error to its parser owner."""
    from collections import Counter
    from book_layout.agreement import check_disposition
    from book_layout.runtime import digest
    last=previous.get('last_event',0)
    upper=db.execute("SELECT coalesce(max(id),0) FROM registry.events WHERE kind='figure_layout_cursor' AND evidence->>'window'=%s",(window,)).fetchone()[0]
    retired={key for key, in db.execute("""SELECT p->>0 FROM dictionary_shadow.figure_scan_index_v1 i
        JOIN ocr_shadow.reader_audit_v1 a USING(run_sha),LATERAL jsonb_array_elements(a.result->'pages') p
        WHERE i.pilot=%s AND i.stage='work whole page verdict supersession v1'""",(manifest,))}
    fresh=Counter();learning=Counter();comparisons=[];decisions=Counter()
    for e, in db.execute("""SELECT evidence FROM registry.events WHERE kind='figure_layout_cursor'
            AND evidence->>'window'=%s AND id>%s AND id<=%s ORDER BY id""",(window,last,upper)):
        action=e['action']
        if action in ('qualified','checked') and e.get('proof') not in retired:
            value=e['result']
            disposition=e.get('disposition',check_disposition(value))
            metric=value if disposition=='confirmed' else 'no independent result' if disposition=='needs evidence' else 'failed'
            (learning if e.get('calibration') else fresh)[metric]+=1
        if action in ('revised','method unresolved','discovery assessed','branch repair assessed','qualified','applied'):
            decisions[action]+=1
    # Carrying a prior fit into a new build or revision is distinct from winning a new comparison.
    seen=set()
    for event_id,e in db.execute("""SELECT id,evidence FROM registry.events WHERE kind='figure_layout_cursor'
            AND evidence->>'window'=%s AND id<=%s AND (evidence ? 'branch_fit' OR evidence ? 'panel_fit') ORDER BY id""",
            (window,upper)):
        fit=e.get('branch_fit') or e.get('panel_fit') or {}
        if (fit.get('holdout_gain',0)<=0 or not fit.get('holdout') or not fit.get('fit')
                or not set(fit['fit']).isdisjoint(fit['holdout'])): continue
        pin=digest([e['work'],fit.get('pattern'),fit['rule'],sorted(fit['fit']),sorted(fit['holdout'])])
        if pin not in seen and event_id>last and (e.get('verification_method')=='learned figure geometry' or e.get('branch_fit')):
            comparisons.append(dict(work=e['work'],revision=e['revision'],gain=fit['holdout_gain'],holdout=len(fit['holdout']),
                                    metric=fit.get('metric','mean matched picture overlap'),comparison=pin))
        seen.add(pin)
    counts=dict(db.execute("""SELECT action,count(*) FROM (SELECT DISTINCT ON(evidence->>'work') evidence->>'action' action
          FROM registry.events WHERE kind='figure_layout_cursor' AND evidence->>'window'=%s AND evidence->>'work' IS NOT NULL
          ORDER BY evidence->>'work',id DESC) s GROUP BY 1""",(window,)))
    roster=db.execute("SELECT jsonb_array_length(result->'pages') FROM ocr_shadow.reader_audit_v1 WHERE run_sha=%s",(manifest,)).fetchone()[0]
    result=dict(last_event=upper,previous_event=last,roster=roster,untouched=roster-sum(counts.values()),sources=counts,
                new_fresh=dict(fresh),new_discovery=dict(learning),decisions=dict(decisions),comparisons=comparisons)
    rule_floor=previous.get('last_rule_event')
    if rule_floor is None:
        rule_floor=db.execute("SELECT min(id) FROM registry.events WHERE kind='figure_layout_native_window' AND evidence->>'window'=%s",(window,)).fetchone()[0] or 0
    result['last_rule_event']=rule_floor
    for rid,e,meta in db.execute("""SELECT e.id,e.evidence,r.result->'meta' FROM registry.events e
            JOIN ocr_shadow.reader_audit_v1 r ON r.run_sha=e.evidence->>'receipt'
            WHERE e.kind='figure_layout_source_rule' AND e.evidence->>'manifest'=%s AND e.id>%s
            AND r.result->>'pilot'=%s ORDER BY e.id""",(manifest,rule_floor,manifest)):
        result['last_rule_event']=rid
        checks=meta.get('checks',{})
        if isinstance(checks,dict) and 'heldout' in checks and 'gate' in checks:
            result.setdefault('source_rule_checks',[]).append(dict(work=e['work'],rule=e['rule'],receipt=e['receipt'],
                heldout=checks['heldout'],before_after=checks['gate']))
        elif meta.get('verified_lines') and meta.get('zero_streak_credit'):
            result.setdefault('source_rule_checks',[]).append(dict(work=e['work'],rule=e['rule'],receipt=e['receipt'],
                calibration_pages=meta['checked_pages'],passed=meta['pass_pages'],verified_lines=meta['verified_lines']))
    if not cursor.get('work') or not cursor.get('revision'):
        return result
    work,revision=cursor['work'],cursor['revision']
    rows=db.execute("""SELECT e.evidence,f.result#>'{meta,target,discovery_pattern}',r.result#>'{pages,0,failures}'
            FROM registry.events e JOIN ocr_shadow.reader_audit_v1 f ON f.run_sha=e.evidence->>'forecast'
            JOIN ocr_shadow.reader_audit_v1 r ON r.run_sha=e.evidence->>'proof'
            WHERE e.kind='figure_layout_cursor' AND e.evidence->>'window'=%s AND e.evidence->>'work'=%s
            AND f.result#>>'{meta,revision}'=%s AND e.evidence->>'action' IN ('checked','qualified')
            AND r.result->>'stage'='work whole page layout verdict v1' ORDER BY e.id DESC LIMIT 12""",(window,work,revision)).fetchall()
    handled={(tuple(e['pattern']),e['cause']) for e, in db.execute("""SELECT evidence FROM registry.events
        WHERE kind='figure_layout_master_request' AND evidence->>'window'=%s AND evidence->>'work'=%s
        AND evidence->>'revision'=%s""",(window,work,revision))}
    request=repeated_branch_failure([row for row in reversed(rows) if row[0]['proof'] not in retired],handled)
    if request and cursor.get('action') in ('frozen','checked','started','revised','discovery assessed','branch repair assessed'):
        request.update(work=work,window=window,revision=revision,manifest=manifest)
        result['request']=dict(request,key=digest([window,work,revision,request['pattern'],request['cause']]))
    return result


def record_figure_interval(db, args, deadline, now, usage, unit_state):
    """Check learning and worker health every six minutes and once at the deadline."""
    import shutil
    from db.library_store import connect
    from book_layout.runtime import digest
    from ndl.compare_document_ocr import _figure_review_store
    final = now>=deadline
    window = args.deadline.timestamp()
    from math import ceil
    slot = ceil((deadline-window+86400)/360) if final else max(0,int((now-window+86400)//360))
    stage = 'work figure supervision v1'
    key = digest([args.task,args.baseline,window,360,slot])
    saved=db.execute("""SELECT r.result->'meta' FROM dictionary_shadow.figure_scan_index_v1 i
        JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) WHERE i.pilot=%s AND i.source=%s AND i.stage=%s""",
        (args.manifest,key,stage)).fetchone()
    if saved:
        return saved[0]
    prior = db.execute("""SELECT r.result->'meta',i.run_sha FROM dictionary_shadow.figure_scan_index_v1 i
        JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) WHERE i.pilot=%s AND i.stage=%s AND r.result#>>'{meta,deadline}'=%s AND r.result#>>'{meta,threshold_start}'=%s
        ORDER BY (r.result#>>'{meta,at}')::bigint DESC LIMIT 1""",(args.manifest,stage,str(int(window)),str(args.baseline))).fetchone()
    with db.transaction():
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        from book_layout.sampling import figure_layout_cursor
        obs=figure_batch_observation(db,args.manifest)
        obs['layout']=figure_layout_cursor(db,args.manifest)
        native_window=db.execute("""SELECT evidence->>'window' FROM registry.events WHERE kind='figure_layout_native_window'
              AND evidence->>'manifest'=%s AND evidence->>'baseline'=%s ORDER BY id DESC LIMIT 1""",(args.manifest,str(args.baseline))).fetchone()[0]
        obs['cadence_seconds']=360
        obs['learning']=layout_master_check(db,args.manifest,native_window,obs['layout'],prior[0].get('learning',{}) if prior else {})
        obs['last_hour_by_work']=[dict(work=w,pages=n,hosted=h,exact=ok,bounded=b,good_enough=ok+b) for w,n,h,ok,b in db.execute("""SELECT
            e.evidence->>'work',count(DISTINCT e.evidence->>'frame'),
            count(DISTINCT e.evidence->>'frame') FILTER(WHERE r.result->>'stage' IN ('work figure layout sample v1','work whole page layout verdict v1')),
            count(DISTINCT e.evidence->>'frame') FILTER(WHERE e.evidence->>'result'='exact' AND usable),
            count(DISTINCT e.evidence->>'frame') FILTER(WHERE e.evidence->>'result'='bounded' AND usable)
            FROM registry.events e JOIN ocr_shadow.reader_audit_v1 r ON r.run_sha=e.evidence->>'proof'
            CROSS JOIN LATERAL (SELECT coalesce(e.evidence->>'calibration','false')='false' AND NOT EXISTS (
                    SELECT 1 FROM dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 a USING(run_sha),
                    LATERAL jsonb_array_elements(a.result->'pages') p WHERE i.pilot=e.evidence->>'manifest'
                    AND i.stage='work whole page verdict supersession v1' AND p->>0=e.evidence->>'proof') AND
                (r.result->>'stage'<>'work whole page layout verdict v1' OR r.result#>>'{meta,verifier}' IS NOT NULL) AS usable) eligible
            WHERE e.kind='figure_layout_cursor' AND e.evidence->>'manifest'=%s AND e.evidence->>'action' IN ('checked','qualified')
            AND e.created_at>=now()-interval '1 hour' GROUP BY 1 ORDER BY 1""",(args.manifest,))]
        obs['whole_page_last_hour']=[dict(work=w,checked=n,proposed_pictures=images,both_picture_counts_agree=counts,
            with_agreed_passages=linked) for w,n,images,counts,linked in db.execute("""WITH pages AS (
            SELECT DISTINCT ON (e.evidence->>'work',e.evidence->>'frame') e.evidence->>'work' work,
                (SELECT count(*) FROM jsonb_object_keys(f.result#>'{meta,panels}')) proposed,r.result#>'{pages,0}' vote
            FROM registry.events e JOIN ocr_shadow.reader_audit_v1 r ON r.run_sha=e.evidence->>'proof'
            JOIN ocr_shadow.reader_audit_v1 f ON f.run_sha=e.evidence->>'forecast'
            WHERE e.kind='figure_layout_cursor' AND e.evidence->>'manifest'=%s AND e.evidence->>'action' IN ('checked','qualified')
                AND e.created_at>=now()-interval '1 hour' AND r.result->>'stage'='work whole page layout verdict v1'
            ORDER BY e.evidence->>'work',e.evidence->>'frame',e.id DESC)
            SELECT work,count(*),sum(proposed)::bigint,count(*) FILTER(WHERE (vote#>>'{geometry,sol,count}')::int=proposed AND
                (vote#>>'{geometry,terra,count}')::int=proposed),count(*) FILTER(WHERE vote->'agreed_passages'<>'{}'::jsonb)
            FROM pages GROUP BY work ORDER BY work""",(args.manifest,))]
    last = prior[0] if prior else {}
    roles=('sol','terra')
    deltas={r:obs['readers'].get(r,{}).get('tiles',0)-last.get('readers',{}).get(r,{}).get('tiles',0) for r in roles}
    quiet = [r for r in roles if prior and not deltas[r]]
    elapsed=round(now-last['at']) if prior else 0
    obs.update(threshold_start=args.baseline,at=int(now),slot=slot,deadline=int(window),stop_at=int(deadline),final=final,prior=prior[1] if prior else None,
               delta=deltas if prior else {},elapsed=elapsed,quiet=quiet,service=unit_state,
               db_bytes=db.execute('SELECT pg_database_size(current_database())').fetchone()[0],
               internal_free=shutil.disk_usage(Path.home()).free)
    cursor=db.execute('SELECT coalesce(max(id),0) FROM registry.events').fetchone()[0]
    floor=last.get('cursor')
    if floor is None:
        state=Path(os.environ['STATE_DIRECTORY'])/'last.json'
        floor=json.loads(state.read_text()).get('cursor',0) if state.exists() else 0
    grant=last.get('grant_receipt')
    exit_reason=last.get('worker_exit')
    dispatch=last.get('dispatch')
    turns=0
    for kind,e in db.execute("""SELECT kind,evidence FROM registry.events WHERE id>%s AND id<=%s
        AND kind=ANY(%s) AND evidence->>'manifest'=%s AND evidence->>'task'=%s
        AND evidence->>'absolute_ceiling'=%s ORDER BY id""",
        (floor,cursor,['figure_reviewer_dispatch','figure_reviewer_exit','figure_reviewer_eligibility'],args.manifest,args.task,str(args.baseline+600_000_000))):
        if kind=='figure_reviewer_eligibility':
            grant=e['receipt']
        elif kind=='figure_reviewer_exit':
            exit_reason=e['reason']
        else:
            turns+=1
            dispatch={k:e.get(k) for k in ('work','page','batch')}
            exit_reason=None
    reviewed=obs['page_states'].get('reviewed',0)
    baseline=last.get('association_pages',{})
    obs['new_association_pages']={state:n-baseline.get(state,0) for state,n in obs['association_pages'].items()}
    obs['new_image_counts']={k:n-last.get('image_counts',{}).get(k,0) for k,n in obs['image_counts'].items()}
    obs.update(cursor=cursor,worker_exit=exit_reason,dispatch=dispatch,dispatches=turns,
               newly_reviewed_pages=reviewed-last['page_states'].get('reviewed',0) if prior else None,
               quiet_streak=last.get('quiet_streak',0)+1 if len(quiet)==2 else 0)
    if grant:
        eligible=dict(db.execute("""SELECT result->'pages' FROM ocr_shadow.reader_audit_v1 WHERE run_sha=%s
            AND result->>'pilot'=%s AND result->>'stage'='work figure hosted eligibility v1'""",(grant,args.manifest)).fetchone()[0])
        obs.update(grant_receipt=grant,eligible_works=len(eligible),eligible_pages=sum(eligible.values()))
    if any(n<0 for n in deltas.values()):
        raise ValueError('Production tile receipts regressed')
    meter=usage.status(args.owner,requested_role='astra')
    if (meter.get('threshold_start'),meter.get('absolute_ceiling'),meter.get('task'))!=(args.baseline,args.baseline+600_000_000,args.task):
        raise ValueError('Supervision observed a different native ledger')
    obs['native_used']=meter['used_tokens']
    obs['role_tokens']={'astra':meter['role_used_tokens'],**{r:usage.status(args.owner,requested_role=r)['role_used_tokens'] for r in roles}}
    obs['manager_accounting_pending']=(Path(os.environ['STATE_DIRECTORY'])/'pending.json').exists()
    if final:
        obs['window_page_results']=[dict(result=result,pages=pages) for result,pages in db.execute("""WITH retired AS (
            SELECT p->>0 AS proof FROM dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 r USING(run_sha),
            LATERAL jsonb_array_elements(r.result->'pages') p WHERE i.pilot=%s AND i.stage='work whole page verdict supersession v1')
            SELECT CASE WHEN (e.evidence->>'calibration')::boolean OR e.evidence->>'proof' IN (SELECT proof FROM retired)
                THEN 'calibration or superseded' ELSE e.evidence->>'result' END,count(DISTINCT (e.evidence->>'work',e.evidence->>'frame'))
            FROM registry.events e WHERE e.kind='figure_layout_cursor' AND e.evidence->>'manifest'=%s
            AND e.evidence->>'action' IN ('checked','qualified') AND e.created_at>=(SELECT created_at FROM registry.events
                WHERE kind='figure_layout_native_window' AND evidence->>'task'=%s AND evidence->>'baseline'=%s
                ORDER BY id DESC LIMIT 1) GROUP BY 1 ORDER BY 1""",(args.manifest,args.manifest,args.task,str(args.baseline)))]
        obs['source_dispositions']=dict(db.execute("""SELECT action,count(*) FROM (SELECT DISTINCT ON(evidence->>'work')
            evidence->>'action' action FROM registry.events WHERE kind='figure_layout_cursor' AND evidence->>'manifest'=%s
            AND evidence->>'window'=%s AND evidence->>'work' IS NOT NULL ORDER BY evidence->>'work',id DESC) works GROUP BY 1""",
            (args.manifest,usage.status(args.owner,requested_role='astra')['model_window'])))
    obs['status']=('window closed' if final else 'initial observation' if not prior else
                   'reviewer '+unit_state if unit_state!='active' else 'no new receipts for '+', '.join(quiet) if quiet else 'both readers advanced')
    learning=obs['learning']
    if not final:
        if learning.get('request'):obs['status']='branch repair requested'
        elif learning['comparisons']:obs['status']='improvement measured on separate controls'
        elif learning['new_fresh'].get('exact',0)+learning['new_fresh'].get('bounded',0):obs['status']='fresh whole-page passes recorded'
        elif learning['new_fresh'] or learning['new_discovery']:obs['status']='pages examined without a fresh whole-page pass'
    deliberate=exit_reason in ('deadline','budget/reserve','all eligible exhausted','requested single outcome')
    signature=last.get('restart_counts')
    focus=obs['layout'].get('forecast') if obs['layout'].get('action')=='frozen' and obs['layout'].get('hosted') else None
    same=focus and last.get('layout',{}).get('forecast')==focus and not turns
    advancing=any(obs['role_tokens'][r]>last.get('role_tokens',{}).get(r,0) for r in roles)
    obs['unanswered_intervals']=last.get('unanswered_intervals',0)+1 if same and not advancing else 0
    # Reclaim the optical process only when its own high-water limit is blocking source reads.
    group=subprocess.run(['systemctl','--user','show',os.environ['BOOK_LAYOUT_REVIEW_SERVICE'],
                          '-p','ControlGroup','--value'],capture_output=True,text=True).stdout.strip()
    if group:
        path=Path('/sys/fs/cgroup')/group.lstrip('/')
        try:
            pressure=float((path/'memory.pressure').read_text().splitlines()[0].split()[1].split('=')[1])
            used,limit=(int((path/f).read_text()) for f in ('memory.current','memory.high'))
            obs['reviewer_reclaim']=used>limit and pressure>=1
        except (OSError,ValueError,IndexError):
            pass
    reclaim=focus and not turns and obs.get('reviewer_reclaim') and last.get('reviewer_reclaim')
    high_water=[focus,*[obs['readers'].get(r,{}).get('tiles',0) for r in roles]]
    if (not final and now+325<deadline and not deliberate and high_water!=signature
            and (unit_state in ('inactive','failed') or unit_state=='active' and (obs['unanswered_intervals']>=3 or reclaim))):
        import fcntl
        with (usage.BASE/'layout-dispatch.lock').open('a+b') as lock:
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                obs['recovery']='native dispatch active'
            else:
                action='restart' if unit_state=='active' else 'start'
                result=subprocess.run(['systemctl','--user',action,os.environ['BOOK_LAYOUT_REVIEW_SERVICE']],capture_output=True,text=True)
                obs['recovery']=action+' succeeded' if not result.returncode else result.stderr.strip()[:180]
                signature=high_water
    obs['restart_counts']=signature
    with connect() as writer:
        from book_layout.runtime import Jsonb
        from book_layout.sources import prepare_discovery_censuses
        census=prepare_discovery_censuses(writer,args.manifest,args.pilot,limit=0 if final else 96,seconds=30)
        prepared=census.pop('prepared')
        obs['pattern_census']={**census,'new_works':len(prepared)}
        with writer.transaction():
            receipt=_figure_review_store(writer,args.manifest,key,stage,obs,[])
            if not final and (request:=obs['learning'].get('request')):
                writer.execute("""INSERT INTO registry.events(kind,evidence)
                    SELECT 'figure_layout_master_request',%s WHERE NOT EXISTS (SELECT 1 FROM registry.events
                    WHERE kind='figure_layout_master_request' AND evidence->>'key'=%s)""",
                    (Jsonb(dict(request,supervision=receipt)),request['key']))
    print(json.dumps(dict(supervision=receipt,slot=slot,status=obs['status'],learning=obs['learning'],delta=obs['delta'],
                          association_pages=obs['association_pages'],new_association_pages=obs['new_association_pages'],
                          new_image_counts=obs['new_image_counts'],decisions=obs['decisions'],last_hour_by_work=obs['last_hour_by_work'],native_used=obs['native_used'])),flush=True)
    return obs


def supervise_figures(argv=None):
    """Advance the private work queue using only aggregate observations in the model prompt."""
    import fcntl
    import importlib.util
    import sqlite3
    from contextlib import closing, contextmanager

    parser = argparse.ArgumentParser()
    parser.add_argument('--task', required=True)
    parser.add_argument('--owner', required=True)
    parser.add_argument('--deadline', required=True, type=datetime.fromisoformat)
    parser.add_argument('--stop-at', type=datetime.fromisoformat)
    parser.add_argument('--baseline', required=True, type=int)
    parser.add_argument('--pilot', required=True)
    parser.add_argument('--manifest', required=True)
    args = parser.parse_args(sys.argv[2:] if argv is None else argv)
    from .__main__ import require_registry
    require_registry()
    from db.library_store import connect, Jsonb
    from ndl.compare_document_ocr import _figure_release_request
    cutoff=args.stop_at or args.deadline
    if cutoff>args.deadline:
        with connect(readonly=True) as db:
            extension=db.execute("""SELECT evidence->>'stop_at' FROM registry.events WHERE kind='figure_layout_protocol'
                AND evidence->>'manifest'=%s AND evidence->>'task'=%s ORDER BY id DESC LIMIT 1""",(args.manifest,args.task)).fetchone()
            if not extension or extension[0]!=cutoff.isoformat():raise ValueError('Time extension differs from the registered protocol')
    deadline=cutoff.timestamp()
    folder = Path(os.environ['STATE_DIRECTORY'])
    folder.mkdir(mode=0o700, exist_ok=True)
    pending, events, answer = (folder / k for k in ('pending.json', 'events.jsonl', 'answer.json'))
    state = folder / 'last.json'
    native = Path(os.environ['BOOK_LAYOUT_USAGE_MODULE'])
    spec = importlib.util.spec_from_file_location('native_usage', native)
    usage = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(usage)
    def save(path, value):
        tmp = path.with_suffix('.next')
        tmp.write_text(json.dumps(value))
        tmp.replace(path)

    @contextmanager
    def try_dispatch():
        with (usage.BASE/'layout-dispatch.lock').open('a+b') as guard:
            try:
                fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                yield None
            else:
                yield guard

    def finish():
        packet = json.loads(pending.read_text())
        reservation = packet.pop('native_reservation',None)
        native_events = folder/f'events-{reservation}.jsonl' if reservation else events
        messages = [json.loads(line) for line in native_events.read_text().splitlines(keepends=True)
                    if line.startswith('{') and line.endswith('\n')]
        sid = next((m['thread_id'] for m in messages if m['type'] == 'thread.started'), None)
        with sqlite3.connect('file:' + str(Path(os.environ['BOOK_LAYOUT_SESSION_DB'])) + '?mode=ro', uri=True) as db:
            row = db.execute('SELECT rollout_path,model FROM threads WHERE id=?', (sid,)).fetchone()
        if not row:
            raise RuntimeError('Pending call lacks its native thread. Resolve its telemetry before dispatch.')
        observed, value = usage.observe(row[0])
        if observed != sid:
            raise ValueError('Native session differs from the dispatched thread')
        with closing(usage.connect(Path(os.environ['BOOK_LAYOUT_USAGE_DB']))) as ledger:
            saved = ledger.execute('SELECT task,input,cached,output FROM progress_sessions WHERE session=?',(sid,)).fetchone()
            if saved != (args.task,*value):
                usage.record(ledger,args.task,'implementation',sid,value,Path(row[0]),'Per-work figure management')
            if reservation:
                _figure_release_request(ledger,args.task,'astra',reservation)
        packet.update(session=sid,model=row[1],native_tokens=value[0]+value[2],valid=False)
        packet.pop('options',None)
        packet['disposition']='retired source reordering; native accounting preserved'
        save(state,packet)
        pending.unlink()
        native_events.unlink(missing_ok=True)
        answer.unlink(missing_ok=True)
        print(json.dumps(packet),flush=True)

    with connect(readonly=True) as db:
        db.execute("SET statement_timeout='10s'")
        if not db.execute("SELECT pg_try_advisory_lock(hashtextextended(%s,0))",('figure manager '+args.task,)).fetchone()[0]:
            return 0
        while True:
            if pending.exists():
                with try_dispatch() as guard:
                    if guard:
                        try:
                            finish()
                        except (OSError,RuntimeError,ValueError) as error:
                            print('Pending native accounting:',str(error)[:200],flush=True)
            now=time.time()
            reviewer=os.environ['BOOK_LAYOUT_REVIEW_SERVICE']
            unit_state=subprocess.run(['systemctl','--user','is-active',reviewer],capture_output=True,text=True).stdout.strip()
            observation=record_figure_interval(db,args,deadline,now,usage,unit_state)
            if now>=deadline:
                return 0
            if pending.exists() or now+150 >= deadline:
                time.sleep(min(60,max(0,deadline-time.time())))
                continue
            controller=os.environ['BOOK_LAYOUT_CONTROLLER_SERVICE']
            if subprocess.run(['systemctl','--user','is-active','--quiet',controller]).returncode:
                subprocess.run(['systemctl','--user','start','--no-block',controller],check=True)
            time.sleep(min(60,max(0,deadline-time.time())))
