# Communication Model v1

## Purpose

Communication is represented as action. A communicative action is not automatically a claim about the world, and its optional content is not automatically established as true.

The model separates the action predicate, participants, optional or required content, the predicate-specific fourth component, and the evidence origin of the communication event.

## CBit representation

A greeting requires no propositional content:

`(JOHN GREET MARIA)`

An assertion uses its own fourth role:

`(JOHN ASSERT MARIA FOURTH=CONTENT:CBIT_DOG_CAN_BARK)`

A question uses a different role:

`(JOHN ASK MARIA FOURTH=QUESTION:CBIT_DOG_CAN_BARK)`

A request uses another role:

`(JOHN REQUEST MARIA FOURTH=REQUESTED_ACTION:CBIT_OPEN_DOOR)`

An answer may reference the question it answers:

`(MARIA ANSWER JOHN FOURTH=ANSWERS:EVENT_17)`

The fourth roles are predicate-specific, not interchangeable universal slots. The fourth component is omitted when it is not applicable. No placeholder is inserted.

## Evidence boundary

Each event has an origin: OBSERVED, REPORTED, or INFERRED. These describe how Eru knows the communication event occurred. They do not determine whether any proposition carried in its content is true.

Observing an assertion event supports that the assertion act occurred in the observed interaction. It does not independently support the proposition asserted.

A request does not mean its requested action occurred. Disagreement does not prove the disputed proposition false. An answer does not become evidence for its content merely because it is an answer.

## Action vocabulary

The initial registry covers social acts (GREET, THANK, FAREWELL, APOLOGIZE), information acts (ASSERT, INFORM, REPORT, EXPLAIN), inquiry and response (ASK, ANSWER, CLARIFY, ACKNOWLEDGE), direction (REQUEST, COMMAND, SUGGEST, INVITE), position (AGREE, DISAGREE, CORRECT), commitments (PROMISE, OFFER, ACCEPT, REFUSE), expression (JOKE, COMPLAIN, PRAISE), and conversation management (INTERRUPT, REPEAT, REPHRASE, CHANGE_TOPIC).

Each action declares its own content requirement and optional/required fourth role. The registry can be extended without changing the event structure.

## Integration and limitations

Conversation turns carry a structured communication event alongside their existing response, trace, and evidence results. The existing question and assertion reasoning paths remain in place. INFORM and REPORT use the existing evidence-recording path while retaining distinct communicative predicates in the event record.

This version establishes event structure and action schemas; it does not claim complete pragmatic understanding or automatic cross-turn event resolution. Each ConversationLoop assigns an ordered event ID and retains an in-memory communication history. An answer may supply `reply_to_event_id`; the loop verifies that the referenced event exists in that conversation and is an ASK event. When Eru generates an ANSWER, the returned turn exposes `response_to_event_id` pointing to the incoming ASK event. Missing links are not fabricated. This history is session-local and is not yet a durable event ledger.

## Structured content references

When communicative content is already supplied as a simple CBit triple, the event
preserves it as a nested proposition fourth component rather than flattening its
fields into one synthetic token. For example:

`(JOHN ASSERT ERU FOURTH=CONTENT:(DOG CAN BARK))`

`(JOHN ASK ERU FOURTH=QUESTION:(DOG CAN BARK))`

The CBit parser validates the nested triple. Nested CBits with additional
components are rejected by this communication reference path until their
component semantics are explicitly supported. Ordinary non-CBit message text
remains text on the event and receives a token reference only where the action
schema requires a fourth component. This representation still records what was
communicated; it does not establish that the nested proposition is true.
