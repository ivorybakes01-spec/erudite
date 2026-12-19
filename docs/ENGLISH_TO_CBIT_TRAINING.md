# Supervised English-to-CBit translator

For the reviewed meaning/format rules and the planned source-span pointer
contract, see the [CBIT Translation Rulebook](CBIT_RULEBOOK.md). Use it when
reviewing pairs or changing the corpus generator.

The experimental translator learns from paired examples: an English sentence
and its CBit fields. A shared bidirectional GRU encodes English bytes, then
five independent character decoders generate subject, predicate, object,
fourth component, and modifier. Each head attends to the encoded input at every
output step and mixes character generation with a source-byte copy distribution.
This gives it a learned way to reuse names and role values from the sentence.
Because it emits bytes instead of choosing from a fixed label list, it can spell
values absent from training, though that does not guarantee correct copying. The
slot predictions are checked by the
translator contract and returned as a **candidate for human review**. They are
not asserted into Erudite's knowledge.

## Current corpus

`data/english_to_cbit_corpus/pairs.jsonl` contains **181,558 paired examples**
across 30,000 complete semantic-frame groups:

- 145,838 train rows
- 18,395 validation rows
- 17,325 held-out test rows

The generator also writes `data1/pairs.jsonl` and `data2/pairs.jsonl` beneath
the corpus directory. Training uses a three-phase curriculum: it trains on
Data1, carries those weights into Data2, then carries the updated weights back
to Data1 for a replay pass. Data1 holds the established sentence patterns;
Data2 holds the added verb families and structures such as passive,
intransitive, property, and locative sentences. The combined corpus remains
the source for held-out evaluation and the predicate verifier.

The corpus generator is `eru.neural.generate_cbit_training_data` (generated
with `--max-groups 30000`). It now includes active and passive transitive
sentences, intransitive events, explicit property statements, locative
statements, recipient/source roles, and tense variants. These examples cover
different sentence structures rather than only adding more names and object
combinations. Paraphrases and tense variants of the same argument frame stay
in the same split. The generator also ensures that
ordinary output symbols in validation and test targets occur in training.
Predicate contrasts with matching participants and roles are also grouped
together for `GIVE`/`SEND`/`SHOW`/`OFFER`, `BORROW`/`RECEIVE`/`TAKE`, and
`OPEN`/`CLOSE`. This avoids putting an otherwise identical frame with a
different predicate into another split. Generate the revised corpus beside
the current corpus without overwriting it:

```bash
.venv/bin/python -m eru.neural.generate_cbit_training_data \
  --output data/english_to_cbit_corpus_predicate_grouped/pairs.jsonl \
  --max-groups 30000
```

The revised corpus is an explicit alternate dataset; it does not replace the
default corpus or any existing checkpoint.
Data2 also includes 628 controlled participant-copy examples built from 157
synthetic names. All examples for a name stay in one split; 13 names are held
out for copy evaluation, and four additional names appear only in the separate
challenge set. These examples teach string copying, not facts about those names.

This is **controlled synthetic supervision**, not 199,393 independently authored
or verified examples. The mappings were written into the generator and the
surface forms come from its bounded templates. Results measure how well the
model learns and recombines those templates. They do not show broad English
understanding, factual knowledge, or correct handling of constructions outside
the corpus. Sentence truth is not part of these translation labels.

## Generate, train, and translate

From the project directory, regenerate the corpus if you change its rules:

```bash
.venv/bin/python -m eru.neural.generate_cbit_training_data --max-groups 30000
```

Train the shared encoder and five character-generating heads, then evaluate on the held-out
test split:

```bash
.venv/bin/python -m eru.neural.cbit_supervised_translation
```

Translate with the resulting checkpoint:

```bash
.venv/bin/python -m eru.neural.cbit_supervised_translation \
  --translate "Taylor is reading the manual now."
```

Run the separate challenge suite against the saved checkpoints:

```bash
.venv/bin/python -m eru.neural.cbit_supervised_translation --evaluate-challenge
```

The byte-level checkpoint at `eru/neural/checkpoints/english_to_cbit.pt` must
be retrained after changing this corpus. The default training command runs one
epoch in each curriculum phase with batch size 128. Increase `--epochs` to
train longer; it applies separately to all three phases. A checkpoint is
saved after each completed phase, so completed work survives an interruption.
The prior fixed-label model is
kept at `eru/neural/checkpoints/english_to_cbit_closed_set.pt`; known-vocabulary
inputs use that checkpoint as a compatibility fallback. Training uses the full
corpus.

