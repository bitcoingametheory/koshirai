"""Freeze a whole-page prediction, score its evidence and project a qualified revision."""

from book_layout.runtime import edition_id
import hashlib
import re
from book_layout.panels import (
    figure_folio_boxes, figure_panel_groups, figure_printed_folios, figure_publisher_frame,
    figure_source_frame,
)
from book_layout.passages import (
    _publisher_forecast_entries, figure_archived_passages, figure_entry_passages,
    figure_inscription_passages, figure_lower_captions, figure_passage_guesses, figure_passage_key,
    figure_quotation_headings, located_folio_passages,
)
from book_layout.text_layout import (
    FOLIO_MARGIN_RULE, FOLIO_MARGIN_STAGE, _selected_line_positions, figure_painted_pdf_lines, figure_text_layout, figure_mark_hypotheses,
)
from book_layout.passages import PARAGRAPH_RULE, direct_print_references, edition_owner_updates, include_registered_regions, semantic_contrast
from collections import defaultdict
from book_layout.runtime import digest


def retained_owner_forecast(focus, body, rules, base):
    """Replay the edition's owner rules on the exact picture and text regions of an earlier pass."""
    spans=[*focus['spans'],*focus.get('source_passages',[])]
    context=focus['publisher_context']
    panels=focus['panels']
    alternatives={k:rows+focus.get('source_alternatives',{}).get(k,[]) for k,rows in focus['alternatives'].items()
                  if k!=PARAGRAPH_RULE}
    alternatives['direct print references']=direct_print_references(spans,context['passage_roles'],body)
    selected=base if base!=PARAGRAPH_RULE else focus['rule']
    if selected not in alternatives:
        raise ValueError(f'Frozen geometry lacks the selected edition rule {selected!r}')
    for name,rows in edition_owner_updates(focus['spans'],panels,body,rules,alternatives[selected]):
        alternatives[name]=rows
        selected=name
    rows,contrast=semantic_contrast(spans,panels,context,alternatives,selected,body)
    names={tuple(box):key for key,box in panels.items()}
    def assignments(prediction):
        by_key={figure_passage_key(r):sorted(names[tuple(b)] for b in r['owners']) for r in prediction}
        return {s['id']:by_key.get(figure_passage_key(s),[]) for s in spans}
    return dict(before=assignments(rows if base==PARAGRAPH_RULE else alternatives[selected]),
                after=assignments(rows),**contrast)


