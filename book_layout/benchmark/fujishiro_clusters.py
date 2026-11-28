"""Test geometry-only section transfer between the two published Fujishiro registers."""

from pathlib import Path
import argparse, gzip, hashlib, json, importlib.metadata
from collections import Counter
import pandas as pd
import pagexml.model.physical_document_model as pdm
from archival_structures.analysis.relational_layout_clustering import cluster_relational_layouts


def run(source):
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registers", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.registers)))
