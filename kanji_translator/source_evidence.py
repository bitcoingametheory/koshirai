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

    from .glossary_bridge import material_key
    label = material_key(query)
    witnesses = []
    for row in library.get('materials',{}).get(label,[]):
        if (material_key(row['english'])==label and row.get('literal') and row.get('locator')
                and re.fullmatch('[0-9a-f]{64}',row.get('source_sha256',''))):
            witnesses.append(dict(english=row['english'],literal=row['literal'],forms=[row['literal']],
                                  citations=[dict(source_sha256=row['source_sha256'],locator=row['locator'])]))
    key = reading(query)
    if not key:
        return witnesses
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


def numbered_references(page):
    """Follow an explicit figure reference to one already-linked numbered caption on this scan."""
    from book_layout.document import _figure_refs
    from collections import defaultdict
    nodes = page['nodes']
    anchors, captions = defaultdict(set), set()
    for edge in page['links']:
        if edge['status']!='linked' or edge['relation']!='caption_picture':
            continue
        caption=edge['subject']
        if caption not in nodes:
            continue
        text=nodes[caption].get('text','').lstrip()
        refs=list(_figure_refs(text))
        if len(refs)!=1 or refs[0][1][0]!=0:
            continue
        for group in edge['alternatives']:
            targets=tuple(sorted(tuple(t) for t in group['targets']))
            if targets and all(s==page['scan'] and nodes.get(k,{}).get('bbox') for s,k in targets):
                anchors[refs[0][0]].add((caption,targets))
                captions.add(caption)
    if not anchors:
        return
    for key,node in nodes.items():
        if key in captions or node['kind']!='line':
            continue
        text=node.get('text','')
        refs=list(_figure_refs(text))
        if not refs or refs[0][1][0]==0:
            continue
        for ref,span in refs:
            if ref[0]=='table' or (text[span[1]:span[1]+1].isascii() and text[span[1]:span[1]+1].isalnum()):
                continue
            observations=anchors.get(ref,())
            choices={targets for _,targets in observations}
            if len(choices)!=1:
                continue
            yield dict(subject=key,relation='cites_numbered_figure',status='proposed',reference_span=span,
                       captions=[[page['scan'],k] for k,_ in sorted(observations)],alternatives=[
                dict(targets=list(next(iter(choices))),basis=['explicit printed reference '+text[slice(*span)],
                     'same-scan caption '+', '.join(sorted(k for k,_ in observations))])])


