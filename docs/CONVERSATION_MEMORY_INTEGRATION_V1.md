# Conversation Memory Integration v1

ConversationLoop can now receive an optional `MemoryCore`. When configured,
each incoming message is captured in bounded working memory as a reported
conversation experience. The record preserves the speaker and explicit message
act in its source/tags.

Before capture, the loop performs lexical retrieval against existing working
and long-term memories. Retrieved records are attached to the resulting
`ConversationTurn` and included in the reasoning trace with their provenance,
epistemic status, and retrieval score.

## Safeguards

- Memory integration is opt-in; loops without a MemoryCore retain prior behavior.
- The current message is captured only after recall, so it cannot retrieve itself.
- Incoming messages are stored as TOLD / REPORTED experiences, not as established
  facts. This applies even when the message act is ASSERTION.
- Conversation capture writes only to working memory. It never silently
  consolidates into SQLite; persistence still requires the explicit
  `MemoryCore.consolidate` policy gate.
- Recalled memories are exposed as historical context and do not alter the
  existing symbolic answer path or override current evidence.
- Eru's generated replies are not captured by this integration, avoiding
  automatic self-reinforcement of its own outputs.

## API

Pass `memory_core=MemoryCore(store)` to `ConversationLoop`. Each returned
`ConversationTurn` exposes `memory_capture_id` and `recalled_memories`.
Use the capture ID with the existing working-memory rehearsal/consolidation
API when an explicit policy decides that a memory should persist.

## Limits

Retrieval is still lexical overlap, not semantic understanding. This integration
does not decide importance, resolve conflicting accounts, summarize projects,
or automatically feed recalled text into proposition inference. Recalled
context is inspectable and provenance-bearing, but the reasoning engine must
explicitly learn how to use autobiographical context in later work.


## Project continuity

An optional `ProjectMemory` can be passed to `ConversationLoop`. Without an
explicit `project_id`, the loop may return lexical project candidates on the
turn, but it does not attach any project's contents. Candidate matches are
suggestions only and are recorded in the trace as unselected.

A caller that has independently established the active project can pass
`handle(message, project_id=...)`. The returned turn then exposes
`project_context`, grouping updates, open questions, and next steps. The
selected project's provenance-bearing records are included in the trace as
historical context, not proof. An invalid or archived project ID raises rather
than silently falling back to another project.

When both `MemoryCore` and `ProjectMemory` are configured, they must share
the same `LongTermMemoryStore`. This prevents project context and general
memory retrieval from silently reading different stores.
