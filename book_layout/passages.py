"""Predict complete sets of image owners for source-bound passages."""

import hashlib
import json
import re
from book_layout.panels import figure_source_frame
from collections import Counter, defaultdict
from math import log2
from statistics import mean


def figure_passage_key(row):
    return tuple(row['offsets']) if 'offsets' in row else (row['source_reading'],row['source_region'])


def register_line(row):
    """Prefer the optical witness, then a retained transcription at the registered coordinates."""
    if 'bbox_xyxy_original_px' in row or 'text_ocr_verbatim' in row:
        value=row.get('text_ocr_verbatim')
        if not (value or '').strip() and row.get('japanese_reading_status')=='source_pixels_reviewed':
            value=row.get('text_source_reading')
        return value,row.get('bbox_xyxy_original_px')
    return next((row[k] for k in ('ocr_witness_text','text','literal_text')
                 if isinstance(row.get(k),str) and row[k].strip()),None),row.get('bbox_px')


def include_registered_regions(regions,dimensions,reading,original,spans,archive,text):
    """Account for each source region while preserving the selected OCR and its offsets."""
    from math import isfinite
    from book_layout.runtime import box_iou
    if len(dimensions)!=2 or any(type(d) is not int or d<=0 for d in dimensions):
        raise ValueError('Invalid original dimensions on the region register')
    located=defaultdict(list)
    for span in [*spans,*archive]:
        if span['rect']:
            literal=span['literal'] if 'literal' in span else text[slice(*span['offsets'])]
            located[''.join(literal.split())].append(span)
    seq=max((int(s['id'][1:]) for s in archive if re.fullmatch(r'A\d+',s['id'])),default=0)
    mapped={};holds=[];graphics={};seen=set();used={};transcriptions={}
    for i,row in enumerate(regions):
        rid=row.get('region_id')
        literal,box=register_line(row)
        if not rid or rid in seen:
            holds.append([i,rid,'missing or repeated region identifier',box])
            continue
        seen.add(rid)
        if (not isinstance(box,(list,tuple)) or len(box)!=4 or any(type(v) not in (int,float) or not isfinite(v) for v in box)
                or not (0<=box[0]<box[2]<=dimensions[0] and 0<=box[1]<box[3]<=dimensions[1])):
            holds.append([i,rid,'invalid native bounds',box])
            continue
        if not isinstance(literal,str) or not literal.strip():
            if row.get('kind') in ('figure','illustration','photo','diagram','image','illustration_panel','image_crop',
                                   'ornament_rule','typographic_rule','graphic_watermark'):
                graphics[rid]=box
            else:
                holds.append([i,rid,'no optical text',box])
            continue
        if 'bbox_xyxy_original_px' in row and not (row.get('text_ocr_verbatim') or '').strip():
            transcriptions[rid]='text_source_reading'
        elif 'bbox_px' in row and not (row.get('ocr_witness_text') or '').strip():
            transcriptions[rid]='text' if row.get('text')==literal else 'literal_text'
        rect=[round(10000*v/d) for v,d in zip(box,dimensions*2)]
        if rect[0]>=rect[2] or rect[1]>=rect[3]:
            holds.append([i,rid,'degenerate at forecast resolution',box])
            continue
        word=''.join(literal.split())
        matches=[s for s in located[word] if box_iou(rect,s['rect'])>=.50
                 and (s['id'] not in used or used[s['id']]==box)]
        if len(matches)==1:
            mapped[rid]=matches[0]['id']
            used[matches[0]['id']]=box
            continue
        seq+=1
        span=dict(id=f'A{seq}',source_region=rid,source_reading=reading,original=original,
                  rect=rect,native_box=box,literal=literal)
        archive.append(span)
        located[word].append(span)
        mapped[rid]=span['id']
        used[span['id']]=box
    return dict(reading=reading,original=original,dimensions=dimensions,provided=len(regions),mapped=mapped,
                graphics=graphics,holds=holds,transcription_fields=transcriptions)


def figure_archived_region_indices(regions,size,spans,text):
    """Return distinct located historical OCR outside the current reading's positioned lines."""
    from book_layout.runtime import box_iou
    def covered(a,b):
        return (max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))/
                ((a[2]-a[0])*(a[3]-a[1])))
    located=[(s['rect'],''.join(text[slice(*s['offsets'])].split())) for s in spans if s['rect']]
    seen=set();additional=[]
    for i,row in enumerate(regions):
        word=''.join((row.get('text') or '').split())
        box=tuple(round(10000*v/d) for v,d in zip(row.get('bbox') or (),size*2))
        if not word or len(box)!=4 or not (0<=box[0]<box[2]<=10000 and 0<=box[1]<box[3]<=10000): continue
        if (box,word) in seen: continue
        seen.add((box,word))
        if not any(covered(box,b)>=.75 or box_iou(box,b)>=.55 or
                   (word in literal and covered(box,b)>=.70) or (word==literal and box_iou(box,b)>=.30)
                   for b,literal in located): additional.append(i)
    return additional


