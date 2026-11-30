# Koshirai

Koshirai turns Japanese sword pages into traceable text, terms, names and cited
meanings. It keeps the original lettering separate from lookup variants, English
interpretation and historical identity. A plausible smith name is not proof of a reading.

The graph can recover the correct occurrence of a repeated word and reconcile a heading’s depth with its registered parent. [Current measurements](book_layout/benchmark/RESULTS.md#printed-heading-depth-and-ordered-transcript-blocks)

For a compact guide to OCR inputs, book structure and source verification, read
the [agent guide (llms.txt)](llms.txt).

The public package provides OCR adapters, layout and entry parsing, cited meaning
selection, and review/import contracts. Full-book visual review, complete English
translation and PostgreSQL storage are deployment responsibilities; the `scan`
command does not automatically perform them. Private books, scans and passages
stay outside public releases. Public examples retain their rights and attribution.

The [paragraph and article benchmark](book_layout/benchmark/RESULTS.md#paragraphs-and-article-boundaries) follows each earlier OCR region into the current graph and measures how often a printed title governs the reconstructed passage.

The edition parser exports heading depth, parentage, printed folios, paragraph owners and the reading order, transcript positions and coordinates of the contributing lines. Some standalone headings and folios have an explicit record even when their paragraph question is open. Its outline counts paragraph owners by heading depth and shows which ranks depend on type size. [Read the graph fields and examples](book_layout/README.md#heading-depth-function-and-scope)

Checked item names can span columns inside a larger heading. [Nested item benchmark](book_layout/benchmark/RESULTS.md#local-item-titles-inside-an-enclosing-heading)

## Reading a whole edition

Koshirai works from the whole volume down to the individual passage. Repeated folios and heading styles establish where a section starts. Within it, reading order helps assign each paragraph, caption and picture to its owner. Each assignment points back to the original scan and the available region or text span.

```mermaid
flowchart TD
    source["Ordered scans, OCR and rectangles"]
    edition["Fit margins, folios and heading styles"]
    sections["Locate chapters, entries and reading order"]
    links["Group paragraphs and link captions and pictures"]
    result["Export source-linked JSON and open questions"]
    review["Inspect selected originals and record evidence"]
    source --> edition
    edition --> sections
    sections --> links
    links --> result
    result -->|sample or dispute| review
    review -->|replay with evidence| edition
```

On a traditional Japanese spread, read down each vertical column, starting on the right leaf and moving left. English prose usually runs left to right and down. Keep marginal text and mixed layouts visible. When two pictures share a caption, keep them together in one assignment. When two different assignments remain plausible, preserve both. [XML diagram and graph contract](book_layout/llms.txt) · [Research and bibliography](book_layout/RESEARCH.md)

### Running the book parser

From this checkout, run the following command with Python 3.12 or later. It reads the OCR and rectangles already included for all 243 scans of Fujishiro Kotō, fits the edition, and returns its chronology spread on scan 238.

```sh
python -m book_layout parse book_layout/benchmark/fujishiro-koto.json.gz --page 238 --output koto-238.json
```

Use the same command with `fujishiro-shinto.json.gz` and `--page 63` for Shintō. For a text-bearing PDF, install `python -m pip install '.[layout]'` and pass the PDF as input. The default output is a source-linked graph. Use `--tree` for a layout forecast. Both paths apply local geometry, contents and heading rules without calling a model. The public guide traces paragraphs to numbered references, captions and image boxes, and shows how to test an edition rule on separate pages. [Parser and worked examples](book_layout/README.md) · [Machine-readable guide](book_layout/llms.txt) · [Results and token accounting](book_layout/benchmark/RESULTS.md) · [Research and bibliography](book_layout/RESEARCH.md)

## One end-to-end process

```mermaid
flowchart TD
    A["L0: original file, source identity and edition"] --> B["Reuse valid saved OCR or native text"]
    B -->|OCR needed| C["Inspect regions, language and visible script"]
    C --> D["Native-resolution crops and suitable reader"]
    D --> E["Compare literal candidates against original pixels"]
    B -->|usable text| E
    E -->|unresolved reading or layout| C
    E --> F["L1: selected literal text, geometry and separate alternatives"]
    F --> G["L2: cited terms, names, meanings and proposed relationships"]
    G --> H["Search and fetch the exact source, page and region"]
    H -->|pixels prove a missed passage| C
```

**L0 is the evidence; L1 says what is written; L2 says what that writing supports.**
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

Replay both public-domain Fujishiro editions from their saved observations. The frozen collection replay reproduced 2,075 graphs across 82,048 available scans. The latest comparison records 1,777,698 open relationships. Of these, 1,343,902 ask which heading owns a paragraph. Private editions contribute aggregate measurements. [Downloadable public graphs](book_layout/README.md#download-the-two-completed-fujishiro-graphs) · [Question counts](book_layout/benchmark/RESULTS.md#what-the-open-questions-count) · [Collection benchmark](book_layout/benchmark/RESULTS.md#ten-hour-collection-replay)