Training also fits a separate bag-of-words predicate verifier from the same
training split, selecting its checkpoint on validation loss. For known-vocabulary
inputs, inference uses the fixed-label compatibility checkpoint until the
byte-level generator has been trained enough to replace it. A matching
deterministic context rule can produce a separately tagged `INFERRED_CONTEXT`
proposal; this is outside the neural model and is not a training label. If no
rule applies, the translator still shows its neural candidate, reports unknown
words, and marks the output for review. If a valid five-head candidate's
predicate disagrees with the verifier, the result keeps both readings and is
marked `ABSTAINED_PREDICATE_DISAGREEMENT`; it is never silently rewritten.
The verifier's score is a model score, not calibrated confidence. Agreement
does not prove a translation is correct, so matching candidates remain marked
for human review.

The `--evaluate-challenge` command bypasses the compatibility model, context
inference, and predicate verifier so its score measures the byte-level neural
translator itself. The full command's held-out exact-match metric also uses
the byte-level model directly.

The active checkpoint has not yet been trained on the newly added participant-copy
examples. On the expanded challenge file, it scored 5/24 (20.8%) exact with the
raw neural heads. A small held-out copy check got the unfamiliar participant
slot right on 52/52 rows after the translator's explicit surface-copy rule,
but got 0/52 complete CBit frames exactly right. This shows that copying a new
name alone does not solve unfamiliar predicates, objects, or modifiers. The
earlier 77/100 held-out result was from a fixed sample of the prior corpus and
should not be compared directly with the regenerated split. The challenge set
is diagnostic, not a broad accuracy estimate.

The hand-authored challenge set is kept separately in
`data/english_to_cbit_challenge/challenge.jsonl`. It contains 24 supported
challenge sentences and 3 out-of-coverage inputs expected to surface an
uncertainty warning. The old fixed-label compatibility checkpoint scored
8/20 (40%) exact on the original 20 supported challenges. Each OOV challenge is
attempted while its unknown words are reported. This small set is diagnostic,
not a broad accuracy estimate.
The verifier's held-out validation predicate accuracy was 83.7% on the
generated validation split, which does not establish its general reliability.

### Context based lexical inferences

The byte-level heads can now spell values outside the training label set, but
that does not guarantee they will spell an unfamiliar input correctly or know
its meaning. A separate deterministic rule layer can make a small, inspectable
type inference from an unknown word's context. For example, `zindle barked` matches
a reviewed rule that proposes `ZINDLE IS_A ANIMAL`. The result is tagged
`INFERRED`, includes the cue, rule name, and heuristic score, and is not direct
evidence that the claim is true. The initial rules cover a short list of animal
vocalizations and common verb-object expectations; they are intentionally not
a general English meaning engine.

In Python, `CBitTranslationCandidate.contextual_inferences` exposes these
proposals. `EnglishToCBitTranslator.record_contextual_inferences(candidate,
workspace)` stores them as SemanticCore derivations. The conclusion assesses as
`INFERRED` and has no direct supporting evidence. The command line translation
path shows the same tag and provenance.

## Add or change supervision

For large generated expansions, edit the explicit frame lexicons and sentence
templates in `eru/neural/generate_cbit_training_data.py`, regenerate with a
larger `--max-groups` value, and retrain. Targets should directly encode the
sentence's CBit translation; do not add inferred facts that require reasoning
beyond what the sentence says. Add useful language forms and combinations
rather than copied duplicates. Keep paraphrases and minimal variants in one
group so they stay in one split, and keep challenge examples outside training.
For manually reviewed pairs, use JSONL records with these fields:

```json
{"id":"example-1","split":"train","group_id":"frame-1","english":"Alice read a book.","target":"ACT:\nASSERTION\n\nCBITS:\nSUBJECT=ALICE\nPREDICATE=READ\nOBJECT=BOOK\nFOURTH=NOTAPPLICABLEPARTCBIT\nMODIFIER=NOTAPPLICABLEPARTCBIT"}
```

The target must have `ACT:` and `CBITS:` sections. Each CBit is represented by
five separate lines in fixed order: `SUBJECT`, `PREDICATE`, `OBJECT`, `FOURTH`,
and `MODIFIER`. Put `NOTAPPLICABLEPARTCBIT` in `FOURTH` or `MODIFIER` when that
slot does not apply. For example:

```text
ACT:
ASSERTION

CBITS:
SUBJECT=ALICE
PREDICATE=READ
OBJECT=BOOK
FOURTH=NOTAPPLICABLEPARTCBIT
MODIFIER=PAST
```

