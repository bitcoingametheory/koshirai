"""Read-only reviewed evidence reuse. Explicit human reviews remain separate from model proposals."""
import json
from pathlib import Path
from .request_contracts import digest,require_hash,canonical,reference_request
PROVENANCE_KEYS=('source_sha256','crop_sha256','locator','style','geometry','orientation')

def lookup(request, *, retrieve=None):
    """One bounded reference query; related passages never rewrite a source reading."""
    from .sword_library import lookup as facts
    request=reference_request(request);text=request['text']
    result=facts(text)
    from .dictionary_lookup import LexicalReader,identity
    library=identity(request.get('lexicon_path')) if request.get('lexicon_path') else identity()
    if library.get('state')!='unavailable':
        reader=LexicalReader(request['lexicon_path']) if request.get('lexicon_path') else LexicalReader()
        try:
            evidence=reader.character_evidence(c for c in text if ord(c)>127 and c.isalpha())
            result['character_support']={
                'characters':{c:{'codepoint':v['codepoint'],'present_in':[k for k in ('kanjidic2','unihan','mj','ivd') if v[k]]} for c,v in evidence['characters'].items()},
                'variants':evidence['variants'],'releases':[{k:r[k] for k in ('source','sha256')} for r in evidence['releases']],
                'scope':'Compact exact-codepoint evidence; full character records are available through LexicalReader.character_evidence.'}
        finally:reader.close()
    result['reference_context']=retrieve(request) if retrieve else {
        'state':'no_external_provider','passages':[],'scope':'Portable derived facts only; connect a source-bound retrieval adapter for original passages.'}
    result['reference_policy']='Character dictionaries support forms; references support cited meanings; smith and object records remain distinct source claims.'
    result['identity_accepted']=False
    return result

def retained_json(spec):
    raw=Path(spec['path']).read_bytes()
    if digest(raw)!=require_hash(spec['sha256']):raise ValueError('Retained payload hash mismatch')
    return json.loads(raw)
def reviewed_reuse(spec,identity):
    record=retained_json(spec)
    review=record.get('source_review') or {}
    matched=all(key in identity and key in record and record[key]==identity[key] for key in PROVENANCE_KEYS)
    # Model consensus/cost and a top-level verified flag cannot authorize reuse.
    valid=(matched and review.get('method')=='source_pixels' and review.get('reviewer_kind')=='human'
           and bool(review.get('reviewer_id')) and bool(review.get('review_record_id'))
           and review.get('source_sha256')==identity.get('source_sha256')
           and review.get('crop_sha256')==identity.get('crop_sha256')
           and review.get('locator')==identity.get('locator') and review.get('decision')=='source_verified'
           and isinstance(record.get('literal_text'),str))
    return {'state':'source_verified' if valid else 'proposal','record':record,'reusable':bool(valid),
            'reason':'exact_source_review' if valid else 'missing_or_mismatched_source_review'}
def witness_chain(row):
    evidence=row.get('evidence') or {}
    return evidence.get('original_chain_id') or evidence.get('source_sha256') or evidence.get('raw_sha256') or canonical({'source':row.get('source'),'record':row.get('source_record_id')}).decode()
def export_reviewed(request):
    records=[];seen={};source_splits={};excluded=[]
    for spec in request.get('records',[]):
        identity=spec.get('identity') or {};result=reviewed_reuse(spec,identity);record=result['record']
        if not result['reusable']:
            excluded.append({'sha256':spec['sha256'],'reason':result['reason']});continue
        group=record.get('split_group')
        if not group:raise ValueError('Reviewed export requires source/work/edition split_group')
        split=record.get('split')
        if split not in ('train','validation','test'):raise ValueError('Explicit immutable split required')
        if group in seen and seen[group]!=split:raise ValueError('Source/work/edition split leakage')
        seen[group]=split
        source=record['source_sha256']
        if source in source_splits and source_splits[source]!=split:raise ValueError('Original source split leakage')
        source_splits[source]=split
        if record.get('label_origin') in ('model','self_label','consensus'):raise ValueError('Model label cannot enter training export')
        if record.get('label_origin')!='source_review':raise ValueError('Explicit source_review label origin required')
        if spec.get('crop'):
            crop=Path(spec['crop']).read_bytes()
            if digest(crop)!=record['crop_sha256']:raise ValueError('Training crop mismatch')

        records.append({k:record.get(k) for k in (*PROVENANCE_KEYS,'literal_text','original_text','corrections','source_review','split_group','split','negative')})
    unique={digest(canonical(r)):r for r in records}
    return {'schema':'source-reviewed-export-v2','records':[unique[k] for k in sorted(unique)],'excluded':excluded,'training_run':False}


