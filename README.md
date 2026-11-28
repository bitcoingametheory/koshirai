# Koshirai

Koshirai turns Japanese sword pages into traceable text, terms, names and cited
meanings. It keeps the original lettering separate from lookup variants, English
interpretation and historical identity. A plausible smith name is not proof of a reading.

For a compact guide to OCR inputs, book structure and source verification, read
the [agent guide (llms.txt)](llms.txt).

The public package provides OCR adapters, layout and entry parsing, cited meaning
selection, and review/import contracts. Full-book visual review, complete English
translation and PostgreSQL storage are deployment responsibilities; the `scan`
command does not automatically perform them. Private books, scans and passages
stay outside public releases. Public examples retain their rights and attribution.

## Reading a whole edition

A book-level implementation can start with the selected text and positioned regions already available for each scan. The contents, printed folios and repeated headings establish the section. Within that section, the opening of the next entry limits how far a biography or catalogue description can extend. A caption or inscription may refer to one view, several views, or the entry as a whole. Record each relationship with the original page, coordinates and text offsets.

Determine the writing mode locally. In a traditional vertical Japanese spread, body text normally starts at the top of the rightmost column on the right leaf, proceeds down, and moves left. English prose normally moves across each line from left to right and down the page. Running heads, figure labels and tables can use a different arrangement. A learned margin proposes a boundary. Check the full scan for clipped strokes and separate marginal text before using the crop.

Account for every retained rectangle. Cite a matching selected passage or keep the supplementary reading with its original coordinates and region identifier. Preserve the recorded text source when an earlier transcription supplies a missing optical reading. For a ruled table, use the retained bands and cells to predict a reading order, then locate the printed rules on the original. For a numbered illustration, trace the marker to the exact characters in its legend. Two captions can share one OCR line. Save ambiguous picture matches and the first missing observation for the checker.

For verification, freeze alternatives before opening an independent reading. Measure section location, line order, whole-subject containment and the complete set of passages that describe each picture separately. Preserve the forecast when evidence is missing. Compare rule changes against the current parser on separate original pages and count earlier correct assignments that broke. A corpus operator supplies the edition-specific evidence, reviewer receipts and qualification history.

### Running the private book parser

From the private Sword checkout’s `code` directory, run `python -m book_layout parse input.pdf --output tree.json`. A second input form accepts retained OCR and detector rectangles. The same inference code reads both forms. To read a registered edition, use `parse --manifest MANIFEST --work WORK --output tree.json`. Add `--page N` to return one physical scan after fitting the whole book. The private parser implementation stays in Sword.

For a JSON input, supply an object with a `pages` array in physical scan order. Each page needs a positive integer `scan`, its original `source` identifier, `dimensions` as width and height, and `regions`. Supply `unit` and `frame` when known. Each region needs a unique local string `id`, a `kind`, and a `bbox` of left, top, right and bottom in the page’s coordinate system. A line carries `text`. A missing position is `null`. Optional `mode`, `font`, `size`, `bold` and `block` preserve measurements and native line groupings. Use `image`, `graphic` or `table` for a candidate illustration. `selected_ocr` preserves existing unpositioned text. A page-sized scan image needs positioned OCR for geometric conclusions.

The JSON result gives ordered heading openings and parents, page reading order, paragraph line IDs, proposed entries and picture relationships. Every location is a pair of scan number and local region ID. Follow a caption to its component boxes, caption lines and explicit references. An entry-wide association is a candidate. Page-level section candidates from an earlier reading retain their source receipt, range and uncertainty. For a selected corpus page, `verified_picture_passages` carries complete prior readings bound to the matching original, frame and selected OCR. Each alternative keeps its passage coordinates and both independent receipts. Cross-page paragraph joins remain candidates. The expected margin is descriptive. Outside-margin text and its coordinates survive.

To test a revision, save the first tree. A feedback JSON object names its `edition` and `forecast` hashes and contains an `observations` array. A witnessed heading correction carries `scan`, `source`, `region`, `field` set to `heading_level`, the `predicted` and `expected` levels, `status` set to `observed`, and its `receipt`. A null level means the region is outside the heading tree. Run `parse INPUT --feedback feedback.json --output revised.json`. Use an ordered `rounds` array to replay successive revisions. Missing observations retain the forecast. Conflicting votes for one style stay unresolved. Run `python -m book_layout verify tree.json revised.json held.json` on separate scans. A held file names the same edition and supplies observations. Supported fields are `heading_level`, `precedes` (with an `other` region), `caption_lines` and `related_passages`. The last two use arrays of source locations. The comparison reports gains, regressions, missing observations and calibration exclusions. Source-specific contents, corrections and benchmark results stay in the private benchmark.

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
See [native semantics](docs/native_semantics.md) and [approaches tried](docs/approaches.md).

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
[Offline Jev replay](docs/jev_research.md) requires no key. No paid inference starts by default.

## Contribute

Provide permitted complete spellings, readings/English, categories, exact citations
and review status. Preserve conflicts and independent source boundaries. Library
updates improve retrieval without retraining. Training/evaluation must split by work.
Fork current main and submit reproduction steps and before/after evidence. Run tests,
`git diff --check` and the release checks. Never commit private passages, scans,
credentials or corpus databases. Follow the [contribution guide](docs/reviewed_contributions.md).
[MIT](LICENSE) covers original code; [third-party notices](docs/notices/third_party_data.md)
cover separate software and data terms. External models keep their own licenses.