def plate_labels(page):
    """Locate short labels immediately below, or wholly inside, one narrow view of a plate."""
    import re
    width, height = page['dimensions']
    if width <= 0 or height <= 0:
        return
    views = []
    for key, node in page['nodes'].items():
        box = node.get('bbox')
        if node['kind'] not in ('picture', 'detection') or not box:
            continue
        left, top, right, bottom = box
        if 0 < right-left < .12*width and bottom-top >= max(.16*height, 2.5*(right-left)):
            views.append((key, box, node['kind']))
    if not views:
        return
    lines = [n['bbox'] for n in page['nodes'].values() if n['kind']=='line' and n.get('bbox') and n.get('mode')=='vertical']
    labels = []
    for key, node in page['nodes'].items():
        box = node.get('bbox')
        if node['kind'] != 'line' or node.get('mode') != 'vertical' or not box:
            continue
        text = node.get('text','').strip()
        if not re.fullmatch(r'[㐀-鿿々ぁ-ヿー〇]{2,16}',text):
            continue
        left, top, right, bottom = box
        center = (left+right)/2
        candidates = []
        for target, (x,y,r,b), kind in views:
            if not (x <= center <= r and right-left <= r-x):
                continue
            centered = abs(center-(x+r)/2)/(r-x)
            if centered > .39:
                continue
            if -.012*height <= top-b <= .035*height and bottom-top <= .10*height:
                role = 'aligned_plate_label'
            elif x <= left and right <= r and y <= top and bottom <= b and bottom-top >= .12*height:
                role = 'interior_plate_label'
            else:
                continue
            candidates.append((target, (x,y,r,b), kind, role, centered))
        for role in ('aligned_plate_label','interior_plate_label'):
            matches = [m for m in candidates if m[3]==role]
            if not matches:
                continue
            # Source and detector proposals can overlap one physical view. Refuse lateral rivals.
            target, bounds, kind, _, _ = min(matches, key=lambda m:(m[2]!='picture', m[4], m[0]))
            x,y,r,b = bounds
            if any(min(r,c[1][2])-max(x,c[1][0]) < .65*max(r-x,c[1][2]-c[1][0]) for c in matches):
                continue
            # At least one distinct view shares the row, or two observations bound this view.
            same_row = any((u<=x or l>=r) and min(b,v)-max(y,t) >= .6*(b-y)
                           and max(l-r,x-u) < .15*width for _,(l,t,u,v),_ in views)
            corroborated = any(k!=target and min(r,u)-max(x,l)>=.75*max(r-x,u-l)
                               and min(b,v)-max(y,t)>=.65*max(b-y,v-t)
                               for k,(l,t,u,v),other in views if other!=kind)
            if (role=='interior_plate_label' and not corroborated) or not (same_row or corroborated):
                continue
            if role=='aligned_plate_label':
                # Body columns continue together under newspaper photographs.
                # An isolated printed label leaves a wider strip of white beside the glyphs.
                if any(0 < abs((a+c)/2-center) < 2.7*(right-left)
                       and min(bottom,v)-max(top,t) > .4*(bottom-top) for a,t,c,v in lines):
                    continue
            labels.append((box, bounds, dict(subject=key, relation=role, status='proposed', alternatives=[
                dict(targets=[[page['scan'],target]], basis=['vertical printed line and bounded plate view',
                     'independent source and detector bounds' if corroborated else 'distinct neighboring view in row'])])))
            break
    for box,view,edge in labels:
        if edge['relation']=='interior_plate_label' or any(
                other['relation']=='aligned_plate_label' and (v[2]<=view[0] or v[0]>=view[2])
                and abs(box[1]-b[1]) <= .025*height and max(v[0]-view[2],view[0]-v[2]) <= .22*width
                for b,v,other in labels):
            yield edge


def signed_entry_examples(page):
    """Follow a pictured inscription to its own named entry on this frame."""
    import re
    from collections import defaultdict

    owners = defaultdict(set)
    for edge in page['links']:
        relation = edge['relation']
        if relation in ('entry_heading', 'paragraph_entry', 'inscription_picture') and edge['status'] == 'linked':
            for group in edge['alternatives']:
                owners[edge['subject'], relation].update(key for scan,key in group['targets'] if scan == page['scan'])
    examples = defaultdict(list)
    for key, inscription in page['nodes'].items():
        if inscription.get('role') != 'image_mei':
            continue
        literal = (inscription.get('text') or '').strip()
        if not re.fullmatch(r'[㐀-鿿]{2,8}', literal):
            continue
        entries = owners.get((key,'paragraph_entry'), set())
        subjects = owners.get((key,'inscription_picture'), set())
        if len(entries) != 1 or len(subjects) != 1:
            continue
        entry, = entries
        headings = owners.get((entry,'entry_heading'), set())
        if len(headings) != 1:
            continue
        heading, = headings
        title = page['nodes'][heading]
        if title.get('role') != 'dictionary_entry_heading' or not (title.get('text') or '').lstrip(' ◇◆').startswith(literal):
            continue
        picture, = subjects
        examples[heading].append((picture,key,entry))
    for heading,rows in examples.items():
        yield dict(subject=heading,relation='signed_entry_example',status='linked',alternatives=[
            dict(targets=[[page['scan'],p] for p in sorted({r[0] for r in rows})],
                 basis=['Printed inscription, its assigned entry and the name opening that entry heading'],
                 witnesses=[[page['scan'],inscription,entry,picture] for picture,inscription,entry in rows])])


