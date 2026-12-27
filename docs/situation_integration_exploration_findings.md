# Situation integration exploration findings

## Scope

This campaign checks whether the existing semantic core can compose events,
propositions, evidence, spatial observations, and state descriptions into
situation-like structures. It intentionally does not add a first-class
`Situation` class, registry, or inference rules.

## What the current model can compose

- A concept can serve as an explicit situation anchor.
- Events can be linked to that anchor by ordinary propositions such as
  `IN_SITUATION(EVENT=e, SITUATION=s)`.
- Multiple events can reference one anchor while retaining distinct EventIds.
- Multiple propositions can describe one event; evidence remains attached to
  the exact proposition it supports or challenges.
- Spatial positions remain attached to a proposition and its evidence.
- Before/after property descriptions can be represented as separate claims.
- Snapshot serialization preserves event, proposition, and evidence references.
- The TripleReasoner can inspect and explain an explicitly represented
  membership proposition without expanding it into unstated members.

These are composition and persistence capabilities. The label
`IN_SITUATION` is not a built-in predicate definition merely because a test
uses it. A stored membership proposition is not automatically supported.

## Important boundaries exposed

### No native situation container

The semantic core has no `Situation` registry or retrieval API. A concept plus
explicit propositions can act as a lightweight anchor, but there is no native
membership validation, grouping query, lifecycle, or situation-level proof
object. This may be sufficient for an initial representation layer; it is not
yet a complete situation abstraction.

### No event chronology

Event insertion order is storage order, not world time. Event frames have no
intrinsic timestamp or interval. Temporal order requires an explicit
proposition and its own evidence; causal interpretation requires a separate
explicit claim and its own evidence. Neither follows from shared participants,
event labels, or sequence of creation.

### No general property transition model

Two supported propositions can describe different states of one object, but
the semantic core does not automatically connect them as a transition. The
specialized quantity-change path remains stronger: it links supported before
and after quantity states to a supported occurrence claim and checks event
participants. There is no equivalent generic contract for arbitrary properties
such as open/closed, powered/unpowered, or owned-by.

### Evidence remains proposition-specific

Evidence for event occurrence does not support location, participant, state,
or causal descriptions. Even multiple descriptions of one event retain
independent assessments. Conflicting positive and negative claims are
preserved rather than silently collapsed into one state.

### Spatial observations are not event fields

A spatial position is linked to a proposition and evidence. It is not
automatically the event's location, and positions in incompatible frames must
not be compared as though they shared coordinates.

## Recommendation

Do not add a broad `Situation` class yet. The existing concept + proposition
composition is enough to represent a simple grouping without changing CBit or
event identity. The missing capability is not primarily a container: it is a
well-defined, evidence-backed query contract over membership and state history.

Before implementation, specify:

1. Whether a situation anchor is an ordinary concept or a distinct typed ID.
2. Whether membership is a proposition, a registry edge, or both.
3. How membership is assessed and whether nested situations are allowed.
4. How state observations are ordered when no reliable timestamp exists.
5. How a property transition links before/after claims, the event, and evidence.
6. Whether transition derivation is permitted only with explicit event-role
   compatibility, analogous to quantity changes.
7. How conflicting observations and retractions affect a current-state view.

No general causal or temporal inference should be added as a side effect of
these representation decisions.
