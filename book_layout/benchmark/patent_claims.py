"""Compare a frozen book_layout tree with the numbered claims in a publication's HTML."""

import argparse
import gzip
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path


def normalized(text):
    """Ignore punctuation, case, whitespace, and line-end hyphenation."""
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def read_claims(original):
    from bs4 import BeautifulSoup

    document = BeautifulSoup(original, "html.parser")
    section = document.select_one("section[itemprop=claims]")
    if section is None:
        return []
    result = []
    for node in section.select("claim[num], .claim[num], claim[id], .claim[id]"):
        match = re.search(r"\d+", node.get("num") or node.get("id") or "")
        if match:
            result.append(
                dict(
                    n=int(match[0]),
                    id=node.get("id"),
                    text=node.get_text(" ", strip=True),
                    explicit_refs=[dict(idref=x.get("idref")) for x in node.select("claim-ref")],
                )
            )
    return result


def score(tree, claims):
    entries = {tuple(e["start"]): e["number"] for e in tree["entries"] if e.get("kind") == "claim"}
    starts, passages = defaultdict(list), defaultdict(list)
    predicted_edges = set()
    for page in tree["pages"]:
        regions = {r["id"]: r for r in page["regions"]}
        for identifier in page["reading_order"]:
            region = regions[identifier]
            position = (page["scan"], identifier)
            if position in entries:
                starts[entries[position]].append((position, region))
            owner = position if position in entries else tuple(region.get("entry") or ())
            if owner in entries and region["role"] in ("entry", "body"):
                passages[owner].append(region["text"])
        for relation in page["relations"]:
            if relation["kind"] != "claim_reference":
                continue
            origin = tuple(relation["entry"] or ())
            for target in map(tuple, relation["targets"]):
                if origin in entries and target in entries:
                    predicted_edges.add((entries[origin], entries[target]))

    def content(number, text):
        return normalized(re.sub(r"^\s*" + str(number) + r"\s*[.、:)]?\s*", "", text))

    ids = {q["id"]: q["n"] for q in claims if q["id"]}
    explicit_edges = {
        (q["n"], ids[ref["idref"]]) for q in claims for ref in q["explicit_refs"] if ref["idref"] in ids
    }
    rows = []
    for claim in claims:
        number = claim["n"]
        candidates = starts[number]
        row = dict(number=number, unique=len(candidates) == 1, opening=False, complete=False)
        if row["unique"]:
            position, region = candidates[0]
            truth = content(number, claim["text"])
            opening = content(number, region["text"])
            predicted = content(number, "".join(passages[position]))
            row.update(
                scan=position[0],
                region=position[1],
                bbox=region.get("bbox"),
                opening=len(opening) >= 8 and truth.startswith(opening),
                complete=bool(truth) and predicted == truth,
            )
        rows.append(row)
    return dict(
        claims=len(rows),
        proposed=len(entries),
        unique_numbers=sum(r["unique"] for r in rows),
        matching_first_lines=sum(r["opening"] for r in rows),
        complete_text=sum(r["complete"] for r in rows),
        explicit_edges=len(explicit_edges),
        predicted_edges=len(predicted_edges),
        matching_edges=len(predicted_edges & explicit_edges),
        rows=rows,
        missing_edges=sorted(explicit_edges - predicted_edges),
        unmatched_edges=sorted(predicted_edges - explicit_edges),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "publication", type=Path, help="Original-language Google Patents HTML for this publication"
    )
    parser.add_argument("tree", type=Path, help="Frozen JSON or gzip-compressed parser output")
    args = parser.parse_args()
    data = args.tree.read_bytes()
    if data.startswith(b"\x1f\x8b"):
        data = gzip.decompress(data)
    print(
        json.dumps(score(json.loads(data), read_claims(args.publication.read_bytes())), ensure_ascii=False)
    )


if __name__ == "__main__":
    main()
