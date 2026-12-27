# Inductive Rule Candidate Lifecycle

Eru keeps three activities separate:

1. **Pattern discovery** finds repeated structures or associations in observations.
2. **Candidate rule construction** represents a proposed inference rule with explicit premises, conclusion, safety mode, and provenance.
3. **Rule activation** occurs only through explicit approval.

These are not interchangeable.

## Discovery is not rule construction

The relationship-pattern discoverers produce descriptive associations between observed properties. They preserve independent examples, challenges, context, and validation boundaries. Their output is not automatically a `TripleRule`.

The relational-rule discoverer searches a deliberately bounded arithmetic grammar over recorded environment observations. It produces provisional environment-model hypotheses and observation traces. A promising sample association is not a general causal law and is not installed in the semantic inference engine.

The structural CBit induction API similarly returns recurring patterns as candidate hypotheses. It does not add propositions or inference rules.

## Candidate rule lifecycle

`DeveloperInterface.propose_inductive_rule()` stores an explicitly constructed `TripleRule` under an `INDUCTIVE_RULE` hypothesis. It does not register the rule with the active inference engine.

The candidate retains:
- its complete inspectable rule definition;
- supporting and challenging semantic evidence IDs;
- its hypothesis status and revision history;
- its context, derived from the first premise pattern.

Only evidence IDs already present in the semantic core may be attached. An evidence ID cannot be used as both support and challenge, and duplicate IDs are rejected. A candidate's definition is immutable: a different rule cannot silently replace the rule stored under the same candidate identity. A changed rule needs a separately named candidate or the explicit rule-revision workflow.

Candidate definitions are included in interface snapshots. Restoring a snapshot does not activate them.

## Explicit approval

`DeveloperInterface.approve_candidate_rule()` is the activation boundary. It registers the stored rule and explicitly adjudicates its hypothesis as `CONFIRMED`. Rejected and superseded candidates cannot be approved.

Approval is a deliberate authorization step, not an automatic consequence of:
- reaching a support count;
- receiving a successful held-out validation;
- having no observed counterexamples;
- being described as promising.

A challenged candidate remains challenged and inactive until a person explicitly reviews and approves it. Approval does not erase the recorded challenging evidence.

## What this does not establish

The current system has useful pieces for discovery, validation, and controlled activation, but it does not yet provide one universal autonomous pipeline that turns raw observations into a validated, executable rule without human review.

The lifecycle tests exercise candidate storage, evidence integrity, immutability, snapshot persistence, rejection, explicit activation, and the resulting derivation trace. They do not claim that the rule used in the test was independently discovered by Eru.

A future autonomous learning process must still demonstrate:
- generating candidate rule structures from observations rather than receiving a rule definition;
- choosing genuinely independent held-out observations;
- actively seeking disconfirming cases where possible;
- preserving uncertainty and provenance through revisions;
- distinguishing correlation, logical implication, and causal claims;
- preventing an unreviewed candidate from entering active inference.

## Relationship discovery review pipeline

The developer interface exposes the existing discovery and validation components as
one usable workflow:

- `discover_relationship_patterns(minimum_examples=...)` finds repeated,
  evidence-backed unary-property associations and returns the patterns plus
  excluded observations.
- `validate_relationship_pattern(pattern, subject_ids)` checks only the
  caller-selected held-out concepts.
- `search_relationship_counterexamples(pattern)` audits every currently known
  concept outside the frozen discovery population. It reports both matching and
  mismatching explicit observations. Concepts with missing or ambiguous outcomes
  remain excluded, not counted as negative examples.

A counterexample search is bounded by the observations already stored in the
semantic core. It does not perform an experiment, generate new observations, or
prove that no counterexample exists outside the recorded population. A caller
should inspect the complete validation report, including excluded subjects,
rather than treating a zero mismatch count as proof of a universal rule.

Validation remains a separate review record. It does not silently attach held-out
evidence to the discovery hypothesis, adjudicate the hypothesis, construct a
`TripleRule`, or activate inference. This separation keeps discovery evidence
and validation evidence auditable and prevents an observational association from
being mistaken for a deductive or causal rule.

The relationship discoverer represents unary properties, while `TripleRule`
represents three-part propositions. The separate unary rule engine below
preserves the one-subject structure instead of inventing an object argument.

## Review-gated unary-property rules

Unary property associations now have a separate executable rule type and engine.
This is intentional: a unary proposition has one `SUBJECT` argument, so it is
not padded or projected into a three-argument `TripleRule`.

The workflow is:

1. Discover a repeated association with `discover_relationship_patterns()`.
2. Select genuinely held-out concepts and validate them with
   `validate_relationship_pattern()`.
3. Propose a unary rule with `propose_unary_property_rule(pattern, report)`.
4. The proposal is rejected if discovery already contains counterexamples, if
   held-out validation contains any mismatch, or if fewer than two independent
   held-out subjects match.
5. The resulting hypothesis remains provisional until
   `approve_unary_property_rule(hypothesis_id)` is explicitly called. Approval
   repeats the population audit and checks that the original held-out examples
   remain matches, so a counterexample added after proposal blocks activation.
6. Only approved rules are applied by `infer_unary_properties()`.

Proposal creation recomputes the validation report and requires it to cover
every currently known non-discovery concept, preventing a caller from omitting a
known counterexample by selecting only favorable cases.

The rule stores its exact property signatures, context, discovery evidence IDs,
held-out validation evidence IDs, and validation subject IDs. Candidate and
active rule definitions are included in developer-interface snapshots. Restore
checks that active rules correspond to explicitly confirmed hypotheses and that
their evidence still exists.

The unary engine applies the association only to explicitly supported or
previously inferred antecedent properties in the exact same context, scope, and
quantification. It creates a unary conclusion with the same subject and records
a derivation pointing to the antecedent proposition. It adds no direct evidence
to the conclusion. An explicit supported opposite-polarity consequent blocks
the inference for that subject and is returned as a skipped counterexample.
Each run rebuilds that rule's prior engine-managed derivations, so a newly
observed exception retracts an earlier inferred conclusion instead of leaving a
stale inference behind. Unknown consequents are not treated as negative observations.

These rules are defeasible observational generalizations. Two held-out matches
and no currently observed mismatch are a deliberately conservative activation
gate, not a proof of universality, logical necessity, or causation. The current
engine does not invent experiments, search outside stored observations, or
automatically revise a rule when a new exception appears. A later review must
address new counterexamples before the user decides whether to reject or replace
the rule.
