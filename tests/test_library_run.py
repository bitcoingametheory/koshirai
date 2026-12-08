import io
import json
from types import SimpleNamespace
from zipfile import ZipFile

import pytest


def test_source_packet_resume_and_review_pdf(tmp_path):
    pdf=pytest.importorskip('pymupdf')
    from kanji_translator.library_run import run

    input_dir=tmp_path/'input'
    input_dir.mkdir()
    original=input_dir/'Edition.pdf'
    with pdf.open() as doc:
        page=doc.new_page()
        page.insert_text((50,70),'Printed example')
        doc.save(original)

    args=SimpleNamespace(input=input_dir,output=tmp_path/'out',dpi=150,script='printed',
                         no_pdf=False,force_ocr=False,ollama_model=None,miwo=None,reviews=None)
    run(args)
    edition=args.output/'Edition'
    source=json.loads((edition/'observations.json').read_bytes())['pages'][0]
    line=source['regions'][0]
    review_dir=tmp_path/'reviews'/'Edition'
    review_dir.mkdir(parents=True)
    args.reviews=review_dir.parent
    record={'source_sha256':source['source'],'file_page':1,'blocks':[{
        'regions':[line['id']],'crops':{line['id']:line['crop_sha256']},
        'english':'A translated line.', 'state':'reviewed'}]}
    review_file=review_dir/'0001.json'
    review_file.write_text(json.dumps(record))
    run(args)
    with pdf.open(edition/'reading.pdf') as rendered:
        assert len(rendered)==1
        assert 'A translated line.' in rendered[0].get_text()
        assert len(list(rendered[0].annots()))==2
    record['blocks'][0]['crops'][line['id']]='invalid'
    review_file.write_text(json.dumps(record))
    with pytest.raises(ValueError,match='stale evidence'):
        run(args)


def test_miwo_image_binding_uses_centers(tmp_path):
    image_module=pytest.importorskip('PIL.Image')
    pytest.importorskip('numpy')
    from PIL import ImageDraw
    from kanji_translator.miwo import read_export
    from kanji_translator.library_run import _miwo_lines

    image=image_module.new('RGB',(80,100),'white')
    ImageDraw.Draw(image).rectangle((11,12,43,61),fill='black')
    buffer=io.BytesIO()
    image.save(buffer,'JPEG')
    archive=tmp_path/'miwo.zip'
    with ZipFile(archive,'w') as z:
        z.writestr('page/image.jpg',buffer.getvalue())
        z.writestr('page/ruri.json',json.dumps([{'x':29,'y':91,'w':18,'h':19,
                                                'index':0,'line':1,'char':'左'}]))
    region={'id':'L1','bbox':[20,86,38,100],'readings':{}}
    export=read_export(archive,image)
    _miwo_lines(export,image,[region])
    assert region['readings']['miwo']=='左'
    variant=image.transpose(image_module.Transpose.FLIP_LEFT_RIGHT)
    with pytest.raises(ValueError,match='does not match'):
        read_export(archive,variant)


