"""Independent whole-page optical review and retained passage witnesses."""

from book_layout.runtime import edition_id
import hashlib
import json
from functools import lru_cache

from .agreement import agreed_image_passages, bounded_owners, freeze_owner_pairs, subject_fits
from .print_geometry import calibrated_paper_prints, figure_catalogue_prints, figure_paper_boundaries, figure_print_density, figure_uncovered_print


@lru_cache(maxsize=1)
def figure_whole_build():
    """Identify the loaded forecasting and checking code independently of checkout path and line numbers."""
    from types import CodeType
    from book_layout.runtime import digest
    from book_layout.forecast import figure_layout_forecast, retained_owner_forecast
    from book_layout.agreement import owner_changes, check_disposition
    from book_layout.passages import paragraph_chains, direct_print_references, edition_owner_updates, semantic_contrast
    from book_layout.grammar import bound_publisher_grammar, neutral_text_shape, predict_publisher_grammar, _candidate, _section, glossary_rows, _glossary_breaks, _glossary_columns
    from book_layout.grammar import chronology_leaves, calendar_picture_boxes, smith_section_sequence, smith_section_marks, _SMITH_SECTIONS
    from book_layout.passages import register_line, include_registered_regions, recover_registered_readings, numbered_figure_captions, numbered_legend_forecast
    from book_layout.sources import _ndl_compositions, _composition_payload
    from book_layout.panels import figure_panel_groups,native_subject_candidates
    from book_layout.passages import figure_passage_guesses, figure_original_ocr_regions, located_folio_passages, measured_plate_entries, isolated_print_quotations
    from book_layout.text_layout import (
        figure_text_layout, figure_text_order_matches, _selected_line_positions,
        _bilingual_index_columns, figure_painted_pdf_lines, figure_folio_geometry, _visible_painted_page, figure_mark_hypotheses, figure_confirmed_marks, figure_mark_role_order,
    )
    from book_layout.learning import repaired_print_panels
    from .local_review import _english_reference_inventory,check_calendar_bands,compare_native_subjects,local_whole_layout_vote,local_page_agrees,_registered_japanese_lines,_independent_pdf_text,_pdf_white_backing
    def signature(value):
        if isinstance(value,CodeType):
            return [value.co_code.hex(),value.co_exceptiontable.hex(),value.co_names,value.co_varnames,
                    value.co_cellvars,value.co_freevars,[signature(c) for c in value.co_consts]]
        if isinstance(value,tuple):return [signature(c) for c in value]
        if isinstance(value,frozenset):return sorted(map(repr,value))
        return repr(value)
    return digest([list(_SMITH_SECTIONS.items()), *[signature(f.__code__) for f in (
        retained_owner_forecast,check_disposition,smith_section_sequence,smith_section_marks,figure_layout_forecast,paragraph_chains,direct_print_references,edition_owner_updates,owner_changes,semantic_contrast,located_folio_passages,measured_plate_entries,isolated_print_quotations,figure_panel_groups,figure_passage_guesses,figure_original_ocr_regions,_selected_line_positions,
        chronology_leaves,calendar_picture_boxes,native_subject_candidates,check_calendar_bands,compare_native_subjects,register_line,include_registered_regions,recover_registered_readings,numbered_figure_captions,numbered_legend_forecast,_ndl_compositions,_composition_payload,
        figure_text_layout,figure_text_order_matches,figure_catalogue_prints,figure_paper_boundaries,figure_print_density,repaired_print_panels,
        calibrated_paper_prints,_bilingual_index_columns,local_page_agrees,_registered_japanese_lines,figure_painted_pdf_lines,_visible_painted_page,_pdf_white_backing,_independent_pdf_text,_english_reference_inventory,local_whole_layout_vote,figure_uncovered_print,freeze_owner_pairs,
        agreed_image_passages,bounded_owners,subject_fits,bound_publisher_grammar,neutral_text_shape,predict_publisher_grammar,_candidate,_section,figure_folio_geometry,figure_mark_hypotheses,figure_confirmed_marks,figure_mark_role_order,glossary_rows,_glossary_breaks,_glossary_columns,_whole_book_page)]])


