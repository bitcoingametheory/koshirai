"""Run the source controller or its workstation supervisor."""

import argparse
import json
import sys
from datetime import datetime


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
    if args[:1] in (['supervise'], ['figure-manager']):
        from .supervision import supervise_figures
        return supervise_figures(args[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    outline=commands.add_parser('outline',help='Read the headings and coverage from a saved document tree or corpus index')
    outline.add_argument('file',help='Frozen JSON or gzip tree, or an index.json when using --work')
    outline.add_argument('--work',help='Work key in the supplied index')
    parse=commands.add_parser('parse',help='Infer the hierarchy of a whole PDF or a set of existing OCR regions')
    parse.add_argument('file',nargs='?',help='PDF, DjVuXML OCR, or JSON with a pages array')
    parse.add_argument('--manifest',help='Use the selected corpus manifest with --work')
    parse.add_argument('--work',help='Edition in the manifest')
    parse.add_argument('--links',action='store_true',help='Resolve source relationships with their coordinates, evidence and alternatives')
    parse.add_argument('--page',type=int,help='Return one scan after fitting the entire edition')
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
    controller = commands.add_parser('predict', aliases=['figure-layout-controller'])
    controller.add_argument('manifest')
    controller.add_argument('layout_pilot')
    controller.add_argument('deadline', type=datetime.fromisoformat)
    commands.add_parser('supervise', help='Monitor workers, evidence and budget')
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
    inspection=inspect.add_mutually_exclusive_group()
    inspection.add_argument('--recheck',action='store_true',help='Recover the missing observation for the frozen forecast')
    inspection.add_argument('--reforecast',action='store_true',help='Replay the current parser on this original and preserve both predictions')
    inspection.add_argument('--compare',action='store_true',help='Freeze competing passage owners on existing Fujishiro rectangles')
    inspection.add_argument('--semantics',action='store_true',help='Show literal passages, entry fields and both independent picture assignments')
    prepare = commands.add_parser('prepare-censuses', help='Prepare the next ranked source layout censuses from retained geometry')
    prepare.add_argument('manifest')
    prepare.add_argument('layout_pilot')
    prepare.add_argument('--limit', type=int, default=12)
    prepare.add_argument('--seconds', type=float, default=30)
    options = parser.parse_args(args)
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
        before = infer_book(pages)
        after = infer_book(pages, evidence['training'])
        counts = compare_books(before, after, evidence['held'])['counts']
        print(json.dumps(counts, sort_keys=True))
        return int(counts != evidence['expected_counts'])
    if options.command=='verify':
        from pathlib import Path
        from .document import compare_books
        data=[json.loads(Path(f).read_text()) for f in (options.before,options.after,options.observations)]
        print(json.dumps(compare_books(*data),ensure_ascii=False))
        return 0
    if options.command=='parse':
        from pathlib import Path
        from tempfile import NamedTemporaryFile
        from .document import infer_book,load_pages,semantic_graph
        if bool(options.work)!=bool(options.manifest) or bool(options.file)==bool(options.work):
            parser.error('Supply a PDF/JSON file or both --manifest and --work')
        if options.output and options.file and Path(options.file).resolve()==Path(options.output).resolve():
            parser.error('Output would overwrite the input')
        calibration=json.loads(Path(options.feedback).read_text()) if options.feedback else None
        prior=json.loads(Path(options.prior).read_bytes()) if options.prior else None
        if options.file:
            pages=load_pages(options.file,with_structure=options.links)
            registers=[p.pop('source_structure',{}) for p in pages]
            result=infer_book(pages,calibration,prior=prior)
            if options.links:result=semantic_graph(result,registers)
        else:
            from db.library_store import connect
            from .sources import corpus_observations
            with connect(readonly=True) as db:
                result=infer_book(corpus_observations(db,options.manifest,options.work),calibration,prior=prior)
                if options.links:
                    from .sources import BENCHMARK_WORKS,selected_edition_pages,semantic_register
                    registers=None
                    if options.work in BENCHMARK_WORKS:
                        selected=selected_edition_pages(db,options.manifest,options.work)
                        registers=(semantic_register(p) for p in selected)
                    result=semantic_graph(result,registers)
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
        with connect(readonly=not (getattr(options,'recheck',False) or getattr(options,'reforecast',False) or getattr(options,'compare',False))) as db:
            if options.command=='inspect':
                if options.comparison and not options.semantics:parser.error('--comparison requires --semantics')
                record=inspect_page(db,options.work,options.page,recheck=options.recheck,reforecast=options.reforecast,compare=options.compare,semantics=options.semantics,forecast=options.forecast,comparison=options.comparison)
            else:
                from ndl.compare_document_ocr import _figure_audit_receipt
                from .sampling import edition_state
                record=edition_state(db,options.work)
                record['hierarchy']=_figure_audit_receipt(db,record['census'])['meta'] if record['census'] else None
            print(json.dumps(record,ensure_ascii=False,indent=2))
        return 0
    from .control import figure_layout_controller
    return figure_layout_controller(options.manifest, options.layout_pilot, options.deadline.timestamp())


if __name__ == '__main__':
    raise SystemExit(main())
