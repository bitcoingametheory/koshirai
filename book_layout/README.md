# Reverse-engineering the layout of a book

A nearby title can govern an article that contains a photograph caption or a price list. Verify the subject’s role, retain each complete title span, and test retrieval through the normal search. [Overnight results](benchmark/RESULTS.md#overnight-verification-on-december-1)

The same parser accepts OCR and rectangles alone or an edition’s retained evidence. Compare the two on the same inventory and check optical correctness on original pages. [Measured comparison](benchmark/RESULTS.md#semantic-cold-start-and-illustrated-leaves)

## Find a repeated label

```sh
python -m book_layout find graph.json.gz 初期銘 --folio 214 --images --limit 3
python -m book_layout find graph.json.gz 初期銘 --near 忠吉 --images --limit 3
```

Use the printed spelling in the source for both the label and the context phrase. On a spread, the search distinguishes the two leaves. Read `location.folio_basis` for a printed or sequence-supported number and `location.near.scope` for the relationship to the context. An empty result means this graph lacks a supported match. A bare query returns the count of matched locations. [Evaluation](benchmark/RESULTS.md#repeated-occurrences-and-original-only-readers)

## Review labels on vertical plates

Install the image dependencies with `pip install '.[images]'`. Use the public graph, its matching packet and the original image bytes for one scan. This command returns candidate pairs as JSON.

```sh
python -m kanji_translator.image_regions graph.json.gz 44 original.jpg > proposals.json
```

Inspect the original at both boxes. Keep complete rows for legible text and a bounded subject in an array named `accepted.json`. The text must refer to the view in that row. A nearby body column, a clipped caption or a second possible subject leaves a pair open. Apply the reviewed rows and rerun the regular parser.

```sh
python -m kanji_translator.image_regions graph.json.gz 44 original.jpg --accepted accepted.json --packet edition.json.gz --output reviewed.json.gz
python -m book_layout parse reviewed.json.gz --output reviewed-graph.json
```

The register stores a typed assignment and separate crop hashes. The selected line and view retain their original coordinates. For signed examples, the search follows the pictured inscription to its assigned entry and heading when the literal opens that heading. The returned witness identifies all three nodes. Other views sharing the entry remain available as context. [Edition and retrieval measurements](benchmark/RESULTS.md#searching-for-a-passage-and-its-picture)

## Retrieve a passage and its picture

A full image result distinguishes a linked caption or inscription, a proposed subject box and the illustrations sharing the passage’s entry. `entry_image_count` counts source nodes with a recorded membership and `entry_image_examples` returns at most three. A source can have more than one detector or crop for one physical object. A numbered reference points back to its caption. The figure rectangle inherited from that caption can still cut off part of an image or include its neighbor.

For a bilingual term, `find GRAPH TERM --lexicon lexicon.json` accepts a `materials` object keyed by normalized English labels. Each witness carries `english`, the Japanese `literal`, a `source_sha256` and a `locator`. A glossary PDF locator includes its scan, node address and bounding box. The file search preserves competing spellings and citations.

From the repository root, run this command to look up the printed name 正廣 in Kotō. The full result identifies the image, its native rectangle, the source hash, the scan link and the relation that led there.

```sh
python -m book_layout find book_layout/benchmark/fujishiro-koto-graph.json.gz 正廣 正広 --scan 152 --images --limit 3
```

For text discovery, add `--brief`. Its image count counts each distinct target once across caption, inscription and reverse links. Retrieve further matches with `--offset`. To include a cited dictionary, use `--lexicon FILE` with the bilingual `terms` or `forms` arrays. An entry supplies `printed_romaji`, `literal` and `citations` with a source SHA-256 and locator. Lookup folds Latin macrons and separators for matching the printed reading. Each proposed Japanese spelling retains its dictionary witness. A list of printed variants keeps its original headword. Different senses or personal identities can share a reading.

The lookup follows the matching line to its recorded paragraph and governing heading. A direct picture relationship can run from caption to picture or from picture to text, including across scans. Check the whole alternative target set when one caption identifies several pictures. On the source scan, confirm the inscription or label and test the nearest rival subject. Section membership, OCR agreement and a valid rectangle are separate evidence. [Source-first benchmark and replay](benchmark/RESULTS.md#searching-for-a-passage-and-its-picture)

The parser takes one ordered edition and produces a JSON graph with links back to its printed evidence. It can start from a text-bearing PDF or from the OCR, rectangles and reading directions that a previous pass already collected. The second input is how the two Fujishiro examples work. A scan-only PDF returns its image and a hold for missing positioned text. The original pixels remain the evidence for any later optical check.

The [pipeline diagram](../README.md#reading-a-whole-edition) and its [XML representation](llms.txt) describe the edition parser.

To follow a Fujishiro index row, open its `listed_folio` and `contents_destination` links. The first identifies the physical leaf, the second its named heading. `index_reading` and `heading_reading` point to retained OCR spans when the two optical records differ. A photograph can belong to a registered example group whose `entry_heading` supplies the smith. The source keeps its commentary windows separately identifiable. [Twenty-nine printed examples](benchmark/RESULTS.md#following-a-smith-index-to-its-printed-heading)

When two titles occur on one leaf, verify the full printed headline, the local reading direction and the paragraph’s side of each divider. Check whether an image contains a reproduced inscription, or a directory contains a more specific named item. The retained graph can answer through the enclosing section while the local owner is open. [Measured paragraph retrieval](benchmark/RESULTS.md#article-boundaries-and-paragraph-retrieval)

## From OCR lines to a section

A paragraph can span several printed columns. For vertical Japanese prose, the parser follows consecutive OCR lines from right to left. It joins neighboring columns when their width and top alignment agree and the first column ends mid-sentence. Indentation, a fresh opening, or a break in the retained sequence can start another paragraph. All member region IDs survive in the graph.

On an illustrated periodical page, a nearby large heading can govern a whole reconstructed paragraph. The parser checks its position against the body band and excludes short labels beside a larger heading where a byline could occupy that position. A link to an indexed article supplies broader context. Two stories can share a leaf, so page spans alone establish ownership only on an exclusive interior leaf.

Edition packets accept two optional page fields.

| Field | Representation | Evidence retained |
|---|---|---|
| `source_order` | Region IDs in the retained OCR sequence, with JSON `null` for a separator | The original region IDs, rectangles and literal text |
| `ordered_transcript` | Text with the blank lines from the retained OCR reading order | If all rows and separators match, the graph records inclusive, one-based ordinal ranges in `source_text_blocks` and the transcript SHA-256. |
| `article_openings` | An array of records with `id`, `title`, `end_scan`, `source` and `receipt` on the first scan | Original file identity, inclusive end scan and the cited index record |

The article range stops at a missing scan or a change of original file. Opening, closing and overlapping leaves need finer evidence. [Measured results](benchmark/RESULTS.md#paragraphs-and-article-boundaries)

## Run a whole edition

The same `book_layout.document.parse_edition` function fits file inputs and editions supplied by a collection adapter. On a POSIX worker, set `BOOK_LAYOUT_RUN_LOCK` to the same writable lock-file path for each managed command to serialize runs. A waiting command acquires the lock after the current process exits. Archive each original PDF before parsing and index its SHA-256, source URL, parser revision and graph checksum. A page filter selects output after the edition fit.

From the Koshirai checkout with Python 3.12 or later, these commands use only the standard library. Each reads the entire edition before returning the requested spread. Omit `--page` to write the whole graph.

```sh
python -m book_layout parse book_layout/benchmark/atlas-example.json --output atlas.json
python -m book_layout parse book_layout/benchmark/fujishiro-koto.json.gz --page 238 --output koto.json
python -m book_layout parse book_layout/benchmark/fujishiro-shinto.json.gz --page 63 --output shinto.json
```

Run `python -m book_layout outline atlas.json` to see its sections, paragraph and picture counts, and coverage by relationship. `outline index.json --work WORK_KEY` validates the selected file’s checksum and forecast. Both commands also read older saved layout trees.

If the usual folio check finds no chapter openings, the parser revisits pages explicitly marked as contents. It reads a title before the dotted leader and a folio at the end of the row. An author's name can appear between them. It looks for a unique later line with the same title. Two distinct titles and folios must imply the same scan offset, and any independently established folio offsets must allow it. Competing offsets or repeated destination titles keep the opening unresolved. Each accepted heading links back to the contents row and the printed number.

When an earlier passage review names a rectangle, the tree links its complete passage set to that exact box. A detector may have drawn the same picture a few pixels wider. In that case both rectangles remain addressable, and only the reviewed rectangle inherits the previous reading. An explicitly empty passage set is a recorded observation.

For a PDF with selectable text, install the PDF reader and run the same command. Native lines, font measurements, image rectangles and drawing clusters become observations.

```sh
python -m pip install '.[layout]'
python -m book_layout parse input.pdf --output edition.json
```

To parse both complete public editions into separate files, run the same command once for each input. The stored-collection adapter in Sword supplies one edition at a time through this entry point. The public fixtures contain the edition material needed for offline replay.

```sh
for volume in koto shinto; do
    python -m book_layout parse "book_layout/benchmark/fujishiro-${volume}.json.gz" --output "${volume}-graph.json" || exit 1
done
```

## Read source-linked paragraphs and pictures

```sh
python -m book_layout parse book_layout/benchmark/fujishiro-shinto.json.gz --page 63 --output page.json
python -m book_layout parse book_layout/benchmark/fujishiro-koto.json.gz --output volume.json
```

Both commands fit the whole edition. Omitting `--page` exports every scan. `coverage` always describes the edition. Each returned page identifies its original, dimensions and reading mode. Use a link's `subject` to find its node on that scan. Follow each `[scan, node ID]` in `alternatives[].targets` to the printed evidence. Read the node's role, text, source region IDs, rectangle and offsets where available. Some retained records have only a region reference or an enclosing section.

The parser first locates sections from contents, repeated title styles and printed folios. On vertical spreads it checks the right leaf first and reads columns downwards, moving left. It pairs vertical index labels with printed numbers and compares the numbered leaf's heading. Hanging indents help join English glossary definitions. Picture and paragraph records that share an entry retain that scope. A separate geometric test places an OCR line inside a picture if its rectangle is at least 93% enclosed and a detector identifies a matching picture. OCR within the field can still be incomplete or wrong. Caption and inscription registers, cross-scan quotations and panel-parent references supply more specific links.

A layout link is `linked` when the evidence supports one assignment, which may include several joint targets. An `open` link retains all competing assignments or missing targets. A lexical lattice belongs to a missing kanji or word. Two supported meanings can remain open there, each with its own evidence. For example, before visual feedback the far-right photograph on Shintō scan 63 had an OCR fragment and an open entry. Its photographed signature matches the printed example on scan 62. The portable register includes that observation and its pixel bounds. Each edition's coverage and spot checks are in [the benchmark](benchmark/RESULTS.md#working-picture-and-passage-links).

An external contents list can supply a chapter opening. An indexed section carries the catalogue receipt, its opening and next range IDs, and the ordered source identities through both boundaries. The parser checks each original and assigns broad context only on exclusive interior leaves. A more specific existing owner takes precedence. The boundary leaves retain their local evidence.

## Heading depth, function and scope

Line nodes carry the original rectangle and the text's local writing direction (`mode`). The position in the fitted reading order is `reading_index`. Where the upstream OCR supplies an order, `source_reading_index` records its original one-based slot. Missing slots keep their place. The page records the number of supplied slots, its coordinate unit and any supplied rotation. A Japanese vertical page can contain a horizontal title or caption. Native PDF lines retain the representative font, point size and bold flag when supplied. A scanned line can supply direction through its shape while leaving its font unknown.

The page’s `selected_text_sha256` identifies the exact UTF-8 text used for source offsets. A line gets a one-based `selected_text_line` when its entire literal and offsets agree. Blank source lines retain their slots. Where only a transcript survives, its line order remains available. A source-checked box can locate one complete transcript line while its neighbors retain their original offsets and missing geometry. Use a `--regions` line with its existing `selected:N` ID, exact `text` and `offsets`, a measured `bbox` and a one-based `optical_reading.selected_text_line`. The enclosing observation records the source, dimensions and render hash.

A line spelling “Foreword” or “Index” can have a `publication_role` without opening a new branch of the hierarchy. The same wording can appear on a continuation leaf. An open `line_paragraph` can also carry a `structural_record` pointing to the printed title or folio that accounts for the whole line. Paragraph coverage and these alternate records are measured separately.

The fitted `expected_margins` give normalized left, top, right and bottom bounds for odd and even scan numbers. `outside_expected_margin` flags a line crossing those bounds. Its rectangle and text remain addressable in the same coordinate system. This includes marginal notes, displaced lines and folios. A missing outer edge in the original scan remains missing.

The graph gives inferred and registered section nodes a numeric `level` and a `level_basis`. H1 opens a top-level division of this edition. H2 opens a child, and H3 a child within it. Follow `heading_parent` to find the actual parent. A printed part can contain chapters. A register can explicitly name an H3 inside an H1 with no H2 on record. The parser preserves that gap. Section `role` names a printed division or recognized publishing function. A top-level opening without a named function has the generic role `section`. Older graphs used `chapter` for every H1. Use `division` for an explicitly numbered part, chapter or section, and `publication_role` for a recognized printed function such as foreword, index or glossary. A local article title or headword can own text while its book-wide rank remains unknown.

In vertical Japanese type, a PDF text object may hold a single character. The parser groups touching characters in the same native block when their column, direction, size and font agree. It can reconstruct a bold title from that run. Each contributing character keeps its original rectangle. A paragraph consisting of one such run preserves the continuous printed text. Horizontal captions on the same spread retain their own direction.

The parser tests numbering within its enclosing section, repeated local display styles, contents destinations and printed folios. A local PDF bookmark can supply a depth when its title uniquely matches a positioned line at the destination. A nested bookmark also needs its active parent. The graph keeps the bookmark ordinal and physical page. Running titles, table labels, captions, bylines and ornaments can have heading-like typography. Their position, repetition, text and relation to neighboring material help distinguish them.

The `outline` command counts direct paragraph owners by depth, local role and rank evidence. An H3 based on repeated display size remains an estimate. An exact bookmark and printed title can corroborate that rank. A price, a bare bullet and consecutive lines that visibly wrap one native sentence supply no typographic heading evidence of their own.

Several paragraphs can point to the same opening, across leaves when the source register continues its reference without interruption. A paragraph retains a link to its printed owner. That owner’s parent supplies broader context. A figure can have a caption and a section, each with its own evidence. Margin estimates describe the usual text area by page parity. A displaced line keeps its coordinates, and a missing edge of the scan stays missing.

An inspected original can settle a local owner. Pass a JSON array with `--regions checks.json`. Each record identifies the `source`, `scan`, `dimensions`, `frame`, `render_sha256` and `method`. Set `regions` to an empty array when the existing boxes suffice. A `paragraph_headings` item lists the paragraph’s ordered source region IDs in `lines` and its jointly witnessed title region IDs in `titles`. Separate observations that point to different titles remain competing assignments. The saved graph records the render digest with the link.

For a single printed title that wraps across lines or vertical columns, supply its region IDs in reading order and set `join_title_with` to an empty string or one space. The graph retains each region and their combined bounds. For a paragraph shared by several titles, supply the title IDs together and omit the joining field.

```json
{"lines":["body-line"],"titles":["title-right","title-left"],"join_title_with":""}
```

## From contents to a picture and the paragraph that describes it

The four-scan atlas example is original teaching material. Its contents on scan 1 list *1 Landforms* and *1.1 Valleys* on printed page 10. Open `atlas.json` after running the first command and follow these decisions. [Example input](benchmark/atlas-example.json)

| Level | What the program does | What to inspect in the atlas result |
| --- | --- | --- |
| Edition and folios | Count the difference between printed Arabic numerals near the edge and the physical scan number. Keep offsets supported on at least three different scans. Multiple offsets can survive. | All four scans support printed number = scan + 8. Thus printed page 10 points to scan 2. |
| Contents and chapter | Read a printed contents row, try the supported offsets and look for the same normalized title on the indicated later scan. Distinguish a navigation row from the body heading and from repeated running text. | The chapter at `[2,"chapter"]` records the witness `[1,"toc-ch",10]`. |
| Section and entry | A stack attaches an opening to the nearest open heading at a shallower level. A peer or shallower opening closes its predecessors. A scan gap marks their ends uncertain. Repeated entry marks and numbered patent claims can open entries within that scope. | Section `[2,"heading"]`, *1.1 Valleys*, has parent `[2,"chapter"]`. The example has no catalogue entry. |
| Paragraph | Preserve line IDs, offsets and source blocks. Adjacent body lines sharing their block and owners form a paragraph. An open sentence on adjacent scans with matching owners can get an explicit continuation candidate. | The paragraph starting at `[2,"body"]` belongs to *Valleys*. Its literal mention of Figure 1 supplies a reference. |
| Caption, image and passage | Resolve a printed reference against numbered captions across the edition. Rank nearby picture regions by geometry and group aligned components around the caption. Retain competing captions, missing pictures and entry-wide context. | The text of `body` uniquely references `caption`. The caption proposes `map`, at `[90,268,360,401]`. The unique label and the geometric picture assignment are recorded as separate claims. |
| Margin exception | Estimate typical bounds separately for odd and even physical scans from normalized line edges at the 5th and 95th percentiles. Preserve text beyond the bounds and mark its position. | The note `aside` at `[498,607,594,619]` has `outside_expected_margin: true`. Its words and coordinates survive. |

In the English reference book, the contents on scan 10 point to printed page 55. Scan 77 contains *Types of Sori* in the terminology chapter. Six diagram captions there have five distinct definition headwords. Two drawings share one definition. In a catalogue, the same word next to a measurement can describe an individual blade. In a patent, a numbered claim can depend on a much earlier claim across a column break. A word match proposes a location. A heading, entry boundary, folio or explicit reference supplies evidence for the relationship.

## Where tokens are spent

The local `parse`, `verify` and `replay` commands make **zero model calls**. They visit all supplied pages using Python and, for PDFs, PyMuPDF. Counters fit the dominant text size, recurring edge strings, folio offsets and entry marks. Coordinate comparisons establish columns and reading order. One edition-wide pass can reuse these decisions throughout the book and resolve a later reference to an earlier figure. Adding a page costs local processing time and memory. Preparing OCR earlier or asking a reviewer for a new visual judgment has its own cost.

A useful review question names two predictions that disagree on an observable feature. For example, does the rule on the left leaf continue the chronology, or has the colophon started? Freeze the forecast, inspect the relevant original with enough surrounding context to see a boundary, record the observation, then test the changed rule on different originals. A missing observation keeps the old forecast and earns zero fresh-page credit. Two readers can agree on the words of a caption and still lack evidence for the full subject of its photograph. Historical token use, missing checks and held regressions are recorded together. [Results and accounting](benchmark/RESULTS.md)

## Two public-domain editions of Fujishiro

The included compressed JSON files contain page dimensions, selected OCR, positioned text and detector boxes, six retained editorial intervals per volume, and public NDL frame links. Each page identifies its source scan and original checksum. Openings carry a checksum of their public witness record. Complete prior picture readings, where available, carry the compared text and coordinates. The text is an OCR reading and can contain errors. NDL records the public-domain designation for both editions. Attribution is to the National Diet Library, Japan. [Kotō catalogue record](https://ndlsearch.ndl.go.jp/books/R100000039-I1116200) · [Shintō catalogue record](https://ndlsearch.ndl.go.jp/books/R100000039-I1116191) · [NDL reuse terms](https://www.ndl.go.jp/en/use/reproduction) · [Edition rights records](../benchmarks/scan_rights.json)

- **Kotō, chronology.** Start on the right leaf of the open spread. Read each vertical body column from top to bottom, moving left through the columns before crossing to the left leaf. On scan 236 the dictionary ends on the right and the chronology opens on the left. The table fills both leaves on scans 237–239 and only the right leaf on scan 240. A whole-page boundary would put colophon material inside the chronology. Earlier work on scan 238 predicted two text rectangles despite 461 positioned regions already being available. The native rules and era heading provided contrary evidence. [Opening on scan 236](https://dl.ndl.go.jp/pid/1116200/1/236) · [Chronology on scan 238](https://dl.ndl.go.jp/pid/1116200/1/238) · [Mixed spread on scan 240](https://dl.ndl.go.jp/pid/1116200/1/240)
- **Shintō, illustration.** On scan 63, F2 is the middle of the three forecast views on the left leaf. The original shows part of the subject outside the forecast. Compare the original and proposed rectangles in the results file against the full spread, including the narrow printed strips on both sides. Sol marked 10 candidate views across the spread and Terra marked 7. Both marked their inventories incomplete. The wider F2 box remains a proposal. On scan 145, two readers linked a passage comparing signature characters to F3. That agreement supports the passage link alone. [Scan 63 coordinates and reader counts](benchmark/RESULTS.md#shinto-scan-63) · [Scan 63 original](https://dl.ndl.go.jp/pid/1116191/1/63) · [Scan 145 original](https://dl.ndl.go.jp/pid/1116191/1/145)

English body lines normally run left to right within each column. The physical scan sequence and printed folios determine page progression for either edition. Writing mode is local. A horizontal heading, a rotated caption and a vertical body column can share a Japanese spread. The portable parser preserves individual region modes and uses the dominant text direction to order a page. Mixed-mode and whole-spread order remain measured limitations.

## Inputs, output and correction

`parse` writes the linked edition. `--links` remains compatible with previous commands. Use `--tree` when examining the intermediate heading fit or using the tree-based forecast verifier.

A JSON object contains `pages` in increasing physical scan order. Each page has `scan`, `source`, `dimensions` as width and height, and `regions`. Each region has a unique string `id`, a `kind`, and a `bbox` of left, top, right and bottom, or null. Text regions carry `text`. Optional fields include `unit`, `frame`, `mode`, `size`, `font`, `bold`, `block` and `offsets`. Retain unpositioned text in `selected_ocr`. Use `image`, `graphic` or `table` for illustration candidates. Native PDF geometry uses unrotated crop-box points. The Fujishiro files declare their own coordinate units. [Input and inference](document.py)

The `--tree` export (`book-layout-v1`) records `rules`, inferred `sections`, inherited `registered_sections`, recurring `section_layouts`, `entries`, `captions` and `pages`. Each page carries its original regions, reading order, paragraphs, figures, typed relations, picture links and holds. A location is a physical scan and a region ID. A missing owner, an ambiguous owner and an independently observed empty owner set have different meanings. A geometry-only candidate cannot establish that the linked passages are exhaustive.

```sh
python -m book_layout parse --tree input.pdf --output before.json
python -m book_layout parse --tree input.pdf --feedback feedback.json --output after.json
python -m book_layout verify before.json after.json held.json
python -m book_layout replay /usr/share/doc/printer-driver-foo2zjs/manual.pdf
```

Feedback names the frozen `edition` and `forecast` and supplies `observations`. A witnessed `heading_level` observation names `scan`, `source`, `region`, `predicted`, `expected`, `status` and `receipt`. A null level means outside the heading tree. A contradiction can revise all occurrences of the measured font style in this edition. Conflicting votes stay unresolved. Subsequent rounds name their parent forecast. Held observations can test `heading_level`, `precedes`, `caption_lines` and `related_passages`. The verifier excludes the entire calibration scan and reports gains, regressions and missing observations. The printer replay checks the forecast against the matching manual and compares the counts with the published answers. [Replay fixture](benchmark/printer-heading-check-37e2bfe566.json)

## Source map and integration

| Modules | Responsibility |
| --- | --- |
| [Command line](__main__.py), [document](document.py), [runtime](runtime.py) | File input, edition-wide fit, hierarchy, graph, comparison, public replay and content identities. |
| [Sources](sources.py), [sampling](sampling.py), [grammar](grammar.py) | Bind retained observations, sample layouts, derive section witnesses and constrain their sequence. |
| [Text layout](text_layout.py), [panels](panels.py), [print geometry](print_geometry.py) | Locate columns, folios, plate components, seams, printed rules and figure extents. |
| [Passages](passages.py), [forecast](forecast.py), [learning](learning.py) | Propose paragraph, picture and entry assignments, freeze alternatives and test rule changes. |
| [Agreement](agreement.py), [local review](local_review.py), [review](review.py) | Compare independent original-bound readings, check local pixels and record conflicts and incomplete checks. |


File parsing runs offline. Registry commands read source-bound corpus evidence through the operator’s PostgreSQL adapters. The former timed `predict` and `supervise` commands and their aliases have been retired. Use `parse` for an edition. In Sword, `ingest DIRECTORY` uses the same edition parser for the complete selected collection.

[Research and bibliography](RESEARCH.md) · [Experiments, failures and token accounting](benchmark/RESULTS.md) · [Machine-readable guide](llms.txt)

The English corpus integration uses the logical edition prefix `book:EnglishReference:`, the SQL view `catalogue.english_reference_pages` and edition adapters named `english_reference`. An operator maps its own holdings onto those interfaces. Public Fujishiro inputs use NDL frame identifiers.


## Reusing a column pattern across publications

A vertical register can print a headword, a place or other qualifier, and several lines of detail in one column. Teach the parser the relative spacing on an identified original. It measures the distances between adjacent column centers in units of the median heading width. The saved prior contains this measurement, the length of the headword, the literal qualifier vocabulary and the evidence used to fit it. Target pages keep their own coordinates and text.

```sh
python -m book_layout learn-columns training-pages.json observed-heads.json > prior.json
python -m book_layout parse --tree target-pages.json --output baseline.json
python -m book_layout parse --tree target-pages.json --prior prior.json --output candidate.json
python -m book_layout verify baseline.json candidate.json held-observations.json
```

In `observed-heads.json`, supply `qualifiers`, optional `ditto` literals and a `groups` array. Each group supplies its `scan`, original `source`, independent `receipt`, and at least three `heads` in visual order from right to left. Each head identifies its source `region` and the observed `name` and `qualifier` at the start of the region text. The reader rejects a group whose order, literal text or source identity disagrees.

On the target the parser requires aligned vertical columns, compatible spacing and local literal evidence. Leader dots indicate navigation. Repeated ditto marks require an explicit qualifier in the same horizontal band before the parser proposes a field. Every proposal keeps its heading and candidate member regions. The name field remains a hypothesis until the entry's meaning is independently checked. A headword followed by a place can be part of an official title. An optional witnessed compound in the training evidence can veto this interpretation when the same suffix follows another literal qualifier.

An optional `qualifier_compounds` array supplies negative evidence. Each example names the original `source`, `scan`, `region`, independent `receipt`, literal `qualifier` and the `suffix` that changes its meaning. Include its page in the training input. Future proposals abstain on that compound form. Separate original pages test whether the change removed genuine entries.

For paired evaluation use `field: column_fields` with the source region ID and an expected two-element array of headword and literal qualifier. Supply JSON `null` when the original establishes that the requested register pair does not occur at that region. Training originals and missing observations have separate counts. Vertical contents pages also expose `contents_rows` with their literal labels. A numeric OCR suffix supplies a candidate printed folio. Confirm it against the printed number and target heading before accepting the destination.

For a digital catalogue, `published_asset_references(source_bytes, urls)` records literal image URLs with their document checksum and byte offsets. Put its result in the citing page’s `asset_references` and retain `asset_url` on each image. The tree records the referring scans and exact spans in `document_citations`. A second publisher gallery or manifest can verify those links. Figure-specific caption and paragraph assignments require their own evidence.

## Replay the research comparison

For a publication with a text-bearing PDF, save the original-language patent HTML beside the print. The parser reads the print independently. The optional checker reads the claim markup afterwards.

```sh
python -m pip install '.[layout]' beautifulsoup4
python -m book_layout parse --tree publication.pdf --output publication-tree.json
python -m book_layout.benchmark.patent_claims publication.html publication-tree.json
```

The CompHRDoc replay reads the official Git LFS archive, checks its SHA-256, strips the role, reading order and parent labels, and fits each work from the retained text and geometry. It writes per-work forecasts, the proposed word-break continuations and the scored inventory. The second command uses those same physical pages for the geometric folio experiment. Both work offline once the archive is local.

```sh
python -m book_layout.benchmark.comphrdoc CompHRDoc.zip research-output/documents
python -m book_layout.benchmark.folio_templates research-output/documents CompHRDoc.zip research-output/folios
```

For the Japanese transfer experiment, make the pinned Archival Structures package and its relational-clustering dependencies available in a separate Python environment. Run the following from the Koshirai checkout. It prints each registered page, cluster and predicted section.

```sh
python -m book_layout.benchmark.fujishiro_clusters book_layout/benchmark
```

[Bibliography](RESEARCH.md#research-source-index) · [CompHRDoc archive](https://github.com/microsoft/CompHRDoc/blob/ca0fb394bdf01918f49ce2b61ef1564adb8e8b04/CompHRDoc.zip) · [Machine-readable scores](benchmark/results.json)

## Read existing DjVuXML paragraphs

Pass an Internet Archive DjVuXML file directly to the normal parser. It reads each OBJECT as a scan, each LINE as an addressable text region and each supplied PARAGRAPH as a block. Word boxes establish the full line extent. A missing word coordinate leaves that line's text and offsets available for review. A blank scan retains its place. The source ID is the SHA-256 of the supplied file, including its compressed bytes when using `.xml.gz`.

```sh
python -m book_layout parse stultiferanauisn00bran_djvu.xml --output book.json
python -m book_layout outline book.json
```

On Fischer's GW5056 edition, all 6,978 nonempty lines retained their literal text offsets. Preserving the OCR's paragraph memberships recovered 2,406/2,558 complete source groups, including 1,560/1,649 multiline groups. With memberships withheld the normal parser recovered 846/2,558. This measures preservation of upstream structure. The archive OCR supplies no independent verdict on all passages belonging to a woodcut. [Public source and OCR downloads](https://archive.org/details/stultiferanauisn00bran)

## Replay the section and paragraph experiments

From the repository root, install the optional methods with `python -m pip install scikit-learn==1.7.2 pdfminer.six==20250506`. The normal book parser uses its existing layout dependencies. A register can supply selected OCR, positioned text, or both. Use a source volume with known section names and a second, ordered target volume. The predictor reads the source register’s names and outputs one candidate per target scan.

```sh
data=book_layout/benchmark
python -m book_layout.benchmark.fujishiro_clusters "$data/fujishiro-koto.json.gz" \
  --predict "$data/fujishiro-shinto.json.gz" > shinto-sections.json
python -m book_layout.benchmark.fujishiro_clusters "$data/fujishiro-shinto.json.gz" \
  --predict "$data/fujishiro-koto.json.gz" --regions-only > koto-region-sections.json
```

For two facing leaves on one scan, supply the source names by physical scan and side. The published observations for the two end-matter comparisons are in `fujishiro.source_labels`. Predict in right-leaf, left-leaf order. This trial assumes the gutter is at the image midpoint. A text box that straddles it is listed for review on the output and the source rectangle is preserved. Inputs from another binding or camera position require their own gutter evidence.

```sh
python -c 'import json; print(json.dumps(json.load(open("book_layout/benchmark/results.json"))["publisher_method_reexamination"]["fujishiro"]["source_labels"]["koto"]))' > koto-leaves.json
python -m book_layout.benchmark.fujishiro_clusters "$data/fujishiro-koto.json.gz" \
  --predict "$data/fujishiro-shinto.json.gz" --leaf-labels koto-leaves.json > shinto-leaves.json
python -m book_layout.benchmark.comphrdoc CompHRDoc.zip academic-trees --paragraph-method pdfminer
python -m book_layout.benchmark.folio_templates academic-trees CompHRDoc.zip margins --margins
```

Each academic replay freezes the tree and proposed joins before loading the reference hierarchy. `whole_paragraph_and_owner` counts the baseline. Add `grouping_gains` and subtract `grouping_losses` for the selected alternative. Choices also include `spacing`, `typeset`, `boundaries`, `bounded` and the original `word-break` replay. The margin experiment compares each held page with the median body extent of other pages of the same parity, falling back to other pages if necessary. Its two error counts cover literal clipping by the prior and clipping after expansion to include observed body boxes. Neither step modifies the original. [Author dataset](https://github.com/microsoft/CompHRDoc) · [Measured comparisons](benchmark/RESULTS.md#source-re-examination-and-independent-tests)


### Compare scholarly figure extractors on an original

Build PDFFigures2 from commit `3d7ad46753d4a315cccd1c2bcab398380e88c534` using the authors' `sbt assembly`. Generate its data file and a Koshirai tree from the same PDF. Use the paper's key from the pinned conference annotations. The comparator checks the tree's source hash and records the upstream output hash. It reports both proposals, the fallback and the effect of the prose check. A caption and rectangle still need independent evidence for any additional body passages.

```sh
mkdir -p figure-output
java -jar pdffigures2.jar -d figure-output/ icml13_6.pdf
python -m book_layout parse --tree icml13_6.pdf --output paper-tree.json
python -m book_layout.benchmark.figure_pairs icml13_6.pdf paper-tree.json \
  figure-output/icml13_6.json annotations.json icml13_6 > comparison.json
```

[Upstream build instructions](https://github.com/allenai/pdffigures2/tree/3d7ad46753d4a315cccd1c2bcab398380e88c534) · [The matching annotation file](https://github.com/allenai/pdffigures2/blob/3d7ad46753d4a315cccd1c2bcab398380e88c534/evaluation/datasets/conference/annotations.json)

A contents title identifies its destination. When a registered title matches the same positioned text span and has a unique parent, the graph records its witnessed depth in `level`, its original prediction in `forecast_level`, and the matching section in `rank_witness`. Following `heading_parent` gives the enclosing division. Repeated paragraph text can acquire exact offsets when every nonblank row in a separately retained reading order matches the selected transcript. Existing offsets are checked before new positions are accepted.

A checked nested title uses the optional `enclosing` region ID and `title_spans` on a `paragraph_headings` observation. Each span is a half-open character interval in its corresponding title line. Supply the lines in printed order. The graph retains those slices in `source_text_spans`. Follow `paragraph_heading` to the item and `heading_parent` to its enclosing title. A previously supported broader assignment remains addressable via `enclosing_heading`.

## Inspect the evidence for a local heading

For a title inside a packed contents column, follow `contents_destination` from its `contents_row`. Its `span` identifies the title in the source region. Use `paragraph_heading` on the destination page to find text under that opening. For a publisher's image URL, follow `cited_by_record` to the original byte range. For a vertical register, `entry_fields` returns one group of source lines. [Checked cases](benchmark/RESULTS.md#contents-paragraphs-and-published-assets)

## Compare headings across editions

Parse each edition using its own pagination. Supply the two saved graphs and a bilingual dictionary with printed readings and source citations.

```sh
python -m book_layout counterparts japanese.json.gz english.json.gz kanji_translator/resources/sword_library.json.gz --scan 290
```

A proposal gives both source nodes and originals, the literal title terms, the repeated title patterns and the nearby terms that support the comparison. The page filter selects the output after the comparison has learned the patterns across both editions. In a vertical illustrated book, a continuing photograph may also have a `picture_heading` and `heading_evidence` on the preceding-entry route. The glossary reader uses original bold spans when available and otherwise checks indentation. [Measured examples](benchmark/RESULTS.md#reading-through-a-page-turn)

## Paragraphs inside a printed panel

A printed border can identify exactly where a notice ends. Within a catalogue panel, check the dividing rules between items before assigning a price or a description to a book title. In a recurring editorial column, confirm the title and the space occupied by its changing body. A photograph, a caption and an inscription can each have a finer relationship within the same panel.

Use `printed_panel_boxes(gray)` on the full grayscale page to find candidate frames. Review a representative original and identify its displayed title. For repeated artwork, pass the two cropped images, each crop’s OCR lines with panel-relative coordinates, and the exemplar title ID and reading to `match_printed_panel`. The matcher checks the title’s position and reading, other literal lines and the image at whole-panel and quadrant scales. Recheck transferred assignments on other originals. A business name repeated in an address can otherwise appear to verify a wrong title.

Supply accepted panels in the ordinary `--regions` observation. Each scan record contains the selected `source`, `scan`, `frame`, `dimensions`, `render_sha256`, observation `method` and `regions` (an empty array is valid). Each item of `printed_panels` contains `bbox` in page coordinates, `title` as a local text region ID, `exemplar_sha256` and `function`. The edition graph retains these bounds and both render references in `pages[].printed_panels`. A paragraph qualifies when each member line retains a letter or number, every member lies inside the panel and its ownership is still open. Competing displayed titles remain alternatives. Retrieve the enclosing title through `paragraph_heading`, and inspect the panel function to distinguish advertisements, notices, listings and editorial columns. [Measured transfer to other editions](benchmark/RESULTS.md#repeated-printing-and-benchmark-transfer)

## Supplemental observations

Read the previously exported paragraph before reviewing the original. A nested title observation gives its body line IDs, title line IDs, character spans and a separate enclosing title. When the original disproves a single inferred owner, a direct review can supersede a heading on the same scan. A nested title can also supersede a heading on an earlier scan. Add `"supersedes": [earlier_scan, "section/id"]` to that observation using the exact address from the graph. The parser retains that target, its rationale and the review render checksum in `superseded_heading`. Only the sole matching inference from a section interval or printed heading can be superseded. A mixed OCR group can retain both candidates by omitting the replacement address. Other evidence remains in competition. [Tested outcomes](benchmark/RESULTS.md#reviewed-paragraph-scope-and-research-paper-replay)

Run `python -m book_layout parse edition.json --regions observed.json --output graph.json`. Each record in the JSON array supplies the selected page’s `source`, `scan`, `dimensions` and `frame`, the `render_sha256`, an observation `method` and a `regions` array. Regions carry `id`, `kind` and `bbox`. Text and captions also carry `text`. Keep the earlier literal in `optical_reading` when recording a correction. Coordinates use the selected frame. An existing region ID can be replayed with identical evidence.

Follow `captioned_by` for a printed plate number and `described_by` for the columns in a vertical description. For an estimated cell, `panel_parent` returns the composite image. [Measured examples](benchmark/RESULTS.md#tests-on-previously-unseen-pages)

A repeated sequence of numbered titles can establish the outline when section titles share a type size with prose. The graph retains the individual drawing components when a white rule interrupts an illustration. For a complex description, reopen each assigned text rectangle in the source reading order. [Cross-publication measurements](benchmark/RESULTS.md#transfer-to-a-fresh-original)

## Reading contents and folio renders

`python -m book_layout parse edition.json --renders renders.json --output graph.json` runs local Tesseract on selected original crops before the normal graph pass. Install the English and vertical Japanese Tesseract language data. A manifest is a JSON array with one record per rendered leaf. Each record contains `scan`, `source`, `frame`, `dimensions`, `render_sha256`, `file` and `role`. Use `contents` or `footer` for the role. Files are resolved relative to the manifest. The digest and selected source frame are checked before OCR. Supply preserved observations with `--regions` for a replay without OCR.

For a contents row, follow `listed_folio` to the page number and `folio_evidence` to the actual footer or its two bracketing leaves. Follow `contents_destination` to the heading. A numbered inline heading retains its `span` and the scope of the source rectangle. For an illustration, `described_by` can return multiple lines of the same numbered legend. For a spread, follow `leaf_section` independently from each side and inspect `section_evidence`. [Tests, originals and denominators](benchmark/RESULTS.md#four-benchmark-editions)

## Reading the lines of a numbered legend

Follow `described_by` from the picture to its complete source passage set. `next_legend_line` gives the order within a numbered legend, including a supported break from one printed column to the next. [Seven checked legends](benchmark/RESULTS.md#numbered-captions-across-a-column-break)

## Citing two meanings for a gap

Input text regions can carry `lexical_slots`. Each item has a half-open `span`, the exact `literal` at that span and `candidates`. Each candidate supplies a `meaning` and `citations`. A citation names `source`, `scan`, `region`, `span` and `quote`. Citations can point into the same edition or to selected reference pages supplied in `lexical_witnesses` on an input page. Supply the reference page’s `source`, `scan` and `regions`. Retain its immutable original for inspection. The parser verifies the quote against the supplied source text. The reviewer checks that each quoted passage supports a reading of this particular gap.

The line node returns the original text and a list of gap spans. `two_supported_meanings` keeps both cited options open. `unresolved` covers missing evidence, a single meaning or more than two meanings. A marker without candidates stays unresolved. The input layer differentiates a printed mark from an OCR substitution when source evidence is available. [Checked cases](benchmark/RESULTS.md#missing-words-and-supported-meanings)

## Download the two completed Fujishiro graphs

The two gzip-compressed JSON files contain every page and its source-linked nodes, alternative assignments and open relationships. They were built from the published edition inputs. The release tests reconstruct both graphs and compare their uncompressed contents byte for byte. [Kotō, 243 scans](benchmark/fujishiro-koto-graph.json.gz) · [Shintō, 258 scans](benchmark/fujishiro-shinto-graph.json.gz)

[Collection benchmark](benchmark/RESULTS.md#ten-hour-collection-replay) · [Open questions by relationship](benchmark/RESULTS.md#what-the-open-questions-count) · [Source register](RESEARCH.md#research-source-index) · [Rights and attribution](../docs/notices/third_party_data.md#whole-edition-fixtures-and-research-citations)
