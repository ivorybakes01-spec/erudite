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

## CBit-only dialogue protocol

The user-facing CBit ingress is `ConversationLoop.handle_cbit()`, backed by
`CBitDialogueProtocol`. It accepts one explicit communication envelope and
does not parse, translate, or infer intent from free-form English.

Examples:

```text
(USER ASSERT ERU FOURTH=CONTENT:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))
(USER ASK ERU FOURTH=QUESTION:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))
(USER ANSWER ERU FOURTH=ANSWERS:COMMUNICATION_1)
(USER CHANGE_TOPIC ERU FOURTH=NEW_TOPIC:(PROJECT IS ERUDITE))
```

Content-bearing acts require their predicate-specific fourth role and a nested
simple CBit triple. Event references use explicit communication event IDs.
Unsupported shapes, unknown endpoints, wrong roles, and non-CBit text are
rejected rather than guessed. This initial envelope version carries simple
nested triples; extended proposition payloads require a future explicit
reference/payload design and are not silently flattened.

Eru can explicitly ask the user for clarification through
`ConversationLoop.ask_user_cbit()`. It records a generated ERU-originated ASK
event and returns an envelope such as
`(ERU ASK USER FOURTH=QUESTION:(PROJECT HAS_VERSION V1))`. The user answers
with `(USER ANSWER ERU FOURTH=ANSWERS:ERU_QUESTION_1)`; the reference must
identify a prior ERU ASK event. The question remains open until that linked
answer event is received. Generated questions are numbered separately from
incoming communication events and are restored from the ledger.

Eru's generated output has a CBit response envelope such as
`(ERU GENERATE_RESPONSE USER FOURTH=RESPONDS_TO:COMMUNICATION_1)`; when a
supported proposition answers the request, the response CBit is returned
separately. Generation is not delivery. The internal status field is runtime metadata. Its CBit-facing representation
is `(ERU DIALOGUE_STATUS STATUS_TOKEN)`; this is protocol metadata and must
not be inserted into semantic/world knowledge as a factual proposition.

The CBit protocol shares the communication ledger's `COMMUNICATION_n` and
`ERU_GENERATION_n` event identity scheme, so resumed sessions continue their
event numbering. The older typed-message `handle()` path remains available
for compatibility and internal tests; direct CBit interaction should use
`handle_cbit()`.

## Evidence boundary

Each event has an origin: OBSERVED, GENERATED, REPORTED, or INFERRED. This origin applies to the occurrence of the communicative action itself. When Eru directly receives a user's greeting, assertion, question, or other act, the occurrence is OBSERVED and established: the action happened. It is not a tentative claim about whether the action happened. When Eru constructs an outgoing response, the established event is GENERATE_RESPONSE with an INTENDED_ACT component. This records composition, not performance of the intended communicative act; it does not establish external delivery or receipt.

When the occurrence is only REPORTED (for example, someone says that John greeted Maria), that report may be mistaken or false. An INFERRED occurrence is likewise not directly established. Attribution also remains distinct: a claim about who performed an action must be supported by the relevant source/identity mechanism.

The truth of communicated content is a separate question. Observing an assertion establishes that the assertion act occurred, not that the proposition asserted is true.

A request does not mean its requested action occurred. Disagreement does not prove the disputed proposition false. An answer does not become evidence for its content merely because it is an answer.

## Action vocabulary

The initial registry covers social acts (GREET, THANK, FAREWELL, APOLOGIZE), information acts (ASSERT, INFORM, REPORT, EXPLAIN), inquiry and response (ASK, ANSWER, CLARIFY, ACKNOWLEDGE), direction (REQUEST, COMMAND, SUGGEST, INVITE), position (AGREE, DISAGREE, CORRECT), commitments (PROMISE, OFFER, ACCEPT, REFUSE), expression (JOKE, COMPLAIN, PRAISE), and conversation management (INTERRUPT, REPEAT, REPHRASE, CHANGE_TOPIC).

Each action declares its own content requirement and optional/required fourth role. The registry can be extended without changing the event structure.

## Integration and limitations

Conversation turns carry a structured communication event alongside their existing response, trace, and evidence results. The existing question and assertion reasoning paths remain in place. INFORM and REPORT use the existing evidence-recording path while retaining distinct communicative predicates in the event record.