def test_reviewed_object_exterior_and_unmarked_pair(tmp_path):
    pdf = pytest.importorskip('pymupdf')
    from book_layout.document import parse_edition
    from kanji_translator.library_run import run

    source = tmp_path/'input'
    source.mkdir()
    with pdf.open() as original:
        page = original.new_page()
        page.insert_text((50,70), 'Comparison between two objects')
        page.insert_text((50,130), 'This note has no secure owner')
        original.save(source/'Edition.pdf')
    args = SimpleNamespace(input=source, output=tmp_path/'output', dpi=150, script='printed',
                           no_pdf=True, force_ocr=False, ollama_model=None, miwo=None, reviews=None)
    run(args)
    edition = args.output/'Edition'
    packet = json.loads((edition/'observations.json').read_bytes())
    page = packet['pages'][0]
    first, second = page['regions']
    args.reviews = tmp_path/'reviews'
    review_dir = args.reviews/'Edition'
    review_dir.mkdir(parents=True)
    review_file = review_dir/'0001.json'
    args.no_pdf = False
    args.paired_originals = True
    outline = [[85,100],[400,100],[400,155],[315,155],[315,180],[85,180]]
    review = {'source_sha256': page['source'], 'file_page': 1, 'object_groups': [
        {'id': 'A', 'label': 'First object', 'basis': 'First illustration label', 'outline': outline},
        {'id': 'B', 'label': 'Second object', 'basis': 'Second illustration label'},
    ], 'blocks': [
        {'regions': [first['id']], 'crops': {first['id']: first['crop_sha256']},
         'english': 'Both objects are compared here.', 'state': 'draft',
         'owners': ['A','B'], 'ownership_basis': 'The line names both illustrations.'},
        {'regions': [second['id']], 'crops': {second['id']: second['crop_sha256']},
         'english': 'Owner uncertain.', 'state': 'reviewed', 'ownership': 'unresolved'},
    ]}
    review_file.write_text(json.dumps(review))
    with pytest.raises(ValueError, match='source-reviewed text'):
        run(args)
    review['blocks'][0]['state'] = 'reviewed'
    review_file.write_text(json.dumps(review))
    run(args)
    packet = json.loads((edition/'observations.json').read_bytes())
    graph = json.loads((edition/'graph.json').read_bytes())
    assert graph == json.loads(json.dumps(parse_edition(packet['pages'])[1]))
    page = graph['pages'][0]
    assert page['nodes']['reviewed-object/A']['bbox'] == [85,100,400,180]
    links = {link['subject']: link for link in page['links'] if link['relation'] == 'note_picture'}
    assert links['line/'+first['id']]['alternatives'][0]['targets'] == [[1,'reviewed-object/A'], [1,'reviewed-object/B']]
    assert links['line/'+second['id']]['status'] == 'open'
    with pdf.open(edition/'reading.pdf') as rendered:
        assert len(rendered) == 2
        marked, original = rendered[0], rendered[1]
        assert marked.get_text().count('Both objects are compared here.') == 1
        assert 'A / B' in marked.get_text()
        assert 'Object unresolved' in marked.get_text()
        source_drawings = [item for item in marked.get_drawings() if item['rect'].x1 < 534]
        outlines = [item for item in source_drawings if item['width'] > 2]
        assert len(source_drawings) == 2  # Polygon and its exterior ID.
        assert len(outlines) == 1
        assert outlines[0]['color'] == (0,0,0) and outlines[0]['fill'] is None
        assert len(outlines[0]['items']) == 6
        assert marked.get_images()[0][0] == original.get_images()[0][0]
        assert not (original.get_text() or original.get_drawings() or original.first_annot)

    from kanji_translator.library_run import frames
    masters=tmp_path/'masters'
    masters.mkdir()
    args.callout_masters=masters
    with frames(source/'Edition.pdf',150) as pages:
        _,image,_=next(pages)

    def write_master(witness):
        raster=io.BytesIO()
        witness.save(raster,'PNG')
        with pdf.open() as master:
            canvas=master.new_page(width=620,height=877.5)
            canvas.insert_image(canvas.rect,stream=raster.getvalue())
            canvas.insert_text((274,131),'Existing Callout',fontsize=14)
            canvas.draw_rect(pdf.Rect(272,115,376,136),width=1.2)
            master.save(masters/'Edition.pdf')

    write_master(image)
    review['object_groups'][0]['summary']='The original links the two objects.'
    review_file.write_text(json.dumps(review))
    run(args)
    with pdf.open(masters/'Edition.pdf') as master,pdf.open(edition/'reading.pdf') as rendered:
        marked,original=rendered[0],rendered[1]
        old=master[0]
        callout=pdf.Rect(271,114,377,137)
        assert marked.get_pixmap(clip=callout,annots=False).samples==old.get_pixmap(clip=callout,annots=False).samples
        assert 'The original links the two objects.' in marked.get_text(clip=pdf.Rect(0,old.rect.height,marked.rect.width,marked.rect.height))
        assert marked.get_images()[0][0]==original.get_images()[0][0]
        assert not (original.get_text() or original.get_drawings() or original.first_annot)
    from PIL import Image
    write_master(Image.new('RGB',image.size,'black'))
    with pytest.raises(ValueError,match='does not match source scan'):
        run(args)


