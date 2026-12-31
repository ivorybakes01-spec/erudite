# CBit Reference Resolution v1

## Purpose

Reference resolution is dialogue state, not world-knowledge inference. Eru may collect candidate event identities and ask the user to choose, but it must never silently select a referent. A selected event identifies what a reference denotes; it does not establish the truth of that event's content.

## Canonical protocol

Every operation is a CBit communication envelope from USER to ERU. The nested payload is one simple CBit triple. Event IDs and reference IDs are uppercase CBit labels.

### Register a reference

`(USER REGISTER_REFERENCE ERU FOURTH=REFERENCE:(R1 REFERS_TO OBJECT))`

This creates reference R1 with no candidates. Registration is idempotent only when the same event ID is replayed; a second registration of R1 is rejected.

### Add candidates

`(USER ADD_REFERENCE_CANDIDATE ERU FOURTH=CANDIDATE:(R1 CANDIDATE COMMUNICATION_3))`

`(USER ADD_REFERENCE_CANDIDATE ERU FOURTH=CANDIDATE:(R1 CANDIDATE COMMUNICATION_7))`

Each candidate must identify an event already present earlier in the same session ledger. Duplicate candidate insertion is rejected or treated as an idempotent replay only when it is the same event. Candidate order is ledger order; no ranking implies correctness.

### Ask for clarification

When a reference has more than one candidate, Eru emits a generated CBit question whose content identifies the reference and the available candidate IDs. It does not choose a candidate. The question itself is a normal generated ASK event and is linked to the reference by a related event ID.

### Select a candidate

`(USER SELECT_REFERENCE ERU FOURTH=SELECTION:(R1 SELECTS COMMUNICATION_7))`

The selected event must already be in R1's candidate set. Selection is a user adjudication of reference identity, not an assertion that the selected event is true. A resolved reference cannot be silently changed; changing it requires an explicit correction/reopen operation in a later version.

## Event and replay model

The protocol uses ordinary `CommunicationEvent` ledger entries with distinct predicates:

- `REGISTER_REFERENCE`
- `ADD_REFERENCE_CANDIDATE`
- `SELECT_REFERENCE`

Their nested CBit payload is preserved in `content` and the predicate-specific fourth role/value. The state reducer applies these events in ledger order. No direct, unlogged state mutation is permitted through the protocol.

Replay reconstructs the same reference records from the ledger. Invalid event order fails closed: a candidate before registration, a candidate for an unknown event, a selection before candidates exist, or a selection outside the candidate set is rejected.

## State transitions

- Registration: no candidates -> `UNRESOLVED`.
- First candidate: `UNRESOLVED` with one candidate; still not resolved.
- Second or later distinct candidate: `AMBIGUOUS`.
- Explicit valid selection: `RESOLVED`.
- No candidate count, recency, lexical similarity, or model confidence can cause `RESOLVED`.

## Safety and invariants

1. All referent candidates are exact communication event IDs in the same session.
2. Candidate events must precede the event that adds them.
3. A selection must be a member of the registered candidate set.
4. The selected event ID is retained alongside the complete candidate set and selecting event ID.
5. Reference resolution never writes to the semantic knowledge store, promotes evidence, or changes proposition assessments.
6. The generated clarification event is not itself a user selection and cannot resolve a reference.
7. Replaying the same ledger must reproduce the same state; duplicate event IDs with different content remain a hard collision.
8. The protocol does not parse English pronouns, infer referents from wording, or flatten extended CBits.

## Required tests

- Parse and reject malformed operation envelopes and incorrect predicate-specific roles.
- Register reference, add one candidate, and verify it remains unresolved.
- Add multiple candidates and verify ambiguity.
- Reject candidate IDs not already in the session ledger.
- Reject candidate additions before registration.
- Generate clarification and verify it does not resolve the reference.
- Accept explicit selection from the candidate set.
- Reject selection outside the candidate set and selection for unknown references.
- Verify reference resolution does not mutate semantic knowledge.
- Close and reopen the ledger; verify identical reference state and IDs.
- Verify hash-chain integrity after the full lifecycle.
- Verify that replaying the same events is deterministic and event-ID collisions fail closed.

## Implementation status

Implemented in the CBit dialogue protocol:

- The three operation predicates are accepted only with their exact predicate-specific fourth roles.
- Each operation is persisted as a normal communication event and applied by the deterministic state reducer.
- Candidate events must already exist earlier in the same session.
- One candidate remains unresolved; two or more candidates become ambiguous.
- A generated clarification ASK is emitted when a second distinct candidate makes the reference ambiguous. This ASK is a prompt only and does not resolve the reference.
- Only an explicit SELECT_REFERENCE event can resolve the reference.
- The reducer records the selected event and the selecting event ID.
- Before an event is appended, the protocol validates the state transition against a replayed preview. Invalid operations therefore do not enter the durable ledger.
- Ledger reconstruction replays the same operations and restores reference state.

The implementation intentionally does not infer reference candidates from English, rank candidates, or modify semantic knowledge. Reference identity and proposition truth remain separate.
