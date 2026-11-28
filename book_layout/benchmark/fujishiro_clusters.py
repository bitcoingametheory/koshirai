"""Test cross-volume section transfer from geometry, or predict from the source text and sequence."""

from pathlib import Path
import argparse, gzip, hashlib, json, importlib.metadata
from collections import Counter


def run(source):
    import pandas as pd
    import pagexml.model.physical_document_model as pdm
    from archival_structures.analysis.relational_layout_clustering import cluster_relational_layouts

    all_pages = []
    features = {}
    labels = {}
    refs = {}

    def rect(a, b, c, d):
        return pdm.Coords([(a, b), (c, b), (c, d), (a, d)])

    for vol in ("koto", "shinto"):
        f = source / ("fujishiro-" + vol + ".json.gz")
        raw = f.read_bytes()
        book = json.loads(gzip.decompress(raw))
        refs[vol] = hashlib.sha256(raw).hexdigest()
        known = {}
        for p in book["pages"]:
            for e in p.get("section_openings", []):
                for scan in range(p["scan"], e["end_scan"] + 1):
                    known[scan] = e["title"]
        for p in book["pages"]:
            w, h = p["dimensions"]
            sid = vol + "_" + str(p["scan"]).zfill(4)
            lines = []
            labels[sid] = known.get(p["scan"])
            for r in p["regions"]:
                if not r.get("text") or not r.get("bbox"):
                    continue
                x, y, right, bottom = r["bbox"]
                a, c = round(1000 * y / h), round(1000 * bottom / h)
                top, bt = round(1000 * (1 - right / w)), round(1000 * (1 - x / w))
                if a >= c or top >= bt:
                    continue
                # Rotate the spread so downward glyph flow runs horizontally to the right.
                line = pdm.PageXMLTextLine(doc_id=r["id"], coords=rect(a, top, c, bt), text=r["text"])
                lines.append(line)
                features[sid, r["id"]] = sum(c - a > threshold for threshold in (30, 120, 300))
            all_pages.append(
                pdm.PageXMLScan(
                    doc_id=sid,
                    coords=rect(0, 0, 1000, 1000),
                    text_regions=[
                        pdm.PageXMLTextRegion(doc_id=sid + "r", coords=rect(0, 0, 1000, 1000), lines=lines)
                    ],
                )
            )
    series = pd.Series(features)
    clusters, pattern = cluster_relational_layouts(all_pages, series, max_diff=20, min_cluster_size=5)

    def transfer(train, held):
        votes = {}
        allvotes = Counter()
        stats = Counter()
        out = []
        for k, v in labels.items():
            if not v or not k.startswith(train):
                continue
            c = int(clusters[k])
            votes.setdefault(c, Counter())[v] += 1
            allvotes[v] += 1
        baseline = allvotes.most_common(1)[0][0]
        for k, v in labels.items():
            if not v or not k.startswith(held):
                continue
            c = int(clusters[k])
            vs = votes.get(c, Counter())
            guess = vs.most_common(1)[0][0] if c >= 0 and vs else None
            tie = len(vs) > 1 and vs.most_common(2)[0][1] == vs.most_common(2)[1][1]
            guess = None if tie else guess
            out.append(dict(page=k, truth=v, cluster=c, guess=guess, baseline=baseline))
            stats["asked"] += 1
            stats["correct"] += guess == v
            stats["unassigned"] += guess is None
            stats["majority_correct"] += v == baseline
        return dict(
            counts=stats,
            per_section={
                v: dict(
                    correct=sum(r["guess"] == v for r in out if r["truth"] == v),
                    asked=sum(r["truth"] == v for r in out),
                )
                for v in sorted(set(r["truth"] for r in out))
            },
            pages=out,
        )

    r = dict(
        repository="Data-Scopes/archival-structures",
        inputs=refs,
        method="Unmodified cluster_relational_layouts. Pooled unlabelled geometry, max_diff 20, HDBSCAN min cluster 5. Per-line length bins after rotating Japanese spreads. Only source-volume section labels name clusters. No prediction from noise, an unseen cluster, or a tie.",
        lines=len(features),
        pages=len(all_pages),
        features=pattern.vocab_size,
        clusters=dict(Counter(int(a) for a in clusters)),
        versions={
            p: importlib.metadata.version(p) for p in ("pagexml-tools", "hdbscan", "pandas", "scikit-learn")
        },
        koto_to_shinto=transfer("koto", "shinto"),
        shinto_to_koto=transfer("shinto", "koto"),
    )
    return r


