"""Render searchable English and preserve existing callout overlays when supplied."""
from collections import defaultdict
import io
from pathlib import Path
import re
import tempfile

INK=(.15,.16,.15)
MUTED=(.34,.38,.35)
RED=(.57,.08,.1)
PINK=(1,.9,.9)
GREEN=(.05,.34,.18)


def _lines(text, font, size, width):
    for paragraph in text.splitlines():
        line=[]
        length=0
        for word in paragraph.split():
            token=(' ' if line else '')+word
            span=font.text_length(token,fontsize=size)
            if line and length+span>width:
                yield line
                line=[];length=0;token=word
                span=font.text_length(token,fontsize=size)
            line.append(token);length+=span
        if line:yield line


def _jpeg(image):
    image=image.copy();image.thumbnail((1700,2200))
    with io.BytesIO() as stream:
        image.save(stream,'JPEG',quality=76,optimize=True)
        return stream.getvalue()


def _annotations(page, rect, title, text):
    a=page.add_rect_annot(rect)
    a.set_border(width=0)
    a.set_colors(stroke=[],fill=[])
    a.set_info(title=title,content=text)
    a.set_popup((20,45,500,460))
    a.set_open(False)
    a.set_flags(0)
    a.update()


def _draw_exteriors(page, objects, frame, source_frame, latin, protected=()):
    import pymupdf as pdf
    outlined = [obj for obj in objects if obj.get('outline')]
    bounds = [frame([min(x for x,y in obj['outline']), min(y for x,y in obj['outline']),
                     max(x for x,y in obj['outline']), max(y for x,y in obj['outline'])]) for obj in outlined]
    occupied = list(protected) + bounds
    for obj,boundary in zip(outlined,bounds,strict=True):
        points = [tuple(frame([x,y,x,y]))[:2] for x,y in obj['outline']]
        shape = page.new_shape()
        if not protected:
            shape.draw_polyline(points)
        else:
            for a,b in zip(points,points[1:]+points[:1],strict=True):
                axis = 0 if a[1]==b[1] else 1
                fixed = a[1-axis]
                spans = [sorted((a[axis],b[axis]))]
                for rect in protected:
                    if not rect[1-axis]-2 < fixed < rect[3-axis]+2:
                        continue
                    left,right = rect[axis]-2,rect[axis+2]+2
                    spans = [(u,v) for x,y in spans for u,v in ((x,min(left,y)),(max(right,x),y)) if u<v]
                for u,v in spans:
                    shape.draw_line((u,fixed) if axis==0 else (fixed,u),(v,fixed) if axis==0 else (fixed,v))
        if shape.draw_cont:
            shape.finish(color=(0,0,0), width=2.8, closePath=not protected)
            shape.commit()
        _annotations(page,boundary,obj['id'],obj['label']+'\n'+obj['basis'])
        l,t,r,b = tuple(boundary)
        label_width = latin.text_length(obj['id'],fontsize=9)+8
        for x,y in ((l,t-16),(l,b+3),(r+3,t),(l-label_width-3,t)):
            label = pdf.Rect(x,y,x+label_width,y+13)
            if source_frame.contains(label) and not any(label.intersects(box) for box in occupied):
                page.draw_rect(label,color=(0,0,0),fill=(1,1,1),width=.6)
                page.insert_text((x+4,y+9.5),obj['id'],fontsize=9,color=INK)
                occupied.append(label)
                break


