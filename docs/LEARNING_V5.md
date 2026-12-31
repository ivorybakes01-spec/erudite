# Learning v5 — crash-recoverable answer processing

Learning v5 adds a durable answer-intent journal around the v3/v4 dialogue
bridge. It addresses the failure window where the hypothesis registry may have
been updated but the dialogue database has not yet recorded the completed
answer.

## Processing protocol

1. Validate the answer identifiers and durably insert a `PENDING` intent.
2. Apply the answer through `LearningDialogueBridge`.
3. Mark the intent `APPLIED` only after the bridge returns successfully.
4. On restart, call `recover_pending()` to replay outstanding intents.

The journal is keyed by session and question. A question cannot acquire a
different answer event or proposition after its intent has been recorded.
SQLite uses an immediate write transaction and a busy timeout when creating
intents.

## Why replay is safe

The existing `HypothesisRegistry.attach_evidence` operation is idempotent for
the same evidence ID and stance. The dialogue bridge also returns its stored
resolution after a completed answer is retried. Therefore:

- crash before the registry update: replay applies it;
- crash after registry update but before dialogue completion: replay does not
  duplicate the hypothesis evidence;
- crash after dialogue completion but before journal completion: replay reads
  the bridge's stored answer and marks the journal applied.

This is a recoverable, at-least-once processing protocol built on idempotent
effects, not a distributed atomic transaction.

## API

`RecoverableLearningDialogue(bridge, database_path)` must use the same SQLite
database path as its `LearningDialogueBridge`.

- `answer(...)` records intent before applying it.
- `handle_answer(envelope, ...)` validates the strict CBit answer reference.
- `pending()` lists outstanding intents.
- `recover_pending()` retries outstanding intents after restart.

A stale or invalid intent remains pending and raises during recovery so it can
be reviewed. It is not silently discarded or converted into a negative answer.
The caller should stop automated recovery on such an exception and handle the
case explicitly.

## Boundaries

The SemanticCore and hypothesis registry still have their own persistence
lifecycle. This journal cannot make them atomically commit with SQLite. It
depends on the hypothesis registry's idempotent evidence attachment and on
the caller restoring the same canonical workspace before recovery. The
trusted ingress adapter still owns speaker authentication, communication
ledger event creation, and canonical proposition creation.

No question is automatically replaced, no evidence is fabricated, and no
hypothesis is automatically confirmed or rejected.

## Validation

Run:

```bash
python -m unittest tests.knowledge.test_learning_coordinator tests.runtime.test_learning_dialogue tests.runtime.test_learning_recovery -v
python -m unittest discover -s tests -v
```