def recover_registered_readings(db,register,archive,frame):
    """Apply an earlier paired native reading only to the same unresolved original rectangle."""
    from book_layout.runtime import digest
    from ndl.compare_document_ocr import _figure_audit_receipt
    key=digest([register['original'],register['reading']])
    pending={r[1]:r for r in register['holds'] if r[2]=='no optical text'}
    if not pending:return
    observations=defaultdict(list)
    for pin, in db.execute("""SELECT run_sha FROM dictionary_shadow.figure_scan_index_v1
            WHERE source=%s AND starts_with(stage,'paired native region readings v1 ') ORDER BY run_sha""",(key,)):
        doc=_figure_audit_receipt(db,pin)
        meta=doc['meta']
        if (doc['source'],meta.get('frame'),meta.get('reading'),meta.get('original'),meta.get('dimensions'))!=(
                key,frame,register['reading'],register['original'],register['dimensions']):continue
        for r in doc['pages']:
            hold=pending.get(r['id'])
            if hold and r['bbox']==hold[3]:observations[r['id']].append((pin,r))
    seq=max((int(s['id'][1:]) for s in archive),default=0)
    for rid,records in observations.items():
        decisions={(r['kind'],r['text']) for _,r in records}
        if len(decisions)!=1 or next(iter(decisions))[0]=='uncertain':continue
        pin,r=records[0]
        register.setdefault('paired_readings',{})[rid]=[p for p,_ in records]
        register['holds'].remove(pending[rid])
        if r['kind']=='no text':
            register.setdefault('reviewed_nontext',{})[rid]=r['bbox']
            continue
        seq+=1;s=dict(id=f'A{seq}',rect=[round(10000*v/d) for v,d in zip(r['bbox'],register['dimensions']*2)],
                      source_reading=pin,source_region=rid,native_box=r['bbox'],literal=r['text'],original=register['original'])
        archive.append(s);register['mapped'][rid]=s['id']


def figure_endpoint_caption(box,word,spans,text,size):
    """Find the full caption when a historical OCR box contains only its terminal scan rows."""
    word=''.join(word.split())
    if len(word)<3 or min((box[i+2]-box[i])*size[i]/10000 for i in (0,1))>6.5: return None
    matches=[]
    for span in spans:
        other=span['rect'];literal=''.join(text[slice(*span['offsets'])].split())
        if not other or len(word)!=len(literal) or sum(a!=b for a,b in zip(word,literal))>int(len(word)>=4): continue
        along=int(other[3]-other[1]>=other[2]-other[0]);cross=1-along
        overlap=min(other[cross+2],box[cross+2])-max(other[cross],box[cross])
        if overlap>=.72*min(other[cross+2]-other[cross],box[cross+2]-box[cross]) and min(
                abs(other[along+2]-box[along]),abs(box[along+2]-other[along]))<=140: matches.append(span)
    return matches[0] if len(matches)==1 else None


def figure_original_ocr_regions(db,reading,source):
    """Reopen a retained OCR artifact bound to the same physical original."""
    from db.library_store import _artifact_bytes
    selected=db.execute('SELECT purpose, output FROM library.results WHERE id=%s',(reading,)).fetchone()
    if not selected:
        from ndl.compare_document_ocr import _figure_audit_receipt
        from book_layout.sources import _composition_payload
        from book_layout.runtime import digest
        stored=db.execute('SELECT codec,body FROM ndl.documents WHERE sha256=%s',(reading,)).fetchone()
        if stored:
            rows=_composition_payload(*stored,reading,source)['payload'].get('regions',[])
        else:
            english=db.execute('SELECT page_json::jsonb FROM catalogue.english_reference_pages WHERE sha256=%s',(source,)).fetchone()
            rows=(english[0].get('regions',[]) if english and english[0]['source_image_sha256']==source
                  and digest(english[0])==reading else None)
        if rows is not None:
            return [dict(id=r['region_id'],text=word,bbox=box) for r in rows if r.get('region_id')
                    for word,box in [register_line(r)] if word and box]
        doc=_figure_audit_receipt(db,reading)
        if doc['stage'].startswith('paired native region readings v1 ') and doc['meta']['original']==source:
            return [r for r in doc['pages'] if r['kind']=='text']
        if doc['stage']!='work uncovered printed fields v1' or doc['meta']['source']!=source:
            raise ValueError('Local OCR belongs to a different source or method')
        return doc['pages']
    purpose,meta=selected
    if purpose=='ndl-book-optical-page':
        if meta.get('source_sha256')!=source:
            raise ValueError('Native optical reading belongs to a different original')
        # Keep the disputed positions in the pinned working transcription. Both
        # literal reader outputs and their original pixel hash remain in this row.
        return [dict(id=line['id'],bbox=line['box'],text=agreement['working'])
                for line in meta['lines'] if (agreement:=line.get('agreement')) and agreement.get('supported',0)>0
                and line.get('pixels') and agreement.get('working','').strip()]
    raw=b''.join(_artifact_bytes(p) for p, in db.execute('SELECT payload FROM library.result_rows WHERE result_id=%s ORDER BY ordinal',
                  (meta.get('payload_result_id') or reading,)))
    if hashlib.sha256(raw).hexdigest()!=meta['file_sha256']: raise ValueError('Archived OCR bytes differ')
    doc=json.loads(raw)
    if doc['source_sha256']!=source: raise ValueError('Archived OCR belongs to a different original')
    return doc['raw_ocr_regions']


