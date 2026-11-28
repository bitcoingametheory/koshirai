# **Universal book layout parser: learning the grammar of typesetting**

Original project brief. The following text records the starting hypotheses, example technologies, and proposed comparisons. The [method history and measured results](benchmark/RESULTS.md) give the evidence obtained. The [parser manual](README.md) describes the released implementation. Tracking parameters and decorative web icons have been removed.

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
