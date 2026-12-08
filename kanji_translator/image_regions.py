"""Bounded native-pixel layout/crops; derived data only, no source-owner writes."""
from pathlib import Path
from .request_contracts import digest,canonical
LAYOUT_VERSION='region-ocr-v6-unclipped-geometry'

def regions_from_image(raw,request,*,pdf=False):
    import cv2,numpy as np
    config=request.get('image_config',{})
    from .readers.ocr import backend as select_backend, local_engine
    backend=select_backend(request.get('ocr_config',{}))
    if pdf:
        import pymupdf
        with pymupdf.open(stream=raw,filetype='pdf') as doc:
            number=request.get('page',0)
            if not isinstance(number,int) or not 0<=number<len(doc):raise ValueError('Invalid PDF page')
            dpi=config.get('dpi',150)
            if not isinstance(dpi,(int,float)) or not 72<=dpi<=300:raise ValueError('dpi must be 72..300')
            page=doc[number]
            if page.rect.width*page.rect.height*(dpi/72)**2>40_000_000:raise ValueError('Rendered page exceeds 40M pixels')
            page_dimensions=[float(page.rect.width),float(page.rect.height)]
            pix=page.get_pixmap(dpi=int(dpi),alpha=False)
            image=cv2.imdecode(np.frombuffer(pix.tobytes('png'),dtype=np.uint8),cv2.IMREAD_COLOR)
    else:
        from PIL import Image
        import io
        with Image.open(io.BytesIO(raw)) as probe:
            frame=request.get('page',0)
            if not isinstance(frame,int) or not 0<=frame<getattr(probe,'n_frames',1):raise ValueError('Invalid image frame')
            probe.seek(frame)
            if probe.width*probe.height>40_000_000:raise ValueError('Image exceeds 40M pixels')
            image=cv2.cvtColor(np.array(probe.convert('RGB')),cv2.COLOR_RGB2BGR)
    if image is None:raise ValueError('Cannot decode source image')
    h,w=image.shape[:2]
    transforms={'source_to_pixels':[w/page_dimensions[0],h/page_dimensions[1]] if pdf else [1,1],'native_masks':[]}
    # Mask only usable native text rectangles; scanned/vector ink elsewhere must
    # remain visible to the same contour/OCR owner.
    for block in request.get('native_pdf_blocks',[]):
        for x0,y0,x1,y1 in block.get('coverage_masks',[block['geometry']]):
            sx,sy=transforms['source_to_pixels']
            box=[max(0,int(x0*sx)),max(0,int(y0*sy)),min(w,int(x1*sx+1)),min(h,int(y1*sy+1))]
            image[box[1]:box[3],box[0]:box[2]]=255
            transforms['native_masks'].append(box)
    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
    ink=cv2.threshold(gray,0,255,cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)[1]
    # Remove full-page frames and tiny isolated noise before line grouping.
    n,labels,stats,_=cv2.connectedComponentsWithStats(ink,8)
    clean=np.zeros_like(ink);heights=[];widths=[]
    for x,y,bw,bh,area in stats[1:]:
        if area>=3 and bw<w*.8 and bh<h*.8:
            heights.append(int(bh));widths.append(int(bw))
    orientation=config.get('orientation','auto')
    if orientation not in ('auto','horizontal','vertical'):raise ValueError('Invalid image orientation')
    # Long native glyph runs are an explicit, reproducible hint; ambiguous pages
    # default horizontal. A supplied publisher orientation takes precedence.
    if orientation=='auto':
        tall=sum(bh>bw*3 and bh>h*.08 for x,y,bw,bh,a in stats[1:])
        wide=sum(bw>bh*3 and bw>w*.08 for x,y,bw,bh,a in stats[1:])
        orientation='vertical' if tall>wide and tall>=3 else 'horizontal'
    keep=np.zeros(n,dtype=np.uint8)
    for label,(x,y,bw,bh,area) in enumerate(stats[1:],1):
        if area>=3 and bw<w*.8 and bh<h*.8:keep[label]=255
    clean=keep[labels]
    median=float(np.median(widths if orientation=='vertical' else heights)) if heights else 8
    gap=max(3,min(80,int(median*.65)))
    kernel=cv2.getStructuringElement(cv2.MORPH_RECT,(3,gap) if orientation=='vertical' else (gap,3))
    joined=cv2.dilate(clean,kernel)
    contours,_=cv2.findContours(joined,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    boxes=[]
    for contour in contours:
        x,y,bw,bh=cv2.boundingRect(contour)
        if bw*bh<max(24,median*median*.5) or cv2.countNonZero(clean[y:y+bh,x:x+bw])<8:continue
        boxes.append([max(0,x-2),max(0,y-2),min(w,x+bw+2),min(h,y+bh+2)])
    boxes.sort(key=(lambda b:(-b[0],b[1])) if orientation=='vertical' else (lambda b:(b[1],b[0])))
    # One local page pass discovers text lines/columns and recognizes them. Crop
    # OCR remains the fallback/retry path; page TSV is cached with exact runtime.
    unlocated=[];native_layout={'blocks':[], 'lines':{}, 'state':'not_run'};lines=[]
    page_predictions=[];page_metrics={'ocr_calls':0,'ocr_cache_hits':0}
    raw_page_lines=[];header_retries=[]
    page_pin=None;coverage_disposition={'method':'deterministic_contours','excluded':'area<3 or full-page frames; nonmaterial contour thresholds'}
    page_enabled=cv2.countNonZero(clean) and request.get('local_ocr',True) and config.get('page_ocr',True)
    if page_enabled:
        from .result_cache import read_cache,write_cache,DEPENDENCIES
        engine=local_engine(request.get('ocr_config',{}));page_pin=engine.pin
        dep={k:None for k in DEPENDENCIES}
        dep.update(source_sha256=digest(raw),crop_sha256=digest(raw),locator='page:'+str(request.get('page',0)),adapter_version=page_pin,ocr_config=request.get('ocr_config',{}),stage='page_ocr',image_config=config,layout_version=LAYOUT_VERSION,coordinate_transform=transforms)
        root=Path(request['cache_dir'])
        cached=read_cache(root,dep)
        if cached is None:
            page_metrics['ocr_calls']=1
            lines=engine.lines(cv2.imencode('.png',image)[1].tobytes(),[w,h],request.get('ocr_config',{}))
            unlocated=getattr(engine,'geometry_diagnostics',[])
            native_layout=getattr(engine,'native_layout',native_layout)
            write_cache(root,dep,{'lines':lines,'geometry_diagnostics':unlocated,'native_layout':native_layout})
        else:
            page_metrics['ocr_cache_hits']=1;lines=cached['lines'];unlocated=cached.get('geometry_diagnostics',[]);native_layout=cached.get('native_layout',native_layout)
        raw_page_lines=[dict(line) for line in lines]
        # Retry only detector-owned headers omitted by the page recognizer.
        # These are literal OCR proposals on bounded pixels, never semantic corrections.
        def overlap_area(a,b):
            return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
        for block in native_layout.get('blocks',[]):
            if block['type']!='running_header' or not block.get('geometry'):continue
            a,b,c,d=block['geometry'];box=[max(0,int(a)),max(0,int(b)),min(w,int(c+1)),min(h,int(d+1))]
            a,b,c,d=box
            if c<=a or d<=b:continue
            if any(line.get('text','').strip() and overlap_area(box,line['box'])/max(1,(c-a)*(d-b))>=.7 for line in lines):continue
            crop=cv2.imencode('.png',image[b:d,a:c])[1].tobytes()
            header_dep={**dep,'stage':'native_header_crop_retry_v1','crop_sha256':digest(crop),'locator':block['id']}
            retry=read_cache(root,header_dep)
            if retry is None:
                attempts=[]
                for border in (0,24):
                    pixels=image[b:d,a:c]
                    if border:pixels=cv2.copyMakeBorder(pixels,border,border,border,border,cv2.BORDER_CONSTANT,value=(255,255,255))
                    encoded=cv2.imencode('.png',pixels)[1].tobytes()
                    try:
                        page_metrics['ocr_calls']+=1
                        proposal=engine(encoded,{},request.get('ocr_config',{}))
                    except (RuntimeError,OSError,ValueError) as error:
                        proposal={'text':'','state':'unresolved','error':type(error).__name__}
                    attempts.append({'input_sha256':digest(encoded),'border_pixels':border,'proposal':proposal})
                    if len(proposal.get('text','').strip())>=2:break
                retry={'text':attempts[-1]['proposal'].get('text',''),'attempts':attempts,'state':'literal_OCR_proposal'}
                write_cache(root,header_dep,retry)
            else:page_metrics['ocr_cache_hits']+=1
            header_retries.append({'native_block':block['id'],'geometry':box,'crop_sha256':digest(crop),**retry})
            if retry['text'].strip():
                lines.append({'box':box,'text':retry['text'],'role':'running_header','orientation':'vertical',
                              'native_block':block['id'],'native_order':len(lines),'origin':'bounded_header_crop_retry'})
        # Keep NDL reading order and retain other material ink as unresolved.
        boxes=[line['box'] for line in lines]
        page_predictions=[engine.prediction(line['text']) for line in lines]
        covered=np.zeros_like(clean)
        for x0,y0,x1,y1 in boxes:covered[y0:y1,x0:x1]=255
        # Native illustration blocks remain explicit figures rather than hundreds
        # of spurious OCR snippets from their strokes.
        for block in native_layout.get('blocks',[]):
            if block.get('type')=='figure' and block.get('geometry'):
                a,b,c,d=[int(v) for v in block['geometry']]
                covered[max(0,b):min(h,d),max(0,a):min(w,c)]=255
        unexplained=cv2.bitwise_and(clean,cv2.bitwise_not(covered))
        context_kernel=cv2.getStructuringElement(cv2.MORPH_RECT,(3,max(gap,int(median*2))) if orientation=='vertical' else (max(gap,int(median*2)),3))
        missing,_=cv2.findContours(cv2.dilate(unexplained,context_kernel),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        for contour in missing:
            x0,y0,bw,bh=cv2.boundingRect(contour);x1=min(w,x0+bw);y1=min(h,y0+bh);box=[x0,y0,x1,y1]
            if cv2.countNonZero(unexplained[y0:y1,x0:x1])>=8:
                boxes.append(box);page_predictions.append({**engine.prediction(''),'reason':'material_ink_without_page_ocr'})
                covered[y0:y1,x0:x1]=255
        coverage_disposition={'method':backend+'_lines_plus_unexplained_contours','material_ink_pixels':cv2.countNonZero(clean),'covered_material_ink_pixels':cv2.countNonZero(cv2.bitwise_and(clean,covered)),'excluded':'area<3 or full-page frame components; residual groups<8 ink pixels'}
    limit=config.get('max_regions',512)
    if not isinstance(limit,int) or not 1<=limit<=2048:raise ValueError('max_regions must be 1..2048')
    if len(boxes)>limit:raise ValueError('Detected regions exceed bound; refine layout configuration')
    cache=Path(request.get('cache_dir',Path(__file__).resolve().parent/'cache'))
    source_sha=digest(raw);layout_sha=digest(canonical({'version':LAYOUT_VERSION,'opencv':cv2.__version__,'config':config,'engine':page_pin,'pdf':pdf,'page':request.get('page',0),'coordinate_transform':transforms}))
    unlocated=[{**item,'region_id':f"page:{request.get('page',0)}:unlocated:{i}",
                'identity':{'source_sha256':source_sha,'layout_sha256':layout_sha,'page':request.get('page',0),
                            'source_dimensions':[w,h],'coordinate_space':'rendered_pixels' if pdf else 'native_pixels'}}
               for i,item in enumerate(unlocated)]
    result=[]
    for i,box in enumerate(boxes):
        x0,y0,x1,y1=box
        data=cv2.imencode('.png',image[y0:y1,x0:x1])[1].tobytes();crop_sha=digest(data)
        target=cache/'crops'/crop_sha[:2]/(crop_sha+'.png')
        target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists():target.write_bytes(data)
        elif digest(target.read_bytes())!=crop_sha:raise ValueError('Corrupt crop cache')
        rid=f"page:{request.get('page',0)}:line:{i}"
        line=lines[i] if i<len(lines) else {}
        result.append({'region_id':rid,'text':page_predictions[i]['text'] if page_predictions else '','page_ocr':page_predictions[i] if page_predictions else None,'crop':str(target),'geometry':box,'orientation':line.get('orientation',orientation),'native_block':line.get('native_block'),'native_order':line.get('native_order',i),'role':line.get('role','unresolved_ink' if not line else 'text_line'),'style':config.get('style','unknown'),'origin':'raw_image','identity':{'source_sha256':source_sha,'crop_sha256':crop_sha,'layout_sha256':layout_sha,'page':request.get('page',0),'source_dimensions':[w,h],'coordinate_space':'rendered_pixels' if pdf else 'native_pixels'}})
    return result,{'route':'rendered_pdf' if pdf else 'raw_image','layout_version':LAYOUT_VERSION,'layout_sha256':layout_sha,'dimensions':[w,h],'coordinate_transform':transforms,'orientation':orientation,'native_layout':native_layout,'regions_detected':len(result),'unlocated_ocr_regions':unlocated,'unlocated_ocr_region_count':len(unlocated),'region_inventory_state':'requires_review' if unlocated else 'within_region_bound','blank':not bool(cv2.countNonZero(clean)),'accuracy_qualified':False,'page_ocr_metrics':page_metrics,'engine_pin':page_pin,'coverage_disposition':coverage_disposition,'original_page_OCR_lines':raw_page_lines,'header_crop_retries':header_retries}



def plate_witnesses(page, image):
    """Match positioned text to single plate views using the original's tone and paper gutters."""
    import re
    import numpy as np
    from PIL import Image

    w,h=page['dimensions']
    if image.size!=(w,h) or page.get('unit') not in ('px','native_px'):
        raise ValueError('Plate evidence needs the original pixel dimensions')
    thumb=image.convert('L')
    thumb.thumbnail((1000,1000),Image.Resampling.BILINEAR)
    gray=np.asarray(thumb,dtype=np.int16)
    sx,sy=thumb.width/w,thumb.height/h
    nodes=page['nodes']
    def bounds(box):
        return [round(v*(sx if i%2==0 else sy)) for i,v in enumerate(box)]
    # Reject broad scene crops and double views as final endpoints. They can still locate a drawing.
    views=[]
    for key,node in nodes.items():
        box=node.get('bbox')
        if not box or node['kind'] not in ('detection','picture') or node.get('context_window'):
            continue
        x,t,r,b=box
        if 0<=x<r<=w and 0<=t<b<=h and 0<r-x<=.20*w and b-t>=max(.13*h,1.65*(r-x)) and b-t<=.84*h:
            views.append((key,box))
    output=[]
    for key,node in nodes.items():
        if node['kind']!='line' or node.get('mode')!='vertical' or not node.get('bbox'):
            continue
        text=(node.get('text') or '').strip()
        if not re.fullmatch(r'[㐀-鿿々〓ぁ-ヿー〇]{2,24}',text):continue
        x,y,r,b=node['bbox']
        if not 0<=x<r<=w or not 0<=y<b<=h:continue
        cx=(x+r)/2
        near=[(k,v) for k,v in views if v[0]-.012*w<=cx<=v[2]+.012*w]
        if not near:continue
        inside=[(k,v) for k,v in near if v[0]<=cx<=v[2] and v[1]<=y and b<=v[3] and r-x<.90*(v[2]-v[0])]
        above=[(k,v) for k,v in near if -.012*h<=y-v[3]<=.04*h and b-y<=.1*h]
        # A label at the base of a photograph takes precedence over a larger detector enclosing both.
        pool=above or inside
        if not pool:continue
        role='caption' if above else 'inscription'
        if role=='caption' and any(n['kind']=='line' and (a:=n.get('bbox')) and a!=node['bbox']
                and 0<abs((a[0]+a[2])/2-cx)<2.15*(r-x) and min(b,a[3])-max(y,a[1])>.4*(b-y)
                for n in nodes.values()):continue
        _,guide=min(pool,key=lambda v:(abs((v[1][0]+v[1][2])/2-cx)/(v[1][2]-v[1][0]),-(v[1][3]-v[1][1])))
        left,top,right,bottom=bounds(guide)
        if role=='caption':bottom=min(bottom,round(y*sy))
        if bottom-top<.12*thumb.height:continue
        pad=round(thumb.width*.10);mid=round(cx*sx)
        lo=max(0,mid-pad);hi=min(thumb.width,mid+pad)
        a=top+round(.12*(bottom-top));z=bottom-round(.10*(bottom-top))
        band=gray[a:z,lo:hi]
        if band.size==0:continue
        paper=np.percentile(band,88,axis=1)[:,None]
        dark=paper-band
        # The same strip must show a stable extent at two foreground contrasts.
        intervals=[]
        for threshold in (17,28):
            density=(dark>threshold).mean(axis=0)
            occupied=np.convolve(density,np.ones(3)/3,mode='same')>.31
            stops=np.flatnonzero(np.diff(np.r_[False,occupied,False])).reshape(-1,2)
            hits=[(l+lo,u+lo) for l,u in stops if l>1 and u<len(occupied)-1 and
                  0.012*thumb.width<=u-l<=.12*thumb.width and l+lo-.006*thumb.width<=mid<=u+lo+.006*thumb.width]
            if len(hits)!=1:break
            intervals.append(hits[0])
        if len(intervals)!=2:continue
        l,u=intervals[0];l2,u2=intervals[1]
        if min(u,u2)-max(l,l2)<.70*max(u-l,u2-l2):continue
        if not l<=mid<=u:continue
        if role=='inscription':
            tx,ty,tr,tb=bounds(node['bbox'])
            if tr<=tx or tb<=ty:continue
            field=gray[ty:tb,tx:tr]
            if field.size==0 or np.mean(field<np.median(paper)-35)<.48:continue
        # Use a stored subject bound only when both sides agree with the original's observed strip.
        fits=[]
        for ident,v in pool:
            L,T,U,B=bounds(v);overlap=min(U,u)-max(L,l)
            if overlap>=.65*max(U-L,u-l) and min(B,bottom)-max(T,top)>.64*(bottom-top):
                fits.append((ident,v))
        if not fits:continue
        ident,v=max(fits,key=lambda kv:(nodes[kv[0]]['kind']=='picture',kv[1][3]-kv[1][1]))
        if role=='inscription' and not (v[0]<=cx<=v[2] and v[1]<=y and b<=v[3]):continue
        if role=='caption' and not (-.012*h<=y-v[3]<=.04*h):continue
        output.append(dict(line=key,picture=ident,role=role,text=text,line_bbox=node['bbox'],picture_bbox=v,
                           ink_interval=[round(l/sx),round(u/sx)],source=page['original'],scan=page['scan']))
    return output

def record_plate_review(register, page, candidate, original_path):
    """Record a caller-inspected OCR line and view in the edition's existing source register."""
    import hashlib
    import json
    from PIL import Image

    original = page['original']
    if register['original'] != original or candidate['source'] != original or candidate['scan'] != page['scan']:
        raise ValueError('Review refers to another frame')
    if candidate['role'] not in ('caption', 'inscription') or page.get('unit') not in ('px', 'native_px'):
        raise ValueError('Review needs a positioned caption or inscription')
    line, picture = candidate['line'], candidate['picture']
    text, view = page['nodes'][line], page['nodes'][picture]
    if text['kind'] != 'line' or view['kind'] not in ('picture','detection') or not candidate['text'].strip():
        raise ValueError('Unexpected review endpoints')
    if (text['text'], text['bbox'], view['bbox']) != (candidate['text'], candidate['line_bbox'], candidate['picture_bbox']):
        raise ValueError('Review differs from the selected OCR or bounds')
    with open(original_path, 'rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != original:
            raise ValueError('Original image hash differs')
        stream.seek(0)
        with Image.open(stream) as image:
            if list(image.size) != page['dimensions']:
                raise ValueError('Review dimensions differ')
            def crop_hash(box):
                x,y,r,b = map(round,box)
                if not (0 <= x < r <= image.width and 0 <= y < b <= image.height):
                    raise ValueError('Review exceeds original frame')
                return hashlib.sha256(image.crop((x,y,r,b)).convert('RGB').tobytes()).hexdigest()
            basis = 'Reviewed original plate; text RGB ' + crop_hash(text['bbox']) + ', view RGB ' + crop_hash(view['bbox'])
    fact = [line, candidate['role'] + '_picture', [picture], basis]
    if fact not in register['facts']:
        payload = json.dumps([register['register'], fact], separators=(',', ':'), ensure_ascii=False).encode()
        register['register'] = hashlib.sha256(payload).hexdigest()
        register['facts'].append(fact)
    return fact


def review_plate_page():
    """Propose plate pairs or attach inspected pairs to a new edition packet."""
    import argparse
    import gzip
    import hashlib
    import json
    from PIL import Image

    parser = argparse.ArgumentParser(description=review_plate_page.__doc__)
    parser.add_argument('graph', type=Path)
    parser.add_argument('scan', type=int)
    parser.add_argument('original', type=Path)
    parser.add_argument('--accepted', type=Path, help='JSON array containing just the inspected proposal rows')
    parser.add_argument('--packet', type=Path, help='Edition packet used to build this graph')
    parser.add_argument('--output', type=Path, help='Write the amended packet as a new JSON or JSON.gz file')
    args = parser.parse_args()
    if any((args.accepted, args.packet, args.output)) and not all((args.accepted, args.packet, args.output)):
        parser.error('Use --accepted, --packet and --output together')

    def read(path):
        opener = gzip.open if path.suffix == '.gz' else open
        with opener(path, 'rt', encoding='utf-8') as stream:
            return json.load(stream)

    graph = read(args.graph)
    pages = [p for p in graph['pages'] if p['scan'] == args.scan]
    if len(pages) != 1:
        parser.error('Scan must identify one frame')
    page, = pages
    with args.original.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != page['original']:
            parser.error('The supplied original differs from the graph')
        stream.seek(0)
        with Image.open(stream) as image:
            proposals = plate_witnesses(page, image)
    if not args.accepted:
        print(json.dumps(proposals, ensure_ascii=False))
        return
    packet = read(args.packet)
    registers = [r for p, r in zip(packet['pages'], packet['source_structure'], strict=True)
                 if p['scan'] == args.scan and p['original_sha256'] == r['original'] == page['original']]
    if len(registers) != 1 or registers[0]['register'] != page['register']:
        parser.error('Rebuild the graph from the current packet before applying this review')
    approved = read(args.accepted)
    if not isinstance(approved,list) or any(row not in proposals for row in approved):
        parser.error('Accepted rows must match complete proposals for this original')
    for row in sorted(approved, key=lambda r: (r['line'],r['picture'])):
        record_plate_review(registers[0],page,row,args.original)
    payload = canonical(packet)
    if args.output.suffix == '.gz':
        payload = gzip.compress(payload, mtime=0)
    import os
    from tempfile import NamedTemporaryFile
    with NamedTemporaryFile(dir=args.output.parent) as stream:
        stream.write(payload)
        stream.flush()
        os.link(stream.name, args.output)


if __name__ == '__main__':
    review_plate_page()


def reviewed_exterior(boxes, dimensions):
    """Make one rectilinear exterior from reviewed view and text rectangles."""
    import cv2
    import numpy as np

    width, height = dimensions
    scale = min(1., 800 / max(dimensions))
    w, h = int(np.ceil(width*scale)), int(np.ceil(height*scale))
    coverage = np.zeros((h, w), dtype=np.uint8)
    for x, y, u, v in boxes:
        left, top = int(x*scale), int(y*scale)
        right, bottom = min(w-1,int(np.ceil(u*scale))), min(h-1,int(np.ceil(v*scale)))
        cv2.rectangle(coverage,(left,top),(right,bottom),1,-1)
    active = np.flatnonzero(coverage.any(axis=1))
    first,last = int(active[0]),int(active[-1])+1
    bands = []
    stride = max(1,int(np.ceil((last-first)/15)))
    for top in range(first,last,stride):
        bottom = min(last,top+stride)
        ink = np.flatnonzero(coverage[top:bottom].any(axis=0))
        if ink.size:
            left,right = int(ink[0]),int(ink[-1])+1
        else:
            left,right = bands[-1][2:]
        if bands:
            prev_left,prev_right = bands[-1][2:]
            left,right = min(left,prev_right-1),max(right,prev_left+1)
        bands.append((top,bottom,left,right))
    raw = [(x,y) for a,b,_,x in bands for y in (a,b)]
    raw += [(x,y) for a,b,x,_ in reversed(bands) for y in (b,a)]
    outline = list(dict.fromkeys(raw))
    return [[min(width,round(x/scale,4)),min(height,round(y/scale,4))]
            for i,(x,y) in enumerate(outline) if not any(
                outline[i-1][axis]==outline[i][axis]==outline[(i+1)%len(outline)][axis] for axis in (0,1))]
