# Agency v2 — Evidence-Gated Independent Deliberation

## Status

Implementation branch: `reasoning/agency-v2`.

Agency v2 adds an evidence-aware orchestration layer to Agency v1. The
persistent ledger remains the record store; the new coordinator validates
SemanticCore references at the point of use. The code has been committed, but
it is **not independently validated yet**: the focused and full test suites
must be run in the project environment.

## Integration

`EruditeRuntime` exposes:

- `runtime.agency`: the persistent `AgencyLedger`.
- `runtime.agency_coordinator`: an `AgencyCoordinator` bound to the same
  `DeveloperInterface` and ledger.

The coordinator does not create propositions, evidence, derivations, or
knowledge-status changes. It is a gate and audit layer over existing records.

## Implemented capabilities

### Evidence review

`review_evidence(proposition_id, evidence_ids)` checks every reference against
the live SemanticCore:

1. The proposition exists.
2. Every evidence record exists.
3. Every evidence record belongs to the exact proposition supplied.
4. Evidence is still active (not retracted or superseded).
5. Evidence stance is `SUPPORTS`.
6. The proposition's current assessment is `SUPPORTED`.

A review is a point-in-time result. Evidence is checked again for every later
operation. Old records are not treated as permanent authorization.

### Persistent objectives and prioritisation

Agency v1's objective ledger remains persistent and inspectable. Active
objectives are ordered by explicit priority, then stable creation time and ID.
Priority is not inferred from confidence, repetition, or emotional language.
Objectives can be paused, completed, or abandoned.

### Curiosity and information-seeking

`propose_curiosity()` records a question and rationale. Any evidence basis
supplied with the proposal is validated first. A proposal does not itself
launch a search, access a tool, or grant permission to use an external service.

### Questioning assumptions

`challenge_assumption()` requires an existing assumption proposition and an
exact opposite CBit statement: predicate, arguments, scope, quantification,
context and typed data must match, with opposite polarity. The contrary
proposition must have active supporting evidence and a current `SUPPORTED`
assessment. The challenge is persisted as an open review item; it does not
delete, negate, or silently revise the original assumption.

### Recognising mistakes

`evaluate_self()` compares an expected outcome with an observed outcome and
requires current supported evidence for the observation. A mismatch is recorded
as a candidate mistake signal. It does not automatically diagnose the cause,
rewrite a rule, or alter a belief. For recorded reasoning feedback, the
coordinator also delegates to the existing ReasoningController correction
review, including trace comparison, root-cause candidates, and held-out rule
validation.

### Disagreeing with an authority or creator

`disagree_with_authority()` requires at least one contrary proposition with
currently active supporting evidence and a current `SUPPORTED` assessment.
The disagreement includes the contrary proposition IDs and evidence IDs and
is recorded as `REVIEW_REQUIRED`.

`disagree_with_creator()` adds a stricter check: the creator's instruction
proposition and the contrary proposition must have the same predicate,
arguments, scope, quantification, context and typed data, with opposite
polarity. The contrary proposition must also pass the evidence review. This
makes the disagreement an explicit semantic contradiction rather than merely
an unrelated supported fact. It still does not automatically adjudicate or
override the instruction.

### Consequence evaluation and deciding not to act

`preflight_action()` combines evidence review, declared environment context,
consequence severity, reversibility, explicit human authorization, and the
existing uncertain-action policy.

- Unknown environment context blocks action.
- Missing or stale evidence blocks action.
- High- and critical-consequence actions require explicit human authorization.
- Irreversible actions require explicit human authorization.
- A policy rejection or unresolved tie produces abstention.
- Both the action evaluation and a separate preflight record are persisted.
- Every record explicitly states `executed=False`.

The result may say that an action can be *requested* from a separately
authorized execution adapter. It never executes the action itself.

The reusable `AgencyActionGuard` adapts this preflight into the
`ActionGuard` callback accepted by the scientific experiment runner and
interactive exploration session. Its specification provider must construct a
fresh action model, consequence level, authority result, and current
proposition/evidence basis for each observed state. A stale or generic
authorization must not be reused.

**The execution boundary now fails closed.** `ScientificExperimentRunner`
requires an action guard before it can execute a selected experiment.
`ScientificExplorationSession` applies the same guard before every bootstrap
trial and every later discriminating experiment. The live
`InteractiveScientificExplorationSession` also requires a guard and calls it
immediately before every live-environment mutation. After the guard returns,
the session observes the environment again and verifies that the visible state
is unchanged and the action remains legal. A state change, terminal transition,
or withdrawn legal action stops the session before the adapter call. The
adapter must still validate state and legality atomically inside its execution
method; orchestration-level revalidation cannot eliminate races originating
inside an external environment. A missing guard is a construction error; a
false result, non-boolean result, or guard exception prevents the adapter call.
The toy object-world demos provide an explicit state-and-legality guard for
their isolated simulated environments; real environment adapters should wire
`AgencyActionGuard` to the current SemanticCore evidence and consequence
policy.

