# Koshirai

Koshirai turns photographed pages and PDFs into searchable research material. It
keeps the link from each reading or translation back to the original page and
the exact part of the image it came from.

![Koshirai pipeline from source pages to source-linked JSON, annotated PDF, and PostgreSQL](docs/pipeline.svg)

## How it reads a page

| Tool | What it does |
| --- | --- |
| [OpenCV](https://opencv.org/) | Works with image geometry, including printed panels and exterior outlines around reviewed figures and notes. |
| [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) | Finds text rectangles on scanned pages. |
| [NDLOCR-Lite](https://github.com/ndl-lab/ndlocr-lite) | Reads printed Japanese. |
| [NDL Koten OCR-Lite](https://github.com/ndl-lab/ndlkotenocr-lite) | Reads historical Japanese, including old manuscripts and woodblock prints. |
| [Honkoku](https://huggingface.co/yuta1984/honkoku-ocr) | Gives a separate reading of historical handwriting, including cursive *kuzushiji*. |
| [Miwo v2](https://codh.rois.ac.jp/miwo/v2/) | Adds an optional fourth reading from a ZIP saved in the Android app. |

The three local readers see the same crops. Koshirai keeps all their readings
and puts the regions in reading order. A reviewer can check the original,
supply English, and record two alternatives when both fit the source and change
the meaning.

For illustrated pages, the reviewer checks which notes belong to each object
before marking its boundary. The reading PDF groups the English by object and
draws a thick black outline around each confirmed group. Use
`--inline-callouts` for white English callouts on the scan and one readable
summary per object underneath. Use
`--paired-originals` to put an unmarked copy after every annotated scan.
Use `--callout-masters` with an existing annotated PDF to keep its callouts in
place and put the reviewed object summaries below the scan.

| Output | What you get |
| --- | --- |
| `observations.json` | Source hashes, page numbers, rectangles, reader transcripts and review notes. |
| `graph.json` | Sections, passages and relationships linked to their source evidence. |
| `reading.pdf` | Original pages with callouts, OCR notes and available English. |
| Optional PostgreSQL import | The observation packet and graph stored as JSONB. |

## Try it on your books

On Linux with Python 3.12+ and Git, clone Koshirai and run the command below from
the checkout. Put each photographed book in its own input subfolder. Top-level
PDFs are treated as separate editions. The first run downloads the OCR models.

```sh
sh setup.sh --library /path/to/books /path/to/results --force-ocr
```

See [the CLI guide](llms.txt) for historical-script routing, source-bound English
review with a CLI AI, Miwo imports and PostgreSQL export.

## Replay the Umetada Meikan edition

The checkout includes the recorded blade groupings, English, and annotation
layer for [NDL 13589124](https://dl.ndl.go.jp/pid/13589124). Supply the 78 original
JPEG scans. Filenames can differ. Koshirai identifies them by their checksums.

```sh
python3 -m venv /path/to/koshirai-env
/path/to/koshirai-env/bin/python -m pip install '.[images]'
/path/to/koshirai-env/bin/kanji-translator library replay /path/to/ndl-jpegs /path/to/replayed-edition
```

Replay restores 683 reviewed blade entries, 750 views and the 156-page
annotated-and-original PDF from the saved review. It uses no new OCR or AI
calls. For a new work, follow the [CLI review instructions](llms.txt) to
produce source-bound translations and a grouping manifest.

## Why process reference libraries locally?

Widely used Japanese sword references are well known, and many can be found in
libraries or online. The next evidence often sits in less accessible sources
such as specialist journals, regional catalogues, small museum publications and
photographed reference collections. Local processing makes those pages
searchable while keeping the scans and OCR on the owner's machine. Each claim
can still be checked against the page that supports it.

Computational kantei and other advanced analyses need a larger corpus with
broader coverage across periods, regions, schools and makers. Less accessible
references can supply dated examples, describe exceptions and document
disagreements. Source links help distinguish independent evidence from the same
claim repeated across editions.

A shared, secure commons is a future proposal. Its access model, permissions
and contribution rules are still to be decided.
