# Eru — Everyday Examples

This companion is for people using Eru. It shows the intent behind common interactions and the current CBit forms where a protocol example is available.

**Status reminder:** The strict CBit dialogue protocol is implemented as a component. The goal and waypoint operations are implemented in a separate component API and are not yet routed through the main dialogue loop. These examples document the contracts; they do not claim that a finished B1 application currently exposes every operation.

## 1. Give Eru a proposition

**Purpose:** Record information you are supplying.

```text
(USER ASSERT ERU FOURTH=CONTENT:(DOG CAN BARK))
```

**Expected meaning:** “I am reporting that DOG CAN BARK.”

**Important:** Eru records the proposition as user-reported evidence. It does not independently verify the proposition merely because it was supplied.

## 2. Ask Eru about a proposition

**Purpose:** Ask what the available knowledge supports.

```text
(USER ASK ERU FOURTH=QUESTION:(DOG CAN BARK))
```

If the proposition is supported, the response can include the canonical proposition and an `ANSWERED` status. If not, Eru can return `UNKNOWN`.

**Remember:** UNKNOWN is not the same as false.

## 3. Ask about something not in the knowledge base

```text
(USER ASK ERU FOURTH=QUESTION:(DRAGON CAN FLY))
```

If Eru has no relevant support, the appropriate result is unknown. It should not invent a fact to fill the gap.

## 4. Link an answer to a question Eru asked

Suppose Eru previously generated:

```text
(ERU ASK USER FOURTH=QUESTION:(ROBOT HAS_SENSOR CAMERA))
```

The question has an event identifier, for example `ERU_QUESTION_1`. The current answer envelope can link a user response to that question:

```text
(USER ANSWER ERU FOURTH=ANSWERS:ERU_QUESTION_1)
```

**Current limitation:** This operation records the answer-to-question link, but the current envelope does not carry the answer's proposition content. The complete answer-content and provenance workflow is a B1 integration requirement. Do not treat this event link alone as the user's substantive answer.

## 5. Register a reference

**Purpose:** Create a reference that can later be resolved to a particular earlier communication event.

```text
(USER REGISTER_REFERENCE ERU FOURTH=REFERENCE:(R1 REFERS_TO OBJECT))
```

This registers a reference called `R1`. It does not decide what the object is.

## 6. Add a possible referent

```text
(USER ADD_REFERENCE_CANDIDATE ERU FOURTH=CANDIDATE:(R1 CANDIDATE COMMUNICATION_3))
```

The candidate must identify a valid earlier communication event in the same session. Adding a candidate is not the same as proving it is the intended referent.

## 7. Resolve a reference explicitly

```text
(USER SELECT_REFERENCE ERU FOURTH=SELECTION:(R1 SELECTS COMMUNICATION_3))
```

This is an explicit selection. Eru should not silently choose between ambiguous candidates.

## 8. Propose a goal

The agent-state component supports a proposed goal:

```text
(USER PROPOSE_GOAL G1 FOURTH=GOAL:(ERU EXPLORE AREA))
```

The goal begins as `PROPOSED`. The operation also needs the source communication event ID supplied by its caller. This state API is not yet integrated into the main dialogue loop.

## 9. Review a goal

A separate review can activate a proposed goal:

```text
(USER REVIEW_GOAL G1 FOURTH=STATUS:ACTIVE)
```

The caller must supply the review event ID. A goal does not become active merely because it was proposed.

## 10. Inspect one goal

```text
(USER INSPECT_GOAL G1)
```

The response reports the goal's status, CBit content, origin, and available source/review event references.

## 11. Inspect all goals

```text
(USER INSPECT_GOALS ALL)
```

This returns the known goal identifiers and their statuses.

## 12. Inspect Eru's affect-like control signals

```text
(USER INSPECT_AFFECT ALL)
```

The state component reports bounded internal control dimensions such as curiosity, caution, frustration, progress satisfaction, and significance. These are operational signals. They should not be interpreted as proof of human-like subjective feelings, and they do not override evidence or permissions.

## 13. Record a waypoint

The agent-state API accepts a waypoint with an explicit environment, world identity, purpose, epistemic status, and optional coordinates. The payload is JSON:

```text
(USER RECORD_WAYPOINT W1 FOURTH=WAYPOINT:(W1 LOCATED_IN WORLD) DATA=JSON:"{\"label\":\"Base\",\"environment\":\"minecraft\",\"world_id\":\"world-1\",\"purpose\":\"Return location\",\"epistemic_status\":\"REPORTED\",\"x\":12,\"y\":64,\"z\":-8}")
```

The caller must also supply the source communication event ID.

A waypoint is a remembered location, not a guarantee that the location still exists, is safe, or can be reached.

## 14. Inspect a waypoint

```text
(USER INSPECT_WAYPOINT W1)
```

This retrieves the stored waypoint details.

## 15. Inspect all waypoints

```text
(USER INSPECT_WAYPOINTS ALL)
```

The state component returns the stored waypoints. Environment and world identity matter: coordinates from one world must not be assumed to identify the same place in another.

## 16. When Eru disagrees

A user may supply a claim that conflicts with existing evidence. The correct behavior is not to erase the conflict or automatically accept the newest statement. Eru should preserve the competing information, identify the conflict, and explain what evidence supports each side.

## 17. When Eru cannot answer

If the available evidence does not support a conclusion, Eru should leave the question unresolved. Supplying more relevant information may help, but repeated statements do not automatically become independent corroboration.

## 18. When an action is refused

A refusal may mean the required observation is missing or stale, the proposed action is not supported, or the action has not been authorised. Do not work around a refusal by pretending old information is current or by bypassing an emergency stop.

## Quick reminders

- Reported does not mean verified.
- Remembered does not mean currently true.
- A candidate does not mean selected.
- A proposed goal does not mean active.
- A plan does not mean executed.
- An observation does not mean permanent knowledge.
- Unknown does not mean false.
