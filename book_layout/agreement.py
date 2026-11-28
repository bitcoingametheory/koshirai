"""Freeze and test at most two complete ownership alternatives per passage."""

from book_layout.passages import figure_passage_key

PASS_RESULTS = ('exact', 'bounded')


def check_disposition(result, failures=()):
    """An incomplete observation cannot contradict the frozen layout on its own."""
    if result in PASS_RESULTS:
        return 'confirmed'
    if result in ('independent whole-page check unavailable', 'obsolete whole-page evidence'):
        return 'needs evidence'
    missing = {'incomplete', 'folio exclusion unverified', 'incomplete inventory',
               'incomplete passage coverage', 'additional owners remain possible', 'unrecognized owner',
               'unrecognized or duplicate passage', 'readers disagree on folio locations',
               'text layout was not established','registered regions lack independent evidence'}
    observations = [s.removeprefix('sol ').removeprefix('terra ') for s in (failures or [result])]
    return 'needs evidence' if all(s in missing for s in observations) else 'contradicted'


def subject_fits(crop, subject, other_subjects):
    """Keep boundary tolerance in the paper margin and exclude every neighboring subject."""
    if not subject or any(s is None for s in other_subjects) or any(
            len(b)!=4 or b[0]>=b[2] or b[1]>=b[3] for b in (crop,subject,*other_subjects)):
        return False
    def overlap(a,b):
        return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return (overlap(crop,subject)>=.98*overlap(subject,subject)
            and all(overlap(crop,s)<=.02*overlap(s,s) for s in other_subjects))


def freeze_owner_pairs(panels, passages, alternatives, primary, context):
    """Only nominate alternatives supported by a local caption or the same publisher entry."""
    names = {tuple(box): name for name, box in panels.items()}
    guesses = {rule: {figure_passage_key(s): tuple(sorted(names[tuple(b)] for b in s['owners'])) for s in links}
               for rule, links in alternatives.items()}
    pairs = {}
    for span in passages:
        rect = span.get('rect')
        if not rect:
            continue
        key = figure_passage_key(span)
        entry = context.get('passage_roles', {}).get(span['id'], {})
        if entry.get('role') in ('writing in view', 'heading', 'outside entry', 'printed period or rank',
                                  'printed list of signature forms'):
            continue
        local = set()
        for name, (x,y,r,b) in panels.items():
            left,top,right,bottom = rect
            across = min(r,right) >= max(x,left) and max(top-b,y-bottom,0) <= 1000
            beside = min(b,bottom) >= max(y,top) and max(left-r,x-right,0) <= 650
            same_entry = list((x,y,r,b)) in entry.get('candidate_views', ())
            if (same_entry if entry else across or beside):
                local.add(name)
        best = guesses[primary].get(key, ())
        options = {rules[key] for rules in guesses.values() if key in rules and set(rules[key]) <= local}
        if not best:
            options.add(())
        if len(local)==2 and len(best)==1 and best[0] in local:
            options.update((name,) for name in local)
        if best not in options or len(options)!=2:
            continue
        first,second = sorted(options)
        if len(set(first) ^ set(second)) <= 2:
            pairs[span['id']] = [list(first), list(second)]
    return pairs


def agreed_image_passages(focus,votes,pictured):
    """Recover an exact complete source-passage set for an individually checked illustration."""
    from book_layout.runtime import digest
    from book_layout.passages import figure_passage_key
    panels=focus['panels']
    spans={s['id']:figure_passage_key(s) for s in [*focus['spans'],*focus.get('source_passages',[])]}
    predictions={figure_passage_key(s):s['owners'] for s in [*focus['predicted_links'],*focus.get('predicted_source_links',[])]}
    evidence={}
    for role in ('sol','terra'):
        vote=votes.get(role,{})
        checks=vote.get('image_checks',[])
        if len(checks)!=len(panels) or {v['view'] for v in checks}!=panels.keys():return {}
        glyphs={digest([focus['epoch'],p,'pictured line'])[:9]:p for p in pictured.get(role,{})}
        assigned={}
        for group in vote['groups']:
            owners=group['owners']
            if len(set(owners))!=len(owners) or not set(owners)<=panels.keys():return {}
            for sid in group['passages']:
                if sid in assigned:return {}
                assigned[sid]=owners
        if assigned.keys()!=spans.keys()|glyphs.keys():return {}
        unstable=set(vote['misplaced'])|{a['passage'] for a in vote.get('alternatives',[])}
        evidence[role]={}
        for check in checks:
            p=check['view']
            if not (check['entire_picture'] and check['all_related_text'] and not check['unresolved'] and p not in vote['bad_crops']):continue
            if any(p in assigned.get(s,()) or any(p in opt['owners'] for a in vote.get('alternatives',[]) if a['passage']==s
                    for opt in a['choices']) for s in unstable):continue
            if any(assigned[s]!=[owner] for s,owner in glyphs.items() if p==owner or p in assigned[s]):continue
            evidence[role][p]=sorted(s for s in spans if p in assigned[s])
    return {p:dict(source_passages=ids,prediction_matches=ids==sorted(s for s,k in spans.items() if panels[p] in predictions.get(k,[])))
            for p,ids in evidence['sol'].items() if evidence['terra'].get(p)==ids}