def figure_quotation_partitions(spans,text,regions,size,reading,original):
    """Partition a positioned printed column only when all quote boxes have unique exact source witnesses."""
    quotes=re.compile(r'「[^「」『』\n]+」|『[^「」『』\n]+』')
    archived=defaultdict(set)
    for region in regions:
        if quotes.fullmatch(region['text']) and len(region.get('bbox') or ())==4:
            rect=tuple(round(v*10000/d) for v,d in zip(region['bbox'],size*2))
            archived[region['text']].add((region['id'],rect))
    result=[];partitions=[];next_id=len(spans)
    def part(start,end,rect,**extra):
        nonlocal next_id
        next_id+=1
        return dict(id=f'S{next_id}',offsets=[start,end],rect=rect,**extra)
    for span in spans:
        start,end=span['offsets']; literal=text[start:end];matches=list(quotes.finditer(literal));box=span['rect']
        if (not box or len(matches)<2 or box[3]-box[1]<2*(box[2]-box[0])
                or sum(mark in '「」『』' for mark in literal)!=2*len(matches)):
            result.append(span);continue
        x,y,r,b=box; chosen=[]
        for match in matches:
            options=[(region,rect) for region,rect in archived[match.group()] for a,c,d,e in [rect]
                     if 0<=a<d<=10000 and 0<=c<e<=10000 and e-c>=d-a and y-55<=c<e<=b+55
                     and abs(a+d-x-r)<=min(r-x,d-a) and min(d,r)-max(a,x)>=.8*min(r-x,d-a)]
            if len(options)!=1 or chosen and options[0][1][1]<chosen[-1][1][3]:break
            chosen.append(options[0])
        if len(chosen)!=len(matches) or len({region for region,_ in chosen})!=len(chosen):
            result.append(span);continue
        cursor=start;items=[]
        for match,(region,rect) in zip(matches,chosen,strict=True):
            a,z=start+match.start(),start+match.end()
            if text[cursor:a].strip():items.append(part(cursor,a,None))
            items.append(part(a,z,list(rect),printed_quote=dict(source_reading=reading,source_region=region,original=original)))
            cursor=z
        if text[cursor:end].strip():items.append(part(cursor,end,None))
        partitions.append(dict(parent=dict(span,literal=text[start:end]),parts=[s['id'] for s in items]))
        result.extend(items)
    return result,partitions


def figure_archived_passages(db,target,text_sha,spans,text,*,endpoints=False,quote_partitions=None,archive_scope=None):
    """Reopen independent OCR by original image and cited region, keeping its own coordinate system."""
    (reading,_,size,selected,ordinals),_=figure_source_frame(db,target,'archived_passages','work archived OCR source batch v1')
    if selected!=text_sha and (selected is not None or ordinals):
        raise ValueError('Archived passage comparison cites another selected text')
    regions=figure_original_ocr_regions(db,reading,target['source'])
    if selected is None and not ordinals:
        if archive_scope is not None:
            archive_scope.update(status='comparison unavailable',batch=target['archived_passages'],
                                 archived_reading=reading,selected_text_sha256=text_sha)
        return []
    if ordinals!=figure_archived_region_indices(regions,size,spans,text):
        raise ValueError('Saved additional regions differ from current OCR geometry')
    passages=[]
    for i in ordinals:
        row=regions[i]
        box=[round(10000*v/d) for v,d in zip(row['bbox'],size*2)]
        record=dict(id=f'A{i+1}',rect=box,literal=row['text'].strip(),source_reading=reading,
                    source_region=row['id'],original=target['source'])
        match=figure_endpoint_caption(box,record['literal'],spans,text,size) if endpoints else None
        if match is None: passages.append(record)
        else: match.setdefault('endpoint_readings',[]).append(record)
    if len(set(map(figure_passage_key,passages)))!=len(passages): raise ValueError('Duplicated archived source citations')
    if quote_partitions is not None:
        separated,records=figure_quotation_partitions(spans,text,regions,size,reading,target['source'])
        spans[:]=separated
        quote_partitions.extend(records)
    return passages


def located_folio_passages(db,target,work,spans,text):
    """Supply observed outer folios using their original frame and immutable reading ordinal."""
    from ndl.compare_document_ocr import _figure_audit_receipt
    key,ordinals=target['located_folios']
    doc=_figure_audit_receipt(db,key)
    if doc['stage']!='work located omitted folio witnesses v1' or doc['meta']['work']!=work:
        raise ValueError('Folio register belongs to a different edition')
    added=[]
    for i in ordinals:
        r=doc['pages'][i];box=r['rect'];literal=r['literal']
        if (r['source'],r['frame'],r['layout'],r['page'])!=(target['source'],target['frame'],target['layout'],target['address']%10000):
            raise ValueError('Folio witness belongs to a different physical page')
        if not (0<=box[0]<box[2]<=10000 and 0<=box[1]<box[3]<=10000 and r['kind']=='printed folio'
                and not r['proposed_owners'] and r['side'] in ('left','right')):
            raise ValueError('Invalid located folio')
        for span in [*spans,*added]:
            rect=span.get('rect')
            if not rect:continue
            content=span['literal'] if 'literal' in span else text[slice(*span['offsets'])]
            if (content.strip().replace('○','〇')==literal.replace('○','〇') and
                    2*box[0]<=rect[0]+rect[2]<=2*box[2] and 2*box[1]<=rect[1]+rect[3]<=2*box[3]):break
        else:
            added.append(dict(id=f'AF{i+1}',rect=box,literal=literal,source_reading=key,source_region=i,
                              original=r['source'],printed_folio=r['side']))
    return added


