# Book layout experiments and token use

## Overnight verification on December 1

At 08:00 Mountain the mechanical runs had checked all 2,075 editions and 82,048 scans. Original-page optical review covered 1,916 distinct marked subjects in 1,409 editions. Of 4,312 prepared subjects, 4,303 produced a usable original rendering. Nine remained held. All model comparisons used the same edition parser for the resulting graphs.

Three signals agreed on 30 candidate paragraph owners: a mechanical owner, a full-page Terra reading and an independent local transcription of the heading crop. An original-page audit of ten proposals confirmed five immediate headings. The other subjects were two captions, two priced advertisement items and a roster. A disjoint second draw had six body regions in ten pages. One proposal gave the complete printed title and four gave a component. Three of those four titles could be reconstructed using their ordered source rectangles.

The normal search retrieved all 14 independently checked paragraph corrections in versioned shadow graphs, including corrections from earlier in the run. Ten further assignments remain model-corroborated proposals. Production gained zero assignments during the read-only audit.

| Reader and subject-role method | Exact on 10 development pages | Exact on 10 independent pages |
| --- | ---: | ---: |
| Local Qwen3-VL 8B, whole page | 0 | Retired |
| Local Qwen3-VL 8B, whole page plus enlarged region | 9 | 6 |
| Terra, whole page | 10 | 9 |

The marked region can be a list item or a caption even when all readers agree on an article title. On the independent pages Terra called one non-body region body text. The enlarged local reader missed three of six body regions. These small samples concern the original marked items. Edition coverage uses a different denominator.

| Recorded usage through 08:00 | Completed calls | Native input plus output |
| --- | ---: | ---: |
| Local optical reader | 2,405 | 4,485,088 |
| Hosted Terra optical reader | 175 | 4,050,131 |
| Whole work window, including coordination and cached input | | 34,968,106 of 40,000,000 |

The two readers used 8,535,219 measured tokens. Two interrupted calls lack native counters. Their combined reserved ceiling is 69,872. The mechanical census and graph replays used local code without a model call per page. The scores include unsuccessful reads. The production selection and the complete finite set of benchmark questions are held fixed for their respective comparisons. [Aggregate results](results.json)

## Semantic cold start and illustrated leaves

The edition parser reprocessed 2,075 editions and 82,048 scans with selected OCR and positioned rectangles. The cold input withheld previous heading roles, section assignments and relationship registers. The retained input used the selected evidence accumulated for each edition. Both used the same parser. One edition had no measurable relationship denominator.

| Input | Median edition coverage | Editions at the lower Fujishiro coverage (90.88%) | Editions at 95% coverage |
| --- | ---: | ---: | ---: |
| OCR and rectangles | 49.50% | 349 | 242 |
| Retained evidence | 70.13% | 451 | 294 |

Coverage counts supported assignments among the questions generated for an edition. The cold and retained runs can generate different questions. A separate original-page test asked which inscription went with a marked picture in Fujishiro Kotō and Shintō.

| Reader and input on the same 14 targets | Correct printed label | Correct label and position | Correct label, position and every pictured view |
| --- | ---: | ---: | ---: |
| Local Qwen3-VL 8B, whole spread | 0 | 0 | Unasked |
| Terra, low effort, whole spread | 5 | 1 | Unasked |
| Terra, high effort, whole spread | 6 | 0 | Unasked |
| Local Qwen3-VL 8B, enlarged leaf and candidate OCR | 4 | 3 | 3 |
| Terra, medium effort, enlarged leaf and candidate OCR | 9 | 3 | 3 |

The leaf readers saw an enlarged page and nearby OCR candidates in neutral order. The comparison changes both magnification and available text. An independently marked original supplies the label position and the set of illustrated views. These 14 observations measure optical identification. Passage-and-image retrieval has a separate benchmark below. The full-corpus measures cover structure and leave optical accuracy open for individual editions. [Machine-readable results](results.json)

With the scan supplied, a search for the marked label retrieved the correct passage and all associated views on **2 of 14** cold-graph targets after supervised replay, up from **0 of 14**. One recovered label identified 2 views. Wrong linked offers stayed at zero. The retained graph stayed at 3 of 14 with eight wrong linked offers. The leaf reader saw candidate OCR from both inputs. Each accepted assignment was checked against the marked original before replay, so the gain measures correction of known cases. The machine-readable results include the two NDL scan links, original hashes, label rectangles and all pictured rectangles.

## Replaying a wrapped title

A synthetic page supplies two positioned title lines and a body paragraph. With a source observation that joins the lines, the parser returns one title containing both lines in the supplied order. With a shared-owner observation it returns two targets on one assignment. The regression checks the exact literal, its constituent regions, and rejection of an unsupported join separator. Run `python -m pytest -q tests/test_book_layout.py -k optically_checked_local_heading`.

## Repeated occurrences and original-only readers

A search can use a printed page number (`--folio`) or another printed phrase (`--near`). On 110 earlier reviewed labels, a folio identified 109 joint passage-and-picture hits in the first three, up from 81 using just the label. Off-target linked sets fell from 183 to 18. The remaining case had no registered folio. On 16 previously unsampled leaves, the folio located 10 text targets, up from six; both searches returned three of the 14 intended illustrations.

The parser checks the leaf containing the matched text. It uses the registered folio or three consecutive printed single-page footers. The middle gap between registered leaves on other spreads can locate material outside the expected type margins. A related phrase must be positioned on that leaf, or on the same frame in an undivided page graph. Each scoped hit supplies its source witness. Several labels on the same leaf can still match. On ten independently marked queries in a conference paper, the text scores were 2/10 for the bare term, 7/10 with a neighboring phrase and 8/10 with a folio. Two of three illustrated targets were returned in all three conditions.

Across 51 original research PDFs, 29 supplied 554 named outline destinations backed by the PDF's local name table. We compared the same parser with the outline withheld and supplied. The count of destinations matching a unique printed heading on the correct page rose from 319 to 381. Correct hierarchy depth rose from 208 to 323. Of 382 child headings, 84 versus 172 matched both the parent and the depth. This measures agreement with the publisher's own navigation structure. The named destination must resolve within this PDF and agree with the reported physical page. After matching the printed title, the existing decoder checks its parent. These operations use no language-model calls.

### Scaling experiment

Three readers used the same original images and transcription contract at low, medium and high reasoning effort. Each Japanese condition processed four sheets of four leaves, eight leaves per NDL edition. The English conditions processed all ten original pages of one research paper in three sheets. Each reader returned headings, folios, literal positions and the subjects belonging to each illustrated item. The table gives independent condition costs. Cached input is included once. The optical runs used 1,354,155 native input and output tokens in total. The models had no previous OCR, rectangles, retrieval results or gold labels.

| Reader | Effort | Japanese tokens | Folios | Located literals | Joint images | English tokens | Located headings | Figures and tables |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| gpt-6-luna | low | 77,083 | 1/16 | 2/16 | 0/14 | 58,600 | 2/9 | 1/3 |
| gpt-6-luna | medium | 79,628 | 0/16 | 3/16 | 1/14 | 60,343 | 4/9 | 2/3 |
| gpt-6-luna | high | 86,219 | 1/16 | 1/16 | 1/14 | 63,254 | 3/9 | 2/3 |
| gpt-6.1-terra | low | 80,483 | 1/16 | 7/16 | 4/14 | 61,003 | 9/9 | 3/3 |
| gpt-6.1-terra | medium | 81,341 | 4/16 | 8/16 | 6/14 | 61,215 | 9/9 | 3/3 |
| gpt-6.1-terra | high | 85,046 | 0/16 | 10/16 | 7/14 | 61,759 | 9/9 | 3/3 |
| gpt-6.2-sol | low | 89,197 | 7/16 | 10/16 | 7/14 | 66,157 | 9/9 | 3/3 |
| gpt-6.2-sol | medium | 99,477 | 8/16 | 12/16 | 9/14 | 67,559 | 9/9 | 3/3 |
| gpt-6.2-sol | high | 107,449 | 7/16 | 13/16 | 9/14 | 68,342 | 9/9 | 3/3 |

Japanese grading requires the literal near the independent text mark and points inside every intended view with no additional view. Two questions concern unillustrated entries. The English evaluation marks nine headings and three captions including a table. The ten English pages form one publication. The Japanese leaves were sampled from two volumes. The four-leaf contact sheets reduce input cost and can obscure small print. Each effort level is one run per sheet. These observations cannot establish a universal token-to-accuracy curve or the cost of bringing every edition to the same quality.

We also replayed cumulative spending. After each independent reading, the parser kept a literal only if its position intersected one matching OCR line and every predicted subject intersected exactly one detector box. Each effort voted once per line. A tied target set stayed open. Previously assigned captions were preserved. No answer key took part in selection. The following figures count joint text-and-image retrievals among the 14 illustrated targets when the scan was supplied.

| Reader | Through low | Through medium | Through high | Additional supported assignments after all three |
| --- | ---: | ---: | ---: | ---: |
| gpt-6-luna | 0/14 (77,083 tokens) | 0/14 (156,711 tokens) | 0/14 (242,930 tokens) | 0 |
| gpt-6.1-terra | 0/14 (80,483 tokens) | 1/14 (161,824 tokens) | 1/14 (246,870 tokens) | 13 |
| gpt-6.2-sol | 1/14 (89,197 tokens) | 1/14 (188,674 tokens) | 1/14 (296,123 tokens) | 2 |

The regular parser also rebuilt both full Japanese volumes from fresh NDLOCR-Lite observations (501 scans) and rebuilt 51 research PDFs directly from their original bytes (770 pages). On the 16 Japanese leaves, the cold graphs returned 6 marked passages and 0 joint images given the scan. The graphs carrying the existing reviewed evidence returned 12 and 3. The source score table records how many reader-proposed assignments survived exact OCR and unique detector containment in each experimental graph. A registered link needs separate correctness evidence. Of 2,075 current edition graphs, 451 meet the lower public-reference linked-relationship share of 90.88%. The other 1,624 include one edition with no relationship denominator. For the 2,074 editions with a denominator, median edition coverage is 70.13%. With the existing denominator held fixed, at least 1,111,348 further open relations would have to acquire a correct assignment for each measurable edition to reach the lower reference share. Differences in missing or spurious nodes and incorrect existing links require separate original-source tests. The cumulative table above counts retrieved answers on the experimental graph. [Machine-readable results and frozen predictions](results.json)

## Searching for a passage and its picture

The most recent comparison covers both complete NDL editions. The machine checked 501 original frames against their hashes. A reviewer inspected every newly proposed exterior caption (171) and a distinct-page sample of 48 interior inscriptions. In 121 of 219 pairs the printed literal and intended view were sufficiently clear. Eleven already had a similar bounded assignment or duplicated another reviewed pair. The remaining 110 added 105 captions and five inscription links across 77 scans. Kotō gained 48 and Shintō gained 62. Each assignment retains both native pixel boxes and the RGB digest of each crop.

| Whole-edition search, first three results | Previous joint hits | Current joint hits | Previous / current off-target linked sets |
| --- | ---: | ---: | ---: |
| Earlier 16 illustrated questions | 11 | 11 | 8 / 11 |
| Second 16 illustrated questions | 0 | 2 | 27 / 30 |
| New 21 illustrated questions on previously unsampled scans | 6 | 7 | 36 / 39 |

