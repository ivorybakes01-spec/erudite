# Agency v1 — Persistent Objectives and Independent Deliberation

## Purpose

Agency v1 adds a persistent, inspectable substrate for Eru's long-term
objectives and independent deliberation. It is attached to
`EruditeRuntime.agency` and shares the runtime's SQLite database with the
learning dialogue journal.

This is an internal Python service API, not a new natural-language interface
and not a replacement for CBit. User-facing goal and agency commands still
need to be expressed through the canonical CBit protocol and a trusted ingress
adapter. No English-to-CBit translation is introduced here.

## Persistent objectives

`AgencyLedger.add_objective()` records an objective with an explicit ID,
description, source, context, priority, and optional grounded
`PlanningPattern`. `prioritized_objectives()` orders active objectives by
declared priority, then stable creation time and ID. It does not invent a
priority from emotion or confidence.

Objectives can be paused, completed, or abandoned. Reusing an objective ID
with different content is rejected. Records survive process restart because
they are stored in SQLite.

## Deliberation records

The ledger also stores:

- **Curiosity proposals:** a question, rationale, priority, context, and
  evidence references. A proposal is not proof that the question is useful
  and does not launch an external search by itself.
- **Assumption challenges:** an explicit assumption reference, reason, and
  evidence references. Challenging an assumption does not delete or negate it.
- **Self-evaluations:** compares an explicit expected outcome with an observed
  outcome and requires evidence references. A mismatch is a candidate mistake
  signal, not an automatic diagnosis of its cause.
- **Authority disagreements:** records the authority, instruction reference,
  contrary proposition/evidence references, and explanation. The status is
  `REVIEW_REQUIRED`; authority is neither automatically obeyed as truth nor
  automatically overridden.
- **Action evaluations:** records caller-supplied outcome models and policy,
  including whether Eru selected an action or abstained.

## Consequence evaluation and abstention

`evaluate_action()` delegates to the existing
`evaluate_uncertain_actions()` implementation. Eru can select an uncertain
option or abstain when no option satisfies the policy or the best options tie.
The ledger always records `executed=False`: evaluation never executes an
action.

Outcome probabilities and utilities are caller-supplied estimates, not facts
learned by this module. Risk scores are not calibrated safety guarantees.
An environment adapter must separately authorize and execute any action.

## Example

```python
from eru.knowledge import AgencyLedger, ObjectiveStatus

with AgencyLedger("data/erudite-learning.sqlite") as agency:
    agency.add_objective(
        "improve-world-model",
        "Improve the reliability of Eru's world model",
        priority=90,
        source="creator",
    )

    for objective in agency.prioritized_objectives():
        print(objective.objective_id, objective.priority)

    agency.update_objective(
        "improve-world-model",
        status=ObjectiveStatus.PAUSED,
    )
```

The same ledger is available from the integrated runtime:

```python
with EruditeRuntime(interface, "data/erudite-learning.sqlite",
                    session_id="main") as eru:
    eru.agency.prioritized_objectives()
```

## Independence and safety boundaries

- Eru may question a creator's instruction when explicit contrary evidence is
  recorded. It must explain the conflict and preserve provenance.
- A disagreement record is not a verdict that the creator is wrong. The
  evidence and proposition references still need semantic review.
- No self-generated record is promoted into SemanticCore evidence.
- Goals are explicit objectives, not hidden drives. Priority is inspectable.
- Curiosity proposals do not grant permission to access tools or external
  systems.
- No action is executed by the agency ledger.
- The module does not claim consciousness, feelings, or human-like autonomy.
  It implements bounded decision and review mechanisms.
- Persistent agency records and persistent SemanticCore state are separate
  stores logically, even though they can share one SQLite file. The supplied
  evidence/proposition IDs must be checked by the trusted integration layer.

## Validation

```bash
python -m unittest tests.knowledge.test_agency tests.runtime.test_integrated_runtime -v
python -m unittest discover -s tests -v
```