def figure_quotation_headings(db,target,spans,partitions,archive,text_sha,text):
    """Attach a source-local plaque location to its exact unlocated prefix, keeping alternate texts."""
    from book_layout.runtime import box_iou
    found,registered=figure_source_frame(db,target,'quotation_headings','work printed quotation heading source batch v1')
    by_id={s['id']:s for s in spans}
    prefixes={tuple(s['offsets']):s for p in partitions for s in [by_id[p['parts'][0]]]
              if s['rect'] is None and s['offsets'][0]==p['parent']['offsets'][0]}
    for i in registered:
        witness=found[i];offsets,rect=witness['offsets'],witness['rect'];alternate=witness['archive'] or {}
        span=prefixes.get(tuple(offsets))
        if (span is None or span['rect'] is not None or witness['text_sha256']!=text_sha
                or witness['selected_literal']!=text[slice(*offsets)]
                or witness['status']!=('archive and template location' if alternate else 'unverified template location')
                or alternate and (alternate['original'],alternate['rect'])!=(target['source'],rect)
                or not 0<=rect[0]<rect[2]<=10000 or not 0<=rect[1]<rect[3]<=10000):
            raise ValueError('Printed heading location does not match this frozen quotation prefix')
        if any(box_iou(rect,a['rect'])>=.70 or all(a[k]==alternate.get(k) for k in ('source_reading','source_region'))
               for a in archive): continue
        span.update(rect=rect,printed_heading={k:witness[k] for k in ('template_alternative','archive','status')}
                    | dict(location_receipt=target['quotation_headings']))


def figure_inscription_passages(spans,panels,plates,entries=None,*,separate=False):
    """Nominate positioned words inside a photograph when its surrounding layout box agrees."""
    def area(b): return (b[2]-b[0])*(b[3]-b[1])
    def coverage(outer,inner):
        return (max(0,min(inner[2],outer[2])-max(inner[0],outer[0]))*
                max(0,min(inner[3],outer[3])-max(inner[1],outer[1]))/area(inner))
    result={}
    for s in spans:
        if not s['rect'] or s.get('printed_quote') or s.get('printed_heading'): continue
        matches=[p for p in plates if coverage(p,s['rect'])>.90]
        if len(matches)!=1: continue
        plate=matches[0]
        owners=[b for b in panels.values() if coverage(b,plate)>=.94 and .8<=area(b)/area(plate)<=2.7]
        if owners:
            photos=figure_entry_panel_owners(owners)
            key=figure_passage_key(s)
            candidates=(entries or {}).get(key,[])
            if separate and len(photos)==1 and coverage(photos[0],s['rect'])>.90:
                left,_,right,_=s['rect']
                candidates=[b for b in candidates if b[0]<right and left<b[2]]
            result[key]=sorted(map(list,{tuple(b) for b in [*candidates,*photos]}))
    return result


def isolated_print_quotations(spans,panels,text):
    """Read a complete inscription quotation printed beside a single, separate illustration."""
    owners={}
    for span in spans:
        box=span.get('rect')
        if not box or 'offsets' not in span or not re.fullmatch(
                r'[^「」]{0,3}「[^「」]{4,28}」',text[slice(*span['offsets'])].strip()):
            continue
        left,top=box[:2]
        hits=[p for p in panels.values() if 0<=left-p[2]<=220 and abs(top-p[1])<=380 and p[3]-p[1]>2*(p[2]-p[0])]
        if len(hits)!=1:continue
        x,y,r,b=hits[0]
        if any(p!=hits[0] and min(abs(p[0]-r),abs(x-p[2]))<=160 and min(p[3],b)-max(p[1],y)>.65*(b-y)
               for p in panels.values()):continue
        owners[figure_passage_key(span)]=hits
    return owners


