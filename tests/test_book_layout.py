"""Test the public file interface against printed witnesses and both published editions."""
import json
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch
import socket

import pytest

from book_layout.__main__ import main
from book_layout.document import infer_book, load_pages

BENCHMARK = Path(__file__).resolve().parents[1] / 'book_layout' / 'benchmark'


def test_configured_edition_lock_covers_parse(tmp_path, monkeypatch):
    fcntl = pytest.importorskip('fcntl')
    from book_layout import document
    lock = tmp_path / 'edition.lock'
    monkeypatch.setenv('BOOK_LAYOUT_RUN_LOCK', str(lock))
    parse = document.parse_edition
    def check_slot(*args, **kwargs):
        with lock.open('a') as other, pytest.raises(BlockingIOError):
            fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return parse(*args, **kwargs)
    monkeypatch.setattr(document, 'parse_edition', check_slot)
    main(['parse', str(BENCHMARK / 'atlas-example.json'), '--output', str(tmp_path / 'graph.json')])
    with lock.open('a') as released:
        fcntl.flock(released, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_contents_to_image_and_marginal_note(tmp_path):
    output = tmp_path / 'tree.json'
    with patch.object(socket.socket, 'connect', side_effect=AssertionError('network access')):
        assert main(['parse', '--tree', str(BENCHMARK / 'atlas-example.json'), '--output', str(output)]) == 0
    book = json.loads(output.read_text())
    chapter, section = book['sections']
    assert section['parent'] == chapter['start']
    assert section['contents'] == [[1, 'toc-sec', 10]]
    assert book['rules']['folio_offsets']['8'] == [1, 2, 3, 4]
    page = book['pages'][1]
    assert page['paragraphs'][0]['section'] == section['start']
    assert book['captions'][0]['references'] == [[2, 'body']]
    assert page['figures'][0]['components'] == ['map']
    margin = next(region for region in page['regions'] if region['id'] == 'aside')
    assert margin['outside_expected_margin']
    assert margin['bbox'] == [498, 607, 594, 619]

    from book_layout.document import parse_edition
    source = load_pages(BENCHMARK / 'atlas-example.json')
    source[1].update(source_order=['aside', None, 'body'], rotation=0)
    _, graph = parse_edition(source)
    leaf = graph['pages'][1]
    aside, body = (leaf['nodes']['line/' + rid] for rid in ('aside', 'body'))
    assert (aside['source_reading_index'], body['source_reading_index'], leaf['source_order_slots']) == (1, 3, 3)
    assert body['reading_index'] < aside['reading_index']
    assert aside['bbox'] == margin['bbox'] and aside['outside_expected_margin']
    assert aside['mode'] == 'horizontal' and aside['font'] == margin['font'] and aside['size'] == margin['size']
    assert leaf['rotation'] == 0 and leaf['unit'] == 'pt'
    assert graph['expected_margins'] == book['rules']['expected_margins']
    heading = next(e for e in leaf['links'] if e['subject']=='line/heading' and e['relation']=='line_paragraph')
    assert heading['status']=='open' and heading['structural_record']==[2,'section/heading']


@pytest.mark.parametrize(('volume','pid','scans','entries'), [
    ('koto','1116200',243,776), ('shinto','1116191',258,777),
])
def test_public_fujishiro_editions(volume, pid, scans, entries):
    pages = load_pages(BENCHMARK / f'fujishiro-{volume}.json.gz')
    assert len(pages) == scans
    with patch.object(socket.socket, 'connect', side_effect=AssertionError('network access')):
        book = infer_book(pages)
    assert len(book['registered_sections']) == 6
    assert len(book['entries']) == entries
    assert book['pages'][19]['writing_mode'] == 'vertical-rl'
    for page in book['pages']:
        assert page['source'] == f'https://dl.ndl.go.jp/pid/{pid}/1/{page["scan"]}'
        assert all(group['original'] == page['source'] for group in page['verified_picture_passages'])
    if volume == 'koto':
        sets = book['pages'][19]['verified_picture_passages']
        assert sorted(len(group['alternatives'][0]['passages']) for group in sets) == [1, 3]


def test_frozen_heading_replay():
    evidence = json.loads((BENCHMARK / 'printer-heading-check-37e2bfe566.json').read_text())
    pdf = Path(evidence['source'])
    if not pdf.exists() or find_spec('pymupdf') is None:
        pytest.skip('The original printer manual and the PDF reader are required for this replay')
    # PyMuPDF retains its output stream at import. Isolate it from pytest's capture lifetime.
    script = """from unittest.mock import patch
from book_layout.__main__ import main
import sys
with patch('socket.socket.connect', side_effect=AssertionError('network access')):
    sys.exit(main(['replay',sys.argv[1]]))
"""
    result = subprocess.run([sys.executable, '-B', '-c', script, str(pdf)],
                            cwd=BENCHMARK.parent.parent, check=True, capture_output=True, text=True)
    assert json.loads(result.stdout) == evidence['expected_counts']


def test_published_scores_reconcile():
    report = json.loads((BENCHMARK / 'results.json').read_text())
    accounting = report['token_accounting']
    top = accounting['combined_direct_tasks']
    assert top['total'] == sum(row['input'] + row['output'] for row in accounting['hourly_phase_deltas'])
    assert top['input'] == top['cached_input'] + top['uncached_input']
    held = [row for row in report['public_figure_questions'] if row['cohort'] == 'held']
    assert len(held) == 34
    for rev, expected in [('before',1),('after',11)]:
        assert sum(r[rev]['author_box'] and r[rev]['full_caption'] for r in held) == expected


def test_column_evidence_and_published_asset_links():
    from hashlib import sha256
    from book_layout.document import compare_books, fit_column_prior, infer_book, parse_edition, published_asset_references

    def page(scan, source, fields):
        return dict(scan=scan, source=source, dimensions=[320, 160],
                    regions=[dict(id=str(i), kind='line', mode='vertical', text=field,
                                  bbox=[200-40*i, 12, 220-40*i, 142]) for i, field in enumerate(fields)])

    words=['AbXa', 'CdXb', 'EfXc']
    training=page(1, 'training', words)
    heads=[dict(region=str(i), name=word[:2], qualifier='X') for i,word in enumerate(words)]
    witness=dict(scan=1, source='training', receipt='observed first original', heads=heads)
    prior=fit_column_prior([training], dict(groups=[witness],qualifiers=['X','Y'],ditto=['Y']))
    target=page(2,'second original',words)
    predicted, linked = parse_edition([target], prior=prior)
    assert len(predicted['pages'][0]['column_entries']) == 3
    field_links = [link for link in linked['pages'][0]['links'] if link['relation'] == 'entry_fields']
    assert len(field_links) == 3 and all(link['status'] == 'linked' for link in field_links)
    assert 'column_entries' not in infer_book([page(3,'contents',[w+'… … … 5' for w in words])],prior=prior)['pages'][0]
    assert 'column_entries' not in infer_book([page(4,'unresolved ditto',['AbY','CdY','EfY'])],prior=prior)['pages'][0]
    literal=b'<a href="https://example.org/image">View</a>'
    url='https://example.org/image'
    original=page(1,sha256(literal).hexdigest(),[])
    view=dict(scan=2,source='photograph',dimensions=[20,20],regions=[dict(id='view',kind='image',bbox=[0,0,20,20],asset_url=url)])
    first=infer_book([original,view])
    original['asset_references']=published_asset_references(literal,[url])
    second=infer_book([original,view])
    citation,=second['pages'][1]['picture_links'][0]['document_citations']
    i,j=citation['byte_span']
    assert literal[i:j].decode()==url and citation['source']==original['source']
    _, graph = parse_edition([original, view])
    link, = (item for item in graph['pages'][1]['links'] if item['relation'] == 'cited_by_record')
    (scan, key), = link['alternatives'][0]['targets']
    node = graph['pages'][scan-1]['nodes'][key]
    assert link['status'] == 'linked' and node['byte_span'] == [i,j] and node['url'] == url
    observation=dict(scan=2,region='view',source='photograph',field='citing_scans',status='observed',expected=[1],receipt='independent register')
    assert compare_books(first,second,dict(edition=first['edition'],observations=[observation]))['counts']['gains']==1


def test_numbered_heading_and_prose_reference(tmp_path, capsys):
    import gzip
    from hashlib import sha256

    texts=['Chapter I', 'Chapter II, as explained above.', 'Chapter III describes the collection.']
    page=dict(scan=1, source='reference-page', dimensions=[200,170],
              regions=[dict(id=str(i),kind='line',text=t,bbox=[10,25+30*i,190,40+30*i]) for i,t in enumerate(texts)])
    tree=infer_book([page])
    assert [s['title'] for s in tree['sections']]==texts[:1]
    path=tmp_path/'tree.json.gz'
    path.write_bytes(gzip.compress(json.dumps(tree).encode()))
    row=dict(file=path.name,sha256=sha256(path.read_bytes()).hexdigest(),forecast=tree['forecast'],expected=1,title='Reference')
    index=tmp_path/'index.json'
    index.write_text(json.dumps(dict(sources={'example':row},collection='test')))
    assert main(['outline',str(index),'--work','example'])==0
    outline=json.loads(capsys.readouterr().out)
    assert outline['sections'][0]['origin']=='inferred'
    assert outline['sections'][0]['basis']=='numbered opening'
    assert outline['pages']==outline['declared_pages']==1
    path.write_bytes(b'changed')
    with pytest.raises(ValueError,match='checksum'):
        main(['outline',str(index),'--work','example'])


def test_display_size_does_not_turn_fields_and_wrapped_prose_into_headings():
    from book_layout.document import parse_edition, source_outline

    texts=['Preface','Groups','¥3,300','•','、','The discussion continues from the earlier page about',
           'the use of local type for each entry.','Examples','Ordinary body text. '*18]
    blocks=[0,1,2,3,4,5,5,6,7]
    source=dict(scan=1,source='formatting',dimensions=[600,800],regions=[
        dict(id=str(i),kind='line',text=t,bbox=[50,40+i*20,540,59+i*20],block=blocks[i],
             font='Book',size=10 if i==8 else 16) for i,t in enumerate(texts)])
    tree,graph=parse_edition([source,dict(scan=2,source='next',dimensions=[600,800],regions=[])])
    assert [s['title'] for s in tree['sections']]==['Preface','Groups','Examples']
    nodes=graph['pages'][0]['nodes']
    assert nodes['section/0']['role']=='preface' and nodes['section/1']['role']=='section'
    assert nodes['parsed_paragraph/5']['regions']==['5','6']
    summary=source_outline(graph)
    assert summary['paragraph_owner_depth']['H1']==sum(summary['rank_evidence']['H1'].values())


def test_vertical_native_glyph_boxes_keep_one_title_and_their_original_positions():
    from book_layout.document import parse_edition

    regions=[]
    for col,(word,size,bold) in enumerate([('秋の植物',14,True),('植物の観察記録です。',10,False),
                                          ('春の植物',14,True),('見分け方を説明します。',10,False)]):
        x=150-30*col
        for i,char in enumerate(word):
            regions.append(dict(id=f'{col}-{i}',kind='line',text=char,mode='vertical',block=col,
                                size=size,font='Book Bold' if bold else 'Book',bold=bold,
                                bbox=[x,30+i*size,x+size,30+(i+1)*size]))
    source=dict(scan=1,source='vertical-print',dimensions=[200,240],regions=regions)
    tree,graph=parse_edition([source])
    assert [s['title'] for s in tree['sections']]==['秋の植物','春の植物']
    nodes=graph['pages'][0]['nodes']
    assert nodes['section/0-0']['regions']==['0-0','0-1','0-2','0-3']
    assert nodes['parsed_paragraph/1-0']['text']=='植物の観察記録です。'
    assert all(nodes['line/'+r['id']]['bbox']==r['bbox'] for r in regions)


def test_prior_picture_rectangle_remains_addressable():
    review=dict(original='scan',rect_per_10000=[1000,1000,4000,9000],status='agreed',alternatives=[dict(passages=[])])
    detector=dict(id='image',kind='image',bbox=[11,10,40,90])
    page=dict(scan=1,source='scan',dimensions=[100,100],regions=[detector],verified_picture_passages=[review])
    result=infer_book([page])['pages'][0]
    links={v['image']:v for v in result['picture_links']}
    assert links['image']['verified_sets']==[]
    reviewed,=[r for r in result['regions'] if r.get('basis')=='original rectangle in prior passage review']
    assert reviewed['bbox']==[10,10,40,90] and links[reviewed['id']]['verified_sets']==[0]
    detector['bbox']=[10,10,40,90]
    link,=infer_book([page])['pages'][0]['picture_links']
    assert link['image']=='image' and link['verified_sets']==[0]


def test_two_contents_rows_confirm_an_unprinted_scan_offset():
    def page(scan,texts):
        return dict(scan=scan,source=str(scan),dimensions=[450,300],regions=[
            dict(id=str(i),kind='line',bbox=[25,20+30*i,420,40+30*i],text=t) for i,t in enumerate(texts)])
    toc=page(1,['Contents','History … … Doe … 15','Exhibitions … … 16'])
    pages=[toc,page(2,['History']),page(3,['Exhibitions'])]
    sections=infer_book(pages)['sections']
    assert [(s['title'],s['contents']) for s in sections]==[('History',[[1,'1',15]]),('Exhibitions',[[1,'2',16]])]
    toc['regions'][2]['text']='Exhibitions … … 19'
    assert not infer_book(pages)['sections']
    toc['regions'][2]['text']='Exhibitions … … 16'
    pages.append(page(4,['History']))
    assert not infer_book(pages)['sections']


def test_unfinished_claim_keeps_interior_display_lines():
    def line(identifier, text, y, size=10, kind='line'):
        return dict(id=identifier, text=text, bbox=[20, y, 300, y+10],
                    size=size, font='test', kind=kind)
    rows = [line('preamble', 'What is claimed is:', 35),
            line('first', '1. A method comprising the steps of', 55),
            line('fragment', 'measuring each region and', 70, 15),
            line('end', 'storing its coordinates.', 85),
            line('second', '2. The method of claim 1, further comprising', 110),
            line('fragment2', 'identifying each printed', 125, 15),
            line('end2', 'folio.', 140),
            line('appendix', 'Appendix', 165, 15, 'heading')]
    page = dict(scan=1, source='test publication', dimensions=[320, 220], regions=rows)
    tree = infer_book([page])
    regions = {r['id']: r for r in tree['pages'][0]['regions']}
    assert regions['fragment']['entry'] == [1, 'first']
    assert regions['fragment2']['entry'] == [1, 'second']
    assert regions['appendix']['role'] == 'heading'


@pytest.mark.parametrize("texts, expected", [
    (["1. A method for grouping text.", "2. The method of claim 1 groups lines.",
      "3. The method of claim 2 groups columns."], [1, 2, 3]),
    (["1. Read the contents.", "2. Read the glossary.", "3. Read the index."], []),
    (["1. A method for grouping text.", "2. The method of claim 1 groups lines.",
      "3. The method of claim 2 groups columns.", "5. The method of claim 1 groups pages."], []),
])
def test_claim_register_without_a_printed_heading(texts, expected):
    page = dict(scan=1, source='test publication', dimensions=[360, 260], regions=[
        dict(id=str(i), kind='line', text=text, bbox=[20, 30*i+30, 330, 30*i+44])
        for i, text in enumerate(texts)
    ])
    tree = infer_book([page])
    assert [entry['number'] for entry in tree['entries'] if entry.get('kind') == 'claim'] == expected


def test_djvu_observations_keep_source_groups_and_incomplete_lines(tmp_path):
    from book_layout.document import load_pages
    xml = tmp_path / 'sample.xml'
    xml.write_text("""<DjVuXML><BODY><OBJECT width="120" height="180"><PARAGRAPH>
      <LINE><WORD coords="8,32,80,16">First</WORD></LINE>
      <LINE><WORD coords="8,51,66,35">Second</WORD></LINE></PARAGRAPH>
      <PARAGRAPH><LINE><WORD coords="8,90,53,69">Third</WORD><WORD>line</WORD></LINE>
      </PARAGRAPH></OBJECT><OBJECT width="120" height="180"/></BODY></DjVuXML>""")
    page, blank = load_pages(xml)
    assert blank['regions'] == [] and blank['scan'] == 2
    assert page['selected_ocr'] == 'First\nSecond\nThird line'
    first, second, last = page['regions']
    assert first['bbox'] == [8, 16, 80, 32] and first['block'] == second['block'] != last['block']
    assert last['bbox'] is None and last['offsets'] == [13, 23]
    assert infer_book([page, blank])['pages'][0]['paragraphs'][0]['lines'][:2] == ['line-0', 'line-1']
    import gzip
    compressed = tmp_path / 'sample.xml.gz'
    compressed.write_bytes(gzip.compress(xml.read_bytes()))
    packed = load_pages(compressed)
    assert packed[0]['regions'] == page['regions'] and packed[0]['source'] != page['source']


def test_paragraph_replay_keeps_documents_without_scored_paragraphs(tmp_path, monkeypatch):
    import hashlib
    import zipfile
    from book_layout.benchmark import comphrdoc

    archive = tmp_path / 'empty-page.zip'
    layout = dict(images=[dict(id=1, file_name='paper_0.png', width=100, height=160)], annotations=[])
    with zipfile.ZipFile(archive, 'w') as bundle:
        bundle.writestr(comphrdoc.TEST+'unified_layout_analysis_test.json', json.dumps(layout))
        bundle.writestr(comphrdoc.TEST+'test_eval/paper.json', '[]')
    monkeypatch.setattr(comphrdoc, 'ARCHIVE_SHA256', hashlib.sha256(archive.read_bytes()).hexdigest())
    result = comphrdoc.replay(archive, tmp_path/'replay', 'spacing')
    assert result['editions'] == result['pages'] == 1
    assert result['counts']['grouping_gains'] == result['counts']['grouping_losses'] == 0


def test_shinto_source_links_and_cross_page_leading_picture(tmp_path):
    path = tmp_path / 'relationships.json'
    with patch.object(socket.socket, 'connect', side_effect=AssertionError('network access')):
        main(['parse', str(BENCHMARK / 'fujishiro-shinto.json.gz'),
              '--page', '63', '--output', str(path)])
    graph = json.loads(path.read_bytes())
    page, = graph['pages']
    assignments = {link['subject']: link for link in page['links'] if link['relation'] == 'picture_entry'}
    assert len(assignments) == 6
    actual = {}
    for subject, link in assignments.items():
        if link['status'] == 'linked':
            (scan, heading), = link['alternatives'][0]['targets']
            if scan==62:
                assert subject.endswith(':shape-2') and heading=='heading/ndl:1116191:62:mechanical-heading:61ecdb3b3b2a'
                continue
            assert scan == 63
            actual[subject.rsplit('-', 1)[1]] = page['nodes'][heading]['text']
    assert actual == {'0': '◇賴貞源', '1': '◇賴貞源', '4': '◇大道陸奥守', '5': '◇大道陸奥守', '6': '◇大道陸奥守'}
    assert assignments['picture/1116191:63:shape-2']['status'] == 'linked'
    assert page['nodes']['reading/outer-right-signature']['text'] == '平安駒井法橋慶任'
    assert page['nodes']['reading/right-running-head']['text'] == '慶任・賴貞'
    assert len(page['original']) == 64


@pytest.mark.parametrize('choices', [2, 3])
def test_competing_layout_targets_stay_open(choices):
    from book_layout.document import load_pages, parse_edition
    pages = load_pages(BENCHMARK / 'atlas-example.json')
    first = pages[0]
    ids = ['candidate-' + str(i) for i in range(choices)]
    first['source_structure'] = dict(original=first['source'],
        nodes={k: {'kind': 'note'} for k in ['subject', *ids]},
        facts=[['subject', 'printed_reference', [k], 'source marker'] for k in ids])
    _, graph = parse_edition(pages)
    link, = [r for r in graph['pages'][0]['links'] if r['relation'] == 'printed_reference']
    assert link['status'] == 'open' and link['reason'] == 'competing assignments'
    assert {option['targets'][0][1] for option in link['alternatives']} == set(ids)


def test_caption_group_from_file_without_a_source_register(tmp_path):
    path = tmp_path / 'atlas.json'
    main(['parse', str(BENCHMARK / 'atlas-example.json'), '--links', '--output', str(path)])
    graph = json.loads(path.read_bytes())
    page = graph['pages'][1]
    caption, = [link for link in page['links'] if link['relation'] == 'caption_picture']
    assert caption['status'] == 'linked'
    assert set(tuple(t) for t in caption['alternatives'][0]['targets']) == {(2, 'detection/map')}



def test_default_graph_compatibility_and_retired_launchers(tmp_path):
    src = str(BENCHMARK / 'atlas-example.json')
    graph = tmp_path / 'source.json'
    assert main(['parse', src, '--output', str(graph)]) == 0
    old_spelling = tmp_path / 'explicit.json'
    assert main(['parse', src, '--links', '--output', str(old_spelling)]) == 0
    assert graph.read_bytes() == old_spelling.read_bytes()
    from book_layout.document import read_outline
    outline = read_outline(graph)
    assert outline['coverage']['contents_destination']['linked'] == 2
    assert outline['pages'] == 4
    for retired in ('predict', 'supervise', 'figure-layout-controller', 'figure-manager'):
        with pytest.raises(SystemExit) as exc:
            main([retired])
        assert exc.value.code == 2

@pytest.mark.parametrize('volume', ['koto', 'shinto'])
def test_printed_smith_index(volume):
    from book_layout.document import parse_edition

    register = json.loads((BENCHMARK / 'results.json').read_text())['overnight_reader_tasks']
    pages = load_pages(BENCHMARK / f'fujishiro-{volume}.json.gz', with_structure=True)
    _, graph = parse_edition(pages)
    import gzip
    saved = gzip.decompress((BENCHMARK / f'fujishiro-{volume}-graph.json.gz').read_bytes())
    replayed = json.dumps(graph, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
    assert saved == replayed
    for row in register['index_rows'][volume]:
        source = graph['pages'][row['index_scan'] - 1]
        dest = graph['pages'][row['target_scan'] - 1]
        assert dest['original'] == row['original_sha256']
        assert dest['nodes'][row['heading']]['bbox'] == row['heading_bbox']
        assert source['nodes'][row['subject']]['number'] == row['printed_folio']
        links = {link['relation']: link for link in source['links'] if link['subject'] == row['subject']}
        for relation, key in [('listed_folio', 'folio/' + row['target_side']), ('contents_destination', row['heading'])]:
            link = links[relation]
            assert link['status'] == 'linked'
            assert list(map(tuple, link['alternatives'][0]['targets'])) == [(row['target_scan'], key)]

    views = json.loads((BENCHMARK / 'results.json').read_text())['overnight_source_paths']['views'][volume]
    additional = json.loads((BENCHMARK / 'results.json').read_text())['unseen_reader_examples']['fujishiro_views'][volume]
    leaves = json.loads((BENCHMARK / 'results.json').read_text())['four_edition_reader_questions']['fujishiro_end_matter'][volume]
    for leaf in leaves:
        page = graph['pages'][leaf['scan'] - 1]
        assert page['original'] == leaf['original']
        assignment = next(link for link in page['links'] if link['subject'] == 'leaf/' + leaf['side'] and link['relation'] == 'leaf_section')
        assert assignment['status'] == 'linked'
        (at, key), = assignment['alternatives'][0]['targets']
        assert graph['pages'][at-1]['nodes'][key]['publication_role'] == leaf['expected']
    for row in views + additional:
        page = graph['pages'][row['scan'] - 1]
        assert page['original'] == row['original']
        assert page['nodes'][row['subject']]['bbox'] == row['box']
        nodes = {(row['scan'], row['subject'])}
        relations = {'picture_entry','entry_heading','entry_context','entry_passages',
                     'panel_parent','paragraph_heading','picture_heading'}
        for _ in range(3):
            nodes |= {tuple(t) for scan,k in nodes for link in graph['pages'][scan-1]['links']
                      if link['subject'] == k and link['relation'] in relations and link['status'] == 'linked'
                      for opt in link['alternatives'] for t in opt['targets']}
        named = {(scan,k) for scan,k in nodes if graph['pages'][scan-1]['nodes'][k]['kind']=='heading'
                 and graph['pages'][scan-1]['nodes'][k]['role']=='dictionary_entry_heading'}
        assert named == {(row['heading_scan'],row['heading'])}

def test_observed_regions_preserve_source_and_allow_margin_overrun():
    from book_layout.document import with_observed_regions

    page = dict(scan=1, source='a' * 64, frame='print', dimensions=[100, 100],
                regions=[dict(id='body', kind='line', text='body', bbox=[12, 20, 85, 30])])
    observation = dict(scan=1, source=page['source'], frame='print', dimensions=[100, 100],
                       method='original inspected', render_sha256='b' * 64,
                       regions=[dict(id='aside', kind='caption', text='edge', bbox=[88, 20, 99, 31])])
    revised = with_observed_regions([page], [observation])
    assert len(page['regions']) == 1
    assert revised[0]['regions'][1]['observed_on']['render'] == 'b' * 64
    assert with_observed_regions(revised, [observation]) == revised
    with pytest.raises(ValueError, match='different original'):
        with_observed_regions([page], [dict(observation, source='c' * 64)])
    with pytest.raises(ValueError, match='overwrite'):
        with_observed_regions(revised, [dict(observation, method='different reading')])


def test_legend_continues_across_column_break():
    from book_layout.document import _numbered_legends

    pictures = {'left': {'bbox': [0, 10, 200, 395]}, 'right': {'bbox': [500, 10, 700, 395]}}
    nodes = {'mark1': {'kind': 'line', 'text': '1', 'bbox': [80, 400, 95, 420]},
             'mark2': {'kind': 'line', 'text': '2', 'bbox': [580, 400, 595, 420]}}
    for key, text, x, y in [('next', '2. Seed forms', 500, 553), ('tail', 'ment is visible.', 522, 505),
                            ('start', '1. Leaf growth', 30, 505), ('end', 'shows develop-', 51, 531)]:
        nodes[key] = {'kind': 'paragraph', 'role': 'caption', 'text': text, 'bbox': [x, y, x+330, y+22]}
    def groups():
        return {pic: lines for pic, _, lines in _numbered_legends(nodes, pictures, set(), [1000, 1000])}
    assert groups()['left'] == ['start', 'end', 'tail']
    nodes['end']['text'] = 'is complete.'
    assert groups()['left'] == ['start', 'end']


def test_source_bound_lexical_slots():
    from book_layout.document import parse_edition
    src='a'*64;ref='b'*64
    line=lambda k,t:dict(id=k,kind='line',text=t,bbox=[12,25,320,60])
    words=['橋 bridge','箸 chopsticks','端 edge'];page_ref=dict(source=ref,scan=8,regions=[line(str(i),t) for i,t in enumerate(words)])
    def opt(i):
     return dict(meaning=words[i].split()[1],citations=[dict(source=ref,scan=8,region=str(i),span=[0,len(words[i])],quote=words[i])])
    def read(options,expected):
     r=line('label','はし：□');r['lexical_slots']=[dict(span=[3,4],literal='□',candidates=options)]
     _,g=parse_edition([dict(source=src,scan=1,dimensions=[500,800],regions=[r],lexical_witnesses=[page_ref])])
     line_node=g['pages'][0]['nodes']['line/label'];slot,=line_node['lexical_slots'];assert slot['status']==expected and line_node['text']=='はし：□' and slot['literal']=='□'
     return slot
    pair=read([opt(0),opt(1)],'two_supported_meanings')
    bad=opt(1);bad['citations'][0]['quote']='unattested gloss'
    for choices in ([],[opt(0)],[opt(0),opt(0)],[opt(0),bad],[opt(0),opt(1),opt(2)]):read(choices,'unresolved')
    assert [item['meaning'] for item in pair['alternatives']] == ['bridge','chopsticks']


def test_vertical_paragraph_and_heading_follow_retained_columns():
    from book_layout.document import parse_edition
    text = 'ここから文章が続いて'
    regions = [dict(id='h',kind='line',text='資料の見出し',bbox=[198,8,215,110])]
    for i in range(12):
        x = 185 - i*13
        regions.append(dict(id=str(i),kind='line',text=text+('。' if i==3 else ''),bbox=[x,15,x+9,99]))
    # A separate alignment begins well below the article and provides a negative control.
    regions.append(dict(id='aside',kind='line',text=text,bbox=[58,135,67,218]))
    page=dict(scan=1,source='sheet',dimensions=[240,240],regions=regions,source_order=[r['id'] for r in regions])
    _, graph=parse_edition([page])
    pg=graph['pages'][0]
    links={(e['relation'],e['subject']):e for e in pg['links']}
    for rid in ('0','3','4','11'):
        para=links['line_paragraph','line/'+rid]['alternatives'][0]['targets'][0][1]
        assert links['paragraph_heading',para]['alternatives'][0]['targets']==((1,'display/h'),)
    assert links['line_paragraph','line/0']['alternatives']==links['line_paragraph','line/3']['alternatives']
    assert links['line_paragraph','line/4']['alternatives']!=links['line_paragraph','line/3']['alternatives']
    assert links['paragraph_heading','parsed_paragraph/aside']['status']=='open'


def test_contents_ranges_leave_shared_boundaries_and_gaps_open():
    from book_layout.document import parse_edition
    scan=lambda n: dict(scan=n,source='issue',dimensions=[80,80],
                        regions=[dict(kind='line',id='p',bbox=[12,25,63,30],text=f'Body on leaf {n}.')])
    pages=[scan(n) for n in (1,2,3,4,5,7)]
    def entry(k,end):
        return dict(id=k,title=k,end_scan=end,receipt='sheet-index',source='issue')
    pages[0]['article_openings']=[entry('first',7)]
    pages[2]['article_openings']=[entry('second',3)]
    _, graph=parse_edition(pages)
    scopes={p['scan']:next(e for e in p['links'] if e['relation']=='paragraph_heading') for p in graph['pages']}
    assert all(scopes[n]['alternatives'][0]['targets']==((1,'article/first'),) for n in (2,4,5))
    assert all(scopes[n]['status']=='open' for n in (1,3,7))
    pages[0]['article_openings'][0]['source']='another issue'
    with pytest.raises(ValueError,match='article interval'):
        parse_edition(pages)

    # A contents service identifies individual canvases even when the scanned originals differ.
    pages=[dict(scan(n),source=f'canvas/{n}',original_sha256=f'{n:064x}') for n in range(1,5)]
    section=dict(entry('chapter',4),source=pages[0]['original_sha256'],index_kind='section',range_id='r1',
                 next_range='r2',member_sources=[p['original_sha256'] for p in pages])
    pages[0]['article_openings']=[section]
    _,graph=parse_edition(pages)
    owners=[next(e for e in p['links'] if e['relation']=='paragraph_heading') for p in graph['pages']]
    assert [e['status'] for e in owners]==['open','linked','linked','open']
    assert owners[1]['alternatives'][0]['targets']==((1,'section-index/chapter'),)
    assert graph['pages'][0]['nodes']['section-index/chapter']['range_id']=='r1'
    section['member_sources'][1]='wrong-leaf'
    with pytest.raises(ValueError,match='ordered source canvases'):
        parse_edition(pages)


def test_only_locally_resolved_named_pdf_destinations_are_admitted():
    pdf = pytest.importorskip('pymupdf')
    from book_layout.document import pdf_outline

    class NamedDestinations:
        def __len__(self):
            return 3

        def resolve_names(self):
            return {'chapter': {'page': 1}, 'elsewhere': {'page': 0}}

        def get_toc(self, simple=False):
            return [[1, name, 2, {'kind': pdf.LINK_NAMED, 'nameddest': name, 'page': 1}]
                    for name in ('chapter', 'elsewhere', 'missing')]

    assert [r['title'] for r in pdf_outline(NamedDestinations())[2]] == ['chapter']


def test_pdf_outline_requires_printed_destination_and_parent(tmp_path):
    pdf = pytest.importorskip('pymupdf')
    from book_layout.document import pdf_pages, parse_edition

    path = tmp_path / 'atlas.pdf'
    pages = [('Field guide',), ('Wetland plants', 'Reeds', 'A reed grows here.'),
             ('Glossary',), ('Repeated title', 'Repeated title')]
    with pdf.open() as doc:
        for lines in pages:
            page = doc.new_page()
            for i, line in enumerate(lines):
                page.insert_text((72, 130 + 35 * i), line)
        doc.set_toc([[1, 'Field guide', 1], [2, 'Wetland plants', 2], [3, 'Reeds', 2],
                     [1, 'Glossary', 3], [1, 'Invisible opening', 4], [2, 'Repeated title', 4]])
        doc.save(path)
    tree, graph = parse_edition(pdf_pages(path))
    headings = {n['text']: (p['scan'], k, n) for p in graph['pages']
                for k, n in p['nodes'].items() if n.get('bookmark')}
    assert {k: v[2]['level'] for k, v in headings.items()} == {
        'Field guide': 1, 'Wetland plants': 2, 'Reeds': 3, 'Glossary': 1}
    assert headings['Glossary'][2]['publication_role'] == 'glossary'
    for child, parent in [('Wetland plants', 'Field guide'), ('Reeds', 'Wetland plants')]:
        scan, key, _ = headings[child]
        link, = (e for e in graph['pages'][scan-1]['links']
                 if e['subject']==key and e['relation']=='heading_parent')
        assert link['alternatives'][0]['targets'] == (headings[parent][:2],)
    assert tree['pages'][1]['paragraphs'][-1]['section'] == [2, headings['Reeds'][1].split('/', 1)[1]]


@pytest.mark.parametrize('offsets,has_ranked_child,expected', [([0, 14], False, 2), ([1, 15], False, 1), ([0, 14], True, 1)])
def test_contents_opening_rank_has_same_printed_span_and_registered_parent(offsets, has_ranked_child, expected):
    from book_layout.document import parse_edition

    pages = load_pages(BENCHMARK / 'atlas-example.json')
    pages[0]['section_openings'] = [dict(id='volume', title='Atlas', level=1, end_scan=4, receipt='contents')]
    pages[1]['section_openings'] = [dict(id='wetlands', title='Wetland plants', level=2, end_scan=3,
                                         receipt='contents', witness=dict(opening_offsets=offsets))]
    for page in pages:
        if not has_ranked_child:
            page['regions'] = [r for r in page['regions'] if r['id'] not in ('toc-sec', 'heading')]
        for region in page['regions']:
            if region['id'] == 'toc-ch':
                region['text'] = 'Wetland plants .... 10'
            if region['id'] == 'chapter':
                region.update(text='Wetland plants', offsets=[0, 14])
    tree, graph = parse_edition(pages)
    assert tree['sections'][0]['level'] == 1
    page = graph['pages'][1]
    node = page['nodes']['section/chapter']
    assert node['level'] == expected
    if expected == 2:
        assert node['forecast_level'] == 1 and node['rank_witness'] == [2, 'section/wetlands']
        parent, = (e for e in page['links'] if e['subject'] == 'section/chapter' and e['relation'] == 'heading_parent')
        assert parent['alternatives'][0]['targets'] == ((1, 'section/volume'),)
    else:
        assert 'rank_witness' not in node


def test_ordered_transcript_requires_every_literal_and_separator():
    from book_layout.document import parse_edition

    pages = load_pages(BENCHMARK / 'atlas-example.json')
    page = pages[1]
    page['source_order'] = ['chapter', 'heading', None, 'body']
    text = {r['id']: r.get('text', '') for r in page['regions']}
    page['ordered_transcript'] = '\n'.join(text.get(rid, '') for rid in page['source_order'])
    _, graph = parse_edition(pages)
    assert graph['pages'][1]['source_text_blocks'] == [[1, 2], [4, 4]]
    page['ordered_transcript'] = page['ordered_transcript'].replace('Valleys', 'Valley')
    _, graph = parse_edition(pages)
    assert 'source_text_blocks' not in graph['pages'][1]


def test_repeated_lines_keep_distinct_offsets_with_a_complete_order_witness():
    from book_layout.document import parse_edition

    page = dict(source='original', scan=1, dimensions=[300, 400],
                regions=[dict(id=k, kind='line', text='山川', bbox=[x, 10, x+12, 55])
                         for k, x in [('a', 200), ('b', 160)]],
                source_order=['a', None, 'b'], ordered_transcript='山川\n\n山川', selected_ocr='山川\n山川')
    _, graph = parse_edition([page])
    nodes = graph['pages'][0]['nodes']
    assert [nodes['line/'+k]['offsets'] for k in ('a', 'b')] == [[0, 2], [3, 5]]
    page['regions'][0]['offsets'] = [3, 5]
    _, graph = parse_edition([page])
    nodes = graph['pages'][0]['nodes']
    assert nodes['line/a']['offsets'] == [3, 5] and 'offsets' not in nodes['line/b']


def test_registered_level_skip_and_printed_folios():
    from book_layout.document import parse_edition

    pages = [dict(source='atlas',scan=i,dimensions=[300,400],regions=[
        dict(kind='line',id='folio',text=str(i+9),bbox=[140,375,160,385])]) for i in range(1,5)]
    for i, level, name, end in [(1,1,'volume',4),(2,3,'entry',3)]:
        pages[i-1]['section_openings']=[dict(id=name,title=name,level=level,end_scan=end,receipt='index')]
    _, graph = parse_edition(pages)
    edge, = (e for e in graph['pages'][1]['links'] if e['relation']=='heading_parent')
    assert edge['alternatives'][0]['targets'] == ((1,'section/volume'),)
    assert graph['pages'][1]['nodes']['section/entry']['level']==3
    for page in graph['pages']:
        assert page['nodes']['folio/page']['number']==page['scan']+9
        edge, = (e for e in page['links'] if e['relation']=='folio_evidence')
        assert edge['alternatives'][0]['targets']==((page['scan'],'line/folio'),)
        line = next(e for e in page['links'] if e['subject']=='line/folio' and e['relation']=='line_paragraph')
        assert line['structural_record']==[page['scan'],'folio/page']


def test_located_selected_line_preserves_neighboring_unpositioned_text():
    from hashlib import sha256
    from book_layout.document import parse_edition

    text='\r\nFirst line\r\n\r\nKnown title\nLast line'
    page=dict(scan=1,source='original',dimensions=[140,200],regions=[],selected_ocr=text)
    start=text.index('Known title')
    line=dict(id='selected:3',kind='line',text='Known title',offsets=[start,start+11],
              bbox=[12,30,70,45],optical_reading=dict(selected_text_line=4))
    check=dict(scan=1,source='original',frame=None,dimensions=page['dimensions'],
               render_sha256='a'*64,method='original page check',regions=[line])
    _,graph=parse_edition([page],observed_regions=[check])
    pg=graph['pages'][0]
    assert pg['selected_text_sha256']==sha256(text.encode()).hexdigest()
    assert pg['reading_order_basis']=='selected text with observed positions'
    lines=sorted((n for n in pg['nodes'].values() if n['kind']=='line'),key=lambda n:n['reading_index'])
    assert [(n['selected_text_line'],n['text'],n.get('bbox')) for n in lines]==[
        (2,'First line',None),(4,'Known title',line['bbox']),(5,'Last line',None)]
    line['text']='Other title'
    with pytest.raises(ValueError,match='complete selected text line'):
        parse_edition([page],observed_regions=[check])


def test_continued_registered_heading_stops_at_missing_leaf():
    from book_layout.document import parse_edition

    pages=[]
    registers=[]
    for scan in (1,2,3,5):
        regions=[dict(id='body',kind='line',text='The specimen is described here.',bbox=[24,55,250,70])]
        head=dict(kind='heading',role='heading')
        if scan==1:
            regions.insert(0,dict(id='opener',kind='line',text='FOREWORD',bbox=[24,20,120,37]))
            head.update(text='Foreword',regions=['opener'])
        pages.append(dict(scan=scan,source=str(scan),dimensions=[300,400],regions=regions))
        registers.append(dict(original=str(scan),register='layout',nodes={'heading/front':head,'paragraph/body':dict(
            kind='paragraph',role='body',section_key='front',regions=['body'])}))
    _, graph=parse_edition(pages,registers=registers)
    for p in graph['pages'][1:]:
        edge,=(e for e in p['links'] if e['subject']=='paragraph/body' and e['relation']=='paragraph_heading')
        if p['scan']<5:assert edge['alternatives'][0]['targets']==((1,'heading/front'),)
        else:assert edge['status']=='open'


def test_printed_panel_bounds_require_a_local_heading_and_all_source_lines():
    from book_layout.document import parse_edition
    import pytest

    page=dict(scan=1,source='sheet',dimensions=[250,250],regions=[
        dict(id=k,kind='line',text=t,bbox=b) for k,t,b in [
            ('title','Woodland', [10,10,58,24]),('second','Wetland',[70,10,122,24]),
            ('inside','Trees grow.',[15,75,75,87]),('unread','□□',[83,38,92,47]),('edge','Reeds grow.',[115,90,190,102])]])
    def panel(title):
        return dict(bbox=[5,5,145,130],title=title,exemplar_sha256='b'*64)
    def answers(*panels):
        obs=dict(scan=1,source='sheet',dimensions=[250,250],regions=[],method='printed frame and title',
                 render_sha256='a'*64,printed_panels=list(panels))
        _,doc=parse_edition([page],observed_regions=[obs])
        return {e['subject']:e for e in doc['pages'][0]['links'] if e['relation']=='paragraph_heading'}
    single=answers(panel('title'))
    assert single['parsed_paragraph/inside']['status']=='linked'
    assert 'b'*64 in single['parsed_paragraph/inside']['alternatives'][0]['basis'][0]
    assert single['parsed_paragraph/edge']['status']=='open'
    assert single['parsed_paragraph/unread']['status']=='open'
    assert answers(panel('title'),panel('second'))['parsed_paragraph/inside']['status']=='open'
    with pytest.raises(ValueError,match='bounded local title'):
        answers(dict(panel('title'),bbox=[65,5,145,130]))


def test_panel_match_requires_a_visible_title_and_independent_text():
    from book_layout.print_geometry import match_printed_panel
    np=pytest.importorskip('numpy')
    pytest.importorskip('cv2')
    pixels=np.random.default_rng(23).integers(0,256,size=(96,96),dtype=np.uint8)
    title=dict(text='Woodland',bbox=[.1,.1,.45,.25])
    lines=dict(title=title,year=dict(text='Annual issue',bbox=[.1,.3,.5,.4]),
               item=dict(text='Bark and roots',bbox=[.1,.5,.7,.6]))
    def compare(image, local):
        return match_printed_panel(pixels,image,lines,local,'title','Woodland')
    assert compare(pixels,lines)['title']=='title'
    assert compare(pixels,dict(lines,title=dict(title,bbox=[.7,.8,.95,.9]))) is None
    assert compare(pixels,dict(title=title,item=lines['item'])) is None
    assert compare(255-pixels,lines) is None


def test_optically_checked_local_heading_and_conflicting_readings():
    from book_layout.document import parse_edition

    regions=[dict(id=k,kind='line',text=t,bbox=[12,y,150,y+10]) for k,t,y in [
        ('first','Marsh plants',25),('second','Water birds',50),('body','Reeds prefer shallow water.',110)]]
    page=dict(scan=1,source='sheet',dimensions=[200,240],regions=regions)
    def observed(*titles):
        return dict(scan=1,source='sheet',dimensions=[200,240],render_sha256='a'*64,method='checked original',
                    regions=[],paragraph_headings=[dict(lines=['body'],titles=list(titles))])
    def result(observations):
        _,graph=parse_edition([page],observed_regions=observations)
        return next(e for e in graph['pages'][0]['links'] if e['subject']=='parsed_paragraph/body' and e['relation']=='paragraph_heading')
    assert result([])['status']=='open'
    wrapped=observed('first','second')
    wrapped['paragraph_headings'][0]['join_title_with']=' '
    _,graph=parse_edition([page],observed_regions=[wrapped])
    owner,=result([wrapped])['alternatives'][0]['targets']
    heading=graph['pages'][0]['nodes'][owner[1]]
    assert heading['text']=='Marsh plants Water birds' and heading['regions']==['first','second']
    wrapped['paragraph_headings'][0]['join_title_with']='/'
    with pytest.raises(ValueError,match='complete title lines'):result([wrapped])
    joint=result([observed('first','second')])
    assert joint['status']=='linked'
    assert joint['alternatives'][0]['targets']==((1,'display/first'),(1,'display/second'))
    assert result([observed('first'),observed('second')])['status']=='open'
    with pytest.raises(ValueError,match='distinct positioned'):result([observed('unknown')])

    item=observed('second')
    item['paragraph_headings'][0].update(enclosing='first',title_spans=[[0,5]])
    for reviews in ([item,observed('first')],[observed('first'),item,item]):
        _,graph=parse_edition([page],observed_regions=reviews)
        leaf=graph['pages'][0]
        edge={(e['subject'],e['relation']):e for e in leaf['links']}
        direct=edge['parsed_paragraph/body','paragraph_heading']
        assert direct['status']=='linked'
        _,item_key=direct['alternatives'][0]['targets'][0]
        assert leaf['nodes'][item_key]['text']=='Water'
        assert leaf['nodes'][item_key]['source_text_spans']==[['second',0,5]]
        assert edge[item_key,'heading_parent']['alternatives'][0]['targets']==((1,'display/first'),)
        assert edge['parsed_paragraph/body','enclosing_heading']['alternatives'][0]['targets']==((1,'display/first'),)
    competitor=observed('first','second')
    assert result([observed('first'),competitor,item])['status']=='open'
    item['paragraph_headings'][0]['title_spans']=[[0,40]]
    with pytest.raises(ValueError,match='outside its source text'):result([item])


def test_reviewed_nested_title_retains_the_superseded_interval():
    from book_layout.document import parse_edition

    pages = load_pages(BENCHMARK / 'atlas-example.json')[:2]
    scan = 3
    page = dict(scan=scan, source=pages[-1]['source'], dimensions=[600,800], regions=[
        dict(id=k, kind='line', text=t, bbox=[80,y,240,y+12]) for k,t,y in
        [('outer','Readers’ questions',80),('prompt','Which valley?',130),('answer','The northern valley.',160)]])
    pages.append(page)
    item = dict(lines=['answer'], titles=['prompt'], title_spans=[[0,13]], enclosing='outer')
    review = dict(scan=scan, source=page['source'], dimensions=page['dimensions'], regions=[],
                  render_sha256='d'*64, method='checked printed answer', paragraph_headings=[item])
    def parse(reviews):
        leaf = parse_edition(pages, observed_regions=reviews)[1]['pages'][-1]
        edge = next(e for e in leaf['links'] if (e['relation'],e['subject']) ==
                    ('paragraph_heading','parsed_paragraph/answer'))
        return leaf,edge
    _,base = parse([])
    prior, = base['alternatives']
    target, = prior['targets']
    assert target[0] < scan
    assert parse([review])[1]['status'] == 'open'
    item['supersedes'] = [target[0],'section/other']
    assert parse([review])[1]['status'] == 'open'
    item['supersedes'] = list(target)
    leaf,edge = parse([review])
    assert edge['status'] == 'linked'
    address, = edge['alternatives'][0]['targets']
    assert leaf['nodes'][address[1]]['text'] == 'Which valley?'
    saved = leaf['nodes'][edge['subject']]['superseded_heading']
    assert saved == dict(targets=[list(target)], basis=prior['basis'], render_sha256=review['render_sha256'])


def test_original_review_corrects_a_same_page_figure_label():
    from book_layout.document import parse_edition

    labels = {'article': 'Lake habitats', 'figure': 'Water depth', 'body': 'Reeds grow in shallow water.'}
    boxes = {'article': [20,20,150,35], 'figure': [170,50,260,62], 'body': [20,74,150,90]}
    page = dict(scan=1, source='page-image', dimensions=[300,400], regions=[
        dict(id=k, kind='line', text=t, bbox=boxes[k]) for k,t in labels.items()])
    nodes = {'heading/'+k: dict(kind='heading', role='heading', text=labels[k], regions=[k])
             for k in ('article','figure')}
    nodes['paragraph/body'] = dict(kind='paragraph', role='body', section_key='figure', regions=['body'])
    register = dict(original='page-image', register='layout', nodes=nodes)
    claim = dict(lines=['body'], titles=['article'])
    review = dict(scan=1, source='page-image', dimensions=[300,400], render_sha256='e'*64,
                  method='checked article column and neighboring figure', regions=[], paragraph_headings=[claim])
    def result():
        leaf = parse_edition([page], registers=[register], observed_regions=[review])[1]['pages'][0]
        edge = next(e for e in leaf['links'] if (e['subject'],e['relation'])==('paragraph/body','paragraph_heading'))
        return edge,leaf['nodes']['paragraph/body']
    assert result()[0]['status']=='open'
    claim['supersedes'] = [1,'heading/absent']
    assert result()[0]['status']=='open'
    claim['supersedes'] = [1,'heading/figure']
    edge,body = result()
    assert edge['status']=='linked' and edge['alternatives'][0]['targets']==((1,'heading/article'),)
    assert body['superseded_heading']['targets']==[[1,'heading/figure']]
    assert body['superseded_heading']['render_sha256']==review['render_sha256']


def test_passage_retrieval_preserves_shared_and_disputed_picture_targets():
    from kanji_translator.source_evidence import find_passages, printed_spellings
    source = 'a' * 64
    def page(scan, nodes, edges):
        return dict(scan=scan, original=source, source='example', dimensions=[100, 200], nodes=nodes, links=edges)
    def node(kind, text=''):
        return dict(kind=kind, text=text, bbox=[1, 2, 20, 25])
    def edge(subject, relation, status, *alternatives):
        return dict(subject=subject, relation=relation, status=status,
                    alternatives=[dict(targets=group, basis='printed reference') for group in alternatives])
    first = page(1, {'a':node('line','正廣'), 'b':node('line','正廣工'), 'c':node('line','forest')}, [
        edge('a','caption_picture','linked', [[2,'left'],[2,'right']]),
        edge('b','caption_picture','open', [[2,'left']], [[2,'right']])])
    second = page(2, {'left':node('picture'), 'right':node('picture')}, [
        edge('left','captioned_by','linked', [[1,'a']])])
    graph = dict(schema='book-layout-semantic-links-v2', pages=[first,second])
    full = find_passages(graph, ['正廣'], scan=1, prefer_images=True)
    assert [row['id'] for row in full['rows']] == ['a','b']
    shared, disputed = (row['image_links'][0] for row in full['rows'])
    assert find_passages(graph,['正廣'],brief=True,limit=1)['rows'][0]['linked_images'] == 2
    assert [im['id'] for im in shared['alternatives'][0]['images']] == ['left','right']
    assert disputed['status'] == 'open' and len(disputed['alternatives']) == 2
    brief = find_passages(graph,['正廣'],brief=True,limit=1,offset=1)
    assert brief['rows'][0]['linked_images'] == 0 and brief['rows'][0]['open_image_links'] == 1
    assert brief['frames']['1']['original'] == source
    assert find_passages(graph,['ore'])['matched_nodes'] == 0
    cited = dict(literal='地鉄・地金', printed_romaji='ji-gane', citations=[dict(locator='entry 1',source_sha256=source)])
    witnesses = printed_spellings('jigane', {'terms':[cited,dict(cited,citations=[])]})
    assert len(witnesses) == 1 and witnesses[0]['forms'] == ['ji-gane','地鉄・地金','地鉄','地金']


def test_numbered_reference_requires_one_local_caption_and_bounded_target():
    from kanji_translator.source_evidence import numbered_references
    nodes={'a':dict(kind='line',text='Figure 7. Sample',bbox=[0,20,25,22]),
           'b':dict(kind='line',text='See Figure 7.'),'c':dict(kind='line',text='See Figure 8.'),
           'im':dict(kind='detection',bbox=[0,0,25,20])}
    def caption(key,target):
        return dict(subject=key,relation='caption_picture',status='linked',
                    alternatives=[dict(targets=[[1,target]],basis=['printed'])])
    page=dict(scan=1,nodes=nodes,links=[caption('a','im')])
    edge,=numbered_references(page)
    assert edge['subject']=='b' and edge['alternatives'][0]['targets']==[(1,'im')]
    nodes['other']=dict(kind='detection',bbox=[30,0,50,20])
    nodes['d']=dict(kind='line',text='Figure 7. Another specimen')
    page['links'].append(caption('d','other'))
    assert list(numbered_references(page))==[]
    page['links']=[caption('a','absent')]
    assert list(numbered_references(page))==[]


def test_material_labels_require_cited_english_and_source_identity():
    from kanji_translator.glossary_bridge import material_labels
    from kanji_translator.source_evidence import printed_spellings
    sha='1'*64
    labels=material_labels({'results':{'bindings':[]}},'',{'pages':[dict(original=sha,source=sha,scan=7,
        nodes={'line/1':dict(kind='line',text='試料（test specimen）',bbox=[10,20,60,27])})]},
        binding_sha=sha,html_sha=sha,pdf_sha=sha)
    library={'materials':labels}
    witness,=printed_spellings('TEST  specimen',library)
    assert witness['forms']==['試料'] and witness['citations'][0]['locator']['scan']==7
    assert not printed_spellings('test',library)
    with pytest.raises(ValueError,match='identities differ'):
        material_labels({'results':{'bindings':[]}},'',{'pages':[dict(original=sha,source='other')]},
                        binding_sha=sha,html_sha=sha,pdf_sha=sha)