The new panel also includes three entries with no illustration on the marked leaf. With the scan supplied, all three returned the marked text without a picture. Searching the entire edition did this for two. The third returned a pictured occurrence elsewhere. Off-target sets count offered sets across the top three, including other occurrences of common printed labels. They can outnumber the questions.

On the 110 accepted additions, using the literal and scan recovered both marked points for one pair before the change and all 110 afterward. With the scan withheld, the joint score rose from 1/110 to 81/110. Off-target linked sets also rose from 43 to 183 across these questions, as repeated labels acquired links on more pages. This measures the effect of applying reviewed corrections. The independently drawn questions above measure transfer. Following a matching inscription through its own entry to its heading accounted for one of the two new joint hits on the second panel. These tests measure positional retrieval. Whole-crop completeness and object identity across editions require separate evidence. [Per-question ranks, revisions and frozen coordinates](results.json)

The signed-entry lookup also ran over 2,075 retained edition graphs. Only one supplied the complete qualifying chain. It returned 95 pictured examples under 79 headings on 67 scans. Other editions need their own inscription and entry evidence for this rule to help.

Both development windows had a 30 million token ceiling. The earlier window recorded 15,927,224 native input and output tokens at verification and added seven reviewed pairs. This window's ledger recorded 8,990,113 through the corpus compatibility check. The deterministic passes over image pixels and saved rectangles made zero generative calls. Optical review and development are included in the window meter. Whole-edition joint recovery on the repaired sets increased by seven questions in the earlier window and 80 here. The sets differ in size and selection.

### Earlier releases

Two evaluations distinguish repairs to known pages from transfer to new pages. Each query was marked on the National Diet Library scan before checking the predictions. A hit must be among the first three results. An exact image covers the intended point or shared points and excludes the marked neighbor. A joint hit also contains the intended text on the same result.

| Original-page questions | Passage, scan given | Picture, scan given | Passage, whole edition | Picture, whole edition | Joint, whole edition |
| --- | ---: | ---: | ---: | ---: | ---: |
| Earlier questions, before review | 15/20 | 4/16 | 11/20 | 4/16 | Unmeasured |
| Earlier questions, after seven source inspections | 17/20 | 11/16 | 14/20 | 11/16 | 11/16 |
| Fresh questions, no item corrections | 14/16 | 3/16 | 11/16 | 1/16 | 0/16 |

On the fresh whole-edition questions, the correct picture appeared among the entry examples on eight queries. A shared entry identifies where to look. It can contain several smith signatures. One geometric suggestion also reached its marked picture. Geometric suggestions and entry examples receive separate scores. The frozen rows include wrong offers and ranks. [Questions and results](results.json)

On Kotō scan 152, 正廣 has three directed, typed relations leading to the same registered drawing at native coordinates [1431, 790, 1689, 2140]. The brief response counts one image node. A shared caption pointing to two distinct nodes counts both.

A native vision reviewer read the original leaves before inspecting the graph predictions. The text check allows 1.2% of each frame dimension around a box for glyph placement. The illustration check tests two marked points. It does not certify every edge of a crop. These are within-scan questions and the sample is small.

In the earlier release, for the 15 questions that recovered the intended passage, the top-three brief responses used 6,537 tokens in total with the o200k_base tokenizer. Full responses including relationships used 13,269. The complete corresponding graph pages used 297,268. Their OCR lines alone used 6,273. The short search response supplies source addresses and image-link status at a cost similar to reading those short OCR pages. No generative inference is required to search a saved graph.

```sh
python -m book_layout find book_layout/benchmark/fujishiro-koto-graph.json.gz 正廣 正広 --scan 152 --images --limit 3
python -m book_layout.benchmark.figure_pairs --edition-lookup
```

