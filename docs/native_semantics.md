# Native Japanese interpretation

Koshirai keeps the Japanese source as the interpretation record. English is a
presentation of supported readings, meanings and bounded relations. Translating
an OCR page into English first would discard distinctions needed for exact term
boundaries, historical spellings and source citations.

## Current behavior

`entry_structure.py` reads printed entry marks, index tabs and bracketed fields.
A complete attested heading or matching printed index can support a name boundary.
There is no generic two-character name split. Era and province fields stay distinct
from smith names. Qualifiers and same-name historical identities can remain unresolved.
Primary and alternate saved OCR passes are separate witnesses; neither silently
rewrites the other. Entry parsing follows patterns inspected in the private library,
with explicit offsets and evidence added for the public application's contract.

`japanese_clauses.py` recognizes a small set of native constructions: mixture,
description, resemblance, presence/absence, parent/child, teacher/student and relative
frequency. Each proposal contains original argument and predicate spans, polarity,
modality, supporting term citations and a clause ID. Conditional constructions,
quotations and unsupported negation scopes abstain. Remaining wording stays visible.
This is a bounded grammar, not complete Japanese semantic parsing.

Presence proposals also recognize `よく` before a supported predicate and the
voiced continuative `づき`. Their original characters remain in the cue span.
English reports presence only; the qualifier's degree is not translated.

`results.jsonl` exposes these records in `japanese_interpretations`.
`interpretations.jsonl` makes the same units convenient to inspect after a folder
scan. English remains null when an argument lacks a supported gloss or reading.
Even a populated English field is a rule proposal, not an accepted translation.
For example, the synthetic control `小沸が見られない。` preserves negative polarity.
The double-negative control `小沸がないこともない。` stays unresolved.

A narrowly overlapping duplicate OCR detection can share one primary mention;
its original witness remains attached. Repeated same-term occurrences inside one
native region are kept separate because whole-line geometry cannot align them safely.
Dictionary romanization now selects a named scheme, so cache serialization cannot
silently change a long vowel.

## Added source facts and evaluated limits

Eight additional bilingual facts cover `広直刃`, `中直刃`, `細直刃`, `互の目`,
`互の目乱れ`, `片落ち互の目`, `三本杉` and `互の目丁子`. These extend the ten grain
mappings. Japanese and English page locators, hashes and review status accompany
each bounded fact. Related editions are not independent witnesses to historical truth.

The [release receipt](../benchmarks/native_semantics_evaluation.json) records:

- Fifteen image-reviewed entry cases on six fresh private pages. Eleven reference
  names have recoverable primary heading boundaries. Four cases require abstention
  or further character/structure review. This is an inspected development sample.
- Twelve native OCR lines with fifteen reference relationships in the closed relation
  scope. Eight were recovered, none were added incorrectly against those references,
  and seven were missed. Richer descriptions are outside that denominator.
- The earlier pilot's 37/37 complete-term English selections and two withheld nested
  controls remain intact. This measures selected lookup occurrences, not English accuracy.
- Five installed public scans, 336 idempotently imported observations, ten independent
  workflow smoke frames and 135 passing tests. Eleven optional BERT integrations were skipped.

Private images and prose remain outside the release. Reviews are provisional AI
source-image checks. No human-expert English accuracy or general OCR error rate is claimed.
The [benchmark guide](../benchmarks/README.md) explains the frozen50 counting repair
and preserves the original failed threshold result.

## Which model belongs where

Use saved OCR when its relevant complete spellings survive. Inspect image crops
when strokes, missing characters or reading order are uncertain. More OCR cannot
repair a semantic boundary rule. Qwen is limited to that character inspection role.

BERT and Jev can help rank supported roles and meanings. They do not establish
historical identities. A frontier model can propose clause relationships and a final
English rendering, but must be measured on identical Japanese evidence before it
replaces the local method. Neither Astra nor Sol has a demonstrated win in this release.

## Optional paired frontier experiment

`benchmarks/evaluate_frontier.py` prepares and runs the same bounded inputs through
`gpt-6-astra` and `gpt-6.1-sol`. It is separate from ordinary parsing. Twelve private
cases were prepared; the live comparison is pending a configured API credential.
No model calls or model accuracy scores are represented as completed.