def _master_pages(root, packet, output, toc, master, paired):
    """Retain the master's callouts and append source-reviewed summaries below."""
    import itertools
    import numpy as np
    import pymupdf as pdf
    from PIL import Image
    from .library_run import frames, _file_digest

    font=pdf.Font('cjk')
    with pdf.open(master) as previous:
        if len(previous)!=len(packet['pages']):
            raise ValueError('Callout master needs one page per source scan')
        for file,pages in itertools.groupby(packet['pages'],key=lambda p: p['file']):
            pages=list(pages)
            if _file_digest(root/file)!=pages[0]['source']:
                raise ValueError(f'Original changed before PDF generation: {file}')
            with frames(root/file,pages[0]['dpi']) as images:
                for record,(index,image,_) in zip(pages,images,strict=True):
                    i=record['scan']-1
                    photo_page=previous[i]
                    frame=photo_page.rect
                    pictures=photo_page.get_image_info(xrefs=True)
                    if (index!=record['file_page'] or photo_page.rotation or photo_page.cropbox!=photo_page.mediabox or
                        len(pictures)!=1 or
                        not pictures[0]['xref'] or any(abs(a-b)>.5 for a,b in zip(pictures[0]['bbox'],frame,strict=True))):
                        raise ValueError(f'Callout master needs one full-page source image on scan {i+1}')
                    picture=pictures[0]
                    matrix=picture['transform']
                    if matrix[0]<=0 or matrix[3]<=0 or abs(matrix[1])+abs(matrix[2])>.1:
                        raise ValueError(f'Callout master image is rotated or reflected on scan {i+1}')
                    with Image.open(io.BytesIO(previous.extract_image(picture['xref'])['image'])) as embedded:
                        a=np.asarray(image.convert('L').resize((192,192)),dtype=np.int16)
                        b=np.asarray(embedded.convert('L').resize((192,192)),dtype=np.int16)
                        error=np.abs(a-b)
                        if (abs(frame.width/frame.height-image.width/image.height)>.006 or
                            error.mean()>2.5 or error.reshape(12,16,12,16).mean(axis=(1,3)).max()>9):
                            raise ValueError(f'Callout master image does not match source scan {i+1}')
                    output.insert_pdf(previous,from_page=i,to_page=i,final=int(i==len(previous)-1))
                    page=output[-1]
                    image_ref=page.get_image_info(xrefs=True)[0]['xref']
                    protected=[pdf.Rect(line[:4]) for line in page.get_text('blocks') if line[-1]==0]
                    protected.extend(a.rect for a in page.annots())
                    objects=record.get('object_groups',[])
                    if objects:
                        paragraphs=[]
                        for obj in objects:
                            content=obj.get('summary') or ' '.join(block['english'] for block in record['translation']
                                                                  if obj['id'] in block.get('owners',[]))
                            lines=list(_lines(content,font,12,frame.width-32))
                            paragraphs.append((obj,lines))
                        extra=54+sum(26+16*len(lines) for _,lines in paragraphs)
                        media=page.mediabox
                        page.set_mediabox(pdf.Rect(media.x0,media.y0-extra,media.x1,media.y1))
                        y=frame.height+24
                        page.insert_text((16,y),'Reviewed object summaries',fontname='japan',fontsize=16)
                        y+=22
                        for obj,lines in paragraphs:
                            page.insert_text((16,y),obj['id'],fontname='japan',fontsize=13)
                            for line in lines:
                                y+=16
                                page.insert_text((16,y),''.join(line),fontname='japan',fontsize=12)
                            y+=26
                        sx,sy=frame.width/image.width,frame.height/image.height
                        def to_frame(box):
                            x,y,u,v=box
                            return pdf.Rect(x*sx,y*sy,u*sx,v*sy)
                        _draw_exteriors(page,objects,to_frame,frame,font,protected)
                    toc.append([1,f'Scan {i+1}',page.number+1])
                    if paired:
                        original=output.new_page(width=frame.width,height=frame.height)
                        original.insert_image(original.rect,xref=image_ref,keep_proportion=False)
                        toc.append([2,f'Scan {i+1} · original',original.number+1])


