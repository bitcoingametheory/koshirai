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
