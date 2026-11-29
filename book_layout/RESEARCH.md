# **Universal book layout parser: learning the grammar of typesetting**

Original project brief. The following text records the starting hypotheses, example technologies, and proposed comparisons. The [method history and measured results](benchmark/RESULTS.md) give the evidence obtained. The [parser manual](README.md) describes the released implementation. Tracking parameters and decorative web icons have been removed.

The [implementation comparison](#how-closely-the-parser-follows-the-research-brief) covers the named patent, related publications, original research code and tests on annotated documents.

A book is not 300 unrelated photographs of text; it is the output of a relatively small set of publishing rules that AI should be able to reverse-engineer, predict, test and progressively refine.

Your intuition is well founded. There is an entire intersection of computer science concerned with this problem, but most contemporary OCR products concentrate on **recognizing individual pages rather than learning the structural rules governing an entire publication.**

What you're describing combines:

- Document layout analysis
- Unsupervised template induction
- Probabilistic grammars
- Sequential pattern prediction
- Inverse rendering
- Active learning
- Hierarchical document reconstruction

The objective is not merely PDF → Markdown. It is **PDF → inferred publishing grammar → verified document reconstruction.**
## Tested edition relationships

The release now applies one edition parser to file inputs and to each edition in the stored collection. The deterministic replay produced 2,075 graphs. All bound references and per-relation totals were checked on readback. The source-page sample for visual accuracy remains the 13 originals described below. [Collection results](benchmark/RESULTS.md#one-parser-for-individual-editions-and-the-collection)

A direct test of the publishing-grammar hypothesis used the existing rectangles and text from 877 scans. With 817 Shintō image-to-heading assignments withheld, passage order within one leaf recovered 570. Continuing the printed entry from the right leaf onto the left recovered the other 247. The test measures agreement with source records. Twelve initial original-page checks and a thirteenth cross-page reading supplied visual evidence on index structure, headings, images, mixed spreads and glossary indentation. [Counts and remaining gaps](benchmark/RESULTS.md#working-picture-and-passage-links) · [Run the two published editions](README.md#read-source-linked-paragraphs-and-pictures)


## **1. Why typesetting should be predictable**

Consider an arbitrary 300-page illustrated reference book.

Although every page contains different information, the publisher probably used a relatively small number of master layouts, with variations imposed by content.

Title page

Contents

Chapter start

Verso text

Recto text

Illustrated

Image plate

Glossary

Headings

Text

Images

Captions

Illustrative page-template vocabulary. Hundreds of pages may be generated from a handful of recurring structural rules.

The latent information that can be learned includes:

| Publishing rule   | Predictable information                  |
| ----------------- | ---------------------------------------- |
| Margins           | Where content begins and ends            |
| Recto/verso       | Alternating page geometry                |
| Typography        | Headings, body text, footnotes           |
| Columns           | Reading order and text boundaries        |
| Chapter hierarchy | Parent-child relationships               |
| Figure placement  | Permitted image and caption positions    |
| Pagination        | Sequential numbers and missing pages     |
| Glossary format   | Terms and associated definitions         |
| TOC               | Chapter titles, boundaries and hierarchy |

The system should become better at parsing page 200 because it has already seen pages 1–199. In an offline book parser, it can also use pages 201–300 to resolve ambiguity on page 200.

That is the important architectural distinction.

## **2. Research that already validates your idea**

Several papers and projects come remarkably close to what you're describing.

| Research                                                                                                                                                                               | Contribution                                                          | Relevance      |
| -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------- | -------------- |
| [Line-Level Layout Recognition with Background Knowledge (2023)](https://www.mdpi.com/1999-4893/16/3/136)                                                       | Uses knowledge of recurring historical book layouts                   | Extremely high |
| [Archival Structures](https://pypi.org/project/archival-structures/)                                                                                            | Clusters page layouts and mines sequential patterns across books      | Extremely high |
| [HRDoc](https://github.com/jfma-USTC/HRDoc)                                                                                                                     | Reconstructs hierarchical relationships across multiple pages         | Extremely high |
| [Microsoft CompHRDoc](https://github.com/microsoft/CompHRDoc)                                                                                                   | Combines detection, reading order, TOC and hierarchy reconstruction   | Extremely high |
| [Historical Notarial Manuscript Segmentation](https://link.springer.com/article/10.1007/s10044-024-01235-6)                                                     | Uses page classification and sequential consistency constraints       | High           |
| [LayoutDM](https://openaccess.thecvf.com/content/CVPR2023/html/Inoue_LayoutDM_Discrete_Diffusion_Model_for_Controllable_Layout_Generation_CVPR_2023_paper.html) | Generates and refines bounding-box layouts under constraints          | High           |
| [PDFFigures 2.0](https://github.com/allenai/pdffigures2)                                                                                                        | Proposes candidate figure regions and scores caption associations     | High           |
| [US8719700B2](https://patents.google.com/patent/US8719700B2/en)                                                                                                 | Infers reusable page templates from recurring geometric relationships | Extremely high |

### **Particularly important: historical book layout research**

The 2023 paper *Line-Level Layout Recognition of Historical Documents with Background Knowledge* effectively validates your central hypothesis.

The researchers explicitly exploited the fact that an individual historical book has recurring structural characteristics. They reported precision and recall reaching 99.9% for standard main-text layouts in their evaluation, with recognition rates reaching 90% for more complex layouts using background knowledge. These are results on their particular historical corpora, not universal book-parsing accuracy.

### **Archival Structures — potentially the closest existing implementation**

This package already supports:

- Splitting scanned two-page spreads.
- Clustering pages into recurring layout types.
- Recognizing chapter or document boundaries.
- Clustering headings, body text and marginal annotations.
- Mining cross-page sequences.
- Analyzing visual structure independently of OCR.

It is remarkably close to the first half of your proposed architecture.

There is also a patent granted in 2014 describing the inference of page templates from repeated geometric relationships within scanned books, specifically mentioning quality assurance and page correction as applications. The general concept therefore has substantial precedent.

Where your proposal becomes interesting is combining these ideas with inexpensive modern vision models, automatic verification, domain-specific OCR consensus and continual template refinement.

## **3. GitHub projects worth investigating**

These are the components I would evaluate rather than attempt to reinvent.

| Project                                                                                           | Primary capability                      | Role in your parser            |
| ------------------------------------------------------------------------------------------------- | --------------------------------------- | ------------------------------ |
| [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)                     | OCR and layout detection                | Primary rectangle generator    |
| [Surya](https://github.com/datalab-to/surya)                               | Layout, polygons, reading order, OCR    | Independent layout opinion     |
| [MinerU](https://github.com/opendatalab/MinerU)                            | Complex PDF reconstruction              | End-to-end baseline            |
| [Docling](https://github.com/docling-project/docling)                      | Structured document representation      | Document graph and provenance  |
| [Marker](https://github.com/datalab-to/marker)                             | Hybrid OCR and selective VLM processing | Efficient processing precedent |
| [PDFFigures2](https://github.com/allenai/pdffigures2)                      | Figure-caption association              | Relationship scoring           |
| [YomiToku](https://github.com/kotaro-kinoshita/yomitoku)                   | Japanese-specific layout and OCR        | Modern Japanese books          |
| [NDL Koten OCR](https://lab.ndl.go.jp/data_set/r4_kotenocr_en/)            | Premodern Japanese text and layout      | Historical Japanese books      |
| [CompHRDoc](https://github.com/microsoft/CompHRDoc)                        | Document hierarchy evaluation           | Structural validation          |
| [Chapter Segmentation](https://github.com/cboulanger/chapter-segmentation) | TOC-driven chapter detection            | Book-level segmentation        |
| [OmniDocBench](https://github.com/opendatalab/OmniDocBench)                | Document parsing benchmarks             | Comparative testing            |

These are not all equivalent products. Docling, for example, provides a particularly useful hierarchical document representation with source coordinates and provenance. MinerU already supports optional LLM-assisted heading hierarchy and cross-page table reconstruction. Marker selectively routes difficult content to vision models rather than indiscriminately processing everything with them.

## **4. What PaddleOCR actually does**

PaddleOCR is considerably more sophisticated than conventional OCR.

Its PP-StructureV3 pipeline already combines layout detection, text recognition, table reconstruction, reading order, formula recognition and Markdown generation. PaddleOCR-VL combines a layout detector with a compact vision-language recognition model. Its newer RT-DocLayout architecture jointly learns bounding boxes, segmentation and reading order.

Illustrative representation of page-level semantic segmentation, not actual PaddleOCR benchmark output.

The missing abstraction is a persistent **book-specific model** that learns from these rectangles and feeds that knowledge back into subsequent detections.

| Capability                              | PaddleOCR                       | Proposed adaptive parser |
| --------------------------------------- | ------------------------------- | ------------------------ |
| Detect text rectangles                  | Yes                             | Yes                      |
| Detect images and captions              | Yes                             | Yes                      |
| Determine reading order                 | Yes                             | Yes                      |
| Learn general layouts during training   | Yes                             | Yes                      |
| Infer this particular book's templates  | Not a standard exposed workflow | Yes                      |
| Predict next page's likely structure    | Not a standard exposed workflow | Yes                      |
| Learn publisher-specific conventions    | Requires customization          | Automatically accumulate |
| Verify novel layouts against hypotheses | Custom orchestration            | Core operation           |
| Revisit earlier pages after learning    | Custom orchestration            | Core operation           |

PaddleOCR should be a component inside the universal parser, not the universal parser itself.

## **5. The AlphaGo analogy: predicting the next page**

There is a genuine analogy with AlphaGo, although you don't necessarily need reinforcement learning.

| AlphaGo concept | Document parser equivalent              |
| --------------- | --------------------------------------- |
| Board state     | Current page geometry                   |
| Rules of Go     | Publisher's typesetting constraints     |
| Previous moves  | Previous page layouts                   |
| Candidate moves | Candidate rectangle configurations      |
| Policy network  | Layout prediction model                 |
| Value network   | Layout correctness estimator            |
| Tree search     | Search over competing layout hypotheses |
| Game outcome    | Agreement with the actual scanned page  |

The advantage over Go is that you already have the finished game sitting in front of you: **the original scanned book is observable evidence.**

Your AI can propose several interpretations, compare them against the actual pixels and select the strongest candidate.

Mathematically, the parser is estimating:

\\[ P(L_t\mid I_t,L\_{t-1},L\_{t+1},G_B) \\]

Where:

| Variable       | Meaning                                  |
| -------------- | ---------------------------------------- |
| \\(L_t\\)      | Layout of the current page               |
| \\(I_t\\)      | Original page image                      |
| \\(L\_{t-1}\\) | Previous page layout                     |
| \\(L\_{t+1}\\) | Following page layout                    |
| \\(G_B\\)      | Inferred grammar of this particular book |

A normal page detector relies primarily on the current image and its pretrained knowledge. Your system adds local context and book-specific knowledge.

Initially, I would use a **hidden Markov model, clustering and constraint optimization**, not an expensive reinforcement-learning system. A sequence transformer could be introduced later when you have sufficient publisher-specific training data.

## **6. How to handle the page where the publisher breaks the rules**

This is the most interesting part of your question.

Suppose the book normally uses two columns, but page 147 contains an unusually long illustration. The typesetter moves paragraphs around to accommodate it.

You don't want a system that memorizes rigid rectangles. You want a system that learns **parameterized layout rules**.

Known template

Normal two columns

Template fails

Figure displaces text

Adaptive correction

New layout hypothesis

The engine should learn rules such as:

- Columns normally have equal width, unless interrupted by an illustration.
- An illustration occupies a variable-sized rectangular region.
- Text can flow around illustrations.
- Captions remain associated with illustrations even when their positions change.
- Footnotes remain below body text or in the corresponding margin.
- Body text must not disappear merely because it falls outside the standard template.

This becomes a form of **inverse typesetting**.

Instead of a publishing engine taking text and generating a page, the parser takes a page and attempts to reconstruct the publishing instructions.

Something like CSS, LaTeX or an InDesign master-page system running in reverse.

### **Candidate scoring**

Each proposed layout receives a score based on independent evidence:

\\[ S(L)=w_1C+w_2T+w_3R+w_4G-w_5O-w_6U \\]

Where:

| Score   | Measures                                  |
| ------- | ----------------------------------------- |
| \\(C\\) | Coverage of meaningful foreground pixels  |
| \\(T\\) | OCR and text-line consistency             |
| \\(R\\) | Reading order plausibility                |
| \\(G\\) | Agreement with learned publishing grammar |
| \\(O\\) | Invalid overlaps between regions          |
| \\(U\\) | Unexplained content                       |

The normal template receives a strong prior, but actual visual evidence must be able to override it.

A missing paragraph is a more serious error than an unexpected column width.

## **7. Automatically associating images with related text**

For the Nihonto corpus, this is arguably more important than OCR accuracy alone.

You might perfectly recognize every kanji on a page and still produce fundamentally incorrect information because you associated an oshigata with the wrong smith.

The solution is to represent the book as a **relationship graph**, not merely an ordered sequence of text blocks.

For every image, generate candidate relationships with surrounding content and score them using geometry, typography and semantic evidence.

| Evidence              | Example                                        |
| --------------------- | ---------------------------------------------- |
| Proximity             | Caption is immediately below image             |
| Alignment             | Caption and image share centerline             |
| Typography            | Caption follows publisher's known font pattern |
| Identifier            | Figure 32 refers to image 32                   |
| Semantic agreement    | Caption and description reference same smith   |
| Section membership    | Image occurs within the smith's entry          |
| Sequential continuity | Description begins on previous page            |
| Visual evidence       | Illustration type matches text description     |

PDFFigures2 already implements a simpler version of this approach: locating captions, proposing possible associated figure regions and ranking those candidates with a scoring function. Its documented limitations outside scholarly PDFs make it more useful as an architectural precedent than a drop-in solution for historical Japanese books.

I would extend this into graph optimization, supporting one-to-many and many-to-many relationships, including image plates separated from their descriptions by several pages.

## **8. Your ten-page verification idea**

This is essentially **active learning combined with statistical quality assurance**.

The proposed system would:

1. Scan every page cheaply to generate geometric fingerprints.
2. Cluster pages into probable layout families.
3. Select representative pages from each cluster.
4. Have a vision model inspect the proposed bounding boxes.
5. Refine the template until it consistently passes verification.
6. Apply the template throughout the book.
7. Escalate pages with anomalies or conflicting evidence.

The one flaw is that ten successful random checks are insufficient to certify an entire book.

For example, if 5% of pages actually contain errors, there is still approximately a 60% probability that ten random checks find none.

## **Book verification simulator**

Actual defective page rate

### **5%**

Random pages inspected

### **10**

1

100

200

300

Probability of missing all errors

# **59.87%**

Checks for 95% detection probability

# **59**

Assumes independent random samples and perfect detection of defects on inspected pages. Actual VLM verification is imperfect and errors can be correlated.

A better method is **stratified, risk-weighted verification**.

| Page category                         | Proposed verification strategy |
| ------------------------------------- | ------------------------------ |
| First occurrence of a template        | Always verify                  |
| Previously unseen layout              | Always verify                  |
| Unexplained foreground pixels         | Always verify                  |
| Conflicting OCR or layout models      | Always verify                  |
| Chapter boundaries                    | Always verify initially        |
| Ambiguous image relationships         | Always verify                  |
| Ordinary repeated layout              | Random sampling                |
| Template changes halfway through book | Relearn and reverify           |

Ten ordinary pages passing should give the system confidence in that particular template, not the entire book.

Every page should still undergo inexpensive mechanical validation.

## **9. Proposed universal parsing architecture**

**L0 — Original source**

Immutable PDF · page images · hashes

**L1 — Mechanical geometry**

OpenCV · connected components · whitespace · dewarping

**L2A — Layout detection**

PaddleOCR · Surya · YomiToku

**L2B — Template induction**

Clustering · page sequences · recurring geometry

**L3 — Book-specific grammar**

Templates · constraints · TOC · hierarchy · page predictions

**L4 — Generate candidate layouts**

Rectangles · polygons · image-text relationships

**L5 — Mechanical validation**

Coverage · overlaps · orphaned text · sequence consistency

Pass

Multi-engine OCR consensus

Ambiguous / fail

VLM inspection and correction

Feed corrections back into L3

**L6 — Semantic document graph**

Chapters · paragraphs · images · captions · entities

**L7 — Verified exports**

JSON · Markdown · HTML · searchable PDF · provenance

Importantly, **layout consensus precedes character consensus.** There is little value in having six OCR engines agree on characters if they are reading the wrong region of the page.

## **10. Learning across thousands of books**

With your approximately 2,000-PDF research corpus, the system could accumulate knowledge at several different levels.

| Learning level | Knowledge retained                                  |
| -------------- | --------------------------------------------------- |
| Universal      | Common document and typesetting conventions         |
| Language       | Japanese vertical versus English horizontal writing |
| Publisher      | Recurring typography, margins and image placement   |
| Series         | Repeated encyclopedia or reference-book layouts     |
| Book           | Specific master templates and chapter conventions   |
| Chapter        | Local formatting variations                         |
| Page           | Exceptions and manual corrections                   |

The first book from a publisher might require substantial verification. The twentieth book in the same series might require considerably less.

For Japanese material specifically, YomiToku is worth testing because it has dedicated Japanese layout, text detection, recognition and table models. The National Diet Library's historical OCR system also uses separate layout recognition and reading-order models specialized for premodern material.

Neither requires you to discard the OCR ensemble you have been developing. They provide additional independent structural evidence.

## **11. Why not simply train a gigantic neural network?**

Because you can solve much of the problem with exceptionally cheap mathematics.

| Operation                        | Appropriate technology             |
| -------------------------------- | ---------------------------------- |
| Find whitespace gutters          | OpenCV projections                 |
| Identify recurring margins       | Histograms and clustering          |
| Detect repeated page types       | HDBSCAN or hierarchical clustering |
| Predict page-type transitions    | Hidden Markov model                |
| Detect formatting changes        | Change-point detection             |
| Optimize rectangles              | OR-Tools constraint solver         |
| Associate captions               | Graph optimization                 |
| Recognize text                   | Specialized OCR engines            |
| Resolve exceptional layouts      | Vision-language model              |
| Learn patterns across publishers | Transformer or other learned prior |

On your 12 GB RTX 5070 Ti, I would favor running the smaller layout and OCR models sequentially and reserving Qwen or cloud vision inference for verification and anomalous regions.

You don't need to spend thousands of vision tokens asking whether a rectangle contains text when connected-component analysis can answer much of that question for practically nothing.

## **12. What would constitute a legitimate research contribution?**

The broad concepts already exist. I would not claim that template induction, hierarchical reconstruction or figure association are individually novel.

The research contribution worth investigating is their integration into a **self-adapting, evidence-grounded book parser that minimizes expensive model inference while increasing structural accuracy.**

A possible paper title:

**Adaptive Document Grammar Induction: Self-Verifying Multi-Page Layout Reconstruction Using Geometric Constraints and Vision-Language Models**

Test five configurations against the same books:

| Configuration                             | Purpose                       |
| ----------------------------------------- | ----------------------------- |
| PaddleOCR alone                           | Baseline                      |
| MinerU alone                              | Modern parser baseline        |
| Full-page VLM                             | High-compute baseline         |
| PaddleOCR + learned templates             | Measure book-level learning   |
| Templates + OCR consensus + selective VLM | Measure complete architecture |

Evaluate bounding-box accuracy, reading-order errors, chapter hierarchy, image-caption association, omitted text, character error rate, API tokens and GPU seconds per page. Use OmniDocBench for general page-level comparison and CompHRDoc for hierarchical reconstruction, then build a dedicated annotated Nihonto test corpus.

I have verified the documented capabilities of the cited projects, but have not executed them against your actual books. The proposed architecture and its cost or accuracy advantages remain hypotheses to be benchmarked.

## **Conclusion**

I would start with **PaddleOCR + Archival Structures + Docling + OpenCV**, then add Japanese-specific OCR, geometric constraint solving and selective vision verification.

The conceptual breakthrough is to stop treating document parsing as independent image classification and start treating it as the reconstruction of a latent publishing program.

A book is compressed information in two senses: its language follows a grammar, and its physical presentation follows another grammar.

Your parser should learn both.


## Implementation and tests on later acquisitions

The file parser now learns relative column spacing from source-bound examples, checks candidate fields against repeated local geometry, preserves literal contents rows, and records exact source-to-image citations. The method adapts Fischer, Hartelt and Puppe’s use of background knowledge about a printed layout. Their experiments evaluate recognition of text lines. Field meaning and paragraph ownership require separate observations in this parser. Held examples include real positive entries, contents rows and titles that incorporate a place name. [Original Fischer paper](https://doi.org/10.3390/a16030136) · [Implementation and input schema](README.md) · [Measured comparisons](benchmark/RESULTS.md)

The release also distinguishes a numbered opening from a line of prose that cites a chapter. Its outline reports the evidence behind each inferred or retained heading. When an earlier independent picture review has its own rectangle, the parser keeps that rectangle and attaches its original passage set. Replaying that observation measures preservation. Scoring a predicted owner requires a separately held passage and picture inventory. [Measured comparisons](benchmark/RESULTS.md)

## How closely the parser follows the research brief

The released parser can recover a contents-to-heading link, a printed claim dependency, and a caption’s link to a supplied picture rectangle. Its weakest step is preserving every line of a paragraph under the right heading. A correct TOC, an accurate rectangle and a correct caption can all coexist with a broken paragraph. None of the three reference books has an independently verified complete set of pictures and related passages throughout. [Measured results](benchmark/RESULTS.md) · [Per-publication, per-work and per-repository evidence](benchmark/results.json)

| Part of the original proposal | What runs today | What the evidence establishes |
| --- | --- | --- |
| Start with source evidence | Reads native PDF geometry or previously collected OCR and rectangles. Retains source hashes, positions, writing mode and physical scan order. | All 2,075 holdings had a saved tree at the prior collection checkpoint. Only 587 had even one located section. A catalogue summary counts as metadata. |
| Learn each edition’s hierarchy | Aligns printed contents rows with folios and later heading text. Learns repeated styles, assigns parents, and carries section boundaries across pages. | All 24 reference outline entries matched on one XML-backed publication. Given supplied line text and geometry on the complete CompHRDoc test split, 2,455/7,441 heading openings matched by title and page. Only 1,684 also had the right level and parent. The parser proposed 39,593 headings. |
| Learn repeating page designs | Fits margins by page parity, recurring text at the page edges, folio offsets and section-specific frequencies of writing modes and illustrations. | The proposed margin flags a line that crosses it. The complete original line survives in the tree. A scan already clipped by its producer requires another original to recover missing ink. A fixed margin crop before this check would lose the observation. |
| Follow chapters down to paragraphs | Tracks entry and section owners. Native PDF block identifiers group body lines. Retained OCR without block identifiers leaves lines separately addressable. | Of 48,969 reference paragraphs with a known containing section, 7,667 opening lines had the correct owner. All lines had the correct owner in 6,951 cases. Only 696 matched the full paragraph boundary, order and owner. |
| Follow pictures back to text | Uses caption numbering, relative geometry, explicit mentions, section and entry context, and previously reviewed sets. | On 500 papers, 2,707/3,065 caption openings identified a unique correct supplied figure or table box. On a separate five-paper test with inferred boxes, 11/34 had both a sufficient box and the whole caption. Neither dataset inventories every body passage that explains each picture. |
| Use book-specific corrections and cheap verification | Freezes a forecast and checks it against independently obtained evidence. The same code can operate on scans before and after a correction. | On the printer manual, eight calibration headings were set aside and 277/345 remaining heading levels improved, with zero losses. A missing review gives no credit. |
| Transfer across publishers, compare costs and close the loop | Has a tested vertical-register prior and a comparison tool. Source-specific readers, selective review and simple mechanical passes are operational. | Transfer is demonstrated for particular fields. The five-way matched comparison with PaddleOCR, MinerU, full-page vision, learned templates and selective vision remains open, as does a corpus-wide token-savings estimate. |

### What Déjean’s template patent contributes

Claim 1 of US8719700B2 labels the elements on each page and describes a page by geometric relationships between them. It proposes templates from those descriptions and counts how many pages match within tolerance. It selects the best-covered template, removes pages it explains, and repeats. The description gives a five-page minimum in one worked example. Claims 16–17 spell out the coverage step. Claims 4–9 and 19–20 address partial matches, errors or corrections. Claims 12–15 describe alignment, distance and overlap. These are technical comparisons with the disclosure. [Published description, figures and claims](https://patents.google.com/patent/US8719700B2/en)

Koshirai labels page elements, measures geometry and groups repeated evidence. The production path does not enumerate the patent’s complete relation sets, repeatedly remove pages covered by a winning candidate, or infer that a partially matching page needs a particular correction. A missing caption, uneven margin or shifted folio can be genuine print. The source evidence decides.

I tested the coverage-selection idea on printed numbers. The experiment described each candidate’s relation to the body text, counted matching training pages, chose the best-covered template and removed its matches before choosing another. Every fifth physical page was withheld. Of 1,217 held pages, 927 contained an annotated numeric header or footer. The simple edge-distance rule recovered 918 of those 927. The restricted template experiment recovered 649 and made 649 proposals, all correct. It gave up 269 previously correct answers and gained none. On paper 1406.1682, page 5, the simple rule found the printed 5 in the upper right. The template abstained. This tests one adaptation with two element types. The public parser keeps the existing folio method. [Replay the experiment](benchmark/folio_templates.py)

Parsing the patent itself gives a different test. Its 19-page original contains 20 numbered claims with 18 explicit dependencies. The previous parser found all 20 openings and 18 dependencies but preserved only 10 complete claim texts. On scan 17 it mistook the middle of claim 1 for a heading because that line had a different display style. The correction keeps an unfinished claim open across a style change or marginal page number and respects explicit heading evidence. The seed result is now 13/20 complete, with the opening and dependency scores unchanged. On 62 other print publications, excluding both the calibration grant and its parallel US application, complete normalized claims improved from 324 to 378 of 1,289. Zero previously complete claims broke. Two lines of claim 19 on physical scan 22 of US9292579B2 independently show the same failure and correction. [Held patent original](https://patents.google.com/patent/US9292579B2/en) · [Claim-text verifier](benchmark/patent_claims.py)

A closer check on the academic papers explains the paragraph numbers. When OCR supplied geometry and text but no block identifiers, **zero of 41,064 multi-line paragraphs** survived as complete paragraph objects with the right owner. The 696 exact matches were all single-line paragraphs. A narrow word-break rule recovered 54 and lost one against the published labels. The original shows that the sole scored loss joins three lines of one bibliography entry. Six different papers yielded one gain and zero losses. This rule leaves most ordinary paragraph continuations unresolved. [Original printed bibliography, page 4](https://arxiv.org/pdf/1806.05182) · [Paired measurements](benchmark/RESULTS.md#patent-and-publisher-method-audit)

### Which published techniques reach semantic ownership?

| Research | Unit reconstructed | What carries over |
| --- | --- | --- |
| Fischer, Hartelt and Puppe, §4.6.1 | Joins nearby overlapping text-line intervals into chains, stopping at forks, before determining columns. The historical-print experiments also use a rulebook. | Koshirai adapts the neighbourhood test to vertical Japanese. It moves down each column and then left, keeping each leaf, entry and OCR witness separate. It retained 134/134 reviewed Kotō and 32/32 Shintō relative orders. Fischer’s line-recognition scores apply to the authors’ historical-print tasks. Identifying which smith or illustration owns the text is a separate question. [Paper](https://doi.org/10.3390/a16030136) · [Implemented chain rule](passages.py) |
| Déjean’s group and Marijn Koolen’s Archival Structures | Déjean’s later code mines repeated zones and sequences. Archival Structures fingerprints neighbouring line types and clusters whole pages. | We ran the unmodified Archival Structures relational clustering function on 501 Fujishiro spreads. The two volumes shared unlabelled geometry. Only one volume supplied the names for the clusters. Kotō → Shintō got 187/252 registered pages right, against 247/252 for always naming the main section. Shintō → Kotō got 161/234, against 229/234. Both missed all five exceptional sections. A visual family cannot by itself tell a reader where the contents or colophon begins. [Déjean’s later code](https://github.com/Transkribus/TranskribusDU/tree/9f2fed81672dc222ca52ee4329eac3126b500d21/TranskribusDU/spm) · [Author-clustering replay](benchmark/fujishiro_clusters.py) |
| Prieto and colleagues | Classifies a page’s role in a deed and chooses a consistent sequence of initial, middle and final pages using Viterbi decoding. | Constrains which page role may follow another. A page can contain the end of one Fujishiro entry and the start of another, so one state per page cannot specify all entry boundaries. [Original paper](https://doi.org/10.1007/s10044-024-01235-6) · [Author dataset](https://zenodo.org/records/10418179) |
| HRDoc and CompHRDoc | Represent printed units, containment, sibling relations and continuation across pages. CompHRDoc evaluates detection, order and hierarchy. | Their annotated parents distinguish a heading recognized in the wrong chapter from a correct one. The 500-document comparison above withheld classes, logical order, parent links and paragraph groups from the parser. It supplied line text, polygons, graphical rectangles and page dimensions. It measures recovery of meaning from existing parsing. [HRDoc](https://github.com/jfma-USTC/HRDoc) · [CompHRDoc](https://github.com/microsoft/CompHRDoc) · [Replay](benchmark/comphrdoc.py) |
| Clark and Divvala, PDFFigures 2.0 | Finds captions and scores compatible figure regions in scholarly PDFs. | Supplies a measurable caption–figure question. A discussion on another page, a shared caption, and two signatures attributed to different smiths require distinct evidence. [Paper](https://ai2-website.s3.amazonaws.com/publications/pdf2.0.pdf) · [Authors’ implementation](https://github.com/allenai/pdffigures2) |
| Inoue and colleagues, LayoutDM | Generates candidate layouts by discrete diffusion under constraints. | An alternative proposal generator. A plausible rectangle still requires a check against the actual edition. We indexed the authors’ model and read the paper. We did not run its training or count it as a production component. [Paper](https://openaccess.thecvf.com/content/CVPR2023/html/Inoue_LayoutDM_Discrete_Diffusion_Model_for_Controllable_Layout_Generation_CVPR_2023_paper.html) |

Other patents address narrower steps directly. US20090110268A1 compares the wording and form of contents entries. US20110225490A1 uses page numbers to organize documents. US8565474B2 addresses paragraph boundaries. US9008425B2 tracks numbered captions. US8954845B2 links a graphic with anchor expressions and related text. A contents match, a paragraph boundary, a unique caption match and a complete set of all discussing passages therefore deserve separate tests. [Contents extraction](https://patents.google.com/patent/US20090110268A1/en) · [Folios](https://patents.google.com/patent/US20110225490A1/en) · [Paragraphs](https://patents.google.com/patent/US8565474B2/en) · [Captions](https://patents.google.com/patent/US9008425B2/en) · [Graphic–text links](https://patents.google.com/patent/US8954845B2/en)

Five additional disclosures identify concrete decisions for sectioning and image ownership.

| Publication | Evidence available at the decision |
| --- | --- |
| Contents and destinations | A candidate table is a contiguous run of entries. Similar headings must occur outside that run, and destinations must advance in the same order. This gives a way to reject a repeated title that merely occurs within the contents. [US20060155703A1](https://patents.google.com/patent/US20060155703A1/en) |
| Logical page numbers | Select zero or one printed logical number per physical page, then compare references with the sequence those numbers define. A scan containing two facing leaves first needs two physical page units. [US8719702B2](https://patents.google.com/patent/US8719702B2/en) |
| Paragraphs across columns or pages | Evaluate pairs of candidate paragraphs in consecutive reading units before joining them. A two-column spread calls for a local reading direction and evidence at both paragraph ends. This disclosure starts with candidate paragraphs. Building them from OCR lines is an earlier unresolved step in our benchmark. [US12293143B2](https://patents.google.com/patent/US12293143B2/en) |
| Paragraph alignment and sections | Compare a paragraph’s line edges with surrounding paragraphs when converting fixed pages to flowing text. Alignment gives a separate constraint on the extent of a section. [US9946690B2](https://patents.google.com/patent/US9946690B2/en) |
| Caption and graphic pairing | Group letters into text regions and select among nearby graphics using position, style and sequence. A caption shared by two panels and a passage discussing those panels on another leaf still require their own ownership evidence. [WO2018208412A1](https://patents.google.com/patent/WO2018208412A1/en) |

### What was collected and what can be replayed

The frozen first comparison includes all **49 distinct publications** linked directly by the cited patent record, including the seed, and **18 supplemental publications** selected for relevant techniques or edition identity. Each row lists its relationship and publication kind. The search report EP4028961A4 has no claims. Applications, grants and international equivalents can contain overlapping text. This is a reproducible citation and topic search with a stated stopping point.

Those **67** publication records were structured from their source markup, preserving numbered claims, references, descriptions and drawing records where present. They contain **1,448 numbered claims**. Original prints were available for **64/67**, totalling **2,348 physical pages**. The mechanical optical pass processed 434 scanned pages and added positions on 419 previously unpositioned pages. The two exact grant PDFs still missing are CN115049508B and JP3302147B2. Their original-language markup is present. The Japanese service reported maintenance. The European-phase record EP4028961A1 identifies the separately parsed international publication WO2021055102A1. [European Patent Office publication guidance](https://www.epo.org/en/searching-for-patents/technical/publication-server/help) · [International publication](https://patents.google.com/patent/WO2021055102A1/en)

The repository inventory pins **27 Git revisions**. It indexes all **33,662 tracked paths**, with file hashes, language-aware syntax or document indexes where supported, and explicit parser diagnostics. All 101 embedded PDF fixtures were processed, covering 1,035 pages. The password-protected Docling test used the password published in its test case. The CompHRDoc archive named by Git LFS was retrieved, hash-checked and opened. The static pass reported syntax diagnostics in 3,693 tracked files and flagged nine files during strict structured-data parsing. A second read accounted for all nine. TypeScript parsed three commented or trailing-comma configurations. An XML reader recovered 35 XSLT templates. The OR-Tools notebook contained eight cells after a license preamble. Docling’s pinned fixture reader recovered 12 and 17 objects from two truncated arrays. The two remaining Git blobs were exactly zero bytes. A diagnostic may reflect a dialect, a macro or the contents of a test fixture. Static source inspection, an invocation of the authors’ code, and a matched benchmark are identified separately in the inventory. [Repository pins, entry points, original papers and individual results](benchmark/results.json)

A second search screened the titles of **5,630 distinct linked publications** in the relationship tables of the first 67. It retained **all 71 matches** to the published title expressions and retrieved two additional international family publications. The combined inventory contains **140 distinct publications, 2,597 numbered claims in the source markup and 132 original prints spanning 3,809 pages**. The expressions can miss other terminology and untranslated titles. A family can contribute multiple publication IDs. The machine record preserves each match, title, originating relationship, edition and source hash. [Publication inventory and search expressions](benchmark/results.json)

On the **66 prints in the second search**, the unchanged correction improved exact normalized claim text from **233 to 264 of 1,119**, with **31 gains and zero losses**. The portable verifier independently reproduced all 66 scores. Three further Japanese publications supplied claim text without a physical print. The Argentine and Austrian records supplied abstracts only. Their two international family publications supplied full descriptions and 17 numbered claims across 42 physical pages, recorded under their own IDs. [Argentine publication](https://patents.google.com/patent/AR071136A1/es) · [International contents publication](https://patents.google.com/patent/WO2009146039A1/en) · [Austrian publication](https://patents.google.com/patent/ATE530988T1/de) · [International reading-order publication](https://patents.google.com/patent/WO2007018501A1/en)

A source-matched diagnostic explains many of the remaining patent errors. Of 1,119 numbered claims in that second test, 816 had a printed line that began with the correct number and matched the original claim text. The parser failed to open a claim at 399 of these positions in 24 publications. In 21 publications it created no claim entries despite matching lines. On scan 16 of the contents-detection application, a blank line separates the final description paragraph from claim 1. There is no standalone claim heading. All 19 numbered openings on scans 16–17 were visible and remained ordinary body. A future rule can test whether a run of consecutive claim numbers, supported by references between claims, opens this section without creating false claim sections in numbered prose. [Physical original, scans 16–17](https://patentimages.storage.googleapis.com/b6/fb/d6/bbcab41b8fc0ae/US20060155703A1.pdf) · [Per-work diagnosis](benchmark/results.json)

The primary-paper collection contains **18 papers and technical reports, 368 pages**. The patent separately lists nine non-patent references. Its citation calls Shafait’s work “Structural mixes”; the authors published it as *Structural Mixtures for Statistical Layout Analysis*. Four of the nine historical papers were recovered as full prints: Baird, Nagy–Seth–Viswanathan, Kise–Iwata–Matsumoto and Breuel. The other five have bibliographic records in the inventory. Those five supplied no full-print result. [Shafait and colleagues](https://doi.org/10.1109/DAS.2008.61) · [Nagy and colleagues](https://doi.org/10.1109/2.144436) · [Kise and colleagues](https://publication2.imlab.jp/ja/pub/938/) · [Baird](https://doi.org/10.1142/S0218001494000516) · [Breuel](https://doi.org/10.1007/3-540-45869-7_23)

### Pinned author projects and the code inspected

Each link opens a file at the measured commit. The machine-readable inventory also records the full tree and the Git blob for that file.

| Repository | Tracked paths | Role in the comparison |
| --- | ---: | --- |
| [Data-Scopes/archival-structures](https://github.com/Data-Scopes/archival-structures/blob/da523c331a89ef90bc1316e0448e39b0af19f6c8/archival_structures/analysis/relational_layout_clustering.py) | 2,518 | Groups pages by the relative positions of neighbouring line types. Ran the authors' function on both Fujishiro volumes. |
| [jfma-USTC/HRDoc](https://github.com/jfma-USTC/HRDoc/blob/30c7da59371cd6431d86ec69a919c273137df34f/utils/relation_recover.py) | 256 | Recovers typed parent, sibling and continuation relations. Used the ten author-labelled examples to evaluate printed headings and paragraph starts. |
| [microsoft/CompHRDoc](https://github.com/microsoft/CompHRDoc/blob/ca0fb394bdf01918f49ce2b61ef1564adb8e8b04/evaluation/hrdoc_tool/teds_eval.py) | 25 | Separates object detection, reading order and hierarchy evaluation. Used every edition of the published test split for explicit ownership questions. |
| [CyberAgentAILab/layout-dm](https://github.com/CyberAgentAILab/layout-dm/blob/873b5eebe4c61862e5c08a10859accf65a168dfd/src/trainer/trainer/models/layoutdm.py) | 96 | Generates layouts using discrete diffusion. Its training objective supplies no independent evidence about a historical picture owner. |
| [allenai/pdffigures2](https://github.com/allenai/pdffigures2/blob/3d7ad46753d4a315cccd1c2bcab398380e88c534/src/main/scala/org/allenai/pdffigures2/FigureExtractor.scala) | 66 | Finds numbered captions and proposes figure regions. Supplies the geometric precedent and separate annotated research-paper comparison. |
| [cboulanger/chapter-segmentation](https://github.com/cboulanger/chapter-segmentation/blob/c8fc55e7cbfe7cf42d998dfff5409264234e5927/src/chapter_segmentation/evidence/outline_strategy.py) | 781 | Combines evidence for chapter boundaries. Koshirai grounds a contents entry in a physical folio and a destination heading. |
| [OCR4all/LAREX](https://github.com/OCR4all/LAREX/blob/5866d243b6747b76125941f111bf3025de69ca6b/backend/src/main/java/de/uniwue/zpd/dachs/larex/backend/dto/page/readingorder/ReadingOrderDto.java) | 2,232 | Stores editable page/reading-order information. LAREX is related infrastructure. An exact release of Fischer's experimental rulebook was not identified. |
| [modAL-python/modAL](https://github.com/modAL-python/modAL/blob/bba6f6fd00dbb862b1e09259b78caf6cffa2e755/modAL/uncertainty.py) | 169 | Provides uncertainty-based query strategies. Koshirai routes unresolved checks and keeps a separate held sample. |
| [PaddlePaddle/PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR/blob/dab3fe35379033fdcb2d0e9572fac0b36c9a9ebf/paddleocr/_pipelines/pp_structurev3.py) | 2,455 | Entry point for the general document pipeline. Existing model measurements can enter the source-bound parser as observations. |
| [datalab-to/surya](https://github.com/datalab-to/surya/blob/253888005c21865f0ded5d50872727f2a3b307f1/surya/layout/__init__.py) | 112 | Page layout prediction provides an independent region detector for a controlled comparison. |
| [opendatalab/MinerU](https://github.com/opendatalab/MinerU/blob/097de7f63f54722c9b805ee1c9a14a0c5b02e078/mineru/backend/analysis/pdf/pipeline.py) | 1,474 | Orchestrates PDF analysis. The research proposal's same-corpus MinerU comparison remains open. |
| [docling-project/docling](https://github.com/docling-project/docling/blob/01f7db4097b6050e691898d6656b537cbf627540/docling/pipeline/standard_pdf_pipeline.py) | 2,039 | Converts pages through a document processing pipeline with a document model and source provenance. |
| [datalab-to/marker](https://github.com/datalab-to/marker/blob/9db186d67326f537b9ac900d72e904dc28b4af0c/marker/builders/document.py) | 281 | Builds a structured document from pages and blocks. The parser's full-page vision versus selective-vision cost comparison remains open. |
| [kotaro-kinoshita/yomitoku](https://github.com/kotaro-kinoshita/yomitoku/blob/6ba6a7843bc96d2dedbfcc63d1808f929eb0c8e5/src/yomitoku/reading_order.py) | 322 | Japanese-specific reading order. A candidate OCR/layout source for printed Japanese. |
| [ndl-lab/ndlkotenocr_cli](https://github.com/ndl-lab/ndlkotenocr_cli/blob/939cbfaf617eb8fd7e54cf1daeb66fb5a92749ec/cli/core/inference.py) | 57 | Historical Japanese text inference. A source of readings for difficult glyphs. |
| [ndl-lab/ndlkotenocr-lite](https://github.com/ndl-lab/ndlkotenocr-lite/blob/39e076f3807840e44256eb8d0796301192a15b73/src/reading_order/order/reorder.py) | 55 | Orders detected text lines. Preserve direction and edition-specific leaf order before interpreting the text. |
| [opendatalab/OmniDocBench](https://github.com/opendatalab/OmniDocBench/blob/baf13e5a009cb3bc7400ab7891b6a05d7fd330b7/src/dataset/end2end_dataset.py) | 183 | Evaluates document components on labelled material. It supplies different evidence from cross-page ownership. |
| [Transkribus/TranskribusDU](https://github.com/Transkribus/TranskribusDU/blob/9f2fed81672dc222ca52ee4329eac3126b500d21/TranskribusDU/spm/spmPageVerticalZones.py) | 2,296 | Mines repeated document zones. Déjean's later research code provides a related implementation, distinct from a verified implementation of US8719700B2. |
| [OCR4all/OCR4all](https://github.com/OCR4all/OCR4all/blob/487aeb51c9fe35b6704ef2cdc57603c9daa90e96/README.md) | 147 | Historical-print OCR environment associated with the Fischer research. Distinguish platform availability from reproduction of a paper result. |
| [brandonmpetty/Doxa](https://github.com/brandonmpetty/Doxa/blob/f95c0c04a49287d17f53c7582162ef6278309b6f/Doxa/Sauvola.hpp) | 199 | Adaptive binarization. Fischer cites a preprocessing implementation. This step alone cannot name a chapter. |
| [PaddlePaddle/PaddleX](https://github.com/PaddlePaddle/PaddleX/blob/d4505dd6ae878c7ce73d0d35e5dddd57095e625d/paddlex/inference/pipelines/layout_parsing/pipeline_v2.py) | 3,038 | Contains a layout pipeline behind higher-level interfaces. Separate wrapper and implementation. |
| [docling-project/docling-core](https://github.com/docling-project/docling-core/blob/3638cd78043fb0f55c9f899de57695bc23add283/docling_core/types/doc/document.py) | 760 | Represents document items with references and provenance. |
| [docling-project/docling-parse](https://github.com/docling-project/docling-parse/blob/ecdda46b6f15033f57c80ddfc69ddbb2b3286804/src/parse/pdf_decoders/page.h) | 1,081 | Decodes PDF page content and positions before semantic assembly. |
| [opencv/opencv](https://github.com/opencv/opencv/blob/c685c9a222e3bd17ea374d4733f4139b4bd75bb4/modules/imgproc/src/connectedcomponents.cpp) | 7,446 | Labels foreground components. These are pixel observations that can challenge a margin estimate. |
| [google/or-tools](https://github.com/google/or-tools/blob/bf6d356392ad4230ae55230a2256407aa0de84a8/ortools/sat/python/cp_model.py) | 5,347 | Offers a constraint solver. No production whole-book optimum was verified. |
| [scikit-learn-contrib/hdbscan](https://github.com/scikit-learn-contrib/hdbscan/blob/a70b7b7728159baa37a1200be5fb1ac8289cc284/hdbscan/hdbscan_.py) | 174 | Density clustering can abstain on noise. The author-run Fujishiro experiment used HDBSCAN through Archival Structures. |
| [hmmlearn/hmmlearn](https://github.com/hmmlearn/hmmlearn/blob/e01a10e99df1042e4c1e6b7c822fd292dd37502f/src/hmmlearn/hmm.py) | 53 | Implements HMM estimation and decoding. The generic runtime does not fit a publisher-specific HMM for every book. |

## Re-examination against the printed originals

**What a page forecast can miss.** On Fujishiro Shintō scan 63, geometry proposed six views. The forecast clipped the middle pictured tang on the left leaf. Both independent readers inspected the same rendering of the original. Sol counted 10 candidates and questioned whether the narrow strips were separate edge views. Terra counted 7 and could not confidently separate some central views and inscriptions. Neither supplied a complete subject boundary. The replay retained the selected F2 rectangle and recorded a wider candidate. This case tests subject containment and the exclusion of neighboring ink. Section-opening accuracy cannot answer either question. [Original spread](https://dl.ndl.go.jp/pid/1116191/1/63) · [Measured rectangles and reader observations](benchmark/RESULTS.md#shinto-scan-63)

**A scan can have two correct section names.** The six registered openings in each Fujishiro volume provide a good test of section recognition. The source registers omit the chronological table and the advertisements. In Kotō scan 236 the right leaf ends the catalogue and the left leaf introduces 年代表, the chronological table. On scan 240 the right leaf finishes that table and the left leaf gives the printing and publication details. Shintō makes the same transitions on scans 253 and 255. Reading down a vertical column, proceeding to its left neighbour, and reading the right leaf first preserves both transitions. English text or a horizontal table heading on the same spread retains its local direction. [Kotō 236](https://dl.ndl.go.jp/pid/1116200/1/236) · [Kotō 240](https://dl.ndl.go.jp/pid/1116200/1/240) · [Shintō 253](https://dl.ndl.go.jp/pid/1116191/1/253) · [Shintō 255](https://dl.ndl.go.jp/pid/1116191/1/255)

| Source method | What it can tell a reader | What the re-examination found |
| --- | --- | --- |
| Fischer, Hartelt and Puppe, line and column reconstruction | Repeated line geometry, local neighbours and book-specific settings distinguish main text, marginalia and other line classes. | On CamStd, Table 3 reports 99.9% pixel segmentation F1 and 100% line-instance F1 over 2,437 lines. Table 4 reports a 97.7% macro-average F1 across text classes and corpora. These measurements end at a line or class. The authors list automatic discovery of the main book layout and handling footnotes as future work in §9. The exact experimental rulebook remains unavailable in the pinned code. [Original, Tables 3 and 4](https://www.mdpi.com/1999-4893/16/3/136) |
| Déjean, relational templates | Repeated geometric relationships nominate a template. Counting pages explained and then removing covered pages can uncover a second layout. | On the existing held folio test, the adapted rule gave up 269 correct folios and recovered none. The inventor's disclosure is a source for what to try. Held original pages decide whether to use it. [Patent and claims](https://patents.google.com/patent/US8719700B2/en) |
| Shafait and colleagues, structural mixtures | Several probabilistic matches can coexist. In their example a two-column gutter was no wider than ordinary word spacing. | Their reported error below 5% measures geometric layout on MARG. A missing separating gap can defeat a distance-only rule even before the text has a semantic owner. [Original eight-page paper](https://www.dfki.de/fileadmin/user_upload/import/4344_2008-IUPR-07Aug_0828.pdf) |
| Wong, Casey and Wahl, and Gao and colleagues | Run-length smoothing identifies local text/image regions. Page-body delimitation estimates the main text area and distinguishes running furniture. | In our leave-one-scan-out margin test, the learned body envelope would clip 22,572 of 270,062 reference body lines. Expanding it to include this page's predicted body rectangles would still clip 2,192. An inherited margin can guide attention. The original image and regions outside it must remain addressable. [Original IBM article](https://bitsavers.org/pdf/ibm/IBM_Journal_of_Research_and_Development/266/ibmrd2606B.pdf) · [Gao author copy](https://www.researchgate.net/publication/221253859_titleA_mixed_approach_to_auto-detection_of_page_bodytitle) |
| Shin and Doermann, and Prieto and colleagues | A page can be classified by resemblance. Sequence decoding uses the preceding and following pages to resolve competing page roles. | The Shin symposium companion occupies PDF pages 169–178. Its measurements belong to that version. Prieto's deed segmentation motivated our Viterbi comparison. With character evidence from the other Fujishiro volume it found 6/6 registered openings in each direction. The transition model alone found zero in each direction. [Shin companion](https://www.umiacs.umd.edu/lamp/meetings/Proceedings/SDIUT99.pdf#page=169) · [Prieto original](https://link.springer.com/article/10.1007/s10044-024-01235-6) |
| PDFMiner line grouping and CompHRDoc structural annotations | Rectangle neighbourhoods can group ordered lines. A separate relation connects the whole paragraph to a heading. | Running the pinned PDFMiner grouping function on the same lines gave 21,355 correct groups. Only 4,168 also had the correct owner. The same distinction held on a separate 1,000-document split. [Upstream implementation](https://github.com/pdfminer/pdfminer.six/blob/20250506/pdfminer/layout.py) · [Authors' data and evaluation](https://github.com/microsoft/CompHRDoc) |

The Japanese text experiment learned character unigram and bigram weights from one volume. It compared each target scan with source section centroids and decoded the ordered scans with transition frequencies from the source. The target contributed OCR and scan order. All target section labels were removed in the independent code replay. A score for an opening required exactly one start at the correct scan, with no extra start under that name. Using only the text attached to rectangles recovered all 486 registered scan labels but also proposed a second Kotō colophon at 238. The original there shows chronological tables on both leaves. With the retained full OCR the duplicate disappeared. A supplied section name can still conceal mixed leaves or a new class outside the training list. [Kotō 238](https://dl.ndl.go.jp/pid/1116200/1/238) · [Replay and source inputs](README.md#replay-the-section-and-paragraph-experiments)

The patent inventory covers 140 original publication records in 104 displayed families. Each family now has a representative publication, its technical question, its related editions and a claim pointer where available. Eighteen families principally concern contents and hierarchy, twelve concern reading order, eight concern paragraph flow and nine concern graphics, captions or notes. The inventory also identifies work on folios, field extraction, quality checks and generated layouts. Across all 27 pinned Git trees, 33,662 tracked paths and the cited implementation blobs were checked. Reading a source file, running an upstream function, and reproducing the authors' original experiment have separate entries. The exact SPIE Shin print and the O’Gorman print remain unresolved. Four of the seed patent's nine non-patent references have exact local prints, and three additional original texts were examined online. [Family map, source hashes and measured results](benchmark/results.json) · [O’Gorman publisher record](https://doi.org/10.1109/34.244677)

The Fischer paper also points directly to historical source editions. For GW5051, Berlin's METS connects all 385 structure links to 190 physical scans. Its ten logical nodes cover the binding, covers, title page and one coarse section among other items. The image server returned HTTP 429 on the first request. The remaining five planned images stayed on the same hold. For GW5056, the Archive supplies the complete 304-scan print and a separate OCR XML. We ran both through the parser. On the same edition the PDF text geometry proposed 1,686 headings, while the OCR-line input proposed zero. Neither count is a measured heading success. Original scans 54 and 176 show a woodcut, marginal text and main text sharing vertical space. A single body margin would conceal their different roles. [Berlin structural record](https://content.staatsbibliothek-berlin.de/dc/PPN799202126.mets.xml) · [Basel original, scan 54](https://archive.org/details/stultiferanauisn00bran/page/n53/mode/1up) · [Scan 176](https://archive.org/details/stultiferanauisn00bran/page/n175/mode/1up)


The authors' PDFFigures2 implementation was compiled at the cited commit and run on 40 conference PDFs. A useful property of its region proposals is that they can include text inside a diagram. On ICML13_6 scan 2, Figure 2, the standalone Koshirai parser found its caption and missed the diagram. The upstream rectangle achieved 0.881 intersection over union. The reverse error appears on NIPS09_1 scan 8, Figure 4. The upstream rectangle absorbed most of the explanatory paragraph above a six-column image montage and achieved 0.611. Koshirai's rectangle achieved 0.929. The paragraph refers to the picture and must remain linked to it even though its pixels lie outside the subject. The public comparator scores the box and the complete caption separately. [Authors' implementation](https://github.com/allenai/pdffigures2/tree/3d7ad46753d4a315cccd1c2bcab398380e88c534) · [Original montage, page 8](https://papers.nips.cc/paper/3655-a-bayesian-model-for-simultaneous-image-clustering-annotation-and-object-segmentation.pdf#page=8) · [Paired results](benchmark/RESULTS.md#scholarly-picture-and-caption-comparison)

## Following a smith index to its printed heading

In the first band of the right-hand index leaf, Kotō prints 15 names on scan 7 and Shintō prints 14 on scan 6. Each number leads to one physical leaf. The entry usually puts the smith’s name first. The index often puts the school, place or title first. In Shintō, for example, the index prints 埋忠明壽 and 416. The numbered right leaf on scan 215 prints 明壽 followed by 埋忠. Reading the whole column and reopening the correct side of the spread resolves the inversion. [Shintō index](https://dl.ndl.go.jp/pid/1116191/1/6) · [Entry](https://dl.ndl.go.jp/pid/1116191/1/215)

The previous release led to one of these 29 named headings. The revised mechanical pass led to all 29. We cropped every selected heading from its hashed original and read the result. The existing rectangles located the names and supplied most folios. When the positioned OCR missed the tiny numerals 二二三, the selected full-page reading preserved them beside the same index name. When an entry used a different byname, the numbered leaf, name and a qualifier in its own paragraph provided the link. The graph preserves the actual OCR strings and the offsets or rectangles behind each decision. This uses the structures that earlier optical passes already recovered. [Kotō index](https://dl.ndl.go.jp/pid/1116200/1/7) · [Measurements and open cases](benchmark/RESULTS.md#following-a-smith-index-to-its-printed-heading)

An earlier replay reproduced all relationship counts on four benchmark editions and 208 further works, covering 8,194 scans. A matching replay establishes reproducibility. A source check establishes whether a reader reaches the correct leaf, paragraph or pictured subject. The 29 destinations above were measured during development. The transfer cohort carries its own denominator.

## Reading a subsection inside a contents column

A Japanese contents column can list several short titles side by side with other type in the same OCR rectangle. The parser keeps the position of each repeated title in that column. It looks for the standalone title on the opening page, then follows the reading direction of the local body. The Japanese edition’s scans 289 and 290 open the subsections on curvature and point shapes. The revised graph attaches 22 and 31 paragraph records to these headings. An index with a printed number offers a second check, the numbered leaf. A title match alone leaves the folio unverified.

The English translation breaks long display headings across lines and starts some definitions with a headword and colon. On scan 67, five paragraph records now point to the complete art-swords heading on scan 65. On scan 130, five records each reach the printed headwords *Ko-maru* and *Yakitsume*. These counts describe the selected relationships. Checking a complete definition requires reading its final line and its neighbor as well.

The transfer check followed four published image URLs from a Metropolitan Museum record and two from a Japanese museum record back to their byte spans. The former graph dropped all six citations during export. The same repair also retains the 2,002 proposed column field groups on 224 Tohoku scans. Each field records the region and learned prior that produced it. The source citation and field-preservation tests have different denominators. [Measurements](benchmark/RESULTS.md#contents-paragraphs-and-published-assets)

## Reading through a page turn

The last name on a right-to-left spread can govern a view at the far right of the next spread. The printed inscription supplies a check on that hypothesis. In Kotō the final entry on scan 189 quotes the signature printed in the first photograph on 190. On 235 there are two leading faces. The name corroborates the final entry on 234, and the bounded image group connects its dated companion. Following either face now reaches the same printed name. [First preceding entry](https://dl.ndl.go.jp/pid/1116200/1/189) · [Paired faces](https://dl.ndl.go.jp/pid/1116200/1/235)

Three of the 36 checked views required a detector rectangle to reach the pictured subject. On Kotō 190 the existing inscription crop covered only part of the photographed surface. On Kotō 44 the lower photograph sits immediately below another view. On Shintō 144 the small diagram at the left has several overlapping detector boxes. A reader can reopen the candidate rectangle and follow the printed entry interval. The graph keeps the original rectangles and their roles. [Kotō stacked views](https://dl.ndl.go.jp/pid/1116200/1/44) · [Shintō drawing](https://dl.ndl.go.jp/pid/1116191/1/144)

A separate test followed two headings between Japanese and English editions of an illustrated reference. A search based on shared words chose an English definition that mentioned the subject in passing. The revised comparison learns repeated title forms by replacing the cited bilingual term in other titles. It then checks for distinct terms on both opening pages. The tested Japanese openings on 289 and 290 led to English scans 77 and 78. The two books organize the same topics at different positions. [Compare saved graphs](README.md#compare-headings-across-editions)

A glossary check compared each headword with the complete set of source lines under it. The source already carried geometry, reading order and reviewed bold spans. Propagating the spans through the edition adapter changed complete definitions from 407 to 459 across 459 entries. On the inspected glossary leaf the change was 38/43 to 43/43. This measures recovery of existing typography evidence. [Benchmark measurements](benchmark/RESULTS.md#reading-through-a-page-turn)

## Testing a page the parser has never seen

Ten new Fujishiro spreads put the continuation rule to a test. It found all 25 printed smith headings and identified the owner of three of ten sampled pictures. The other seven continued a previous entry. On Shintō scan 22 the entry begins two scans earlier. The revised rule follows consecutive printed folios within the dictionary until another name opens and preserves conflicting source assignments. The same ten pictures now reach their printed names. Each public result carries its first verdict and original rectangle. [Entry on scan 20](https://dl.ndl.go.jp/pid/1116191/1/20) · [Picture on scan 22](https://dl.ndl.go.jp/pid/1116191/1/22)

An English plate showed five drawings, five small numerals and overlapping detector boxes. A consecutive row and containment in distinct registered figure rectangles recovered all five links. A Japanese page put four descriptions below four drawings. Each opens with a bullet and runs through four or five vertical columns, ordered right to left. Matching each group to a complete drawing preserved the final line. One guessed point in the evaluation fell in the white gap. Measurements through all four printed drawings supplied the same centres for rescoring both versions. [Counts](benchmark/RESULTS.md#tests-on-previously-unseen-pages)

Supplemental regions carry the identity of the source, scan, coordinate frame, dimensions, render digest and observation method. Five readings completed a set of six labels on one reviewed page. On three adjacent pages 19 of 19 labels reach a drawing or an estimated cell in a larger illustration. A cell retains its parent image so the reader can inspect its estimated boundaries. [Region input](README.md#supplemental-observations)

## A section number can carry more evidence than type size

In a paper with a numbered outline, a tall line can be an equation. On 100 CompHRDoc papers the earlier parser proposed 7,846 headings. It recovered 454 of 1,411 annotated titles and 333 of their parents. Requiring an increasing series of printed numbers and treating isolated height changes as weak evidence reduced the proposals to 1,230. It recovered 888 annotated titles and 742 parents. The same change increased the paragraphs with every line under the annotated section from 1,502 to 5,819 of 9,942. All quantities were scored against the archive after removing its supplied roles and relationships from parser input. [Reproduction and full counts](benchmark/RESULTS.md#transfer-to-a-fresh-original) · [CompHRDoc authors’ archive](https://github.com/microsoft/CompHRDoc)

The six additional Fujishiro originals contained 23 named headings. Every heading and all six sampled view-to-smith assignments matched, including a spread without a new name. On two English plates the twelve printed numerals reached the twelve figures. Three of seven vertical descriptions transferred intact on two Japanese plates. The other four shared a page where a missing marker and a white break through each drawing frustrated the rule. The repair retained the component rectangles and recorded the missing printed opener on its original. All seven now trace through the correct complete columns on replay. [Shintō continuation](https://dl.ndl.go.jp/pid/1116191/1/207) · [Measurements](benchmark/RESULTS.md#transfer-to-a-fresh-original)

## Recovering the folio printed inside a vertical contents column

A Japanese contents column alternates large vertical titles with tiny Arabic numerals set horizontally. The selected OCR retained many titles and dropped the intervening numbers. Counting dark rows inside each existing column recovered short, wide shapes. A local English recognizer read the numeral, and a vertical Japanese recognizer read the title above it. The parser cross-checked the title against the existing column. Five contents pages yielded 145 candidate title-number readings. Six source footer readings independently established the pagination. Reopening the same renders reproduced all 151 region IDs, literals and rectangles. Nine individually checked contents items reached both the right printed page and local heading. [Measurements and scope](benchmark/RESULTS.md#four-benchmark-editions)

One contents item had previously led to another occurrence of the name on scan 376. The source prints 263, and scan 265 shows the bold name at the beginning of a prose column. The graph now preserves the exact title prefix and the remaining characters as separate source spans. Both reference the whole OCR line rectangle. A reader can distinguish a precise text span from a precise glyph crop. English running footers supplied a complementary case. Recognizing the number beside a repeated chapter title located a folio that the source OCR had combined into one line. [Optical input and replay](README.md#reading-contents-and-folio-renders)

A numbered legend can continue through several lines with the other column of the book interleaved in OCR order. Matching the number at the picture edge with a numbered opening and recovering the continuation within that column linked the four complete legends on the inspected English spread. On the Fujishiro spreads the two leaves can instead have different publication roles. Native entry headings, chronology cells, printing notices and order information identify the transitions. A terminal library card and copy mark provide a further witness for a near-empty binding leaf. [Source examples](benchmark/RESULTS.md#four-benchmark-editions)

## Reading a legend across columns

Three further English pages contained seven numbered legends. Six were complete on the first pass. In the seventh, a hyphenated word crossed from the bottom of the left column to the top of the right. The graph kept its first two lines and missed the final three. Requiring a trailing hyphen, a lowercase continuation, aligned caption lines and the next printed figure number recovered the full legend. All seven now have the right lines in the original order. Across 376 scans, this was the only change to the existing figure-to-description target sets. [Machine-readable counts](benchmark/results.json)

## Two interpretations of a missing word

A search for the same date pattern in other works found two different months. The source contexts named different subjects. The parser preserved the gap in the selected edition. Restricting an ambiguity to two meanings requires evidence for each interpretation at that particular position. The graph keeps a source quote and its address with each proposed meaning. [Source results and controlled tests](benchmark/RESULTS.md#missing-words-and-supported-meanings)

## Research source index

The source register covers 140 public patent publications, including 132 with a printed PDF in the replay. Related applications, grants and family publications are counted separately. It also identifies the exact revisions of 27 public code repositories and 18 papers. The source register records the availability and limits of each comparison. [Methods, source fingerprints and results](benchmark/results.json)

### Patent publications

- AR — [AR071136A1](https://patents.google.com/patent/AR071136A1)
- ATE — [ATE530988T1](https://patents.google.com/patent/ATE530988T1)
- AU — [AU2010300317C1](https://patents.google.com/patent/AU2010300317C1/en) · [AU2023210531B1](https://patents.google.com/patent/AU2023210531B1/en) · [AU2023210538A1](https://patents.google.com/patent/AU2023210538A1/en)
- CA — [CA3027038C](https://patents.google.com/patent/CA3027038C/en)
- CN — [CN100568221C](https://patents.google.com/patent/CN100568221C) · [CN102023966B](https://patents.google.com/patent/CN102023966B/en) · [CN102782702B](https://patents.google.com/patent/CN102782702B) · [CN106250830A](https://patents.google.com/patent/CN106250830A) · [CN106980607B](https://patents.google.com/patent/CN106980607B) · [CN110334346B](https://patents.google.com/patent/CN110334346B/en) · [CN111581565B](https://patents.google.com/patent/CN111581565B/en) · [CN113177532B](https://patents.google.com/patent/CN113177532B) · [CN113435449B](https://patents.google.com/patent/CN113435449B) · [CN114239598B](https://patents.google.com/patent/CN114239598B) · [CN115049508A](https://patents.google.com/patent/CN115049508A/en) · [CN115049508B](https://patents.google.com/patent/CN115049508B/en) · [CN115545036A](https://patents.google.com/patent/CN115545036A) · [CN115563940A](https://patents.google.com/patent/CN115563940A) · [CN115880708A](https://patents.google.com/patent/CN115880708A)
- EP — [EP1826683A2](https://patents.google.com/patent/EP1826683A2) · [EP1826683B1](https://patents.google.com/patent/EP1826683B1) · [EP1826684A1](https://patents.google.com/patent/EP1826684A1) · [EP2545495B1](https://patents.google.com/patent/EP2545495B1) · [EP2884425A1](https://patents.google.com/patent/EP2884425A1/en) · [EP2884425B1](https://patents.google.com/patent/EP2884425B1/en) · [EP4028961A1](https://patents.google.com/patent/EP4028961A1/en) · [EP4028961A4](https://patents.google.com/patent/EP4028961A4/en) · [EP4576024A1](https://patents.google.com/patent/EP4576024A1/en)
- JP — [JP2618832B2](https://patents.google.com/patent/JP2618832B2) · [JP3269918B2](https://patents.google.com/patent/JP3269918B2) · [JP3302147B2](https://patents.google.com/patent/JP3302147B2/en) · [JP4717049B2](https://patents.google.com/patent/JP4717049B2) · [JP4756650B2](https://patents.google.com/patent/JP4756650B2) · [JP5005005B2](https://patents.google.com/patent/JP5005005B2) · [JP5144940B2](https://patents.google.com/patent/JP5144940B2) · [JP5536687B2](https://patents.google.com/patent/JP5536687B2) · [JP6141921B2](https://patents.google.com/patent/JP6141921B2/en) · [JP6713141B1](https://patents.google.com/patent/JP6713141B1/en)
- JPH — [JPH06214983A](https://patents.google.com/patent/JPH06214983A)
- KR — [KR101942468B1](https://patents.google.com/patent/KR101942468B1/en)
- US — [US10025979B2](https://patents.google.com/patent/US10025979B2) · [US10049096B2](https://patents.google.com/patent/US10049096B2/en) · [US10095677B1](https://patents.google.com/patent/US10095677B1/en) · [US10635743B2](https://patents.google.com/patent/US10635743B2) · [US10747951B2](https://patents.google.com/patent/US10747951B2) · [US10896290B2](https://patents.google.com/patent/US10896290B2/en) · [US10956659B1](https://patents.google.com/patent/US10956659B1/en) · [US11030387B1](https://patents.google.com/patent/US11030387B1) · [US11176310B2](https://patents.google.com/patent/US11176310B2) · [US11188509B2](https://patents.google.com/patent/US11188509B2/en) · [US11321558B2](https://patents.google.com/patent/US11321558B2/en) · [US11354890B2](https://patents.google.com/patent/US11354890B2/en) · [US11423207B1](https://patents.google.com/patent/US11423207B1/en) · [US11615244B2](https://patents.google.com/patent/US11615244B2/en) · [US12056171B2](https://patents.google.com/patent/US12056171B2/en) · [US12293143B2](https://patents.google.com/patent/US12293143B2) · [US12608357B2](https://patents.google.com/patent/US12608357B2/en) · [US20030208502A1](https://patents.google.com/patent/US20030208502A1) · [US20040013302A1](https://patents.google.com/patent/US20040013302A1/en) · [US20040024780A1](https://patents.google.com/patent/US20040024780A1) · [US20040181749A1](https://patents.google.com/patent/US20040181749A1/en) · [US20060104511A1](https://patents.google.com/patent/US20060104511A1/en) · [US20060155703A1](https://patents.google.com/patent/US20060155703A1) · [US20060156226A1](https://patents.google.com/patent/US20060156226A1) · [US20060248070A1](https://patents.google.com/patent/US20060248070A1) · [US20070196015A1](https://patents.google.com/patent/US20070196015A1) · [US20070198912A1](https://patents.google.com/patent/US20070198912A1/en) · [US20080002234A1](https://patents.google.com/patent/US20080002234A1/en) · [US20080114757A1](https://patents.google.com/patent/US20080114757A1) · [US20090087094A1](https://patents.google.com/patent/US20090087094A1) · [US20090110268A1](https://patents.google.com/patent/US20090110268A1/en) · [US20090144277A1](https://patents.google.com/patent/US20090144277A1) · [US20100198827A1](https://patents.google.com/patent/US20100198827A1) · [US20110099137A1](https://patents.google.com/patent/US20110099137A1/en) · [US20110145701A1](https://patents.google.com/patent/US20110145701A1) · [US20110225490A1](https://patents.google.com/patent/US20110225490A1/en) · [US20110276874A1](https://patents.google.com/patent/US20110276874A1/en) · [US20120159313A1](https://patents.google.com/patent/US20120159313A1) · [US20120197908A1](https://patents.google.com/patent/US20120197908A1) · [US20120278704A1](https://patents.google.com/patent/US20120278704A1) · [US20120320388A1](https://patents.google.com/patent/US20120320388A1/en) · [US20140181124A1](https://patents.google.com/patent/US20140181124A1/en) · [US20140212038A1](https://patents.google.com/patent/US20140212038A1/en) · [US20140258851A1](https://patents.google.com/patent/US20140258851A1) · [US20150169676A1](https://patents.google.com/patent/US20150169676A1) · [US20160188569A1](https://patents.google.com/patent/US20160188569A1) · [US20160335243A1](https://patents.google.com/patent/US20160335243A1) · [US20180330156A1](https://patents.google.com/patent/US20180330156A1) · [US20180373952A1](https://patents.google.com/patent/US20180373952A1) · [US20190278833A1](https://patents.google.com/patent/US20190278833A1) · [US20230004706A1](https://patents.google.com/patent/US20230004706A1) · [US20230021040A1](https://patents.google.com/patent/US20230021040A1/en) · [US20230205800A1](https://patents.google.com/patent/US20230205800A1/en) · [US5434962A](https://patents.google.com/patent/US5434962A) · [US5669007A](https://patents.google.com/patent/US5669007A) · [US7142728B2](https://patents.google.com/patent/US7142728B2/en) · [US7149347B1](https://patents.google.com/patent/US7149347B1/en) · [US7210102B1](https://patents.google.com/patent/US7210102B1) · [US7702673B2](https://patents.google.com/patent/US7702673B2/en) · [US7743327B2](https://patents.google.com/patent/US7743327B2) · [US7797622B2](https://patents.google.com/patent/US7797622B2) · [US7852499B2](https://patents.google.com/patent/US7852499B2) · [US7937653B2](https://patents.google.com/patent/US7937653B2) · [US8023740B2](https://patents.google.com/patent/US8023740B2/en) · [US8156115B1](https://patents.google.com/patent/US8156115B1/en) · [US8156116B2](https://patents.google.com/patent/US8156116B2/en) · [US8260049B2](https://patents.google.com/patent/US8260049B2/en) · [US8302002B2](https://patents.google.com/patent/US8302002B2/en) · [US8514462B2](https://patents.google.com/patent/US8514462B2) · [US8565474B2](https://patents.google.com/patent/US8565474B2/en) · [US8645819B2](https://patents.google.com/patent/US8645819B2/en) · [US8706475B2](https://patents.google.com/patent/US8706475B2) · [US8719700B2](https://patents.google.com/patent/US8719700B2/en) · [US8719702B2](https://patents.google.com/patent/US8719702B2) · [US8843494B1](https://patents.google.com/patent/US8843494B1/en) · [US8861856B2](https://patents.google.com/patent/US8861856B2) · [US8908969B2](https://patents.google.com/patent/US8908969B2/en) · [US8954845B2](https://patents.google.com/patent/US8954845B2/en) · [US9008425B2](https://patents.google.com/patent/US9008425B2/en) · [US9058331B2](https://patents.google.com/patent/US9058331B2/en) · [US9063952B2](https://patents.google.com/patent/US9063952B2/en) · [US9098581B2](https://patents.google.com/patent/US9098581B2) · [US9110868B2](https://patents.google.com/patent/US9110868B2/en) · [US9218701B2](https://patents.google.com/patent/US9218701B2/en) · [US9224041B2](https://patents.google.com/patent/US9224041B2) · [US9292579B2](https://patents.google.com/patent/US9292579B2/en) · [US9396763B2](https://patents.google.com/patent/US9396763B2) · [US9454696B2](https://patents.google.com/patent/US9454696B2) · [US9626738B2](https://patents.google.com/patent/US9626738B2/en) · [US9740692B2](https://patents.google.com/patent/US9740692B2/en) · [US9946690B2](https://patents.google.com/patent/US9946690B2)
- WO — [WO2007018501A1](https://patents.google.com/patent/WO2007018501A1) · [WO2009146039A1](https://patents.google.com/patent/WO2009146039A1) · [WO2013110286A1](https://patents.google.com/patent/WO2013110286A1) · [WO2014005609A1](https://patents.google.com/patent/WO2014005609A1) · [WO2018208412A1](https://patents.google.com/patent/WO2018208412A1) · [WO2021055102A1](https://patents.google.com/patent/WO2021055102A1/en) · [WO2025029688A2](https://patents.google.com/patent/WO2025029688A2/en)

### Public implementations

- [allenai/pdffigures2](https://github.com/allenai/pdffigures2/tree/3d7ad46753d4a315cccd1c2bcab398380e88c534)
- [brandonmpetty/Doxa](https://github.com/brandonmpetty/Doxa/tree/f95c0c04a49287d17f53c7582162ef6278309b6f)
- [cboulanger/chapter-segmentation](https://github.com/cboulanger/chapter-segmentation/tree/c8fc55e7cbfe7cf42d998dfff5409264234e5927)
- [CyberAgentAILab/layout-dm](https://github.com/CyberAgentAILab/layout-dm/tree/873b5eebe4c61862e5c08a10859accf65a168dfd)
- [Data-Scopes/archival-structures](https://github.com/Data-Scopes/archival-structures/tree/da523c331a89ef90bc1316e0448e39b0af19f6c8)
- [datalab-to/marker](https://github.com/datalab-to/marker/tree/9db186d67326f537b9ac900d72e904dc28b4af0c)
- [datalab-to/surya](https://github.com/datalab-to/surya/tree/253888005c21865f0ded5d50872727f2a3b307f1)
- [docling-project/docling](https://github.com/docling-project/docling/tree/01f7db4097b6050e691898d6656b537cbf627540)
- [docling-project/docling-core](https://github.com/docling-project/docling-core/tree/3638cd78043fb0f55c9f899de57695bc23add283)
- [docling-project/docling-parse](https://github.com/docling-project/docling-parse/tree/ecdda46b6f15033f57c80ddfc69ddbb2b3286804)
- [google/or-tools](https://github.com/google/or-tools/tree/bf6d356392ad4230ae55230a2256407aa0de84a8)
- [hmmlearn/hmmlearn](https://github.com/hmmlearn/hmmlearn/tree/e01a10e99df1042e4c1e6b7c822fd292dd37502f)
- [jfma-USTC/HRDoc](https://github.com/jfma-USTC/HRDoc/tree/30c7da59371cd6431d86ec69a919c273137df34f)
- [kotaro-kinoshita/yomitoku](https://github.com/kotaro-kinoshita/yomitoku/tree/6ba6a7843bc96d2dedbfcc63d1808f929eb0c8e5)
- [microsoft/CompHRDoc](https://github.com/microsoft/CompHRDoc/tree/ca0fb394bdf01918f49ce2b61ef1564adb8e8b04)
- [modAL-python/modAL](https://github.com/modAL-python/modAL/tree/bba6f6fd00dbb862b1e09259b78caf6cffa2e755)
- [ndl-lab/ndlkotenocr-lite](https://github.com/ndl-lab/ndlkotenocr-lite/tree/39e076f3807840e44256eb8d0796301192a15b73)
- [ndl-lab/ndlkotenocr_cli](https://github.com/ndl-lab/ndlkotenocr_cli/tree/939cbfaf617eb8fd7e54cf1daeb66fb5a92749ec)
- [OCR4all/LAREX](https://github.com/OCR4all/LAREX/tree/5866d243b6747b76125941f111bf3025de69ca6b)
- [OCR4all/OCR4all](https://github.com/OCR4all/OCR4all/tree/487aeb51c9fe35b6704ef2cdc57603c9daa90e96)
- [opencv/opencv](https://github.com/opencv/opencv/tree/c685c9a222e3bd17ea374d4733f4139b4bd75bb4)
- [opendatalab/MinerU](https://github.com/opendatalab/MinerU/tree/097de7f63f54722c9b805ee1c9a14a0c5b02e078)
- [opendatalab/OmniDocBench](https://github.com/opendatalab/OmniDocBench/tree/baf13e5a009cb3bc7400ab7891b6a05d7fd330b7)
- [PaddlePaddle/PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR/tree/dab3fe35379033fdcb2d0e9572fac0b36c9a9ebf)
- [PaddlePaddle/PaddleX](https://github.com/PaddlePaddle/PaddleX/tree/d4505dd6ae878c7ce73d0d35e5dddd57095e625d)
- [scikit-learn-contrib/hdbscan](https://github.com/scikit-learn-contrib/hdbscan/tree/a70b7b7728159baa37a1200be5fb1ac8289cc284)
- [Transkribus/TranskribusDU](https://github.com/Transkribus/TranskribusDU/tree/9f2fed81672dc222ca52ee4329eac3126b500d21)

### Research papers

- [Line-Level Layout Recognition of Historical Documents with Background Knowledge](https://mdpi-res.com/d_attachment/algorithms/algorithms-16-00136/article_deploy/algorithms-16-00136.pdf)
- [Segmenting large historical notarial manuscripts into multi-page deeds](https://riunet.upv.es/server/api/core/bitstreams/8232a71a-0d0e-4b8b-b571-638370715ab8/content)
- [HRDoc](https://arxiv.org/pdf/2303.13839)
- [Detect-Order-Construct](https://arxiv.org/pdf/2401.11874)
- [LayoutDM](https://openaccess.thecvf.com/content/CVPR2023/papers/Inoue_LayoutDM_Discrete_Diffusion_Model_for_Controllable_Layout_Generation_CVPR_2023_paper.pdf)
- [PDFFigures 2.0](https://ai2-website.s3.amazonaws.com/publications/pdf2.0.pdf)
- [Extracting Figures, Tables, and Captions from Computer Science Papers](https://cdn.aaai.org/ocs/ws/ws0039/10092-46005-1-PB.pdf)
- [Comparing Machine Learning Approaches for Table Recognition in Historical Register Books](https://arxiv.org/pdf/1906.11901)
- [PaddleOCR 3.0 Technical Report](https://arxiv.org/pdf/2507.05595)
- [PaddleOCR-VL](https://arxiv.org/pdf/2510.14528)
- [MinerU](https://arxiv.org/pdf/2409.18839)
- [MinerU2.5](https://arxiv.org/pdf/2509.22186)
- [Docling Technical Report](https://arxiv.org/pdf/2408.09869)
- [SmolDocling: An ultra-compact vision-language model for end-to-end multi-modal document conversion](https://arxiv.org/pdf/2503.11576)
- [OmniDocBench](https://arxiv.org/pdf/2412.07626)
- [modAL](https://arxiv.org/pdf/1805.00979)
- [PatFig](https://openaccess.thecvf.com/content/ICCV2023W/CLVL/papers/Aubakirova_PatFig_Generating_Short_and_Long_Captions_for_Patent_Figures_ICCVW_2023_paper.pdf)
- [Docling: An Efficient Open-Source Toolkit for AI-driven Document Conversion](https://arxiv.org/pdf/2501.17887)

### Use of published methods

Koshirai is published for research. The MIT license on project code permits commercial use. The NDL designations apply to the named historical editions. Dictionary data, model artifacts, annotations, and upstream software retain their individual terms. U.S. copyright distinguishes a method from the protected expression used to explain it. U.S. patent analysis turns on the limitations of an enforceable claim, the acts performed, territory and term. A system can combine independently implemented methods and still practice all limitations of a claim, literally or by equivalents. Research or nonprofit use alone gives no general exemption. The technical comparisons measure parsing behavior. They do not establish patent clearance. [Copyright Office](https://copyright.gov/prereg/help.html) · [35 U.S.C. ` 271](https://uscode.house.gov/us/usc/119-134/t35/s271/) · [Warner-Jenkinson](https://www.loc.gov/item/usrep520017/) · [Madey v. Duke](https://www.law.berkeley.edu/archive/files/Madey.pdf)

## What transferred over ten hours

The ten hourly cohorts covered 2,071 of 2,071 other editions. A separate frozen readback covered 2,075 editions and 82,048 selected scans out of 82,136 catalogued. Independent source questions on the four benchmark editions and 500 annotated scholarly documents supply the semantic tests. Replaying a whole collection establishes the existence and consistency of the reported source paths. Correct ownership and complete paragraphs require comparison with original pages or independent annotations. The release reports both the positive paths and the remaining gaps. [Timed cohorts and exact denominators](benchmark/RESULTS.md#ten-hour-collection-replay)

## Patent claims and Fischer source paragraphs on the frozen parser

The same frozen parser reconstructed 132 patent publications (3,809 printed pages). Compared with the publications’ original-language claim markup, it recovered 1,545 of 2,468 claim openings, 1,041 complete claims and 1,183 of 1,614 explicitly marked dependencies. For US8719700B2 it recovered 20/20 openings, 13/20 complete texts and 18/18 dependencies. [Déjean patent](https://patents.google.com/patent/US8719700B2/en)

In the 304-scan Basel print used in the Fischer research, 6,978 source lines matched their character offsets. With the original DjVu paragraph memberships supplied, 2,406 of 2,558 complete paragraphs and 1,560 of 1,649 multiline paragraphs were preserved. The historical controls in the report also cover blind reconstruction. [Fischer study](https://www.mdpi.com/1999-4893/16/3/136) [Per-publication counts](benchmark/results.json)