def numbered_figure_captions(images, regions, order, size):
    """Trace a numbered printed legend through consecutive caption lines in its column."""
    width,height=size
    figures=[im for im in images if im.get('bbox') and not im.get('panel_parent')]
    by_id={r['region_id']:r for r in regions};marks=defaultdict(list)
    for r in regions:
        text=str(r.get('text') or r.get('ocr_witness_text') or '').strip()
        if r.get('kind') not in ('image_marker','figure_marker') or not re.fullmatch(r'[0-9]{1,4}',text):
            continue
        b=r.get('bbox_px')
        if not b:continue
        numbered=[im for im in figures if str(im.get('printed_number'))==text]
        # A single printed number can name a whole group of plates.
        if len(numbered)>1:continue
        near=[im['id'] for im in numbered or figures if
              (im.get('printed_number') is None or str(im['printed_number'])==text) and
              (-width*.035<=b[2]-im['bbox'][0]<=width*.018 or
               numbered and im['bbox'][0]<=b[0]<b[2]<=im['bbox'][2]) and
              abs((b[1]+b[3])/2-im['bbox'][3])<=height*.028]
        if len(near)==1:marks[int(text)].append((near[0],r['region_id']))
    result=[];current=prev=None
    for rid in order:
        r=by_id.get(rid,{})
        if r.get('kind') not in ('image_caption','figure_caption','printed_caption','caption') or not r.get('bbox_px'):
            current=prev=None;continue
        b=r['bbox_px'];text=r.get('text') or r.get('ocr_witness_text') or ''
        if prev and (abs(b[0]-prev[0])>width*.035 or b[1]<prev[1] or b[1]-prev[3]>2*max(1,prev[3]-prev[1])):
            current=None
        prev=b;start=0
        for m in re.finditer(r'(?<!\S)([0-9][0-9oO]{0,3})\.(?=\s|[A-Z]|$)',text):
            if current and text[start:m.start()].strip():current['spans'].append([rid,start,m.start()])
            num=int(m[1].lower().replace('o','0'));owners=marks.get(num,[])
            current=None
            if len(owners)==1:
                current=dict(number=num,image_id=owners[0][0],marker_region=owners[0][1],printed_token=m[1],spans=[])
                result.append(current)
            start=m.start()
        if current and text[start:].strip():current['spans'].append([rid,start,len(text)])
    return result


def numbered_legend_forecast(page,register,panels,spans,text,baseline):
    """Bind printed legend fragments to a unique forecast view on the same physical page."""
    from kanji_readers.layout.reference_illustrated import english_reference_figures
    from book_layout.runtime import box_iou
    from .sources import _unique_page_offsets
    dims=register['dimensions'];regions=page.get('regions',[])
    by_id={r['region_id']:r for r in regions}
    pictures=[]
    for f in english_reference_figures(page):
        boxes=[by_id[k].get('bbox_px') for k in f.get('region_ids',[]) if k in by_id and by_id[k].get('kind')=='illustration']
        pictures.append(dict(id=f['figure_id'],bbox=f.get('source_rect_px') or (boxes[0] if len(boxes)==1 else None),
                             printed_number=f.get('printed_number')))
    claims=numbered_figure_captions(pictures,regions,page.get('reading_order_reference',page.get('reading_order',[])),dims)
    matches={};chosen=defaultdict(set)
    for picture in pictures:
        if not picture['bbox']:continue
        rect=[10000*v/d for v,d in zip(picture['bbox'],dims*2)]
        scores=sorted(((box_iou(rect,v),k) for k,v in panels.items()),reverse=True)
        if scores and scores[0][0]>=.72 and (len(scores)==1 or scores[0][0]-scores[1][0]>=.10):
            matches[picture['id']]=scores[0][1];chosen[scores[0][1]].add(picture['id'])
    updates=defaultdict(set);rows={figure_passage_key(row):row for row in baseline}
    catalog={s['id']:s for s in spans}
    for c in claims:
        owner=matches.get(c['image_id']);c['panel']=owner if len(chosen.get(owner,()))==1 else None
        c['selected_offsets']=[]
        for rid,a,b in c['spans']:
            literal=by_id[rid].get('text') or by_id[rid].get('ocr_witness_text') or ''
            offset=_unique_page_offsets(text,literal)
            c['selected_offsets'].append([offset[0]+a,offset[0]+b] if offset else None)
            s=catalog.get(register['mapped'].get(rid))
            observed=s.get('literal',text[slice(*s['offsets'])] if 'offsets' in s else '') if s else ''
            if c['panel'] and s and observed.split()==literal.split() and not (literal[:a]+literal[b:]).strip():
                updates[figure_passage_key(s)].add(c['panel'])
    for key,owners in updates.items():
        if len(owners)==1:
            ref=dict(offsets=list(key)) if isinstance(key[0],int) else dict(source_reading=key[0],source_region=key[1])
            rows[key]=dict(**ref,owners=[panels[next(iter(owners))]])
    return claims,list(rows.values())


def measured_plate_entries(spans,panels,text):
    """Associate a named measurement column with the printed views before the next entry."""
    rows=[(s,text[slice(*s['offsets'])].strip(),sum(s['rect'][::2])/2) for s in spans if 'offsets' in s and s.get('rect')]
    heads=[(s,v,x) for s,v,x in rows if re.match(r'^[【〔][^】〕]{1,20}[】〕]',v) and s['rect'][1]<4000]
    specs=[(s,x) for s,v,x in rows if re.search(r'(?:[刃刄刀身]長|長[サさ])[^。]{0,20}[尺寸分厘]',v)]
    boundaries=[x for _,_,x in heads]+[x for _,v,x in rows if v.startswith('◆')]
    owners={}
    for head,_,x in heads:
        next_entry=max((u for u in boundaries if u<x-30 and (u>=5000)==(x>=5000)),default=5000 if x>=5000 else 0)
        measurements=[s for s,u in specs if next_entry<u<=x+30 and x-u<=380
                      and abs(s['rect'][1]-head['rect'][1])<=420]
        if len(measurements)!=1:continue
        views=sorted(b for b in panels.values() if next_entry<(b[0]+b[2])/2<x and b[3]-b[1]>1.3*(b[2]-b[0]))
        if views:
            for s in (head,*measurements):owners[figure_passage_key(s)]=views
    return owners