Targets must pass `parse_translator_output`. Use `train`, `val`, or `test` splits. Keep related
minimal examples together with one `group_id` so near-duplicates cannot leak
across splits. Manually review labels and roles for semantic consistency before
adding them. The current output contract does not yet encode every semantic-core
field (for example, arbitrary quantifier scope); do not label unsupported
distinctions as though they were represented in the CBit output.

This model is a separate experiment. The normal interactive parser/runtime is
not routed through it.

## Token-span pointer and multi-frame model

The first pointer implementation is separate from the byte-generating model
above. Its source encoder reads tokens with byte-based character features;
subject, object, and fourth-value heads predict start and end token positions.
It classifies `ACT`, canonical predicates, fourth roles, and modifiers. A
pairwise head predicts typed connections (`CONTENT`, `RELATIVE`,
`COORDINATION`, and initial placeholders for `CAUSE`, `CONDITION`, and `TIME`)
between up to four frames. For a relative clause, it also predicts the target
argument slot. Frame numbers are local positions in the output. The model does
not generate persistent CBit IDs.

The original controlled structural dataset has 72 multi-frame rows in
`data/english_to_cbit_pointer/pairs.jsonl`. The separate
`data/english_to_cbit_pointer/pairs_property_v1.jsonl` expands those cases to
96 rows by adding 24 controlled three-frame examples for `SIZE` and
`MATERIAL`, with `PROPERTY_OF` links to the modified object. Generate it to
this separate path so the original 72-row file remains untouched:

```bash
.venv/bin/python -m eru.neural.cbit_pointer \
  --generate-multiframe-data \
  --multiframe-data data/english_to_cbit_pointer/pairs_property_v1.jsonl
```

The user-reviewed `DEPICTS` analysis for “map of the ravine” adds a second
relation frame linked to the event object's `MAP` endpoint. The expanded
`pairs_structured_v2.jsonl` contains the original 72 rows, the 24 property
rows, and 24 map-relation rows (120 total). It is separately generated and
keeps the previous data files unchanged:

```bash
.venv/bin/python -m eru.neural.cbit_pointer \
  --generate-multiframe-data \
  --multiframe-data data/english_to_cbit_pointer/pairs_structured_v2.jsonl
```

The pointer CLI defaults to the revised predicate-grouped corpus and the
best current checkpoint at
`eru/neural/checkpoints/english_to_cbit_pointer_predicate_grouped_120k.pt`.
The earlier `english_to_cbit_pointer.pt` checkpoint is retained as a baseline.
The property and relation labels are absent from the original checkpoint; do
not use it to claim these frames can already be predicted. The property-aware
v1 checkpoint remains at
`eru/neural/checkpoints/english_to_cbit_pointer_property_v1.pt`. Training
with v2 writes a different candidate checkpoint, and remains a separate,
explicit step:

```bash
.venv/bin/python -m eru.neural.cbit_pointer \
  --multiframe-data data/english_to_cbit_pointer/pairs_structured_v2.jsonl \
  --checkpoint eru/neural/checkpoints/english_to_cbit_pointer_structured_v2.pt \
  --epochs 3
```

The existing default and v1 inference checkpoints are not overwritten by this
command.
Translate with the default checkpoint using:

```bash
.venv/bin/python -m eru.neural.cbit_pointer \
  --translate "Avery saw the dog that chased the cat."
```

For a UTF-8 document, use `--translate-file` to split paragraphs into
sentence-sized inputs and emit one JSON object per line:

```bash
.venv/bin/python -m eru.neural.cbit_pointer \
  --translate-file article.txt > article-candidates.jsonl
```

Each row contains the sentence, its model candidate, and
`"review_status":"pending"`. Sentence splitting is punctuation-based and can
mis-handle abbreviations or complex quoted text. It does not split a long
sentence into clauses, resolve coreference, or make the model article-aware.
The output is a review queue, not a validated translation; the model must not
be run once on an entire article and treated as having translated it.

The data combines the existing single-frame corpus with the small multi-frame
set, and oversamples multi-frame examples during training so the connection
head sees positive links. This is an initial model/data path, not evidence of
reliable longer-sentence translation. The current decoder does not yet resolve
frame positions into persistent SemanticCore IDs, track coreference across
mentions, or support more than four frames. Add attachment-sensitive minimal
pairs and measure frame, copied span, link-type, endpoint, and whole-output
accuracy before relying on it.

### Predicate-grouped pointer checkpoint candidate

