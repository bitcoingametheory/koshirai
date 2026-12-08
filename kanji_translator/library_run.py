"""Turn local editions into coordinate-linked observations, graphs and reading PDFs."""
from contextlib import contextmanager
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.request import Request, urlopen

from .data_paths import data_dir, external
from .scan_folder import natural

IMAGE_TYPES = {'.jpg','.jpeg','.png','.tif','.tiff'}
TEXT_NAMES = {'koten':'Koten','honkoku':'Honkoku','ndl_print_100':'NDLOCR-Lite','miwo':'Miwo'}
REVIEW_STATES = {'draft','reviewed'}


def digest(value):
    return hashlib.sha256(value).hexdigest()


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode() + b'\n'


def write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temporary=Path(f.name)
        f.write(data)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def editions(folder):
    supported = IMAGE_TYPES | {'.pdf'}
    loose = []
    for entry in sorted(folder.iterdir(),key=natural):
        if entry.is_dir():
            children=sorted((p for p in entry.rglob('*') if p.is_file() and p.suffix.lower() in supported), key=natural)
            if children:yield entry.name,children
        elif entry.suffix.lower()=='.pdf':
            yield entry.stem,[entry]
        elif entry.suffix.lower() in IMAGE_TYPES:
            loose.append(entry)
    if loose:yield folder.name,loose


@contextmanager
def frames(path, dpi):
    from PIL import Image,ImageOps,ImageSequence
    if path.suffix.lower() == '.pdf':
        import pymupdf
        with pymupdf.open(path) as doc:
            def pages():
                for page in doc:
                    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
                    image = Image.frombytes('RGB', (pix.width,pix.height), pix.samples)
                    # PyMuPDF text rectangles are in unrotated PDF coordinates.
                    scale_x=pix.width/page.rect.width
                    scale_y=pix.height/page.rect.height
                    native=[]
                    for block in page.get_text('dict',flags=pymupdf.TEXTFLAGS_TEXT)['blocks']:
                        for line in block.get('lines',[]):
                            text=''.join(s['text'] for s in line['spans'])
                            if not text.strip():continue
                            rect=pymupdf.Rect(line['bbox'])*page.rotation_matrix
                            bounds=[max(0,math.floor(rect.x0*scale_x)),max(0,math.floor(rect.y0*scale_y)),
                                    min(pix.width,math.ceil(rect.x1*scale_x)),min(pix.height,math.ceil(rect.y1*scale_y))]
                            if bounds[2]>bounds[0] and bounds[3]>bounds[1]:
                                native.append({'text':text,'bbox':bounds})
                    yield page.number+1,image,native
            yield pages()
    else:
        with Image.open(path) as source:
            yield ((i,ImageOps.exif_transpose(frame).convert('RGB'),[]) for i,frame in enumerate(ImageSequence.Iterator(source),1))


def _mode(box):
    return 'vertical' if box[3]-box[1]>1.6*(box[2]-box[0]) else 'horizontal'


def provisional(readings, script):
    preferred=('koten','honkoku','ndl_print_100') if script=='historical' else ('ndl_print_100','koten','honkoku')
    return next(((readings[n],n) for n in preferred if readings.get(n,'').strip()), ('',''))


def _miwo_lines(export, image, regions):
    sw,sh=export['dimensions']
    assigned={r['id']:[] for r in regions}
    unmatched=[];ambiguous=[]
    for item in export['characters']:
        a,b=item['center']
        cx=a*image.width/sw;cy=b*image.height/sh
        hits=[r['id'] for r in regions if r['bbox'][0]<=cx<r['bbox'][2] and r['bbox'][1]<=cy<r['bbox'][3]]
        if len(hits)==1:assigned[hits[0]].append(item)
        elif hits:ambiguous.append(item['index'])
        else:unmatched.append(item['index'])
    for region in regions:
        nearby=assigned[region['id']]
        if nearby and len({r['line'] for r in nearby})==1:
            region['readings']['miwo']=''.join(r['text'] for r in nearby)
        elif nearby:ambiguous.extend(r['index'] for r in nearby)
    export.update(unmatched=unmatched,ambiguous=ambiguous)