def figure_entry_passages(spans, panels, text):
    """Test ownership within right-to-left entries marked by a printed diamond."""
    def literal(s): return s['literal'] if 'source_reading' in s else text[slice(*s['offsets'])]
    headings=[s['rect'] for s in spans if s['rect'] and literal(s).lstrip().startswith('◇')]
    if len(headings)<2: return {}
    def entry(box):
        x=(box[0]+box[2])/2
        return min((h[2] for h in headings if (h[2]>=5000)==(x>=5000) and x<=h[2]+60),default=None)
    plates=[b for b in panels.values() if b[3]-b[1]>2000]
    result={}
    for s in spans:
        b=s['rect']
        if not b or (marker:=entry(b)) is None or literal(s).lstrip().startswith('【'): continue
        candidates=[p for p in plates if entry(p)==marker and b[2]>=p[0]-100 and
                    not any(q[0]>=p[2]-80 and q[2]<=b[0]+80 for q in plates if q!=p)]
        outer=[p for p in candidates if not any(q[0]<=p[0] and q[1]<=p[1] and p[2]<=q[2] and p[3]<=q[3]
                                                 for q in candidates if q!=p)]
        if outer: result[figure_passage_key(s)]=outer
    return result


def figure_lower_captions(spans,text,panels,plates):
    """Place a short caption under a picture, including a caption merged into a detector box."""
    from statistics import median
    ends=[p[3] for p in plates if 6200<=p[3]<=8100 and p[3]-p[1]>=2350]
    photos=[p for p in panels.values() if p[3]-p[1]>=2350]
    result={}
    for s in spans:
        b=s['rect'];word=(s['literal'] if 'source_reading' in s else text[slice(*s['offsets'])]).strip()
        if (not b or not 1<=len(word)<=18 or b[1]<6150 or b[3]-b[1]>850 or
                re.fullmatch(r'[〇一二三四五六七八九十百0-9０-９]+',word)): continue
        x=(b[0]+b[2])/2
        owners=[p for p in photos if p[0]-25<=x<=p[2]+25 and -35<=b[1]-p[3]<=320]
        if not owners and len(ends)>=2 and -35<=b[1]-median(ends)<=320:
            owners=[p for p in photos if 300<=p[2]-p[0]<=1800 and p[1]+2000<=b[1]<=p[3] and
                    b[3]<=p[3]+150 and abs(x-(p[0]+p[2])/2)<=(p[2]-p[0])*.25]
        if owners: result[figure_passage_key(s)]=owners
    return result


def figure_entry_feedback(focus, observation, text):
    """Compare entry membership on agreed dispositions, leaving exact co-ownership for fresh checks."""
    cases=observation.get('votes',{})
    target=next((k for k,v in focus['panels'].items() if v==focus['target']['rect']),None)
    labels=[]
    for role in ('sol','terra'):
        vote=((cases.get(role,{}).get('result') or {}).get(target) or {}).get('associations',{})
        labels.append({r['id']:r['disposition'] for r in vote.get('passages',[])})
    entry=figure_entry_passages(focus['spans'],focus['panels'],text)
    old={tuple(r['offsets']) for r in focus['predicted_links']}
    gains=losses=added_links=0
    for s in focus['spans'] if entry else ():
        outcome=labels[0].get(s['id'])
        if outcome!=labels[1].get(s['id']) or outcome not in ('related','unrelated','other owner'): continue
        key=tuple(s['offsets'])
        was=key in old
        would=focus['target']['rect'] in entry.get(key,())
        if was!=would:
            if would==(outcome=='related'):
                gains+=1
                added_links+=int(would)
            else: losses+=1
    return gains,losses,added_links


def figure_entry_panel_owners(owners):
    """Compare an entry's distinct plates with broad composite detector boxes."""
    def envelops(parent,child):
        x,y,r,b=parent
        a,c,d,e=child
        return x<=a and y<=c and d<=r and e<=b and (r-x)*(b-y)>=3*(d-a)*(e-c)
    return [p for p in owners if not any(envelops(p,q) for q in owners)]


def figure_entry_panel_witnesses(db, manifest, work, heldout):
    """Only select this challenger from two localized, independently judged pages of this work."""
    from ndl.compare_document_ocr import _figure_audit_receipt
    gains={}
    for key,m in db.execute("""SELECT i.run_sha,r.result->'meta' FROM dictionary_shadow.figure_scan_index_v1 i
            JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) WHERE i.pilot=%s AND i.stage='work figure provisional ownership witness v1'
            AND r.result#>>'{meta,work}'=%s ORDER BY i.run_sha""",(manifest,work)):
        f=_figure_audit_receipt(db,m['focus_epoch'])['meta']
        if f['frame'] in heldout or (m['manifest'],f['work'],f['text_sha256'])!=(manifest,work,m['source_text_sha256']): continue
        votes=m['votes']
        if set(votes)!={'sol','terra'} or len({v['session'] for v in votes.values()})!=2: continue
        old,observed=m['forecast'],m['observed']
        if not (old['offsets']==observed['offsets']==m['span']['offsets'] and old in f['predicted_links']): continue
        if any(not v['settled'] or not v['blind_glyph_receipt'] or v['role_observation']['id']!=m['span']['id'] or
               v['role_observation']['disposition']!='related' or
               sorted(f['panels'][o] for o in v['role_observation']['owners'])!=observed['owners'] for v in votes.values()): continue
        revised=figure_entry_panel_owners(old['owners'])
        if revised!=old['owners']:
            if revised!=observed['owners']: return []
            gains[f['frame']]=key
    return sorted(gains.values()) if len(gains)>=2 else []