def _inline_pages(root, packet, output, toc, paired):
    """Put callouts on the original image and use one reading per reviewed object."""
    import itertools
    import pymupdf as pdf
    from .library_run import frames, _file_digest, digest, TEXT_NAMES

    font=pdf.Font('cjk')
    width=1200
    for file,pages in itertools.groupby(packet['pages'],key=lambda page:page['file']):
        pages=list(pages)
        if _file_digest(root/file)!=pages[0]['source']:
            raise ValueError('Original changed before PDF generation')
        with frames(root/file,pages[0]['dpi']) as scans:
            for record,(index,image,_) in zip(pages,scans,strict=True):
                if index!=record['file_page'] or digest(image.tobytes())!=record['raster_sha256']:
                    raise ValueError('Review image does not match the source raster')
                objects=record.get('object_groups',[])
                blocks=record['translation']
                regions={r['id']:r for r in record['regions']}
                height=width*image.height/image.width
                source_frame=pdf.Rect(0,0,width,height)
                scale=width/image.width
                def frame(box):
                    return pdf.Rect(*(value*scale for value in box))

                summaries=[]
                for obj in objects:
                    text=obj.get('summary') or ' '.join(
                        b['english'] for b in blocks if b.get('owners')==[obj['id']])
                    if not text:
                        text='Related text is shared. See the callout on the scan.'
                    summaries.append((obj,list(_lines(text,font,15,width-72))))
                extra=24+sum(42+20*len(lines) for _,lines in summaries)
                page=output.new_page(width=width,height=height+(extra if summaries else 0))
                ref=page.insert_image(source_frame,stream=_jpeg(image),keep_proportion=False)
                source_boxes={rid:frame(r['bbox']) for rid,r in regions.items()}
                occupied=[]
                for block in blocks:
                    anchor=pdf.Rect()
                    for rid in block['regions']:
                        anchor|=source_boxes[rid]
                    alternatives=[' '.join((label,TEXT_NAMES[option['reader']],option['english']))
                                  for alt in block.get('alternatives',[])
                                  for label,option in zip('AB',alt['options'],strict=True)]
                    lines=[(''.join(line),14,INK) for line in _lines(block['english'],font,14,239)]
                    lines += [(''.join(line),11,RED) for value in alternatives for line in _lines(value,font,11,239)]
                    label_w=max(font.text_length(t,fontsize=sz) for t,sz,color in lines)+12
                    label_h=sum(sz+4 for _,sz,_ in lines)+6
                    offsets=[0]+[direction*step for step in range(15,round(height),15) for direction in (1,-1)]
                    lefts=(anchor.x1+7,anchor.x0-label_w-7,0,width-label_w)
                    label=next((candidate for dy in offsets for left in lefts
                                for candidate in (pdf.Rect(left,anchor.y0+dy,left+label_w,anchor.y0+dy+label_h),)
                                if source_frame.contains(candidate) and not candidate.intersects(anchor)
                                and not any(candidate.intersects(box) for box in occupied)),None)
                    if label is None:
                        raise ValueError(f"Callouts do not fit on scan {record['scan']}; use smaller review blocks")
                    occupied.append(label)
                    page.draw_line(anchor.tl,label.tl,color=MUTED,width=.5)
                    page.draw_rect(label,fill=(1,1,1),color=MUTED,width=.55)
                    y=label.y0+3
                    for text,size,color in lines:
                        y+=size+4
                        page.insert_text((label.x0+6,y-2),text,fontname='japan',fontsize=size,color=color)
                    status={'standalone':'Standalone note','unresolved':'Owner unresolved'}
                    body=block['english']+'\n'+status.get(block.get('ownership'),'')
                    for rid in block['regions']:
                        body+='\n\n'+rid+'\n'+'\n'.join(f'{TEXT_NAMES.get(k,k)}  {v}' for k,v in regions[rid]['readings'].items())
                    _annotations(page,label,'English callout',body)
                _draw_exteriors(page,objects,frame,source_frame,font,occupied)
                y=height+25
                for obj,lines in summaries:
                    page.draw_line((26,y-15),(1174,y-15),color=MUTED,width=.55)
                    page.insert_text((26,y+3),obj['label'],fontname='japan',fontsize=18,color=INK)
                    y+=23
                    for line in lines:
                        page.insert_text((26,y),''.join(line),fontname='japan',fontsize=15,color=INK)
                        y+=20
                    y+=19
                scan=record['scan']
                toc.append([1,f'Scan {scan}',page.number+1])
                if paired:
                    original=output.new_page(width=width,height=height)
                    original.insert_image(original.rect,xref=ref,keep_proportion=False)
                    toc.append([2,f'Scan {scan} · original',original.number+1])