def bounded_owners(focus, passages, votes):
    """Return auditable alternatives. None leaves at least one disputed link open."""
    if set(votes) != {'sol','terra'}:
        return None
    panels = focus['panels']
    names = {tuple(b): k for k,b in panels.items()}
    primary = {figure_passage_key(s): tuple(sorted(names[tuple(b)] for b in s['owners']))
               for s in [*focus['predicted_links'], *focus.get('predicted_source_links', [])]}
    observed = {}
    for role, vote in votes.items():
        if not vote.get('candidate_scope_complete') or not vote.get('complete') or vote.get('omitted') or vote.get('misplaced') or vote.get('bad_crops'):
            return None
        best = {}
        for group in vote['groups']:
            owners = tuple(sorted(group['owners']))
            if len(set(owners)) != len(owners) or not set(owners) <= panels.keys():
                return None
            for sid in group['passages']:
                if sid in best:
                    return None
                if sid in passages:
                    best[sid] = owners
        if best.keys() != passages.keys():
            return None
        choices = {sid: {owners} for sid, owners in best.items()}
        reported = set()
        for item in vote.get('alternatives', []):
            sid = item['passage']
            if sid not in choices or sid in reported or not item['reason'].strip():
                return None
            reported.add(sid)
            opts = {tuple(sorted(o['owners'])) for o in item['choices']}
            if len(opts)!=2 or best[sid] not in opts or any(len(o)!=len(set(o)) or not set(o)<=panels.keys() for o in opts):
                return None
            choices[sid] = opts
        observed[role] = choices
    result = {}
    for sid, span in passages.items():
        seen = observed['sol'][sid] | observed['terra'][sid]
        if seen == {primary.get(figure_passage_key(span), ())}:
            continue
        admissible = {tuple(x) for x in focus.get('owner_pairs', {}).get(sid, ())}
        if len(admissible)!=2 or not seen<=admissible:
            return None
        result[sid] = dict(admissible=sorted(map(list,admissible)), observed=sorted(map(list,seen)),
                           common=sorted(set.intersection(*(set(s) for s in seen))),
                           possible=sorted(set.union(*(set(s) for s in seen))))
    return result


def owner_changes(truth, before, after):
    from collections import Counter
    changes=Counter(judged=len(truth))
    for key,owners in truth.items():
        old=before.get(key,())==owners
        new=after.get(key,())==owners
        changes['lost']+=old and not new
        changes['positive_gain']+=bool(owners) and new and not old
    return dict(changes)


def line_pair_readings(chains,orders,primary):
    """A delta of one means these columns were consecutive in the reader's passage inventory."""
    from collections import Counter
    ranks={}
    for role,reading in orders.items():
        order=reading.get('primary_order') or []
        counts=Counter(order)
        ranks[role]={sid:i for i,sid in enumerate(order) if counts[sid]==1}
    return [dict(right=a,left=b,steps={role:rank[b]-rank[a] if a in rank and b in rank else None
                                       for role,rank in ranks.items()})
            for chain in chains for a,b in zip(chain,chain[1:]) if a in primary and b in primary]