The revised predicate-grouped corpus is an alternate to the default corpus.
The selected checkpoint was trained for three epochs with a batch size of 256,
120,000 sampled single-frame rows per epoch, and a multi-frame repeat factor
of 100. Reproduce that run (the same values are the CLI defaults) with:

```bash
.venv/bin/python -m eru.neural.cbit_pointer \
  --corpus-dir data/english_to_cbit_corpus_predicate_grouped \
  --multiframe-data data/english_to_cbit_pointer/pairs.jsonl \
  --checkpoint eru/neural/checkpoints/english_to_cbit_pointer_predicate_grouped_120k.pt \
  --epochs 3 \
  --batch-size 256 \
  --max-single-frames 120000 \
  --multiframe-repeat 100
```

Translate with the candidate by specifying its checkpoint:

```bash
.venv/bin/python -m eru.neural.cbit_pointer \
  --checkpoint eru/neural/checkpoints/english_to_cbit_pointer_predicate_grouped_120k.pt \
  --translate "Avery saw the dog that chased the cat."
```

The selected checkpoint scored 25,667/25,726 semantic exact matches on the
full revised held-out set before the conservative coordination-predicate
normalization was added; the original checkpoint scored 15,847/25,726 on the
same set. The normalization then scored 6/6 exact on the controlled
multi-frame test examples, including all four coordination rows. On this
small test subset, full-set exact therefore increases by four rows to
25,671/25,726. These are generated, template-based examples; they do not
establish broad English accuracy. The multi-frame set remains too small to
establish general reliability.

### Independent broad-coverage benchmark draft

`data/english_to_cbit_benchmark/broad_draft.jsonl` is a separately authored,
72-case draft spanning active/passive clauses, intransitives, modifiers,
predicate-dependent roles, questions, multi-frame links, unfamiliar names,
and out-of-coverage sentences. Its labels are explicitly marked
`draft_pending_review`; they have not been independently adjudicated and must
not be reported as established accuracy. Review each sentence, target, and
coverage/abstention decision before changing its `review_status` to `reviewed`.
The evaluator rejects exact English overlap with the revised training split.

`data/english_to_cbit_benchmark/review_set_v1.jsonl` is a separate 25-case
annotation packet of original sentences across active/passive voice,
intransitives, tense/aspect, fourth-component roles, attributive noun
properties, questions, and multi-frame links, and two initial
coverage-edge cases. All 25 rows have been reviewed by the user: the compass's
`SIZE`/`MATERIAL` frames, the map's `DEPICTS`/`RELATION_OF` frame, the tulips'
`AMOUNTNUM`/`COLOR` frames, the plural musicians' `AMOUNTNUM` frame, and the
passive cedar cabinet's `MATERIAL`, banner's `SIZE`, bowl's `MATERIAL`, and
harbor seals' `SPECIES`/`AMOUNTNUM` plus event `TIME` frames, Nerida's `FUTURE`
arrival with `TIME=BEFORE_NOON`, Pavel's `FOOTBRIDGE` object with linked
`MATERIAL=CEDAR` and `TIME=TOMORROW` frames under `FUTURE`, and the mechanic's
`BICYCLE` object with linked `AGE=OLD` and `TIME=YESTERDAY` frames under `PAST`.
Ravi's `RECORDING` object has linked `TYPE=FIELD` and `TIME=NOW` frames under
`PROGRESSIVE`, and Devi's `MAP` object has a linked `STATE=FOLDED` frame while
preserving `RECIPIENT=NIKO`; Omar's `CAMERA` object has linked
`MATERIAL=SILVER` while preserving `SOURCE=LINA`; the woven basket uses
`BASKET` with linked `CONSTRUCTION=WOVEN`; Amara's paint event keeps
`RESULT_COLOR=EMERALD` in its fourth slot; Omiya's question keeps `QUESTION`
and `PAST` while separating `MATERIAL=WOOL` from `GLOVE`; Beatriz's future
question also keeps `TIME=TOMORROW`; Niko's shutter question keeps
`AMOUNTNUM=MULTIPLE` and adds `TIME=NOW` under `PROGRESSIVE`; Neri's `TELL`
frame links to the past `FERRY–ARRIVE` proposition with `CONTENT`; Dena's
relative clause uses generic `BIRD`/`FISH` heads with linked `SPECIES=HERON`
and `SPECIES=MINNOW` frames; Ravi and Mara's coordinated events include a
separate `STATE=FOLDED` frame for the map; Joon and Tavi's coordinated events
separate `SIZE=SMALL` from `TABLE` and preserve `RESULT_COLOR=GREEN`. Neri's
conditional has been
reviewed with an explicit `IF` operator frame linked to the `ARRIVE` condition
and `OPEN` result events; the lantern's negated `GLOW` event uses
`MODIFIER=NEGATED`. The packet is not included in training. Plural participants
in both benchmark drafts have been normalized to singular head nouns with
`AMOUNTNUM` frames, but those draft annotations remain unreviewed. The
canonical head for “clothes” is `CLOTHING`, with `AMOUNTNUM=MULTIPLE`. The
original single-frame corpus remains unchanged. The separate
`data/english_to_cbit_pointer/pairs_quantity_v1.jsonl` contains 128 rows: 108
plural examples revised from the legacy corpus and 20 supplemental examples.
`CLOTHES` maps to `CLOTHING`; plural heads align to their source forms, and
`AMOUNTNUM=MULTIPLE` aligns to the same plural span before being normalized at
decode time. Regenerate it with:

