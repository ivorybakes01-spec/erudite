"""Inspectable memory-intelligence proposals across autobiographical stores.

This layer ranks and proposes; it never silently mutates memory, creates links,
rewrites records, or upgrades epistemic status. Similarity is a retrieval signal,
not proof of identity, contradiction, causation, or truth.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import TYPE_CHECKING

from eru.knowledge.stores.memory_core import (
    EpistemicStatus, LongTermMemoryStore, MemoryRecord, MemoryKind,
)
from eru.knowledge.stores.memory_formation import (
    MemoryFormationAssessment, MemoryFormationPolicy,
)
from eru.knowledge.stores.episodic_memory import (
    Episode, EpisodeSearchResult, EpisodicMemoryStore,
)

if TYPE_CHECKING:
    from eru.knowledge.stores.memory_structure import MemoryStructureStore


def _terms(value: str) -> frozenset[str]:
    return frozenset(
        term.casefold() for term in re.findall(r"[\w'-]+", value)
        if len(term) > 1
    )


@dataclass(frozen=True)
class UnifiedMemoryResult:
    """A result from one memory layer; source type is never erased."""
    source_type: str
    record: MemoryRecord | Episode
    score: float
    matched_terms: tuple[str, ...]


@dataclass(frozen=True)
class AssociationProposal:
    """A human-review candidate, not a stored relationship."""
    source_memory_id: str
    target_memory_id: str
    shared_terms: tuple[str, ...]
    shared_tags: tuple[str, ...]
    score: float
    reason: str


@dataclass(frozen=True)
class RevisionReview:
    """A pair worth inspecting; it does not assert a contradiction."""
    first_memory_id: str
    second_memory_id: str
    shared_terms: tuple[str, ...]
    similarity: float
    reason: str


@dataclass(frozen=True)
class MemoryReviewReport:
    memory_id: str
    formation: MemoryFormationAssessment
    association_proposals: tuple[AssociationProposal, ...]
    revision_reviews: tuple[RevisionReview, ...]
    limitations: tuple[str, ...]


class MemoryIntelligence:
    """Cross-store retrieval and conservative, inspectable review proposals.

    All methods are read-only. A caller must explicitly adjudicate proposals and
    separately call the existing store APIs to persist any accepted change.
    """

    def __init__(
        self,
        long_term: LongTermMemoryStore,
        *,
        episodic: EpisodicMemoryStore | None = None,
        formation_policy: MemoryFormationPolicy | None = None,
    ) -> None:
        if not isinstance(long_term, LongTermMemoryStore):
            raise TypeError("long_term must be a LongTermMemoryStore")
        if episodic is not None and not isinstance(episodic, EpisodicMemoryStore):
            raise TypeError("episodic must be an EpisodicMemoryStore or None")
        self.long_term = long_term
        self.episodic = episodic
        self.formation_policy = formation_policy or MemoryFormationPolicy()

    def retrieve(self, query: str, *, limit: int = 20) -> tuple[UnifiedMemoryResult, ...]:
        """Retrieve across semantic and episodic stores with source labels intact."""
        if not isinstance(query, str):
            raise TypeError("query must be a string")
        if limit < 1:
            raise ValueError("limit must be positive")
        results: list[UnifiedMemoryResult] = []
        for item in self.long_term.search(query, limit=limit * 4):
            results.append(UnifiedMemoryResult(
                "LONG_TERM", item.record, item.score, item.matched_terms
            ))
        if self.episodic is not None:
            for item in self.episodic.search(query, limit=limit * 4):
                results.append(UnifiedMemoryResult(
                    "EPISODIC", item.episode, item.score, item.matched_terms
                ))
        results.sort(key=lambda item: (-item.score, item.source_type,
                                       item.record.id))
        return tuple(results[:limit])

    def propose_associations(
        self, memory_id: str, *, minimum_shared_terms: int = 2,
        limit: int = 10,
    ) -> tuple[AssociationProposal, ...]:
        """Suggest records with lexical/tag overlap; never writes typed links."""
        if minimum_shared_terms < 1 or limit < 1:
            raise ValueError("minimum_shared_terms and limit must be positive")
        source = self.long_term.get(memory_id, include_archived=False)
        source_terms = _terms(source.content)
        source_tags = set(source.tags)
        proposals: list[AssociationProposal] = []
        for target in self.long_term.list(limit=10000):
            if target.id == source.id:
                continue
            shared = tuple(sorted(source_terms & _terms(target.content)))
            tags = tuple(sorted(source_tags & set(target.tags)))
            if len(shared) < minimum_shared_terms and not tags:
                continue
            union = source_terms | _terms(target.content)
            lexical = len(shared) / max(1, len(union))
            tag_score = len(tags) / max(1, len(source_tags | set(target.tags)))
            score = 0.7 * lexical + 0.3 * tag_score
            proposals.append(AssociationProposal(
                source.id, target.id, shared, tags, score,
                "Records share terms or tags; inspect whether a typed relationship is warranted.",
            ))
        proposals.sort(key=lambda item: (-item.score, item.target_memory_id))
        return tuple(proposals[:limit])

    def review_revisions(
        self, memory_id: str, *, minimum_similarity: float = 0.45,
        limit: int = 10,
    ) -> tuple[RevisionReview, ...]:
        """Find similar, non-identical records for human review.

        This intentionally labels candidates as possible updates/conflicts only.
        Text similarity cannot determine whether facts contradict or circumstances
        changed, and no record is revised or superseded.
        """
        if not 0.0 <= minimum_similarity <= 1.0 or limit < 1:
            raise ValueError("minimum_similarity must be in [0, 1] and limit positive")
        source = self.long_term.get(memory_id, include_archived=False)
        source_terms = _terms(source.content)
        candidates: list[RevisionReview] = []
        for target in self.long_term.list(include_archived=False, limit=10000):
            if target.id == source.id or target.kind is not source.kind:
                continue
            target_terms = _terms(target.content)
            shared = tuple(sorted(source_terms & target_terms))
            union = source_terms | target_terms
            similarity = len(shared) / max(1, len(union))
            if similarity < minimum_similarity or source.content == target.content:
                continue
            candidates.append(RevisionReview(
                source.id, target.id, shared, similarity,
                "Similar content may reflect a correction, changed circumstances, or a related but distinct record; adjudication required.",
            ))
        candidates.sort(key=lambda item: (-item.similarity, item.second_memory_id))
        return tuple(candidates[:limit])

    def review(
        self, memory_id: str, *, rehearsals: int = 0,
        explicitly_keep: bool = False, future_relevance: float = 0.0,
        consequence: float = 0.0, association_limit: int = 10,
        revision_limit: int = 10,
    ) -> MemoryReviewReport:
        """Produce one read-only review packet for an existing memory."""
        record = self.long_term.get(memory_id, include_archived=False)
        assessment = self.formation_policy.assess(
            # The existing record is represented as a draft without changing it.
            __import__("eru.knowledge.stores.memory_core", fromlist=["MemoryDraft"]).MemoryDraft(
                kind=record.kind, content=record.content, origin=record.origin,
                source=record.source, epistemic_status=record.epistemic_status,
                importance=record.importance, tags=record.tags,
                related_ids=record.related_ids,
            ),
            rehearsals=rehearsals, explicitly_keep=explicitly_keep,
            future_relevance=future_relevance, consequence=consequence,
        )
        return MemoryReviewReport(
            record.id, assessment,
            self.propose_associations(record.id, limit=association_limit),
            self.review_revisions(record.id, limit=revision_limit),
            (
                "Lexical overlap is not entity identity or semantic understanding.",
                "Association proposals are not stored links.",
                "Revision candidates are not proven contradictions or updates.",
                "No memory, link, status, or history is changed by this report.",
            ),
        )