def export_pdf(root,path,packet,graph,*,paired=False,master=None,inline=False):
    import pymupdf as pdf
    from .library_run import TEXT_NAMES,frames,_file_digest
    import itertools
    output=pdf.open()
    toc=[]
    latin=pdf.Font('helv')
    width,source_width,eng_x,size=1140,520,555,13
    if inline and master is not None:
        raise ValueError('Choose inline callouts or an existing callout master')
    if inline:
        _inline_pages(root,packet,output,toc,paired)
    if master is not None:
        _master_pages(root,packet,output,toc,master,paired)
    for file,pages in itertools.groupby(packet['pages'] if master is None and not inline else (),key=lambda p:p['file']):
        pages=list(pages)
        if _file_digest(root/file)!=pages[0]['source']:
            raise ValueError(f'Original changed before PDF generation: {file}')
        with frames(root/file,pages[0]['dpi']) as scans:
            for record,(index,image,_) in zip(pages,scans,strict=True):
                if index!=record['file_page']:raise ValueError('Source page order changed')
                scale=source_width/image.width
                source_height=image.height*scale
                byid={r['id']:r for r in record['regions']}
                boxes=[]
                objects = {obj['id']: obj for obj in record.get('object_groups', [])}
                grouped = bool(objects)
                blocks = record['translation']
                if grouped:
                    order = {ident: i for i, ident in enumerate(objects)}
                    def group_order(block):
                        owners = block.get('owners', [])
                        return order[owners[0]] if len(owners) == 1 else len(order)
                    blocks = sorted(blocks, key=group_order)
                for block in blocks:
                    lines=list(_lines(block['english'],latin,size,width-eng_x-32))
                    byword={a['word']:a for a in block.get('alternatives',[])}
                    notes=[]
                    for item in byword.values():
                        for label,option in zip('AB',item['options'],strict=True):
                            notes.append(f"{label}  {TEXT_NAMES[option['reader']]} — {option['english']}")
                    note_lines=[line for n in notes for line in _lines(n,latin,11,width-eng_x-35)]
                    height=max(39,26+len(lines)*17+len(note_lines)*15)
                    boxes.append((block,lines,byword,note_lines,height))
                total=sum(row[-1]+8 for row in boxes)
                page=output.new_page(width=width,height=84+max(source_height,total))
                toc.append([1,f"Scan {record['scan']}",page.number+1])
                page.insert_text((14,22),f"Scan {record['scan']} · {file} · page {index}",fontname='japan',fontsize=12,color=INK)
                directions = ('Black outlines mark reviewed objects. English at right identifies the object groups.' if grouped
                              else 'Original at left. Match the numbers to English at right. Open a rectangle for readings.')
                page.insert_text((14,41),directions,fontsize=11,color=MUTED)
                source_frame = pdf.Rect(14,52,14+source_width,52+source_height)
                photo = page.insert_image(source_frame,stream=_jpeg(image))
                def frame(box):
                    x,y,u,v=box
                    return pdf.Rect(14+x*scale,52+y*scale,14+u*scale,52+v*scale)
                y=52
                groups=defaultdict(list)
                for i,(block,lines,byword,notes,height) in enumerate(boxes,1):
                    rect=pdf.Rect(eng_x,y,width-14,y+height)
                    page.draw_rect(rect,color=MUTED,fill=(1,1,1),width=.6)
                    owners = block.get('owners', [])
                    heading = 'English draft' if block['state'] == 'draft' else 'English'
                    if owners:
                        heading = ' / '.join(owners)
                    elif block.get('ownership') or grouped:
                        status = {'standalone': 'Standalone note', 'unresolved': 'Object unresolved'}
                        heading += ' | ' + status.get(block.get('ownership'), 'Object unassigned')
                    page.insert_text((eng_x+8,y+15),f'{i}   {heading}',fontsize=10,color=MUTED)
                    for j,line in enumerate(lines):
                        xx=eng_x+9
                        for token in line:
                            red=token.strip().strip('.,;:!?()[]“”') in byword
                            page.insert_text((xx,y+31+j*17),token,fontsize=size,color=RED if red else INK)
                            xx+=latin.text_length(token,fontsize=size)
                    for j,line in enumerate(notes):
                        page.insert_text((eng_x+9,y+33+17*len(lines)+j*15),''.join(line),fontsize=11,color=RED)
                    content=block['english']
                    if owners:
                        content+='\n\nObject membership: '+block['ownership_basis']
                        for owner in owners:
                            content+=f"\n{owner} — {objects[owner]['label']}"
                    if grouped:
                        for rid in block['regions']:
                            region=byid[rid]
                            content+='\n\n'+rid+'  '+str(region['bbox'])
                            content+='\n'+'\n'.join(f"{TEXT_NAMES.get(k,k)}  {v or '—'}" for k,v in region['readings'].items())
                    for item in byword.values():
                        for option in item['options']:
                            content+=f"\n{TEXT_NAMES[option['reader']]}  {option['japanese']}  {option['english']}  {option['basis']}"
                    _annotations(page,rect,f'English block {i}',content)
                    anchor=pdf.Rect()
                    for rid in block['regions']:
                        anchor|=frame(byid[rid]['bbox'])
                        groups[rid].append(i)
                    if not grouped:
                        for item in byword.values():
                            disputed=frame(byid[item['region']]['bbox'])
                            page.draw_rect(disputed,color=RED,fill=PINK,fill_opacity=.23,width=.7)
                        x0,y0=anchor.x0,max(52,anchor.y0-14)
                        page.draw_rect(pdf.Rect(x0,y0,x0+22,y0+14),fill=(1,1,1),color=MUTED,width=.6)
                        page.insert_text((x0+2,y0+10),str(i),fontsize=9,color=INK)
                    y+=height+8
                for region in (() if grouped else record['regions']):
                    rect=frame(region['bbox'])
                    states=region['readings']
                    local=[states.get(k,'').strip() for k in ('koten','honkoku','ndl_print_100')]
                    strict=bool(local[0]) and len(set(local))==1
                    page.draw_rect(rect,color=GREEN if strict else MUTED,width=.48)
                    content='\n'.join(f"{TEXT_NAMES.get(k,k)}  {v or '—'}" for k,v in states.items())
                    if groups[region['id']]:content+='\nEnglish block '+', '.join(map(str,groups[region['id']]))
                    _annotations(page,rect,region['id'],content)
                if not boxes:
                    page.insert_text((eng_x,y+15),'Open the rectangles for Japanese readings. English is pending.',fontsize=12,color=MUTED)
                # Draw reviewed exteriors last, after composing the grouped English.
                if grouped:
                    _draw_exteriors(page,objects.values(),frame,source_frame,latin)
                if paired:
                    original = output.new_page(width=source_width, height=source_height)
                    original.insert_image(original.rect, xref=photo)
                    toc.append([2, f"Scan {record['scan']} · original", original.number + 1])
    output.set_metadata({'title':packet['edition']+' · Source-linked reading'})
    output.set_toc(toc)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,suffix='.pdf') as f:
        temp=Path(f.name)
    try:
        output.save(temp,garbage=4,deflate=True,use_objstms=1,no_new_id=True)
        if not output.is_closed:output.close()
        with pdf.open(temp) as check:
            if len(check)!=len(packet['pages'])*(2 if paired else 1):
                raise ValueError('Wrong PDF page count')
            if paired:
                for i in range(0,len(check),2):
                    marked,original=check[i],check[i+1]
                    if (original.get_text() or original.get_drawings() or original.first_annot or
                            marked.get_image_info(xrefs=True)[0]['xref']!=original.get_image_info(xrefs=True)[0]['xref']):
                        raise ValueError('Original page must reuse its unmarked source image')
        temp.replace(path)
    finally:
        if not output.is_closed:output.close()
        temp.unlink(missing_ok=True)


