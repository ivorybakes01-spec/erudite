# Learning v2 — evidence-backed question resolution

Learning v2 extends the coordinated learning cycle with a guarded answer path.
It does not add another knowledge store: resolved evidence is attached to the
existing HypothesisRegistry, whose evidence and revision history remain the
canonical explanation of why a provisional hypothesis is supported or
challenged.

## Resolve a question

A caller first records an answer as a canonical unary proposition and attaches
direct supporting evidence. The coordinator then checks the answer against the
question's exact subject, predicate, scope, quantification, and context:

```python
from eru.dev import LearningCoordinator

learning = LearningCoordinator(dev)
review = learning.review()
question = review.questions[0]

# The caller records the answer proposition and direct evidence in SemanticCore.
resolution = learning.resolve_question(question, answer_proposition.id)
```

LearningQuestion.expected_polarity preserves the candidate's predicted
polarity. resolve_question returns LearningAnswerResolution:

- MATCH: the directly supported observed polarity agrees with the candidate.
- COUNTEREXAMPLE: the directly supported observed polarity differs.

The resolution includes the hypothesis ID, proposition ID, evidence IDs,
expected and observed polarities, prior and resulting hypothesis statuses, and
an explanation.

## Safeguards

- The answer must use the exact questioned subject and unary argument shape.
- Predicate, scope, quantification, and context must match exactly.
- The answer must have explicit positive or negative polarity.
- At least one active direct supporting evidence record is required.
- Active challenging evidence blocks resolution until the conflict is reviewed.
- An answer is linked to the hypothesis as support or challenge; it is not
  promoted into a confirmed truth.
- A match does not confirm a hypothesis.
- A counterexample does not automatically reject a hypothesis.
- The method does not create propositions, evidence, rules, or user-facing
  messages. The caller owns CBit interaction and canonical evidence creation.

## Validation

Four additional tests cover matching answers, explicit negative counterexamples,
exact subject/scope matching, and unsupported or conflicted answers. Run:

```bash
python -m unittest tests.knowledge.test_learning_coordinator -v
python -m unittest discover -s tests -v
```
