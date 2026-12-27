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