def section_forecast(source, target, regions_only=False):
    """Learn section names and transitions in one register and predict an ordered second work."""
    import unicodedata
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.preprocessing import normalize

    def observed(page):
        text = "" if regions_only else page.get("selected_ocr", "")
        text = text or "\n".join(region.get("text", "") for region in page["regions"])
        return "".join(c for c in unicodedata.normalize("NFKC", text) if c.isalpha()).lower()

    labels = {}
    for page in source:
        for section in page.get("section_openings", []):
            for scan in range(page["scan"], section["end_scan"] + 1):
                if scan in labels:
                    raise ValueError("The training register has overlapping section names")
                labels[scan] = section["title"]
    if not labels or not source or not target:
        raise ValueError("Supply a labelled source and at least one target scan")
    # A separate state is learned for the source's scans outside the register.
    names = list(dict.fromkeys([None, *labels.values()]))
    state = np.array([names.index(labels.get(page["scan"])) for page in source])
    vocabulary = TfidfVectorizer(analyzer="char", ngram_range=(1, 2), sublinear_tf=True)
    train = vocabulary.fit_transform(map(observed, source))
    centroids = np.stack(
        [
            np.asarray(train[state == i].mean(axis=0)).ravel()
            if np.any(state == i)
            else np.zeros(train.shape[1])
            for i in range(len(names))
        ]
    )
    similarity = np.asarray(vocabulary.transform(map(observed, target)) @ normalize(centroids).T)
    transitions = np.full((len(names), len(names)), 0.1)
    for current, following in zip(state, state[1:]):
        transitions[current, following] += 1
    transitions = np.log(transitions / transitions.sum(axis=1, keepdims=True))
    initial = np.full(len(names), 0.1)
    initial[state[0]] += 1
    scores = np.log(initial / initial.sum()) + 12 * similarity[0]
    ancestors = []
    for evidence in similarity[1:]:
        paths = scores[:, None] + transitions
        best = np.argmax(paths, axis=0)
        ancestors.append(best)
        scores = paths[best, np.arange(len(names))] + 12 * evidence
    path = [int(np.argmax(scores))]
    for best in reversed(ancestors):
        path.append(int(best[path[-1]]))
    return [
        {"scan": page["scan"], "predicted_section": names[i]}
        for page, i in zip(target, reversed(path), strict=True)
    ]


def split_leaves(pages, labels):
    """Project spread rectangles onto right then left leaves. Keep gutter crossings unresolved."""
    leaves = []
    for page in pages:
        scan = page["scan"]
        gutter = page["dimensions"][0] / 2
        for side in ("right", "left"):
            regions = []
            crossing = []
            for region in page["regions"]:
                box = region.get("bbox")
                if not box or not region.get("text"):
                    continue
                if box[0] < gutter < box[2]:
                    crossing.append(region["id"])
                elif (box[0] >= gutter) == (side == "right"):
                    regions.append(region)
            number = len(leaves) + 1
            label = labels.get(str(scan), {}).get(side)
            openings = [{"title": label, "end_scan": number}] if label else []
            leaves.append(
                dict(
                    scan=number,
                    original_scan=scan,
                    side=side,
                    regions=regions,
                    crossing_regions=crossing,
                    section_openings=openings,
                )
            )
    return leaves


def read_pages(path):
    raw = path.read_bytes()
    obj = json.loads(gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw)
    return obj["pages"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "registers", type=Path, help="Benchmark directory, or labelled source with --predict"
    )
    parser.add_argument("--predict", type=Path, help="Ordered target register, JSON or gzip")
    parser.add_argument(
        "--regions-only", action="store_true", help="Use only the OCR attached to rectangles"
    )
    parser.add_argument(
        "--leaf-labels",
        type=Path,
        help="Source names by scan and side. Predict right and left leaves separately.",
    )
    args = parser.parse_args()
    if args.predict:
        source, target = read_pages(args.registers), read_pages(args.predict)
        if args.leaf_labels:
            source = split_leaves(source, json.loads(args.leaf_labels.read_bytes()))
            target = split_leaves(target, {})
        result = section_forecast(source, target, args.regions_only)
        if args.leaf_labels:
            for prediction, leaf in zip(result, target, strict=True):
                prediction.update(
                    scan=leaf["original_scan"], side=leaf["side"], crossing_regions=leaf["crossing_regions"]
                )
    else:
        result = run(args.registers)
    print(json.dumps(result, ensure_ascii=False))