def figure_layout_forecast(db, work, target, stage, rule, revision, calibration, *, all_panels=False, geometry=(), folio=None):
    from ndl.compare_document_ocr import _figure_audit_receipt
    layout=_figure_audit_receipt(db,target['layout'])
    physical,addresses,frame,size,detections,_=next(row for row in layout['pages'] if target['address'] in row[1])
    if (physical,frame,layout['source'])!=(target['physical_page'],target['frame'],target['source']):
        raise ValueError('Sample changed before forecast')
    page=target['address']%10000
    from book_layout.grammar import bound_publisher_grammar, calendar_picture_boxes, chronology_leaves, glossary_rows
    grammar=(bound_publisher_grammar(db,target,work['work'],page,frame,detections,layout['pilot'])
             if all_panels and target.get('publisher_grammar') else None)
    publisher=(figure_publisher_frame(db,target,work['work']) if all_panels and
               'publisher spread views' in geometry and target.get('publisher_layout') else None)
    groups=figure_panel_groups([d[2:6] for d in detections if d[0]==6],geometry,db=db,target=target)
    publisher_sources={}
    if publisher:
        from book_layout.runtime import box_iou
        groups={r:tuple(tuple(p) for p in publisher['views'] if box_iou(r,p)>=.30) for r in groups}
        boxes=sorted({tuple(p) for p in publisher['views']})
        publisher_sources={b:[i for i,d in enumerate(detections) if d[0]==6 and b in groups[tuple(d[2:6])]] for b in boxes}
    else:
        boxes=sorted(set().union(*groups.values()))
    print_frame=None;learned_panels=target.get('learned_panels') if all_panels else None
    if all_panels and not publisher and target.get('layout_family') and not (target.get('branch_panel_repair') or target.get('panel_repair')) and learned_panels is None:
        key,index=target['layout_family'];families=_figure_audit_receipt(db,key);family=families['pages'][index]
        if families['stage']!='work text geometry families v1' or families['meta']['work']!=work['work'] or not family['stable']:
            raise ValueError('Repeated page layout belongs to a different source or unstable family')
        from book_layout.runtime import box_iou
        learned_panels=[]
        for template in family['pictures']:
            matched=sorted((box_iou(template,b),b) for b in boxes)
            learned_panels.append(list(matched[-1][1]) if matched and matched[-1][0]>=.55 else template)
        # Strong page-local proposals may expose a genuine departure from the template.
        learned_panels.extend(list(b) for b in boxes if all(box_iou(b,p)<.25 for p in learned_panels))
        learned_panels=list(map(list,sorted(set(map(tuple,learned_panels)))))
    repair=target.get('branch_panel_repair',target.get('panel_repair'))
    if all_panels and learned_panels is None and repair:
        from book_layout.learning import repaired_print_panels
        from book_layout.print_geometry import CATALOGUE_RULES, figure_catalogue_prints
        if repair in CATALOGUE_RULES:
            print_frame=figure_catalogue_prints(db,target,layout,boxes,paper_edges=repair!='ruled catalogue faces',
                                               separate_faces=repair=='separate catalogue faces',
                                               ink_on_paper=repair if repair.startswith('plate ink') else False)
            learned_panels=print_frame['panels']
        elif repair=='paper boundaries' and boxes:
            from book_layout.print_geometry import figure_paper_boundaries
            learned_panels=figure_paper_boundaries(db,target,layout,boxes)
        else:learned_panels=repaired_print_panels(boxes,[d[2:6] for d in detections if d[0]==6],repair)
    if all_panels and target.get('paper_print_model'):
        from book_layout.print_geometry import calibrated_paper_prints
        learned_panels=calibrated_paper_prints(db,target,layout,boxes if learned_panels is None else learned_panels,work['work'])
    lineage={};learning_baseline=[]
    if learned_panels is not None:
        if (not isinstance(learned_panels,list) or any(not isinstance(p,(list,tuple)) or len(p)!=4
                or any(type(x) is not int for x in p) or not (0<=p[0]<p[2]<=10000 and 0<=p[1]<p[3]<=10000)
                for p in learned_panels) or len(set(map(tuple,learned_panels)))!=len(learned_panels)):
            raise ValueError('Learned panels must be distinct normalized picture rectangles')
        from book_layout.runtime import box_iou
        learning_baseline=boxes
        boxes=sorted(map(tuple,learned_panels))
        def inherited(a,b):
            x,y,r,t=a;u,v,w,z=b
            shared=max(0,min(r,w)-max(x,u))*max(0,min(t,z)-max(y,v))
            small=min((r-x)*(t-y),(w-u)*(z-v))
            return 5*shared>=4*small or box_iou(a,b)>=.25
        lineage={p:(p,) if p in learning_baseline else tuple(b for b in learning_baseline if inherited(b,p)) for p in boxes}
        groups={raw:tuple(p for p in boxes if raw==p or set(old).intersection(lineage[p])) for raw,old in groups.items()}
        publisher_sources={p:[i for i,d in enumerate(detections) if d[0]==6 and p in groups[tuple(d[2:6])]] for p in boxes}
        if publisher:
            old_entries=dict(zip(map(tuple,publisher['views']),publisher['view_entries'],strict=True))
            markers=publisher['markers']
            view_entries=[]
            for p in boxes:
                prior={old_entries[b] for b in lineage[p] if old_entries[b] is not None}
                spatial={sum(h[0]>=960*x/10000 for h in markers) for x in (p[0],p[2])}
                view_entries.append(next(iter(spatial)) if len(spatial)==1 and (not prior or spatial==prior) else None)
            publisher=dict(publisher,views=list(map(list,boxes)),view_entries=view_entries)
    edge_adjustment=target.get('print_edge_adjustment') if all_panels else None
    original_boxes={}
    corrected={}
    if all_panels and target.get('checked_print_edges') and edge_adjustment is None:
        key,ordinals=target['checked_print_edges']
        witnesses=_figure_audit_receipt(db,key)
        if witnesses['stage']!='work independent verification of per-picture source crops v1' or witnesses['meta']['work']!=work['work']:
            raise ValueError('Checked print edges belong to a different edition')
        for i in ordinals:
            row=witnesses['pages'][i]
            prior=_figure_audit_receipt(db,row['forecast'])['meta']['target']
            if (prior['source'],prior['layout'],row['frame'])!=(target['source'],target['layout'],frame):
                raise ValueError('Checked print edges belong to another original')
            if row['judge_after'] and not row['judge_before']:corrected[tuple(row['before'])]=tuple(row['proposed'])
    if edge_adjustment is not None or corrected:
        if edge_adjustment is not None and (not isinstance(edge_adjustment,(list,tuple)) or len(edge_adjustment)!=4
                or any(type(v) is not int or not -300<=v<=300 for v in edge_adjustment)):
            raise ValueError('Print edge adjustment needs four signed per-mille offsets up to 300')
        def adjust(box):
            if edge_adjustment is None:return corrected.get(box,box)
            x,y,r,b=box
            adjusted=tuple(max(0,min(10000,round(v+d*s/1000))) for v,d,s in
                           zip(box,edge_adjustment,(r-x,b-y,r-x,b-y),strict=True))
            if adjusted[0]>=adjusted[2] or adjusted[1]>=adjusted[3]:
                raise ValueError('Print edge adjustment collapsed a canonical picture')
            return adjusted
        moved={box:adjust(box) for box in boxes}
        original_boxes={new:old for old,new in moved.items()}
        if len(original_boxes)!=len(moved):raise ValueError('Print edge adjustment merged two canonical pictures')
        groups={raw:tuple(moved[v] for v in group) for raw,group in groups.items()}
        boxes=sorted(original_boxes)
        if publisher:
            publisher=dict(publisher,views=[list(moved[tuple(v)]) for v in publisher['views']])
        if publisher or learned_panels is not None:
            publisher_sources={moved[box]:ids for box,ids in publisher_sources.items()}
        if lineage:lineage={moved[box]:base for box,base in lineage.items()}
    panels={f'F{i}':list(box) for i,box in enumerate(boxes,1)}
    text,sha,reading=db.execute("SELECT dictionary_shadow.page_text_v1(id),encode(text_sha,'hex'),encode(reading,'hex') FROM dictionary_shadow.page_locator_v1 WHERE id=%s",(target['address'],)).fetchone()
    text=text or ''
    if sha and hashlib.sha256(text.encode()).hexdigest()!=sha:
        raise ValueError('Forecast OCR bytes differ from selected release')
    if publisher and reading!=publisher['primary_reading']:
        raise ValueError('Publisher forecast OCR differs from selected source reading')
    places=defaultdict(set)
    owners=defaultdict(set)
    registered=db.execute("""SELECT run_sha FROM dictionary_shadow.figure_scan_index_v1
        WHERE pilot=%s AND source=%s AND stage=%s""",(layout['pilot'],target['source'],stage+' text regions')).fetchone()
    if registered:
        positioned=_figure_audit_receipt(db,registered[0])
        if positioned['meta']['layout']!=target['layout']:
            raise ValueError('Text positions cite another layout')
        for row in positioned['pages']:
            if row[:2]!=[work['work'],page] or row[11]!=sha:
                continue
            bounds=tuple(row[4])
            places[bounds].add(tuple(row[5]))
            owners[bounds].update(tuple(detections[i][2:6]) for i in row[3] if detections[i][0]==6)
    # Preserve the whole selected page, including text with unknown coordinates.
    # Prefer registered contiguous offsets. Split uncovered material only at line ends.
    anchors=sorted(places)
    native=None
    leaf_sections=[]
    table_boxes={};table_candidates={}
    native_views={}
    whole=all_panels and target.get('whole_page')
    if whole and work['work'].startswith('book:NDL:'):
        from book_layout.sources import _ndl_compositions
        doc=next(_ndl_compositions(db,work['work'].split(':')[-1],{page}),None)
        if doc:
            _,pin,original,body=doc
            if original!=target['source']:
                raise ValueError('Native region register belongs to another original')
            native=(body.get('regions',[]),body['source']['dimensions'],pin)
            leaf_sections=chronology_leaves(native[0],body.get('table_layout'),original)
            if leaf_sections:
                protected=body.get('source_panel_candidates')
                if isinstance(protected,list) and all(r.get('source_sha256')==original and len(r.get('bbox') or [])==4 for r in protected):
                    table_boxes=calendar_picture_boxes(panels,leaf_sections,native[1],[r['bbox'] for r in protected])
                    panels={k:v for k,v in panels.items() if k not in table_boxes}
                else:table_candidates=calendar_picture_boxes(panels,leaf_sections,native[1])
            if panels:
                from book_layout.panels import native_subject_candidates
                native_views=native_subject_candidates(db,work['work'],page,original,panels,native[1])
    if work['work'].startswith('book:EnglishReference:'):
        source=db.execute("SELECT page_json::jsonb FROM catalogue.english_reference_pages WHERE sha256=%s AND leaf=%s",(target['source'],page-1)).fetchone()
        doc=source[0] if source else {}
        screen=_figure_audit_receipt(db,layout['meta']['source_screen'])
        sizes=[r[1:3] for r in screen['pages'] if len(r)>=3 and r[0]==physical and all(isinstance(v,int) and v>0 for v in r[1:3])]
        dims=sizes[0] if len(sizes)==1 and screen['meta'].get('original_sha',screen.get('source'))==target['source'] else None
        if dims and doc.get('source_image_sha256')==target['source'] and doc.get('dimensions_px',dims)==dims:
            if whole:
                native=(doc.get('regions',[]),dims,digest(doc))
            for reg in doc.get('regions',[]):
                literal=(reg.get('text') or reg.get('ocr_witness_text') or '').strip()
                box=reg.get('bbox_px')
                if not literal or not box:
                    continue
                hits=list(re.finditer(r'\s+'.join(map(re.escape,literal.split())),text))
                if len(hits)==1 and all(0<=v<=d for v,d in zip(box,dims*2)):
                    bounds=hits[0].span()
                    places[bounds].add(tuple(round(v*10000/d) for v,d in zip(box,dims*2)))
            anchors=sorted(places)
    # The selected optical reading has its own line boxes, including prose outside existing caption candidates.
    raw=db.execute("""SELECT rr.payload FROM dictionary_shadow.page_locator_v1 loc
        JOIN library.results doc ON doc.id=encode(loc.reading,'hex')
        JOIN library.result_rows rr ON rr.result_id=doc.id AND rr.ordinal=loc.original_page
        WHERE loc.id=%s AND loc.donor IS NULL AND loc.storage='R' AND loc.original_page=%s
        AND doc.output->>'kind'='raw_text_document' AND doc.output->>'source_sha256'=%s""",
        (target['address'],physical,target['source'])).fetchone()
    if raw:
        places.update(_selected_line_positions(raw[0],text,size))
        if target.get('native_pdf_text') and (raw[0].get('engine') or {}).get('name') in ('PyMuPDF','PyMuPDF-native'):
            lines=figure_painted_pdf_lines(db,target,layout)
            selected=[m for m in re.finditer(r'[^\n]+',text) if m[0].strip()]
            if [m[0].strip() for m in selected]==[value.strip() for value,_ in lines]:
                for m,(_,b) in zip(selected,lines):
                    if 0<=b[0]<b[2]<=10000 and 0<=b[1]<b[3]<=10000:places[m.span()].add(tuple(b))
        anchors=sorted(places,key=lambda bounds:(bounds[0],-bounds[1]))
    spans=[]
    def append(a,b,rect):
        if text[a:b].strip():
            spans.append(dict(id='S'+str(len(spans)+1),offsets=[a,b],rect=rect))
    cursor=0
    for a,b in [*anchors,(len(text),len(text))]:
        if a<cursor or not 0<=a<=b<=len(text):
            continue
        for line in re.finditer(r'[^\n]+',text[cursor:a]):
            append(cursor+line.start(),cursor+line.end(),None)
        if a<b:
            positions=places[(a,b)]
            append(a,b,list(next(iter(positions))) if len(positions)==1 else None)
        cursor=b
    if grammar and (model:=grammar.pop('term_definition_model',None)) and all_panels and grammar['section_validated']:
        fields=glossary_rows(model,page,frame,[s['rect'] for s in spans])
        if fields:
            grammar['term_definition_rows']=dict(status='candidate',receipt=target['publisher_row_grammar'],rows=fields)
    rect=target.get('original_rect',target.get('rect'))
    raw=tuple(rect) if rect is not None else None
    omitted=figure_folio_boxes(boxes,figure_printed_folios(spans,text),page,folio) if folio and not publisher else set()
    original=target
    tables=set(map(tuple,table_boxes.values()))
    available={p:tuple(v for v in parts if v not in omitted and v not in tables) for p,parts in groups.items()}
    control=None
    focal=not (all_panels and (target.get('whole_page') or publisher or learned_panels is not None or raw is None))
    if focal and not available[raw] and any(available.values()):
        control=list(min(groups[raw]))
        draw=digest([target['draw'],revision,'pictures after folio exclusion'])
        rank,raw=min((digest([draw,frame,p]),p) for p,v in available.items() if v)
        target=dict(target,draw=draw,rank=rank,rect=list(raw))
    if focal:
        chosen=min(available[raw] or groups[raw],key=lambda b:digest([target['draw'],frame,b]))
        if chosen!=raw:
            target=dict(target,rect=list(chosen),original_rect=list(raw))
    rule_panels={k:p for k,p in panels.items() if tuple(p) not in omitted}
    registered={k:[list(v) for v in sorted({available[o][0] for o in values if len(available[o])==1})] for k,values in owners.items()}
    bounded=rule=='bounded entry panels' or bool(publisher)
    archive=[];partitions=[];archive_scope={}
    if 'archived source OCR' in geometry and target.get('archived_passages'):
        archive=figure_archived_passages(db,target,sha,spans,text,endpoints='caption endpoints' in geometry,
                                         quote_partitions=partitions if 'separate printed quotations' in geometry else None,
                                         archive_scope=archive_scope)
    if target.get('small_print_rule'):
        from book_layout.print_geometry import figure_uncovered_print
        archive.extend(figure_uncovered_print(db,target,layout,size,[*spans,*archive],panels))
    if partitions and 'printed quotation heading' in geometry and target.get('quotation_headings'):
        figure_quotation_headings(db,target,spans,partitions,archive,sha,text)
    if target.get('located_folios'):
        archive.extend(located_folio_passages(db,target,work['work'],[*spans,*archive],text))
    register=include_registered_regions(*native,target['source'],spans,archive,text) if native else None
    if register and register['holds']:
        from book_layout.passages import recover_registered_readings
        recover_registered_readings(db,register,archive,frame)
        calibration=calibration or bool(register.get('paired_readings'))
    complete_spans=[*spans,*archive] if archive else spans
    entries=figure_entry_passages(complete_spans,rule_panels,text) if bounded or rule=='headed columns' else None
    if entries is not None and {'photographed inscription','lower plate captions'}.intersection(geometry):
        plates=figure_source_frame(db,target,'tonal_plates','work tonal plate source batch v1')[0] if target.get('tonal_plates') else []
        entries=dict(entries or registered)
        if 'photographed inscription' in geometry:
            entries.update(figure_inscription_passages(complete_spans,rule_panels,plates,entries,
                                                       separate='separate inscription panels' in geometry))
        if 'lower plate captions' in geometry: entries.update(figure_lower_captions(complete_spans,text,rule_panels,plates))
    publisher_context=None
    if publisher:
        entries,roles=_publisher_forecast_entries(publisher,complete_spans,entries)
        publisher_context={k:publisher[k] for k in ('base_batch','correction','previous_entry','signature_list')}
        view_entries=dict(zip(map(tuple,publisher['views']),publisher['view_entries'],strict=True))
        publisher_context.update(entry_markers_960x742=sorted(publisher['markers'],reverse=True),
                                 ruled_leaves_left_right=publisher['ruled_leaves'],passage_roles=roles,
                                 view_entries={k:view_entries[tuple(p)] for k,p in panels.items()},
                                 view_source_indices={k:publisher_sources[tuple(p)] for k,p in panels.items()})
    elif print_frame and any(print_frame['ruled']):
        from statistics import median
        anchors=[]
        for s in complete_spans:
            box=s['rect'];word=s['literal'] if 'literal' in s else text[slice(*s['offsets'])]
            if not box or not re.match(r'\s*[◇♢◊]',word):continue
            x=round((box[0]+box[2])*.048);y=round(box[1]*.0742+(box[2]-box[0])*.04);leaf=print_frame['ruled'][int(x>=480)]
            if leaf and leaf[0]<=x<=leaf[2] and leaf[1]+10<=y<=leaf[1]+.14*(leaf[3]-leaf[1]):anchors.append([x,y])
        markers=[]
        for side,leaf in enumerate(print_frame['ruled']):
            if not leaf:continue
            witnesses=[a for a in anchors if int(a[0]>=480)==side]
            top=median(a[1] for a in witnesses) if witnesses else leaf[1]+.084*(leaf[3]-leaf[1])
            printed=[a for a in print_frame['marks'] if int(a[0]>=480)==side and abs(a[1]-top)<=8]
            for a in sorted(printed+witnesses,key=lambda p:(p not in printed,abs(p[1]-top))):
                if abs(a[1]-top)<=8 and not any(abs(a[0]-b[0])<=5 for b in markers):markers.append(a)
        markers.sort(reverse=True)
        def entry_at(x):return sum(h[0]>=x*960/10000 for h in markers)
        positions={k:entry_at((p[0]+p[2])/2) for k,p in panels.items()}
        roles={}
        for s in complete_spans:
            rect=s['rect']
            if not rect:continue
            x,y,r,b=rect;mid=(x+r)/2;leaf=print_frame['ruled'][int(mid>=5000)]
            content=s['literal'] if 'literal' in s else text[slice(*s['offsets'])]
            entry=entry_at(mid);members=[p for k,p in panels.items() if positions[k]==entry]
            if not leaf or not leaf[0]<=mid*.096<=leaf[2]:role='outside entry'
            elif any(p[0]-35<=x<r<=p[2]+35 and p[1]-35<=y<b<=p[3]+35 for p in members):role='writing in view'
            elif re.match(r'\s*[◇♢◊]',content):role='heading'
            elif re.search(r'最上作|上々作|中上作|上作|中作',content):role='printed period or rank'
            elif y*.0742>=leaf[1]+.80*(leaf[3]-leaf[1]):role='lower text'
            else:role='entry text'
            roles[s['id']]=dict(entry=entry,role=role,candidate_views=members)
        publisher_context=dict(entry_markers_960x742=markers,ruled_leaves_left_right=list(map(bool,print_frame['ruled'])),
                               ruled_boxes_960x742=print_frame['ruled'],passage_roles=roles,view_entries=positions)
    alternatives=figure_passage_guesses(complete_spans,rule_panels,None if all_panels else target['rect'],registered,entry=entries,bounded=bounded)
    legends=[]
    if whole and register and work['work'].startswith('book:EnglishReference:'):
        from book_layout.passages import numbered_legend_forecast
        legends,links=numbered_legend_forecast(doc,register,rule_panels,complete_spans,text,alternatives['registered'])
        if legends:alternatives['numbered printed legends']=links
    if publisher_context:
        alternatives['direct print references']=direct_print_references(complete_spans,roles,text)
    elif rule=='direct print references':alternatives[rule]=[]
    supplemental={}
    if archive:
        other={r:[v for v in rows if 'source_reading' in v] for r,rows in alternatives.items()}
        alternatives={r:[v for v in rows if 'offsets' in v] for r,rows in alternatives.items()}
        supplemental=dict(source_passages=archive,source_alternatives=other,predicted_source_links=other[rule])
    leaf_folios=work['work']==edition_id('FOLIO_CATALOGUE') and 'Meibutsuchō leaf body order' in geometry
    folio_geometry=None
    if all_panels and leaf_folios and FOLIO_MARGIN_RULE in geometry and target.get('folio_geometry'):
        folio_proof=_figure_audit_receipt(db,target['folio_geometry'])
        provenance=folio_proof['meta']
        if (folio_proof['stage'],provenance['work'],provenance['layout_pilot'])!=(FOLIO_MARGIN_STAGE,work['work'],layout['pilot']):
            raise ValueError('Folio margin geometry belongs to another source or layout selection')
        folio_geometry=provenance['model']
    split_leaves=bool(grammar and grammar['route']=='right-to-left leaves')
    text_layout=figure_text_layout(spans,archive,text,spread=publisher_context is not None or leaf_folios or split_leaves,
                                  selected_available=sha is not None,leaf_folios=leaf_folios,
                                  folio_geometry=folio_geometry,native_pdf_index=bool(target.get('native_pdf_text')),
                                  vertical_rtl=bool(grammar and grammar['route']=='right-to-left register')) if all_panels else None
    if text_layout and publisher_context:
        by_id={s['id']:s for s in spans};blocks={}
        for sid in text_layout['primary_order']:
            s=by_id[sid];ctx=publisher_context['passage_roles'].get(sid)
            if not ctx or not s.get('rect'):continue
            l,t,r,b=s['rect'];entry=ctx.get('entry');field=ctx['role'];literal=text[slice(*s['offsets'])].strip()
            if field=='outside entry' or field=='lower text' and re.fullmatch(r'[〇一二三四五六七八九十百千○０-９\d\s]+',literal):
                entry=-1;field='page furniture'
            elif field=='entry text':
                if literal.startswith(('〔','［','[')):field='period or place'
                elif '「' in literal or '」' in literal:field='printed signature text'
            if entry is not None:blocks.setdefault(('right' if l+r>=10000 else 'left',entry,field),[]).append(sid)
        if sum(map(len,blocks.values()))==len(spans) and len(blocks)>1:
            text_layout['entry_fields']=[[leaf,entry,field,seq] for (leaf,entry,field),seq in blocks.items()]
    writing=None
    if all_panels and target.get('pictured_writing'):
        training=_figure_audit_receipt(db,target['pictured_writing'])
        if training['stage'] not in ('work pictured writing convention v1','work pictured writing convention v2') or training['meta']['work']!=work['work']:
            raise ValueError('Pictured writing convention belongs to another work')
        tall={k:v for k,v in panels.items() if v[3]-v[1]>2*(v[2]-v[0])}
        cutoff=training['meta'].get('minimum_tone_per_mille',0)
        if cutoff and tall:
            from book_layout.print_geometry import figure_print_density
            values=figure_print_density(db,target,layout,list(tall.values()))
            writing={k:tall[k] for k,n in zip(tall,values) if n>=cutoff}
        else:writing=tall
    from book_layout.agreement import freeze_owner_pairs
    pairs={}
    selected=target.get('branch_link_rule',rule)
    if selected not in alternatives:selected=rule
    if all_panels:
        for name,rows in edition_owner_updates(spans,panels,text,target.get('edition_link_rules',{}),alternatives[selected]):
            alternatives[name]=rows
            if archive:supplemental['source_alternatives'][name]=supplemental['source_alternatives'].get(selected,[])
            selected=name
    contrast=None
    if (publisher_context and target.get('whole_page') and panels
            and target.get('publisher_section')=='Illustrated smith entries'):
        committee={k:[*v,*supplemental.get('source_alternatives',{}).get(k,[])] for k,v in alternatives.items()}
        rows,contrast=semantic_contrast(complete_spans,panels,publisher_context,committee,selected,text)
        alternatives[PARAGRAPH_RULE]=[s for s in rows if 'offsets' in s]
        if archive:supplemental['source_alternatives'][PARAGRAPH_RULE]=[s for s in rows if 'source_reading' in s]
        if target.get('branch_link_rule')==PARAGRAPH_RULE:selected=PARAGRAPH_RULE
    if 'source_alternatives' in supplemental:
        supplemental['predicted_source_links']=supplemental['source_alternatives'].get(selected,[])
    if target.get('whole_page') and panels:
        rules={key:[*links,*supplemental.get('source_alternatives',{}).get(key,[])] for key,links in alternatives.items()}
        pairs=freeze_owner_pairs(rule_panels,complete_spans,rules,selected,publisher_context or {})
    return dict(work_id=work['work_id'],work=work['work'],page=page,frame=frame,target=target,
                rule=rule,revision=revision,split='verification',calibration=calibration,
                panels=panels,spans=spans,text_sha256=sha,predicted_links=alternatives[selected],alternatives=alternatives,**supplemental,
                **({'mark_hypotheses':marks} if all_panels and (marks:=figure_mark_hypotheses(work['work'],spans,text)) else {}),
                **({'branch_link_rule':selected} if selected!=rule else {}),
                **({'owner_pairs':pairs} if pairs else {}),
                **({'semantic_contrast':contrast} if contrast else {}),
                **({'quote_partitions':partitions} if partitions else {}),
                **({'archive_scope':archive_scope} if archive_scope else {}),
                **({'publisher_context':publisher_context} if publisher_context else {}),
                **({'publisher_grammar':grammar} if grammar else {}),
                **({'region_register':register} if register is not None else {}),
                **({'leaf_sections':leaf_sections} if leaf_sections else {}),
                **({'table_detections':table_boxes} if table_boxes else {}),
                **({'unresolved_table_detections':table_candidates} if table_candidates else {}),
                **({'native_subject_candidates':native_views} if native_views else {}),
                **({'numbered_caption_candidates':legends} if legends else {}),
                **({'pictured_writing':writing} if writing is not None else {}),
                **({'text_layout':text_layout} if text_layout is not None else {}),
                **({'unadjusted_panels':{k:list(original_boxes[tuple(p)]) for k,p in panels.items()}} if original_boxes else {}),
                **({'panel_lineage':{k:list(map(list,lineage[tuple(p)])) for k,p in panels.items()},
                    'panel_source_indices':{k:publisher_sources[tuple(p)] for k,p in panels.items()},
                    'learning_baseline':list(map(list,learning_baseline))} if learned_panels is not None else {}),
                **({'geometry':sorted(geometry)} if geometry else {}),
                **({'folio_model':folio,'folio_omissions':sorted(map(list,omitted))} if folio else {}),
                **({'folio_control':control,'original_draw':original} if control else {}))


