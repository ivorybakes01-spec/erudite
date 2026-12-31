# Learning v4 — question integrity and stale-evidence protection

Learning v4 hardens the v2 answer resolver and v3 durable CBit bridge. A
question is no longer accepted merely because it contains a valid-looking
hypothesis ID and proposition ID.

## Integrity checks

Before a question can be issued or resolved, the coordinator verifies:

- The question contains at least one antecedent evidence ID.
- Every antecedent evidence ID resolves to exactly one currently active record.
- Each record directly supports a positive unary proposition about the exact
  questioned subject.
- Each antecedent proposition remains currently assessed as SUPPORTED.
- All antecedent evidence belongs to the same predicate/scope/quantification/
  context signature.
- That antecedent signature and the question's consequent signature reproduce
  the exact registered PROPERTY_ASSOCIATION hypothesis target and context.
- The hypothesis exists and is not REJECTED or SUPERSEDED.

This prevents a forged question from redirecting an answer to an unrelated
property-association hypothesis. It also makes a question stale when its
antecedent evidence is retracted, superseded, or no longer assessed as
supported.

## Dialogue behavior

The bridge validates the question before persistence. At answer time it
revalidates the stored question and checks that its SHA-256 identity still
matches the stored payload. If the antecedent has become stale, the answer is
rejected and the question remains open for explicit review or replacement.

No automatic replacement question is generated. No proposition is rewritten.
No evidence is created. No hypothesis is confirmed or rejected.

## Validation

Added coverage for:
- retracted antecedent evidence;
- forged question-to-hypothesis binding;
- an already-issued question becoming stale before its answer arrives.

Run:

```bash
python -m unittest tests.knowledge.test_learning_coordinator tests.runtime.test_learning_dialogue -v
python -m unittest discover -s tests -v
```

The bridge still relies on a trusted ingress adapter for speaker authentication,
communication-ledger event creation, canonical proposition creation, and
cross-database transaction/recovery coordination. These remain explicit
integration boundaries, not claims of end-to-end atomicity.
