# Memory Intelligence v1 and v2

Memory Intelligence v1 adds a read-only reasoning and review layer over the
existing long-term and episodic memory stores. It does not replace Memory Core,
episodic storage, typed relationships, or the explicit consolidation workflow.

## What it does

- **Cross-store retrieval:** combines long-term and episodic search results while
  preserving which store each result came from, its score, and matched terms.
- **Association proposals:** finds long-term records with shared words or tags
  and returns review candidates. It does not create typed links.
- **Revision review:** finds non-identical records of the same memory kind with
  substantial lexical overlap. These may be corrections, changed circumstances,
  or merely related records; the report does not decide which.
- **Memory review packet:** combines the existing formation assessment with
  association and revision candidates for one existing record.

## Example

```python
from eru.knowledge.stores import (
    EpisodicMemoryStore,
    LongTermMemoryStore,
    MemoryIntelligence,
)

with LongTermMemoryStore("eru-memory.sqlite3") as memory:
    with EpisodicMemoryStore("eru-memory.sqlite3") as episodes:
        intelligence = MemoryIntelligence(memory, episodic=episodes)

        results = intelligence.retrieve("Eru memory architecture")
        report = intelligence.review(
            "existing-memory-id",
            rehearsals=2,
            future_relevance=0.6,
        )

        for result in results:
            print(result.source_type, result.record.id, result.score)

        for proposal in report.association_proposals:
            print("REVIEW LINK", proposal.source_memory_id,
                  proposal.target_memory_id, proposal.shared_terms)
```

The example assumes the supplied ID exists. Caller-provided rehearsal,
future-relevance, and consequence values remain inputs, not autonomous
measurements made by the module.

## Safety and epistemic boundaries

- All operations in this module are read-only.
- A similarity score is not a confidence that two records describe the same
  entity or event.
- Shared words and tags do not prove a relationship.
- Similar records are not automatically marked contradictory, outdated, or
  superseded.
- A proposal does not change provenance, origin, epistemic status, importance,
  content, links, or event history.
- Human or higher-level reasoning must adjudicate a proposal before a caller
  uses existing store APIs to add a typed link, revise a record, or supersede it.
- Episodic and long-term records remain distinct in retrieval results.
- Repetition is not treated as proof and no content is promoted to world truth.

## Memory Intelligence v2

V2 adds four review capabilities on top of the V1 foundation:

- **Entity-label candidates:** groups identical normalized labels found in
  explicit long-term tags and episodic participants. It preserves each record's
  origin, epistemic status, source, and ID. This is not entity identity
  resolution: names can collide, and no records are merged.
- **Experience-pattern summaries:** groups repeated actor/action/target tuples
  across episodes and reports recorded results and attribution counts. Repetition
  is not a causal rule and does not establish that an action produced an outcome.
- **Goal-aware retrieval:** reranks retrieved records using lexical overlap with
  a caller-selected GOAL memory. It does not infer the user's current goal or
  automatically activate goals.
- **Significance assessment:** produces an explainable review-priority heuristic
  from stored importance, memory kind, epistemic status, and origin. This is
  not an estimate of personal value, emotional importance, or truth.

Revision review now also exposes possible polarity and temporal-difference
signals. These are textual cues for inspection, not contradiction verdicts.

## Current limits

This is a conservative first intelligence layer, not semantic understanding.
It does not resolve entity identity, infer causal links, interpret event
sequences, autonomously decide personal significance, or identify genuine
contradictions. Lexical and tag overlap can miss meaningful relationships and
can also produce false positives. Relevance ranking is not yet conditioned on
active goals or the full current situation.

## Verification

Run:

```bash
python -m unittest discover -s tests/knowledge -p 'test_memory_intelligence.py' -v
python -m unittest discover -s tests/knowledge -v
```

The focused tests cover source-preserving retrieval, read-only association
proposals, cautious revision review, archived-record handling, and validation.
A passing test suite establishes implementation behavior, not the truth of
stored memories or the correctness of every proposed association.
