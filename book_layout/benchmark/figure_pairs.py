"""Compare figure subjects and captions from two frozen forecasts on the same PDF."""

import argparse
import gzip
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from book_layout.benchmark.patent_claims import normalized
from book_layout.document import _figure_refs


def book_candidates(tree):
    captions = {tuple(c["start"]): c["lines"] for c in tree["captions"]}
    output = defaultdict(list)
    for page in tree["pages"]:
        regions = {r["id"]: r for r in page["regions"]}
        subjects = defaultdict(list)
        for item in page["figures"]:
            subjects[tuple(item["caption"])].append(item["bbox"])
        for edge in page["relations"]:
            if edge["kind"] != "caption_candidate":
                continue
            position = tuple(edge["passage"])
            opening = regions[position[1]]
            for (kind, number), span in _figure_refs(opening["text"]):
                if list(span) != edge["span"]:
                    continue
                lines = captions.get(position, [position])
                text = "".join(regions[k]["text"] for _, k in lines)
                output[(page["scan"], kind.casefold(), number.casefold())].append(
                    (opening["bbox"], text, subjects[position])
                )
    return output


def upstream_candidates(figures):
    def box(obj):
        return [obj[k] for k in ("x1", "y1", "x2", "y2")]

    output = defaultdict(list)
    for item in figures:
        key = (item["page"] + 1, item["figType"].casefold(), item["name"].casefold())
        output[key].append((box(item["captionBoundary"]), item["caption"], [box(item["regionBoundary"])]))
    return output


def overlap(a, b):
    intersection = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1])
    return intersection / (area - intersection) if area > intersection else 0


def prose_above_subject(page, key, local_box, upstream_box):
    """Check whether the proposed image absorbs prose explicitly discussing this figure."""
    left, top, right, _ = upstream_box
    if top >= local_box[1] or overlap(local_box, upstream_box) <= 0:
        return False
    prose = []
    for region in page["regions"]:
        box = region.get("bbox")
        text = region.get("text", "")
        if not box or region.get("mode") != "horizontal" or len(text.split()) < 6:
            continue
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        if left <= cx <= right and top <= cy < local_box[1] and box[2] - box[0] >= (right - left) / 2:
            prose.append(text)
    return len(prose) >= 2 and any(label == key[1:] for text in prose for label, _ in _figure_refs(text))


def compare(tree, figures, annotations):
    local = book_candidates(tree)
    upstream = upstream_candidates(figures)
    # Select by a unique returned number, type and physical page before consulting the annotations.
    fallback = dict(local)
    fallback.update({key: values for key, values in upstream.items() if len(values) == 1})
    guarded = dict(fallback)
    pages = {page["scan"]: page for page in tree["pages"]}
    for key in upstream.keys() & local.keys():
        if len(upstream[key]) == len(local[key]) == 1:
            local_boxes, remote_boxes = local[key][0][2], upstream[key][0][2]
            if len(local_boxes) == len(remote_boxes) == 1 and prose_above_subject(
                pages[key[0]], key, local_boxes[0], remote_boxes[0]
            ):
                guarded[key] = local[key]
    results = []
    for g in annotations:
        key = (g["page"], g["figure_type"].casefold(), g["name"].casefold())
        row = dict(scan=key[0], kind=g["figure_type"], label=g["name"])
        x, y, u, v = g["caption_bb"]
        for method, candidates in [
            ("local", local),
            ("upstream", upstream),
            ("fallback", fallback),
            ("guarded", guarded),
        ]:
            anchored = [
                (text, boxes)
                for cap, text, boxes in candidates.get(key, [])
                if x - 2 <= (cap[0] + cap[2]) / 2 <= u + 2 and y - 2 <= (cap[1] + cap[3]) / 2 <= v + 2
            ]
            boxes = [box for _, choices in anchored for box in choices]
            best = max((overlap(box, g["region_bb"]) for box in boxes), default=0)
            correct_box = len(boxes) == 1 and best >= 0.8
            caption = any(normalized(t) == normalized(g["caption"]) for t, _ in anchored)
            row[method] = dict(
                anchored=bool(anchored),
                box=correct_box,
                caption=caption,
                joint=correct_box and caption,
                best_iou=round(best, 4),
            )
        results.append(row)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("tree", type=Path, help="Frozen parser JSON or .json.gz for the source PDF")
    parser.add_argument("upstream", type=Path, help="PDFFigures2 batch CLI data output from that PDF")
    parser.add_argument("annotations", type=Path, help="Upstream conference annotations.json")
    parser.add_argument("paper", help="The publication key in the annotations")
    args = parser.parse_args()
    raw = args.tree.read_bytes()
    tree = json.loads(gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw)
    with args.pdf.open("rb") as stream:
        source = hashlib.file_digest(stream, "sha256").hexdigest()
    if any(p["source"] != source for p in tree["pages"]):
        raise ValueError("The tree does not describe this PDF")
    output = args.upstream.read_bytes()
    votes = compare(
        tree, json.loads(output), json.loads(args.annotations.read_bytes())[args.paper]["figures"]
    )
    print(
        json.dumps(
            dict(
                source=source,
                parser_forecast=tree["forecast"],
                upstream_sha256=hashlib.sha256(output).hexdigest(),
                votes=votes,
            )
        )
    )