def _numbered_footers(pages):
    """Look up printed folios in older single-page graphs with an unclassified numeral."""
    candidates = {}
    for scan,page in pages.items():
        w,h = page['dimensions']
        if w>=h or any(n['kind'] in ('leaf','folio') for n in page['nodes'].values()):
            continue
        rows = [(k,text) for k,n in page['nodes'].items() if n['kind']=='line'
                and (b:=n.get('bbox')) and b[1]>.90*h and .35*w < (b[0]+b[2])/2 < .65*w
                and (text:=(n.get('text') or '').strip()) and text.isascii()
                and text.isdigit() and len(text)<=7]
        if len(rows)==1:
            key,value = rows[0]
            candidates[scan] = (int(value),key)
    found = {}
    for scan,(number,key) in candidates.items():
        for start in range(scan-2,scan+1):
            run = range(start,start+3)
            if all(i in candidates and candidates[i][0]-i==number-scan for i in run):
                found[scan] = dict(number=number,node=key,role='printed footer sequence',
                                   evidence=[dict(targets=[[i,candidates[i][1]] for i in run])])
                break
    return found


def _printed_locations(page, gutter):
    """Map a positioned occurrence to its leaf and to the page number evidence retained by the parser."""
    leaves = {n['side']: n['bbox'] for n in page['nodes'].values()
              if n['kind'] == 'leaf' and n.get('side') in ('left', 'right') and n.get('bbox')}
    folios = {}
    for edge in page['links']:
        if edge['relation'] != 'folio_evidence' or edge['status'] != 'linked':
            continue
        n = page['nodes'][edge['subject']]
        if n['kind'] == 'folio' and n.get('number') is not None:
            folios[n.get('side','page')] = dict(number=n['number'],role=n['role'],node=edge['subject'],
                                                 evidence=edge['alternatives'])
    spread = bool(leaves.keys() & {'left','right'} or folios.keys() & {'left','right'})
    def side(box):
        if not spread:
            return 'page'
        if not box:
            return None
        # Use the actual bounded leaves. A crop spanning the gutter has no single owner.
        hit = [k for k,v in leaves.items() if min(v[2],box[2])-max(v[0],box[0]) > .5*(box[2]-box[0])]
        if len(hit)==1:
            return hit[0]
        if not hit and gutter:
            width = page['dimensions'][0]
            if box[2] < gutter[0]*width:
                return 'left'
            if box[0] > gutter[1]*width:
                return 'right'
        return None
    return side, folios