## Example

```python
from eru.knowledge import ConsequenceLevel
from eru.knowledge.core.uncertain_decisions import (
    DecisionContext,
    DecisionOutcome,
    UncertainAction,
    UncertainDecisionPolicy,
)

# A proposition and its evidence must already exist in SemanticCore.
review = eru.agency_coordinator.review_evidence(
    proposition_id,
    (evidence_id,),
)

action = UncertainAction(
    "inspect-state",
    (DecisionOutcome("inspection-complete", 1.0, 1.0),),
    "outcome model supported by the reviewed evidence",
)

preflight = eru.agency_coordinator.preflight_action(
    "DECISION_001",
    action,
    context=DecisionContext.GAME,
    consequence=ConsequenceLevel.LOW,
    reversible=True,
    human_authorized=False,
    evidence_basis=((proposition_id, (evidence_id,)),),
    policy=UncertainDecisionPolicy(),
)

if preflight.may_request_execution:
    # A separate environment adapter must still authorize and execute.
    pass
```

## Architectural safeguards

- CBit remains the communication protocol; this change does not add English
  command parsing or automatic translation.
- Evidence is not truth. The coordinator checks current SemanticCore
  assessment and provenance links, but does not promote propositions.
- A self-evaluation or disagreement never becomes evidence by being recorded.
- Creator authority is neither treated as truth nor discarded. Contrary
  evidence must be inspectable.
- The coordinator is not an executor and does not have direct tool access.
- Goal priority is explicit and persistent, not an intrinsic drive.
- No consciousness, feelings, or subjective experience are claimed.

## Known limitations and remaining work

1. **CBit command surface:** the coordinator is a Python runtime service. A
   trusted CBit ingress/command contract for goal creation, review, assumption
   challenge, disagreement, and action preflight remains to be integrated.
2. **Evidence basis coverage:** the caller supplies proposition/evidence pairs.
   Eru does not yet autonomously discover all relevant evidence or guarantee
   that the supplied set is complete.
3. **Outcome attribution:** an outcome mismatch is a mistake candidate. A
   reliable causal diagnosis and evidence-backed correction workflow must be
   integrated with the existing feedback, adaptation, and rule-revision
   services.
4. **Goal conflict and revision:** explicit priority ordering exists, but a
   unified cross-system goal-conflict resolver, dependency-aware reprioritising,
   and outcome-driven objective revision remain incomplete.
5. **External action enforcement:** the scientific experiment runner,
   bootstrap exploration session, and live interactive exploration session now
   require an `ActionGuard` before execution. Live interactive exploration
   also re-observes state and rechecks legality after authorization; adapters
   must still validate atomically at the actual execution boundary. The
   synthetic grid-world benchmark uses an explicit local state-and-legality
   guard for training and held-out evaluation. This is not a substitute for
   evidence-backed `AgencyActionGuard` in real environments. Other
   environment adapters, including game-specific runtimes and direct
   execution helpers, still need an audit. A prior preflight must not be
   reused after evidence, context, or state changes.
6. **Persistence boundary:** agency records and SemanticCore evidence remain
   separate logical stores. The coordinator validates references at use time,
   but a transaction spanning both stores is not provided.

## Validation commands

```bash
python -m unittest tests.knowledge.test_agency tests.knowledge.test_agency_coordinator tests.runtime.test_integrated_runtime tests.knowledge.test_scientific_exploration_session tests.knowledge.test_interactive_scientific_exploration -v
python -m unittest discover -s tests -v
```

Do not mark Agency v2 complete until both commands pass in the target
environment and the runtime's external action adapters have been audited for
preflight enforcement.


## Agency v2 execution-gate hardening

The scientific execution path no longer treats agency authorization as an
optional integration:

- Selected experiments require a guard.
- Bootstrap observations require the same guard; they are not a bypass around
  the selected-experiment runner.
- Live interactive actions require a guard against the current visible state.
- Refusal, malformed authorization results, and raised guard errors all fail
  closed before environment execution.
- Synthetic demos use explicit local state/legality guards. Production adapters
  must supply the evidence-backed `AgencyActionGuard`.

This is implementation status, not validation status. The focused tests and
full suite must still be run in the target project environment. In particular,
audit direct adapter calls outside these three orchestration classes before
claiming universal action-gate coverage.