def locate(image,native,detect,read,script):
    boxes=native or list(detect(image))
    regions=[]
    seen=set()
    for item in boxes:
        b=item['bbox']
        if tuple(b) in seen or not (0<=b[0]<b[2]<=image.width and 0<=b[1]<b[3]<=image.height):
            continue
        seen.add(tuple(b))
        crop=image.crop(b)
        signature=digest(json_bytes(crop.size)+crop.tobytes())
        if native:
            readings={'native':item['text']}
            chosen=item['text'],'native'
            result={}
        else:
            result=read(crop)
            readings=result['texts']
            chosen=provisional(readings,script)
        region={'id':f'L{len(regions)+1:04d}','kind':'line','font':'','bbox':b,'mode':_mode(b),
                'text':chosen[0],'reader':chosen[1],'crop_sha256':signature,'readings':readings,
                'transcription_state':'native' if native else 'proposal'}
        if item.get('polygon'):region['polygon']=item['polygon']
        if result:region['honkoku_markup']=result['honkoku_markup'];region['honkoku_ended']=result['honkoku_ended']
        regions.append(region)
    return regions


def validate_review(page, review):
    """Attach only source-bound English and explicitly reviewed alternative readings."""
    if review['source_sha256']!=page['source'] or review['file_page']!=page['file_page']:
        raise ValueError('Translation review points to a different source page')
    regions={r['id']:r for r in page['regions']}
    taken=set()
    for group in review['blocks']:
        ids=group['regions']
        if (not isinstance(ids,list) or not ids or len(set(ids))!=len(ids) or taken.intersection(ids)
                or any(regions[i]['crop_sha256']!=group['crops'][i] for i in ids)
                or not isinstance(group['english'],str) or not group['english'].strip()
                or group['state'] not in REVIEW_STATES):
            raise ValueError('Translation block has invalid or stale evidence')
        taken.update(ids)
        for alt in group.get('alternatives',[]):
            if group['state']!='reviewed' or not isinstance(alt['options'],list) or len(alt['options'])!=2:
                raise ValueError('A/B alternatives require a reviewed translation and exactly two options')
            target=regions[alt['region']]
            if alt['region'] not in ids or alt['word'] not in group['english'] or not alt['word'].strip():
                raise ValueError('Alternative is not linked to the translated block')
            for option in alt['options']:
                text=option['japanese']
                if (not text.strip() or not option['english'].strip() or
                    option['reader'] not in TEXT_NAMES or text not in target['readings'].get(option['reader'],'') or not option['basis'].strip()):
                    raise ValueError('Alternative needs literal reader support and a review basis')
            left,right=alt['options']
            if left['japanese']==right['japanese'] or left['english'].casefold()==right['english'].casefold():
                raise ValueError('Alternatives must change the translation')
    return review['blocks']


