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


def replay(archive, output):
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
            word_breaks = [group for p in tree["pages"] for group in word_break_groups(p)]
            (folder / "word-breaks.json").write_text(json.dumps(word_breaks))
            gold = json.loads(bundle.read(TEST + "test_eval/" + edition + ".json"))
            results[edition] = dict(
                source=source,
                pages=len(pages),
                forecast=tree["forecast"],
                proposed_headings=len(tree["sections"]),
                geometry_holds=sum("geometry_hold" in r for p in inputs for r in p["regions"]),
                **evaluate(tree, gold, word_breaks),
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
    args = parser.parse_args()
    print(json.dumps(replay(args.archive, args.output)))
