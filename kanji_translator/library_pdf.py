"""Render searchable English beside marked original pages."""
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


def export_pdf(root,path,packet,graph,*,paired=False):
    import pymupdf as pdf
    from .library_run import TEXT_NAMES,frames,_file_digest
    import itertools
    output=pdf.open()
    toc=[]
    latin=pdf.Font('helv')
    width,source_width,eng_x,size=1140,520,555,13
    for file,pages in itertools.groupby(packet['pages'],key=lambda p:p['file']):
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
                    outlined = [obj for obj in objects.values() if obj.get('outline')]
                    bounds = [frame([min(x for x,y in obj['outline']), min(y for x,y in obj['outline']),
                                     max(x for x,y in obj['outline']), max(y for x,y in obj['outline'])])
                              for obj in outlined]
                    placed = []
                    for obj, boundary in zip(outlined, bounds, strict=True):
                        points = [(14 + x*scale, 52 + y*scale) for x,y in obj['outline']]
                        shape = page.new_shape()
                        shape.draw_polyline(points)
                        shape.finish(color=(0,0,0), width=2.8, closePath=True)
                        shape.commit()
                        _annotations(page, boundary, obj['id'], obj['label']+'\n'+obj['basis'])
                        l,t,r,b = tuple(boundary)
                        label_width = latin.text_length(obj['id'], fontsize=9) + 8
                        for x,y in ((l,t-16), (l,b+3), (r+3,t), (l-label_width-3,t)):
                            label = pdf.Rect(x,y,x+label_width,y+13)
                            if source_frame.contains(label) and not any(label.intersects(box) for box in bounds+placed):
                                page.draw_rect(label, color=(0,0,0), fill=(1,1,1), width=.6)
                                page.insert_text((x+4,y+9.5),obj['id'],fontsize=9,color=INK)
                                placed.append(label)
                                break
                if paired:
                    original = output.new_page(width=source_width, height=source_height)
                    original.insert_image(original.rect, xref=photo)
                    toc.append([2, f"Scan {record['scan']} · original", original.number + 1])
    output.set_metadata({'title':packet['edition']+' · Source-linked reading'})
    output.set_toc(toc)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,suffix='.pdf') as f:
        temp=Path(f.name)
    try:
        output.save(temp,garbage=4,deflate=True)
        if not output.is_closed:output.close()
        with pdf.open(temp) as check:
            if len(check)!=len(packet['pages'])*(2 if paired else 1):
                raise ValueError('Wrong PDF page count')
            if paired:
                for i in range(0,len(check),2):
                    marked,original=check[i],check[i+1]
                    if (original.get_text() or original.get_drawings() or original.first_annot or
                            marked.get_images()[0][0]!=original.get_images()[0][0]):
                        raise ValueError('Original page must reuse its unmarked source image')
        temp.replace(path)
    finally:
        if not output.is_closed:output.close()
        temp.unlink(missing_ok=True)