Both the questions and answers are in `results.json` under `source_retrieval_and_images`. The source scans are the NDL-designated public-domain Kotō and Shintō editions. [Kotō](https://ndlsearch.ndl.go.jp/books/R100000039-I1116200) · [Shintō](https://ndlsearch.ndl.go.jp/books/R100000039-I1116191)

## Repeated printing and benchmark transfer

On 82,048 scans across 2,075 editions, matching repeated printed panels resolved **53,115 paragraph owners across 563 editions**. Every previous assignment and all 7,595,247 question identities survived a graph comparison. All gains came from one periodical family. The four benchmark graphs reproduced byte for byte. The paragraph coverage gap between them and the remaining editions fell from 44.03 to 42.17 percentage points.

| Edition group | Editions | Before | After | Open paragraph owners |
| --- | ---: | ---: | ---: | ---: |
| Fujishiro Kotō | 1 | 96.51% | 96.51% | 210 |
| Fujishiro Shintō | 1 | 97.12% | 97.12% | 193 |
| Four benchmarks | 4 | 99.35% | 99.35% | 502 |
| Other editions | 2,071 | 55.32% | 57.18% | 1,222,347 |
| Recurring periodical | 715 | 34.28% | 39.03% | 681,161 |
| Other editions outside the periodical | 1,356 | 68.85% | 68.85% | 541,186 |

New paragraph assignments by enclosing printed function were advertisement (46,167), catalogue listing (3,828), notice (2,744), editorial column (376).

Coverage counts paragraphs with a recorded enclosing title. The rates weight each paragraph equally. Among the 2,070 other editions with paragraphs, the median edition reached 21.02% and 389 editions reached 95%. Local caption, paragraph and inscription roles inside a panel can still be open. This pass added zero image relationships.

On the first 72 originals checked, 69 titles matched the displayed heading. Three copies repeated a shop name in the address. Excluding that design removed 928 proposals. Checks on a different 60 issues identified the correct printed title and enclosing panel in all 60. Separate checks confirmed 24/24 transfers between groups, 48/48 editorial passages and 36/36 catalogue listings. These checks assess the sampled cases. On another 24 originals, boxes over maps and symbols exposed unreadable OCR. The parser left all 206 such paragraph questions open. Corpus-wide accuracy remains unmeasured. Across 36 original pages, a separately tested document detector supplied one uniquely enclosed block with a title and that title was wrong.

One parser reads the existing rectangles and both OCR readings. It reviews a displayed title once, then compares repeated printed artwork, local title coordinates and other literal lines across issues. Subdividing rules bound individual catalogue listings. The original-page checks used native review. Mechanical propagation made no generative-model calls. [Panel matching and graph fields](../README.md#paragraphs-inside-a-printed-panel)

## Indexed sections and source membership

The same 1,323,070 open paragraph questions were checked again across 2,075 editions and 82,048 scans. Source-bound contents intervals and single-article files supplied 47,106 additional enclosing headings in 78 editions. The replay also linked 7,719 pictures to an enclosing section. Every earlier assignment and question identity survived. The collection now contains 5,900,844 linked and 1,694,403 open questions, including 1,275,964 open paragraph owners. An interior paragraph can have both a known chapter and a finer, unidentified subtitle.

For each contents interval the parser checks the opening, the next opening and every intervening original. For a single article file the catalogue title also appeared in the retained opening text and its interval had no competing indexed article. The two public Fujishiro volumes gained 10 and 24 catalogue openings respectively. Their previous local assignments already covered the applicable interiors. All 39,684 Kotō and 34,741 Shintō relationship answers reproduced.

At the preceding measurement, 4,008,303 of 5,846,019 linked records identified which paragraph contained a line. All 4,008,303 targets listed the exact source region ID. Of these links, 3,955,137 came from groups assembled by the parser and 53,166 from registered paragraphs. In 2,675,024 cases a line pointed to a paragraph containing only that region. Across all linked lines, 14,778 assignments had several shared paragraph targets. Count each edition, scan, subject node and relationship type once. Several adjoining OCR lines can each have an address while the boundary of the complete printed paragraph still needs review.

The preceding heading in saved reading order reached 594,454 open paragraphs and matched only 10 of 33 independently named titles in a difficult periodical sample. Two already linked paragraphs in the same geometrical text block yielded 7 exact titles out of 12. Numbering eight text blocks on one source image reduced optical calls. The free-title reader reproduced 2 of 12 named targets it answered. A reader choosing from labelled printed candidates reproduced 0 of 5. Only 2 of those 5 targets had their full known title among the choices. Those trials supplied no selected ownership links. Their sample concerns multi-title issues. [Counts and metering](results.json)

A check against the original print found that two of the five labelled choices pointed to the correct physical heading. A corporate prefix and a serial installment marker accounted for the differences from the blind title text. The other three choices crossed into a different item. A separate association model trained on 18,036 body groups and 293,307 candidate pairs from other issues. It proposed 717,495 owners and reproduced 10 of 33 independently named titles. Even its highest tested score threshold reproduced only 7 of 14. The release keeps those candidates out of the selected assignments.

## Article boundaries and paragraph retrieval

The selected parser linked 15 previously open paragraphs to their printed headings in 15 editions. A comparison of every graph across 2,075 editions and 82,048 scans found 2,059 byte-identical editions. On an additional benchmark page, six left-column paragraphs had incorrectly inherited a label belonging to the illustration on the right. The default edition command reproduced six corrected targets and all 15 newly linked targets. A seventh OCR group included text from both columns. Its two alternatives remain open. The previous heading and evidence remain available for each correction. All other relationships matched. Across the collection, 5,846,019 relationships are linked and 1,749,228 are open. Paragraph owners account for 1,608,420 linked and 1,323,070 open records, or 54.87% assigned.

A trial used the direction and spacing of ordinary text columns and nearby titles to propose 21,457 assignments in 703 editions. Checks against printed dividers, adjacent headline fragments and short displays retained 8,397 proposals for consideration. A blinded review of 12 retained proposals found nine exact immediate owners. Two of six inspected vetoes also had the right owner. The rule remains experimental.

One periodical family supplied 623,147 open paragraph records on multi-title pages. The rule proposed a link for 21,401. A separate random sample of 24 proposed links from 24 issues found 12 exact owners, four incomplete titles, six wrong items, one broader heading and one unresolved case. The 95% Wilson interval for confirmed exact ownership was 31%–69%. Of 12 sampled abstentions, ten had a visible owner, one marked a printed divider and one remained unresolved. This sample stayed outside the selected corrections.

| Within-edition passage lookup | Correct at rank 1 | Correct in first 3 | Context tokens per top-three hit |
| --- | ---: | ---: | ---: |
| Local OCR context | 0/57 | 1/57 | 11,876 |
| Prior graph | 28/57 | 28/57 | 407 |
| All proposed links | 28/57 | 31/57 | 369 |
| Selected graph | 29/57 | 36/57 | 300 |

Each method had the same 57 title queries, scan and source-region identifiers and allowance of 192 SentencePiece tokens per candidate, up to three candidates. The passage and its heading were known for these lookup tasks. The 28 earlier controls still passed. The remaining 29 queries came from the page review, including cases used to correct the selected graph. These scores measure the ability to retrieve an identified passage. The separate probability sample measures transfer. In two unchanged location controls, the graph recovered 7/7 previous-leaf picture owners and 19/19 neighboring diagram links. The local geometry baselines recovered 6/7 and 12/19 respectively.

The fixed-span audit found whole multi-column titles split into fragments, a directory heading assigned in place of a listed institution, and an inscription inside a photograph mistaken for a story heading. Finding a textual or visual match on the page leaves its role and scope to be checked against the print.

## Reviewed paragraph scope and research paper replay

The same edition engine produced graphs for all 2,075 editions and 82,048 available scans. Compared with the preceding selection, 2,066 graphs matched byte for byte and 9 changed on reviewed originals. Two open paragraph questions gained a direct owner and 16 existing assignments moved to a more specific printed prompt. These 18 records represent 17 printed answers. The graph retains the earlier target and its evidence for ten explicitly superseded inferences. All other existing relationships matched. The replay also added 16 links to parent headings and 6 links to enclosing headings.

| Selected relationships | Count |
| --- | ---: |
| Linked | 5,846,005 |
| Open | 1,749,242 |
| Open paragraph to heading | 1,323,084 |
| Open line to paragraph | 243,419 |
| Open picture to section | 174,827 |

A test on the first five positive periodical pages found two false owners when a distance rule skipped a nearby printed prompt. Checking the first intervening column identified six correct prompt–answer pairs on three further issues. The revised test abstained on a category listing and a book advertisement. An earlier quiz had a list of answers that the short-answer rule missed. This tests one periodical convention. On six separately annotated research papers, neighboring paragraph owners agreed on the right answer in 130 of 179 masked cases. Their agreement alone did not qualify an owner.

The research archive contains 50 original PDFs and graphs covering 741 pages. All 44 earlier research graphs reproduced their recorded checksums. The release check also replays all 50 originals and compares their graph checksums. Three publisher XML files supplied an independent check with PDF bookmarks withheld. The parser recovered 54 of 56 section titles at the correct depth and parent and 156 of 230 complete paragraphs with their exact text and immediate owner. Numbered-reference isolation and the Czech logical-segment scores are research comparisons. [Research methods and sources](../RESEARCH.md#what-a-paragraph-belongs-to)

## Local item titles inside an enclosing heading

The parser can preserve two levels of ownership on a checked original. An events guide can contain several societies. Each society can have a venue or meeting paragraph. The graph links the paragraph to the named society, the society heading to the guide, and the paragraph to its previously supported enclosing heading. When a name continues across printed columns or shares a line with a telephone number, its source-text spans identify the exact characters.

Of ten previously sampled paragraphs assigned only to a broader heading, eight now have a visually checked local title. Two remain partial. One passage is a dialogue turn and the other has competing display titles. Eight earlier controls and twelve further held editions also reproduced the printed item and its enclosing title. These are 28 observed assignments, checked through the default edition command. The twelve held editions include repeated publication formats. This is an item-level check; identifying a named exhibition or room within an item requires its own evidence.

The full replay covered 82,048 scans in 2,075 editions. It changed 28 existing paragraph targets and added 28 heading-parent links and 28 links recording the enclosing heading. The other 2,047 edition graphs matched their previous hashes. 5,845,981 relationships are linked and 1,749,244 remain open (76.97% mechanical coverage). All existing source lines retained their identities. Exact corpus-wide semantic accuracy remains unmeasured. The new local titles were selected after inspecting originals; unreviewed mechanical proposals retain their prior assignments.

## Printed heading depth and ordered transcript blocks

The same parser reopened 2,075 editions and 82,048 available scans in 649 seconds of wall time for the frozen mechanical replay. The parser made zero model calls in that replay. All 4,251,722 prior source lines retained their identities, text, coordinates and existing offsets. Exact transcript checks supplied 217,333 additional offsets across 1,240 editions. For a repeated word, the saved OCR order identifies the occurrence, and slicing the selected transcript verifies the literal. The graph also exposes 184,725 groups of ordered lines on 47,389 scans. Blank lines in the retained OCR mark their boundaries. Their source and ordinal ranges remain available for inspection.

In 72 cases, an inferred contents heading and a registered opening had identical positioned text offsets and a unique registered parent. The parser now uses the witnessed parent and rank and retains the forecast level. Of 94 previously measured rank conflicts, 22 remain. A separate benchmark of 500 annotated papers retained the previous scores on 500 papers.

A leading vertical display and the start of its body can share a verified text block. Additional paragraphs inherit that heading when all of their lines lie in its printed band in the same block. This supplied 3,803 new paragraph owners. Another 34 previously linked paragraphs changed from an edition index’s sole article to a local display heading. Those replacements are counted separately from newly answered questions. On 24 newly sampled original pages the adjudications were 14 exact, 10 partial, 0 wrong and 0 unverified. One reviewer checked one newly linked paragraph per sampled edition with an available aligned frame. Of those pages, 10 supported a broader heading while a nearer subheading or named entry remained unresolved. Examples include a society inside an events guide and a named book inside an advertisement. The draw covers 129 eligible editions with available review frames. Separately, among 68 previously graded relationships, 9 exact, 19 partial, 24 wrong and 13 unverified assignments retained their targets. Another 3 changed or were withdrawn. These checks measure the sampled cases. A separate check of printed list markers nominated 257 narrower openings in 72 editions. On 12 further original pages, nine marked the start of the relevant item and three failed. Two circles were digits and one paragraph opened a new sibling. Marker position alone remains a review proposal.

The graph has 5,845,925 linked and 1,749,244 open relationships (76.97% coverage). Across questions present in both runs, 501 editions had more closures than reopenings, 0 had fewer, and 1,574 were even. 291 editions reached 95% mechanical coverage. Original checks still leave corpus-wide relationship accuracy unresolved. Evidence for newly added offsets, blocks, paragraph owners or heading ranks changed in 1,294 editions. The other 781 editions retained their prior evidence on those measures. Both public Fujishiro graphs replayed with their existing assignments. Their source packets lack the independently ordered transcript used by the new offset rule.

The local reviewer finished the 1,411 outstanding draws. Across both windows, 4,148 available draws were processed in 2,074 editions, with 697 unique literal matches in positioned source lines. A literal match establishes wording and location. The prior release-verification checkpoint used 103,388,677 metered tokens, including cached native input. Ten further native requests consumed 891,128 tokens before the next authorization. The complete previous window used 104,279,805 metered tokens. Through the prepublication measurement this repeat used 16,340,151 native and 1,601,369 metered local tokens, plus up to 0 for failed local calls. That is 5.76 times fewer tokens for a full-corpus replay and verification at this checkpoint. Up to the former release-verification checkpoint, 635 native requests carried 99,108,480 cached input tokens. Cached input already belongs to the input total. The median request used 162,801 tokens. This repeat used saved graphs and prior reviews, batched mechanical checks, and a local worker for outstanding frames. The number of new optical calls differs between windows. For semantic yield, the earlier run closed 28,120 more existing questions than it reopened. This run closed 3,803 more; 217,333 newly verified source offsets are a separate result. [Machine-readable measurements](results.json)

## Earlier measurements

The frozen collection covers 2,075 editions and 82,048 scans. It contains 5,621,737 linked and 2,738,562 open questions. The four-edition reader tests and the earlier whole-book optical checks measure different outcomes. [Reader results](#four-benchmark-editions) · [Collection replay](#ten-hour-collection-replay) · [Open questions by type](#what-the-open-questions-count)

### Reading order, margins and reviewed local headings

On the same 2,075 editions and 82,048 available scans, 13 original-page corrections bring the graph to 5,819,621 linked relationships and 1,777,698 open. Of the original paragraph-owner questions, 4,482 acquired an owner. Of the open questions in the new graph, 1,343,902 concern paragraph ownership. Counts measure answers recorded in the graph. Full-corpus correctness still requires independent measurement.

The two downloadable Fujishiro graphs now carry fitted reading positions on 15,424 Kotō lines and 15,060 Shintō lines. Kotō has 2,632 lines outside its fitted margins and Shintō has 2,701. All retain their coordinates. Every relationship in both graphs matched the preceding release. Source reading positions are available only when the input recorded them.

A test of printed dividers on 36 newspaper pages detected a rule between eight of 12 wrong title assignments and five of 13 correct ones. On the same pages a local vision reviewer accepted 11 of the 13 supported links, five wrong links and all six ambiguous local titles. The model never returned the offered ‘unclear’ answer. Neither test supplied an automatic ownership rule.

## Heading rank, text function and direct scope on held originals

The frozen parser read 2,075 editions and 82,048 available scans. It preserved the identities, literal text, existing offsets and existing boxes of 4,251,722 source lines. Independent OCR located 310 previously unpositioned transcript lines in 33 editions. One candidate had incompatible positions. The scan inventory still lists 88 missing scans.

The resulting graph records 5,842,050 linked and 1,753,047 open relationships (76.92% linked). 292 editions reached 95% mechanical coverage. On questions present in both runs, 111 editions had more closures than reopenings, 12 had fewer and 1,952 had an equal count. These counts exclude changes of target and new or removed questions. Of the paragraph questions, 819,939 point immediately to an H1 target, 175,236 to H2, 11,618 to H3, 569,953 to an unranked local owner and 1,326,889 remain open. Following the parent chain retrieves the enclosing divisions. A link to an enclosing chapter alone can miss a local article or entry. An enclosing interval was the sole basis for 1,037,072 links. A printed heading and paragraph region supplied the basis for 381,827. A separate comparison paired 276 registered and inferred titles on the same scan. Depth disagreed in 94 pairs across five editions. In 72, identical text offsets on a positioned original and a registered parent support H2. The contents title and folio establish the destination. The frozen graph still exposes the competing rank. The other 22 disagreeing pairs lack this positional confirmation.

The parser recovered 201 titles from touching single-character boxes across 41 editions. In one inspected vertical layout, a page with 1,437 source regions went from 1,338 proposed sections to 28. Some remaining numerals and date fragments still received heading ranks. On 17 original leaves from 12 other editions, 13 of 24 sampled runs contained the whole core label, 10 contained part of a longer heading or table label, and one was a weekday in a date. These categories measure the printed words and extent. They do not verify the absolute rank. A second original check withdrew 9 of 12 earlier deep ranks. The other three were a list sentence, a lot title and a form field. A lot title can govern its own description while its absolute book level remains unknown.

One reviewer checked 68 randomly selected linked questions, sampled separately within five relationships on the earlier graph. The full direct relationship was correct in 9 cases, partial in 19, wrong in 27 and unverified in 13. A partial includes a true enclosing chapter with a missing immediate heading or a figure box containing neighboring material. Some distant scopes need review of the intervening leaves. Counts by relation below apply to that frozen sample. They do not estimate overall corpus accuracy without weighting and further review.

| Sampled relation | Exact | Partial | Wrong | Unverified |
| --- | ---: | ---: | ---: | ---: |
| heading_parent | 2 | 1 | 8 | 1 |
| paragraph_heading | 3 | 5 | 10 | 6 |
| line_paragraph | 4 | 8 | 0 | 0 |
| picture_section | 0 | 0 | 6 | 6 |
| caption_picture | 0 | 5 | 3 | 0 |

The two public Fujishiro graphs each have six registered top-level intervals. Smith entries retain their local dictionary heading. In the separate 500-paper hierarchy benchmark, exact rank and parent were recovered for 2,540/3,958 H1 headings, 1,489/3,012 H2 headings and 220/471 deeper headings. A four-opening contents trial recovered the right physical destination four times. Only two matches covered the whole printed title. The other two were the last line of a longer title.

At the release measurement, native accounting recorded 97,351,484 tokens including cached inputs. Local optical review recorded 3,075,178 input tokens, 99,215 output tokens and 4,192 in failed-request upper bounds, including controls. Each mechanical replay used stored observations without a model call. The aggregate machine record provides coverage, receipts counted and the method limits. [Machine-readable findings](results.json)

The optical reviewer processed 2,737 of 4,148 available draws. The combined token allowance stopped further review. Independent comparison located 474 unique literal matches across 474 editions. A matching inscription or line confirms its wording and location. The relationship to its heading or illustration is a separate question.

## Heading levels, folios and newspaper ownership

A mechanical replay of 2,075 editions and 82,048 selected scans matched 1,149 local PDF destinations to printed titles in 32 editions. These included 310 H1, 591 H2, 242 H3 and six H4 headings. The graph also gained 2,309 links to observed folios. On the 500 externally annotated papers, 2,540/3,958 H1, 1,489/3,012 H2 and 220/471 deeper titles had both the exact rank and the correct parent. Relative to the preceding numbered-heading pass, the H2 and deeper counts rose by 48 and 17 respectively.

In the collection comparison, 4,469 paragraph-owner questions and 316 picture-section questions moved from open to linked. The new graph contains 5,819,608 linked and 1,777,711 open relationships. The original denominator was 7,595,022. New folio records and changes to paragraph segmentation change the graph denominator. Treat these figures as parser coverage. For example, 387 earlier body lines became headings, and 124 previously linked picture scopes reopened. The export comparison detected neither new formatting in the measured fields nor changed relationships in 1,397 editions. Independent accuracy for the whole collection is still unmeasured.

A separate test proposed one new local headline for a paragraph in each of 36 previously unseen newspaper issues. Inspection of the original found 13 clear owners, 12 wrong targets, five shared enclosures without a reliable local title, and six ambiguous headings. Two common failures were crossing a printed rule into a neighboring advertisement and treating a series banner as the immediate title. Thirteen confirmed assignments replayed through the source-bound observation interface. The automatic proximity rule stayed out of the parser.

The preceding paragraph comparison recorded two removed cross-page continuation candidates. Checking both ends of each against the four original pages showed that each crossed between unrelated material. The historical count remains two. [Heading fields and scope](../README.md#heading-depth-function-and-scope) · [CompHRDoc evaluation](comphrdoc.py)

## Paragraphs and article boundaries

The same 2,075 editions and 82,048 scans supplied 2,738,562 open relationships before this comparison. The replay maps every earlier question through its original region IDs.

| Disposition of a previously open question | Count |
|---|---:|
| Acquired a single supported owner | 328,431 |
| Joined another OCR column in a paragraph whose heading remains open | 628,102 |
| Remains a separate open question | 1,782,029 |

Of the newly supported paragraph owners, 167,431 point to a local printed display and 152,837 to an enclosing indexed article. The current graphs contain 1,782,029 open relationships. Across previously linked questions, 2 lost a link and 0 changed owner outside line regrouping. The run retained the input OCR and used local calculations for each page.

A size-and-order trial proposed 1,014,406 assignments. Original newspaper pages showed it could attach a neighboring story or a byline. With the retained rule, 43 of 43 answered paragraphs pointed to a valid printed title on the marked areas of six development and review pages. Three additional editions contributed six more answered paragraphs, all six correct. Across both sets, the parser answered for 188 of 1,298 marked body lines. The remaining 1,110 illustrate the coverage cost of keeping uncertain owners open. All 792 adjacent-column joins with both endpoints in marked body areas stayed within the same article. This measures article membership. Paragraph punctuation and OCR transcription require their own checks.

The source index supplied 2,769 page intervals. Nine lacked a title and three named records overlapped those unnamed intervals. The selected 2,757 ranges cover 198 editions. Index ownership requires an exclusive interior leaf from the same original. A section can contain several individually headed contributions. Three original opening and continuation pairs were inspected for the broader scope.

Native development usage through preparation of this report was 19,967,981 tokens. This includes the work session and visual checks. Mechanical parsing used zero per-page model calls.

## One parser for individual editions and the collection

The earlier collection run produced 2,075 graphs from 82,047 of 82,136 declared scans. Of the supplied scans, 81,130 had selected text and 78,103 had positioned text. Thirty-seven editions had no positioned text. One edition had no selected text. The 89 outstanding scans have no graph page in this run.

Each compressed file was reopened and checked against its checksum. Each link's subject and each bound target resolved to a node on the named scan. Across 31 relationship types, 5,568,364 links have a single supported target set and 2,508,057 questions remain open. Of the open questions, 1,160 have competing assignments. Paragraph-to-heading ownership accounts for 2,251,348 open questions. A single supported target can still be a chapter when the more useful local heading was missed.

A second run on the same collection reused all 2,075 files and reproduced the identical index. Individual and batch exports matched on the two Fujishiro books, the English reference and an eight-scan source. The full graphs for the three benchmarks also matched their saved pre-consolidation graphs. Earlier visual checks covered 13 originals. The mechanical replay added zero model calls. [Relationship counts by type](results.json)

## Working picture and passage links

The 17,032 Shintō input regions comprise 15,065 positioned OCR lines, 1,966 image proposals and one unpositioned line. The older register's 37 counts saved picture–passage pairs on seven of 258 scans. Those 37 pairs cover 28 distinct picture records. Keeping the denominator at 1,210 picture records gives a usable comparison. The new pass reaches 950 records with at least one source-backed text relationship. The remaining 260 still lack one. Of the 950, 808 have paragraphs linked through the same entry and 492 have positioned OCR inside a matched picture. These groups overlap. A character inside a photograph establishes its position. A registered description, caption or inscription has its own relationship type.

| Edition | Scans | Picture records | Pictures with a saved passage edge before | Pictures with a text relationship now | Remaining |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fujishiro Kotō | 243 | 1,620 | 1,533 | 1,550 | 70 |
| Fujishiro Shintō | 258 | 1,210 | 28 | 950 | 260 |
| English reference work | 376 | 1,083 | 215 | 667 | 416 |

The denominator includes registered pictures, panels and retained source windows. Several may represent one object. The wider text relationship includes explicit picture text, shared entry text, OCR enclosed by corroborated rectangles, and a parent figure's caption or description. It excludes broad chapter membership. Each graph keeps these relations separate. In the English work 343 panels have text through a parent figure. Counts measure addressable relationships. Accuracy over all 877 scans has not been estimated.

**Check on the vertical reading rule.** With 817 stored Shintō heading assignments hidden, a rule reading only within one leaf recovered 570. Allowing the last entry on the right leaf to continue on the left recovered all 817 against the stored register. The register and the rule both use the printed layout, so this is an agreement test. On scan 63 the printed spread shows six subjects. Two follow the right-hand heading and three follow a left-hand heading. The far-right subject precedes the local headings. The first forecast left that picture open. In a targeted rereading, the pictured signature 平安駒井法橋慶任 matches the printed example under 慶任駒井 on scan 62. The running head on scan 63 repeats 慶任. The replay now assigns all six pictures to their entries, including the cross-page assignment. This correction adds specificity to a picture that already carried an OCR fragment, so the overall count stays at 950. On scan 95 eight visible subjects span the gutter; only the two at far left follow the new heading. Digit counts, rectangles and physical subjects are three different units.

**Check on contents and definitions.** The Kotō and Shintō index leaves use short vertical labels, leaders and digits. Comparing each volume's marginal folios gives 73 of 84 paired Kotō listings and 22 of 64 Shintō listings a target leaf. A matching entry heading is a further test. In the English work, a contents entry on scan 10 gives printed page 55, and scan 77 has the matching heading, six captions and five distinct definition headwords. On scan 366 two glossary columns use hanging indents. Four originals in each edition were inspected against the frozen parse. A thirteenth original, the preceding Shintō spread, settled the leading photograph on scan 63. These observations apply to those originals.

**Cost.** The relationship pass uses selected OCR, scan order, coordinates and stored references in local Python. Replaying either published volume makes zero model requests. The reported native-token ledger covers research and implementation and records a dated cutoff. Thirteen distinct original frames received a visual check, including the follow-up. No population-wide transcription or crop accuracy follows from that sample.

## Source re-examination and independent tests

| Test unit | Previous result | New result | What changed |
| --- | ---: | ---: | --- |
| Complete normalized claim on 132 original prints, 101 families | 678/2,468 | 1,041/2,468 | 363 gains, zero losses. Correct opening lines rose from 1,142 to 1,545. Tagged dependencies recovered rose from 847 to 1,183. Unmatched dependencies stayed at 62. |
| Same test after excluding both publications in the calibration family | 668/2,430 | 1,014/2,430 | 346 gains across 18 other families, zero losses. These 130 prints were available during development. |
| Complete claim on 24 prospectively selected prints, 998 pages | 138/477 | 165/477 | 27 gains, zero losses. All gains came from one new family. Correct openings rose from 197 to 225 and tagged dependencies from 127 to 151. Unmatched dependencies stayed at 31. |
| Named section openings in the opposite Fujishiro register | Geometry clustering missed all five rare sections each way | 6/6 each way | Text plus learned sequence matched the register on 252/252 Shintō and 234/234 Kotō scans. Five registered scans per volume belong to rare classes. Six Shintō and nine Kotō scans have no registered name. |
| Directed original check of end matter, one question per physical leaf | The spread registers give one name on each of four mixed spreads | 8/8 sides on those spreads | Across the wider inspected range the leaf model got 13/16 Kotō and 9/12 Shintō right. It abstained on two regular catalogue leaves and one endpaper/binding leaf in each volume. Other source pictures and passage sets retain their previous verification status. |
| Complete paragraph in correct section, 500 CompHRDoc papers | 696/48,969 | 4,168/48,969 with PDFMiner | 3,606 gains, 134 losses. Ordinary spacing gave 2,640 with 203 losses. Width, indentation and line spacing gave 2,898 with 59 losses. The narrower indent rule gave 1,173 with two losses. All remain experimental. |
| Same-page paragraph objects directly under a section, 1,000 disjoint CompHRDoc papers | 1,230/88,059 | 8,965/88,059 with PDFMiner | 8,018 gains, 283 losses. Width and indentation gave 5,825 with 174 losses. The narrower indent rule gave 2,173 with five losses. This official training split was used solely for evaluation here. Its object-level denominator differs from the 500-paper line-hierarchy test. |
| Full paragraph and owner on six separately sourced conference papers | 3/439 | 142/439 with PDFMiner | 141 gains, two losses. The narrow indent rule gave 14/439, 11 gains and zero losses. |

**Why progress stalled.** On the 500 papers, 48,951/48,969 paragraphs could be matched line by line to the supplied text and coordinates. Only 6,951 had the right section on every line. The production parser proposed 39,593 headings for 7,441 reference headings. As a diagnostic we kept explicit headings and restricted style-only candidates to short title-like lines. This reduced proposals to 4,702 and improved correct paragraph owners to 15,237. It also lost real heading openings, reducing title-and-page matches from 2,455 to 2,368. With the same indentation rule, complete paragraphs rose from 2,898 to 7,416. On this material, asking vision to read a line again would often supply information the parser already had. A new heading changes ownership all the way to the next boundary. [CompHRDoc data](https://github.com/microsoft/CompHRDoc) · [Per-work comparisons](results.json)

**What the contrary originals show.** In one bibliography the grouping rule combined distinct numbered references. In another, the printed reference continues across two lines that the annotations split. The two recorded losses for the narrow indent rule on the 500-paper split are in one printed keyword list at the top of page 1. We retained both scored losses. On another article the available PDF version moved two matching lines to page 19. The third line could not be registered. That item remains unresolved. [Separate references, page 5](https://arxiv.org/pdf/1412.7419#page=5) · [Continuing reference, page 7](https://arxiv.org/pdf/1412.7854#page=7) · [Keyword list, page 1](https://arxiv.org/pdf/1801.05965#page=1) · [Version-dependent example](https://arxiv.org/pdf/1501.04826v3#page=19)

**Transfer to an original Fischer edition.** On the Basel 1497 print, we removed the OCR paragraph memberships, replaced OCR line IDs with hashes of text and geometry, shuffled the input into hash order, and then scored against 2,558 nonempty archive OCR paragraphs. All their lines were addressable. The baseline recovered 846 complete groups. The width and indent rule recovered 1,170, gaining 440 and losing 116. The pinned PDFMiner grouping recovered 660, gaining 262 and losing 448. The normal DjVuXML input path also preserves supplied paragraph blocks. With those blocks available it retained 2,406/2,558 whole groups. The archive groups supply a machine comparison. These figures measure agreement in line membership and order. They provide no human passage ownership or replication of Fischer's reported accuracy. [Original digitization and OCR assets](https://archive.org/details/stultiferanauisn00bran)

**What entered the parser.** When a printed claim heading is missing, the normal parse now tests a consecutive numbered run beginning at 1. At least two of the next four openings must explicitly refer backwards to earlier claims. A later referencing line beyond a gap invalidates that run. Two looser variants recovered more claim text but introduced new dependencies unsupported by the markup or the corresponding original claim. The selected rule added zero unmatched dependencies in either test. It triggered on zero of 2,075 library trees, zero of 500 academic papers and zero of 101 repository PDF fixtures. These sets overlap other benchmarks and are controls for false activation. The 24 new prints were drawn from 4,043 eligible linked titles, eight each from US grants, US applications and WIPO publications. Twenty-three families were new to the inventory. [Calibration original, scans 16–17](https://patents.google.com/patent/US20060155703A1/en) · [Prospective positive original](https://patents.google.com/patent/US20110106823A1/en)

**What remained intact.** Geometry and reading-order checks use the existing rectangles and OCR. Training opposite-volume page labels and testing all target scans each require only local arithmetic. The grouping benchmark calls the actual upstream PDFMiner method on horizontal lines without block IDs, in buckets defined by the existing section and entry predictions. All six experimental grouping methods reproduced their forecasts on all 500 test documents. A Fujishiro prior applied to the third English-language reference abstained on all 376 scans. Both priors also abstained throughout six unrelated English papers. These passes made zero model API calls. Prior OCR, earlier reviews and the agent work recorded in the ledger consumed resources. No matched end-to-end vision-token savings were measured. Zero of three benchmark books has complete independently verified picture and passage ownership. [Scope of the measurements](../RESEARCH.md#evidence-and-limits)

## Shinto scan 63

On this Fujishiro Shintō spread the frozen forecast contains six picture rectangles. F2 is the middle view on the left leaf. Coordinates below run from 0 to 10,000 on each axis, starting at the top left of the full 3,616 × 2,795 pixel original.

| F2 rectangle | Left | Top | Right | Bottom |
| --- | ---: | ---: | ---: | ---: |
| Selected forecast | 2,469 | 2,803 | 2,729 | 7,426 |
| Wider candidate from the printed outline | 2,320 | 2,780 | 2,812 | 7,426 |

Both readers saw the same 2,000 × 1,546 rendering. Sol marked 10 candidate views and questioned whether the narrow strips between broader impressions were separate views. Terra marked 7 and left the boundaries of some central views and inscriptions uncertain. Both marked their inventories incomplete. Neither supplied a complete subject extent. The replay kept the selected rectangle and earned zero fresh-page credit. The status of the wider candidate is **unverified**. The machine-readable record includes the original image hash, both rectangles and the counts from each reading. [Original at the National Diet Library](https://dl.ndl.go.jp/pid/1116191/1/63) · [Measured results](results.json)

## Scholarly picture and caption comparison

Both extractors received the same original PDFs. Each number below requires a subject at or above 0.80 intersection over union **and** the entire normalized caption. The answer is scored against the authors' annotated figure, page and caption position. The comparison includes every labelled object in each selected paper.

| Papers | Objects | Koshirai alone | PDFFigures2 alone | Prefer unique upstream result, otherwise local | With the prose check |
| --- | ---: | ---: | ---: | ---: | ---: |
| Earlier development, five ICML 2013 | 23 | 8 | 20 | 20 | 20 |
| Earlier holdout, five ICML 2013 | 34 | 11 | 27 | 27 | 27 |
| Independent transfer, ten ICML 2014 | 44 | 16 | 34 | 35 | 35 |
| New conference, ten NIPS 2009 | 36 | 13 | 31 | 31 | 32 |
| Further holdout, ten NIPS 2010 | 36 | 12 | 27 | 27 | 27 |

All 360 pages were annotated. Thirty-eight of the 40 papers contain the 173 labelled subjects. The local parser proposed 161 subject rectangles, three with an unregistered page, type or number and one duplicate for a registered key. PDFFigures2 proposed 167, all under unique registered keys. The fallback proposed 174 with three unregistered keys. A registered key still has to pass the box and caption checks.

The prose check asks whether a larger proposed image rectangle takes in multiple full-width lines above the local subject, including an explicit mention of that picture. The 2009 montage motivated this check. It corrected one previously correct local subject that the simple fallback broke. On the separate 2010 originals the full comparison gained 15 and lost zero against the local parser. The prose check added zero further correct pairs there. Keep both candidate boxes and their evidence for difficult cases. No scholarly annotation in this test inventories every explanatory paragraph connected to a picture. [Comparison code](figure_pairs.py) · [Author code and benchmark annotations](https://github.com/allenai/pdffigures2/tree/3d7ad46753d4a315cccd1c2bcab398380e88c534/evaluation)

## Native tokens recorded for the goal

| Research task | Input | Cached within input | Output | Total |
| --- | ---: | ---: | ---: | ---: |
| Picture association and whole-page review | 1,478,920,205 | 1,417,066,880 | 7,625,041 | 1,486,545,246 |
| Sectioning, general parser and publication | 380,938,680 | 377,456,896 | 1,224,902 | 382,163,582 |
| Both recorded tasks | 1,859,858,885 | 1,794,523,776 | 8,849,943 | 1,868,708,828 |

The native ledger recorded **12,706,581 of 20,000,000** tokens for consolidation through **2026-11-29 02:15:18 UTC**. This cutoff covers engineering and verification recorded by that time. The deterministic collection replay made zero model calls. Earlier windows retain both the published snapshot and the closing total where a subsequent authorization establishes the boundary.

Input includes cached input. The total is input plus output. These are native token counts across planning, implementation, management and review. They do not give a dollar cost, tokens per vision crop, or tokens attributable to each layout algorithm. The machine-readable ledger groups every recorded increment for the two directly scoped tasks by UTC hour and phase. It also preserves overlapping windows separately, including the overnight retrospective and the publication allowance. Earlier related English reference book proof work is listed separately. The accounting cutoff is a timestamp, so later work can be added without recounting the historical sessions. [Ledger, method register and scores](results.json)

## Why the previous loop made little progress

During the 24 hours ending November 27 at 14:35 UTC, 64 works entered the historical comparison. There were 113 exact checks, a longest fresh streak of five, one exhaustively examined two-page work and zero ten-page streaks. Only 178 of 1,086 whole-page forecasts carried the explicit publisher grammar. The narrow Fujishiro test had already located 47 pictures and 40 entry headings on ten fresh spreads. The larger loop still lacked many independently observed boundaries and complete sets of related passages.

The selected retrospective records **489 unavailable verdicts out of 1,091 checks**. The forecast existed. Its checker stopped before it could say whether the forecast was correct. In 30 of 68 strategy reviews every cited forecast had this status. Treating an absent observation as a contradiction caused strategy changes with no new evidence about the publisher.

| First reason a check stopped | Checks | Repair that addresses that reason |
| --- | ---: | --- |
| Local checker expected ordinary opaque PDF text | 227 | Identify the interfering drawing, background, rotation or text feature and check residual ink on the original. |
| Script or apparently empty text needed another optical route | 111 | Route the 105 Japanese cases to paired readings and inspect apparent blanks on the raster. |
| Original printed line could not be aligned uniquely to the retained passage | 64 | Test line splits, joins, repeated strings and coordinate transforms. Preserve ties. |
| Incomplete English page inventory | 35 | Check the missing picture, text region or relationship on that page. |
| Unusable hosted review evidence | 28 | Recover the matching original, reviewer session and completed usage record. |
| Unexplained ink or incomplete optical line coverage | 24 | Inspect the actual residual, including material beyond a proposed box. |

The repaired controller retains the frozen prediction when evidence is missing, directs the checker to the missing item, and gives zero fresh credit. A verified contradiction can change a rule. On the 93-page public printer manual, one witnessed change to a measured heading style propagated through the book locally. The original had 388 outline entries, 353 uniquely alignable lines, and eight aligned questions on the calibration scan. The score on the other **345** was **0 → 277**, with zero regressions. Run the replay from the [parser manual](../README.md).

## Methods tried and results

The register in the JSON contains all 316 distinct recorded stages on the selected research manifest with its version and record count. Stages include candidate forecasts, alternative methods, revisions, verification, missing readings and controller operations. The same file enumerates all 30 distinct rules in 45 source-rule registrations and the four controller rule labels with their event counts by action. Some rules were challengers that failed to transfer. A stage count measures stored records. It cannot establish a successful page or a model invocation. The following comparisons explain what those operations established. [Complete stage register and per-figure comparisons](results.json)

| Question and method | Evidence and outcome |
| --- | --- |
| Can contents, folios, numbering and typography recover an outline? | Shared MIME-info specification, 19 pages. The parser proposed 26 headings and matched all 24 published outline entries in title, opening scan, level and parent. It matched 95/121 XML paragraphs in both full text and parent. |
| Do navigation rows introduce spurious parents? | GNU Make, 229 pages. Complete parents improved 142 → 162/170, with zero lost. Proposed headings fell 337 → 289. GNU Coreutils, 326 pages, kept 243/265 complete parents while reducing proposals from 417 to 351. |
| Can text order cross a patent column correctly? | US8719700B2, 19 pages. Column-first ordering recovered all 20 claim openings in order. The explicit references recovered 18/18 claim dependencies with zero extra. This first trial used one patent. The later comparison below includes 64 print publications. |
| Can a caption locate an image and its complete caption text? | Five held ICML papers, 34 figures and tables. Numbered anchors were correct on 34/34 in both versions. Whole captions improved 4 → 25/34, whole boxes at overlap ≥0.80 improved 15 → 16/34, and both together improved 1 → 11/34. Zero held regressions. Five separate development papers ended at 20/23 captions and 10/23 boxes. Exhaustive explanatory body passages have no gold inventory here. |
| Does a diagram-specific repair transfer? | On ICML13_6 scan 2, Figure 2, the selected rectangle missed the text-and-rule tree. The inspected repair reached 0.99 intersection-over-union. On ten additional papers with 44 figures the rule never fired. Both scored 21/44 boxes. The trial stays unselected. |
| Can prior OCR and rectangles be recovered without another optical pass? | For the three editions, 54,953 of 55,084 registered rectangles mapped to text. Another 103 had a graphic disposition and 28 remained open. Supplemental detector pictures and OCR lines form separate counts in the released inputs. |
| Can an ordered section sequence outperform isolated markers? | The Fujishiro constrained decoder recovered the held editorial label on 42/44 Kotō scans and 47/48 Shintō scans, previously 0 on both comparisons. Five and four additional hidden scans lacked comparable markers. Both volumes retained six editorial ranges. Standalone raw geometry inferred zero high-level headings in either. |
| Can leaf order and neighboring text lines be recovered? | Right leaf before left on 21/21 held Kotō spreads and 5/5 Shintō. Fischer-style neighbors matched relative order in 134/134 and 32/32 pairs. Immediate adjacency in both independent readings was 127/134 and 28/32. Exact complete spread order, including development, was only 2/32 and 1/7. |
| Do section constraints delimit entries and their fields? | Illustrated entries extended across Kotō scans 8–236 and Shintō 7–253. Nine and six scans remained unassigned. In the historical field test Kotō had matching typed evidence on 677/1,019 occurrences. Shintō lacked matching field evidence on 327 inspected occurrences. The file parser emits 776 and 777 candidate entries. These counts cannot establish a number of unique smiths or blades. |
| Can a chronology table be distinguished from a photograph? | Printed rule lines bracketed 27 forecast rows in Kotō and 12 in Shintō. Reclassification corrected 14/16 table-as-picture errors, including 11/13 outside the development frame. The section could begin or end inside a two-leaf scan. |
| Are fixed margins a safe crop? | On four Kotō controls, 64/806 text boxes crossed the learned boundary and 58 showed contrast beyond it. On one Shintō control, 3/52 crossed and two had contrast. In another catalogue the corresponding counts were 15/131 and 12. A hard crop discards actual print. The public file parser flags each positioned outlier and keeps it. |
| Do semantic owner rules improve nearby-text guesses? | On an earlier catalogue cohort, using maker heading, measurement and next-entry boundary improved exact assignments from 2/8 to 5/8. A Kotō inscription rule improved 5/30 to 6/30. No previously correct assignment broke in either cohort. A stricter typed-field or explicit-reference test added zero held exact owners in the two Fujishiro volumes. |
| Can a chain of paragraph lines improve picture ownership? | The paragraph challenger gained on development. Held Kotō positive sets stayed 9/43 and Shintō stayed 18/27. Including passages with no picture, both methods scored 522/556 and 197/206, respectively. Reporting only the latter numbers hides errors on the positive links. |
| Does a short quoted signature belong to the adjacent picture? | On held Kotō cases the challenger improved positive owner sets 8 → 13/40 and total assignments 502 → 506/534, but broke one formerly correct assignment. It broke three in development and added zero Shintō gains. The selection retained the older rule. |
| Can a narrower visual check confirm an inscription? | In 68 retained Kotō inscription windows, 57 matched one nonshared picture. Independent inventories located 55. Readers agreed on a complete Han-character sequence on 25. Only 12 of those agreed sequences exactly matched the archived reading. No comparable Shintō window was available in that sample. |
| Are whole subjects included without a neighbor? | Kotō improved 60 → 64/121 independently judgeable crops out of 467 proposals, with zero losses. The other 346 were unknown. Of 174 Shintō proposals, none had both independent whole-subject inventories. |
| Can the parser link *every* passage about each picture? | Only five Kotō pictures in that cohort had exhaustive independent passage sets. Prediction matched 2/5 before and after crop repair. Reopening the existing readings reproduced 5/5 and earned zero predictive credit. The other 462 Kotō sets and all 174 Shintō sets remained unjudged. |
| Can a chapter continue through its subsections? | The English reference book’s top-level range previously ended at its first subsection. Against independent running matter, complete chapter containment rose from 2 → 85/85 judged scans with zero losses. The other 291 of 376 scans supplied no verdict on this comparison. |
| Does an English legend own a line, phrase, paragraph or a set of images? | Numbered legends plus the prior graph covered 8/10 previously examined caption scopes, up from 2/10. In a separate held sample, 31/48 candidate plate and legend numerals both matched, 14/48 had a unique panel and identical offsets. Restoring singular paragraph IDs recovered 42 graph links, bringing 341 to 383. On one spread six captions describe five headwords. |
| Can existing paragraph references and crop encodings be verified? | Of 202 additional English text claims, 185 reproduced the exact substring, 13 identified a paragraph without an exact substring, and four declared that there was no definition on the page. Four exact spans crossed a page turn. Of 531 crop replay rows, 149 matched an earlier encoded digest, 359 differed in encoding, 14 lacked an earlier digest and nine lacked source dimensions. Ten had separate visual caption/scope inspection. |

The public figure scores retain each before/after label, complete-caption verdict, box verdict and overlap. The author evaluator divides intersection area by enclosing-rectangle area. The conventional intersection-over-union uses the union area. At the 0.80 threshold both produced the same passing counts on the reported held cohort. Each public Fujishiro input can regenerate the book tree. Neither a stored verdict nor a public replay confers a fresh original-page streak.

## Research references

The benchmark measures reading order, heading ownership, caption association and picture extent separately. On the held vertical-column pairs the ordering test recovered 166/166. No matched five-way end-to-end token-savings result was established. [Methods and denominators](#methods-tried-and-results) · [Research bibliography](../RESEARCH.md#research-source-index)

## Release verification

The publisher-method release at `4e35b6c` passed 169 tests with 11 skipped in a fresh public checkout. The inventory check covered 163 files. The replay parsed all 243 Kotō scans and 258 Shintō scans. The 500-paper replay reproduced 3,606 gains and 134 losses for exact paragraph boundaries with the correct section owner. The earlier packaging check below documents the first public suite. [Verified publisher-method release](https://github.com/bitcoingametheory/koshirai/commit/4e35b6ca575c9d06879c1b04f65a2695c3c642a9)

The public package carries all 16 source modules and their 265 original function definitions, with a portable runtime for file hashing, numerical labels, geometry and edition bindings. The isolated checkout test run passed 159 tests and skipped 11. An installed wheel imported all 17 modules and parsed the two full Fujishiro editions before returning the requested spreads. The printer replay from the installed wheel reproduced all six expected counts. The ownership and full-book scores above retain their original verification status.

GitHub served all 26 published folder files at the [verified release commit](https://github.com/bitcoingametheory/koshirai/commit/750052e31a8456f17a150248c54c3b8f238f825c). A fresh clone of that commit passed the full suite (159 passed, 11 skipped) and both complete-edition parses. Its offline PDF replay reported 8 calibration exclusions, 345 judged, 0 correct before, 277 after, 277 gains and 0 regressions. The token snapshot above includes work through that remote verification.


## Transfer to other publications

The catalogue importer reopened 2,075 trees at the tested input checkpoint. An older OCR format used a different key for its original rectangle. Restoring that key recovered 73 works and 9,094 pages. All 2,002 previously readable works retained their page counts. Positioned text existed on 61,251 of the 82,046 supplied units.

A vertical-register prior learned from twelve visually read columns recovered 12/12 literal fields on a different original in the same book. On another publication three original entries contained a name and a province, and all 3/3 were recovered. Two other volumes used the same geometry for illustrated contents. Using dotted leaders raised correct abstentions on six directed examples from 0/6 to 6/6. A province can also form part of an official title. Learning this exception changed 0/11 to 11/11 on another scan and 0/6 to 6/6 in a separate publication, with the three positive controls retained. These tests sampled known candidates. Corpus-wide precision, recall and whole-book comprehension remain unmeasured.

In two museum catalogues, exact URLs and original byte offsets linked four and two photographs to their respective records. Separate publisher gallery data verified all six links. Each photograph's complete set of related passages requires additional evidence. The machine-readable measurements are in [results.json](results.json).

## Matched source geometry and picture owners

All 2,075 compressed document trees reopened and matched their stored checksums and forecasts. The catalogue declared 82,136 source units. At this checkpoint 82,047 were present and 78,103 contained positioned text. The previous checkpoint had 61,251 such pages among 82,046 units. On identical originals, 16,851 pages gained positioned text and 0 lost it. The additional scan contributed 1 positioned page. The parser reused retained OCR boxes and embedded text from 406 original PDFs. 37 sources still had no positioned text; 447 sources had at least one retained or inferred section. Source units include museum records and their photographs.

Four typed prose references began with a chapter or part number. Two genuine chapter openings formed the controls. On these six original regions from five works the parser improved from 2/6 to 6/6 correct. Both original headings survived. The trial assesses a specific error found while reading a saved outline.

On Kotō scans 11, 16, 20 and 183, six prior reviews had precise picture rectangles. Small differences from detector boxes had left all six inaccessible from the picture index. Preserving the source rectangles made all six reviews reachable. Five contain passages and one records an observed empty set. Two reviews confirm the full image extent, three leave it unconfirmed and one does not specify it. Replaying these observations adds zero fresh whole-book credit.

## Contents titles with folio and author columns

Of 1,628 sources without a detected or retained heading at the preceding checkpoint, 221 contained a positioned contents marker. Searching their printed rows produced 605 candidate destinations in 145 sources. Each candidate needed a unique later title and a second title/folio pair that implied the same offset. The selected rule also checks all observed folio offsets. Four frozen destinations from two journal issues matched their original printed contents entries and heading regions, previously 0/4. Two volumes with ambiguous year-based contents remained unresolved.

The number of sources with at least one inferred or retained section increased from 447 to 587. The number of pages carrying a section increased from 23,586 to 28,657. On all 2,075 saved trees, 633 new heading anchors appeared, 0 previous anchors disappeared and 2 previous anchors changed parent. The four original checks measure the stated destinations. Other proposed boundaries and parent relationships still require independent observations.

## Patent and publisher-method audit

The complete test split of CompHRDoc provided 500 documents with 7,043 pages. The parser received line text, rectangles and dimensions. The test withheld text roles, source paragraph membership, printed reading order and tree edges. Nineteen source rectangles had nonpositive dimensions. The adapter kept the original numbers and text and marked the geometry unresolved. The remaining positive-area rectangles were retained, including any that cross an estimated margin.

| Independent question | Correct | Denominator |
| --- | ---: | ---: |
| Heading title on its opening page | 2,455 | 7,441 |
| Same heading with its level and parent | 1,684 | 7,441 |
| Paragraph opening under its containing heading | 7,667 | 48,969 |
| Every line of the paragraph under that heading | 6,951 | 48,969 |
| Entire paragraph grouped in order under that heading | 696 | 48,969 |
| Caption opening names a single correct supplied figure or table rectangle | 2,707 | 3,065 |

All 696 exactly grouped paragraphs were single-line examples. The test included 41,064 multi-line paragraphs. The parser leaves OCR lines separate when no original block identifier establishes a paragraph. A shadow rule joined adjacent aligned lines when a word visibly broke at the right margin. It recovered 54 previously missed paragraphs and merged one previously correct paragraph incorrectly. The released parser retains the original grouping. On physical page 4 of paper 1806.05182, the original shows a single bibliography entry continuing over the word break. The annotation starts a new paragraph at the last syllable. The published score keeps the labelled loss. On six separate ACL-family papers with PDF block IDs withheld, the same word-break rule gained one complete paragraph and lost zero across 439 questions. The portable comparison records the two hypotheses. [Original printed example](https://arxiv.org/pdf/1806.05182) [Paragraph and caption evaluation](comphrdoc.py)

The 19-page Déjean grant remained at 20/20 claim openings and 18/18 explicit dependency links. Complete claim text improved from 10 to 13 of 20. On the 62 prints outside the named grant and its parallel US application, complete claims improved from **324 to 378 of 1,289**, with 54 gains and zero losses. Both versions used the same native or optical observations. On all 64 prints, including the grant and its application, this was **355 to 414 of 1,332**. The revised parser recovered 551/833 explicitly marked dependency edges and proposed 585 edges in total. Extra proposals include references that the source may have left untagged. On the 62 comparison prints, native PDF text alone yielded 318 to 371 exact claims. These checks normalize case, punctuation, spacing and line-end hyphenation. They test the complete character sequence after normalization. [Per-claim scorer](patent_claims.py)

The frozen first comparison includes 67 publication records and 64 exact prints. The research suite also opened all 101 PDF fixtures from the 27 pinned code repositories. The private source archive retains original bytes and detailed projections. Public results include the identifiers, revision hashes, source links, counts, failed methods, test conditions and individual document scores.

The extension examined 71 further publications selected from 5,630 linked titles, then recovered two international family publications for two abstract-only records. Across both searches, 132/140 original prints supplied 3,809 pages. Source markup contained 2,597 numbered claims. On the 66 exact prints in the 71-publication extension, the unchanged parser correction improved from **233 to 264 of 1,119** complete claims (31 gains, zero losses). The public verifier reproduced the selected score and each claim’s complete-text decision on all 66. The two additional international prints sit outside this paired test. [Search scope, sources and per-print scores](results.json)

On those 66 prints, 816 of 1,119 claims had a clearly legible numbered opening that matched the source markup. For 399 of those 816 the parser retained the text but assigned no claim opening at any matching position. The errors spanned 24 publications. The source on scan 16 of US20060155703A1 starts its claims after whitespace. All 19 claim numbers on scans 16–17 survive in body text. [Original print](https://patentimages.storage.googleapis.com/b6/fb/d6/bbcab41b8fc0ae/US20060155703A1.pdf)

The author’s relational clustering code failed to distinguish any of the five rare Fujishiro sections in either cross-volume direction. A separate coverage-ranked folio experiment also lost 269 previously correct page numbers. Both experiments remain available for reproduction. The two Fujishiro source registers each still supply six section ranges. On the third, English-language reference book, 85/85 independently checked chapter owners were preserved. Full picture and passage verification remains open for all three books. [Research design and evidence](../RESEARCH.md#design) · [Machine-readable evidence](results.json)

## Following a smith index to its printed heading

| Source question | Previous pass | Revised pass |
| --- | ---: | ---: |
| Kotō scan 7, first right-hand band, listed folio and named heading | 1 / 15 | 15 / 15 |
| Shintō scan 6, first right-hand band, listed folio and named heading | 0 / 14 | 14 / 14 |
| Kotō physical pictured views reaching their named smith on four spreads | 0 / 17 | 12 / 17 |
| Shintō physical pictured views reaching their named smith on four spreads | 18 / 19 | 18 / 19 |
| Kotō named entry paragraphs and fields on those spreads | 19 / 19 | 19 / 19 |
| Shintō named entry paragraphs and fields on those spreads | 27 / 31 | 31 / 31 |

For each index column, the source number, target scan, side, heading rectangle and original hash are in `overnight_reader_tasks.index_rows`. The retained heading reading can contain a wrong character even when the reader lands on the right printed heading. For Kotō 手搔包永 an enlargement showed 四六, page 46. A first manual reading had added a leading 一. The corrected number leads to scan 31, where the printed heading is 包永手搔初代. All 29 destination rectangles were inspected on their originals. [Kotō index and entry](https://dl.ndl.go.jp/pid/1116200/1/31) · [Complete measurements](results.json)

The picture check starts from a visible view and follows explicit links to its named entry. The Kotō spreads were 44, 112, 190 and 235. The Shintō spreads were 38, 89, 144 and 252. Treating a commentary window as a picture changed the Kotō result to 2 / 17 before and 10 / 17 after, with three routes still pointing to another name. The physical-view rows above exclude those windows. Missing registered views and leading continuations account for the remaining physical-view gaps. The same eight spreads contained 36 identifiable diamond headings. All 36 had a positioned heading node before the repair. These are development measurements on the specified pages.

## Contents, paragraphs and published assets

All four editions were replayed over 1,263 available scans. On the Japanese edition’s scans 145, 289, 290 and 352 the subsection headings now own 20, 22, 31 and 14 paragraph records. The resulting counts include retained OCR subdivisions. The five paragraph records on English scan 67 reach the heading on scan 65. In Fujishiro, all 29 previously inspected index paths reproduce.

| Transfer question | Earlier graph | Revised graph | Comparison |
| --- | ---: | ---: | --- |
| Published photo URLs reachable from the Met record | 0/4 | 4/4 | Same URLs at the original byte spans |
| Published photo URLs reachable from the NICH record | 0/2 | 2/2 | Same URLs at the original byte spans |
| Tohoku register field groups retained on export | 0/2,002 | 2,002/2,002 | Groups already identified by the layout pass |
| Tokyo register field groups retained on export | 0/0 | 0/0 | 32 available scans in the pinned input |

The group-preservation test measures the graph export. The six URL checks also match a source citation. [Machine-readable results](results.json)

## Reading through a page turn

| Reader question on the fixed development originals | Result |
| --- | ---: |
| Kotō pictured views reaching their printed smith | 17/17 |
| Shintō pictured views reaching their printed smith | 19/19 |
| Named paragraphs and fields on the same eight spreads | 50/50 |
| Previously inspected index rows reaching the named destination | 29/29 |
| Complete glossary definitions in the English reference | 459/459, previously 407/459 |
| Japanese reference diagram labels reaching the individual drawing on scan 290 | 9/9 |
| Paired Japanese and English headings checked by their printed subjects | 2/2 |

Fifteen of the 17 Kotō views use a registered physical-picture record, including three whose name begins on the preceding spread. Eighteen of the 19 Shintō views use registered physical pictures. The three remaining paths begin at detector boxes independently checked on the originals. The machine register gives the actual point, subject and named target for every view. These eight development spreads contain 36 viewed examples. The term table uses 459 preexisting reviewed typography records. A 100% score on either set describes its stated denominator. [Machine-readable paths](results.json)

## Tests on previously unseen pages

| Reader question | Frozen forecast | Same pages after repair |
| --- | ---: | ---: |
| Printed smith headings on ten Fujishiro spreads | 25/25 | 25/25 |
| One picture on each of those spreads reaches the correct smith | 3/10 | 10/10 |
| A quoted English or Japanese paragraph reaches its local title | 3/7 | 7/7 |
| Printed number reaches the individual figure in a five-drawing plate | 0/5 | 5/5 |
| Drawing reaches every line of its own vertical description | 0/4 | 4/4 |

The four descriptions contain 4, 5, 4 and 5 columns. The seven initially open views and their printed names can be replayed from the public volumes. Separate checks on three adjacent diagram pages cover 19/19 labels, including five supplementary readings and estimated subdivisions of a composite illustration. [Source rectangles and revisions](results.json)

## Transfer to a fresh original

| Independently inspected item | Result at first inspection |
| --- | ---: |
| Named headings on six further Fujishiro spreads | 23/23 |
| Pictured view to its printed smith on those spreads | 6/6 |
| Figure number on two further English plates | 12/12 |
| All columns of a vertical description on two further Japanese plates | 3/7 |

The four open descriptions shared a page. A recheck after preserving divided drawings and recovering one omitted printed opener gave 7/7. The first transcription of one other description dropped a visible particle. Rechecking the original restored it in the reference.

| CompHRDoc on 100 documents, 1,411 pages | Earlier parser | Number sequence alone | Number sequence with title evidence |
| --- | ---: | ---: | ---: |
| Proposed headings | 7,846 | 8,472 | 1,230 |
| Annotated titles found out of 1,411 | 454 | 1,008 | 888 |
| Correct title and parent | 333 | 779 | 742 |
| Every paragraph line under its correct section out of 9,942 | 1,502 | 2,939 | 5,819 |

The first 50 documents supplied counterexamples for development. The second 50 were rescored separately. The benchmark register keeps complete paragraphs, caption assignments and cumulative inference usage distinct. [Machine-readable counts](results.json)

## Four benchmark editions

The reader checks below follow each assignment to its original. All 1,263 selected scans of the four editions passed through the same parser. The counts in the table describe the inspected examples. Earlier columns in this report preserve performance before repair and on newly opened pages.

| Edition | Contents to printed folio and local opening | Local paragraphs | Illustrations | Fourth reader question |
| --- | ---: | ---: | ---: | --- |
| Fujishiro Kotō | 15/15 | 19/19 under the named smith | 17/17 pictured views under the named smith | 16/16 end-matter leaves have the correct role |
| Fujishiro Shintō | 14/14 | 31/31 under the named smith | 19/19 pictured views under the named smith | 12/12 end-matter leaves have the correct role |
| English reference | 12/12 | 3/3 quoted passages under the local heading | 9/9 diagram labels and 4/4 entire numbered legends | 459/459 complete glossary definitions |
| Paired Japanese reference | 9/9 | 4/4 quoted passages under the local heading | 26/26 diagram labels or complete descriptions | 2/2 openings match the corresponding English subject |

The four numbered legends contain 4, 5, 3 and 5 lines. The Japanese illustration count includes estimated cells inside composite drawings and corrections from the original. The end-matter check uses both physical leaves independently. On Kotō 236 and Shintō 253 the catalogue ends at the right and the chronology title opens at the left. [Kotō 236](https://dl.ndl.go.jp/pid/1116200/1/236) · [Shintō 253](https://dl.ndl.go.jp/pid/1116191/1/253) · [Machine register](results.json)

On 100 externally annotated papers, a repeated first-line indent, line pitch and short final line brought complete paragraphs under the correct heading from 891 to 1,335 of 9,942. Exact multi-line paragraphs went from zero to 448, with four previously correct single-line paragraphs lost. In these tests the section assignments were identical before and after the paragraph change. The generalization gap remains visible in the denominator. [Annotated CompHRDoc archive](https://github.com/microsoft/CompHRDoc)

## Numbered captions across a column break

Three further English pages contained seven numbered legends. Six were complete on the first pass. In the seventh, a hyphenated word crossed from the bottom of the left column to the top of the right. The graph kept its first two lines and missed the final three. Requiring a trailing hyphen, a lowercase continuation, aligned caption lines and the next printed figure number recovered the full legend. All seven now have the right lines in the original order. Across 376 scans, this was the only change to the existing figure-to-description target sets. [Machine-readable counts](results.json)

## Missing words and supported meanings

All 712 observed OCR marker runs retained their original characters and offsets. Kotō had 314, Shintō 383, the Japanese reference 15, and the English reference had none. A square can also represent a printed symbol or a recognition failure. A separate historical date had exactly two candidate months in an earlier search. The witnesses referred to different named subjects, so this date stayed unresolved. In a controlled Japanese vocabulary example two externally cited meanings occupied the same slot, while absent, duplicate, unverified and three-way alternatives remained unresolved. [Machine register](results.json)

## Download the two completed Fujishiro graphs

The two gzip-compressed JSON files contain every page and its source-linked nodes, alternative assignments and open relationships. They were built from the published edition inputs. The release tests reconstruct both graphs and compare their uncompressed contents byte for byte. [Kotō, 243 scans](fujishiro-koto-graph.json.gz) · [Shintō, 258 scans](fujishiro-shinto-graph.json.gz)

## Ten-hour collection replay

The ten hourly cohorts covered 2,071 of 2,071 other editions. A separate frozen readback covered 2,075 editions and 82,048 selected scans out of 82,136 catalogued. Independent source questions on the four benchmark editions and 500 annotated scholarly documents supply the semantic tests.

| Hour | Other works replayed | Selected scans in those works |
| ---: | ---: | ---: |
| 1 | 208/208 | 6,931 |
| 2 | 207/207 | 7,878 |
| 3 | 207/207 | 7,938 |
| 4 | 207/207 | 8,238 |
| 5 | 207/207 | 8,391 |
| 6 | 207/207 | 8,563 |
| 7 | 207/207 | 7,752 |
| 8 | 207/207 | 8,175 |
| 9 | 207/207 | 9,200 |
| 10 | 207/207 | 7,718 |

Across the external cohorts, 4,456 of 7,441 annotated headings were recovered and 3,775 had the correct parent. Exact paragraphs with the correct owner numbered 5,361 of 48,969. The register supplies separate results by hour, relation and engine revision. Local parsing made zero model inference calls. The implementation and verification ledger recorded 99,166,715 native tokens since the start, including repeated context. [Machine-readable results](results.json)

On the *same* 500 papers, the starting and later parser recovered 2,455 and 4,890 of 7,441 headings. Correct parents rose from 1,738 to 4,184. Complete paragraphs with the correct owner rose from 696 to 6,503 of 48,969. The first 100 papers were used during development. The following 400 were separate.

On two further Tohoku originals, two adjacent columns both printed 貞次 and two others both printed 盛景. Each of the four column headings led to its own province or era. On an illustrated Tokyo scroll the source OCR preserved the name beside a drawing. A single region enclosed most of the scroll, so the graph still lacked a link from that particular outline to its name (0/1).

The same readback compared each lexical marker with its original text span. Across all editions it retained 6,406 marker runs, including 0 slots with two cited meanings and 6,406 unresolved slots.

On the 400 papers held out from development, the starting and later runs placed 1,405 and 3,442 of 6,030 headings under the correct parent. They recovered 503 and 5,168 of 39,027 complete paragraphs under the correct heading.

An independent serial replay rebuilt 2,075 graphs from the frozen observations and matched every graph byte for byte after canonical JSON serialization. Python network requests and external process launches were blocked inside the parser calls. The run logged 0 attempts. Those calls used 163.2 CPU seconds and 163.3 wall seconds for 82,048 scans. Input lookup, earlier OCR, development and human or model review are outside these timings. The public fixture tests perform a byte comparison of both downloadable Fujishiro graphs. [Public reproduction instructions](../README.md#download-the-two-completed-fujishiro-graphs)

| Edition | Detected picture regions | Registered picture records | Registered context windows | Records with a linked panel parent | Estimated diagram cells |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fujishiro Kotō | 1,536 | 1,620 | 616 | 0 | 0 |
| Fujishiro Shintō | 1,966 | 1,210 | 0 | 0 | 0 |
| English reference | 1,115 | 1,083 | 0 | 552 | 0 |
| Japanese reference | 924 | 0 | 0 | 0 | 43 |

A detector region can cover several printed views. The register can also include a whole plate, its individual panels, or a crop containing surrounding text. Context windows and records with a linked panel parent are counted inside the register. The machine-readable result gives these counts for all 2,075 editions. An exact count of separately depicted objects needs original-page evidence.

The hourly run visited 82,047 scans including the four benchmarks. The frozen export and offline replay visited 82,048 scans each. That gives 246,143 scan visits across these three passes, with 82,048 scans in the final selection. Development reruns are separate.

All 74,425 assignments in the two public Fujishiro graphs also match the collection graphs. Every original scan identity agrees. The portable inputs have their own edition and forecast identifiers; a few node-level text fingerprints and review receipt fields differ. The machine register lists the affected fields.

The native run ledger through 2026-11-29T15:17:33.433Z records 98,820,227 input tokens (including 97,936,896 cached) and 346,488 output tokens, for 99,166,715 total. This includes agent development, inspection and verification work. Earlier expenditures remain in [the historical register](#native-tokens-recorded-for-the-goal).

The frozen graphs contained 5,621,737 supported assignments and 2,738,562 open relationships across 44 relationship types. Of the catalogued original scans, 88 were unavailable in 1 edition(s). 37 editions had no positioned selected text and 1 had no selected text. The edition register with pseudonymous identifiers gives the figures, paragraphs, headings and relationship counts for every work.

All missing scans belonged to the University of Tokyo scroll. Its catalogue identifies NIJL as the image provider and links to the same manifest used for capture. [University holding record](https://da.dl.itc.u-tokyo.ac.jp/portal/en/assets/d95e2632-5213-42ec-67c7-029c08693376)

The collection cohorts checked 5,650,031 linked source endpoints. Of 41 earlier original-page controls, 41 matched the original. On 22 controls with an independently localized object, 15 had a parser box overlapping it at IoU ≥ 0.50.

The frozen graph files and their index used 377,861,154 bytes. PostgreSQL stored 6 selected-result records, 0 associated detail rows and 97 related registry events, with 280,248 bytes of measured row data. This excludes database indexes and free space. Maintained public Python additions/deletions were 1234/59 in parser modules, 1/65 in benchmark helpers and 110/3 in tests.

The public distribution contains two complete NDL public-domain book fixtures and their graphs. The four published NDL item-metadata responses matched the recorded rights hashes for 639 frames. A comparison with 5,667 distinctive text controls and original-file hashes found no matching private passage or private original in the audited public tree. An earlier adapter fallback contained a bibliographic title. The published branch history was rewritten to remove that string. Three overlapping method manuals were consolidated. [Rights and scope](../../docs/notices/third_party_data.md#whole-edition-fixtures-and-research-citations) · [Research source index](../RESEARCH.md#research-source-index)

## What the open questions count

Each edition has its own graph. A link asks one question about one subject on one scan. Its address is the edition, scan, subject ID and relationship type. A rectangle can supply evidence for several questions. A paragraph can be counted even when its text has no rectangle. The collection totals sum the links in 2,075 edition graphs.

Of 8,360,299 questions, 5,621,737 had one supported assignment and 2,738,562 were open. The table covers all 16 relationship types with open questions. The other 28 recorded types had zero open links. The same subject may appear in several rows. A shared caption with one supported set of two views is a linked answer.

| Relationship | Question the parser asked | No supported target | Competing assignments | Total open |
| --- | --- | ---: | ---: | ---: |
| `paragraph_heading` | Which printed heading or enclosing section owns this paragraph? | 2,296,461 | 340 | 2,296,801 |
| `line_paragraph` | Which paragraph record contains this OCR line? | 250,587 | 0 | 250,587 |
| `picture_section` | Which section contains this picture or detected picture region? | 183,265 | 0 | 183,265 |
| `matches_picture` | Which registered picture matches this detector rectangle? | 2,089 | 571 | 2,660 |
| `picture_text` | Which passages specifically caption, describe or transcribe this picture? | 2,659 | 0 | 2,659 |
| `caption_picture` | Which picture or group of pictures does this caption label? | 1,138 | 3 | 1,141 |
| `entry_context` | Which paragraphs share this picture’s entry or heading? | 451 | 0 | 451 |
| `picture_entry` | Which catalogue entry owns this picture? | 373 | 0 | 373 |
| `contents_destination` | Which heading does this contents or index row lead to? | 181 | 97 | 278 |
| `captioned_by` | Which caption labels this picture? | 0 | 154 | 154 |
| `listed_folio` | Which physical leaf carries the printed page cited in this index row? | 101 | 21 | 122 |
| `paragraph_entry` | Which entry contains this paragraph? | 0 | 43 | 43 |
| `heading_parent` | Which higher-level heading or section contains this heading? | 20 | 0 | 20 |
| `heading_reading` | Which positioned text witnesses the reading of this heading? | 0 | 6 | 6 |
| `index_qualifier_evidence` | Which entry passage supports the qualifier in this index row? | 0 | 1 | 1 |
| `text_inside_picture` | Which picture contains this OCR line? | 0 | 1 | 1 |
| **Total** | | **2,737,325** | **1,237** | **2,738,562** |

**How to read the count.** “No supported target” means the graph had no candidate assignment supported by the available evidence. “Competing assignments” means multiple different target sets remained. The parser can also record a target ID that fails to resolve. Zero open links had that reason in this selection. These are recorded outcomes. Source inspection is needed to decide whether an owner exists, is missing from the observations, or was overlooked by a rule.

The parser asks for a paragraph owner for every line. Of the 250,587 open line questions, 75,372 subjects were labelled as folios and 44,118 as running text. Those 119,490 questions illustrate why the open count overstates the number of missing body paragraphs. A page number can be complete as a standalone element. Among the 183,265 open picture-to-section questions, 183,246 subjects were detector candidates. The collection had 296,447 detected picture regions and 3,913 registered picture records.

The question “header or table?” concerns a region’s classification. Two OCR engines disagreeing over a character concerns its transcription. Neither is counted as a separate question in this table. The six open heading-reading links ask which positioned witness belongs to a heading. The 6,406 unresolved lexical marker runs are counted separately. A reader can inspect a graph’s `pages[].links`, follow its `subject` and `alternatives[].targets`, and read the `basis` or open `reason`.

The recount verified the frozen index and all 2,075 graph-file checksums, tallied every link and reconciled each type with the published collection totals. [Machine-readable counts](results.json) · [Graph contract](../../llms.txt)

## Final replay of patents and a historical print

The same frozen parser reconstructed 132 patent publications (3,809 printed pages). Compared with the publications’ original-language claim markup, it recovered 1,545 of 2,468 claim openings, 1,041 complete claims and 1,183 of 1,614 explicitly marked dependencies. For US8719700B2 it recovered 20/20 openings, 13/20 complete texts and 18/18 dependencies. [Déjean patent](https://patents.google.com/patent/US8719700B2/en)

In the 304-scan Basel print used in the Fischer research, 6,978 source lines matched their character offsets. With the original DjVu paragraph memberships supplied, 2,406 of 2,558 complete paragraphs and 1,560 of 1,649 multiline paragraphs were preserved. The historical controls in the report also cover blind reconstruction. [Fischer study](https://www.mdpi.com/1999-4893/16/3/136)
