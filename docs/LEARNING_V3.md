# Learning v3 — CBit Dialogue Binding

## Purpose

Learning v3 connects the v2 learning coordinator to an explicit CBit dialogue
exchange without flattening unary properties into invented triples.

A learning question remains a native one-argument SemanticCore query with its
subject, predicate, scope, quantification, context, expected polarity,
hypothesis ID, antecedent evidence IDs, and reason intact.

## CBit question reference

`LearningDialogueBridge.issue(question, event_id=...)` persists the complete
question and returns a reference envelope:

```text
(ERU ASK USER FOURTH=QUESTION:LEARNING_QUESTION_<SHA256>)
```

The opaque identifier is a valid CBit label and is derived from the canonical
serialized question. The envelope references the question; it does not pretend
that a unary property has a third argument.

## Answer flow

The user-side CBit answer references that exact identifier:

```text
(USER ANSWER ERU FOURTH=ANSWERS:LEARNING_QUESTION_<SHA256>)
```

The trusted ingress adapter calls `handle_answer(envelope, answer_event_id=...,
proposition_id=...)`. The proposition ID is a binding to the canonical unary
SemanticCore proposition that the ingress adapter has already created and
directly evidenced. It is not text parsed from the answer envelope.

The bridge delegates semantic validation and hypothesis evidence attachment to
`LearningCoordinator.resolve_question`. It therefore inherits the v2 checks:
exact subject and unary shape, predicate, scope, quantification, context,
explicit polarity, active direct supporting evidence, no unresolved challenging
evidence, supported assessment, and a non-terminal property-association
hypothesis.

A match attaches support; an explicit polarity counterexample attaches a
challenge. Neither operation confirms nor rejects the hypothesis.

## Durability and replay

The SQLite bridge stores the full question payload, session ID, CBit question
event ID, linked answer event ID, canonical proposition ID, and serialized
resolution. Reopening the same database and session restores outstanding
questions with all semantic metadata. Different sessions remain isolated.

An identical answer retry returns the stored resolution without attaching
evidence again. A different answer for an already resolved question is rejected.
Unknown question IDs and malformed CBit answer envelopes are rejected.

## Boundaries and remaining integration work

- Communication records the ASK/ANSWER acts and their event linkage.
- SemanticCore remains the owner of the proposition and direct evidence.
- LearningCoordinator remains the owner of guarded hypothesis evidence updates.
- The SQLite bridge stores the cross-layer binding and replay metadata.
- The bridge does not authenticate the declared speaker; transport identity
  verification remains an adapter responsibility.
- The proposition ID is supplied by the trusted ingress adapter because the
  current CBit dialogue envelope's ANSWER fourth component is an event
  reference, not a semantic payload. This preserves the existing predicate-
  specific ANSWERS role and avoids inventing a unary-to-triple encoding.
- The bridge database and SemanticCore are separate persistence boundaries.
  A production adapter must coordinate their transaction/recovery policy; this
  module does not claim an atomic cross-database transaction.

## API

- `LearningDialogueBridge(coordinator, database_path, session_id=...)`
- `issue(question, event_id=...)`
- `handle_answer(envelope, answer_event_id=..., proposition_id=...)`
- `open_questions()`
- `answer_record(question_id)`
- `close()`

Focused tests: `python -m unittest tests.runtime.test_learning_dialogue -v`.