def figure_layout_project(db, manifest, work, pool, state, deadline):
    """Apply a qualified revision once to every candidate page; retain compact source pointers."""
    import time
    from ndl.compare_document_ocr import _figure_audit_receipt,_figure_review_store
    witness=_figure_audit_receipt(db,state['forecast'])
    qualified=witness['meta'];qualified_target=qualified['target'];whole=qualified_target.get('whole_page',False)
    checked_layouts=[]
    if (witness['pilot'],witness['stage'],qualified['work'],qualified['revision'])!=(
            manifest,'frozen figure passage forecast v1',work['work'],state['revision']):
        raise ValueError('Projection differs from the qualified work revision')
    if whole and qualified_target.get('whole_build'):
        from book_layout.review import figure_whole_build
        trace=_figure_audit_receipt(db,state['qualification_replay'])
        census=trace['meta'].get('edition_census')
        if (not census or qualified_target.get('discovery_pattern',[])[:1]!=[census] or
            any(t.get('discovery_pattern',[])[:1]!=[census] for _,_,_,t,_ in pool.values()) or
            trace['stage']!='work whole qualification replay v1' or trace['pilot']!=manifest or
            (trace['meta']['work'],trace['meta']['revision'],trace['meta']['reopened'],trace['meta']['passed'])!=
            (work['work'],state['revision'],10,True) or qualified_target['whole_build']!=figure_whole_build()):
            raise ValueError('Ten original pages and the loaded parser must match the qualified revision')
        checked_layouts=trace['meta'].get('checked_layouts',[])
    key_parts=[manifest,work['work'],state['revision'],state['forecast']]
    key=digest([*key_parts,'whole print layout v1'] if whole else key_parts)
    stage='inferred work picture passages v1'
    saved=db.execute("""SELECT run_sha FROM dictionary_shadow.figure_scan_index_v1
        WHERE pilot=%s AND source=%s AND stage=%s""",(manifest,key,stage)).fetchone()
    if saved: return saved[0]
    rows=[]
    for frame,(_,_,layout_stage,target,_) in sorted(pool.items()):
        if time.time()>=deadline:
            return None
        if whole:
            target=dict(target,whole_page=True)
            for field in ('whole_build','print_edge_adjustment','panel_repair','publisher_grammar','publisher_row_grammar','folio_geometry','paper_print_model'):
                if field in qualified_target:target[field]=qualified_target[field]
            if qualified_target.get('pictured_writing'):target['pictured_writing']=qualified_target['pictured_writing']
            if frame==qualified['frame'] and 'learned_panels' in qualified_target:
                target['learned_panels']=qualified_target['learned_panels']
        f=figure_layout_forecast(db,work,target,layout_stage,state['rule'],state['revision'],False,
                                 all_panels=True,geometry=state.get('geometry',()),folio=state.get('folio_model'))
        boxes=[b for b in f['panels'].values() if b not in f.get('folio_omissions',())]
        positions={tuple(box):index for index,box in enumerate(boxes)}
        links=[[a,b,[positions[tuple(o)] for o in link['owners']]] for link in f['predicted_links'] for a,b in [link['offsets']]]
        row=[f['page'],target['source'],f['text_sha256'],frame,target['layout'],boxes,links]
        if whole or f.get('predicted_source_links'):
            citations={figure_passage_key(v):v for v in f.get('source_passages',[])}
            row.append([[*figure_passage_key(v),citations[figure_passage_key(v)]['rect'],[positions[tuple(o)] for o in v['owners']]]
                        for v in f.get('predicted_source_links',[])])
        if whole:
            text_layout=f['text_layout'];selected={s['id']:s['offsets'] for s in f['spans']}
            references={s['id']:figure_passage_key(s) for s in [*f['spans'],*f.get('source_passages',[])]}
            source_folios=[[references[s],v['leaf'],v['rect']] for s,v in text_layout.get('folio_attachments',{}).items() if s not in selected]
            choices=[[references[sid],[[positions[tuple(f['panels'][name])] for name in owners] for owners in options]]
                     for sid,options in f.get('owner_pairs',{}).items()]
            support=('same sampled layout family' if target.get('layout_family') and any(
                had_images==bool(boxes) and family==target['layout_family'] for had_images,family,_,_ in checked_layouts) else
                'same picture presence only' if any(had_images==bool(boxes) for had_images,_,_,_ in checked_layouts) else 'unsampled page type')
            row.append(dict(sample_support=support,**({'owner_choices':choices} if choices else {}),
                text_layout=dict(**{k:text_layout[k] for k in ('direction','selected_available','positioned','total')},
                primary_order_offsets=[selected[s] for s in text_layout['primary_order']],
                unpositioned_offsets=[selected[s] for s in text_layout['unpositioned']],
                order_hold_offsets=[selected[s] for s in text_layout['order_holds']],
                **({'entry_fields':[[leaf,entry,field,[selected[s] for s in seq]] for leaf,entry,field,seq in
                    text_layout['entry_fields']]} if text_layout.get('entry_fields') else {}),
                **({'folio_attachments':[[selected[s],v['leaf'],v['rect']] for s,v in text_layout['folio_attachments'].items() if s in selected]}
                    if text_layout.get('folio_attachments') else {}),
                **({'source_folio_attachments':source_folios} if source_folios else {}),
                **({'duplicate_offsets':[[selected[s],selected[t]] for s,t in text_layout['duplicate_occurrences'].items()]}
                    if text_layout.get('duplicate_occurrences') else {}),
                bands=[[b['leaf'],b['direction'],b['rect']] for b in text_layout['bands']]),
                **{k:target[k] for k in ('publisher_layout','layout_family','print_edge_adjustment','panel_repair','learned_panels',
                    'pictured_writing','small_print_rule','native_pdf_text','paper_print_model','located_folios','edition_link_rules','checked_print_edges') if k in target},
                **{k:f[k] for k in ('panel_lineage','panel_source_indices','unadjusted_panels','archive_scope','publisher_grammar','region_register','leaf_sections','table_detections','unresolved_table_detections','native_subject_candidates','numbered_caption_candidates') if k in f}))
        rows.append(row)
    return _figure_review_store(db,manifest,key,stage,dict(work=work['work'],revision=state['revision'],
        rule=state['rule'],qualified_forecast=state['forecast'],pages=len(rows),pictures=sum(len(row[5]) for row in rows),
        links=sum(len(row[6])+len(row[7] if len(row)>7 else ()) for row in rows),status='inferred from a sampled work layout',
        **({'qualification_replay':state['qualification_replay']} if state.get('qualification_replay') else {}),
        **{k:qualified_target[k] for k in ('whole_build','print_edge_adjustment','panel_repair','pictured_writing','publisher_grammar') if whole and k in qualified_target}),rows)


