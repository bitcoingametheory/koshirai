"""Hold out each fifth page. Use the same numeric candidates for the geometric baseline and the template test."""

from pathlib import Path
from collections import Counter, defaultdict
import argparse, json, gzip, re, zipfile, hashlib

from statistics import median

MINIMUM_PAGES = 3


def features(p):
    w, h = p["dimensions"]
    lines = [r for r in p["regions"] if r.get("text") and r.get("bbox")]
    body = [
        r["bbox"]
        for r in lines
        if len(r["text"].strip()) >= 16 and 0.10 * h < (r["bbox"][1] + r["bbox"][3]) / 2 < 0.90 * h
    ]
    if not body:
        return []

    def quant(values, q):
        x = sorted(values)
        return x[round(q * (len(x) - 1))]

    a = quant([r[0] for r in body], 0.10) / w
    c = quant([r[2] for r in body], 0.90) / w
    top = min(r[1] for r in body) / h
    bottom = max(r[3] for r in body) / h
    out = []
    for r in lines:
        t = r["text"].strip()
        if not re.fullmatch(r"[0-9]{1,4}", t):
            continue
        x = (r["bbox"][0] + r["bbox"][2]) / (2 * w)
        y = (r["bbox"][1] + r["bbox"][3]) / (2 * h)
        if 0.18 < y < 0.82:
            continue
        # This restricted relation vocabulary measures a foil for the disclosure: relative
        # horizontal alignment and signed separation of a folio with respect to the text body.
        targets = {"left": a, "center": (a + c) / 2, "right": c}
        which = min(targets, key=lambda k: abs(x - targets[k]))
        side = "above" if y < 0.5 else "below"
        dist = (top - y) if side == "above" else (y - bottom)
        sig = which, round((x - targets[which]) / 0.045), side, round(dist / 0.035)
        out.append(
            (sig, dict(id=r["id"], number=int(t), box=r["bbox"], edge_distance=round(min(y, 1 - y), 6)))
        )
    return out


def calibrate(tr):
    sigs = {sig for rows in tr.values() for sig, r in rows}
    templates = []
    remaining = set(tr)
    while sigs:
        sv = {sig: {n for n in remaining if any(s == sig for s, _ in tr[n])} for sig in sigs}
        key = min(sigs, key=lambda s: (-len(sv[s]), s))
        hits = sv[key]
        if len(hits) < MINIMUM_PAGES:
            break
        templates.append((key, len(hits)))
        remaining -= hits
        sigs.remove(key)
    return templates


def predict(trees, directory):
    result = {}
    for f in sorted(trees.glob("*/layout.json.gz")):
        t = json.loads(gzip.decompress(f.read_bytes()))
        pages = {p["scan"]: features(p) for p in t["pages"]}
        train = {n: r for n, r in pages.items() if n % 5}
        template = calibrate(train)
        held = {}
        for n, rows in pages.items():
            if n % 5:
                continue
            ordered = sorted((r for s, r in rows), key=lambda r: (r["edge_distance"], r["id"]))
            baseline = (
                ordered[0]
                if ordered
                and (len(ordered) == 1 or ordered[0]["edge_distance"] < ordered[1]["edge_distance"])
                else None
            )
            best = None
            for sig, count in template:
                match = [r for s, r in rows if s == sig]
                if match:
                    if len(match) == 1:
                        best = match[0]
                    break
            held[n] = dict(baseline=baseline, template=best)
        result[f.parent.name] = dict(input_source=t["pages"][0]["source"], templates=template, held=held)
    data = json.dumps(result, separators=(",", ":")).encode()
    (directory / "folios-frozen.json.gz").write_bytes(gzip.compress(data, mtime=0))
    return hashlib.sha256(data).hexdigest()


def score(archive, directory):
    data = gzip.decompress((directory / "folios-frozen.json.gz").read_bytes())
    result = json.loads(data)
    scores = Counter()
    first = {}
    pairs = {}
    with zipfile.ZipFile(archive) as z:
        for k, pr in result.items():
            g = json.loads(z.read("datasets/Comp-HRDoc/HRDH_MSRA_POD_TEST/test_eval/" + k + ".json"))
            gold = defaultdict(list)
            for row in g:
                if row["class"] in ("header", "footer") and re.fullmatch("[0-9]{1,4}", row["text"].strip()):
                    gold[row["page"] + 1].append((int(row["text"].strip()), row["box"]))
            for sn, a in pr["held"].items():
                n = int(sn)
                truth = gold[n]
                scores["pages"] += 1
                scores["pages_with_numeric_furniture"] += bool(truth)
                result_row = {}
                for variant, r in a.items():
                    hit = bool(r and (r["number"], r["box"]) in truth)
                    scores[variant + "_matched"] += hit
                    scores[variant + "_proposed"] += r is not None
                    scores[variant + "_negative_correct"] += not truth and not r
                    result_row[variant] = hit
                gain = result_row["template"] and not result_row["baseline"]
                lost = result_row["baseline"] and not result_row["template"]
                scores["gained"] += gain
                scores["broke"] += lost
                if gain or lost:
                    first.setdefault("gain" if gain else "loss", dict(work=k, scan=n, truth=truth, **a))
                pairs[k + ":" + sn] = dict(truth=truth, **result_row)
    rc = dict(
        frozen_sha256=hashlib.sha256(data).hexdigest(),
        scope="Numeric header or footer, exact number and original box. All physical scans divisible by 5. No labelled targets used to form templates. Baseline abstains on ties.",
        scores=scores,
        examples=first,
    )
    (directory / "folio-results.json").write_text(json.dumps(rc, indent=2))
    (directory / "folio-judgments.json.gz").write_bytes(gzip.compress(json.dumps(pairs).encode(), mtime=0))
    print(scores)