Create an external JSON list of cases. Each case needs a unique `id`, native `text`
(up to 1,200 codepoints), and `source.source_sha256`. For evaluation, provide
`reference_mentions` with literal/start/end/category, and `reference_claims` with
relation, argument spans, polarity and modality. Freeze those references before
looking at model output. Review whether the passages may be sent to the provider.

```sh
python3 -B benchmarks/evaluate_frontier.py prepare \
  --cases /external/cases.json --prepared /external/prepared.json \
  --output /external/plan.json
```

Inspect the prepared text, candidate senses and cost reservation. Configure
`OPENAI_API_KEY` in the environment. The example below allows at most 24 calls
and an $8 conservative reservation, not a claimed bill:

```sh
python3 -B benchmarks/evaluate_frontier.py run \
  --cases /external/cases.json --prepared /external/prepared.json \
  --output /external/model-results --max-calls 24 --max-cost-usd 8
python3 -B benchmarks/evaluate_frontier.py score \
  --cases /external/cases.json --prepared /external/prepared.json \
  --output /external/model-results
```

Prepared inputs omit reference answers and selector scores. Both models receive
identical Japanese text, source choices and instructions. Responses use strict JSON
with closed candidate IDs. Validation checks exact offsets, nonoverlap, argument
categories and clause boundaries. It cannot establish semantic or English truth.
An English review queue remains explicitly unscored until independently reviewed.

Requests use medium reasoning and 4,096 output tokens by default. The runner records
attempts before transmission, verifies replay hashes and does not retry existing
receipts automatically. Unknown usage stays unknown after a failed request. The
cost reservation uses pinned rates documented in the runner; check current pricing
before a later run. Missing or failed responses remain misses in the comparison.
The supplied API is called with `store=false`; this is not a claim of zero provider
retention under every account policy.

## Method comparisons

| Approach | Outcome | Release status |
| --- | --- | --- |
| General dictionary lookup | Useful general meanings; cannot itself distinguish every sword role or complete name. | Lexical comparison retained. |
| Exact source matching | Retrieves attested expressions; source inclusion alone can confuse a smith with a school. | `exact` comparison retained. |
| Source-priority selection | Uses complete boundaries, source evidence and explicit categories. Conservative image-text selections reduce coverage. | Default `contextual` profile. |
| Earlier custom feature/weighted rankers | Did not establish the required general semantic accuracy. | Executable rankers retired; historical evaluation evidence retained. |
| Frozen Japanese BERT plus trained linear role head | Uses surrounding text to select supported roles. Reproducible parameters and real CPU inference verified. Short headings and rare roles still cause errors. | Optional `bert` profile. |
| Attention residual adapters | Did not improve validation macro accuracy over the frozen encoder. | Experiment retained privately; unused adapter code is excluded. |
| Jev candidate-only choice | Combined role and reading ambiguity into one distribution. It abstained on the tested terse heading. | Superseded by the separated questions. |
| Jev role choice, candidate choice and support judgment | Keeps role certainty separate from pronunciation certainty. Closed-set validation prevents invented candidates. More conservative than BERT in this trial. | Optional `jev` profile, live or offline replay. |

Qwen vision has a separate, restricted character-stroke review role. It is not the
semantic judge and does not run automatically in these scan profiles. NDLOCR-Lite
supplies literal characters and native regions. Layout rules select entry/caption
relationships independently of the semantic classifier.

## Earlier 50-page comparison

The previous boundary repair recovered 61 complete groups with 20 rejections and
264 misses: 75.3% precision and 18.8% recall. The paired previous default recovers
56, with 16 rejections and 269 misses. This is a coverage gain with a precision
cost, not a universal improvement. Source images and raw OCR hashes match on all
50 pages. No new OCR or hosted model call was needed for this comparison.

The first boundary pass failed the declared 75% precision threshold. It admitted
calendar words as smiths through broader punctuation rules and treated a noun
plus a particle as an inflection. The repair restores conservative name boundaries
and narrows the technical boundary cue. Failed counts remain in the
[boundary evidence](../benchmarks/boundary_evaluation.json).

Ten image-reviewed bilingual grain-pattern mappings also repair missing English
glosses. In the private retained-OCR regression, mappings alone still selected
only 1/37 complete body-text occurrences. With the boundary repair, the parser
selects 37/37 and withholds both smaller terms inside unmapped size compounds.
These occurrences were purposively retrieved and already inspected. They do not
measure blind recall, OCR character accuracy, or independent expert translation.
The two editions are witnesses to one work, not independent corroboration.