```bash
.venv/bin/python -m eru.neural.cbit_pointer --generate-quantity-data
```

For the separately approved quantity-aware training run, pass
`--quantity-data data/english_to_cbit_pointer/pairs_quantity_v1.jsonl`. This
replaces matching legacy rows in memory and writes to the distinct
`english_to_cbit_pointer_quantity_v1.pt` checkpoint by default; it does not
overwrite existing datasets or checkpoints. The run completed for 3 epochs
over 255,881 records (validation loss 0.0022), and the saved checkpoint loads
with `quantity_aware=True`. To score the fully reviewed packet, run:

```bash
.venv/bin/python -m eru.neural.evaluate_cbit_benchmark \
  --benchmark data/english_to_cbit_benchmark/review_set_v1.jsonl
```

Keep this packet excluded from training; it is a small held-out diagnostic set.
On the latest evaluation, the default grouped checkpoint scored 0/25 exact
(3/25 frame counts, 25/25 acts, 2/25 link sets), the property v1 checkpoint
scored 0/25 exact (7/25 frame counts, 25/25 acts, 4/25 link sets), and
structured v2 scored 1/25 exact (6/25 frame counts, 25/25 acts, 5/25 link
sets), and the quantity-aware checkpoint scored 1/25 exact (12/25 frame
counts, 25/25 acts, 6/25 link sets). The quantity-aware model ties structured
v2 on exact match, while improving frame-count and link-set scores slightly;
it still does not reliably produce the reviewed representations. This small
diagnostic set is not evidence of broad English accuracy.

### Rulebook-focused curriculum and unseen diagnostic set

`eru.neural.generate_cbit_pointer_curriculum` writes three separate files:

- `data/english_to_cbit_pointer/pairs_curriculum_v1.jsonl` combines the
  existing 120-row structured set with 333 new assistant-authored examples.
  The new rows cover properties, quantity, time, negation, passives,
  questions, intransitives, content and relative clauses, coordination, and
  condition/result links. New groups are split between training and validation.
- `data/english_to_cbit_benchmark/unknown_set_v1.jsonl` contains 34
  assistant-authored cases. It was used to diagnose and adjust the curriculum,
  so it is now a development set, not an untouched test set.
- `data/english_to_cbit_benchmark/unknown_set_v2.jsonl` contains 20 fresh
  assistant-authored diagnostic cases, with new names and sentence
  combinations. The generator rejects exact input overlap with training data
  and the v1 development set. Its labels are not independently reviewed.

Regenerate all three files with:

```bash
.venv/bin/python -m eru.neural.generate_cbit_pointer_curriculum
```

Continue training from v4 to reproduce the additional v5 run:

```bash
.venv/bin/python -m eru.neural.cbit_pointer \
  --quantity-data data/english_to_cbit_pointer/pairs_quantity_v1.jsonl \
  --multiframe-data data/english_to_cbit_pointer/pairs_curriculum_v1.jsonl \
  --initialize-from eru/neural/checkpoints/english_to_cbit_pointer_quantity_curriculum_v4.pt \
  --checkpoint eru/neural/checkpoints/english_to_cbit_pointer_quantity_curriculum_v5.pt \
  --epochs 4 \
  --batch-size 128 \
  --max-single-frames 25000 \
  --multiframe-repeat 15
```

Training now rotates the capped single-frame sample each epoch; earlier runs
reused the same subset every epoch. v4 continued from v3 for five epochs,
training on 34,000 sampled rows per epoch with validation loss 0.0007. v5
continued from v4 for four epochs, training on 31,870 sampled rows per epoch
with validation loss 0.0018. Both checkpoint files are separate; neither
replaces the quantity v1 or earlier curriculum checkpoints.

