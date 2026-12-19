# Approval and contradiction policy

## Authority taxonomy

Promotion uses two separate values:

- `actor` is the entity that performed the review.
- `authority` is the authorization class under which the review is accepted.

Supported authority classes are:

- `user`: a human reviewer with direct knowledge authority.
- `system`: a trusted local process acting under a configured policy.
- `automated`: a delegated validator or rule that must be explicitly allowed.
- `external`: an external authority whose provenance and authorization must be recorded.

A policy may allow actors without naming authorities, but any supplied authority must be allowed by that policy. `ApprovalScenario` records both values so user-facing review actions remain inspectable.

## Predicate scopes

Predicate-definition approval is not proposition approval.

- `definition_only`: approve only the predicate definition; every proposition using it still needs proposition-level review.
- `dependent_propositions`: a predicate may justify additional review, but dependent claims must be explicitly evaluated and promoted under the active promotion policy.
- `explicit_propositions`: every proposition requires its own approval, regardless of predicate-definition approval.

No predicate scope may silently establish a claim. Confidence, evidence, reason, and actor checks remain mandatory at the proposition boundary.

## Contradictions

Contradictions are recorded as status transitions, not as deletion or automatic truth selection. The default `ContradictionPolicy` uses:

- `require_adjudication`: do not infer a winner automatically.
- `preserve_history`: retain prior statuses, evidence, and revisions.
- `require_reason`: explain why the claims appear incompatible.
- optional authority gating for human or system adjudication.

Configured context or temporal supersession may select a claim for a specific context, but it must be represented explicitly and must not erase older records. Resolution always preserves provenance and leaves mixed evidence visible.
