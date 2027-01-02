# Self-Model v1

## Purpose

Self-Model v1 provides a persistent, inspectable record of Eru's operational
capabilities, computational state signals, current commitments, and attribution
of actions. It composes the existing AgencyLedger and does not replace it.

This is an operational self-model. It is not a claim that Eru has subjective
feelings, consciousness, or human-like experience.

## Components

### Capability ledger

A capability assessment records:
- canonical capability name;
- status: AVAILABLE, LIMITED, UNAVAILABLE, or UNVERIFIED;
- description and any stated limitation;
- source and evidence references;
- timestamp and append-only history.

Statuses other than UNVERIFIED require evidence references. LIMITED and
UNAVAILABLE require an explicit limitation. A new assessment does not erase
previous assessments; `capability_history` exposes the record sequence.

Evidence references are provenance pointers. The ledger does not independently
verify that the referenced test or artifact exists.

### Internal computational state

A state snapshot records bounded values in the range 0.0 to 1.0 for typed
signals:

- UNCERTAINTY
- CONFIDENCE
- CURIOSITY
- GOAL_CONFLICT
- COGNITIVE_LOAD
- URGENCY
- RISK

Every snapshot requires a context, source, and evidence references. Snapshots
are append-only. They are computational indicators, not subjective emotions.

### Action attribution

Action records distinguish SELF, EXTERNAL, JOINT, and UNKNOWN attribution.
Known attributions require evidence references; UNKNOWN is permitted without
evidence and is never silently upgraded. An optional episode ID connects the
record to an episodic history entry.

The ledger records attribution. It does not infer causation merely because an
event followed an Eru action.

### Commitments

The coordinator reads objectives directly from the existing AgencyLedger.
It does not create a competing objective database. The snapshot includes
active, paused, completed, and abandoned objective records; the
`active_commitments` view uses the existing priority order.

## Deliberation guidance

`SelfModelCoordinator.deliberation_guidance` maps recorded state signals to
explicit review directives:

| Signal | Threshold | Guidance |
|---|---:|---|
| UNCERTAINTY | >= 0.7 | Request additional information |
| CONFIDENCE | <= 0.3 | Qualify conclusions |
| CURIOSITY | >= 0.7 | Propose information acquisition |
| GOAL_CONFLICT | >= 0.7 | Review objective priority |
| COGNITIVE_LOAD | >= 0.7 | Reduce task scope |
| URGENCY | >= 0.7 | Check time constraints |
| RISK | >= 0.7 | Require stricter action preflight |

Guidance is returned as an inspectable recommendation with the source
evidence references. It does not execute actions, authorise external searches,
change objective priority, or alter reasoning conclusions. Missing state
produces an explicit request for an internal-state assessment.

## Integration

- `EruditeRuntime.self_model_ledger` owns the persistent ledger.
- `EruditeRuntime.self_model` composes it with the shared AgencyLedger.
- `CognitiveRuntime.inspect_self_model()` returns a snapshot.
- `CognitiveRuntime.self_model_guidance()` returns current review directives.
- `CognitiveRuntime.create_action_guard()` wraps the existing agency preflight
  with a self-model gate. High uncertainty, low confidence, unresolved
  objective conflict, high cognitive load, or high risk can block an otherwise
  approved action. The agency preflight still runs first and is retained.
  Only a state snapshot matching the action's explicit context is used; a
  global or different-context snapshot is never silently reused. Missing
  context-specific state is recorded but does not override the existing agency
  policy in this version.

## CBit read-only interface

CognitiveRuntime supports:

- `(ERU REQUEST_SELF_MODEL_SNAPSHOT LATEST)`
- `(ERU REQUEST_SELF_MODEL_GUIDANCE LATEST)`
- `(ERU REQUEST_SELF_MODEL_GUIDANCE CONTEXT_<UTF8HEX>)`

Encode context labels with
`CognitiveRuntime.encode_reference("CONTEXT_", context)`. Snapshot responses
return CBit references for capabilities, commitments, internal-state snapshots,
action-attribution records, and action-gate records. Guidance responses return
one `RETURN_SELF_MODEL_DIRECTIVE` CBit tuple per directive.

## Safeguards

- Capability and state history are append-only.
- Every verified capability assessment has evidence references.
- Internal-state values must be finite and within [0, 1].
- Unknown action attribution is preserved.
- Self-model records do not create or promote SemanticCore propositions.
- Commitments are read from the canonical AgencyLedger.
- Guidance is advisory and never executes an action.
- No human-like feelings or consciousness are inferred.

## Limitations and backlog

- State signals are supplied by existing runtime components or trusted callers;
  this version does not autonomously measure all internal computational state.
- Signal thresholds are deterministic and not yet calibrated against a broad
  benchmark.
- Guidance is integrated into the shared CognitiveRuntime action-guard path,
  but is not yet a universal gate inside every reasoning and planning path.
- Capability evidence references are not independently fetched or verified by
  the ledger.
- Action attribution is recorded but not yet universally integrated into every
  environment adapter.
- A complete CBit-native self-model request surface remains outstanding.

## Verification

```bash
python -m unittest tests.knowledge.test_self_model -v
python -m unittest discover -s tests -v
```
