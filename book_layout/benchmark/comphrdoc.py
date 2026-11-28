"""Replay section, paragraph and caption ownership on the annotated CompHRDoc test split."""

import argparse
import gzip
import hashlib
import json
import re
import unicodedata
import zipfile
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from statistics import median

from book_layout.document import infer_book

ARCHIVE_SHA256 = "530f482b75523a80fe1b0a7480fd8273c44f9239e0189650a4841c0aae61d03d"
TEST = "datasets/Comp-HRDoc/HRDH_MSRA_POD_TEST/"


def norm(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def name(text):
    return norm(re.sub(r"^\s*\d+(?:\.\d+)*\.?\s+", "", text))


def observations(images, annotations, source):
    region_by_page = defaultdict(set)
    for a in annotations:
        ident = a["image_id"]
        # Only the text, line polygons, region boxes and page dimensions enter the parser.
        # Discard the supplied order, role IDs, grouping, parent and relation.
        for text, poly in zip(a["textline_contents"], a["textline_polys"], strict=True):
            if not text.strip() or len(poly) < 6:
                continue
            x, y = poly[::2], poly[1::2]
            region_by_page[ident].add((min(x), min(y), max(x), max(y), "line", text))
        if not a["textline_contents"]:
            x, y, w, h = a["AxisAlignedBBox"]
            region_by_page[ident].add((x, y, x + w, y + h, "graphic", ""))
    out = []
    for n, im in enumerate(images):
        scan_id = int(Path(im["file_name"]).stem.rsplit("_", 1)[1]) + 1
        assert scan_id == n + 1
        rows = []
        for j, (x, y, u, v, kind, text) in enumerate(
            sorted(region_by_page[im["id"]], key=lambda r: (r[1], r[0], r[3], r[2], r[4], r[5]))
        ):
            box = [x, y, u, v]
            valid = x < u and y < v
            row = dict(
                id="r" + str(j),
                kind=kind,
                bbox=box if valid else None,
                text=text,
                size=v - y if text and valid else 0,
            )
            if not valid:
                row.update(original_box=box, geometry_hold="Nonpositive rectangle dimensions")
            rows.append(row)
        out.append(
            dict(
                scan=scan_id, source=source, dimensions=[im["width"], im["height"]], unit="px", regions=rows
            )
        )
    return out


def word_break_groups(page):
    """Propose a continuation when the printed word breaks at the end of a horizontal line."""
    by_id = {r["id"]: r for r in page["regions"]}
    groups, current = [], []
    previous = None
    for key in page["reading_order"]:
        region = by_id[key]
        box = region.get("bbox")
        if not box or region["role"] != "body" or region.get("mode") != "horizontal":
            previous = None
            continue
        height = box[3] - box[1]
        continues = False
        if previous and previous.get("block") is None and region.get("block") is None:
            last = previous["bbox"]
            continues = (
                previous["section"] == region["section"]
                and previous.get("entry") == region.get("entry")
                and re.search(r"[a-zA-Z][-‐]$", previous["text"].rstrip())
                and re.match("[a-z]", region["text"].lstrip())
                and abs(last[0] - box[0]) <= height
                and 0 <= box[1] - last[1] <= 1.8 * height
                and last[2] - last[0] >= 8 * height
            )
        if not continues:
            current = []
            groups.append(current)
        current.append((page["scan"], key))
        previous = region
    return [g for g in groups if len(g) > 1]


def eligible(r):
    return (
        r.get("role") == "body"
        and r.get("mode") == "horizontal"
        and r.get("block") is None
        and r.get("bbox")
        and r["bbox"][2] > r["bbox"][0]
        and r["bbox"][3] > r["bbox"][1]
    )


def forecasts(page):
    byid = {r["id"]: r for r in page["regions"]}
    lines = [byid[k] for k in page["reading_order"]]
    eligible_lines = [r["bbox"] for r in lines if eligible(r)]
    groups = {k: [] for k in ("spacing", "typeset", "boundaries")}
    if not eligible_lines:
        return groups
    htyp = median(b[3] - b[1] for b in eligible_lines)
    # Margins are measured on unlabelled text from this physical page, including adjacent columns.
    local = defaultdict(list)
    for b in eligible_lines:
        if b[2] - b[0] >= 8 * htyp:
            local[round(b[0] / htyp)].append(b)

    def margins(b):
        k = round(b[0] / htyp)
        pool = [q for j in range(k - 2, k + 3) for q in local.get(j, ()) if abs(q[0] - b[0]) <= 2.2 * htyp]
        if len(pool) < 3:
            return None
        median_left = median(w[0] for w in pool)
        left = min(pool, key=lambda q: abs(q[0] - median_left))[0]
        right = sorted(q[2] for q in pool)[round(0.75 * (len(pool) - 1))]
        return left, right

    prev = None
    for r in lines:
        if not eligible(r):
            prev = None
            continue
        b = r["bbox"]
        h = b[3] - b[1]
        allowed = dict.fromkeys(groups, False)
        if prev and prev.get("section") == r.get("section") and prev.get("entry") == r.get("entry"):
            a = prev["bbox"]
            ah = a[3] - a[1]
            height = (h + ah) / 2
            gap = (b[1] - a[3]) / height
            overlap = min(a[2], b[2]) - max(a[0], b[0])
            spacing = (
                0.76 < h / ah < 1.32
                and -0.24 <= gap <= 0.60
                and max(a[2] - a[0], b[2] - b[0]) >= 6 * height
                and overlap > 0
                and abs(b[0] - a[0]) < 2.1 * height
            )
            allowed["spacing"] = spacing
            m = margins(b)
            if spacing and m:
                left, right = m
                indent = b[0] - left
                prevfull = a[2] >= right - 1.8 * height
                same_left = b[0] <= a[0] + 0.38 * height
                natural = prevfull and same_left and indent < 0.60 * height
                hyphen = bool(
                    re.search(r"[A-Za-z][-‐]$", prev["text"].strip())
                    and re.match(r"[a-z]", r["text"].lstrip())
                )
                allowed["typeset"] = natural or (hyphen and same_left)
                lower = bool(re.match(r"[a-z]", r["text"].lstrip()))
                allowed["boundaries"] = (
                    natural and (lower or not re.search(r'[.!?:][\])"”’]*$', prev["text"].strip()))
                ) or (hyphen and same_left)
        for k in groups:
            if not allowed[k]:
                groups[k].append([])
            groups[k][-1].append((page["scan"], r["id"]))
        prev = r
    return {k: [g for g in v if len(g) > 1] for k, v in groups.items()}


def bounded(page):
    regions = {r["id"]: r for r in page["regions"]}
    lines = [regions[k] for k in page["reading_order"]]
    out = []
    n = len(lines)
    for i in range(n - 2):
        first = lines[i]
        second = lines[i + 1]
        if (
            not eligible(first)
            or not eligible(second)
            or not re.match(r"^[A-Z][a-zA-Z]", first["text"].strip())
        ):
            continue
        f = first["bbox"]
        s = second["bbox"]
        h = s[3] - s[1]
        offset = (f[0] - s[0]) / h
        if not 0.7 <= offset <= 2.4:
            continue
        if not 0.80 <= (f[3] - f[1]) / h <= 1.25 or not -0.15 <= (s[1] - f[3]) / h <= 0.50:
            continue
        if abs(first["bbox"][2] - s[0]) / h < 9 or not (
            first["entry"] == second["entry"] and first["section"] == second["section"]
        ):
            continue
        group = [first, second]
        left = s[0]
        right = max(f[2], s[2])
        for later in lines[i + 2 :]:
            if (
                not eligible(later)
                or first["section"] != later["section"]
                or first["entry"] != later["entry"]
            ):
                break
            q = later["bbox"]
            pr = group[-1]
            last = pr["bbox"]
            if not 0.82 <= (q[3] - q[1]) / h <= 1.22 or not -0.15 <= (q[1] - last[3]) / h <= 0.52:
                break
            if abs(q[0] - f[0]) < 0.2 * h and re.match(r"^[A-Z][a-zA-Z]", later["text"].strip()):
                if (
                    re.search(r'[.?!][\])”"’]*$', pr["text"].strip())
                    and last[2] < right - 1.1 * h
                    and all(r["bbox"][2] >= right - 1.6 * h for r in group[:-1])
                ):
                    out.append([(page["scan"], r["id"]) for r in group])
                break
            if abs(q[0] - left) > 0.24 * h:
                break
            right = max(right, q[2])
            group.append(later)
    return out


def pdfminer_groups(page):
    from pdfminer.layout import LTTextLineHorizontal, LTLayoutContainer, LAParams

    w, h = page["dimensions"]
    para = LAParams()
    bucket = defaultdict(list)
    ids = {}
    for r in page["regions"]:
        if not eligible(r):
            continue
        x, y, u, v = r["bbox"]
        line = LTTextLineHorizontal(para.word_margin)
        line.set_bbox((x, h - v, u, h - y))
        bucket[(tuple(r["section"] or []), tuple(r["entry"] or []))].append(line)
        ids[line] = (page["scan"], r["id"])
    result = []
    for lines in bucket.values():
        for box in LTLayoutContainer((0, 0, w, h)).group_textlines(para, lines):
            ordered = sorted(box, key=lambda q: -q.y1)
            if len(ordered) > 1:
                result.append([ids[q] for q in ordered])
    return result


def paragraph_groups(page, method):
    if method == "word-break":
        return word_break_groups(page)
    if method == "bounded":
        return bounded(page)
    if method == "pdfminer":
        return pdfminer_groups(page)
    return forecasts(page)[method]


def evaluate(t, g, word_breaks):
    joined = {position: group for group in word_breaks for position in group}
    lines = defaultdict(list)
    head = defaultdict(list)
    sections = {tuple(s["start"]): s for s in t["sections"]}
    paras = {}
    cap = {}
    pictures = {}
    for s in t["sections"]:
        head[(s["start"][0], name(s["title"]))].append(s)
    for p in t["pages"]:
        scan = p["scan"]
        rr = {r["id"]: r for r in p["regions"]}
        for r in p["regions"]:
            key = (scan, r["id"])
            if r.get("text"):
                lines[scan, norm(r["text"])].append(r)
            elif r.get("bbox"):
                pictures[key] = r["bbox"]
        for pp in p["paragraphs"]:
            ids = [(scan, i) for i in pp["lines"]]
            for id in ids:
                paras[id] = ids
        for e in p["relations"]:
            if e["kind"] == "caption_candidate":
                cap[tuple(e["passage"])] = [tuple(k) for k in e["pictures"]]

    @lru_cache(None)
    def owner(i):
        seen = set()
        while i >= 0 and i not in seen:
            seen.add(i)
            r = g[i]
            k = r["parent_id"]
            if k < 0 or k >= len(g):
                return None
            if r["relation"] == "contain" and g[k]["class"] == "section":
                return k
            i = k
        return None

    def loc(i):
        return (g[i]["page"] + 1, name(g[i]["text"])) if i is not None else None

    def sec(pos):
        s = sections.get(tuple(pos or []))
        return (s["start"][0], name(s["title"])) if s else None

    def align(r):
        rows = lines[r["page"] + 1, norm(r["text"])]
        exact = [v for v in rows if v["bbox"] == r["box"]]
        return exact[0] if len(exact) == 1 else rows[0] if len(rows) == 1 else None

    groups = defaultdict(list)
    counter = Counter()
    fails = {}
    for i, r in enumerate(g):
        if r["class"] == "fstline":
            groups[i].append(i)
        elif r["class"] == "paraline":
            k = i
            seen = set()
            while (
                k not in seen and k >= 0 and g[k]["class"] == "paraline" and g[k]["relation"] == "connect"
            ):
                seen.add(k)
                k = g[k]["parent_id"]
            if k >= 0 and g[k]["class"] == "fstline":
                groups[k].append(i)
        if r["class"] == "section" and r["relation"] != "connect":
            counter["heads"] += 1
            ss = head[r["page"] + 1, name(r["text"])]
            hit = len(ss) == 1
            counter["head_found"] += hit
            parent = owner(i)
            seen = set()
            level = 1
            while parent is not None and parent not in seen:
                seen.add(parent)
                level += 1
                parent = owner(parent)
            ok = hit and sec(ss[0]["parent"]) == loc(owner(i))
            counter["head_parent"] += ok
            counter["head_level_parent"] += bool(ok and ss[0]["level"] == level)
            if not ok:
                fails.setdefault("head", dict(scan=r["page"] + 1, annotation=i))
        if r["class"] == "caption" and r["relation"] == "contain" and r["parent_id"] >= 0:
            parent = g[r["parent_id"]]
            if parent["class"] not in ("figure", "table"):
                continue
            counter["caption_owner_questions"] += 1
            line = align(r)
            opts = cap.get((r["page"] + 1, line["id"]), []) if line else []
            target = (parent["page"] + 1, parent["box"])
            oks = [o for o in opts if (o[0], pictures.get(o)) == target]
            counter["caption_owner_candidate"] += bool(oks)
            counter["caption_owner_unique"] += bool(oks and len(opts) == 1)
            if not (oks and len(opts) == 1):
                fails.setdefault("caption", dict(scan=r["page"] + 1, annotation=i, parent=r["parent_id"]))
    for i, group in groups.items():
        if owner(i) is None:
            continue
        counter["paragraphs_with_section"] += 1
        rs = [align(g[j]) for j in group]
        want = loc(owner(i))
        correct = [bool(r and sec(r.get("section")) == want) for r in rs]
        counter["opening_owner"] += correct[0]
        counter["all_lines_owner"] += all(correct)
        ids = [(g[j]["page"] + 1, r["id"]) if r else None for j, r in zip(group, rs)]
        full = all(correct) and paras.get(ids[0]) == ids
        counter["whole_paragraph_and_owner"] += full
        multiple = len(ids) > 1
        counter["multiline_paragraphs"] += multiple
        counter["exact_multiline"] += multiple and full
        trial = all(correct) and joined.get(ids[0], paras.get(ids[0])) == ids
        counter["word_break_gains"] += trial and not full
        counter["word_break_losses"] += full and not trial
        if full and not trial:
            fails.setdefault("word_break_loss", dict(scan=g[i]["page"] + 1, annotation=i))

        if not full:
            fails.setdefault("paragraph", dict(scan=g[i]["page"] + 1, annotation=i, lines=len(group)))
    return dict(counts=counter, first_failures=fails)


def replay(archive, output, method="word-break"):
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != ARCHIVE_SHA256:
            raise ValueError("The supplied archive differs from the published evaluation release")
    output.mkdir(parents=True, exist_ok=True)
    results = {}
    with zipfile.ZipFile(archive) as bundle:
        layout = json.loads(bundle.read(TEST + "unified_layout_analysis_test.json"))
        editions = defaultdict(list)
        owners = {}
        for image in layout["images"]:
            edition = image["file_name"].rsplit("_", 1)[0]
            editions[edition].append(image)
            owners[image["id"]] = edition
        annotations = defaultdict(list)
        for record in layout["annotations"]:
            annotations[owners[record["image_id"]]].append(record)
        for edition, images in sorted(editions.items()):
            pages = sorted(images, key=lambda p: int(Path(p["file_name"]).stem.rsplit("_", 1)[1]))
            records = annotations[edition]
            projection = [[p["file_name"], p["width"], p["height"]] for p in pages]
            projection.extend(
                [r["image_id"], r["textline_polys"], r["textline_contents"], r["AxisAlignedBBox"]]
                for r in records
            )
            source = hashlib.sha256(
                json.dumps(projection, separators=(",", ":"), ensure_ascii=False).encode()
            ).hexdigest()
            inputs = observations(pages, records, source)
            tree = infer_book(inputs)
            # Finish and save the forecast before reading the reference hierarchy.
            folder = output / edition
            folder.mkdir(exist_ok=True)
            (folder / "layout.json.gz").write_bytes(
                gzip.compress(
                    json.dumps(tree, ensure_ascii=False, separators=(",", ":")).encode(),
                    compresslevel=1,
                    mtime=0,
                )
            )
            word_breaks = [group for p in tree["pages"] for group in paragraph_groups(p, method)]
            (
                folder / ("word-breaks.json" if method == "word-break" else method + "-groups.json")
            ).write_text(json.dumps(word_breaks))
            gold = json.loads(bundle.read(TEST + "test_eval/" + edition + ".json"))
            measured = evaluate(tree, gold, word_breaks)
            if method != "word-break":
                for metric in ("gains", "losses"):
                    measured["counts"]["grouping_" + metric] = measured["counts"].pop(
                        "word_break_" + metric, 0
                    )
                failure = measured["first_failures"].pop("word_break_loss", None)
                if failure:
                    measured["first_failures"]["grouping_loss"] = failure
            results[edition] = dict(
                source=source,
                pages=len(pages),
                forecast=tree["forecast"],
                proposed_headings=len(tree["sections"]),
                geometry_holds=sum("geometry_hold" in r for p in inputs for r in p["regions"]),
                paragraph_method=method,
                **measured,
            )
    (output / "inventory.json").write_text(json.dumps(results, indent=2) + "\n")
    counts = Counter()
    for result in results.values():
        counts.update(result["counts"])
    return dict(editions=len(results), pages=sum(v["pages"] for v in results.values()), counts=counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Pinned CompHRDoc.zip")
    parser.add_argument("output", type=Path, help="Local directory for frozen document trees and judgments")
    parser.add_argument(
        "--paragraph-method",
        choices=["word-break", "spacing", "typeset", "boundaries", "bounded", "pdfminer"],
        default="word-break",
    )
    args = parser.parse_args()
    print(json.dumps(replay(args.archive, args.output, args.paragraph_method)))
