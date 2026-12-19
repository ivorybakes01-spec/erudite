# Neural Phase 2: controlled paraphrase experiment

Phase 2 keeps the optional Phase 1 boundary and its small mean-embedding
classifier. English still maps to one validated Eru representation; a separate
model maps serialized Eru representations to canonical English. Neither model
replaces deterministic parsing or reasoning, and neither is connected to
runtime or knowledge storage.

## Dataset and split

The hand-authored examples are grouped by **12 semantic frames**. Each frame
has four training phrasings, one validation phrasing, and two held-out test
phrasings: **48 train / 12 validation / 24 test = 84 examples**. Split
membership is written explicitly in `eru/neural/dataset.py`; exact English
sentences do not cross splits. Test sentences are not used to build model
weights, vocabularies, or checkpoints.

The test split includes lexical and compositional variants held out from
training, for example:

- Train includes “Bob is capable of flight.”
- Test includes “Bob is capable of flying.”
- Train includes “Bob happens to be a bee.”
- Test includes “Bob happens to be one bee.”

The dataset separately labels positive and negative propositions, and distinct
`EVERY` versus `SOME` quantification. Some examples are deliberately
linguistically difficult or debatable; the labels are an experimental corpus,
not a claim that Eru's deterministic parser supports each surface form.

Tokenization applies only small regular inflection normalization (for example,
plural `bees` to `bee` and `flying` to `fly`). It is not a general stemmer or a
rule-based semantic parser. Inputs use the Phase 1 mean-pooled token embedding,
so local word order is not represented; the dataset contains word-order
variants to make that limitation measurable. The Phase 2 implementation
rejected out-of-vocabulary input before inference; Phase 3 adds a separate,
conservative path that can retain unknown words when the deterministic parser
and neural structural prediction agree. See
[NEURAL_PHASE_3.md](NEURAL_PHASE_3.md) for that behavior and its limits.
Other inputs show prediction confidence and up to three candidate frames; a
low score or small top-two margin is rejected. Confidence is not calibrated
probability.

## Model and training

Both directions use separate classifiers with:

```text
mean token embedding (16 dimensions)
  -> Linear(16, 32)
  -> ReLU
  -> Linear(32, 12 frame classes)
```

The dimensions are unchanged from Phase 1. With the current train-only
vocabularies, English → Eru has **1,852 parameters** (57 vocabulary entries)
and Eru → English has **1,644 parameters** (44 entries). Adam minimizes
cross-entropy; each epoch runs forward prediction, loss, backpropagation, and
optimizer update. Validation loss selects the saved epoch. The test split is
not used for model selection.

Train both checkpoints with:

```bash
python -m eru.neural.training
```

## Manual testing

Run the playground after training:

```bash
python -m eru.neural.test
```

Commands:

- `english` — type natural English; inspect normalized tokens, acceptance,
  predicted Eru structure, confidence, and top candidate frames.
- `eru` — enter compact Eru such as
  `CAN[POSITIVE,INDIVIDUAL,NONE](BOB,FLY)` or paste the full JSON structure.
  Metadata is required when omitting it would make the meaning ambiguous.
- `roundtrip` — English → Eru → canonical English → Eru, and compare the first
  and final representations.
- `info`, `help`, `quit`.

These functions are also callable without terminal input from tests or Python
code: `run_english`, `run_eru`, and `run_roundtrip` in `eru.neural.test`.

## Results and limitations

On the checked-in training run (160 epochs):

| Direction | Training loss | Validation loss | Held-out result |
|---|---:|---:|---|
| English → Eru | 2.4898 → 0.0001 | 2.3812 → 0.5747 | validation 11/12 correct; test 24/24 correct |
| Eru → English | 2.5075 → 0.0022 | 2.4890 → 0.0022 | all 12 known frame inputs generated their canonical sentence |

Held-out English examples that mapped to their intended representations
include “Bob is capable of flying,” “Bob happens to be one bee,” “Bob is not
capable of flying,” “Every bee is an animal too,” and “Some bees are animals
too.” These are examples from this small, deliberately curated corpus, not a
generalization guarantee.

One validation example is a useful failure: “Bob has the capacity to fly.”
was accepted as `alice_can_swim` with model confidence 0.998. The dataset ties
“capacity” strongly to Alice's swimming frame. This also shows why displayed
confidence is not calibrated and why acceptance is not proof of meaning.

The corpus remains small and hand-written. A mean-pooled bag of words cannot
robustly learn word order, compositional scope, or genuinely unseen synonyms.
The tokenizer's inflection handling is narrow. Ambiguous confidence and
unsupported structures remain rejected rather than being turned into
fabricated meaning. A small local-bigram experiment was measured and removed
because it overfit this data and performed worse on held-out wording; the
Phase 1 model architecture was retained.

The wire representation preserves `predicate`, role-labeled arguments,
referent labels, polarity, scope, and quantification in the same shape as
SemanticCore propositions. It is a readable experimental interchange format,
not a SemanticCore ID or an instruction to insert data into Eru.

Phase 3's unknown-word handling is documented in
[NEURAL_PHASE_3.md](NEURAL_PHASE_3.md).
