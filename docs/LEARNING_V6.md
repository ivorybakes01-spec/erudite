# Learning v6 — Integrated CBit Runtime

## Purpose

Learning v1-v5 provide discovery, held-out review, structured missing-property
questions, evidence-backed answer resolution, durable question identity, and
crash-recoverable answer intents. V6 supplies the composition boundary that
makes those services usable alongside the existing CBit conversation loop.

The public entry point is `eru.runtime.EruditeRuntime`.

## Lifecycle

```python
from eru.dev import DeveloperInterface
from eru.runtime import EruditeRuntime

interface = DeveloperInterface()

with EruditeRuntime(
    interface,
    "data/erudite-learning.sqlite",
    session_id="main",
) as eru:
    eru.recover_pending()

    review, questions = eru.review_and_issue()
    for question in questions:
        print(question.cbit)
```

The emitted question is a CBit message envelope referencing a durable question
record. The underlying learning query remains a unary SemanticCore proposition;
the runtime does not invent an object or generic property triple.

Ordinary CBit conversation messages are passed to the existing
`ConversationLoop` without reinterpretation:

```python
turn = eru.handle("QUESTION: ASK (COPPER CONDUCTIVE)")
```

A learning answer is routed through the durable journal:

```python
from eru.runtime import ConversationMessage, MessageAct

answer = eru.handle(
    ConversationMessage(
        MessageAct.ANSWER,
        "(USER ANSWER ERU FOURTH=ANSWERS:LEARNING_QUESTION_<64_HEX_DIGEST>)",
    ),
    proposition_id="<canonical-unary-proposition-id>",
    answer_event_id="<stable-ingress-event-id>",
)
```

Replace the placeholders with the exact reference returned in
`IntegratedLearningQuestion.question_id`, the canonical proposition ID, and
the stable event ID from the ingress adapter. The proposition must already
exist in the same SemanticCore and have direct evidence recorded.

## Integration boundary and guarantees

- `EruditeRuntime` owns one `LearningCoordinator`, one
  `LearningDialogueBridge`, one `RecoverableLearningDialogue`, and one
  existing `ConversationLoop`, all sharing the supplied
  `DeveloperInterface`.
- The bridge and recovery journal share one SQLite database.
- `review_and_issue()` returns the review plus durable CBit question
  envelopes. Repeated reviews reuse an outstanding question's original event
  identity and do not re-issue an answered question.
- `handle()` delegates non-ANSWER acts to `ConversationLoop`. ANSWER acts
  require a valid issued CBit question reference and a canonical proposition
  ID; they pass through the v5 recovery journal and v4 stale-question checks.
- `open_learning_questions()`, `pending_answers()`, and
  `recover_pending()` expose restart and inspection operations.
- The caller must restore the same canonical SemanticCore / hypothesis
  workspace before recovery. SQLite dialogue records do not serialize or
  restore SemanticCore itself.
- The trusted ingress adapter remains responsible for speaker authentication,
  stable communication-event identity, parsing/recording the answer's native
  unary proposition, and attaching direct evidence. A speaker string inside a
  message is not authentication. This runtime does not create evidence or
  infer the answer proposition from the CBit reference.
- Recovery is at-least-once processing with idempotent hypothesis evidence
  attachment, not a distributed atomic transaction across SemanticCore,
  HypothesisRegistry, and SQLite.
- Learning remains review-only: matching evidence does not automatically
  confirm a hypothesis; counterexamples do not automatically reject one.

## Tests

Run the focused integration and existing learning suites:

```bash
python -m unittest tests.runtime.test_integrated_runtime tests.knowledge.test_learning_coordinator tests.runtime.test_learning_dialogue tests.runtime.test_learning_recovery -v
python -m unittest discover -s tests -v
```