def find_passages(graph, terms, *, scan=None, offset=0, limit=5, prefer_images=False, brief=False, folio=None, near=None):
    """Read a saved graph. A printed association carries its source claim, never a visual approval."""
    import re
    from collections import defaultdict

    if graph.get('schema') not in ('book-layout-semantic-links-v1', 'book-layout-semantic-links-v2'):
        raise ValueError('Supply a saved semantic graph from book_layout parse')
    if not 1 <= limit <= 50 or offset < 0 or not terms or len(terms)>32 or any(not t.strip() or len(t)>200 for t in terms):
        raise ValueError('Supply 1–32 spellings, a nonnegative offset and a result limit of 1–50')
    if folio is not None and (type(folio) is not int or folio < 0):
        raise ValueError('Supply a nonnegative printed page number')
    if near is not None and (not isinstance(near,str) or not near.strip() or len(near)>200):
        raise ValueError('Supply one printed context phrase of 1–200 characters')
    near_pattern = re.compile(re.escape(near.strip()), re.IGNORECASE) if near is not None else None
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
            'panel_group_captioned_by','panel_group_described_by','signed_entry_example'}
    projected={'aligned_plate_label','interior_plate_label','cites_numbered_figure'}
    image_kinds={'picture','detection','diagram_cell','drawing','panel_group'}
    local=defaultdict(list);incoming=defaultdict(list);entry_images=defaultdict(list)
    for s,p in pages.items():
        for e in p['links']:
            k=(s,e['subject']);rel=e['relation']
            if rel in ('line_paragraph','paragraph_heading','paragraph_entry','entry_heading') or rel in visual:local[k].append(e)
            if prefer_images and rel in ('picture_heading','picture_entry') and e['status']=='linked' and p['nodes'][k[1]]['kind'] in image_kinds:
                for group in e['alternatives']:
                    for owner in group['targets']:entry_images[tuple(owner)].append((k,rel))
            if rel in visual and p['nodes'][k[1]]['kind'] in image_kinds:
                for a in e['alternatives']:
                    for t in a['targets']:incoming[tuple(t)].append((k,e))
    for s,p in pages.items():
        if prefer_images and (scan is None or scan==s):
            for edge in signed_entry_examples(p):
                local[(s,edge['subject'])].append(edge)
            for edge in numbered_references(p):
                local[(s,edge['subject'])].append(edge)
            for edge in plate_labels(p):
                address=(s,edge['subject'])
                if not incoming[address] and not any(e['relation'] in visual for e in local[address]):
                    local[address].append(edge)
    def links(address,relation):
        return [tuple(t) for e in local[address] if e['relation']==relation and e['status']=='linked'
                for a in e['alternatives'] for t in a['targets']]
    def node(a):return pages[a[0]]['nodes'][a[1]]
    def image_edges(addresses):
        result={}
        for address in addresses:
            for src,e in [*((address,e) for e in local[address] if e['relation'] in visual|projected),*incoming[address]]:
                key=(src,e['relation'],tuple(tuple(t) for a in e['alternatives'] for t in a['targets']))
                if key in result:continue
                groups=[]
                for alt in e['alternatives']:
                    images=[src] if node(src)['kind'] in image_kinds else [tuple(t) for t in alt['targets'] if node(t)['kind'] in image_kinds]
                    if images:
                        groups.append(dict(images=[dict(scan=s,id=k,bbox=node((s,k)).get('bbox'),original=pages[s]['original'],
                                                   dimensions=pages[s]['dimensions'],source=pages[s].get('source'))
                                                   for s,k in images],targets=alt['targets'],basis=alt['basis'],
                                                   **({'witnesses':alt['witnesses']} if 'witnesses' in alt else {})))
                if groups or e['status']=='open':
                    result[key]=dict(subject=src,relation=e['relation'],status=e['status'],alternatives=groups)
                    if e.get('captions'):
                        result[key].update(reference_span=e['reference_span'],captions=e['captions'])
        return list(result.values())
    # Learn a conservative gutter interval from other spreads in the same edition.
    # Outside-margin text can still be on a known leaf even if its leaf box is absent.
    from statistics import median
    intervals = []
    for p in pages.values():
        pair = {n.get('side'):n['bbox'] for n in p['nodes'].values() if n['kind']=='leaf' and n.get('bbox')}
        if 'left' in pair and 'right' in pair and pair['left'][2] < pair['right'][0]:
            width = p['dimensions'][0]
            intervals.append((pair['left'][2]/width,pair['right'][0]/width))
    gutter = None
    if len(intervals)>=3:
        gutter = (median(a for a,_ in intervals),median(b for _,b in intervals))
    footer_numbers = _numbered_footers(pages)
    located = {}
    choices = set()
    found=[]
    for s,p in pages.items():
        if scan is not None and s!=scan:continue
        side, numbers = _printed_locations(p,gutter)
        if s in footer_numbers:
            numbers.setdefault('page',footer_numbers[s])
        context_lines = defaultdict(list)
        if near_pattern:
            for key,witness in p['nodes'].items():
                box = witness.get('bbox')
                if box and witness['kind'] in ('line','heading','caption','reading') and near_pattern.search(witness.get('text') or ''):
                    location = side(box)
                    if location is not None:
                        context_lines[location].append((key,box))
            if not context_lines:
                continue
        for k,n in p['nodes'].items():
            txt=n.get('text','')
            if not txt or n['kind'] not in ('line','paragraph','reading','caption','reference','heading','entry','glossary_term'):continue
            hits=[(t,m) for t,pattern in patterns if (m:=pattern.search(txt))]
            if not hits:continue
            box = n.get('bbox')
            leaf = side(box)
            number = numbers.get(leaf)
            if folio is not None and (not number or number['number'] != folio):
                continue
            witnesses = context_lines.get(leaf, ())
            if near_pattern and (not witnesses or not box):
                continue
            addr=(s,k);pars=links(addr,'line_paragraph');addresses=[addr,*pars]
            sources=n.get('regions',[]);pictures=any(e['status']=='linked' for _,e in incoming[addr]) or any(e['relation'] in visual and e['status']=='linked' for e in local[addr])
            exact=any(txt.strip().casefold()==t.casefold() for t,_ in hits)
            candidate = any(e['relation'] in projected for e in local[addr])
            score=(prefer_images and (pictures or candidate),exact,n['kind'] in ('caption','heading','reading'),pictures,bool(sources))
            location = dict(leaf=leaf, folio=number['number'] if number else None)
            if number:
                location['folio_basis'] = number['role']
                location['folio_node'] = number['node']
                if folio is not None:
                    location['folio_witnesses'] = [addr for group in number['evidence'] for addr in group['targets']]
            if witnesses:
                w,h = p['dimensions']
                def distance(item):
                    a,b,c,d = item[1]
                    return ((a+c-box[0]-box[2])/(2*w))**2 + ((b+d-box[1]-box[3])/(2*h))**2
                owners = {o for a in addresses for o in links(a,'paragraph_heading')}
                match = min(witnesses,key=lambda item: ((s,item[0]) not in owners,distance(item),item[0]))
                location['near'] = dict(node=match[0],bbox=match[1],scope='assigned heading' if (s,match[0]) in owners
                                        else 'same frame' if leaf=='page' else 'same leaf')
                # Compare exact, witnessed occurrences first; use distance only inside these evidence tiers.
                score = (*score, (s,match[0]) in owners, -distance(match))
            located[addr] = location
            choices.add((s,leaf))
            found.append((score,s,k,hits,addresses))
    found.sort(key=lambda r:(tuple(-v for v in r[0]),r[1],r[2]))
    rows=[]
    for _,s,k,hits,addresses in found[offset:offset+limit]:
        n=node((s,k));p=pages[s];t,m=hits[0];txt=n['text'];start=max(0,m.start()-54);end=min(len(txt),m.end()+70)
        headings=sorted({owner for a in addresses for owner in links(a,'paragraph_heading')})
        images=image_edges(addresses)
        context={}
        if prefer_images:
            owners=set(headings)|{(s,k)}|{o for a in addresses for o in links(a,'paragraph_entry')}
            for owner in sorted(owners):
                for target,rel in entry_images[owner]:
                    if target not in context and node(target).get('bbox'):
                        context[target]=dict(scan=target[0],id=target[1],bbox=node(target)['bbox'],
                            original=pages[target[0]]['original'],source=pages[target[0]].get('source'),
                            relation=rel,owner=list(owner))
        counts=dict(entry_image_count=len(context)) if prefer_images else {}
        counts['location'] = located[s,k]
        if brief:
            rows.append(dict(**counts,scan=s, id=k, excerpt=txt[start:end], bbox=n.get('bbox'),
                             headings=[node(owner).get('text', '') for owner in headings],
                             linked_images=len({(im['scan'], im['id']) for link in images if link['status']=='linked'
                                                for group in link['alternatives'] for im in group['images']}),
                             open_image_links=sum(link['status']=='open' for link in images),
                             proposed_images=sum(link['status']=='proposed' for link in images)))
            continue
        rows.append(dict(**counts,**({'entry_image_examples':list(context.values())[:3]} if prefer_images else {}),
                         scan=s,id=k,kind=n['kind'],role=n.get('role'),source=p.get('source'),original=p['original'],dimensions=p['dimensions'],
                         bbox=n.get('bbox'),spellings=[form for form,_ in hits],match=[m.start(),m.end()],
                         excerpt=txt[start:end],excerpt_start=start,
                         headings=[dict(scan=h,id=key,text=node((h,key)).get('text','')) for h,key in headings],
                         image_links=images))
    frames = {str(row['scan']): dict(original=pages[row['scan']]['original'], source=pages[row['scan']].get('source'))
              for row in rows} if brief else {}
    return dict(**({'frames':frames} if brief else {}),edition=graph.get('edition'),matched_locations=len(choices),matched_nodes=len(found),matched_scans=len({r[1] for r in found}),rows=rows,
                next_offset=offset+limit if offset+limit<len(found) else None)
