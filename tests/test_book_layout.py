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


def test_contents_to_image_and_marginal_note(tmp_path):
    output = tmp_path / 'tree.json'
    with patch.object(socket.socket, 'connect', side_effect=AssertionError('network access')):
        assert main(['parse', str(BENCHMARK / 'atlas-example.json'), '--output', str(output)]) == 0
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