def replay_edition(root, output, bundle_path=None):
    """Reinsert checksum-matched originals into a frozen, source-free reviewed layer."""
    import base64
    from concurrent.futures import ThreadPoolExecutor
    import gzip
    from importlib.resources import files
    import json
    import pymupdf as pdf
    from PIL import Image
    from .library_run import IMAGE_TYPES, _file_digest, digest, json_bytes, write

    resource = bundle_path or files('kanji_translator').joinpath('resources','umetada_replay.json.gz')
    bundle = json.loads(gzip.decompress(resource.read_bytes()))
    if bundle.get('schema')!='koshirai-edition-replay-v1':
        raise ValueError('Unknown edition replay format')
    layer=base64.b64decode(bundle.pop('layer'),validate=True)
    if digest(layer)!=bundle['layer_sha256']:
        raise ValueError('Reviewed layer checksum failed')
    frames=bundle['pages']
    if [row['scan'] for row in frames]!=list(range(1,len(frames)+1)):
        raise ValueError('Reviewed scans must be consecutive')
    wanted={row['source_sha256'] for row in frames}
    originals={}
    for path in sorted(root.rglob('*')):
        if path.is_file() and path.suffix.lower() in IMAGE_TYPES:
            value=_file_digest(path)
            if value in wanted:
                originals[value]=path
    if missing:=wanted-originals.keys():
        numbers=[str(r['scan']) for r in frames if r['source_sha256'] in missing]
        raise ValueError('Original image checksum missing for scans '+', '.join(numbers))

    def prepare(row):
        with Image.open(originals[row['source_sha256']]) as raw:
            if list(raw.size)!=row['raw_size']:
                raise ValueError(f'Original dimensions changed on scan {row["scan"]}')
            display=raw.convert('RGB').resize(tuple(row['size']),Image.Resampling.LANCZOS)
        with io.BytesIO() as stream:
            display.save(stream,'JPEG',quality=row['quality'],optimize=True,subsampling=2)
            jpeg=stream.getvalue()
        if digest(jpeg)!=row['jpeg_sha256']:
            raise ValueError(f'JPEG replay mismatch on scan {row["scan"]}. Use the pinned Pillow environment.')
        return jpeg

    if output.resolve().is_relative_to(root.resolve()):
        raise ValueError('Choose an output directory outside the original scans')
    with pdf.open(stream=layer,filetype='pdf') as doc, ThreadPoolExecutor(max_workers=3) as pool:
        if len(doc)!=len(frames)*2 or doc.embfile_names():
            raise ValueError('Invalid reviewed overlay template')
        for row,jpeg in zip(frames,pool.map(prepare,frames),strict=True):
            index=(row['scan']-1)*2
            images=doc[index].get_images()
            if len(images)!=1 or images[0][2:4]!=(1,1) or images!=doc[index+1].get_images():
                raise ValueError(f'Wrong image placeholder on scan {row["scan"]}')
            ref=images[0][0]
            doc.update_object(ref,row['pdf_image'])
            doc.update_stream(ref,jpeg,compress=False)
            doc.xref_set_key(ref,'Filter','/DCTDecode')
        output.mkdir(parents=True,exist_ok=True)
        write(output/'reading.pdf',doc.tobytes(garbage=0,deflate=True,no_new_id=True))
        for row in frames:
            del row['pdf_image']
        write(output/'observations.json',json_bytes(bundle))