Score the fresh diagnostic set with:

```bash
.venv/bin/python -m eru.neural.evaluate_cbit_benchmark \
  --benchmark data/english_to_cbit_benchmark/unknown_set_v2.jsonl \
  --checkpoint eru/neural/checkpoints/english_to_cbit_pointer_quantity_curriculum_v4.pt \
  --allow-unreviewed
```

On the fresh 20-case diagnostic set, v4 scored 3/20 exact, 11/20 frame counts,
19/20 acts, and 10/20 link sets. v5 scored 4/20 exact, 13/20 frame counts,
19/20 acts, and 11/20 link sets. Thus v5 is the stronger checkpoint by exact
match on this small set, although neither is strong. On the 25-case user-reviewed
packet, both scored 1/25 exact; v5 scored 11/25 frame counts, 24/25 acts, and
10/25 link sets. The prior v1 quantity checkpoint scored 1/25 exact on that
reviewed packet. These results remain weak and do not support broad English
accuracy. The new 20-case labels are assistant-authored rather than
independently reviewed, so their score is only diagnostic.
Keep v4 as the current experimental candidate for exact-translation work and
retain v5 for comparison; neither is production-ready.

The v1 development-set exact scores were 4/34 for quantity v1, 4/34 for
curriculum v2, 7/34 for v3, 9/34 for v4, and 8/34 for v5. Because v1 was used
to guide curriculum changes, do not treat that progression as a blind test.

The separate `broad_draft.jsonl` remains unreviewed; score it only
diagnostically with:

```bash
.venv/bin/python -m eru.neural.evaluate_cbit_benchmark --allow-unreviewed
```

For reviewed data, omit `--allow-unreviewed`. Add `--show-errors` to include
all mismatches. The report includes exact output, frame-count, act, link and
field accuracy, per-category Wilson intervals, and out-of-coverage abstention
accuracy. The current pointer decoder has no abstain output, so that measure
will correctly expose a coverage limitation rather than imply safe behavior.
This small reviewed packet and the unreviewed draft are not enough to establish
broad English accuracy. For a credible estimate, build a larger,
representative, independently reviewed test set from the intended input
distribution, keep its labels hidden from model development, and report
performance by construction/category as well as overall.

## Pretrained FLAN-T5 experiment

The pointer network is not the only training path. `eru.neural.cbit_flan_t5`
fine-tunes the existing pretrained `google/flan-t5-small` encoder-decoder to
generate the same CBIT frame format directly. It uses LoRA adapters to keep
CPU memory use manageable; the pretrained model weights and pointer
checkpoints remain unchanged. The trainer includes all added curriculum and
multi-frame training records plus a deterministic sample of base single-frame
records. New targets put every CBit in parentheses, with `ACT` and
`CONNECTIONS` outside the tuples as sentence metadata. Legacy named-slot
targets remain parseable for existing datasets and checkpoints. Validation
examples remain excluded from optimizer updates.

Install the optional neural dependencies with the project's
`requirements-neural.txt`, then train a resumable adapter:

```bash
.venv/bin/python -m eru.neural.cbit_flan_t5 \
  --epochs 20 \
  --batch-size 4 \
  --max-base-examples 10000 \
  --validation-limit 64 \
  --checkpoint-interval 25 \
  --resume-state eru/neural/checkpoints/flan_t5_cbit_lora_v1/resume_state.pt
```

The adapter and metadata are saved to
`eru/neural/checkpoints/flan_t5_cbit_lora_v1` on completion. The resume-state
file is updated periodically so an interrupted CPU run can continue. Exact
validation match is reported per epoch; compare against the pointer model on
the same held-out records before selecting a translator. No accuracy claim
should be made until the model's training has completed and the outputs have
been checked against reviewed data.

After an adapter has been saved, translate one sentence with the default v1
adapter:

```bash
.venv/bin/python -m eru.neural.cbit_flan_t5 \
  --translate "Avery reads the book."
```

Select a different saved adapter with `--output-dir`, for example:

```bash
.venv/bin/python -m eru.neural.cbit_flan_t5 \
  --output-dir eru/neural/checkpoints/flan_t5_cbit_lora_v2 \
  --translate "Avery reads the book."
```

`--translate` handles one input and exits; it does not start training. Its
output is experimental and should be reviewed before use.