def review_objects(page, review):
    """Bind source-reviewed text groups before accepting exterior geometry."""
    items = review.get('object_groups', [])
    if not isinstance(items, list):
        raise ValueError('Object groups must be a list')
    objects = {}
    view_boxes = {}
    for obj in items:
        if not isinstance(obj, dict):
            raise ValueError('Each object group must be a record')
        ident = obj.get('id')
        if (not isinstance(ident, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,24}', ident)
                or ident in objects or any(not isinstance(obj.get(k), str) or not obj[k].strip()
                                            for k in ('label', 'basis'))):
            raise ValueError('Each object group needs a distinct ID, label and evidence basis')
        if 'summary' in obj and (not isinstance(obj['summary'],str) or not obj['summary'].strip()):
            raise ValueError('An object summary must contain reviewed text')
        objects[ident] = dict(obj)
        if 'views' not in obj:
            continue
        if not page.get('raster_sha256') or review.get('raster_sha256')!=page['raster_sha256']:
            raise ValueError('Object views need the reviewed raster hash')
        views = obj['views']
        if not isinstance(views,list) or not views:
            raise ValueError('Object views must be a nonempty list')
        width,height=page['dimensions']
        boxes=[]
        for view in views:
            box=view.get('bbox') if isinstance(view,dict) else None
            if (not isinstance(box,list) or len(box)!=4 or
                any(type(v) not in (int,float) or not math.isfinite(v) for v in box) or
                not (0<=box[0]<box[2]<=width and 0<=box[1]<box[3]<=height) or
                not isinstance(view.get('basis'),str) or not view['basis'].strip()):
                raise ValueError('Each view needs a source rectangle and visual evidence')
            if any(box==prior for seen in view_boxes.values() for prior in seen) or box in boxes:
                raise ValueError('A source view cannot be assigned twice')
            boxes.append(box)
        view_boxes[ident]=boxes

    nodes = {}
    regions = {region['id']: region for region in page['regions']}
    facts = []
    used = set()
    exclusive = {ident: [] for ident in objects}
    for block in page['translation']:
        owners = block.get('owners', [])
        disposition = block.get('ownership')
        if not isinstance(owners, list) or any(not isinstance(i, str) or i not in objects for i in owners):
            raise ValueError('Object membership requires a list of known owners')
        if disposition not in (None, 'standalone', 'unresolved') or (owners and disposition is not None):
            raise ValueError('Use standalone or unresolved only for unassigned text')
        if not owners and disposition != 'unresolved':
            continue
        basis = block.get('ownership_basis', '')
        if owners and (block['state'] != 'reviewed' or len(set(owners)) != len(owners) or
                       not isinstance(basis, str) or not basis.strip()):
            raise ValueError('Object membership requires source-reviewed text, known owners and a basis')
        used.update(owners)
        if len(owners)==1:
            exclusive[owners[0]].extend(regions[rid]['bbox'] for rid in block['regions'])
        targets = ['reviewed-object/' + i for i in owners]
        for region in block['regions']:
            key = 'line/' + region
            if not regions[region]['text'].strip():
                nodes[key] = {'kind': 'line', 'role': 'reviewed crop', 'bbox': regions[region]['bbox']}
            facts.append([key, 'note_picture', targets, basis if owners else ''])
    geometry_only={ident for ident in view_boxes if objects[ident].get('summary')}
    if used | geometry_only != set(objects):
        raise ValueError('Review the text membership of every object before outlining it')

    for ident, obj in objects.items():
        node = {'kind': 'image', 'role': 'reviewed object', 'text': obj['label'],
                'geometry_review': obj['basis']}
        if 'summary' in obj:
            node['english_summary'] = obj['summary']
        outline = obj.get('outline')
        if ident in view_boxes:
            from .image_regions import reviewed_exterior
            import cv2
            import numpy as np

            all_boxes = view_boxes[ident]+exclusive[ident]
            if outline is None:
                outline = reviewed_exterior(all_boxes,page['dimensions'])
                obj['outline'] = outline
            checked_outline(outline,page['dimensions'])
            contour=np.asarray(outline,dtype=np.float32)
            if any(cv2.pointPolygonTest(contour,(x,y),True)<-.02
                   for a,b,c,d in all_boxes for x,y in ((a,b),(a,d),(c,b),(c,d))):
                raise ValueError('An object exterior must contain each assigned view and exclusive text rectangle')
            if any(cv2.pointPolygonTest(contour,((a+c)/2,(b+d)/2),False)>0
                   for owner,boxes in view_boxes.items() if owner!=ident for a,b,c,d in boxes):
                raise ValueError('An exterior contains another object view; supply a reviewed outline')
            node['views'] = obj['views']
            for j,view in enumerate(obj['views'],1):
                key=f'reviewed-view/{ident}/{j}'
                nodes[key]={'kind':'image','role':'reviewed object view','bbox':view['bbox'],
                            'text':'','geometry_review':view['basis']}
                facts.append([key,'view_object',['reviewed-object/'+ident],view['basis']])
        if outline is not None:
            node['bbox'] = checked_outline(outline, page['dimensions'])
        nodes['reviewed-object/' + ident] = node
    if items:
        page['object_groups'] = list(objects.values())
    if facts or nodes:
        page['source_structure'] = {'original': page['source'], 'nodes': nodes, 'facts': facts}


def checked_outline(outline, dimensions):
    """Require a simple, closed exterior described by axis-aligned vertices."""
    width, height = dimensions
    if (not isinstance(outline, list) or not 4 <= len(outline) <= 64 or
        any(not isinstance(p, list) or len(p) != 2 or
            any(type(q) not in (int, float) or not math.isfinite(q) for q in p) or
            not (0 <= p[0] <= width and 0 <= p[1] <= height) for p in outline)):
        raise ValueError('Outline vertices must be on the reviewed source image')
    if len(set(map(tuple, outline))) != len(outline):
        raise ValueError('Outline vertices must be unique; the renderer closes the path')
    spans = list(zip(outline, outline[1:] + outline[:1], strict=True))
    for a, b in spans:
        if (a[0] == b[0]) == (a[1] == b[1]):
            raise ValueError('Use an axis-aligned rectangle or exterior polygon')
    for i, (a, b) in enumerate(spans):
        for j, (c, d) in enumerate(spans[i+1:], i+1):
            if j == i+1 or (i == 0 and j == len(spans)-1):
                continue
            if all(max(min(a[t], b[t]), min(c[t], d[t])) <=
                   min(max(a[t], b[t]), max(c[t], d[t])) for t in (0, 1)):
                raise ValueError('Exterior outline must not cross or touch itself')
    x, y = zip(*outline)
    if min(x) == max(x) or min(y) == max(y):
        raise ValueError('Outline must enclose an area')
    return [min(x), min(y), max(x), max(y)]