For example, public frame `ndl-1116191-0071` contains `丁子足長く入る` and
`鋩子は小丸`. The parser now selects the complete `丁子足` and `小丸` spans,
with the cited meanings “clove-shaped temper legs” and “small rounded tip return.”
Their PrimaryReference glossary citations are printed pages 337 and 342,
locators `i358_glossary_line_035` and `i363_glossary_line_037`. The raw OCR stays
unchanged. The same frame's `彫物を以て` now yields “blade carving,” with its
page 339 glossary citation. Full source hashes and alternatives accompany each
selection in the frozen predictions.

Remaining new benchmark rejections include `代作` on `ndl-1116191-0083`, and
`太刀` and `刄文` on `ndl-1116200-0051`. The reference requires the complete
literal, category and location to agree. A supported dictionary meaning alone
does not make these benchmark selections correct. All 20 rejections and 264
misses remain in the comparison; no reference was changed to improve the score.

The older comparisons below remain historical evidence. Their executable optional
profiles retain their own behavior and limitations.

The same public-domain original pages, native OCR and provisional reference rules
support these complete sword-group comparisons. They concern declared text regions,
not every expression in every frame. Category, spelling and geometry must match.

| Method | Matches | Rejections | Misses | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original source-priority snapshot | 55 | 10 | 270 | 84.6% | 16.9% |
| Updated derived library, source priority | 56 | 16 | 269 | 77.8% | 17.2% |
| BERT | 51 | 11 | 274 | 82.3% | 15.7% |
| Jev | 30 | 4 | 295 | 88.2% | 9.2% |

Jev's higher selection precision comes with lower recall. The original source-only
snapshot also outperforms later methods on some measures. No universal improvement
is claimed. Benchmark rejections include location and spelling-form disagreements;
they are not automatically established false meanings. References are provisional
AI annotations. These exposed pages are development/regression evidence.

On 178 already recovered targets, source priority selects 58 with 43 matches,
BERT selects 131 with 130 matches, and Jev selects 106 with 100 matches. That is
conditional role selection with different abstention rates, not end-to-end OCR accuracy.
Independent expert English-meaning accuracy remains unmeasured.

## BERT training and evaluation

The `bert` profile adds a genuine Japanese BERT context encoder and a trained
role classifier. It separates supported smith, school, tradition, place, technical
term, measurement, person, clan, date, ordinary-language and unresolved categories.
It does not establish historical identity or settle every competing pronunciation.

| Input | Selected complete expression | Role |
| --- | --- | --- |
| ◇信房一文字 | 信房 / 一文字 | smith / school |
| 一文字派に属する刀工。 | 一文字派 | school |
| 一文字助真が鍛えた刀。 | 一文字助真 | smith |
| 備前伝の作風。 | 備前伝 | tradition |
| 備前国に住む。 | 備前 | place |
| 刀工兼元が打った刀。 | 兼元 | smith |
| 兼元派に学んだ鍛冶。 | 兼元派 | school |

These are reproducible integration examples. They are not an independent expert
translation test. Names, role evidence, source spelling and original OCR remain
separate. A complete cited smith name owns its nested school prefix and given name.

### What runs