def figure_layout_score(focus, votes, geometry):
    """Only explicitly complete, independent original-page checks can earn a pass."""
    if len(votes)==2 and all(v.get('picture')=='absent' for v in votes):
        return 'both readers report no picture',None
    def edges(rows):
        return {(figure_passage_key(r),tuple(tuple(owner) for owner in sorted(r['owners']))) for r in rows}
    def evidence(vote): return edges(vote.get('links',[])) | edges(vote.get('source_links',[]))
    def expected(rule):
        return edges(focus['alternatives'][rule]) | edges(focus.get('source_alternatives',{}).get(rule,[]))
    if not votes or any(v.get('complete') is not True or v.get('unresolved') for v in votes):
        # A co-owned caption can inform the next forecast even when the whole page stays open.
        if len(votes)==2 and geometry=='sound' and all(v.get('picture')=='present' for v in votes):
            shared=evidence(votes[0]) & evidence(votes[1])
            support={rule:len(shared & expected(rule)) for rule in focus['alternatives']}
            winners=[rule for rule,n in support.items() if n==max(support.values()) and n>support[focus['rule']]]
            if len(winners)==1:
                return 'incomplete',winners[0]
        return 'incomplete',None
    if geometry!='sound' or any(v.get('picture')!='present' for v in votes):
        return 'picture or boundary failed',None
    observed=evidence(votes[0])
    if not observed:
        return 'no positively linked passage',None
    if any(evidence(v)!=observed for v in votes[1:]):
        return 'readers disagree',None
    distances={rule:len(expected(rule)^observed) for rule in focus['alternatives']}
    if distances[focus['rule']]==0:
        return 'exact',None
    best=min(distances,key=distances.get)
    return 'passage owners differ',best if distances[best]<distances[focus['rule']] else None