def draft(page, order, model):
    """Local-only generation. The JSON records remain drafts until reviewed."""
    groups=[]
    byid={r['id']:r for r in page['regions']}
    ordered=[byid[k] for k in order if k in byid and byid[k]['text'].strip()]
    for n in range(0,len(ordered),12):
        rows=ordered[n:n+12]
        payload={'model':model,'stream':False,'options':{'temperature':0,'num_predict':2300},
                 'prompt':('Translate these Japanese lines in order into ordinary English. Preserve names, numbers, and uncertainty. '
                           'Join sentences split across lines. Use […] for gaps. Give English only. '
                           'Use the other machine readings only as evidence.\n'+
                           json.dumps([{'selected':r['text'],'readings':r['readings']} for r in rows],ensure_ascii=False))}
        request=Request('http://127.0.0.1:11434/api/generate',data=json_bytes(payload),headers={'Content-Type':'application/json'})
        with urlopen(request,timeout=480) as stream:
            result=json.load(stream)
        if result.get('done_reason')!='stop' or not result.get('response','').strip():
            raise ValueError('Local translation did not complete')
        groups.append({'regions':[r['id'] for r in rows],'crops':{r['id']:r['crop_sha256'] for r in rows},
                       'english':result['response'].strip(),'state':'draft','model':model})
    return groups


def _review_path(folder, name, scan):
    return folder / name / f'{scan:04}.json'


def _file_digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def run(args):
    from book_layout.document import parse_edition
    from .library_pdf import export_pdf
    folder=args.input.resolve()
    output=external(args.output)
    if not folder.is_dir() or output==folder or output.is_relative_to(folder):
        raise ValueError('Choose a library directory and an external output directory')
    collections=list(editions(folder))
    if not collections:raise ValueError('No supported editions found')
    names=[name for name,_ in collections]
    if len(set(names))!=len(names):raise ValueError('Edition names must be distinct')
    index=output/'library.json'
    if index.exists() and json.loads(index.read_bytes())['editions']!=names:
        raise ValueError('Choose a new output directory for a changed edition inventory')
    models={}
    detect=read=None
    for name, files in collections:
        edition=output/name
        checkpoints=edition/'pages'
        checkpoints.mkdir(parents=True,exist_ok=True)
        observations=[]
        for path in files:
            sha=_file_digest(path)
            with frames(path,args.dpi) as images:
                for index,image,native in images:
                    embedded=native if args.force_ocr else []
                    if args.force_ocr:
                        native=[]
                    scan=len(observations)+1
                    source_key={'source':sha,'file':str(path.relative_to(folder)),'file_page':index,'scan':scan,
                                'dimensions':list(image.size),'raster_sha256':digest(image.tobytes()),'dpi':args.dpi,'input_mode':'native' if native else 'optical',
                                'script':args.script}
                    checkpoint=checkpoints/f'{scan:04}.json'
                    if checkpoint.exists():
                        page=json.loads(checkpoint.read_bytes())
                        if any(page[k]!=v for k,v in source_key.items()):
                            raise ValueError(f'Original or page order changed for {name}, scan {scan}')
                    else:
                        if not native and read is None:
                            from .library_models import paddle,readers
                            detect,models['detector']=paddle()
                            read,models['readers']=readers(data_dir())
                        page={**source_key,'regions':locate(image,native,detect,read,args.script),
                              'models':dict(models) if not native else {}}
                        if embedded:page['embedded_text']=embedded
                        write(checkpoint,json_bytes(page))
                    observations.append(page)
        if len(list(checkpoints.glob('*.json')))!=len(observations):
            raise ValueError(f'Source inventory changed for {name}')
        tree,graph=parse_edition(observations)
        for page,layout in zip(observations,tree['pages'],strict=True):
            page['reading_order']=layout['reading_order']
            number=page['scan']
            witness=_review_path(args.miwo,name,number).with_suffix('.zip') if args.miwo else None
            if witness and witness.is_file():
                from .miwo import read_export
                with frames(folder/page['file'],args.dpi) as images:
                    image=next(im for i,im,_ in images if i==page['file_page'])
                page['miwo']=read_export(witness,image)
                _miwo_lines(page['miwo'],image,page['regions'])
            page['translation']=[]
            review=_review_path(args.reviews,name,number) if args.reviews else None
            draft_path=edition/'drafts'/f'{number:04}.json'
            if review and review.is_file():
                manuscript_review = json.loads(review.read_bytes())
                page['translation'] = validate_review(page, manuscript_review)
                review_objects(page, manuscript_review)
            elif draft_path.is_file():
                page['translation']=validate_review(page,json.loads(draft_path.read_bytes()))
            elif args.ollama_model:
                page['translation']=draft(page,layout['reading_order'],args.ollama_model)
                draft_path.parent.mkdir(exist_ok=True)
                write(draft_path,json_bytes({'source_sha256':page['source'],'file_page':page['file_page'],'blocks':page['translation']}))
        if any(page.get('source_structure') for page in observations):
            _, graph = parse_edition(observations)
        # Reopen the same edition packet used by the source registrar.
        packet={'schema':'koshirai-source-packet-v1','edition':name,'pages':observations}
        write(edition/'observations.json',json_bytes(packet));write(edition/'graph.json',json_bytes(graph))
        if not args.no_pdf:
            masters = getattr(args,'callout_masters',None)
            export_pdf(folder,edition/'reading.pdf',packet,graph,paired=getattr(args,'paired_originals',False),
                       master=masters/(name+'.pdf') if masters else None,
                       inline=getattr(args,'inline_callouts',False))
    write(output/'library.json',json_bytes({'schema':'koshirai-library-v1','editions':[name for name,_ in collections]}))