The encoder is [Tohoku NLP's character-based Japanese BERT v3](https://huggingface.co/tohoku-nlp/bert-base-japanese-char-v3),
pinned to `ccddee593a9e03a589ae1feedcd4d1eb06d6ba02`. Inference verifies local
encoder files and the packaged classifier head. It does not download models.
The encoder stays frozen. A trained linear head uses the contextual CLS vector,
target-span mean and surrounding-context mean: 2,304 input features.

The head predicts a role distribution. Selection requires a top model score of
at least 0.65, a margin of 0.15, and an existing supported candidate for that role.
Unsupported or uncertain choices abstain. Source priority orders candidates within
the chosen role. Competing readings and English senses remain visible through
`sense_state` and alternatives. Printed quantities with units use their deterministic
measurement interpretation. Scores are not calibrated correctness probabilities.

The semantic library also gains 51 cited assertions: school/tradition mappings and
four complete personal names. Explicit the primary private reference headings support the main mappings.
Bare Ichimonji and Ohara additionally require a literal/romanized source bridge.
Suffix groups retain their printed stem and derivation without inventing readings.
All selected the primary private reference payload hashes are checked during rebuilding. These source
facts are retrieval evidence, not classifier training labels.

### Training and observed limits

The frozen [training data](../benchmarks/bert_training.json.gz) contains recovered
native OCR contexts paired with provisional source-only AI role annotations.
Original scans and references come from the existing public-domain Fujishiro cohort.
Source pages are split by a fixed hash into training, validation and test partitions.
Identical source contexts crossing partitions are excluded. Synthetic teaching
examples have separately identified origins and template splits. Artificial heading
combinations teach grammar and assert no historical relationships.

Training uses seed 106. Validation macro accuracy selects epoch 30. Test observations
from earlier trials informed development, so these partitions now provide regression
evidence. They are not a fresh blind test. Pretraining exposure is unaudited.

The raw role classifier matches 169 of 178 source test annotations, or 94.9%.
That result is conditional on supplying an already recovered target and its location.
It is not OCR, term-boundary, translation, or complete-page accuracy. Ordinary-language
examples account for 112 of those 178 targets. School recognition remains weak:
2 of 4 source test school labels match. There are no source tradition test labels.
Synthetic tradition tests match 10 of 10; synthetic school tests match 14 of 28.
No human expert labels or independent English-meaning accuracy measurements exist.

On those same 178 recovered targets, evidence-constrained BERT selects 131 roles:
130 match and 1 disagrees, with 47 abstentions. Source priority selects 58:
43 match and 15 disagree, with 120 abstentions. The methods cover different subsets.
Their 99.2% and 74.1% selection precision must not be described as complete-system accuracy.

An attention-adapter experiment failed to improve validation macro accuracy.
Its negative results remain in the local research receipts. The shipped implementation
uses the smaller frozen-encoder method; it contains no unused adapter execution path.

### End-to-end 50-page comparison

All 50 original scans completed. Original reference text, geometry matching and
categories remain unchanged. Complete sword-group results include technical terms,
smiths, schools, traditions and measurements in the declared regions.

| Method | Matches | Rejections | Misses | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original source-priority release | 55 | 10 | 270 | 84.6% | 16.9% |
| Updated library, source priority | 56 | 16 | 269 | 77.8% | 17.2% |
| Updated library, BERT | 51 | 11 | 274 | 82.3% | 15.7% |

BERT is more selective than the updated source-only method. It rejects more wrong
selections and misses additional valid terms. It does not beat the original release
on every measure. The default source-priority profile remains available, and BERT
must be explicitly selected. No universal OCR or semantic superiority is claimed.

Rejection is a benchmark outcome, not expert proof of a false meaning. Some correct
visible terms fail the original geometry rule or character-form comparison. Neither
reference disagreements nor genuine classifier mistakes are erased. Review the
[full report](../benchmarks/bert_evaluation.json), including per-page errors and
per-category confusion. The original release evidence remains unchanged. Public prediction exports omit
only machine-local `source_fields.crop` cache paths. Source hashes, text, geometry,
candidates and decisions remain intact. Recomputed scores equal the original scores.

Layout recovers 33 of 40 resolvable image links, with 2 rejected links: 94.3% precision
and 82.5% recall. It locates 41 of 47 target panels. These remain layout proposals,
independent of the BERT classifier. This is target-panel evidence, not a whole-frame census.

The installed-package CPU trial passes with real encoder inference. Dependencies
were reused in that trial; it is not evidence of a fresh dependency installation.
All 76 behavior tests pass with BERT integration enabled. A separate training run
with fresh feature extraction reproduced the exact classifier parameter hash on
the same host. This does not establish bit-identical training across other hardware.

### Reproduce

Install with `sh setup.sh --install-ocr --install-bert`. Select
`scan --semantic-profile bert`. See the [researcher guide](researcher_guide.md) for
CPU/GPU configuration and external data paths.

Train from the public frozen data and a verified encoder:

```sh
python3 -B benchmarks/train_bert.py --dataset benchmarks/bert_training.json.gz \
  --base /external/bert --output /external/reproduced-training --device cpu
```

The output contains the head, hashes, split metrics and decisions. Compare candidates
with `benchmarks/evaluate_bert.py`. Reproduce page scoring by decompressing
`bert_predictions.jsonl.gz` or `bert_source_priority_predictions.jsonl.gz` into an
external `predictions.jsonl`, then use `evaluate_semantics.py --score-only` with the
original references and a manifest carrying the same page identifiers.

[Jev research](native_semantics.md#jev-configuration-and-evaluation) describes the subsequently implemented hosted decision option. Jev is excluded
from this historical BERT measurement and has its own report.

## Jev configuration and evaluation

Jev is TypeSafe's hosted decision model. Koshirai implements the official
[Choice contract](https://docs.typesafe.ai/primitives/choice) and
[System One API](https://docs.typesafe.ai/api/system-one) using Python's standard library.
No vendor skill, router, SDK or background service is installed.

Select `--semantic-profile jev` and set `TYPESAFE_API_KEY` in the process environment.
Do not put the credential in request JSON, the repository, or benchmark files.
The existing local credential was used for authenticated model discovery and live tests.
The default profile remains `contextual`; no hosted call starts under that profile.

### Decisions and constraints

Each complete candidate span gets three independent questions in one request:

1. Which supported semantic role fits: smith, school, tradition, place, or another available role?
2. Which existing cited library candidate fits the meaning and reading?
3. Does this context contain sufficient evidence for a supplied interpretation?

The adapter sends at most 72 characters on each side, the target, and short candidate
facts with pseudonymous citations. It sends no private reference book passages or scans.
The source text is data, not instructions. Responses must match the declared question
and option identifiers. Code validates finite distributions, sums, chosen maxima and
the separate support judgment. Unsupported identifiers cannot create new meanings.
A role selection does not establish a specific person's identity.

Selection requires role probability at least 0.75, a top-to-next margin at least 0.20,
and support score at least 0.75. Candidate-sense selection has its own probability and
margin checks. A role can be selected while competing readings remain unresolved.
Printed measurements retain deterministic quantity/unit interpretation.
Unconfirmed image-text boundaries remain candidates rather than primary selections.

The provider's [confidence documentation](https://docs.typesafe.ai/confidence) distinguishes
confidence from top-option probability. Koshirai does not claim these outputs are
calibrated correctness probabilities on historical Japanese.

### Model, caching and failures

The account exposes `jev-latest` and `jev-preview` aliases. Evaluation uses
`jev-latest` with registry release `2026-10-22T02:00:00+00:00`. This is not an
immutable downloadable checkpoint. The adapter queries authenticated model metadata,
records the release identity and rejects a configured revision mismatch. Live
results may change across provider releases. Frozen responses support exact replay.

Caches bind context, candidate evidence, instructions, adapter version and model
release. They contain decisions, checksums and usage, never credentials. Connection,
rate-limit and selected server failures have three bounded attempts. Authentication,
schema and validation failures remain explicit. There is no silent source-only fallback
when an explicitly requested hosted call fails.

Import the published response cache for offline replay:

```sh
python3 -B -m kanji_translator.jev_context \
  --import-cache benchmarks/jev_decisions.jsonl.gz --target /external/jev-cache
```

Use an external configuration:

```json
{
  "semantic_config": {
    "profile": "jev",
    "jev_cache_dir": "/external/jev-cache",
    "jev_model": "jev-latest",
    "jev_revision": "2026-10-22T02:00:00+00:00",
    "jev_replay_only": true
  }
}
```

Missing cache entries fail explicitly. Offline mode makes no network calls and needs
no key. For live mode, omit `jev_replay_only`; keep the model revision if reproducing
this provider release. `jev_key_env` can select another credential variable name.

### Measured outcome

On 178 recovered source targets, Jev selects 106: 100 match provisional role labels,
6 disagree, and 72 abstain. Selection precision is 94.3%, covering 59.6% of targets.
BERT selects 131 with 130 matches and 1 disagreement. Source priority selects 58
with 43 matches and 15 disagreements. Different coverage prevents treating those
precision values as complete-system accuracy. The targets and labels are already
exposed development/regression evidence, not expert truth or a fresh blind test.

All 50 original Fujishiro scans complete under Jev. Complete sword groups have
30 matches, 4 benchmark rejections and 295 misses: 88.2% precision and 9.2% recall.
Jev is more conservative and misses more terms than BERT or source priority.
It abstains on some terse headings, including the tested ambiguous unspaced heading.
The hosted option is useful to compare and review; it does not establish universal
semantic or English-translation superiority. The local BERT option performs better
on recovered-target selection in this experiment.

See [the complete Jev report](../benchmarks/jev_evaluation.json),
[all approaches tried](native_semantics.md#method-comparisons), and the [researcher guide](researcher_guide.md).
