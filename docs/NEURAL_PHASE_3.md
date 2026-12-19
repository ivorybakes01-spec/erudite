# Neural Phase 3: preserving unknown words

Phase 3 makes the experimental English → Eru boundary tolerant of unfamiliar
vocabulary without treating an unfamiliar word as a semantic definition. It
does not connect the neural models to Eru's runtime, knowledge stores, or
reasoning system. The reverse translator and the Phase 1/2 model architecture
are unchanged.

## Root cause and approach

Previously, `EnglishToEruTranslator` rejected a sentence as soon as its
training-only vocabulary found an out-of-vocabulary (OOV) token. Removing only
that check would not have been safe: `Vocabulary.encode()` maps OOV words to
token ID `0`, which is the embedding's padding ID. The classifier would then
lose the word and could confidently return a memorized frame containing a
different referent.

The OOV path now combines two existing, bounded capabilities:

1. The small neural model supplies a structural signal. Its probability
   scores are grouped by predicate, polarity, and role set; acceptance still
   requires the configured confidence and margin thresholds.
2. Eru's existing deterministic semantic parser must produce an asserted,
   supported proposition. Its validated SemanticCore adapter supplies the
   predicate, role assignments, polarity, scope, and quantification. Those
   fields must agree with the neural structural group.

Only then does the boundary return a partial Eru representation. Any OOV
tokens not preserved in an unresolved argument cause rejection. Unsupported,
incomplete, ambiguous, or weakly supported structures remain rejected. This
uses the existing parser and adapter rather than adding a second grammar or
rewiring SemanticCore.

No character/subword model was added. With this dataset, a character model
would not establish what an invented word means and could encourage misleading
lexical guesses. Instead, the surface form is preserved as an explicit
unresolved lexical slot, while the existing small model and parser handle
structure. The neural embedding still treats an OOV token as padding; its
identity is carried by the parser-derived argument surface form, not by that
embedding.

The current `Entity.lexical_status` defaults to `UNKNOWN` even for ordinary
parser entities, so it cannot by itself identify OOV words. The experimental
wire format now marks only OOV referents as `UNRESOLVED` and stores their
`surface_form`. Existing resolved Eru JSON remains unchanged. No meaning is
learned for an unresolved word; the preserved label can be matched by a later
learning feature, but that connection is not implemented here.

## What the result means

For `Bob can glorb.`, the current model/parser pipeline yields a structure
equivalent to:

```text
predicate: CAN
arguments:
  ACTION: GLORB (UNRESOLVED: 'glorb')
  SUBJECT: BOB
polarity: POSITIVE
scope: INDIVIDUAL
quantification: NONE
```

For `Bob is not a glorb.`, the representation keeps `NEGATIVE`; it does not
collapse the sentence into the positive assertion. `Every glorb is an
animal.` retains `EVERY`, while `Some glorb can fly.` retains `SOME`.

For OOV inputs, the displayed **structural confidence** is the model's
probability mass over trained classes with the same predicate, polarity, and
argument-role set. The deterministic parser validates the exact scope and
quantification in the returned representation. This score is neither
calibrated nor a claim that the model independently inferred those parser
fields. The manual tester separately lists the OOV words and marks their
argument slots unresolved. Candidate frame labels are diagnostic classes,
not definitions of the unknown words.

## Dataset and evaluation

The training corpus is unchanged: 12 semantic frames and 84 hand-authored
English examples, split explicitly as 48 train / 12 validation / 24 test
(four / one / two examples per frame). No paraphrase or sentence is duplicated
across splits. Validation selects checkpoints; the 24 test examples are not
used for training or model selection.

The separate fixed unknown-word evaluation set has **15 cases** and is never
used to train or tune the models. It covers unknown nouns, names, actions,
quantified subjects, multiple OOV words, negative propositions, unknown
objects, adjectives, unsupported verbs, and unfamiliar sentence structures.
Run it with:

```bash
python -m eru.neural.unknown_evaluation
```

For a broader diagnostic-only survey of questions, negation, modality, tense,
aspect, reference, ambiguity, commands, meta-language, unknown words, Eru
generation, and round trips, run:

