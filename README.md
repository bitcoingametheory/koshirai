# Koshirai

The overnight audit checked all 82,048 scans mechanically. On ten independent original pages, Terra identified the marked region’s role on nine and the enlarged local reader on six. [Overnight results](book_layout/benchmark/RESULTS.md#overnight-verification-on-december-1)

Across 2,075 editions, median relationship coverage rose from 49.50% using OCR and rectangles to 70.13% with retained evidence. [Measured comparison](book_layout/benchmark/RESULTS.md#semantic-cold-start-and-illustrated-leaves)

A verified title can continue into a second line or a second vertical column. Searches return the complete title and both sets of source coordinates. [Heading observations](book_layout/README.md#heading-depth-function-and-scope)

A search can use a printed page number (`--folio`) or another printed phrase (`--near`). On 110 earlier reviewed labels, a folio identified 109 joint passage-and-picture hits in the first three, up from 81 using just the label. Off-target linked sets fell from 183 to 18. The remaining case had no registered folio. On 16 previously unsampled leaves, the folio located 10 text targets, up from six; both searches returned three of the 14 intended illustrations. [Original-only scaling measurements](book_layout/benchmark/RESULTS.md#repeated-occurrences-and-original-only-readers)

Replaying 77 Fujishiro scans recovered the marked passage and illustration for 110 of 110 newly registered pairs, up from one. In a separate set of 24 scans chosen before this review, whole-edition search found both for 7 of 21 illustrated questions, up from six. Three questions checked entries with no illustration on the marked leaf. [Results and replay](book_layout/benchmark/RESULTS.md#searching-for-a-passage-and-its-picture)

Search the two public Fujishiro graphs by printed spelling. Each result can return a short excerpt, the original scan, its coordinates and the recorded caption or inscription link. A replay asks whether the returned picture includes the intended subject and excludes its neighbor. [Run a search](book_layout/README.md#retrieve-a-passage-and-its-picture) · [Measured results](book_layout/benchmark/RESULTS.md#searching-for-a-passage-and-its-picture)

Koshirai turns Japanese sword pages into traceable text, terms, names and cited
meanings. It keeps the original lettering separate from lookup variants, English
interpretation and historical identity. A plausible smith name is not proof of a reading.

Use the edition parser for a research PDF, a positioned OCR packet or a full volume. Its source-linked graph identifies the passage, the heading that immediately governs it and any larger section supported by the print. Read the line coordinates, transcript positions and heading depth from the same graph. [Field guide](book_layout/README.md#heading-depth-function-and-scope) · [Agent guide](llms.txt)

The public package includes OCR adapters, layout and entry parsing, cited meaning selection and review tools. Operators provide storage, visual review and translation. The two Fujishiro editions are the public book examples. Other editions contribute aggregate measurements. [Held paragraph and retrieval benchmark](book_layout/benchmark/RESULTS.md#article-boundaries-and-paragraph-retrieval)

The two Fujishiro example packets include National Diet Library contents openings and a reproducible graph for each volume. Each graph keeps the enclosing section, the page originals and any more specific local assignments. [Edition inputs and replay](book_layout/README.md#download-the-two-completed-fujishiro-graphs)

Shared page geometry can resolve a paragraph inside a recurring notice, a single catalogue listing or an editorial column. Each resulting graph carries the enclosing title and its bounds on that original. [How panel matching works](book_layout/README.md#paragraphs-inside-a-printed-panel) · [Benchmark transfer](book_layout/benchmark/RESULTS.md#repeated-printing-and-benchmark-transfer)

## Process a reference library

On Linux with Python 3.12, Git, and internet access for the first install, clone
this repository and run one command from the checkout.

```sh
sh setup.sh --library /path/to/books /path/to/results
```

Put each photographed edition in its own folder with naturally sorted page
filenames. Top-level PDFs are separate editions. Loose images at the top level
form one edition. Keep the original bytes. The first run installs PaddleOCR,
NDLOCR-Lite, Koten and Honkoku in the user data directory. Later runs can invoke
the installed command directly.

```sh
cli="${KANJI_ENV_DIR:-${KANJI_DATA_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/kanji-translator}/environment}/bin/kanji-translator"
"$cli" library run /path/to/books /path/to/results --script historical
```

Paddle proposes text rectangles. NDLOCR-Lite, Koten and Honkoku read the same
cropped pixels, and Koshirai keeps each raw reading. `--script historical`
starts from Koten's reading for scans. The default starts from NDLOCR-Lite for
printed material. Text-bearing PDF pages use the embedded text and its
coordinates. Run editions with different scripts into separate result folders.
Each edition goes through the same [book layout parser](book_layout/README.md).

- **`observations.json`** records the original SHA-256, file page, scan number,
  dimensions, rectangle, crop fingerprint, and readers. Use it as the input
  to `python -m book_layout parse` or the existing edition source registrar.
- **`graph.json`** is the standard source-linked graph, with reading order,
  sections, passages and relationship evidence.
- **`reading.pdf`** places the scan beside searchable English callouts when
  translations are supplied. Rectangle notes carry the reader outputs.
- **`pages/`** holds OCR checkpoints. Rerunning the same command reuses them
  after checking the original identity and page order.

For a local English draft, add `--ollama-model MODEL` with Ollama running and
that model installed. For reader-checked English and A/B alternatives, supply
`--reviews /path/to/reviews`. A/B belongs on a word only when two readings
make sense there and change the translation. See the [review file format](llms.txt#translation-review).
The PDF labels draft English. Unreadable text should retain a gap marker.

### Android and Miwo v2

Use Android Studio's Device Manager to start an emulator with a Google Play
system image, or connect a physical Android device. Install Miwo v2 through
Google Play and keep the device profile to retain the app between runs. With
platform tools on PATH, get the device identifier from `adb devices`.

```sh
"$cli" library android stage --serial emulator-5554 page.png
"$cli" library android pull --serial emulator-5554 miwo-export.zip /path/to/miwo/Edition/0001.zip
"$cli" library run /path/to/books /path/to/results --miwo /path/to/miwo
```

Between `stage` and `pull`, choose the staged image in Miwo, run recognition
in the app, and save its single-page ZIP to Android Downloads. For a source PDF,
stage a PNG of the same rendered page. Each ZIP is checked against its source
page before inclusion. Follow the service terms for any additional use.
[Miwo v2](https://codh.rois.ac.jp/miwo/v2/)

### PostgreSQL handoff

```sh
"$cli" library postgres /path/to/results --dsn 'service=local_library'
```

This optional command saves observations and the graph,
transactionally and by content hash, in `koshirai_ingest.editions`. Keep the
originals in your source store. For an existing catalogue use its normal source
registration command with the observations packet, edition title, provider,
and expected page count. A reviewed promotion belongs to the catalogue owner.

## Reading a whole edition

Koshirai works from the whole volume down to the individual passage. Repeated folios and heading styles establish where a section starts. Within it, reading order helps assign each paragraph, caption and picture to its owner. Each assignment points back to the original scan and the available region or text span.

```mermaid
flowchart TD
    raw["L0 · Original file, edition and page"] --> input["Read native text or saved OCR and rectangles"]
    raw -->|missing or disputed reading| pixels["Inspect the script and read the original crop"]
    pixels --> input
    input --> fit["Fit folios, margins, reading order and heading levels"]
    fit --> graph["Link paragraphs, entries, captions and pictures to their owners"]
    graph --> review["Check proposed owners against marked original regions"]
    review -->|source-bound correction| fit
    graph --> query["Retrieve the L1 passage and source coordinates for cited L2 meanings"]
```

On a traditional Japanese spread, read down each vertical column, starting on the right leaf and moving left. English prose usually runs left to right and down. Keep marginal text and mixed layouts visible. When two pictures share a caption, keep them together in one assignment. When two different assignments remain plausible, preserve both. [XML diagram and graph contract](llms.txt) · [Research and bibliography](book_layout/RESEARCH.md)

### Running the book parser

From this checkout, run the following command with Python 3.12 or later. It reads the OCR and rectangles already included for all 243 scans of Fujishiro Kotō, fits the edition, and returns its chronology spread on scan 238.

```sh
python -m book_layout parse book_layout/benchmark/fujishiro-koto.json.gz --page 238 --output koto-238.json
```

Use the same command with `fujishiro-shinto.json.gz` and `--page 63` for Shintō. For a text-bearing PDF, install `python -m pip install '.[layout]'` and pass the PDF as input. The default output is a source-linked graph. Use `--tree` for a layout forecast. Both paths apply local geometry, contents and heading rules without calling a model. The public guide traces paragraphs to numbered references, captions and image boxes, and shows how to test an edition rule on separate pages. [Parser and worked examples](book_layout/README.md) · [Machine-readable guide](llms.txt) · [Results and token accounting](book_layout/benchmark/RESULTS.md) · [Research and bibliography](book_layout/RESEARCH.md)

## One end-to-end process

**L0 preserves the original. L1 records what is written. L2 records the meanings supported by that evidence.**
Keep the work's composition, surviving copy, reprint and visible script separate.
A modern book can contain a historical facsimile next to a modern caption. Route
those regions separately. A publication year or provider name cannot choose OCR.

Crop from the original resolution and retain the source hash, page, coordinates,
reading order, reader/version and routing reason. Regions include headings,
vertical columns, ruby, marginalia, genealogy, tables, signatures, seals and captions.
Detector boxes and image-caption links remain proposals until reviewed. Invalid
geometry stays unresolved. Never silently replace original glyphs with modern forms.

| Region or task | Reader | Current role |
| --- | --- | --- |
| Valid native text or saved OCR | Retained-OCR input | Reuse before running another reader; preserve named layers. |
| English print | Tesseract LSTM | Implemented for explicitly English regions. |
| Japanese book or magazine print | [NDLOCR-Lite](https://github.com/ndl-lab/ndlocr-lite) | Implemented default; verify old forms and small annotations. |
| Historical manuscript or woodblock | [NDL Koten OCR-Lite](https://github.com/ndl-lab/ndlkotenocr-lite) | Implemented explicit historical-Japanese adapter; upstream targets Japanese works through the Edo period and Chinese classics through the Qing period. |
| Difficult historical vertical line | [Honkoku OCR v19](https://huggingface.co/yuta1984/honkoku-ocr) | Implemented identical-crop comparison with Koten and printed NDL; external model files, explicit invocation, no automatic selection. |
| Layout or disputed strokes | Source inspection, optionally AI vision | Record the actual reviewer/model and what it saw. Sol is not an automatic acceptance authority. |
| Meaning and relationships | Cited sword library and native parsers | Preserve literal spans, negation, alternatives and source claims. |

Honkoku v19 is Yuta Hashimoto's September 2026 line recognizer for premodern
cursive writing. It can emit reading-gloss and annotation tags. Its 7,710-token
vocabulary bounds what it can represent; vocabulary inclusion does not establish
character accuracy. It does not detect page lines or translate. Ledger layouts and
split-line notes are known weaknesses. See the [model card](https://huggingface.co/yuta1984/honkoku-ocr#kuzushiji-ocr--line-level-recognition-with-annotation-structure).
`readers.ocr.comparison_engine` runs all three local readers on the same RGB line
crop. Supply `honkoku_package`, `koten_package` and `ndl_package` directories; model,
tokenizer, code and runtime hashes travel with the results. It preserves each raw
output, Honkoku annotation markup and decoder-limit status. `honkoku_layers`
separates body text from reading annotations and preserves unknown characters.

## When readers disagree

Keep every original output and align candidates to the same source region.
An agreement is supporting evidence, not a vote that establishes truth. Sol can
misread pixels or complete a familiar name; specialist OCR can omit a column or
modernize a glyph. A confident score from one model is not comparable to another's.

Inspect the disputed crop with its surrounding column, separate annotations, and
record the selected reading with its reason. For example, `國` and `国` may share
a lookup link while the transcription retains the visible form. Similar-looking
`冶` and `治` require a stroke check. If the image does not resolve a character,
retain the alternatives or an unreadable span. Translation cannot repair missing evidence.

For a fair comparison, run each reader on identical held-out line crops, then
measure page segmentation separately. Freeze independent reference readings before
viewing predictions. Measure character errors, omitted lines, exact names/dates,
reading order and caption/figure links separately; an overall text score can hide
wrong genealogy. See the [benchmark protocol](benchmarks/README.md#ocr-reader-comparison).
No complete Koten/Honkoku/Sol manuscript benchmark is published here.

## From text to searchable meaning

The four reviewable outputs are literal OCR/general dictionary meanings, complete
terms or names, supported sword readings/English with citations, and alternatives.
Match complete expressions with original offsets. Keep a character, a term, a school,
a smith name and a historical person as different objects. A name match never merges people.

A PostgreSQL deployment stores source identities, reader candidates, reviewed L1
and dependent L2 with one current selection per purpose. Search can follow documented
kanji variants, complete romanized forms, English meanings and cited relationships.
It returns the original page/region and the basis of each link. Missing evidence and
identity conflicts remain visible. A missing hit alone does not prove missing OCR:
inspect the pixels, repair that region, refresh dependent L2, and repeat the query.
Full-page English exports must remain aligned to those same reviewed regions.

`source_evidence.lookup` combines the portable facts with optional character
libraries and a source retrieval adapter. `parse` accepts up to eight explicit
`reference_queries`; it does not search the entire corpus for every character.
The private deployment supplies PostgreSQL search/fetch through this same entry
point. Returned passages retain citations, continuation and identity conflicts;
`limit` bounds hits and `max_bytes` bounds fetched passage data, not all metadata.

KANJIDIC2, Unihan, MJ and IVD support character readings, forms and documented
variants. PrimaryReference and SupportingReference supply cited sword meanings. Club smith records
support name, school, era and generation claims; dealer and NihontoDB records
describe objects and their attributed makers. Certificates remain attached evidence.
Tanobe quotations and sayagaki retain their actual source and attribution status.
A shared name or a quotation copied by several dealers is not independent proof.
Dictionary presence, related passages and majority OCR agreement cannot overwrite L1.

The default contextual selector uses source evidence and Japanese boundaries.
Qwen only assists stroke comparison. BERT and Jev are optional role/meaning selectors;
model scores are uncalibrated. The optional Astra/Sol **text-semantic** experiment
is separate from visual transcription; its live comparison remains pending.
See [native semantics](docs/native_semantics.md) and [approaches tried](docs/native_semantics.md#method-comparisons).

## What has been measured

The published 50-page grouping benchmark keeps the original **114 correct / 29
rejected, 79.7% precision, 35.1% recall** result, which missed its 80% precision target.
A declared geometry-counting repair gives 122/21 and 85.3% precision, 37.5% recall.
These are grouping scores against provisional AI references, not OCR or translation
accuracy. [Frozen evidence and reproduction](benchmarks/README.md) preserve both policies.

Honkoku's author reports **6.09% character error versus Koten-Lite's 8.05%** on
58,521 shared test lines from 214 materials, excluding whitespace. The sample
filters out severe NDL errors. This is an upstream comparison, not our manuscript
score or a Sol comparison. [Protocol and limitations](https://huggingface.co/yuta1984/honkoku-ocr#evaluation).

## Install and use

Requires Python 3.12+, a POSIX shell and external disk space. Linux is tested.

```sh
sh setup.sh --install-ocr
export KANJI_DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/kanji-translator"
cli="$KANJI_DATA_DIR/environment/bin/kanji-translator"
"$cli" scan /path/to/scans --semantic-profile contextual --output /path/to/empty-results
```

Outputs include `raw_ndl.txt`, `text.txt`, `terms.jsonl`, `interpretations.jsonl`,
`results.jsonl` and review files. Keep inputs, outputs, environments and models
outside the checkout. See the [researcher guide](docs/researcher_guide.md).
OCR configuration accepts `language=en` with external Tesseract/English data, or
`backend=koten`, `language=ja`, `script=historical` and external `koten_package`.
The adapters record external engine hashes; unsupported backends are rejected.
Add `--install-bert` for BERT; Jev needs `TYPESAFE_API_KEY` and the `jev` profile.
[Offline Jev replay](docs/native_semantics.md#jev-configuration-and-evaluation) requires no key. No paid inference starts by default.

## Contribute

Provide permitted complete spellings, readings/English, categories, exact citations
and review status. Preserve conflicts and independent source boundaries. Library
updates improve retrieval without retraining. Training/evaluation must split by work.
Fork current main and submit reproduction steps and before/after evidence. Run tests,
`git diff --check` and the release checks. Never commit private passages, scans,
credentials or corpus databases. Follow the [contribution guide](docs/reviewed_contributions.md).
[MIT](LICENSE) covers original code; [third-party notices](docs/notices/third_party_data.md)
cover separate software and data terms. External models keep their own licenses.

## Public benchmarks

Download the source packets and full graphs for Fujishiro Kotō and Shintō. The collection benchmark reports the selected edition and scan counts, the open questions, and checks of paragraph ownership on original pages. The research archive used the same parser on 50 PDFs covering 741 pages. [Downloadable public graphs](book_layout/README.md#download-the-two-completed-fujishiro-graphs) · [Current measurements](book_layout/benchmark/RESULTS.md#reviewed-paragraph-scope-and-research-paper-replay)