def printed_spellings(query, library):
    """Return cited printed alternatives for an exact Latin reading, including list headwords."""
    import re
    import unicodedata

    def reading(text):
        text = unicodedata.normalize('NFD', text.casefold())
        text = ''.join(c for c in text if not unicodedata.combining(c))
        if re.fullmatch(r'[a-z\s‐‑–—-]+', text):
            return re.sub(r'[\s‐‑–—-]+', '', text)
        return None

    key = reading(query)
    if not key:
        return []
    witnesses = []
    for row in [*library.get('terms', []), *library.get('forms', [])]:
        roman = row.get('printed_romaji') or ''
        literal = row.get('literal') or ''
        if not literal or reading(roman) != key:
            continue
        citations = [c for c in row.get('citations', [])
                     if c.get('locator') and re.fullmatch('[0-9a-f]{64}', c.get('source_sha256') or '')]
        if not citations:
            continue
        parts = [part.strip() for part in literal.split('・')]
        if not all(re.fullmatch(r'[ぁ-ヿ㐀-鿿々ー]+', part) for part in parts):
            parts = []
        witnesses.append(dict(literal=literal, reading=roman, forms=list(dict.fromkeys([roman, literal, *parts])),
                              citations=citations))
    return witnesses


def find_passages(graph, terms, *, scan=None, offset=0, limit=5, prefer_images=False, brief=False):
    """Read a saved graph. A printed association carries its source claim, never a visual approval."""
    import re
    from collections import defaultdict

    if graph.get('schema') not in ('book-layout-semantic-links-v1', 'book-layout-semantic-links-v2'):
        raise ValueError('Supply a saved semantic graph from book_layout parse')
    if not 1 <= limit <= 50 or offset < 0 or not terms or len(terms)>32 or any(not t.strip() or len(t)>200 for t in terms):
        raise ValueError('Supply 1–32 spellings, a nonnegative offset and a result limit of 1–50')
    patterns=[]
    for term in dict.fromkeys(t.strip() for t in terms):
        literal=re.escape(term)
        if term[0].isascii() and term[0].isalpha():literal=r'(?<![a-zA-Z])'+literal
        if term[-1].isascii() and term[-1].isalpha():literal+=r'(?![a-zA-Z])'
        patterns.append((term,re.compile(literal,re.IGNORECASE)))
    pages={p['scan']:p for p in graph['pages']}
    if scan is not None and scan not in pages:raise ValueError('Scan does not occur in this edition')
    # Only a printed text-to-picture relation qualifies. A shared chapter supplies context separately.
    visual={'caption_picture','captioned_by','picture_text','inscription_picture','inscribed_by','described_by',
            'describes_picture','text_inside_picture','interior_ocr','referenced_picture','cited_by_record',
            'panel_group_captioned_by','panel_group_described_by'}
    image_kinds={'picture','detection','diagram_cell','panel_group'}
    local=defaultdict(list);incoming=defaultdict(list)
    for s,p in pages.items():
        for e in p['links']:
            k=(s,e['subject']);rel=e['relation']
            if rel in ('line_paragraph','paragraph_heading') or rel in visual:local[k].append(e)
            if rel in visual and p['nodes'][k[1]]['kind'] in image_kinds:
                for a in e['alternatives']:
                    for t in a['targets']:incoming[tuple(t)].append((k,e))
    def links(address,relation):
        return [tuple(t) for e in local[address] if e['relation']==relation and e['status']=='linked'
                for a in e['alternatives'] for t in a['targets']]
    def node(a):return pages[a[0]]['nodes'][a[1]]
    def image_edges(addresses):
        result={}
        for address in addresses:
            for src,e in [*((address,e) for e in local[address] if e['relation'] in visual),*incoming[address]]:
                key=(src,e['relation'])
                if key in result:continue
                groups=[]
                for alt in e['alternatives']:
                    images=[src] if node(src)['kind'] in image_kinds else [tuple(t) for t in alt['targets'] if node(t)['kind'] in image_kinds]
                    if images:
                        groups.append(dict(images=[dict(scan=s,id=k,bbox=node((s,k)).get('bbox'),original=pages[s]['original'],
                                                   dimensions=pages[s]['dimensions'],source=pages[s].get('source'))
                                                   for s,k in images],targets=alt['targets'],basis=alt['basis']))
                if groups or e['status']=='open':
                    result[key]=dict(subject=src,relation=e['relation'],status=e['status'],alternatives=groups)
        return list(result.values())
    found=[]
    for s,p in pages.items():
        if scan is not None and s!=scan:continue
        for k,n in p['nodes'].items():
            txt=n.get('text','')
            if not txt or n['kind'] not in ('line','paragraph','reading','caption','reference','heading','entry','glossary_term'):continue
            hits=[(t,m) for t,pattern in patterns if (m:=pattern.search(txt))]
            if not hits:continue
            addr=(s,k);pars=links(addr,'line_paragraph');addresses=[addr,*pars]
            sources=n.get('regions',[]);pictures=any(e['status']=='linked' for _,e in incoming[addr]) or any(e['relation'] in visual and e['status']=='linked' for e in local[addr])
            exact=any(txt.strip().casefold()==t.casefold() for t,_ in hits)
            score=(prefer_images and pictures,exact,n['kind'] in ('caption','heading','reading'),pictures,bool(sources))
            found.append((score,s,k,hits,addresses))
    found.sort(key=lambda r:(tuple(-int(v) for v in r[0]),r[1],r[2]))
    rows=[]
    for _,s,k,hits,addresses in found[offset:offset+limit]:
        n=node((s,k));p=pages[s];t,m=hits[0];txt=n['text'];start=max(0,m.start()-54);end=min(len(txt),m.end()+70)
        headings=sorted({owner for a in addresses for owner in links(a,'paragraph_heading')})
        images=image_edges(addresses)
        if brief:
            rows.append(dict(scan=s, id=k, excerpt=txt[start:end], bbox=n.get('bbox'),
                             headings=[node(owner).get('text', '') for owner in headings],
                             linked_images=len({(im['scan'], im['id']) for link in images if link['status']=='linked'
                                                for group in link['alternatives'] for im in group['images']}),
                             open_image_links=sum(link['status']=='open' for link in images)))
            continue
        rows.append(dict(scan=s,id=k,kind=n['kind'],role=n.get('role'),source=p.get('source'),original=p['original'],dimensions=p['dimensions'],
                         bbox=n.get('bbox'),spellings=[form for form,_ in hits],match=[m.start(),m.end()],
                         excerpt=txt[start:end],excerpt_start=start,
                         headings=[dict(scan=h,id=key,text=node((h,key)).get('text','')) for h,key in headings],
                         image_links=images))
    frames = {str(row['scan']): dict(original=pages[row['scan']]['original'], source=pages[row['scan']].get('source'))
              for row in rows} if brief else {}
    return dict(**({'frames':frames} if brief else {}),edition=graph.get('edition'),matched_nodes=len(found),matched_scans=len({r[1] for r in found}),rows=rows,
                next_offset=offset+limit if offset+limit<len(found) else None)
