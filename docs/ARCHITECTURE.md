# Architecture overview

This describes the current Python package layout. It records implemented
responsibilities and known boundaries; it does not imply that every package is
wired into the same end-user entry point.

## Main data flow

```text
English input
  -> eru.language       grammar, parsing, lexical structures
  -> eru.semantics      interpretation, composition, evidence boundaries
  -> eru.adapters       explicit conversion between representations
  -> eru.knowledge      canonical core, graph facts, and SQLite stores
  -> eru.retrieval      indexed candidate and proof retrieval
  -> eru.runtime        discourse, response, and interactive surfaces
```

The optional neural experiments live in `eru.neural`. Their translator
boundaries are typed and validated, but the neural models do not replace the
deterministic semantic parser or automatically promote model output into
established knowledge.

## Package ownership

- `eru/language/` parses supported forms and represents grammar, lexical
  knowledge, and structure.
- `eru/semantics/` composes interpretations and carries ambiguity, evidence,
  polarity, scope, and extraction information.
- `eru/knowledge/core/` owns the canonical `SemanticCore`, propositions,
  evidence, and reasoner APIs.
- `eru/knowledge/graph/` and `eru/knowledge/stores/` implement the graph and
  SQLite-backed knowledge paths. `eru/knowledge/stores/memory.py` records and
  replays source events for conversation memory.
- `eru/retrieval/` indexes knowledge and evaluates bounded proof candidates.
- `eru/runtime/` connects parsing, discourse, query handling, responses, and
  command-line interaction.
- `eru/adapters/` converts graph or semantic-layer values into the canonical
  core explicitly.
- `eru/neural/` contains optional classifiers, translation experiments,
  datasets, and checkpoint-backed evaluation code.
- `eru/tools/` contains demonstrations, diagnostics, and benchmarks.

## Knowledge and reasoning boundaries

The graph/runtime path, SQLite proof-query store, and canonical in-memory
SemanticCore are related but distinct storage paths. The SemanticCore promoter
is available as an adapter and is not the persistence mechanism behind every
interactive entry point.

The graph and canonical CBit models preserve TRIPLE, QUAD, and PENTA content
as one role-bearing event. Existing graph inference and triple-rule matching
remain explicitly triple-only. Extended components can be inspected and
queried through role-aware CBit APIs; they are not silently projected into
unrelated triples. See [ERU_BETA_TRIPLES.md](ERU_BETA_TRIPLES.md) for the
canonical CBit rules and APIs.

Translation, storage, and evidence are separate concerns. Parsing or storing a
proposition does not itself establish its truth.