def evaluate_edition_queries(folder, cases, *, known_scan=True):
    """Replay source-first questions about a literal and the particular illustration it identifies."""
    from kanji_translator.source_evidence import find_passages
    import gzip

    graphs={}
    results=[]
    def contains(box, pt):
        return bool(box and pt and box[0]<=pt[0]<=box[2] and box[1]<=pt[1]<=box[3])
    for case in cases:
        vol,scan=case['volume'],case['scan']
        if vol not in graphs:
            with gzip.open(folder/f'fujishiro-{vol}-graph.json.gz','rt',encoding='utf-8') as stream:
                graphs[vol]=json.load(stream)
        page=next(p for p in graphs[vol]['pages'] if p['scan']==scan)
        if page['source']!=case['original'] or page['original']!=case['original_sha256'] or page['dimensions']!=case['dimensions']:
            raise ValueError('Print witness belongs to a different frame')
        terms=[case['query'],*case['aliases']]
        found=find_passages(graphs[vol],terms,scan=scan if known_scan else None,prefer_images=bool(case['inside_subject']),limit=3,
                            **case.get('scope_query',{}))
        point=case['text_point'];w,h=page['dimensions'];inside=case['inside_subject'];outside=case['outside_subject']
        text=[];picture=[];offers=[];candidates=[];wrong_proposals=0;wrong_linked=0;context=[]
        for pos,row in enumerate(found['rows'],1):
            b=row['bbox']
            # One glyph of tolerance for the point placed by the reviewer on the original.
            if row['original']==case['original_sha256'] and b and contains([b[0]-.012*w,b[1]-.012*h,b[2]+.012*w,b[3]+.012*h],point):
                text.append(pos)
            if any(im['original']==case['original_sha256'] and contains(im['bbox'],inside)
                   and not contains(im['bbox'],outside) for im in row.get('entry_image_examples',[])):
                context.append(pos)
            offered=False;exact=False
            for link in row['image_links']:
                if link['status'] not in ('linked','proposed'):continue
                for a in link['alternatives']:
                    boxes=[im['bbox'] for im in a['images']]
                    if not boxes:continue
                    offered |= link['status']=='linked'
                    points=case.get('subject_points') or [inside]
                    if (inside and all(im['original']==case['original_sha256'] and not contains(im['bbox'],outside)
                                       and any(contains(im['bbox'],p) for p in points) for im in a['images'])
                            and all(any(contains(b,p) for b in boxes) for p in points)):
                        if link['status']=='linked':exact=True
                        else:candidates.append(pos)
                    elif link['status']=='proposed':
                        wrong_proposals+=1
                    elif inside:
                        wrong_linked+=1
            if offered:offers.append(pos)
            if exact:picture.append(pos)
        results.append(dict(id=case['id'],matched=found['matched_nodes'],text_rank=min(text,default=None),
                            image_rank=min(picture,default=None),image_offered=bool(offers),image_asked=bool(inside),
                            candidate_rank=min(candidates,default=None),wrong_proposals=wrong_proposals,
                            wrong_linked=wrong_linked,joint_rank=min(set(text)&set(picture),default=None),
                            entry_example_rank=min(context,default=None)))
    return results


