"""Provenance-preserving associative retrieval across memory layers.

The graph follows only explicit typed MemoryStructure links and explicit
Episode.related_memory_ids references. It never creates links from lexical
similarity, and it never upgrades a record's epistemic status.
"""
from __future__ import annotations

from dataclasses import dataclass

from eru.knowledge.stores.episodic_memory import Episode, EpisodicMemoryStore
from eru.knowledge.stores.memory_core import LongTermMemoryStore, MemoryRecord
from eru.knowledge.stores.memory_intelligence import MemoryIntelligence, UnifiedMemoryResult
from eru.knowledge.stores.memory_structure import (
    MemoryLink, MemoryRelationKind, MemoryStructureStore,
)


@dataclass(frozen=True)
class AssociatedMemoryResult:
    """One associated record with its exact traversal and link provenance."""

    result: UnifiedMemoryResult
    seed_source_type: str
    seed_record_id: str
    depth: int
    association_source: str
    path_memory_ids: tuple[str, ...]
    links: tuple[MemoryLink, ...] = ()


class AssociativeMemoryRetriever:
    """Traverse explicit memory links and episode references across stores."""

    def __init__(
        self,
        intelligence: MemoryIntelligence,
        structure: MemoryStructureStore,
        long_term: LongTermMemoryStore,
        episodic: EpisodicMemoryStore,
    ) -> None:
        if not isinstance(intelligence, MemoryIntelligence):
            raise TypeError("intelligence must be MemoryIntelligence")
        if not isinstance(structure, MemoryStructureStore):
            raise TypeError("structure must be MemoryStructureStore")
        if not isinstance(long_term, LongTermMemoryStore):
            raise TypeError("long_term must be LongTermMemoryStore")
        if not isinstance(episodic, EpisodicMemoryStore):
            raise TypeError("episodic must be EpisodicMemoryStore")
        if structure.memory is not long_term or intelligence.long_term is not long_term:
            raise ValueError("all memory services must share the same long-term store")
        if intelligence.episodic is not episodic:
            raise ValueError("intelligence and associative retriever must share episodic store")
        self.intelligence = intelligence
        self.structure = structure
        self.long_term = long_term
        self.episodic = episodic

    def retrieve(
        self,
        query: str,
        *,
        limit: int = 20,
        max_depth: int = 2,
        relation: MemoryRelationKind | None = None,
    ) -> tuple[AssociatedMemoryResult, ...]:
        if not isinstance(query, str):
            raise TypeError("query must be a string")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        if isinstance(max_depth, bool) or not isinstance(max_depth, int) or max_depth < 0:
            raise ValueError("max_depth must be a non-negative integer")
        if relation is not None and not isinstance(relation, MemoryRelationKind):
            raise TypeError("relation must be a MemoryRelationKind")

        seeds = self.intelligence.retrieve(query, limit=limit)
        found: dict[tuple[str, str], AssociatedMemoryResult] = {}

        def add(
            result: UnifiedMemoryResult,
            seed: UnifiedMemoryResult,
            depth: int,
            association_source: str,
            path: tuple[str, ...],
            links: tuple[MemoryLink, ...] = (),
        ) -> None:
            key = (result.source_type, result.record.id)
            candidate = AssociatedMemoryResult(
                result, seed.source_type, seed.record.id, depth,
                association_source, path, links,
            )
            previous = found.get(key)
            if previous is None or (candidate.result.score, -candidate.depth) > (
                previous.result.score, -previous.depth
            ):
                found[key] = candidate

        for seed in seeds:
            add(seed, seed, 0, "DIRECT_QUERY_MATCH", (seed.record.id,))
            if max_depth == 0:
                continue
            memory_starts: list[tuple[str, tuple[str, ...], tuple[MemoryLink, ...], int]] = []
            if isinstance(seed.record, MemoryRecord):
                memory_starts.append((seed.record.id, (seed.record.id,), (), 0))
            else:
                for memory_id in seed.record.related_memory_ids:
                    try:
                        record = self.long_term.get(memory_id, include_archived=False)
                        if self.long_term.supersession_for(memory_id)[0] is not None:
                            continue
                    except KeyError:
                        continue
                    linked = UnifiedMemoryResult(
                        "LONG_TERM", record, seed.score * 0.85, seed.matched_terms
                    )
                    add(linked, seed, 1, "EPISODE_RELATED_MEMORY_ID",
                        (seed.record.id, record.id))
                    memory_starts.append((record.id, (seed.record.id, record.id), (), 1))

            reachable: dict[str, tuple[int, tuple[str, ...], tuple[MemoryLink, ...]]] = {}
            for start_id, initial_path, initial_links, initial_depth in memory_starts:
                reachable[start_id] = (initial_depth, initial_path, initial_links)
                remaining = max_depth - initial_depth
                if remaining <= 0:
                    continue
                traversed = self.structure.traverse(
                    start_id, max_depth=remaining, relation=relation,
                    limit=max(1, limit * 4),
                )
                for item in traversed:
                    try:
                        links = initial_links + tuple(
                            self.structure.get_link(link_id, include_inactive=False)
                            for link_id in item.link_ids
                        )
                    except KeyError:
                        # A link may be retracted after traversal; fail closed.
                        continue
                    path = initial_path + (item.record.id,)
                    depth = initial_depth + item.depth
                    previous = reachable.get(item.record.id)
                    if previous is None or depth < previous[0]:
                        reachable[item.record.id] = (depth, path, links)
                    associated = UnifiedMemoryResult(
                        "LONG_TERM", item.record,
                        seed.score * (0.8 ** depth),
                        seed.matched_terms,
                    )
                    add(associated, seed, depth, "TYPED_MEMORY_LINK", path, links)

            # Episodes explicitly reference long-term records. Follow those
            # references in either direction, retaining the full typed-link path.
            for episode in self.episodic.list(limit=10000):
                candidates = [
                    (memory_id, reachable[memory_id])
                    for memory_id in episode.related_memory_ids
                    if memory_id in reachable
                ]
                if not candidates:
                    continue
                memory_id, (memory_depth, memory_path, memory_links) = min(
                    candidates, key=lambda item: (item[1][0], item[0])
                )
                depth = memory_depth + 1
                if depth > max_depth:
                    continue
                associated = UnifiedMemoryResult(
                    "EPISODIC", episode, seed.score * (0.8 ** depth),
                    seed.matched_terms,
                )
                add(
                    associated, seed, depth, "EPISODE_RELATED_MEMORY_ID",
                    memory_path + (episode.id,), memory_links,
                )

        ranked = sorted(
            found.values(),
            key=lambda item: (-item.result.score, item.depth,
                              item.result.source_type, item.result.record.id),
        )
        return tuple(ranked[:limit])