def reviewed_passages(db, manifest, epoch, focus, observation, comparison=None):
    """Reconcile independent page readings against the selected text, retaining both votes."""
    from collections import defaultdict
    from db.l1_linkage import _image_whole_reader_pair
    from ndl.compare_document_ocr import _figure_audit_receipt
    target=focus['target']
    page=db.execute("""SELECT encode(source,'hex'), original_page, encode(text_sha,'hex'), dictionary_shadow.page_text_v1(id)
                       FROM dictionary_shadow.page_locator_v1 WHERE id=%s""", (target['address'],)).fetchone()
    if not page or page[:3]!=(target['source'],target['physical_page'],focus['text_sha256']):
        raise ValueError('Selected text or original changed since the frozen prediction')
    pair=_image_whole_reader_pair(db,manifest,epoch,focus,observation)
    prediction=dict(forecast=epoch,original=target['source'],frame=focus['frame'],layout=target['layout'],
                    section=target.get('publisher_section'),predicted_owners=focus.get('owner_pairs',{}),
                    semantic_contrast=focus.get('semantic_contrast'),pictures=focus['panels'],text_sha256=focus['text_sha256'])
    if comparison:
        frozen=_figure_audit_receipt(db,comparison)
        if (frozen['pilot'],frozen['stage'],frozen['meta'].get('forecast'))!=(manifest,'work retained semantic forecast v1',epoch):
            raise ValueError('This comparison belongs to a different forecast')
        prediction.update(comparison=comparison,semantic_contrast=frozen['pages'][0])
    if not pair:
        return dict(prediction,status='needs independent inventory and association receipts for the same original')
    _,citations,packing,_,_=pair
    fields={}; owners={}; alternatives={}; orders={}
    for role,pin in citations.items():
        vote=_figure_audit_receipt(db,pin['receipt'])['pages'][0]
        inventory=_figure_audit_receipt(db,pin['inventory']['receipt'])['pages'][0]
        orders[role]=dict(direction=inventory.get('direction'),primary_order=vote.get('primary_order'))
        groups=defaultdict(list)
        for group in vote['groups']:
            for sid in group['passages']:
                groups[sid].append(group['owners'])
        unresolved=set(vote.get('misplaced',[]))|{x['passage'] for x in vote.get('alternatives',[])}
        alternatives[role]={r['passage']:r for r in vote.get('alternatives',[])}
        owners[role]={sid:sorted(v[0]) for sid,v in groups.items() if len(v)==1 and sid not in unresolved
                      and len(set(v[0]))==len(v[0]) and set(v[0])<=focus['panels'].keys()
                      and not set(v[0]).intersection(vote.get('bad_crops',[]))}
        by_span=defaultdict(list)
        for group in vote.get('entry_fields',[]):
            for sid in group['passages']:
                by_span[sid].append([group['leaf'],group['entry'],group['field']])
        fields[role]={sid:rows[0] for sid,rows in by_span.items() if len(rows)==1 and sid not in unresolved}
    records=[]
    for span in [*focus['spans'],*focus.get('source_passages',[])]:
        sid=span['id']; readings={role:v.get(sid) for role,v in owners.items()}
        a,b=(readings[r] for r in ('sol','terra'))
        field=fields['sol'].get(sid)
        literal=span['literal'] if 'source_reading' in span else page[3][slice(*span['offsets'])]
        records.append(dict(span, literal=literal, owner_votes=readings,
                            alternatives={r:v[sid] for r,v in alternatives.items() if sid in v},
                            field_votes={r:v[sid] for r,v in fields.items() if sid in v},
                            owners=a if a==b and span.get('rect') else None,
                            entry_field=field if span.get('rect') and field==fields['terra'].get(sid) else None))
    contrast=prediction.get('semantic_contrast') or {}
    traced=line_pair_readings(contrast.get('chains',[]),orders,{s['id'] for s in focus['spans']})
    return dict(prediction,native_size=packing['native_size'],reading_order=dict(predicted=focus.get('text_layout'),
                readers=orders,line_pairs=traced),readers=citations,passages=records,
                complete_images=observation.get('complete_image_passages',{}))


def verified_picture_passages(reviews,original):
    """Materialize complete reviewed links in source coordinates, retaining incompatible readings."""
    from collections import defaultdict
    from book_layout.runtime import digest
    pictures=defaultdict(dict)
    for review in reviews:
        if review['original']!=original:raise ValueError('Picture review belongs to another original')
        by_id={s['id']:s for s in review.get('passages',[])}
        for view,result in review.get('complete_images',{}).items():
            ids=result['source_passages']
            if not set(ids)<=by_id.keys() or set(review.get('readers',{}))!={'sol','terra'}:continue
            box=tuple(review['pictures'][view])
            fields=('offsets','rect','literal','source_reading','source_region')
            spans=[{k:by_id[i][k] for k in fields if k in by_id[i]} for i in ids]
            spans.sort(key=digest)
            variant=pictures[box].setdefault(digest([review['text_sha256'],spans]),dict(
                selected_ocr=review['text_sha256'],passages=spans,observations=[]))
            variant['observations'].append(dict(forecast=review['forecast'],verdict=review['verdict'],view=view,
                readers=review['readers'],whole_subject_confirmed=result.get('whole_subject_confirmed')))
    return [dict(original=original,rect_per_10000=list(box),status='agreed' if len(variants)==1 else 'conflicting complete readings',
                 alternatives=list(variants.values())) for box,variants in sorted(pictures.items())]
