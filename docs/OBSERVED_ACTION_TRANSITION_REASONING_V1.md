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
- Loss of support is not treated as a delete effect.
- Context mismatches are not combined.
- Inactive evidence is rejected by the causal assessment path.
- The review does not mutate SemanticCore.
- No planning `ActionSchema` is registered.
- No probabilities are inferred.
- One sequence is not a validated reusable transition model.

## Next work

A later milestone can compare multiple independent action trials, explicit
no-action controls, and alternative explanations. It must preserve the
distinction between repeated association and intervention-backed causation.
Only after separate validation and explicit adjudication should a reviewed
model become available to scenario simulation or planning.
