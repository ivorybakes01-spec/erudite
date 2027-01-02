# Memory Runtime v1

## Purpose

Memory Runtime v1 connects the existing Memory Core, episodic store, memory
formation policy, memory intelligence, and typed memory structure behind one
lifecycle API. It is a coordinator over existing stores, not a second memory
database and not a truth engine.

The runtime is available as `EruditeRuntime.memory_runtime` when a
`MemoryCore` is configured directly or through its `ConversationLoop`.
It remains `None` when no autobiographical memory store is configured.

## Lifecycle

1. **Capture:** validate a `MemoryDraft`, assess explicit retention signals,
   and place it in bounded working memory.
2. **Review:** return the retention assessment and, for persistent records,
   read-only association and possible-revision candidates.
3. **Adjudicate:** explicitly accept or decline promotion. Only an accepted
   decision writes a working-memory record to long-term memory.
4. **Associate:** explicitly adjudicate a typed relationship before creating
   a persistent memory link.
5. **Revise:** explicitly adjudicate a revision. Memory Core preserves the
   previous content and provenance in its append-only event history.
6. **Retrieve:** rank working, long-term, and episodic records together while
   retaining their source type, score, and matched terms.

## Example

```python
from eru.knowledge.stores.memory_core import (
    EpistemicStatus, LongTermMemoryStore, MemoryCore, MemoryDraft,
    MemoryKind, MemoryOrigin,
)
from eru.runtime.memory_runtime import MemoryRetentionSignals, MemoryRuntime

store = LongTermMemoryStore("eru-memory.sqlite3")
core = MemoryCore(store)

with MemoryRuntime(core) as memory:
    captured = memory.capture(
        MemoryDraft(
            kind=MemoryKind.PROJECT,
            content="Build the Eru memory system.",
            origin=MemoryOrigin.USER_CONFIRMED,
            source="project planning",
            epistemic_status=EpistemicStatus.REPORTED,
            importance=0.9,
            tags=("eru", "memory"),
        ),
        signals=MemoryRetentionSignals(
            explicitly_keep=True,
            future_relevance=0.9,
        ),
    )

    review = memory.review(captured.memory_id)
    # Review is read-only. Promotion remains a separate decision.
    persistent = memory.promote(
        captured.memory_id,
        adjudicator="USER",
        rationale="Explicitly retained as a long-term project",
        accepted=True,
    )
```

The example's explicit keep instruction makes a persistent candidate. It does
not itself persist the record. The later `promote` call is the separate
adjudication step. The original `epistemic_status` is preserved: adjudicating
retention does not adjudicate the truth of the content.

## API

- `capture(draft, signals, memory_id=None)`: assess and place in working memory.
- `rehearse(memory_id)`: increment working-memory rehearsal count.
- `review(memory_id, signals, association_limit, revision_limit)`: produce a
  read-only review packet.
- `promote(memory_id, adjudicator, rationale, accepted)`: explicitly accept
  or decline long-term persistence.
- `revise(memory_id, content, adjudicator, rationale, ...)`: apply an
  adjudicated non-destructive revision.
- `link(source_memory_id, relation, target_memory_id, adjudicator, rationale)`:
  create a provenance-bearing typed association.
- `retrieve(query, limit)`: search working, long-term, and episodic memory.
- `experience_patterns(...)`: inspect repeated recorded action tuples without
  turning recurrence into a causal rule.
- `decisions(memory_id)`: inspect the runtime's adjudication history.
- `record_episode(draft, steps)`: record a structured experience when the
  episodic store is configured.

## CBit read-only interface

The CognitiveRuntime exposes these read-only requests:

- `(ERU REQUEST_MEMORY_SEARCH QUERY_<UTF8HEX>)`
- `(ERU REQUEST_MEMORY_REVIEW MEMORY_<UTF8HEX>)`
- `(ERU REQUEST_MEMORY_DECISIONS MEMORY_<UTF8HEX>)`

Use `CognitiveRuntime.encode_reference("QUERY_", query)` or
`CognitiveRuntime.encode_reference("MEMORY_", memory_id)` to create reversible
uppercase-hex labels. Search results return CBit memory/episode references and
a readback that retains origin, epistemic status, source, score, and matched
terms. Review and decision requests do not mutate memory.

Promotion, revision, and typed-link adjudication remain explicit runtime API
operations. There are no CBit mutation requests until their adjudication
envelope is fully specified.

## Conversation integration

When a MemoryCore is configured, ConversationLoop and EruditeRuntime share one
MemoryRuntime instance. Every incoming turn is retained in working memory and
the episodic history, while a
typed message-act heuristic supplies an inspectable retention assessment:

- DISAGREEMENT: persistent candidate, pending explicit review.
- CLARIFICATION: review required.
- ANSWER, REQUEST, ASSERTION, QUESTION, and social acknowledgments use lower
  retention signals.
- GREETING, THANKS, and GOODBYE remain working-only.

The heuristic does not interpret free text as truth and does not automatically
promote any turn. Exact repeated messages from the same speaker reuse the
working-memory record and increment its rehearsal count when the act has
meaningful future relevance. Repeated rehearsal can trigger REVIEW_REQUIRED.
The recommendation and its reasons are included in the conversation trace. A
later explicit review/adjudication is still required to consolidate a record
into long-term memory.

## Safeguards

- Caller-supplied retention signals are accepted. When omitted, conservative
  defaults are derived from typed memory kind and epistemic status, never from
  arbitrary prose. ConversationLoop supplies a separate typed message-act
  profile. The signal basis is returned with each capture assessment.
- Capture never automatically promotes a record.
- Promotion requires an explicit boolean decision, adjudicator, and rationale.
- Declining promotion leaves the working-memory record available.
- Promotion preserves the record's origin and epistemic status.
- Memory identity collisions with existing long-term records are rejected.
- Association proposals and revision candidates remain proposals until
  separately adjudicated.
- Typed links preserve relationship type, source, origin, epistemic status,
  and importance. A link is not proof of causation or truth.
- Revision uses Memory Core's event history; earlier content snapshots remain
  inspectable.
- Retrieval keeps WORKING, LONG_TERM, and EPISODIC source labels distinct.
- Episodic attribution remains SELF, EXTERNAL, JOINT, or UNKNOWN. Unknown
  attribution is not guessed.
- The runtime does not modify SemanticCore propositions or evidence.

## Failure boundaries and limitations

- Memory stores and the decision journal use separate SQLite connections.
  A process failure between a successful store mutation and its subsequent
  decision-journal write can leave a persisted mutation without its matching
  runtime decision event. This version does not claim a cross-store atomic
  transaction or automatic repair of that narrow failure window.
- Retention signals are caller-supplied. There is not yet a semantic salience
  model that independently understands every conversation and experience.
- Association and revision proposals are primarily lexical/tag-based. They do
  not establish entity identity, contradiction, or semantic equivalence.
- Working memory is volatile and bounded; it is not a substitute for durable
  autobiographical records.
- Episodic pattern summaries report recurrence only. They do not infer cause
  or universal rules.
- This API is programmatic. A complete CBit-native command vocabulary for
  memory operations remains a separate communication integration task.

## Verification

Focused tests:

```bash
python -m unittest tests.runtime.test_memory_runtime -v
```

Full suite:

```bash
python -m unittest discover -s tests -v
```