Each ConversationLoop assigns separate ordered IDs to incoming events (`COMMUNICATION_n`) and Eru response-generation events (`ERU_GENERATION_n`). Both are retained in the session-local history. An incoming event is OBSERVED; a response-generation event is GENERATED and uses `GENERATE_RESPONSE` with an `INTENDED_ACT` component. This does not falsely assert that Eru performed the intended act before delivery. The generation event links to an incoming ASK through separate related-event metadata. A later transport integration must record actual delivery/receipt independently. An incoming answer may supply `reply_to_event_id`; the loop verifies that the referenced event exists in that conversation and is an ASK event. Missing links are not fabricated. Without a ledger configured, this history is session-local. An optional SQLite-backed
`CommunicationLedger` makes it durable. Configure a `CommunicationLedger`
instance and an explicit `communication_session_id` on `ConversationLoop`.
The incoming event is committed before reasoning side effects; the response-
generation event is committed after Eru composes it. A crash between these
points leaves an accurate partial history rather than inventing a response.
Each individual append is transactional. Reopening the same session restores
its prior events
and resumes the incoming `COMMUNICATION_n` sequence; a new session ID creates
a separate history. Event IDs are unique within a session.

The ledger stores action predicate, actor label, recipient, original content,
predicate-specific fourth component, origin, related event ID, recording time,
and a global sequence. It does not write message content into the semantic
knowledge base and does not reinterpret a communication record as proof that
its content is true. The current actor value remains the message's declared
speaker; authentication of that identity is a separate adapter responsibility.
The current actor value remains the message's declared
speaker unless an adapter explicitly supplies `ActorAttribution.VERIFIED`
together with an authentication evidence reference. The default is
`DECLARED`, not verified. `UNKNOWN` is available when the adapter cannot
identify the actor; `INTERNAL` is reserved for Eru-generated and transport
events. A speaker label is therefore not identity proof.

Transport lifecycle records are distinct from response generation:
`GENERATE_RESPONSE` means Eru composed a response; `TRANSPORT_HANDOFF`
means a transport adapter accepted it; `DELIVERY_CONFIRMED` means that
adapter confirmed delivery; `RECEIPT_CONFIRMED` means a receiving endpoint
confirmed receipt; and `DELIVERY_FAILED` records a failure after handoff.
These states are not interchangeable, and receipt does not mean a human read
or understood the message. The ledger enforces the progression
generated → handoff → delivered → receipt, or generated → handoff → failed.
It rejects delivery without handoff, receipt without delivery, duplicate
states, and transitions after failure. A transport adapter must call
`ConversationLoop.record_transport_status()` only when it has the
corresponding observation; the core does not invent delivery confirmations.

The ledger schema is versioned for hash payloads. Existing version-1 records
retain their original hash interpretation after the attribution columns are
added; new records use version 2 and include attribution metadata in their
integrity hash.

Ledger rows form a SHA-256 hash chain over canonical record data. The
`verify()` operation detects changes, removals, reordering, or insertion that
break the recorded chain. This is tamper evidence, not cryptographic
authentication or protection against an operator who can rewrite the database
and recompute the chain. The ledger is append-only through its public API;
direct database access can still alter storage.

## Conversation state model

`ConversationStateModel` is a deterministic reducer over communication events.
It tracks dialogue state separately from semantic/world knowledge and exposes an
immutable snapshot on each `ConversationTurn`.

- Topics are created only by an explicit `CHANGE_TOPIC` event. Ordinary
  mentions do not silently become topic transitions.
- Questions remain open until a distinct `ANSWER` event explicitly links to
  their event ID. An Eru `GENERATE_RESPONSE` event is only composition; it
  does not count as an answer occurrence or delivery.
- Corrections, disagreements, agreements, and retractions are stored as
  distinct position events. They do not rewrite the truth status of a CBit.
- Promises and offers create pending commitment records. Fulfilment or
  withdrawal requires an explicit outcome operation referencing a known
  communication evidence event; making a promise is not fulfilment.
- Reference identities are themselves explicit CBit triples and are registered
  with candidate event IDs. A single candidate is still provisional; multiple
  candidates are marked ambiguous. Only an explicit resolution operation
  selects a referent. No English pronoun parser participates in this model.

Event application is idempotent for the same event ID and same event content;
reusing an ID for different content is rejected. State is reconstructed by
replaying durable communication-ledger events when a loop is opened with a
ledger. The state model itself is a projection, not an independent durable
store. It does not infer topics or referents from natural-language phrases, and does
not claim that a referenced proposition is true. Transport events do not
automatically prove a person read or understood a response.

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
