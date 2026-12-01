"""Parse complete editions from retained text, geometry and source-bound observations."""

import argparse
import json
import os
import sys


def require_registry():
    from importlib.util import find_spec
    try:
        available = find_spec('db.library_store') is not None
    except ModuleNotFoundError:
        available = False
    if not available:
        raise SystemExit('Corpus command requires the external registry and reader adapters. For local evidence use parse INPUT or verify BEFORE AFTER HELD.')


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    pair=commands.add_parser('counterparts',help='Compare headings in two previously parsed editions through a cited bilingual lexicon')
    pair.add_argument('first')
    pair.add_argument('second')
    pair.add_argument('lexicon',help='Bilingual dictionary with terms, printed readings and source citations')
    pair.add_argument('--scan',type=int,help='Return proposals on this source scan')
    find=commands.add_parser('find',help='Find cited passages and their recorded image links in a saved edition graph')
    find.add_argument('file')
    find.add_argument('query',nargs='+',help='Literal spelling and any source-supported aliases')
    find.add_argument('--lexicon', help='JSON or gzip lexicon with printed readings and cited headwords')
    find.add_argument('--folio', type=int, help='Restrict a query to a witnessed printed page number')
    find.add_argument('--near', help='Require these printed words on the same leaf or undivided frame')
    find.add_argument('--scan',type=int)
    find.add_argument('--brief', action='store_true', help='Return compact passages and image-link counts for first-pass retrieval')
    find.add_argument('--offset',type=int,default=0)
    find.add_argument('--limit',type=int,default=5)
    find.add_argument('--images',action='store_true',help='Rank records with image relations first')
    outline=commands.add_parser('outline',help='Read the headings and coverage from a saved document tree or corpus index')
    outline.add_argument('file',help='Frozen JSON or gzip tree, or an index.json when using --work')
    outline.add_argument('--work',help='Work key in the supplied index')
    parse=commands.add_parser('parse',help='Infer the hierarchy of a whole PDF or a set of existing OCR regions')
    parse.add_argument('file',nargs='?',help='PDF, DjVuXML OCR, or JSON with a pages array')
    parse.add_argument('--manifest',help='Use the selected corpus manifest with --work')
    parse.add_argument('--work',help='Edition in the manifest')
    export=parse.add_mutually_exclusive_group()
    export.add_argument('--tree',action='store_true',help='Export the intermediate layout tree for forecast comparisons')
    export.add_argument('--links',action='store_true',help=argparse.SUPPRESS)  # Old explicit spelling of the default.
    parse.add_argument('--page',type=int,help='Return one scan after fitting the entire edition')
    parse.add_argument('--regions',help='Observed regions or paragraph-to-heading assignments on a source-identified render')
    parse.add_argument('--renders',help='JSON manifest of source-identified contents or footer images for local Tesseract')
    parse.add_argument('--feedback',help='JSON with source-bound observed corrections from a previously frozen prediction')
    parse.add_argument('--prior',help='A witnessed column-spacing prior saved by learn-columns')
    learn=commands.add_parser('learn-columns',help='Fit relative spacing and head length from observed neighboring columns')
    learn.add_argument('file')
    learn.add_argument('evidence')
    parse.add_argument('--output',help='Write JSON atomically to this file')
    replay=commands.add_parser('replay',help='Score the published heading correction on the matching printer manual')
    replay.add_argument('pdf',help='Original printer-driver-foo2zjs manual PDF')
    verify=commands.add_parser('verify',help='Compare frozen trees against held source observations')
    verify.add_argument('before')
    verify.add_argument('after')
    verify.add_argument('observations')
    read=commands.add_parser('read',help='Read the selected edition page, paragraph fields, images and source-bound links')
    read.add_argument('manifest')
    read.add_argument('work')
    read.add_argument('page',type=int)
    benchmark=commands.add_parser('benchmark',help='Refresh the three-edition benchmark from PostgreSQL')
    benchmark.add_argument('manifest')
    patterns = commands.add_parser('patterns', help='Show the observed layout hierarchy and current rules of one edition')
    patterns.add_argument('work')
    inspect = commands.add_parser('inspect', help='Reopen a scored page, its rectangles and bounded alternatives')
    inspect.add_argument('work')
    inspect.add_argument('page', type=int)
    inspect.add_argument('--forecast',help='Reopen a particular frozen prediction on this page')
    inspect.add_argument('--comparison',help='Check a frozen --compare receipt against both readers with --semantics')
    inspect.add_argument('--semantics',action='store_true',help='Read the stored passage assignments and reader evidence')
    prepare = commands.add_parser('prepare-censuses', help='Prepare the next ranked source layout censuses from retained geometry')
    prepare.add_argument('manifest')
    prepare.add_argument('layout_pilot')
    prepare.add_argument('--limit', type=int, default=12)
    prepare.add_argument('--seconds', type=float, default=30)
    options = parser.parse_args(args)
    lock_path = os.environ.get('BOOK_LAYOUT_RUN_LOCK')
    if lock_path and options.command == 'parse':
        import fcntl
        with open(lock_path, 'a') as slot:
            fcntl.flock(slot, fcntl.LOCK_EX)
            return dispatch(options, parser)
    return dispatch(options, parser)