def optical_scores(cases, pages):
    """Grade an original-only model transcription against independently marked literal and subject positions."""
    by_id = {p['id']:p for p in pages}
    totals = dict(folios=0, literals=0, joint=0, unillustrated=0)
    for c in cases:
        p = by_id.get(c['id'], {})
        x,y,r,b = c['crop']
        width,height = c['display']
        a,t = c['text_point']
        tx = (10+(a-x)*width/(r-x))/710
        ty = (27+(t-y)*height/(b-y))/825
        boxes = c['marked_views']
        totals['folios'] += p.get('folio') == c['folio']
        eligible = [i for i in p.get('items',[]) if c['query'] in i.get('literal','') and len(i.get('text_point',[]))==2
                    and abs(i['text_point'][0]/1000-tx)<=.045 and abs(i['text_point'][1]/1000-ty)<=.10]
        totals['literals'] += bool(eligible)
        def contains(point, box):
            return len(point)==2 and box[0]<=.710*point[0]<=box[2] and box[1]<=.825*point[1]<=box[3]
        totals['joint'] += bool(boxes) and any(
            all(any(contains(pt,box) for pt in item['pictures']) for box in boxes)
            and all(any(contains(pt,box) for box in boxes) for pt in item['pictures']) for item in eligible)
        totals['unillustrated'] += not boxes and any(not i['pictures'] for i in eligible)
    return totals


def edition_benchmark(folder):
    frozen=json.loads((folder/'results.json').read_bytes())['source_retrieval_and_images']
    measures={}
    for name in ('reviewed','fresh','prospective'):
        sample=frozen if name=='reviewed' else frozen[name]
        for mode in ('known_scan','whole_edition'):
            rows=evaluate_edition_queries(folder,sample['cases'],known_scan=mode=='known_scan')
            if rows!=sample[mode]:
                raise SystemExit(f'{name} {mode} differs from the published source checks')
            measures[name+'_'+mode]=rows
    audit = frozen['plate_review_comparison']
    checked = evaluate_edition_queries(folder, audit['checked_cases'], known_scan=True)
    if checked != audit['checked_known_scan']:
        raise SystemExit('Reviewed pairs differ from the published scan-specific retrieval')
    if evaluate_edition_queries(folder, audit['checked_cases'], known_scan=False) != audit['checked_whole_edition']:
        raise SystemExit('Reviewed pairs differ from the published whole-edition retrieval')
    study = frozen.get('occurrence_context')
    if study:
        repaired = frozen['plate_review_comparison']['checked_cases']
        cases = [dict(c,scope_query={'folio':n}) for c,n in zip(repaired,study['printed_folios'],strict=True)]
        if evaluate_edition_queries(folder,cases,known_scan=False) != study['scores']['rep_folio']:
            raise SystemExit('Printed-folio retrieval differs from the release')
        for trial in study['optical_trials']:
            if optical_scores(study['fresh_cases'],trial['pages']) != trial['score']:
                raise SystemExit('Original-only reader scores differ from the release')
    print(json.dumps(measures, ensure_ascii=False))


if __name__ == "__main__":
    import sys
    if sys.argv[1:]==['--edition-lookup']:
        edition_benchmark(Path(__file__).resolve().parent)
    else:
        main()
