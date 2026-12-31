# Learning v1 — coordinated evidence-driven learning

## Purpose

Learning v1 provides one review entry point over Eru's existing evidence,
relationship discovery, structural induction, hypothesis registry, validation,
and learning-gap services. It avoids a second knowledge store and does not
duplicate the existing discovery algorithms.

The public API is exported from `eru.dev`:

```python
from eru.dev import DeveloperInterface, LearningCoordinator

dev = DeveloperInterface()
learning = LearningCoordinator(dev)

# Freeze the population used to discover a candidate.
discovery = learning.discover(minimum_examples=2)

# New concept observations can now be added to SemanticCore as held-out data.
# The review uses the frozen discovery population above.
review = learning.review(
    discovery=discovery,
    minimum_validation_examples=2,
)

for candidate in review.candidate_reviews:
    print(
        candidate.pattern.antecedent,
        candidate.pattern.consequent,
        candidate.disposition,
        candidate.validation.match_count,
        candidate.validation.mismatch_count,
        candidate.explanation,
    )

for question in review.questions:
    print(
        question.subject_id,
        question.predicate,
        question.scope,
        question.quantification,
        question.context,
        question.reason,
    )
```

## Learning cycle

1. **Discover:** use directly supported canonical unary-property observations
   to identify recurring directional associations. Discovery preserves exact
   scope, quantification, and context. A concept counts once, regardless of
   how many evidence records support its property.
2. **Freeze:** retain the discovery population and evidence IDs. Later
   observations can be assessed as held-out examples rather than silently
   folded into the original discovery set.
3. **Compare:** the existing discoverer attaches support and challenge evidence
   to a provisional hypothesis. Opposing supported polarities are excluded as
   ambiguous rather than resolved by insertion order.
4. **Validate:** audit currently known non-discovery concepts. Only explicit,
   supported antecedent and consequent observations become match/mismatch
   cases. Missing and ambiguous observations remain excluded.
5. **Question:** when an antecedent is directly supported but its consequent
   has no recorded proposition, return a structured missing-property query.
   The query preserves the one-argument unary proposition shape, scope,
   quantification, context, and the evidence that made the question relevant.
6. **Review:** combine relationship candidates, held-out reports, structural
   induction candidates, and the existing prioritized learning-gap report.
7. **Adjudicate separately:** this coordinator never confirms/rejects a
   hypothesis, constructs a rule, or activates inference.

## Interpreting dispositions

- `DISCOVERY_ONLY`: no eligible held-out observation was available.
- `REPLICATED`: the configured number of held-out concept identities matched
  and no stored mismatch was found.
- `CHALLENGED`: at least one explicit discovery or held-out counterexample
  exists.
- `INSUFFICIENT_VALIDATION`: some held-out matches exist, but fewer than the
  configured minimum.

These are review labels, not truth statuses. In particular, `REPLICATED`
does not mean universal, deductive, causal, or confirmed. The underlying
hypothesis status and evidence history remain authoritative.

## Question representation

Unary properties in SemanticCore have one `SUBJECT` argument. They must not be
silently padded into a three-component CBit by inventing an object or a generic
`HAS_PROPERTY` predicate. `LearningQuestion` therefore exposes the exact
one-argument proposition query. Its `arguments` field contains only the
`SUBJECT` role; its predicate and semantic scope remain explicit.

A question is generated only when the subject has a directly supported
positive antecedent in the exact pattern scope, quantification, and context,
and the consequent has no active evidence attached. Retracted or superseded
evidence does not block a new question. The consequent may be entirely
unrepresented, or a proposition may exist without evidence; the latter case
retains that proposition ID in `existing_proposition_ids` and explicitly says
evidence is missing. Its truth remains unknown.

If a consequent already has supporting or challenging evidence, no
missing-information question is generated. That case requires evidence review,
not a question that hides what Eru already knows. An explicit negative
consequent is therefore retained as a counterexample, not treated as missing.

## Resolving a learning question with evidence

A question can be resolved after the caller records an answer as a canonical
unary proposition and attaches direct supporting evidence:

```python
resolution = learning.resolve_question(question, answer_proposition.id)
print(resolution.disposition)
print(resolution.evidence_ids)
print(resolution.explanation)
```

The question retains the expected polarity. Resolution checks the exact subject,
predicate, scope, quantification, and context. The answer must have explicit
positive or negative polarity, active direct supporting evidence, no active
challenging evidence, and a current SUPPORTED assessment.

- MATCH: the observed polarity agrees with the provisional association.
- COUNTEREXAMPLE: the observed polarity differs and its evidence is attached
  to the hypothesis as challenging evidence.

The evidence IDs are linked to the existing HypothesisRegistry entry, so its
evidence list and revision history explain why its status changed. A match does
not confirm the hypothesis; a counterexample does not automatically reject it.
Conflicted or unsupported answers are refused until their evidence is reviewed.
The method does not create propositions or evidence and does not send a question
to a user. It closes the evidence-linking part of the cycle after an external
CBit-capable interaction has supplied the answer.

## Boundaries

- This is evidence-based observational learning, not causal discovery.
- Existing evidence source labels do not establish source independence.
- Different concepts are treated as separate examples by the current unary
  relationship discoverer; the coordinator does not claim statistical
  independence between their underlying evidence.
- Validation searches only currently stored SemanticCore observations.
- No counterexample found is not proof that no counterexample exists.
- Structural induction remains candidate generation; it does not create rules.
- The scientific environment-learning cycle remains a separate tool for
  state/action/outcome experiments. Its adapter must supply visible states and
  execute any selected experiment.
- Questions are structured query suggestions, not automatically delivered messages.
  resolve_question links a caller-recorded, evidence-backed answer to its
  provisional hypothesis without creating evidence or adjudicating truth.
- All hypothesis adjudication and rule activation remain explicit operations.

## Tests

`tests/knowledge/test_learning_coordinator.py` covers discovery review,
missing-information questions, explicit counterexamples, held-out replication,
non-promotion, context preservation, deterministic reports, and invalid input.