The first 15-epoch FLAN-T5 run mistakenly used the older
`pairs_structured_v2.jsonl` default rather than the curriculum file. Training
then resumed for five more epochs with `pairs_curriculum_v1.jsonl` explicitly
included, for 20 total epochs and 10,510 sampled training examples. Final
sampled validation reached 116/128 exact (90.6%) with loss 0.0155. However,
the completed adapter scored 0/25 exact on the reviewed packet and 0/20 on
the assistant-authored unknown v2 diagnostic set, even after ignoring
whitespace and case in the comparison. Predictions commonly omitted property
and relation frames and made participant/predicate errors. This indicates
that the high sampled validation score does not generalize to these tests;
the model is not yet a usable translator. The trainer now defaults directly
to `pairs_curriculum_v1.jsonl`.

The evaluation path now selects validation examples round-robin by gold frame
count and reports parseability, semantic exact match, frame-count accuracy,
field accuracy, link accuracy, and per-frame-count results. Re-evaluating the
v1 adapter on 128 stratified validation examples gave 78/128 semantic exact
(60.9%), with 100% parseability and 100% act accuracy. By gold frame count:

- 1-frame: 78/83 exact (94.0%)
- 2-frame: 0/41 exact; the model predicted the wrong frame count on all 41
- 3-frame: 0/4 exact; the model predicted the wrong frame count on all 4

The validation split contains no 4-frame examples. In the 25-case reviewed
packet, all 25 outputs were parseable and all acts were correct, but semantic
exact was 0/25 and frame-count accuracy was 2/25. In the 20-case
assistant-authored diagnostic set, parseability was 19/20, semantic exact was
0/20, and frame-count accuracy was 7/20. This confirms the main failure mode:
the model learns single-frame outputs but omits or fails to construct
multi-frame structure.

The selected training sample had 10,052 one-frame, 406 two-frame, 44
three-frame, and 8 four-frame examples before weighting. The trainer now
supports a `--multiframe-repeat` factor and `--initialize-adapter`, so a
separate follow-up checkpoint can emphasize multi-frame structure without
overwriting v1. A 10x repeat produces 10,052 one-frame, 4,060 two-frame, 440
three-frame, and 80 four-frame training examples. This is an experiment, not
proof that oversampling will improve generalization; the stratified validation
report must decide whether to continue.

To re-run stratified validation on the saved adapter:

```bash
.venv/bin/python -m eru.neural.cbit_flan_t5 \
  --evaluate-only \
  --output-dir eru/neural/checkpoints/flan_t5_cbit_lora_v1 \
  --multiframe-data data/english_to_cbit_pointer/pairs_curriculum_v1.jsonl \
  --validation-limit 128 \
  --report-path eru/neural/checkpoints/flan_t5_cbit_lora_v1/stratified_validation_report.json
```

The follow-up multi-frame run is kept separate from v1 and initializes from
its adapter with a lower learning rate:

```bash
.venv/bin/python -m eru.neural.cbit_flan_t5 \
  --multiframe-data data/english_to_cbit_pointer/pairs_curriculum_v1.jsonl \
  --output-dir eru/neural/checkpoints/flan_t5_cbit_lora_v2 \
  --initialize-adapter eru/neural/checkpoints/flan_t5_cbit_lora_v1 \
  --resume-state eru/neural/checkpoints/flan_t5_cbit_lora_v2/resume_state.pt \
  --epochs 3 \
  --batch-size 4 \
  --max-base-examples 10000 \
  --validation-limit 128 \
  --multiframe-repeat 10 \
  --learning-rate 1e-5 \
  --checkpoint-interval 25
```

Do not treat the oversampled validation loss as a deployment metric. Compare
the v2 adapter against v1 on the same stratified held-out sample, the reviewed
packet, and an untouched reviewed multi-frame test set before deciding whether
oversampling helped.

## Planned supervised + reinforcement-learning workflow

The target is a hybrid training pipeline, not RL-only:

1. Supervised fine-tuning teaches the model the CBIT output format, field
   assignments, and rulebook patterns from reviewed and generated examples.
2. The model generates candidate CBIT frames for an English input.
3. An Eru/CBIT structural validator parses the full candidate and rejects
   malformed or unsupported structures.
4. A semantic evaluator checks whether the parsed representation preserves
   the meaning expressed by the English source.
5. RL fine-tuning rewards candidates that pass structural validation and
   receive a strong semantic score. Invalid candidates receive no semantic
   reward; passing syntax alone is never treated as proof of correct meaning.

The resumed v2 run is still in the supervised phase. No RL training has
started. RL will initialize from the selected supervised adapter. Whether to
keep a small supervised replay loss during RL is a later implementation
decision to guard against forgetting; it does not change that both supervised
and reward-driven learning are part of the planned system.

