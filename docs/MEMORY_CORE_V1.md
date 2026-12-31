# Memory Core v1

Memory Core adds typed autobiographical memory without replacing the semantic
knowledge store, evidence lifecycle, world model, or sequence-memory experiment.

## Separate stores

- Working memory is bounded, session-local LRU state. It holds temporary context,
  can be cleared or evicted, and never writes to disk implicitly.
- Long-term memory is SQLite-backed and survives process restarts. Its record
  kinds include projects, goals, relationships, experiences, concepts, attitudes,
  waypoints, and notes.

A working entry is copied to long-term storage only through explicit consolidation
after a configurable rehearsal threshold. This is a deterministic policy gate,
not a claim about human memory or a complete importance-learning system.

## Provenance is not truth

Every record carries an origin (OBSERVED, TOLD, INFERRED, SELF_RECORDED, or
USER_CONFIRMED), a human-readable source, and an epistemic status (REPORTED,
OBSERVED, INFERRED, ADJUDICATED, or UNKNOWN). A reported claim remains REPORTED
after persistence and consolidation. Memory records do not automatically become
assertions in the semantic knowledge base. Repetition is not adjudication.

## Retrieval and lifecycle

Retrieval uses deterministic lexical overlap over content and tags, with
importance as a bounded contribution. It returns matched terms and a score for
inspection. This is a baseline retriever, not semantic search or a relevance
guarantee. Records can be revised while preserving identity, origin, source,
and creation time. Every create, revise, archive, and restore operation also
appends a historical snapshot to the memory event ledger. The current record
remains the convenient latest view; `events(memory_id)` exposes prior content,
provenance, epistemic status, and event order. The ledger has no public edit or
delete operation, so ordinary lifecycle changes do not erase the earlier
representation. Related IDs link records without asserting that the linked
records are true.

## API

- LongTermMemoryStore(path): add, get, list, search, revise, archive, restore,
  count, events, close.
- WorkingMemory(capacity): put, get, search, rehearse, consolidate, discard, clear, ids.
- MemoryCore(long_term, working_capacity=64): remember_now, consolidate, recall across both stores.

## Deliberate limits

This version does not autonomously infer relationships, decide which memories
are personally significant, resolve contradictory memories, summarize projects,
or forget records. It does not yet wire into the conversation runtime. Those
integrations need explicit policies and tests so memory does not quietly become
belief or rewrite the user's history.


## Memory Architecture v2 additions

See [Memory Architecture v2](MEMORY_ARCHITECTURE_V2.md) for the additional
typed relationship graph, provenance-bearing links, append-only link history,
durable waypoint lifecycle, and bounded ephemeral working-context snapshots.
These capabilities extend Memory Core without changing its existing record API.
