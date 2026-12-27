# World context and change attribution

## Purpose

`WorldContextEngine` builds bounded reasoning context from the existing
`WorldModel` observation ledger. It does not replace that ledger, create a
second truth store, infer hidden state, or promote causal explanations into
facts.

The first implementation deliberately separates three things:

1. **Observation:** what the environment visibly reported.
2. **Action history:** what Eru or an external actor explicitly recorded doing.
3. **Attribution proposal:** an evidence-linked, provisional explanation for a
   particular observed change.

A change occurring after an action is not, by itself, evidence that the action
caused it. The engine never assigns SELF or WORLD attribution automatically.

## Basic use

```python
from eru.knowledge.core.world_context import (
    ActionActor,
    AttributionKind,
    WorldContextEngine,
)
from eru.knowledge.core.world_model import WorldModel

world = WorldModel("simulation-1")
before, _ = world.observe({"door": "closed"}, source="environment")

context = WorldContextEngine(world)
action = context.record_action("press open control", actor=ActionActor.SELF)

after, _ = world.observe({"door": "open"}, source="environment")
context.complete_action(action.id, after.id)

view = context.build(recent_limit=8, focused_keys=("door",))
```

`view` contains the current observation, a bounded recent observation
window, changes with before/after observation IDs, relevant recorded actions,
and any explicit attribution proposals. The full history remains in
`WorldModel`; a bounded context view does not delete or compact evidence. Newly
appended observations are indexed incrementally rather than rescanning the full
history on every build. The derived change index retains its latest 1,024 entries;
`omitted_change_count` reports older indexed changes no longer in that cache. The
original observations remain available as the evidence source.

## Attribution rules

`propose_attribution` requires:

- A key whose value differs between the cited before/after observations.
- Explicit observation evidence IDs.
- A non-empty explanation.
- A linked, completed action record for SELF or WORLD attribution.
- Linked actions that fall within the cited observation interval.
- Both SELF and WORLD action records for MIXED attribution.

UNKNOWN attribution can be retained when the available evidence does not
support a source. All attribution records remain proposals; their presence does
not assert that the proposed cause is true.

## Context-aware action policies

InteractiveScientificExplorationSession can provide its current WorldContextSnapshot to a policy that implements `choose_with_context(state, legal_actions, snapshot)`. Existing two-argument action policies remain compatible.

The Minesweeper policy records the observation IDs, recent action records, and changed keys supplied to each decision. In learning mode this evidence is passed into MinesweeperExperienceLearner.choose_action and retained separately from learned hypotheses. This makes provenance available in the decision trace; it does not yet change candidate ranking or treat temporal sequence as causal evidence. Decision scoring is a separate next layer.


## Multi-dimensional action evaluation

`ActionEvaluator` stores independent assessments for goal progress, information
gain, uncertainty reduction, risk, cost, and reversibility. Each assessment
states whether it is predicted or observed, its qualitative direction and
magnitude, confidence, rationale, and evidence identifiers. Unknown dimensions
remain explicitly unknown. The evaluator does not rank actions or combine the
dimensions into a universal score.

Predicted and observed assessments are separate evaluation records. The
`compare_prediction_to_observation` method reports dimension-level agreement,
differences, and dimensions present on only one side. It requires the same
action, environment, and goal context, and retains that goal context in
its result so later analysis cannot silently lose it. The comparison measures prediction
accuracy only: it does not establish that the action caused the observed
change. Causal attribution remains a separate, evidence-constrained process
through `WorldContextEngine`.

## Current limitations

This is the first context layer, not the final context planner. It currently
builds context from key/value observations and explicit action records. It does
not yet perform semantic relevance ranking, infer mechanisms, or automatically
request missing observations. Those should be added as separate capabilities
once this foundation is tested.
