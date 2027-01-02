# Plan Lifecycle v1

## Purpose

Plan Lifecycle v1 adds durable tracking around the existing symbolic planner.
It composes the canonical AgencyLedger and AgencyCoordinator planner; it does
not create a second reasoning engine and does not execute actions.

A generated plan begins as a proposal. Activation, step progress, outcomes,
unblocking, replanning, and abandonment are explicit lifecycle operations.

## Lifecycle

1. **Propose:** plan an active AgencyLedger objective using the existing
   DeveloperInterface planner and persist the primary ordered steps plus any
   returned alternative paths.
2. **Assess:** retain caller-supplied action-risk estimates, resource budget,
   and per-step resource requirements. Missing risk/resource assessments block
   activation.
3. **Activate:** require an adjudicator, rationale, and evidence references.
   Activation does not execute the first action; it only makes the first step
   READY for an external executor.
4. **Start:** explicitly mark the next ready step IN_PROGRESS with fresh
   precondition/current-state evidence references.
5. **Verify:** record observed outcome, success/failure, source, and evidence.
   A failed step marks the plan FAILED; it does not automatically replan.
6. **Block/unblock:** blockers require evidence; unblocking requires explicit
   adjudication and new evidence.
7. **Replan:** preserve the old plan as SUPERSEDED and create a new version
   from a fresh PlanResult with a provenance-linked reason.
8. **Inspect:** retrieve current progress and append-only plan event history.

## State model

Plan statuses:

- PROPOSED
- ACTIVE
- BLOCKED
- COMPLETED
- FAILED
- SUPERSEDED
- ABANDONED

Step statuses:

- PENDING
- READY
- IN_PROGRESS
- BLOCKED
- COMPLETED
- FAILED

Steps are sequential in v1. Only the next READY step can start. A later
PENDING step cannot be started or blocked out of order. A plan with no steps
can be marked COMPLETED only after explicit activation with evidence that the
goal is already satisfied.

## Risk and resources

- Every step requires a caller-supplied action-risk estimate before activation.
- Risk values are bounded to [0, 1], but are declared estimates, not calibrated
  probabilities.
- Resource budgets and per-step requirements are optional when no resource
  constraints apply.
- If a step declares resource requirements, activation requires a budget and
  enough available quantity for each resource.
- Resource requirements are treated as per-step availability needs, not as
  automatically consumed inventory.
- The lifecycle ledger does not invent risk or resource estimates.
- Start evidence is recorded, but v1 does not independently replay every
  planner precondition against a fresh environment snapshot; the adapter must
  supply trustworthy current-state references.
- Verified outcomes are forwarded to ContinuousLearning, and failed forwarding
  can be retried idempotently. Automatic pending-event replay on restart
  remains incomplete.

## Integration

- `EruditeRuntime.plan_lifecycle_ledger` owns the persistent SQLite ledger.
- `EruditeRuntime.planning` composes it with the shared AgencyCoordinator.
- `propose_for_objective` uses the existing planner and requires an active
  persistent objective with a grounded planning pattern.
- Plan events preserve actor, rationale, source, evidence references, and
  expected/observed outcome details.

## CBit read-only/proposal interface

CognitiveRuntime supports:

- `(ERU REQUEST_PLAN_PROPOSAL OBJECTIVE_<UTF8HEX>)`
- `(ERU REQUEST_PLAN_PROGRESS PLAN_<UTF8HEX>)`
- `(ERU REQUEST_PLAN_HISTORY PLAN_<UTF8HEX>)`
- `(ERU REQUEST_PLAN_ALTERNATIVE ALTERNATIVE_<UTF8HEX>)`

Encode references with `CognitiveRuntime.encode_reference("OBJECTIVE_", id)`
or `CognitiveRuntime.encode_reference("PLAN_", id)`. A proposal request
persists a PROPOSED plan only. Activation and all step-state mutations remain
explicit adjudicated runtime operations; these CBit requests never execute
actions.

## Safeguards

- A proposal is not an activated plan.
- Activation requires explicit adjudication and evidence.
- No step execution occurs in this module.
- Step starts and outcomes require evidence references and a declared
  success/failure result. The ledger preserves start and outcome references
  separately.
- Failure does not silently trigger a replacement plan.
- Replanning preserves prior plan versions and their histories.
- Stale, blocked, failed, or superseded plans cannot be advanced through
  ordinary step operations.
- Unknown risk or resource availability blocks activation.
- Plan effects are predictions; they are not inserted into SemanticCore as
  observations or facts.

## Limitations and backlog

- Steps are sequential; parallel task graphs and explicit step dependencies
  beyond order are not yet supported.
- Alternative paths are preserved from the existing planner, but alternative
  comparison currently exposes cost and ordered actions rather than a richer
  multi-criteria ranking or automatic selection.
- Risk and resource estimates are caller-supplied; no calibrated estimator is
  implemented.
- Resource requirements are availability checks, not a full inventory or
  reservation system.
- The lifecycle ledger and AgencyLedger use separate connections; plan
  proposal/replan operations do not provide a cross-ledger distributed
  transaction.
- The runtime coordinator forwards verified step outcomes to
  ContinuousLearning using the plan's explicit context, action, binary reward,
  source, and evidence references. Missing context is not fabricated.
- Plan outcome persistence and ContinuousLearning journaling use separate
  transactions. Integration failure is recorded in plan history and surfaced
  on the returned progress report. `retry_learning_outcome` provides an
  idempotent explicit retry, but automatic replay on runtime restart is not
  yet implemented.
- No general executor is provided. External adapters remain responsible for
  action execution and immediate verification.
- CBit proposal/progress/history requests are the communication integration
  target; CBit activation and other mutation envelopes remain deferred until
  their adjudication and evidence fields are specified.

## Verification

```bash
python -m unittest tests.knowledge.test_plan_lifecycle -v
python -m unittest discover -s tests -v
```