def dispatch(options, parser):
    if options.command=='find':
        from kanji_translator.source_evidence import find_passages, printed_spellings
        import gzip
        from pathlib import Path
        def read(name):
            path = Path(name)
            with (gzip.open(path, 'rt', encoding='utf-8') if path.suffix == '.gz' else path.open(encoding='utf-8')) as stream:
                return json.load(stream)
        terms = options.query
        witnesses = printed_spellings(terms[0], read(options.lexicon)) if options.lexicon else []
        forms = list(dict.fromkeys([*terms, *(f for row in witnesses for f in row['forms'])]))
        report = find_passages(read(options.file), forms, scan=options.scan, limit=options.limit,
                               offset=options.offset, prefer_images=options.images, brief=options.brief,
                               folio=options.folio, near=options.near)
        if options.lexicon:
            report['printed_spellings'] = witnesses
        print(json.dumps(report, ensure_ascii=False, separators=(',', ':')))
        return 0
    if options.command=='counterparts':
        import gzip
        from pathlib import Path
        from .document import compare_editions
        def read(filename):
            p=Path(filename)
            with (gzip.open(p,'rt',encoding='utf-8') if p.suffix=='.gz' else p.open(encoding='utf-8')) as stream:
                return json.load(stream)
        result=compare_editions(read(options.first),read(options.second),read(options.lexicon))
        if options.scan is not None:
            result['matched_headings']=[r for r in result['matched_headings'] if r['subject'][0]==options.scan]
        print(json.dumps(result,ensure_ascii=False))
        return 0
    if options.command=='outline':
        from .document import read_outline
        print(json.dumps(read_outline(options.file,options.work),ensure_ascii=False))
        return 0
    if options.command=='learn-columns':
        from pathlib import Path
        from .document import fit_column_prior,load_pages
        print(json.dumps(fit_column_prior(load_pages(options.file),json.loads(Path(options.evidence).read_bytes())),ensure_ascii=False))
        return 0
    if options.command not in ('verify','replay') and (options.command != 'parse' or options.manifest):
        require_registry()
    if options.command=='replay':
        from pathlib import Path
        from .document import compare_books, infer_book, pdf_pages
        fixture = Path(__file__).parent / 'benchmark' / 'printer-heading-check-37e2bfe566.json'
        evidence = json.loads(fixture.read_text())
        pages = pdf_pages(options.pdf)
        # This frozen visual forecast predates ingestion of the publisher's PDF outline.
        for page in pages:
            page.pop('pdf_outline',None)
        before = infer_book(pages)
        after = infer_book(pages, evidence['training'])
        counts = compare_books(before, after, evidence['held'])['counts']
        print(json.dumps(counts, sort_keys=True))
        return int(counts != evidence['expected_counts'])
    if options.command=='verify':
        from pathlib import Path
        from .document import compare_books
        data=[json.loads(Path(f).read_text()) for f in (options.before,options.after,options.observations)]
        if any(t.get('schema') in ('book-layout-semantic-links-v1','book-layout-semantic-links-v2') for t in data[:2]):
            parser.error('Forecast comparison requires intermediate trees. Export both editions with parse --tree.')
        print(json.dumps(compare_books(*data),ensure_ascii=False))
        return 0
    if options.command=='parse':
        from pathlib import Path
        from tempfile import NamedTemporaryFile
        from .document import load_pages,parse_edition
        if bool(options.work)!=bool(options.manifest) or bool(options.file)==bool(options.work):
            parser.error('Supply a PDF/JSON file or both --manifest and --work')
        if options.output and options.file and Path(options.file).resolve()==Path(options.output).resolve():
            parser.error('Output would overwrite the input')
        calibration=json.loads(Path(options.feedback).read_text()) if options.feedback else None
        prior=json.loads(Path(options.prior).read_bytes()) if options.prior else None
        registers=None
        if options.file:
            pages=load_pages(options.file,with_structure=not options.tree)
        else:
            from db.library_store import connect
            from .sources import corpus_observations,edition_registers
            with connect(readonly=True) as db:
                pages=list(corpus_observations(db,options.manifest,options.work))
                if not options.tree:registers=edition_registers(db,options.manifest,options.work)
        observed=json.loads(Path(options.regions).read_bytes()) if options.regions else None
        if options.renders:
            from .print_geometry import read_contents_renders
            observed=[*(observed or []),*read_contents_renders(pages,options.renders)]
        _,result=parse_edition(pages,registers=registers,calibration=calibration,prior=prior,tree_export=options.tree,observed_regions=observed)
        if options.page is not None:
            result['pages']=[p for p in result['pages'] if p['scan']==options.page]
            if not result['pages']:
                parser.error('Requested scan absent')
        if options.output:
            target=Path(options.output)
            with NamedTemporaryFile('w',encoding='utf-8',dir=target.parent,delete=False) as stream:
                temporary=Path(stream.name)
                try:
                    json.dump(result,stream,ensure_ascii=False,allow_nan=False)
                    stream.write('\n')
                    stream.flush()
                    temporary.replace(target)
                finally:
                    temporary.unlink(missing_ok=True)
        else:
            print(json.dumps(result,ensure_ascii=False,allow_nan=False))
        return 0
    if options.command=='read':
        from db.library_store import connect
        from .sources import selected_edition_pages
        with connect(readonly=True) as db:
            page,=selected_edition_pages(db,options.manifest,options.work,[options.page],include_reviews=True)
            print(json.dumps(page,ensure_ascii=False,indent=2))
        return 0
    if options.command=='benchmark':
        from db.library_store import connect
        from .sampling import benchmark_report
        with connect() as db,db.transaction():
            print(json.dumps(benchmark_report(db,options.manifest),ensure_ascii=False))
        return 0
    if options.command=='prepare-censuses':
        from db.library_store import connect
        from .sources import prepare_discovery_censuses
        with connect(readonly=options.limit==0) as db:
            print(json.dumps(prepare_discovery_censuses(db,options.manifest,options.layout_pilot,
                                                       options.limit,seconds=options.seconds),ensure_ascii=False))
        return 0
    if options.command in ('patterns','inspect'):
        from db.library_store import connect
        from .sampling import inspect_page
        with connect(readonly=True) as db:
            if options.command=='inspect':
                if options.comparison and not options.semantics:parser.error('--comparison requires --semantics')
                record=inspect_page(db,options.work,options.page,semantics=options.semantics,forecast=options.forecast,comparison=options.comparison)
            else:
                from ndl.compare_document_ocr import _figure_audit_receipt
                from .sampling import edition_state
                record=edition_state(db,options.work)
                record['hierarchy']=_figure_audit_receipt(db,record['census'])['meta'] if record['census'] else None
            print(json.dumps(record,ensure_ascii=False,indent=2))
        return 0



if __name__ == '__main__':
    raise SystemExit(main())
