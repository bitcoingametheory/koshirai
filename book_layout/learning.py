"""Fit competing layout repairs on seen pages and compare on disjoint controls."""

from book_layout.runtime import edition_id
import json


def source_rule_revision(state, history, registered, *, census=None):
    """Bind the edition hierarchy and its rules, including same-name replacements."""
    from book_layout.runtime import digest
    last=next((e for e in reversed(history) if 'source_rules' in e),{})
    prior=last.get('source_rules',{})
    if prior==registered and last.get('edition_census')==census:
        return None
    rule=state['rule']
    if 'calibrated catalogue faces' in registered or {'direct pictured passages','publisher spread views'}<=registered.keys():
        rule='direct print references'
    args=dict(rule=rule,geometry=sorted((set(state.get('geometry',()))-prior.keys())|registered.keys()),
              folio_model=state.get('folio_model',{}),source_rules=registered,previous=state['revision'],
              revision=digest([state['revision'],'source rules',registered,census]),edition_census=census,streak=0)
    if state.get('round_receipt'):
        args.update(abandoned_round=state['round_receipt'],round_index=state['round_index']-int(state['action']=='frozen'))
    return args


def _learn_print_edges(db, manifest, focus, proof):
    """Fit on earlier paired page inventories, then require improvement on a disjoint observed page."""
    from statistics import median
    from scipy.optimize import linear_sum_assignment
    from ndl.compare_document_ocr import _figure_audit_receipt,box_iou
    rows=db.execute("""SELECT i.run_sha,r.result FROM dictionary_shadow.figure_scan_index_v1 i
        JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) WHERE i.pilot=%s AND i.stage='work whole page layout verdict v1'
        AND r.result#>>'{meta,work}'=%s ORDER BY r.result#>>'{meta,frame}'""",(manifest,focus['work'])).fetchall()
    examples=[];seen=set()
    for verdict,doc in rows:
        f=_figure_audit_receipt(db,doc['meta']['focus_epoch'])['meta']
        if f['calibration'] or f['frame'] in seen:continue
        out=doc['pages'][0];base=f.get('unadjusted_panels',f['panels'])
        if not base or not out['readers']:continue
        source=list(base.values());pair=[]
        for role,keys in out['readers'].items():
            raw=_figure_audit_receipt(db,keys[0])['pages']
            if not raw or not raw[0]['complete'] or len(raw[0]['views'])!=len(source):break
            boxes=[[10*v['rect'][k] for k in ('left','top','right','bottom')] for v in raw[0]['views']]
            if any(not (0<=l<r<=10000 and 0<=t<b<=10000) for l,t,r,b in boxes):break
            cost=[[1-box_iou(a,b) for b in boxes] for a in source]
            ii,jj=linear_sum_assignment(cost)
            if max(cost[i][j] for i,j in zip(ii,jj))>.55:break
            pair.append([boxes[j] for j in jj])
        if len(pair)==2 and min(box_iou(a,b) for a,b in zip(*pair))>=.65:
            examples.append((verdict,source,*pair));seen.add(f['frame'])
    if len(examples)<3:return None
    fit=[sample for sample in examples if sample[0]!=proof]
    test=[sample for sample in examples if sample[0]==proof]
    if not test or len(fit)<2:return None
    shifts=[[],[],[],[]]
    for _,boxes,aa,bb in fit:
        for src,a,b in zip(boxes,aa,bb):
            for i in range(4):shifts[i].append(1000*((a[i]+b[i])/2-src[i])/(src[2+i%2]-src[i%2]))
    adjusted=[max(-300,min(300,round(median(v)/10)*10)) for v in shifts]
    current=focus['target'].get('print_edge_adjustment',[0]*4)
    def loss(sample,offset):
        _,boxes,aa,bb=sample
        def quality(v,a,b):
            shifted=[max(0,min(10000,round(x+offset[i]*(v[2+i%2]-v[i%2])/1000))) for i,x in enumerate(v)]
            return min(box_iou(shifted,a),box_iou(shifted,b))
        values=[quality(v,a,b) for v,a,b in zip(boxes,aa,bb)]
        return min(values),sum(values)/len(values)
    if adjusted==current:return None
    pairs=[(loss(e,current),loss(e,adjusted)) for e in examples]
    if any(a[0]>=.75>b[0] for a,b in pairs):return None
    if sum(b[1]-a[1] for a,b in pairs)/len(pairs)<.015 or loss(test[0],adjusted)[1]-loss(test[0],current)[1]<.015:return None
    return dict(offsets=adjusted,prior=current,fit=[e[0] for e in fit],checked=proof)


