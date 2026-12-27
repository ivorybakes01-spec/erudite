# Goal-Relative Outcome Valuation

Eru needs a way to evaluate whether an observed result was useful, harmful, or
irrelevant to a particular objective. That does not require pretending that
the system has human dopamine, pain, or subjective feelings. It requires an
explicit value model that connects observed changes to declared priorities.

The first implementation is `eru.knowledge.core.outcome_valuation`.

## Core distinction

There is no universal `GOOD` or `BAD` label in this module. A change is
favorable or unfavorable only relative to a supplied
`OutcomeValuationPolicy`.

For example, increasing goal progress may be favorable while increasing risk
is unfavorable. The same outcome can therefore contain both positive and
negative effects. Eru preserves those effects separately instead of hiding
them behind one simplistic label.

## Policy

A policy contains explicit `ValueCriterion` records. Each criterion declares:

- the evaluation dimension it applies to;
- the preferred direction: increase, decrease, or no change;
- a relative weight from 0 to 1;
- a rationale explaining why that direction is preferred.

A policy is scoped to one environment and one exact goal context. A policy for
one goal cannot silently value an action evaluated under another goal.
There is no default policy and no automatically invented preference.

## Evaluation

`OutcomeValuationEngine.evaluate(observed, policy)` accepts an
`ActionEvaluation` containing observed assessments only. Predicted effects
cannot be passed off as observed outcomes.

Each criterion receives one judgment:

- `FAVORABLE`: the observed direction matches the declared preference;
- `UNFAVORABLE`: the observed direction opposes it;
- `NEUTRAL`: no material change was observed;
- `MIXED`: the observed effect itself is mixed;
- `UNKNOWN`: no usable observation exists.

A weighted contribution uses the criterion weight, qualitative magnitude, and
qualitative confidence factors. These are transparent policy calculations,
not probabilities. The overall score is a signed, unnormalized signal.
Unknown criteria are omitted rather than treated as zero; `coverage` reports
how much of the policy was actually assessed. If nothing is known, the score
is `None`, not zero.

The overall valence remains `MIXED` when there are both favorable and
unfavorable dimensions, even if their weighted score has one sign. This
prevents a net score from concealing an important trade-off.

## Prediction error

The engine can value both predicted and observed assessments under the same
policy, then compare them with
`compare_prediction_to_observation(predicted, observed, policy)`.

Each criterion receives a comparison status and, when both sides are usable,
a signed prediction error:

- **Positive surprise:** the observed outcome valued better than predicted.
- **Negative surprise:** the observed outcome valued worse than predicted.
- **Match:** predicted and observed value contributions agree.
- **Mixed:** a predicted or observed assessment is itself mixed, or different
  criteria produce positive and negative surprises.
- **Unknown:** one side lacks a usable value assessment.

The aggregate error is partial when some criteria are unknown or mixed.
Coverage makes that limitation explicit. This is a symbolic analogue of a
reward-prediction-error signal, not a simulation of dopamine. It does not
automatically update the policy, change a preference, or reinforce an action.
It only records the difference implied by the supplied estimates and observed
evidence.

## What this provides—and what it does not

This is a computational value-feedback signal. It is not a biological
simulation of dopamine or pain, not a claim that Eru feels anything, and not
a universal moral theory.

It does not learn preferences from outcomes, change the policy, update
emotional-state records, confirm hypotheses, or choose/execute actions.
Those require separate, explicitly authorized mechanisms. In particular,
a future learning mechanism should not infer that an outcome is inherently
bad merely because it reduced one goal: the same outcome may improve safety,
provide information, or serve another goal.

Predicted and observed valuations can now be compared, and the resulting
prediction error retains both evaluation IDs, criterion-level contributions,
and coverage. The remaining integration step is a separate, reviewable
learning policy that decides whether repeated prediction errors should alter
future estimates. This module deliberately does not make that update itself.
