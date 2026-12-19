# Neural Phase 1: tiny language translators

Phase 1 introduced the two separately trained neural classifiers. The current
paraphrase experiment, dataset splits, and manual playground are documented in
[NEURAL_PHASE_2.md](./NEURAL_PHASE_2.md).

The initial proof of concept has two separately trained neural classifiers:

1. English token bags to one of ten curated, validated Eru proposition frames.
2. A serialized SemanticCore-shaped proposition to one canonical English sentence.

Both use a 16-dimensional mean token embedding, a 32-unit ReLU hidden layer,
and a softmax classification layer. The models do not share weights, and the
second does not call the first in reverse. This closed-set design is
intentionally small and inspectable; it learns to choose among hand-written
examples, not to compose arbitrary sentences.

The readable JSON wire form records `predicate`, role-labeled `arguments`
with referent labels, `polarity`, `scope`, and `quantification`. These fields
mirror `eru.knowledge.core.semantic_core.Proposition`, `Argument`, and
`Concept`. Labels in the wire format are not SemanticCore IDs and are never
inserted into the core. They must be resolved before any future persistence.

The language parser remains untouched. The trained corpus includes the toy
example “I am Bob.” as `NAMED(SPEAKER, BOB)` because the current deterministic
parser marks that wording incomplete. That learned toy mapping is not evidence
that the deterministic parser or reasoning system supports it.

## Training

Install the CPU-only PyTorch build in the project's selected environment,
then run:

```bash
python -m pip install -r requirements-neural.txt
python -m eru.neural.training
```

The training loop reports cross-entropy loss, backpropagates gradients, and
updates weights with Adam. The initial dataset had 50 rows. The current
expanded dataset and split strategy are documented in Phase 2.

## Demo

```bash
python -m eru.neural.demo
```

The original menu supports English-to-Eru, Eru-to-English, and round-trip
use. For experiments, use `python -m eru.neural.test`, which also shows
tokenization and top candidate frames.

## Limitations

- The initial experiment used ten frames and a tiny hand-written vocabulary.
- The classifiers do not understand arbitrary grammar, entities, or relations.
- Softmax confidence is not calibrated probability and cannot prove meaning.
- The Eru-to-English model selects canonical memorized sentences; it is not a
  general language generator.
- The neural output is not wired into runtime, knowledge storage, inference,
  proof retrieval, or SemanticCore persistence.
- Round-trip comparison with `parse_semantic()` is meaningful only for
  examples the existing deterministic parser already understands.