def test_force_ocr_keeps_embedded_transcript(tmp_path, monkeypatch):
    pdf=pytest.importorskip('pymupdf')
    pytest.importorskip('PIL')
    from kanji_translator import library_models
    from kanji_translator.library_run import run

    source=tmp_path/'in'
    source.mkdir()
    with pdf.open() as doc:
        page=doc.new_page()
        page.insert_text((30,50),'Embedded reading')
        doc.save(source/'Edition.pdf')

    def read(image):
        return {'texts':{'koten':'一寸','honkoku':'三寸','ndl_print_100':'一寸'},
                'honkoku_markup':'三寸','honkoku_ended':True}

    monkeypatch.setattr(library_models,'paddle',lambda: (lambda image: [{'bbox':[30,40,180,80]}],{}))
    monkeypatch.setattr(library_models,'readers',lambda base: (read,{}))
    args=SimpleNamespace(input=source,output=tmp_path/'out',dpi=150,script='historical',
                         no_pdf=True,force_ocr=True,ollama_model=None,miwo=None,reviews=None)
    run(args)
    page=json.loads((args.output/'Edition/observations.json').read_bytes())['pages'][0]
    assert page['input_mode']=='optical'
    assert page['embedded_text'][0]['text']=='Embedded reading'
    assert page['regions'][0]['readings']==read(None)['texts']
    args.force_ocr=False
    with pytest.raises(ValueError,match='page order changed'):
        run(args)


def test_two_views_have_one_inline_blade_summary(tmp_path):
    pdf=pytest.importorskip('pymupdf')
    pytest.importorskip('cv2')
    from kanji_translator.library_run import run

    source=tmp_path/'input'
    source.mkdir()
    with pdf.open() as original:
        page=original.new_page(width=600,height=500)
        page.insert_text((65,153),'Example inscription')
        original.save(source/'Edition.pdf')
    args=SimpleNamespace(input=source,output=tmp_path/'output',dpi=144,script='printed',
                         no_pdf=True,force_ocr=False,ollama_model=None,miwo=None,reviews=None)
    run(args)
    edition=args.output/'Edition'
    p=json.loads((edition/'observations.json').read_bytes())['pages'][0]
    line=p['regions'][0]
    review=tmp_path/'reviews'/'Edition'/'0001.json'
    review.parent.mkdir(parents=True)
    record={'source_sha256':p['source'],'raster_sha256':p['raster_sha256'],'file_page':1,
            'object_groups':[
                {'id':'B01','label':'Blade 1','basis':'Aligned openings and tapers.',
                 'summary':'The inscription identifies the blade. Two views show the same openings.',
                 'views':[{'bbox':[85,160,160,520],'basis':'Right face has two openings.'},
                          {'bbox':[320,158,397,520],'basis':'Left face has the mirrored openings.'}]},
                {'id':'B02','label':'Blade 2','basis':'Separate drawing.',
                 'summary':'The drawing shows a single opening and no writing.',
                 'views':[{'bbox':[746,200,832,516],'basis':'The single opening is visible.'}]}],
            'blocks':[{'regions':[line['id']],'crops':{line['id']:line['crop_sha256']},
                       'english':'The inscription identifies the blade.','state':'reviewed','owners':['B01'],
                       'ownership_basis':'The line is on the facing drawing.'}]}
    review.write_text(json.dumps(record))
    args.reviews=review.parent.parent
    args.no_pdf=False
    args.inline_callouts=True
    args.paired_originals=True
    run(args)
    rendered=edition/'reading.pdf'
    with pdf.open(rendered) as doc:
        marked,clean=doc[0],doc[1]
        assert len(doc)==2 and not clean.get_text()
        assert len([d for d in marked.get_drawings() if d['width']>2])==2
        english=marked.get_textbox(pdf.Rect(0,clean.rect.height,marked.rect.width,marked.rect.height))
        assert english.count('Blade 1')==1 and english.count('Blade 2')==1
        assert 'Two views show the same openings.' in english
        assert 'B01' not in english and 'B02' not in english
    graph=json.loads((edition/'graph.json').read_bytes())
    assert graph['coverage']['view_object']=={'linked':3}
    file_before=rendered.read_bytes()
    run(args)
    assert rendered.read_bytes()==file_before
    record['raster_sha256']='different'
    review.write_text(json.dumps(record))
    with pytest.raises(ValueError,match='raster hash'):
        run(args)