def rect(box):
    return box and box[2] > box[0] and box[3] > box[1]


def union(rows):
    return [
        min(v[0] for v in rows),
        min(v[1] for v in rows),
        max(v[2] for v in rows),
        max(v[3] for v in rows),
    ]


def inside(r, box):
    return all((r[0] >= box[0], r[1] >= box[1], r[2] <= box[2], r[3] <= box[3]))


def scopes(t):
    pages = t["pages"]
    raw = []
    for page in pages:
        w, h = page["dimensions"]
        boxes = [v["bbox"] for v in page["regions"] if v.get("role") == "body" and rect(v.get("bbox"))]
        raw.append([n / d for n, d in zip(union(boxes), (w, h, w, h))] if boxes else None)
    out = []
    for i, pg in enumerate(pages):
        train = [box for j, box in enumerate(raw) if box and i % 2 == j % 2 and j != i]
        if len(train) < 2:
            train = [box for j, box in enumerate(raw) if box and j != i]
        if not train:
            out.append(None)
            continue
        w, h = pg["dimensions"]
        prior = [median(v[k] for v in train) * d for k, d in enumerate((w, h, w, h))]
        # The expanded window consults predicted body rectangles only. Gold roles are unavailable.
        cur = [v["bbox"] for v in pg["regions"] if v.get("role") == "body" and rect(v.get("bbox"))]
        out.append(dict(prior=prior, expanded=union([prior, *cur]), pages=len(train)))
    return out


def margin_test(src, archive, dest):
    """Compare out-of-sample physical-page margins against annotated body lines."""
    from .comphrdoc import TEST, ARCHIVE_SHA256

    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != ARCHIVE_SHA256:
            raise ValueError("Supply the pinned CompHRDoc archive")

    def rd(f):
        return json.loads(gzip.decompress(f.read_bytes()))

    def save(f, v):
        f.write_bytes(gzip.compress(json.dumps(v, separators=(",", ":")).encode(), mtime=0))

    for f in sorted(src.glob("*/layout.json.gz")):
        k = f.parent.name
        t = rd(f)
        save(dest / (k + ".json.gz"), dict(forecast=t["forecast"], boxes=scopes(t)))
    out = {}
    with zipfile.ZipFile(archive) as z:
        for f in sorted(src.glob("*/layout.json.gz")):
            k = f.parent.name
            t = rd(f)
            pred = rd(dest / (k + ".json.gz"))
            g = json.loads(z.read(TEST + "test_eval/" + k + ".json"))
            stats = Counter()
            ex = {}
            bad = defaultdict(set)
            for i, v in enumerate(g):
                if v["class"] not in ["fstline", "paraline"]:
                    continue
                idx = v["page"]
                r = v["box"]
                bb = pred["boxes"][idx]
                if not rect(r) or not bb:
                    continue
                prior = inside(r, bb["prior"])
                exp = inside(r, bb["expanded"])
                stats.update(asked=1, hard_clipped=int(not prior), expanded_clipped=int(not exp))
                if not prior:
                    bad["prior"].add(idx)
                if not exp:
                    bad["expanded"].add(idx)
                if not prior and exp:
                    ex.setdefault(
                        "recovered",
                        dict(
                            page=idx + 1, annotation=i, gold_box=r, prior=bb["prior"], actual=bb["expanded"]
                        ),
                    )
                if not exp:
                    ex.setdefault(
                        "still_clipped",
                        dict(
                            page=idx + 1, annotation=i, gold_box=r, prior=bb["prior"], actual=bb["expanded"]
                        ),
                    )
            stats.update(
                physical=len(t["pages"]),
                with_prior=sum(bool(v) for v in pred["boxes"]),
                pages_with_clipped=len(bad["prior"]),
                pages_with_expanded_clipped=len(bad["expanded"]),
            )
            out[k] = dict(
                counts=stats,
                examples=ex,
                forecast_sha256=hashlib.sha256((dest / (k + ".json.gz")).read_bytes()).hexdigest(),
            )
    (dest / "margin-inventory.json").write_text(json.dumps(out))
    c = Counter()
    for v in out.values():
        c.update(v["counts"])
    return dict(c)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trees", type=Path, help="Output directory of the CompHRDoc replay")
    parser.add_argument("archive", type=Path, help="CompHRDoc.zip with the independent answers")
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--margins", action="store_true", help="Measure clipped body lines against same-parity margins"
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.margins:
        print(margin_test(args.trees, args.archive, args.output))
    else:
        print(predict(args.trees, args.output))
        score(args.archive, args.output)