def postgres(root, dsn):
    """Store portable edition packets in an independent PostgreSQL schema."""
    import psycopg
    from psycopg.types.json import Jsonb

    manifest=json.loads((root/'library.json').read_bytes())
    with psycopg.connect(dsn) as db:
        db.execute('CREATE SCHEMA IF NOT EXISTS koshirai_ingest')
        db.execute("""CREATE TABLE IF NOT EXISTS koshirai_ingest.editions (
            packet_sha256 text PRIMARY KEY, title text NOT NULL, observations jsonb NOT NULL, graph jsonb NOT NULL)""")
        for name in manifest['editions']:
            edition=root/name
            raw=(edition/'observations.json').read_bytes()
            graph=json.loads((edition/'graph.json').read_bytes())
            db.execute("""INSERT INTO koshirai_ingest.editions
                (packet_sha256,title,observations,graph) VALUES (%s,%s,%s,%s)
                ON CONFLICT (packet_sha256) DO NOTHING""",
                       (digest(raw),name,Jsonb(json.loads(raw)),Jsonb(graph)))


def main(argv):
    if argv and argv[0]=='android':
        from .miwo import main as android
        return android(argv[1:])
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    work=sub.add_parser('run')
    work.add_argument('input',type=Path); work.add_argument('output',type=Path)
    work.add_argument('--script',choices=('printed','historical'),default='printed')
    work.add_argument('--dpi',type=int,default=240,choices=range(96,601),metavar='96–600')
    work.add_argument('--ollama-model',help='Installed local Ollama model for English drafts')
    work.add_argument('--reviews',type=Path,help='External directory of source-checked translation JSON files')
    work.add_argument('--miwo',type=Path,help='External directory of optional single-page Miwo exports')
    work.add_argument('--force-ocr',action='store_true',help='OCR every page, including PDFs with embedded text')
    work.add_argument('--paired-originals', action='store_true', help='Follow each reading page with the same unmarked scan')
    work.add_argument('--callout-masters', type=Path, help='Directory with one existing annotated PDF per edition')
    work.add_argument('--inline-callouts',action='store_true',help='Put English on the scan and one summary per reviewed object below it')
    work.add_argument('--no-pdf',action='store_true')
    replay=sub.add_parser('replay',help='Restore reviewed pages from exact original scans')
    replay.add_argument('input',type=Path); replay.add_argument('output',type=Path)
    replay.add_argument('--bundle',type=Path,help='Optional external edition replay bundle')
    sql=sub.add_parser('postgres')
    sql.add_argument('output',type=Path)
    sql.add_argument('--dsn',default='',help='PostgreSQL connection string or service; defaults to libpq environment')
    args=parser.parse_args(argv)
    try:
        if args.command=='run':run(args)
        elif args.command=='replay':
            from .library_pdf import replay_edition
            replay_edition(args.input,args.output,args.bundle)
        else:postgres(args.output,args.dsn)
        return 0
    except (ValueError,KeyError,OSError,ImportError,RuntimeError,subprocess.SubprocessError) as error:
        parser.exit(2,f'{type(error).__name__}: {error}\n')