`parse_translator_output` validates the single-CBit `CBITS:` representation;
it does not parse FLAN-T5's sentence-level `FRAMES:`/`CONNECTIONS:` wrapper.
Each frame now contains a native parenthesized CBit. The new
`eru.neural.cbit_rl_reward` path parses that frame format and validates acts,
fields, frame references, predicates, modifiers, fourth roles, and supported
links using `RulebookAssembler`. It also checks attachment invariants for
property, relative, time, and conditional links. Its supported label schema is
built from supervised labels plus explicitly reviewed reward references; this
is not an independent, comprehensive predicate ontology. The validator is a
structural/rulebook boundary, not a general natural-language understanding
parser.

The existing English semantic parser has limited, template-based coverage and
cannot be assumed to judge arbitrary English. The implemented semantic
evaluator is deliberately reference-based: it returns an exact match only
when the English input has an explicitly reviewed target. Without that
reference it returns `unknown` and zero reward rather than guessing that the
representation preserved the source. It does not yet provide a general
source-side semantic evaluator beyond reviewed-reference coverage.

`eru.neural.cbit_flan_t5_rl` implements the first hybrid trainer. It starts
from a completed SFT adapter and combines centered on-policy REINFORCE rewards
with supervised reference loss on every training example. A sample receives
reward 1 only when it passes structural validation and exactly matches the
reviewed act, frames, fields, and connections; malformed candidates, valid
mismatches, and inputs without a reviewed target receive reward 0. The RL
output is saved separately from the SFT adapter. The untouched reviewed
benchmark is checked for English overlap and is never loaded as training data.
This first reward design is intentionally conservative and sparse.

Keep `data/english_to_cbit_benchmark/review_set_v1.jsonl` entirely held out for
evaluation. It has only 25 reviewed cases and has already guided model
development; it must not be used as RL reward-training data. New reward
references need their own training split and explicit review before being
marked reviewed or used for reward. Generated or automated labels remain
pending review, even when they pass the parser. The rulebook validator may use
new labels from a reference only after that reference has passed the explicit
review and provenance checks.
The first separate review packet is
`data/english_to_cbit_rl/reward_candidates_v1.jsonl`; all 16 rows are
`pending_review` and are not eligible for training yet. Its English inputs
were checked for exact overlap with both the held-out reviewed packet and the
current supervised corpus. Some examples intentionally exercise rulebook
labels that are not in the current supervised vocabulary. Those must be
explicitly confirmed in review; the validator must then distinguish labels
allowed by the rulebook from labels merely present in the SFT vocabulary.
Before a row may train the hybrid model, mark it `review_status: "reviewed"`
only after checking the English, target, and coverage decision, and record a
non-empty `review_actor`, `review_authority: "user"`, and timezone-aware ISO
8601 `reviewed_at`. `expected_status` must be `TRANSLATE`; abstention cases are
not yet supported by this reward trainer. The loader fails closed on pending
rows, missing provenance, duplicate inputs, unsupported structures, or exact
overlap with SFT/held-out inputs.

After review, validate the reference file without training:

```bash
.venv/bin/python -m eru.neural.cbit_flan_t5_rl \
  --reference-data data/english_to_cbit_rl/reward_candidates_v1.jsonl \
  --initialize-adapter eru/neural/checkpoints/flan_t5_cbit_lora_v2 \
  --validate-data-only
```

When v2 has completed and the reference packet passes validation, start the
separate hybrid run:

```bash
.venv/bin/python -m eru.neural.cbit_flan_t5_rl \
  --reference-data data/english_to_cbit_rl/reward_candidates_v1.jsonl \
  --initialize-adapter eru/neural/checkpoints/flan_t5_cbit_lora_v2 \
  --output-dir eru/neural/checkpoints/flan_t5_cbit_hybrid_rl_v1 \
  --epochs 1 \
  --samples-per-prompt 4 \
  --learning-rate 1e-6 \
  --supervised-loss-weight 0.2
```

The hybrid trainer checkpoints its adapter, optimizer, RNG states, per-epoch
metrics, and reward log so interrupted CPU runs can resume with
`--resume-state`. The training reward log is diagnostic, not an evaluation
result. Compare the
saved hybrid adapter with the SFT baseline on the fixed stratified validation
set and the held-out reviewed benchmark only after training.

Reward is a training signal for translation quality only. It is not approval
to assert propositions, establish predicate definitions, or resolve
contradictions. Those actions remain subject to the separate
approval/contradiction policy and provenance requirements.
