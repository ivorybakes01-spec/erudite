# Event and situation structure exploration

## Purpose

This campaign examines the boundary between an event frame and propositions
about that event. It is an exploratory characterization of the current
implementation, not a proposal to add event slots to CBit or to replace the
existing semantic core.

The central distinction under test is:

- **Event:** an identifiable occurrence/frame with an action label and
  role-labelled participants.
- **Proposition:** a statement about an entity, event, or another proposition.
- **Evidence:** a source record supporting or challenging one proposition.
- **Situation:** a collection of related entities, events, propositions,
  evidence, and state observations.

An event's existence as a stored semantic object does not establish that it
actually occurred.

## Existing implementation discovered

### Event frame

`eru/knowledge/core/semantic_core.py` already defines:

- `EventId`, a distinct `NewType` identity backed by `str` at runtime. Like
  other Python `NewType` aliases, it is not a runtime class and must not be
  passed as the second argument to `isinstance`. Static type distinction and
  registry lookup establish the intended identity boundary.
- `Event(action, roles)`, where roles are `Argument` objects.
- `SemanticCore.create_event(action, roles)`.
- `get_event`, `events`, and typed referent resolution.
- Snapshot serialization and restoration for events and their role references.

The event frame is deliberately small. It stores an action label and role
references. It does not itself store an occurrence time, duration, location,
state transition, evidence, or truth assessment.

Every call to `create_event` creates a new event ID, even when the action and
roles match an earlier event. This makes event identity caller-assigned and
occurrence-specific; there is no event-content interning or deduplication.

### Propositions about events

The canonical proposition model accepts `EventId` as a referent. A proposition
can therefore refer to an event through a named role such as `EVENT`, or use an
event as another argument. Multiple propositions can describe one event while
retaining separate proposition IDs and separate evidence records.

The event frame itself has no evidence stance or occurrence status. An explicit
proposition such as `OCCURRED(EVENT=e)` is needed to represent an occurrence
claim. Evidence attaches to that proposition, not directly to the event.

The CBit tuple conversation parser currently builds proposition-shaped CBit
inputs; it does not provide an event-frame construction syntax. Event creation
is available through the semantic core, rather than the ordinary CBit tuple
surface or the `DeveloperInterface` CBit methods. The lower-level
`TripleReasoner` can accept an Event as a triple endpoint, inspect that typed
event referent, and retain it in an explanation trace. This is referent
inspection, not event-specific inference.

### Event relationships

Relationships such as `BEFORE` and `CAUSES` can be represented as separate
propositions whose arguments reference event IDs. Their labels remain explicit
proposition content. The existence of a `BEFORE` proposition does not, by
itself, create a `CAUSES` proposition.

This test campaign checks representation and evidence boundaries. It does not
claim that a general event calculus, temporal reasoner, or causal reasoner
interprets those predicates.

### State and quantity change

The core already has a more specific event-linked quantity-change path:

- observed quantity states retain owner, item kind, proposition, evidence,
  value, and unit;
- a quantity-change observation links before and after states to an event and
  to a supported positive `OCCURRED` proposition;
- the event must reference the same owner and item kind;
- this observation records a change but does not infer that the event caused
  the change;
- acquisition transitions and derived quantity states have a separate,
  explicit validation and proof path.

This is stronger than generic event storage, but it is specialized. It does not
amount to a general property-state history for arbitrary object attributes.

Spatial positions and regions also exist as evidence-linked structures, with
explicit coordinate-frame compatibility checks. They are not intrinsic fields
on the Event object.

## Test campaign coverage

`tests/knowledge/test_event_situation_exploration.py` covers:

1. Event identity and typed references.
2. Participant roles and multi-participant events.
3. Repeated event creation versus proposition interning.
4. Event storage versus evidence-backed occurrence.
5. Multiple propositions describing one event.
6. Event-to-event and event-to-proposition references.
7. Explicit temporal and causal relation propositions.
8. Snapshot round-tripping of event identities and references.
9. Event-linked quantity-state changes and required occurrence evidence.

A passing test means only that the tested behavior is supported by the current
implementation. It does not prove that the system has general event reasoning.

## Current architectural gaps

| Area | Current support | Remaining gap |
|---|---|---|
| Event identity | Typed `EventId`; each creation gets a new ID | No explicit duplicate-detection or event co-reference adjudication |
| Event participants | Arbitrary named `Argument` roles | No role ontology or predicate-specific validation of event roles |
| Event occurrence | Can be asserted as a proposition with evidence | No intrinsic event occurrence lifecycle |
| Event time | Can be described by propositions | No intrinsic timestamp, interval, duration, or temporal normalization |
| Event location | Can be described by propositions; spatial records exist | No unified event-location contract |
| Event relationships | Can be represented as propositions | No general temporal/causal interpretation established here |
| Reasoner integration | TripleReasoner can inspect Event referents and retain them in traces | No event-specific inference or event-frame query API established here |
| Object property change | Proposition/evidence records can describe different states | No generic before/after state-transition model for all properties |
| Quantity change | Dedicated evidence-linked observation and acquisition path | Specialized to quantity; not a general situation model |
| Conversation surface | CBit parser and query support propositions | No ordinary tuple syntax or interface method for constructing event frames |
| Proof and occurrence | Evidence/proof attaches to propositions | No automatic rule from event structure alone to occurrence or causation |

## Design constraints for future work

1. Do not turn every event participant into another universal CBit slot.
2. Keep the canonical CBit relation shape separate from event-frame participant
   roles.
3. Do not treat event creation as evidence that an event occurred.
4. Do not merge events merely because their action and participants match.
5. Do not infer causation from temporal order, shared participants, or a
   quantity change alone.
6. Keep unknown/unlabelled referents distinct from missing or invalid IDs.
7. Keep propositions about one event separate so evidence for one description
   does not silently support every other description.
8. Do not add general temporal or causal inference until its semantics, scope,
   counterexamples, and proof requirements are defined.
9. A future event input surface must preserve the translator/reasoner boundary:
   the translator formats structured event information; it does not decide
   whether an event occurred or what caused it.

## Recommended next investigation

After this characterization suite is run locally, the next major campaign
should test cross-module integration rather than add more event fields:

- Can an event-linked proposition be inspected and explained through the
  existing reasoner without losing its event referent?
- Can event-linked quantity changes be queried with the correct before/after
  evidence and derivation?
- Can two descriptions be linked to one event without evidence leakage?
- Can a situation grouping connect several events and propositions while
  preserving independent identities?
- Can temporal and causal queries refuse unsupported conclusions?

Only after those tests should a general situation/frame abstraction be
considered. The current evidence supports retaining the small Event frame and
building explicit relationships around it, not expanding CBit itself.