def figure_passage_guesses(spans, panels, target, registered, *, entry=None, bounded=False):
    """Forecast exact span-to-panel sets. Compare alternatives on the same evidence."""
    guesses={k:[] for k in ('registered','column','shared caption','side caption')}
    if entry is not None: guesses['headed columns']=[]
    if bounded: guesses['bounded entry panels']=[]
    for span in spans:
        box=span['rect']
        if not box or span.get('printed_heading') or span.get('printed_folio'):
            continue
        x,y,r,b=box
        by_distance=[]
        beside=[]
        for owner in panels.values():
            left,top,right,bottom=owner
            overlap=max(0,min(r,right)-max(x,left))/max(1,min(r-x,right-left))
            distance=max(0,y-bottom,top-b)
            if overlap>=0.35 and distance<=1600:
                by_distance.append((distance+(1-overlap)*500,owner))
            lateral=max(0,x-right,left-r)
            vertical=max(0,min(b,bottom)-max(y,top))/max(1,min(b-y,bottom-top))
            if vertical>=0.5 and lateral<=1000:
                beside.append((lateral+(1-vertical)*500,owner))
        ranked=sorted(by_distance)
        nearest=[ranked[0][1]] if ranked else []
        shared=[owner for score,owner in ranked if score<=ranked[0][0]+110] if ranked else []
        side=min(beside)[1] if beside else None
        votes=(registered.get(figure_passage_key(span),[]),nearest,shared,[side] if side else nearest)
        if entry is not None:
            members=(entry or registered).get(figure_passage_key(span),[])
            votes+=(members,)
            if bounded: votes+=(figure_entry_panel_owners(members),)
        for key,owners in zip(guesses,votes):
            if owners and (target is None or target in owners):
                ref=('source_reading','source_region') if 'source_reading' in span else ('offsets',)
                guesses[key].append(dict(owners=sorted(owners),**{k:span[k] for k in ref}))
    return guesses


def _publisher_forecast_entries(publisher,spans,entries):
    """Use print roles and local placement to nominate a picture without copying an entire publisher entry."""
    role_by_region={region:(entry,role) for region,entry,role in publisher['archive_roles']}
    signatures=publisher['signature_list']
    links=dict(entries or {});context={}
    for span in spans:
        key=figure_passage_key(span)
        offsets=span.get('offsets');rect=span['rect']
        if offsets:
            a,b=offsets
            roles={(e,r) for (lo,hi),e,r in publisher['primary_roles'] if lo<=a<b<=hi}
            reading=next(iter(roles)) if len(roles)==1 else None
            if signatures and signatures['primary_offsets'][0]<=a<b<=signatures['primary_offsets'][1]:
                reading=signatures['entry'],'printed list of signature forms'
        else:
            reading=role_by_region.get(span['source_region']) if span['source_reading']==publisher['archive_reading'] else None
        if not reading:continue
        entry,role=reading
        matching=[p for p,e in zip(publisher['views'],publisher['view_entries'],strict=True) if entry is not None and e==entry]
        context[span['id']]=dict(entry=entry,role=role,candidate_views=matching)
        if role in ('outside entry','printed list of signature forms') or span.get('printed_heading'):
            links[key]=[]
        elif not rect:
            continue
        elif role=='writing in view':
            x,y,r,b=rect
            inside=[p for p in matching if p[0]-35<=x<r<=p[2]+35 and p[1]-35<=y<b<=p[3]+35]
            if len(inside)==1: links[key]=inside
        elif (entry and len(matching)==1 and role in ('heading','entry text','printed period or rank')
                and (sum(rect[::2])>=10000)==(sum(matching[0][::2])>=10000)):
            links[key]=matching
    return links,context


PARAGRAPH_RULE = 'paragraph picture references'


def direct_print_references(complete_spans, roles, text):
    direct=[]
    for s in complete_spans:
        context=roles.get(s['id'],{});rect=s.get('rect')
        if s.get('printed_folio') or not rect or context.get('role') in ('outside entry','heading','printed period or rank','printed list of signature forms'):continue
        literal=s['literal'] if 'literal' in s else text[slice(*s['offsets'])]
        owners=context.get('candidate_views',[])
        if context.get('role')=='writing in view':
            linked=[p for p in owners if p[0]-35<=rect[0]<rect[2]<=p[2]+35 and p[1]-35<=rect[1]<rect[3]<=p[3]+35]
        elif context.get('role')=='lower text':
            linked=[p for p in owners if 0<=rect[1]-p[3]<=400 and min(rect[2],p[2])-max(rect[0],p[0])>0]
        else:
            linked=owners if re.search(r'本刀|此刀|この刀|此の刀|上図|下図|右図|左図|押形の|押形に',literal) else []
        if linked:
            direct.append(dict(owners=sorted(linked),**{k:s[k] for k in ('offsets','source_reading','source_region') if k in s}))
    return direct