def repaired_print_panels(base, detector, rule):
    """Apply a reusable print geometry rule to an unseen frame, in original normalized coordinates."""
    from book_layout.runtime import box_iou
    panels=sorted(set(map(tuple,base)));raw=sorted(set(map(tuple,detector)))
    if isinstance(rule,dict) and set(rule)=={'omit_marks_up_to_area'}:
        cap=rule['omit_marks_up_to_area']
        if type(cap) is not int or not 0<cap<=2_000_000:raise ValueError('Invalid area for a small mark')
        return [list(b) for b in panels if (b[2]-b[0])*(b[3]-b[1])>cap]
    if isinstance(rule,dict):
        keys=('min_aspect','max_aspect','position','left','top','right','bottom')
        if (set(rule)!={'operation',*keys} or any(type(rule[k]) is not int for k in keys)
            or rule['operation'] not in ('resize','split horizontally','split vertically','omit')
            or not 0<=rule['min_aspect']<rule['max_aspect']<=20000 or not 250<=rule['position']<=750
            or any(abs(rule[k])>300 for k in keys[3:])):raise ValueError('Invalid proposed print geometry')
        result=[]
        for l,t,r,b in panels:
            w,h=r-l,b-t
            if not rule['min_aspect']<=1000*w/h<=rule['max_aspect']:result.append((l,t,r,b));continue
            if rule['operation']=='resize':
                result.append(tuple(max(0,min(10000,round(v+rule[k]*d/1000))) for v,k,d in zip((l,t,r,b),keys[3:],(w,h,w,h))))
            elif rule['operation']=='split vertically':
                x=l+round(w*rule['position']/1000);result.extend(((l,t,x,b),(x,t,r,b)))
            elif rule['operation']=='split horizontally':
                y=t+round(h*rule['position']/1000);result.extend(((l,t,r,y),(l,y,r,b)))
        return list(map(list,sorted({v for v in result if v[0]<v[2] and v[1]<v[3]})))
    if rule=='publisher' or rule=='paper boundaries' and not panels:return list(map(list,panels))
    if rule=='detector':return list(map(list,raw))
    if rule=='restore isolated detections':
        panels.extend(b for b in raw if not any(box_iou(a,b)>.10 for a in base))
    elif rule=='omit small fragments':
        panels=[b for b in panels if (b[2]-b[0])*(b[3]-b[1])>=300000]
    elif rule=='split wide prints at detected seam':
        split=[]
        for b in panels:
            inside=[v for v in raw if box_iou(v,b)>.22 and box_iou(v,b)<.72 and
                    b[0]-65<=v[0]<v[2]<=b[2]+65 and b[1]-65<=v[1]<v[3]<=b[3]+65]
            if len(inside)==2 and box_iou(*inside)<.04:split.extend(inside)
            else:split.append(b)
        panels=split
    elif rule=='tighten to overlapping detector':
        panels=[max(raw,key=lambda a:box_iou(a,b)) if any(.63<=box_iou(a,b)<.98 for a in raw) else b for b in panels]
    else:raise ValueError('Unknown printed panel rule')
    return list(map(list,sorted(set(panels))))