```bash
python -m eru.neural.massive_evaluation
```

That corpus is kept in `eru/neural/massive_evaluation.py`, is not imported by
training, and excludes exact sentences already in the Phase 2 train,
validation, and test data. Its generated Eru cases exercise the current wire
schema; they do not claim every predicate/metadata combination is a supported
linguistic meaning. The report exposes unsupported cases without changing
model or parser behavior. See
[NEURAL_MASSIVE_EVALUATION.md](NEURAL_MASSIVE_EVALUATION.md) for report
interpretation and measured results.

On the checked-in models, measured results were:

| Measure | Result |
|---|---:|
| Sentence-level rejection | 7/15 (46.7%) |
| Partial resolution | 8/15 (53.3%) |
| Structural accuracy on supported OOV cases | 8/8 (100%) |
| OOV surface preservation on supported cases | 11/11 (100%) |
| False semantic guesses for OOV words | 0 |

Examples partially resolved include:

- `Bob can glorb.` — unknown action retained as `GLORB`.
- `Zorvax is a glorb.` — both unknown surface forms retained.
- `Bob is not a glorb.` — unknown kind retained and polarity remains negative.
- `Every glorb is an animal.` — unknown kind retained with `EVERY`.
- `Some glorb can fly.` — unknown subject retained with `SOME`.
- `Zorvax can glorb the flarn.` — all three OOV words remain in the
  role-labeled arguments.

Examples still rejected include `Bob glorks.`, `Bob sees the flarn.`, `Bob is
very glorpish.`, `The glorb is blue.`, and `The purple computer dances.`. The
existing semantic parser currently marks these structures incomplete or does
not support their predicates. `Bob cannot glorb.` also remains rejected: the
parser preserves its negative CAN reading but leaves scope and quantification
unresolved, so the boundary does not fill those fields by guesswork. The
positive/negative unknown-noun pair is supported and remains distinct.

These numbers are measurements on a tiny, hand-authored set, not estimates of
general performance. Zero false guesses means none of these 15 cases assigned
a represented OOV token a resolved lexical meaning; it is not a general
guarantee. A misleading rejected candidate still occurs: “The purple computer
dances.” receives the diagnostic frame candidate `alice_can_swim` at 0.892
confidence. The parser rejects the sentence as incomplete, and the candidate
is shown as unaccepted; this is a concrete reminder that model confidence is
not calibrated and that candidate frames are not asserted meanings.

## Models and results

Both models remain the same small mean-embedding classifiers:

```text
mean token embedding (16 dimensions)
  -> Linear(16, 32)
  -> ReLU
  -> Linear(32, 12 frame classes)
```

There was no architecture or parameter-count change: English → Eru remains
**1,852 parameters** (57 vocabulary entries); Eru → English remains
**1,644 parameters** (44 entries). The OOV output representation is produced
by the parser/adapter only after neural structural validation; the Eru →
English classifier remains limited to its trained known frames.

Retraining both directions for 160 epochs produced:

| Direction | Final train loss | Best validation loss | Validation accuracy | Test accuracy |
|---|---:|---:|---:|---:|
| English → Eru | 0.0001 | 0.5747 | 11/12 | 24/24 |
| Eru → English | 0.0022 | 0.0022 | 12/12 | 24/24 |

The held-out Phase 2 paraphrase results remain examples such as `Bob is
capable of flying.` → the trained positive individual CAN frame. They are
measured on the fixed corpus and should not be read as general language
understanding.

## Manual testing

Start the interactive playground with:

```bash
python -m eru.neural.test
```

Use `english` and enter an OOV sentence to see normalized tokens, recognized
and unknown words, the representation, unresolved surface forms, structural
confidence, candidate classes, and full/partial/rejected status. `eru` tests
the reverse direction; `roundtrip` shows each stage. An unresolved OOV
representation is valid interchange data, but the reverse model is not trained
to generate it and can reject it as outside its known frames. `help`, `info`,
and `quit` remain available.

The existing 84-example dataset, positive/negative and quantifier distinctions,
known-word acceptance path, confidence rejection, and reverse model are
covered by the neural tests. The experimental OOV path does not change Eru's
normal entry points.