def edition_owner_updates(spans, panels, text, rules, baseline):
    prior = {figure_passage_key(s):s for s in baseline}
    for name, predict in (('measured plate entries', measured_plate_entries), ('isolated print quotations', isolated_print_quotations)):
        if name not in rules:
            continue
        updates = predict(spans, panels, text)
        for offsets, views in updates.items():
            if not set(map(tuple,views)) < set(map(tuple,prior.get(offsets,{}).get('owners',[]))):
                prior[offsets] = dict(offsets=list(offsets), owners=views)
        if updates:
            yield name, list(prior.values())


def paragraph_chains(spans, roles):
    """Adapt Fischer et al. §4.6.1 to vertical text. Stop at forks, roles, entries and leaf edges."""
    lines = defaultdict(list)
    for span in spans:
        box = span.get('rect')
        role = roles.get(span['id'], {})
        if (not box or box[3]-box[1] <= box[2]-box[0] or role.get('entry') is None
                or role.get('role') not in ('entry text', 'lower text')):
            continue
        # Place each OCR witness in its own graph. Two readings of one line are not two lines.
        key = (span.get('source_reading'), role['entry'], role['role'], box[0]+box[2] >= 10000)
        lines[key].append((span['id'], box))
    chains = []
    for group in lines.values():
        maximum_gap = mean(b[2]-b[0] for _, b in group) / 2
        children, parents = defaultdict(list), defaultdict(list)
        for right, a in group:
            for left, b in group:
                if (0 <= a[0]-b[2] <= maximum_gap and min(a[3],b[3]) > max(a[1],b[1])):
                    children[right].append(left)
                    parents[left].append(right)
        next_line = {right: left for right, (left, *others) in children.items()
                     if not others and len(parents[left]) == 1}
        for start in sorted(next_line.keys()-set(next_line.values())):
            chain = [start]
            while chain[-1] in next_line:
                chain.append(next_line[chain[-1]])
            chains.append(chain)
    return chains


def semantic_contrast(spans, panels, context, alternatives, selected, text):
    """Freeze paragraph continuation and competing picture owners before independent inspection."""
    roles = context.get('passage_roles', {})
    keys = {s['id']: figure_passage_key(s) for s in spans}
    names = {tuple(box): name for name, box in panels.items()}
    choices = {rule: {figure_passage_key(s): tuple(sorted(names[tuple(b)] for b in s['owners']))
                      for s in rows} for rule, rows in alternatives.items()}
    baseline = choices[selected]
    candidate = dict(baseline)
    chains = paragraph_chains(spans, roles)
    # A backwards extension attached biographies to a later picture caption in both volumes.
    # Follow a demonstrative about the pictured work forward, inside a single-view entry.
    continuation = {}
    for span in spans:
        sid = span['id']
        role = roles.get(sid, {})
        box = span.get('rect')
        views = role.get('candidate_views', ())
        if role.get('role') != 'entry text' or len(views)!=1 or not box:
            continue
        literal = span.get('literal') if 'source_reading' in span else text[slice(*span['offsets'])]
        if not re.search(r'本作[はの]|この[^。、]{1,12}の(?:丁子|刃文|刄文)|銘字[^。、]{1,18}に似', literal or ''):
            continue
        x,y,r,b = views[0]
        if (tuple(views[0]) in names and (box[0]+box[2]>=10000)==(x+r>=10000)
                and 0<=x-box[2]<=220 and abs(y-box[1])<=380 and b-y>2*(r-x)):
            continuation[sid]=(names[tuple(views[0])],)
            if not candidate.get(keys[sid]):
                candidate[keys[sid]]=continuation[sid]
    records = {s['id']:s for s in spans}
    for chain in chains:
        owners = ()
        for sid in chain:
            span = records[sid]
            owners = continuation.get(sid, owners)
            if owners:
                if not candidate.get(keys[sid]):
                    candidate[keys[sid]]=owners
                literal = span.get('literal') if 'source_reading' in span else text[slice(*span['offsets'])]
                if '。' in (literal or '') or candidate[keys[sid]]!=owners:
                    owners=()
    choices[PARAGRAPH_RULE] = candidate
    queries = []
    for span in spans:
        sid = span['id']
        if not span.get('rect') or sid not in roles:
            continue
        key = keys[sid]
        votes = {rule: model.get(key, ()) for rule, model in choices.items()}
        counts = Counter(votes.values())
        if len(counts) < 2:
            continue
        # Vote entropy (Argamon-Engelson and Dagan). These committee members are layout rules.
        entropy = -sum((n/len(votes))*log2(n/len(votes)) for n in counts.values())
        queries.append((entropy, sid, votes))
    question = None
    if queries:
        entropy, sid, votes = max(queries, key=lambda item: item[0])
        question = dict(passage=sid, votes=votes, entropy_bits=entropy)
    rows = [dict(owners=[panels[p] for p in candidate[keys[s['id']]]],
                 **{k:s[k] for k in ('offsets','source_reading','source_region') if k in s})
            for s in spans if candidate.get(keys[s['id']])]
    return rows, dict(baseline=selected,chains=chains,question=question)