def _test_print_repairs(db,manifest,work,revision,baseline,config=None,*,frames=None):
    """Choose rules on older paired inventories and reject regressions on later disjoint frames."""
    from scipy.optimize import linear_sum_assignment
    from book_layout.runtime import digest
    from ndl.compare_document_ocr import (
        box_iou, _figure_audit_receipt, _figure_review_store, book_sol_transport, BookSolDeferred,
    )
    from book_layout.print_geometry import CATALOGUE_RULES, figure_paper_boundaries, figure_catalogue_prints
    rules=['publisher','detector','restore isolated detections','omit small fragments',
           'split wide prints at detected seam','tighten to overlapping detector']
    pages=[];seen=set();samples=[]
    for key,epoch in db.execute("""SELECT e.evidence->>'proof',e.evidence->>'forecast' FROM registry.events e
        JOIN dictionary_shadow.figure_scan_index_v1 i ON i.run_sha=e.evidence->>'proof' AND i.pilot=%s
        AND i.stage='work whole page layout verdict v1' WHERE e.kind='figure_layout_cursor' AND e.evidence->>'work'=%s
        AND e.evidence->>'manifest'=%s AND e.evidence->>'action'='checked'
        AND (%s::text[] IS NULL OR e.evidence->>'frame'=ANY(%s::text[])) ORDER BY e.id DESC LIMIT 60""",
        (manifest,work,manifest,frames,frames)):
        doc=_figure_audit_receipt(db,key)['pages'][0];f=_figure_audit_receipt(db,epoch)['meta']
        if f['frame'] in seen or f['calibration'] and f['target'].get('selection')!='pattern discovery':continue
        if frames is not None and (f['target'].get('learned_panels') is not None or
                (baseline=='publisher' and f['target'].get('layout_family') and not f['target'].get('panel_repair'))):continue
        seen.add(f['frame']);pair=[]
        for role in ('sol','terra'):
            rows=_figure_audit_receipt(db,doc['readers'][role][0])['pages']
            if not rows or not rows[0]['complete']:break
            boxes=[[v['rect'][k]*10 for k in ('left','top','right','bottom')] for v in rows[0]['views']]
            if any(not (0<=l<r<=10000 and 0<=t<b<=10000) for l,t,r,b in boxes):break
            pair.append(boxes)
        if len(pair)!=2 or len(pair[0])!=len(pair[1]):continue
        base=f.get('learning_baseline',list(f.get('unadjusted_panels',f['panels']).values()))
        row=next(r for r in _figure_audit_receipt(db,f['target']['layout'])['pages'] if r[2]==f['frame'])
        raw=[v[2:6] for v in row[4] if v[0]==6]
        def quality(boxes,truth):
            n=max(len(boxes),len(truth))
            if not n:return 1.,True
            if not boxes or not truth:return 0.,False
            scores=[[box_iou(a,b) for b in truth] for a in boxes];ii,jj=linear_sum_assignment(scores,maximize=True)
            matches=[scores[i][j] for i,j in zip(ii,jj)]
            return sum(matches)/n,len(matches)==n and min(matches)>=.75
        samples.append((key,base,raw,pair,f['target']))
    # Directed representatives can suggest repairs. Score gains on separate undirected pages.
    independent=[s for s in samples if s[-1].get('selection')!='pattern discovery']
    directed=[s for s in samples if s[-1].get('selection')=='pattern discovery']
    if len(samples)<5 or len(independent)<2:return None
    holdout=max(2,len(independent)//3)
    samples=independent[:holdout]+directed+independent[holdout:]
    if frames is not None:
        # Learn a mark size only inside this specific branch, using paired empty picture inventories.
        observed=[max(((r-l)*(b-t) for l,t,r,b in base),default=0) for _,base,_,pair,_ in samples[holdout:]
                  if not pair[0] and not pair[1]]
        small=[area for area in observed if 0<area<=2_000_000]
        if len(small)>=2:rules.append({'omit_marks_up_to_area':max(small)})
    proposal=None
    if config:
        training=[[b,readers] for _,b,_,readers,_ in samples[holdout:holdout+10]]
        source=digest([manifest,work,revision,training]);stage='work numeric print repair proposal v1'
        prior=db.execute('SELECT run_sha FROM dictionary_shadow.figure_scan_index_v1 WHERE pilot=%s AND source=%s AND stage=%s',
                         (manifest,source,stage)).fetchone()
        if prior:proposal=prior[0]
        else:
            fields={k:dict(type='integer') for k in ('min_aspect','max_aspect','position','left','top','right','bottom')}
            fields.update(operation=dict(type='string',enum=['resize','split horizontally','split vertically','omit','abstain']),reason=dict(type='string'))
            schema=dict(type='object',properties=fields,required=list(fields),additionalProperties=False)
            prompt=('Infer one repeatable typesetting rule from these anonymous training scans. Each group contains the predicted boxes '
                    'followed by two independent inventories. Every box is [left,top,right,bottom] in 0..10000. Return one operation '
                    'on boxes where min_aspect <= 1000*width/height <= max_aspect, within 0..20000. A resize moves each edge by its '
                    'signed fraction of width or height (-300..300 per mille). Splits use position 250..750 per mille. Use position '
                    '500 and zero edge changes when unused. Reject single-page coincidences and give abstain if evidence conflicts. '
                    'Do not infer content. '+json.dumps(training,separators=(',',':')))
            try:
                raw_vote,telemetry=book_sol_transport(config,'layout-repair-'+source,role='astra')([],schema,prompt,source)
            except (BookSolDeferred,RuntimeError,TimeoutError,OSError,ValueError) as exc:
                raw_vote=None;telemetry={'abstention':str(exc)[:180]}
            proposal=_figure_review_store(db,manifest,source,stage,dict(work=work,revision=revision,training=[k for k,*_ in samples[holdout:holdout+10]],
                telemetry={k:telemetry.get(k) for k in ('model','session','input','output','abstention')}),[raw_vote] if raw_vote else [])
        votes=_figure_audit_receipt(db,proposal)['pages']
        if votes and votes[0].get('operation')!='abstain':
            candidate={k:v for k,v in votes[0].items() if k!='reason'}
            try:repaired_print_panels([],[],candidate)
            except ValueError:pass
            else:rules.append(candidate)
    rules.extend(('paper boundaries','ruled catalogue faces','photograph paper and seams'))
    if work==edition_id('KOTO'):rules.append('separate catalogue faces')
    if frames is not None and work==edition_id('PLATE_CATALOGUE'):rules.extend(r for r in CATALOGUE_RULES if r.startswith('plate ink'))
    if baseline not in rules:rules.append(baseline)
    for key,base,raw,pair,target in samples:
        result={}
        for rule in rules:
            if rule=='paper boundaries' and base:trial=figure_paper_boundaries(db,target,_figure_audit_receipt(db,target['layout']),base)
            elif rule in CATALOGUE_RULES:
                trial=figure_catalogue_prints(db,target,_figure_audit_receipt(db,target['layout']),base,
                    paper_edges=rule!='ruled catalogue faces',separate_faces=rule=='separate catalogue faces',
                    ink_on_paper=rule if rule.startswith('plate ink') else False)['panels']
            else:trial=repaired_print_panels(base,raw,rule)
            a,b=[quality(trial,t) for t in pair]
            if isinstance(rule,dict) and 'omit_marks_up_to_area' in rule:
                removed=set(map(tuple,base))-set(map(tuple,trial))
                if any(box_iou(box,witness)>=.5 for box in removed for reader in pair for witness in reader):
                    a=b=(-1.,False)
            result[digest(rule)]=(min(a[0],b[0]),a[1] and b[1])
        pages.append((key,result))
    def gain(rule,subset):
        return sum(r[digest(rule)][0]-r[digest(baseline)][0] for _,r in subset)/len(subset)
    ordered=sorted(rules,key=lambda r:-gain(r,pages[holdout:]))
    # Pick on training pages alone. Use the separate group exactly once to accept or reject it.
    best=ordered[0]
    if (best==baseline or gain(best,pages[holdout:])<.015 or gain(best,pages[:holdout])<.015
            or any(r[digest(best)][0]<0 or r[digest(baseline)][1] and not r[digest(best)][1] for _,r in pages)):return None
    return dict(rule=best,previous=baseline,revision=revision,fit=[k for k,_ in pages[holdout:]],
                holdout=[k for k,_ in pages[:holdout]],holdout_gain=round(gain(best,pages[:holdout]),4),
                fit_gain=round(gain(best,pages[holdout:]),4),proposal=proposal,
                **({'scope':'per work'} if best=='separate catalogue faces' else {}))


def _learn_pictured_writing(db,manifest,work):
    """Test the publisher convention that a tall tang print contains writing on a disjoint group of scans."""
    from book_layout.runtime import digest
    from ndl.compare_document_ocr import _figure_review_store, _figure_audit_receipt, box_iou
    from book_layout.print_geometry import figure_print_density
    from scipy.optimize import linear_sum_assignment
    samples={};pages={}
    for key,page,role,epoch,rows in db.execute("""SELECT i.run_sha,r.result#>>'{meta,page}',r.result#>>'{meta,role}',r.result#>>'{meta,forecast}',r.result->'pages'
        FROM dictionary_shadow.figure_scan_index_v1 i JOIN ocr_shadow.reader_audit_v1 r USING(run_sha)
        WHERE i.pilot=%s AND i.stage='work complete page inventory reader v1' AND r.result#>>'{meta,work}'=%s
        ORDER BY i.run_sha""",(manifest,work)):
        if not rows or not rows[0]['complete']:continue
        tall=[v for v in rows[0]['views'] if v['rect']['bottom']-v['rect']['top']>2*(v['rect']['right']-v['rect']['left'])]
        if tall:
            samples.setdefault(int(page),{}).setdefault(role,[key,len(tall),sum(bool(v['glyphs']) for v in tall)])
            pages.setdefault(int(page),{}).setdefault(role,(epoch,[([10*v['rect'][k] for k in ('left','top','right','bottom')],
                bool(v['glyphs'])) for v in tall]))
    paired=[(p,s['sol'],s['terra']) for p,s in samples.items() if set(s)=={'sol','terra'} and s['sol'][1]==s['terra'][1]]
    paired.sort(key=lambda sample:digest([work,sample[0],'pictured writing']))
    if len(paired)<6:return None
    # Keep entire scans together and test both signed-only spreads and spreads with an unsigned drawing.
    groups=[[row for row in paired if any(a[2]<a[1] for a in row[1:])==has_unsigned] for has_unsigned in (False,True)]
    control=[];training=[]
    for group in groups:
        cut=max(1,len(group)//3) if len(group)>1 else 0
        control.extend(group[:cut]);training.extend(group[cut:])
    paired=control+training;n=len(control)
    if not n or len(training)<2:return None
    labels=[]
    for page,*_ in paired:
        (epoch,sol),(_,terra)=pages[page]['sol'],pages[page]['terra']
        overlap=[[box_iou(a,b) for b,_ in terra] for a,_ in sol];ii,jj=linear_sum_assignment(overlap,maximize=True)
        examples=[([round((x+y)/2) for x,y in zip(sol[i][0],terra[j][0])],sol[i][1])
                  for i,j in zip(ii,jj) if overlap[i][j]>=.55 and sol[i][1]==terra[j][1]]
        f=_figure_audit_receipt(db,epoch)['meta'];target=f['target']
        density=figure_print_density(db,target,_figure_audit_receipt(db,target['layout']),[b for b,_ in examples]) if examples else []
        labels.append([(tone,present) for tone,(_,present) in zip(density,examples)])
    def errors(subset,level):return sum((tone>=level)!=present for rows in subset for tone,present in rows)
    best=min(range(0,401,10),key=lambda k:(errors(labels[n:],k),k))
    verified=(best>0 and errors(labels[:n],best)<errors(labels[:n],0) and errors(labels[n:],best)<errors(labels[n:],0)
              and all(sum((tone>=best)==present for group in subset for tone,present in group)>=
                      .85*sum(len(group) for group in subset) for subset in (labels[:n],labels[n:])))
    if not verified:
        best=0
        for group in (paired[:n],paired[n:]):
            if any(sum(r[i][2] for r in group)<.82*sum(r[i][1] for r in group) for i in (1,2)):return None
    meta=dict(work=work,minimum_tone_per_mille=best,holdout_pages=n,training_pages=len(paired)-n,
        holdout_views=sum(map(len,labels[:n])),holdout_errors=[errors(labels[:n],0),errors(labels[:n],best)])
    return _figure_review_store(db,manifest,digest([work,paired,meta]),'work pictured writing convention v2',meta,paired)


def _page_family_signal(detections):
    """Use text geometry alone to choose a recurring page design."""
    boxes=[d[2:6] for d in detections if d[0]!=6]
    bins=[0]*16
    for l,t,r,b in boxes:
        bins[min(3,(t+b)//5000)*4+min(3,(l+r)//5000)]+=1
    return [round(100*n/max(1,len(boxes))) for n in bins]+[min(100,len(boxes)*2),
            round(100*sum(b-t>2*(r-l) for l,t,r,b in boxes)/max(1,len(boxes)))]


def branch_passage_fit(db,manifest,frames,baseline):
    """Compare the frozen owner alternatives on different physical pages from this branch."""
    from book_layout.runtime import digest
    from book_layout.passages import PARAGRAPH_RULE
    rows=db.execute("""SELECT DISTINCT ON (e.evidence->>'frame') e.evidence->>'frame',i.run_sha,
            f.result#>>'{meta,target,selection}',r.result#>'{pages,0,passage_errors}',r.result#>'{pages,0,failures}',
            r.result#>'{pages,0,paragraph_comparison}'
        FROM registry.events e JOIN dictionary_shadow.figure_scan_index_v1 i ON i.run_sha=e.evidence->>'proof'
        JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) JOIN ocr_shadow.reader_audit_v1 f ON f.run_sha=e.evidence->>'forecast'
        WHERE i.pilot=%s AND i.stage='work whole page layout verdict v1' AND e.kind='figure_layout_cursor'
        AND e.evidence->>'action'='checked' AND e.evidence->>'frame'=ANY(%s)
        AND jsonb_typeof(r.result#>'{pages,0,passage_errors}')='object' AND r.result#>'{pages,0,passage_errors}'<>'{}'::jsonb
        ORDER BY e.evidence->>'frame',e.id DESC""",(manifest,frames)).fetchall()
    clean=[(frame,key,selection,scores) for frame,key,selection,scores,failures,comparison in rows
           if baseline in scores and not any('incomplete' in f or 'unrecognized' in f or 'additional owners' in f for f in failures)]
    independent=sorted((r for r in clean if r[2]!='pattern discovery'),key=lambda r:digest([manifest,r[0],'branch link check']))
    n=max(2,len(independent)//3)
    control=independent[:n];training=independent[n:]+[r for r in clean if r[2]=='pattern discovery']
    if len(control)<2 or len(training)<2:return None
    candidates=set.intersection(*(set(scores) for _,_,_,scores in clean))
    if PARAGRAPH_RULE in candidates and baseline!=PARAGRAPH_RULE:
        comparisons={frame:c for frame,_,_,_,_,c in rows}
        for sample in (training,control):
            checks=[comparisons[row[0]] or {} for row in sample]
            if not all(c.get('baseline')==baseline and c.get('lost')==0 for c in checks) or not any(c.get('positive_gain') for c in checks):
                candidates.discard(PARAGRAPH_RULE)
    def errors(rule,sample):return sum(scores[rule] for _,_,_,scores in sample)
    best=min(candidates,key=lambda rule:(errors(rule,training),rule!=baseline,rule))
    if (errors(best,training)>=errors(baseline,training) or errors(best,control)>=errors(baseline,control)
            or any(scores[baseline]==0 and scores[best]>0 for _,_,_,scores in clean)):
        return None
    return dict(rule=best,previous=baseline,fit=[r[1] for r in training],holdout=[r[1] for r in control],
                metric='wrong passage owners per page',holdout_gain=(errors(baseline,control)-errors(best,control))/len(control),
                old_errors=errors(baseline,control),new_errors=errors(best,control))


def _test_print_owners(db,manifest,work,rule):
    """Calibrate candidate direct links on two-reader judgments, including links from incomplete pages."""
    from book_layout.forecast import figure_layout_forecast
    from book_layout.passages import figure_passage_key
    from ndl.compare_document_ocr import _figure_audit_receipt
    pages=[];seen=set()
    for proof,epoch in db.execute("""SELECT i.run_sha,r.result#>>'{meta,focus_epoch}' FROM dictionary_shadow.figure_scan_index_v1 i
        JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) WHERE i.pilot=%s AND i.stage='work whole page layout verdict v1'
        AND r.result#>>'{meta,work}'=%s AND jsonb_array_length(r.result#>'{pages,0,readers,sol}')>=2
        ORDER BY i.run_sha""",(manifest,work['work'])):
        frozen=_figure_audit_receipt(db,epoch)['meta'];result=_figure_audit_receipt(db,proof)['pages'][0]
        if frozen['frame'] in seen or not frozen.get('publisher_context'):continue
        votes=[]
        for role in ('sol','terra'):
            reading=_figure_audit_receipt(db,result['readers'][role][-1])
            if reading['stage']!='work complete page association reader v1' or not reading['pages']:break
            votes.append({s:sorted(g['owners']) for g in reading['pages'][0]['groups'] for s in g['passages']})
        if len(votes)!=2:continue
        f=figure_layout_forecast(db,work,frozen['target'],_figure_audit_receipt(db,frozen['target']['layout'])['stage'],rule,
            frozen['revision'],True,all_panels=True,geometry=frozen.get('geometry',[]),folio=frozen.get('folio_model'))
        if f['panels']!=frozen['panels'] or 'direct print references' not in f['alternatives']:continue
        spans={s['id']:figure_passage_key(s) for s in [*f['spans'],*f.get('source_passages',[])]}
        stable={spans[s]:v for s,v in votes[0].items() if s in spans and votes[1].get(s)==v}
        if not any(stable.values()):continue
        panel={tuple(p):n for n,p in f['panels'].items()}
        def errors(candidate):
            proposed={figure_passage_key(s):sorted(panel[tuple(p)] for p in s['owners'])
                for s in [*f['alternatives'].get(candidate,[]),*f.get('source_alternatives',{}).get(candidate,[])]}
            return sum(proposed.get(k,[])!=owners for k,owners in stable.items())
        pages.append([proof,len(stable),errors(rule),errors('direct print references')]);seen.add(frozen['frame'])
    if len(pages)<3:return None
    n=max(1,len(pages)//3)
    if any(a==0 and b>0 for _,_,a,b in pages) or any(sum(p[2]-p[3] for p in part)<=0 for part in (pages[:n],pages[n:])):return None
    return dict(rule='direct print references',previous=rule,control=pages[:n],fit=pages[n:])


def _work_page_families(db,manifest,name,examples,earlier):
    """Learn repeated figure positions from different pages with similar text columns; freeze the training split."""
    from collections import Counter
    from statistics import median
    from book_layout.runtime import digest
    from ndl.compare_document_ocr import _figure_review_store,_figure_audit_receipt,box_iou
    if len(examples)<13:return None,{},set()
    key=digest([manifest,name,sorted(examples.items()),'work text geometry families v1'])
    prior=db.execute("SELECT run_sha FROM dictionary_shadow.figure_scan_index_v1 WHERE pilot=%s AND source=%s AND stage='work text geometry families v1'",(manifest,key)).fetchone()
    trained={f for g in _figure_audit_receipt(db,prior[0])['pages'] for f in g['sources']} if prior else earlier
    ordered=sorted(examples,key=lambda f:(f not in trained,digest([manifest,name,f,'page family training'])))
    n=min(len(ordered),max(3,min(32,len(ordered)//4)))
    if len(ordered)>=10:n=min(n,max(0,len(ordered)-10))
    if n<3:return None,{},set()
    train=set(ordered[:n]);templates=[]
    def distance(a,b):return sum(abs(x-y) for x,y in zip(a,b))
    for f in sorted(train):
        vector,boxes=examples[f]
        near=min(templates,key=lambda a:distance(a[0],vector),default=None)
        if near and distance(near[0],vector)<=80:near[1].append((f,vector,boxes))
        else:templates.append((vector,[(f,vector,boxes)]))
    groups=[]
    for _,members in templates:
        typical=Counter(len(boxes) for _,_,boxes in members).most_common(1)[0]
        matched=[sorted(boxes) for _,_,boxes in members if len(boxes)==typical[0]]
        boxes=[[round(median(b[k] for b in group)) for k in range(4)] for group in zip(*matched)]
        stable=(len(matched)>=3 and typical[1]>=.8*len(members) and all(
                box_iou(observed,median_box)>=.65 for page in matched for observed,median_box in zip(page,boxes)))
        center=[round(median(v)) for v in zip(*(v for _,v,_ in members))]
        groups.append(dict(text_geometry=center,pictures=boxes,sources=[f for f,_,_ in members],stable=stable))
    receipt=_figure_review_store(db,manifest,key,'work text geometry families v1',
        dict(work=name,pages=len(examples),training=n,families=len(groups),stable_families=sum(g['stable'] for g in groups)),groups)
    nominations={}
    for f,(vector,_) in examples.items():
        choices=sorted((distance(vector,g['text_geometry']),i) for i,g in enumerate(groups))
        d,i=choices[0]
        if groups[i]['stable'] and d<=70 and (len(choices)==1 or choices[1][0]-d>=12):
            nominations[f]=(i,groups[i]['pictures'])
    return receipt,nominations,train
