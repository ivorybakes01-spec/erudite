# Agent State v1 — Persistent Goals, Reflection, Waypoints, and Situation Buffer

**Branch:** `agent/agency-state-v1`

This increment adds persistent agent state without connecting an environment adapter or granting execution authority.

## Implemented components

### Persistent agency state

`eru/agent/state.py` adds `AgencyStateStore`, a SQLite-backed store with an ordered audit-event table.

- Goal proposals begin as `PROPOSED`.
- Goal lifecycle transitions are explicit and validated: proposed → active/rejected; active → paused/completed/retired; paused → active/retired.
- Every review requires a source review-event ID.
- Self-proposed goals cannot become active without a review event.
- Affect-like signals are persisted with dimension, bounded delta, source event and rationale. Current affect state is reconstructed by replaying signals in order.
- Reflections preserve prediction, observed outcome, discrepancy, challenged assumption and proposed adjustment. A reflection does not itself alter a goal or belief.
- Waypoints preserve label, environment, world identity, optional coordinates, purpose, provenance, epistemic status and linked goal IDs. A waypoint does not imply safety, reachability or current existence.

The agency event table records goal proposals, goal reviews, affect updates, reflections and waypoint creation. It is an ordered application audit log, not a cryptographically tamper-proof ledger.

### Short-term situation memory

`SituationBuffer` is a bounded in-memory observation history.

- Every observation has an increasing sequence number, environment identity, timestamp and JSON payload.
- Payloads are serialized on entry and decoded defensively on access.
- Stale or future-dated observations are not returned as current.
- An environment switch clears the previous environment's transient history.
- Capacity and maximum age are explicit.

This is a generic situation container. It does not yet parse EYES JSON or infer Minecraft-specific facts. That belongs in the Minecraft adapter.

### CBit-only goal operations

`AgentStateCBitProtocol` accepts only strict CBit operations:

```
(USER PROPOSE_GOAL G1 FOURTH=GOAL:(ERU EXPLORE AREA))
(USER REVIEW_GOAL G1 FOURTH=STATUS:ACTIVE)
(USER INSPECT_GOAL G1)
(USER INSPECT_GOALS ALL)
(USER INSPECT_AFFECT ALL)
(USER RECORD_WAYPOINT W1 FOURTH=WAYPOINT:(W1 LOCATED_IN WORLD) DATA=JSON:"{...}")
(USER INSPECT_WAYPOINT W1)
(USER INSPECT_WAYPOINTS ALL)
```

The caller supplies the source communication event ID for goal proposals, goal reviews, and waypoint recording. There is no English parsing or implicit goal activation. Responses are CBit tuples and a CBit dialogue status. This protocol is a tested component API; it is not yet routed through `ConversationLoop.handle_cbit`, so the main dialogue loop does not expose these operations yet.

## Boundaries

- No environment or Minecraft imports.
- No action execution.
- No automatic promotion of observations into durable memory.
- Affect values do not change evidence, ethics, authorization or action preconditions.
- Reflection records can challenge assumptions but cannot silently rewrite goals.
- Waypoint coordinates do not establish safety or reachability.
- Short-term situation data is not automatically consolidated into long-term memory.

## Current split of memory responsibilities

- Existing `MemoryCore` remains the general autobiographical and relational memory system for projects, concepts, attitudes, experiences and notes.
- `AgencyStateStore` holds typed operational agent state: goal lifecycle, affect signal history, reflection records and structured waypoints.
- `SituationBuffer` holds bounded transient observations only.

These stores are related but not yet unified behind one retrieval/indexing layer. That integration is a separate next step; this increment does not pretend that a generic text search already understands the semantics of all three.

## Verification

Tests are in `tests/agent/test_state.py` (41 cases). They cover persistence across restart, lifecycle validation, audit ordering, affect replay, reflection isolation, waypoint scoping, CBit-only goal operations, sequence monotonicity, expiry, environment changes and bounded capacity.

The tests have been authored but have not been executed in the user's local environment. Treat them as unverified until the local focused and full test suites pass.