def _whole_book_page(db, config, work, batch, manifest, focus, layout, physical, size):
    """Compare the frozen page against two unprompted picture inventories, then all passage owners."""
    from ndl.compare_document_ocr import (FigureSliceDeferred, _figure_audit_clear, _figure_audit_frame,
        _figure_audit_receipt, _figure_patch_pixels, _figure_review_store, _figure_role_order, book_sol_transport, box_iou)
    from io import BytesIO
    from PIL import Image,ImageDraw,ImageOps
    from scipy.optimize import linear_sum_assignment
    from book_layout.runtime import digest
    from book_layout.passages import figure_passage_key
    from book_layout.text_layout import figure_text_order_matches, figure_confirmed_marks, figure_mark_role_order
    target=focus['target']; epoch=focus['epoch']; stage='work whole page layout verdict v1'
    build=figure_whole_build()
    if target.get('whole_build') and target['whole_build']!=build:
        raise FigureSliceDeferred('Frozen page uses a different parser build')
    def saved(key,kind):
        row=db.execute('SELECT run_sha FROM dictionary_shadow.figure_scan_index_v1 WHERE pilot=%s AND source=%s AND stage=%s',
                       (manifest,key,kind)).fetchone()
        return row[0] if row else None
    if old:=saved(epoch,stage):return old,False
    _,full,_=_figure_audit_frame(db,target['source'],physical,layout,focus['frame'],size,native=True)
    original=list(full.size);image=full.copy()
    image.thumbnail((2000,1750),Image.Resampling.LANCZOS);w,h=image.size;pad=36
    sheet=Image.new('RGB',(w+pad,h+pad),'white');sheet.paste(image,(pad,pad));draw=ImageDraw.Draw(sheet)
    for i in range(0,1001,25):
        x=pad+round(i*(w-1)/1000);y=pad+round(i*(h-1)/1000)
        draw.line((x,pad-5,x,pad-1),fill='black');draw.line((pad-5,y,pad-1,y),fill='black')
        if i%100==0:
            draw.text((min(w+pad-24,max(pad,x-8)),7),str(i),fill='black')
            draw.text((0,min(h+pad-12,y)),str(i),fill='black')
    buf=BytesIO();sheet.save(buf,format='PNG',compress_level=2);pixels=buf.getvalue()
    packing=dict(frame=focus['frame'],source=target['source'],physical_page=physical,native_size=original,
                 native_rect=[0,0,*original],printed_raster=[w,h],ruler_left_top=[pad,pad],sheet_sha256=hashlib.sha256(pixels).hexdigest())
    reading_parts=[pixels]
    if target.get('leaf_detail'):
        crops=[[0,0,(original[0]+1)//2,original[1]],[original[0]//2,0,*original]]
        packing['detail_patches']=[]
        for bounds in crops:
            detail=full.crop(bounds);detail.thumbnail((1450,2100),Image.Resampling.LANCZOS)
            buf=BytesIO();detail.save(buf,format='PNG',compress_level=2);reading_parts.append(buf.getvalue())
            packing['detail_patches'].append(dict(native_rect=bounds,submitted_size=list(detail.size)))
    def obj(**fields):return dict(type='object',properties=fields,required=list(fields),additionalProperties=False)
    def array(value):return dict(type='array',items=value)
    st=dict(type='string');num=dict(type='integer');yn=dict(type='boolean')
    box=obj(left=num,top=num,right=num,bottom=num)
    mark=obj(rect=box,reading=st)
    directions=dict(type='string',enum=['vertical-rtl','horizontal-ltr','mixed','blank','unknown'])
    visible=obj(complete=yn,direction=directions,views=array(obj(rect=box,subject=box,subject_located=yn,kind=st,glyphs=array(mark))),headings=array(mark),issue=st)
    assoc=obj(complete=yn,primary_order=array(st),misplaced=array(st),groups=array(obj(owners=array(st),passages=array(st))),omitted=array(st),issue=st)
    assoc['properties'].update(bad_crops=array(st),candidate_scope_complete=yn,alternatives=array(obj(passage=st,choices=array(obj(owners=array(st))),reason=st)))
    assoc['required'].extend(('bad_crops','candidate_scope_complete','alternatives'))
    if focus['panels']:
        assoc['properties']['image_checks']=array(obj(view=st,entire_picture=yn,all_related_text=yn,unresolved=array(st)))
        assoc['required'].append('image_checks')
    entry_fields=(focus.get('text_layout') or {}).get('entry_fields',[])
    folio_attachments='folio_attachments' in (focus.get('text_layout') or {})
    if entry_fields:
        assoc['properties']['entry_fields']=array(obj(leaf=st,entry=num,field=st,passages=array(st)));assoc['required'].append('entry_fields')
    if folio_attachments:
        leaf=dict(type='string',enum=['left','right'])
        assoc['properties']['folios']=array(obj(id=st,leaf=leaf,rect=box));assoc['required'].append('folios')
    pub=focus.get('publisher_context') or {}; ruled=pub.get('ruled_leaves_left_right',[])
    instruction=('Inspect the complete original. Ignore printed text blocks as figures. Name every independent illustration, photo, '
                 'facsimile or diagram, including faint outlines, stacked images and different pictured faces. Separate adjacent photos '
                 'at the printed edges. Enclose the entire printed field including pale photographic backing. Split touching views at their '
                 'shared boundary. Exclude exterior captions and page-stock margins. Coordinates are 0..1000 on each axis of '
                 'the original page area, increasing rightwards and downwards; use the rulers. For every view transcribe all legible writing '
                 'inside it with its location, preserve uncertain glyphs as □. For each view also enclose its entire meaningful subject '
                 'including the tip, inscription, integral labels and other pictured features in subject. Set subject_located false if '
                 'uncertain. Differences in blank printed margins are acceptable. Mark complete false for an uncertain inventory. '
                 'Return an empty array where appropriate. Independently identify the primary text direction. '
                 'Vertical Japanese read down then right to left is vertical-rtl; horizontal text read left to right is horizontal-ltr; '
                 'choose mixed only where substantial body text uses both. Inspect handwriting, pencil notes, folios and shelf marks. '
                 'Choose blank only when no text of any kind is visible; use unknown if uncertain. ')
    if any(ruled):instruction+='Also locate each hollow diamond that opens a smith entry inside the ruled catalogue, using the diamond itself as its heading box.'
    else:instruction+='Report visible section headings as additional observations.'
    guides=[];faint_crops=[]
    def vote(role,phase,prompt,schema,parts=None):
        test={
            'inventory':'Test the frozen page layout. Independently locate all headings and figures that support or contradict its boundaries.',
            'printed edges':'Test the proposed crop boundaries against the original, including clipped subjects and neighboring ink.',
            'faint text':'Test whether the predicted passage inventory omits printed material in these exact areas.',
            'association':'Test the complete passage-to-picture assignment, including shared passages and text belonging to a different entry.',
            'mark geometry':'Test the frozen alternatives at each original coordinate, including whether the proposed mark is misplaced.',
        }[phase]
        if phase=='inventory' and target.get('discovery_question'):test=target['discovery_question']+' '+test
        prompt=test+' Report visible counterevidence or uncertainty. '+prompt
        parts=parts or reading_parts
        hashes=[hashlib.sha256(part).hexdigest() for part in parts]
        pin=digest([epoch,role,phase,packing,schema,prompt,hashes]);kind='work complete page '+phase+' reader v1'
        if key:=saved(pin,kind):return key,_figure_audit_receipt(db,key)['pages']
        raw,telemetry=book_sol_transport(config,batch['sha'],role=role,contextual=phase!='inventory')(parts,schema,
               'Use only the supplied pixels and instructions. No tools or external data. '+
               ('Image 1 is the unchanged source with rulers. '+('Images 2 and 3 give leaf details. ' if target.get('leaf_detail') else '')+
                'The final annotated sheets locate named S or A passages on that same scan. '
                'Use the first image to check the print. ' if phase=='association' and len(parts)>1 else
                'Image 1 is the complete scan. Images 2 and 3 enlarge its left and right halves. All coordinates refer to image 1. '
                if phase=='inventory' and len(parts)==3 else '')+prompt,pin)
        tr={k:telemetry.get(k) for k in ('model','session','packet','input','cached','output','abstention')}
        if not tr['session']:raise ValueError('Whole-page reader returned no native session: '+str(tr['abstention'])[:160])
        evidence=dict(work=work['work'],page=focus['page'],frame=focus['frame'],forecast=epoch,role=role,packing=packing,telemetry=tr,prompt_hash=digest(prompt),sheet_hashes=hashes)
        evidence['check']=dict(forecast=epoch,revision=focus.get('revision'),pattern=target.get('discovery_pattern'),question=test)
        if phase in ('association','mark geometry') and guides:evidence['passage_maps']=guides
        if phase in ('faint text','association') and faint_crops:evidence['faint_text_crops']=faint_crops
        rows=[raw] if raw else []
        key=_figure_review_store(db,manifest,pin,kind,evidence,rows)
        _figure_audit_clear(config,[dict(votes={role:dict(packet=pin)})])
        return key,rows
    roles=_figure_role_order(config);receipts={};outcomes={};fail=[];scores={};pictured={};shared={};bounds={};votes={};used_marks={}
    panels=focus['panels'];names=list(panels);expected=[panels[n] for n in names]
    def rect(m):
        b=[m[k]*10 for k in ('left','top','right','bottom')]
        if not (0<=b[0]<b[2]<=10000 and 0<=b[1]<b[3]<=10000):return None
        return b
    for role in roles:
        key,raw=vote(role,'inventory',instruction,visible);receipts[role]=[key]
        v=raw[0] if raw else {};actual=[rect(x['rect']) for x in v.get('views',())];outcomes[role]=dict(count=len(actual))
        if not v.get('complete') or None in actual:
            fail.append(role+' incomplete inventory');continue
        if len(actual)!=len(expected):fail.append(role+' picture count');continue
        if actual:
            costs=[[1-box_iou(a,b) for b in actual] for a in expected]
            ii,jj=linear_sum_assignment(costs);ious=[1-costs[i][j] for i,j in zip(ii,jj)]
            outcomes[role]['min_iou']=round(min(ious),4)
            outcomes[role]['distinct_views']=all(1-costs[i][j]>=.45 and
                all(costs[i][k]-costs[i][j]>=.12 for k in range(len(actual)) if k!=j) for i,j in zip(ii,jj))
            subjects=[rect(view['subject']) if view.get('subject_located') else None for view in v['views']]
            outcomes[role]['whole_subjects']=[names[i] for i,j in zip(ii,jj) if subject_fits(
                expected[i],subjects[j],[s for k,s in enumerate(subjects) if k!=j])]
            if any(subjects[j] and not subject_fits(expected[i],subjects[j],
                    [s for k,s in enumerate(subjects) if k!=j and s]) for i,j in zip(ii,jj)):
                fail.append(role+' picture subject clipped or neighboring subject included')
            elif min(ious)<.75:
                if outcomes[role]['distinct_views'] and all(subject_fits(expected[i],subjects[j],
                        [s for k,s in enumerate(subjects) if k!=j]) for i,j in zip(ii,jj)):
                    bounds.setdefault('paper_edges',{})[role]=[names[i] for i,j in zip(ii,jj) if 1-costs[i][j]<.75]
                else:fail.append(role+' picture boundaries')
            nominated={}
            for i,j in zip(ii,jj):
                owner=names[i];field=focus.get('pictured_writing',{}).get(owner)
                glyphs=v['views'][j]['glyphs']
                if 'pictured_writing' in focus and not field and glyphs:bounds.setdefault('writing',{}).setdefault(role,[]).append(owner)
                if not field and not glyphs:continue
                if not glyphs:
                    bounds.setdefault('writing',{}).setdefault(role,[]).append(owner);continue
                for g in glyphs:
                    b=rect(g['rect'])
                    if not b or not g['reading'].strip():
                        fail.append(role+' pictured writing unlocated');continue
                    x,y=(b[0]+b[2])/2,(b[1]+b[3])/2
                    if [n for n,p in panels.items() if p[0]<=x<=p[2] and p[1]<=y<=p[3]]!=[owner]:
                        fail.append(role+' pictured writing crosses panels');continue
                    nominated.setdefault(owner,[]).append([g['reading'],b])
            pictured[role]=nominated
        if any(ruled):
            marks=pub.get('entry_markers_960x742',[]);heads=[rect(x['rect']) for x in v.get('headings',())]
            if None in heads or len(marks)!=len(heads):fail.append(role+' entry headings');continue
            if heads:
                centers=[((b[0]+b[2])/2,(b[1]+b[3])/2) for b in heads]
                distances=[[max(abs(x*10000/960-xx),abs(y*10000/742-yy)) for xx,yy in centers] for x,y in marks]
                ii,jj=linear_sum_assignment(distances)
                if any(distances[i][j]>200 for i,j in zip(ii,jj)):fail.append(role+' heading positions')
    text_layout=focus.get('text_layout') or {}
    directions_read={role:_figure_audit_receipt(db,keys[0])['pages'] for role,keys in receipts.items()}
    if not text_layout.get('selected_available') or text_layout.get('direction')=='unknown':fail.append('text layout was not established')
    elif any(not v or v[0].get('direction')!=text_layout['direction'] for v in directions_read.values()):
        fail.append('text direction differs')
    faint_parts=[]
    if (fail==['text direction differs'] and not panels and 1<=len(focus['spans'])<=4 and
        not focus.get('source_passages') and all(s.get('rect') for s in focus['spans']) and
        all(v and v[0]['complete'] and not v[0]['views'] for v in directions_read.values())):
        for s in focus['spans']:
            a,b,c,d=_figure_patch_pixels(full.size,s['rect']);xpad=max(6,(c-a)//8);ypad=max(6,(d-b)//4)
            native=[max(0,a-xpad),max(0,b-ypad),min(full.width,c+xpad),min(full.height,d+ypad)]
            patch=full.crop(native).convert('L');patch.thumbnail((900,330),Image.Resampling.LANCZOS)
            pair=Image.new('L',(patch.width,patch.height*2),255);pair.paste(patch);pair.paste(ImageOps.autocontrast(patch,cutoff=.2),(0,patch.height))
            buf=BytesIO();pair.save(buf,format='PNG',compress_level=2);faint_parts.append(buf.getvalue())
            faint_crops.append(dict(native_rect=native,raster=list(patch.size),layout='original above, contrast stretch below',
                                    sha256=hashlib.sha256(faint_parts[-1]).hexdigest()))
        faint_schema=obj(complete=yn,direction=directions,readings=array(st),issue=st)
        accepted=True
        for role in roles:
            key,raw=vote(role,'faint text','Image 1 is the complete page. Each following patch shows the same detail twice, '
                'original intensity above and contrast-enhanced below. Inspect for pencil annotations, shelf marks and pale print. '
                'Return one literal transcription per patch, preserving unknown glyphs as □, and identify the reading direction. '
                'Set complete=false if any patch appears blank, if other content is unaccounted for, or if uncertain whether the '
                'marks are text.',faint_schema,[pixels,*faint_parts])
            receipts[role].append(key);v=raw[0] if raw else {}
            accepted=accepted and v.get('complete') and v.get('direction')==text_layout['direction'] and (
                len(v['readings'])==len(faint_parts) and all(s.strip() for s in v['readings']))
        if accepted:fail=[]
    # Narrow pictures are difficult to bracket with a ruler on a whole spread.
    # Put the predicted edges on the actual print and conceal the identity of a damaged alternative.
    if target.get('edge_inspection') and expected and fail and all(
            error.endswith(('picture boundaries','heading positions')) for error in fail):
        marks=pub.get('entry_markers_960x742',[])
        variant=int(digest([epoch,'damaged picture'])[:8],16)%len(expected)
        def edge_sheet(damage):
            canvas=image.copy().convert('RGB');pen=ImageDraw.Draw(canvas)
            for i,(left,top,right,bottom) in enumerate(expected):
                if damage and i==variant:bottom=top+(bottom-top)*.62
                b=(round(left*w/10000),round(top*h/10000),round(right*w/10000),round(bottom*h/10000))
                pen.rectangle((b[0]-2,b[1]-2,b[2]+2,b[3]+2),outline='#00a8b5',width=2)
                pen.text((b[0],max(0,b[1]-13)),names[i],fill='#00646b',stroke_width=1,stroke_fill='white')
            for x,y in marks:
                u,v=round(x*w/960),round(y*h/742)
                pen.ellipse((u-11,v-11,u+11,v+11),outline='#b40064',width=2)
            buf=BytesIO();canvas.save(buf,format='PNG',compress_level=2)
            return buf.getvalue()
        sheets=[edge_sheet(False),edge_sheet(True)]
        inspection=obj(options=array(obj(id=st,correct=yn,bad_views=array(st),missing=array(st),incorrect_headings=yn,issue=st)))
        ok=True
        for role in roles:
            reverse=int(digest([epoch,role,'option order'])[:8],16)%2
            key,raw=vote(role,'printed edges','These are two proposals for the same original, first A then B. '
                'Inspect each against the visible print. Score both separately. A proposal is correct only if cyan lines '
                'enclose every complete printed photograph or drawing individually including its pale paper backing, divide '
                'touching views at the shared print boundary, exclude exterior page margins and captions, and exclude '
                'other views. Every red circle must enclose exactly one catalogue entry diamond with none missing. '
                'Allow the stroke width. Check every figure and heading. Name every clipped, merged, missing or padded print. '
                'Both proposals may be wrong. Uncertainty means correct=false.',inspection,sheets[::-1] if reverse else sheets)
            receipts[role].append(key);opts={item['id']:item for v in raw for item in v['options']}
            genuine,decoy=('B','A') if reverse else ('A','B')
            ok=ok and set(opts)=={'A','B'} and opts[genuine]['correct'] and not (
                opts[genuine]['bad_views'] or opts[genuine]['missing'] or opts[genuine]['incorrect_headings']
                or opts[decoy]['correct']) and names[variant] in opts[decoy]['bad_views']
        if ok:fail=[]
    spans=[*focus['spans'],*focus.get('source_passages',[])];texts=db.execute('SELECT dictionary_shadow.page_text_v1(%s)',(target['address'],)).fetchone()[0] or ''
    catalog={s['id']:s for s in spans}
    if len(catalog)!=len(spans):raise ValueError('Whole-page OCR span identifiers collide')
    if not fail or (panels and all(outcomes[role].get('distinct_views') for role in roles)) or (
            not panels and all(rows and rows[0].get('complete') and rows[0].get('views')==[] for rows in directions_read.values())):
        printed=[[id,s.get('literal',texts[slice(*s['offsets'])] if 'offsets' in s else ''),s.get('rect')] for id,s in catalog.items()]
        association_parts=[*reading_parts,*faint_parts]
        for prefix,color in (('S','#005da8'),('A','#9c0065')):
            marked=[s for s in spans if s.get('rect') and s['id'].startswith(prefix)]
            if not marked:continue
            canvas=Image.blend(image.convert('RGB'),Image.new('RGB',(w,h),'white'),.67);pen=ImageDraw.Draw(canvas)
            for ident,coords in panels.items():
                b=tuple(round(d*v/10000) for d,v in zip(coords,(w,h,w,h)))
                pen.rectangle(b,outline='#00765c',width=2)
                pen.text((b[0],b[1]),ident,fill='#004335',stroke_width=1,stroke_fill='white')
            for s in marked:
                b=tuple(round(d*v/10000) for d,v in zip(s['rect'],(w,h,w,h)))
                pen.rectangle(b,outline=color,width=1);pen.text((b[0],max(0,b[1]-11)),s['id'],fill=color,stroke_width=1,stroke_fill='white')
            buf=BytesIO();canvas.save(buf,format='PNG',compress_level=2);association_parts.append(buf.getvalue())
            guides.append(dict(frame=focus['frame'],prefix=prefix,native_rect=[0,0,*original],raster=[w,h],
                               sha256=hashlib.sha256(association_parts[-1]).hexdigest()))
        task=('Inspect each pictured view and the whole page. Using the IDs below, independently assign EACH supplied passage exactly once '
              'to the complete set of views it labels, depicts, quotes for that particular illustration, or directly describes. '
              'Use an empty owners list for entry-level biographies, lists of signature variants, ranks, unrelated text and furniture. '
              'A shared caption has multiple owners. Writing inside a picture belongs to that view. Avoid assigning by distance alone. '
              'Group passage IDs with identical owner sets. Report missing relevant visible material absent from both OCR witnesses in omitted. '
              'A text span placed over the correct printed line remains correctly located even if its transcription is wrong. '
              'List only wrong physical placements in misplaced. Set complete false if the reading order, page content or an owner '
              'cannot be bounded. When exactly two complete owner sets are plausible, give your best set in groups and both choices '
              'with the passage ID and visual reason in alternatives. A shared caption has one set containing both owners. '
              'An A-or-B link has two separate choices. Set candidate_scope_complete false when additional candidates remain possible. '
              'List cropped-off subjects, inscriptions or intrusive neighboring images or unrelated text by F ID in bad_crops. '
              'Harmless paper margins can remain uncertain if all related content is visible and other entries are excluded. '
              'Independently trace the complete physical reading order of the selected primary S passages (exclude '
              'supplementary A witnesses from primary_order). Verify every S and every A passage exists where marked on the original. '
              'Put every fabricated, misplaced, unverified or unplaced S or A ID in misplaced. Give every primary ID in primary_order. IDs are identifiers, '
              'not the expected order. Bounds below use 0..10000 in the original. Figure IDs/boxes and passage IDs/text/boxes: '
              +json.dumps([panels,sorted(printed,key=lambda r:digest([epoch,r[0]]))],ensure_ascii=False,separators=(',',':')))
        audited={};folio_locations={};all_owners={};geometry_checks={}
        for role in roles:
            ids={digest([epoch,k,'pictured line'])[:9]:k for k in pictured.get(role,{})}
            extra=(' Additional IDs are your own prior readings newly located in the print. Include each ID in the same complete ownership '
                   'inventory as the S and A passages. Its characters can differ from OCR. Omitted means visible material absent from all '
                   'three sets. New IDs, readings, and locations: '+json.dumps([[k,pictured[role][owner]] for k,owner in ids.items()],
                   ensure_ascii=False,separators=(',',':'))) if ids else ''
            structural=(' Independently group every primary S passage by physical leaf (left/right), smith entry and printed field. '
                'Number hollow-diamond entries from 1 across the whole spread in reading sequence: right leaf right-to-left then left '
                'leaf right-to-left. Entry 0 continues from the preceding spread; page furniture has entry -1. Use fields '
                '"page furniture", "heading", "entry text", "period or place", "printed period or rank", "printed signature text", '
                '"printed list of signature forms", "writing in view", "lower text". In each group give all its S IDs in reading order. '
                'Running folios, dates and separate rank fields can be consulted independently of the prose.') if entry_fields else ''
            if folio_attachments:
                structural+=' Independently locate each printed marginal folio. Give its S ID if the primary reading includes it, otherwise its exact supplementary ID if present. Give its physical leaf and bounding box on the 0..1000 rulers. Keep each S ID once in primary_order on its own leaf and keep supplementary IDs in their separate groups. Preserve strict body order. In omitted report each visible folio missing from both readings.'
            if panels:
                structural+=' For each F ID independently check its entire picture, writing inside it, and every related caption and passage on the original. Include shared text. Set all_related_text true only if every such passage is accounted for in your groups and unrelated text is excluded. Use unresolved for missing or misplaced content and uncertain ownership. Preserve uncertain character readings in the transcription when their position and owner are clear. An unrelated missing folio can leave the page incomplete while a particular image is fully covered.'
            question=(focus.get('semantic_contrast') or {}).get('question')
            if question:
                structural+=f" Trace {question['passage']} to its printed entry. Identify every view it directly describes, or record entry-wide text with empty owners."
            key,raw=vote(role,'association',task+extra+structural,assoc,association_parts)
            receipts[role].append(key);v=raw[0] if raw else {};votes[role]=v;seen={}
            if v.get('bad_crops'):fail.append(role+' unusable picture crop')
            given=v.get('primary_order',[]);order=text_layout.get('primary_order',[]);aliases=text_layout.get('duplicate_occurrences',{})
            def physical(seq):return list(dict.fromkeys(aliases.get(k,k) for k in seq))
            expected={(l,e,k):physical(seq) for l,e,k,seq in entry_fields}
            blocks=v.get('entry_fields',[]);observed={(g['leaf'],g['entry'],g['field']):physical(g['passages']) for g in blocks}
            block_match=bool(expected) and len(observed)==len(blocks) and observed==expected and (
                sorted(s for g in blocks for s in g['passages'])==sorted(order))
            located_folios=v.get('folios')
            folios=None if located_folios is None else [dict(g,rect=rect(g['rect'])) for g in located_folios]
            order_matches=figure_text_order_matches(text_layout,given,folios)
            if folio_attachments and order_matches:
                folio_locations[role]={g['id']:g['rect'] for g in folios}
            geometry_checks[role]=(order_matches,block_match,folios)
            for group in v.get('groups',[]):
                owners=group['owners']
                if len(set(owners))!=len(owners) or any(o not in panels for o in owners):fail.append(role+' unrecognized owner');continue
                for sid in group['passages']:
                    if sid in seen or sid not in catalog and sid not in ids:fail.append(role+' unrecognized or duplicate passage');continue
                    seen[sid]=tuple(sorted(tuple(panels[o]) for o in owners))
            if not v.get('complete') or v.get('omitted') or set(seen)!=catalog.keys()|ids.keys():fail.append(role+' incomplete passage coverage')
            if any(seen.get(sid)!=(tuple(panels[owner]),) for sid,owner in ids.items()):fail.append(role+' pictured writing association')
            all_owners[role]=seen
            audited[role]={figure_passage_key(catalog[sid]):owners for sid,owners in seen.items() if owners and sid in catalog}
        hypotheses=focus.get('mark_hypotheses',[]);mark_votes={}
        if hypotheses and work['work']==edition_id('FOLIO_CATALOGUE'):
            mark_parts=[pixels];mark_crops=[]
            for candidate in hypotheses:
                l,t,r,b=candidate['rect'];x1=max(0,round(original[0]*l/10000)-100);y1=max(0,round(original[1]*t/10000)-100)
                x2=min(original[0],round(original[0]*r/10000)+100);y2=min(original[1],round(original[1]*b/10000)+100)
                crop=full.crop((x1,y1,x2,y2)).convert('RGB');draw_crop=ImageDraw.Draw(crop)
                draw_crop.rectangle((round(original[0]*l/10000)-x1,round(original[1]*t/10000)-y1,
                                     round(original[0]*r/10000)-x1,round(original[1]*b/10000)-y1),outline='red',width=2)
                buf=BytesIO();crop.save(buf,format='PNG',compress_level=2);mark_parts.append(buf.getvalue())
                mark_crops.append(dict(id=candidate['id'],native_rect=[x1,y1,x2,y2],sha256=hashlib.sha256(mark_parts[-1]).hexdigest()))
            guides.extend(mark_crops)
            mark_schema=obj(marks=array(obj(id=st,kind=dict(type='string',enum=['selected glyph','non-text mark','uncertain']),certain=yn,rect=box)))
            prompt=('Independently inspect each numbered crop in the supplied order and its red rectangle. '
                    'Decide whether the visible material within that exact rectangle is a text glyph, a non-text mark, or uncertain. '
                    'Do not treat absence or a misplaced rectangle as a non-text mark. Locate the actual mark or glyph on the full-page '
                    'ruler in 0..1000 coordinates. Return one result per ID; uncertain if its location or nature is unclear. IDs in crop order: '
                    +json.dumps([h['id'] for h in hypotheses]))
            for role in roles:
                key,raw=vote(role,'mark geometry',prompt,mark_schema,mark_parts)
                receipts[role].insert(-1,key)
                mark_votes[role]=[dict(row,rect=rect(row['rect'])) for row in (raw[0].get('marks',[]) if raw else [])]
        confirmed=figure_confirmed_marks(hypotheses,mark_votes,all_owners) if mark_votes else {}
        for role in roles:
            v=votes[role];given=v.get('primary_order',[]);order=text_layout.get('primary_order',[])
            order_matches,block_match,folios=geometry_checks[role]
            # A mark is still an occurrence with an owner and frozen coordinates; only its body-order position is immaterial.
            floating={sid for sid,readers in confirmed.items() if role in readers}
            if any(role not in readers for readers in confirmed.values()):block_match=False
            if floating and set(v.get('misplaced',[]))<=floating:
                adjusted=figure_mark_role_order(text_layout,given,folios,v.get('misplaced',[]),floating)
                if adjusted and (not order_matches or v.get('misplaced') or
                                 any(len(confirmed[sid])==1 for sid in floating)):
                    used_marks[role]=sorted(floating)
                order_matches=adjusted
                block_match=False
            if (set(v.get('misplaced',[]))-floating or text_layout.get('order_holds') or text_layout.get('unpositioned') or
                text_layout.get('positioned')!=text_layout.get('total') or sorted(given)!=sorted(order) or
                (not order_matches and (folio_attachments or not block_match))):
                fail.append(role+' text geometry or reading order')
        if len(folio_locations)==2 and any(box_iou(b,folio_locations['terra'][k])<.30 for k,b in folio_locations['sol'].items()):
            fail.append('readers disagree on folio locations')
        key_to_id={figure_passage_key(s):s['id'] for s in spans};box_to_id={tuple(b):k for k,b in panels.items()}
        for k,owners in audited['sol'].items():
            if owners==audited['terra'].get(k):shared[key_to_id[k]]=[box_to_id[o] for o in owners]
        contested=audited['sol']!=audited['terra'] or any(v.get('alternatives') for v in votes.values())
        if any(v.get('candidate_scope_complete') is False for v in votes.values()):fail.append('additional owners remain possible')
        if not any('incomplete passage coverage' in e or 'unrecognized' in e for e in fail):
            for rule,links in focus['alternatives'].items():
                hypotheses=[*links,*focus.get('source_alternatives',{}).get(rule,[])]
                predicted={figure_passage_key(p):tuple(sorted(map(tuple,p['owners']))) for p in hypotheses}
                scores[rule]=sum(predicted.get(k)!=vote.get(k) for vote in audited.values() for k in predicted.keys()|vote.keys())
            if scores[focus.get('branch_link_rule',focus['rule'])] or contested:
                accepted=bounded_owners(focus,catalog,votes)
                if accepted is None:fail.append('passage owners outside the frozen bound')
                elif accepted:
                    bounds['owners']=accepted
                    for sid,relation in accepted.items():
                        if len(relation['observed'])>1:shared.pop(sid,None)

    unresolved=(focus.get('region_register') or {}).get('holds',[])
    region_checks=[];paired_regions=[]
    for ordinal,rid,reason,box_px in unresolved:
        if reason!='no optical text' or list(full.size)!=focus['region_register']['dimensions']:
            fail.append('registered regions lack independent evidence')
            continue
        from math import floor,ceil
        crop=(floor(box_px[0]),floor(box_px[1]),ceil(box_px[2]),ceil(box_px[3]))
        buf=BytesIO();full.crop(crop).save(buf,format='PNG');sample=buf.getvalue()
        readings={}
        schema=obj(kind=dict(type='string',enum=['text','no text','uncertain']),literal=st)
        for role in roles:
            key,raw=vote(role,'faint text','Inspect only the attached native crop. Return its visible characters in reading order. '
                         'Choose no text for a picture or plain paper, and uncertain when strokes cannot be read.',
                         schema,[sample])
            receipts[role].append(key)
            readings[role]=dict(receipt=key,**(raw[0] if raw else {}))
        pixels_sha=hashlib.sha256(sample).hexdigest()
        region_checks.append(dict(ordinal=ordinal,region=rid,native_box=crop,pixels=pixels_sha,readings=readings))
        decisions={(v.get('kind'),v.get('literal')) for v in readings.values()}
        proofs={role:_figure_audit_receipt(db,v['receipt'])['meta'] for role,v in readings.items()}
        verified_empty=False
        if (set(proofs)=={'sol','terra'} and len({v['telemetry']['session'] for v in proofs.values()})==2 and
                all(v['role']==role and v['frame']==focus['frame'] and v['sheet_hashes']==[pixels_sha] for role,v in proofs.items())):
            kind,literal=next(iter(decisions)) if len(decisions)==1 else ('uncertain','')
            if kind not in ('text','no text') or kind=='text' and not (literal or '').strip():kind='uncertain'
            verified_empty=kind=='no text' and not (literal or '').strip()
            if kind=='no text' and not verified_empty:kind='uncertain'
            paired_regions.append(dict(id=rid,bbox=box_px,kind=kind,text=literal if kind=='text' else '',
                crop=list(crop),pixels=pixels_sha,votes={role:v['receipt'] for role,v in readings.items()}))
        if not verified_empty:
            fail.append('registered regions lack independent evidence')
    if paired_regions:
        reg=focus['region_register']
        _figure_review_store(db,manifest,digest([target['source'],reg['reading']]),'paired native region readings v1 '+epoch,
            dict(frame=focus['frame'],original=target['source'],reading=reg['reading'],dimensions=original,forecast=epoch),paired_regions)
    complete_images=agreed_image_passages(focus,votes,pictured) if panels and votes else {}
    for view,evidence in complete_images.items():
        evidence['whole_subject_confirmed']=all(view in outcomes[r].get('whole_subjects',[]) for r in roles)
    if not fail and used_marks:bounds['non_text_marks']=used_marks
    result=fail[0] if fail else 'bounded' if bounds else 'exact'
    obs=dict(result=result,failures=sorted(set(fail)),geometry=outcomes,**({'complete_image_passages':complete_images} if complete_images else {}),passage_errors=scores,readers=receipts,agreed_passages=shared,
             **({'bounds':bounds} if bounds else {}),
             **({'registered_region_checks':region_checks} if region_checks else {}),
             pictured_writing={role:{panel:len(gs) for panel,gs in marks.items()} for role,marks in pictured.items()})
    if scores and (baseline:=(focus.get('semantic_contrast') or {}).get('baseline')):
        from book_layout.agreement import owner_changes
        from book_layout.passages import PARAGRAPH_RULE
        truth={figure_passage_key(catalog[s]):o for s,o in all_owners['sol'].items()
               if s in catalog and all_owners['terra'].get(s)==o}
        def owner_map(name):
            return {figure_passage_key(p):tuple(sorted(map(tuple,p['owners']))) for p in
                    [*focus['alternatives'][name],*focus.get('source_alternatives',{}).get(name,[])]}
        if not any(v.get('misplaced') or v.get('bad_crops') or v.get('alternatives') or v.get('omitted')
                   or not v.get('candidate_scope_complete') for v in votes.values()):
            obs['paragraph_comparison']=dict(baseline=baseline,**owner_changes(truth,owner_map(baseline),owner_map(PARAGRAPH_RULE)))
    meta=dict(work=work['work'],page=focus['page'],frame=focus['frame'],source=target['source'],focus_epoch=epoch,split='verification',
              sample=target,hypothesis=dict(revision=focus['revision']),hosted=True,blind_coverage='reviewed',coverage='whole page',
              verifier='geometry, text order and ownership v6',whole_build=build)
    return _figure_review_store(db,manifest,epoch,stage,meta,[obs]),True


def figure_unpositioned_labels(db, manifest, focus, review, observation):
    """Keep independently localized short lines without a matching positioned OCR occurrence."""
    from ndl.compare_document_ocr import _figure_audit_receipt, _figure_review_store, box_iou
    text,=db.execute("SELECT dictionary_shadow.page_text_v1(%s)",(focus['target']['address'],)).fetchone()
    text=text or ''
    if focus['text_sha256'] and hashlib.sha256(text.encode()).hexdigest()!=focus['text_sha256']:
        raise ValueError('Label recovery differs from the frozen OCR')
    labels=[]
    for region in [*observation.get('regions',[]),*observation.get('corroboration',{}).get('patches',[])]:
        keys=region.get('blind_receipts',{})
        if set(keys)!={'sol','terra'}: continue
        docs=[_figure_audit_receipt(db,keys[role]) for role in ('sol','terra')]
        if any(d['meta']['png_sha256']!=region['png_sha256'] or d['meta']['rect']!=region['native_rect']
               or d['meta']['frame']!=focus['frame'] or d['meta']['submitted_size']!=region['submitted_size'] for d in docs):
            raise ValueError('Independent label readings refer to different pixels')
        def short_lines(doc):
            for i,line in enumerate(doc['pages']):
                cells=line['cells']
                if 0<len(cells)<=32 and all(c['state']=='read' and c['mark'] for c in cells):
                    yield i,''.join(c['mark'] for c in cells),[c['box'] for c in cells]
        second=list(short_lines(docs[1]))
        for i,literal,boxes in short_lines(docs[0]):
            matches=[(j,other) for j,word,other in second if word==literal and len(other)==len(boxes)
                     and all(box_iou(a,b)>=0.5 for a,b in zip(boxes,other))]
            if len(matches)!=1: continue
            j,other=matches[0]
            all_boxes=boxes+other
            glyph_box=[(min if axis<2 else max)(b[axis] for b in all_boxes) for axis in range(4)]
            rect=region['native_rect']; dims=region['native_size']; pixels=region['submitted_size']
            box=[round(10000*(rect[k%2]+value*(rect[k%2+2]-rect[k%2])/pixels[k%2])/dims[k%2])
                 for k,value in enumerate(glyph_box)]
            if box[0]>=box[2] or box[1]>=box[3]: continue
            center=[(box[k]+box[k+2])/2 for k in (0,1)]
            if any(s['rect'] and literal in (s['literal'] if 'source_reading' in s else text[slice(*s['offsets'])])
                   and all(s['rect'][k]<=center[k]<=s['rect'][k+2] for k in (0,1))
                   for s in (*focus['spans'],*focus.get('source_passages',()))):
                continue
            if not any(literal==row[0] and box_iou(box,row[1])>=0.5 for row in labels):
                labels.append([literal,box,keys['sol'],i,keys['terra'],j])
    if labels:
        return _figure_review_store(db,manifest,review,'localized supplemental picture text v1',
            dict(work=focus['work'],page=focus['page'],source=focus['target']['source'],frame=focus['frame'],
                 forecast=focus['epoch'],status='two blind readings; text owner open'),labels)
