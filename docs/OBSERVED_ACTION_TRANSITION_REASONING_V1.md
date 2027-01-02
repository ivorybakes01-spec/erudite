# Observed Action-Transition Reasoning v1

## Purpose

Eru can already compare explicit situation snapshots and simulate actions from
declared `ScenarioAction` models. This module connects those systems
without treating an observed sequence as proof that an action caused a change.

## Input contract

`review_action_transition` requires:

- an earlier `SituationSnapshot`;
- a later `SituationSnapshot` with the same scope;
- an exact action proposition ID;
- a timezone-aware action event timestamp inside the snapshot interval.

The action proposition must currently be assessed `SUPPORTED` and have
active supporting evidence. Candidate effects must be supported in the later
snapshot, have active evidence, and share the action proposition's context.
Only explicit value or role-binding changes between snapshots are treated as
candidate effects. A proposition appearing only in the later observation set
is not assumed to be a newly occurring physical effect.

For each candidate effect, Eru calls the existing `assess_causality`
service. It uses the effect's explicit `event_at` timestamp. It never
substitutes the time at which a sensor or observer noticed the effect.

## Output

`ActionTransitionReview` preserves:

- the original situation comparison;
- supported propositions present in the earlier snapshot;
- candidate post-action changes and their causal assessments;
- unchanged proposition references;
- warnings about temporal precedence, confounders, and insufficient replication.

A temporally ordered effect is classified as `TEMPORAL_PRECEDENCE_ONLY`.
It is not an established causal fact. Missing event time, reverse order,
missing support, or insufficient evidence produces an insufficient assessment.

## Safety and epistemic boundaries

- Missing propositions are unobserved, not false.
- Newly supported claims are not assumed to represent newly occurring world effects.
- Loss of support is not treated as a delete effect.
- Context mismatches are not combined.
- Inactive evidence is rejected by the causal assessment path.
- Caller-supplied event timestamps are not independently authenticated.
- The review does not mutate SemanticCore.
- No planning `ActionSchema` is registered.
- No probabilities are inferred.
- One sequence is not a validated reusable transition model.

## Existing complementary systems and integration gap

This semantic review is deliberately not a second experiment learner.
Erudite already has separate systems for:

- `WorldContextEngine` — explicit environment action records and provisional
  attribution over `WorldModel` observations;
- `ActionOutcomeHypothesisGenerator` — repeated, exactly matched experiment
  observations and provisional outcome hypotheses;
- `SymbolicActionOutcomeModeler` — exact-state and bounded state-condition
  candidate models, plus disagreement-based probes;
- `ActionEvaluator` — predicted-versus-observed outcome evaluation.

Those systems use different record types and persistence/ownership boundaries.
This module currently does not silently convert SemanticCore snapshots into
scientific experiment observations or world-model records.

## Next work

The next integration step is to preserve links between these existing systems:
connect CBit proposition/evidence references to the corresponding environment
action and observation records, without copying claims into a second truth
store. Then compare repeated trials and controls through the existing
experiment learner. A candidate must retain its trial provenance, contradictory
outcomes, and unresolved confounders. Repeated association is still not
intervention-backed causation; a reviewed model must remain provisional until
explicit adjudication and held-out validation.
