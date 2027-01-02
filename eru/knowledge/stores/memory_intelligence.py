"""Inspectable memory-intelligence proposals across autobiographical stores.

This layer ranks and proposes; it never silently mutates memory, creates links,
rewrites records, or upgrades epistemic status. Similarity is a retrieval signal,
not proof of identity, contradiction, causation, or truth.
"""
from __future__ import annotations

from dataclasses import dataclass
from collections import Counter, defaultdict
import re
from eru.knowledge.stores.memory_core import (
    EpistemicStatus, LongTermMemoryStore, MemoryDraft, MemoryRecord, MemoryKind, MemoryOrigin,
)
from eru.knowledge.stores.memory_formation import (
    MemoryFormationAssessment, MemoryFormationPolicy,
)
from eru.knowledge.stores.episodic_memory import (
    Episode, EpisodicMemoryStore,
)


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
    signals: tuple[str, ...] = ()
    review_kind: str = "RELATED_OR_UNCLEAR"
    first_evidence: EntityEvidence | None = None
    second_evidence: EntityEvidence | None = None
    proposed_supersession: tuple[str, str] | None = None


@dataclass(frozen=True)
class EntityEvidence:
    source_type: str
    record_id: str
    label: str
    origin: str
    epistemic_status: str
    source: str


@dataclass(frozen=True)
class EntityResolutionProposal:
    normalized_label: str
    evidence: tuple[EntityEvidence, ...]
    reason: str


@dataclass(frozen=True)
class ExperiencePattern:
    actor: str
    action: str
    target: str
    episode_ids: tuple[str, ...]
    results: tuple[str, ...]
    attribution_counts: tuple[tuple[str, int], ...]
    reason: str


@dataclass(frozen=True)
class GoalRetrievalResult:
    result: UnifiedMemoryResult
    goal_memory_id: str
    goal_overlap: tuple[str, ...]
    combined_score: float


@dataclass(frozen=True)
class SignificanceAssessment:
    memory_id: str
    score: float
    reasons: tuple[str, ...]
    limitations: tuple[str, ...]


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
        if (isinstance(minimum_similarity, bool)
                or not isinstance(minimum_similarity, (int, float))
                or not 0.0 <= minimum_similarity <= 1.0
                or isinstance(limit, bool) or not isinstance(limit, int) or limit < 1):
            raise ValueError("minimum_similarity must be numeric in [0, 1] and limit a positive integer")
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
            first_terms = _terms(source.content)
            second_terms = target_terms
            signals = []
            polarity = {"not", "no", "never", "neither", "without"}
            if bool(first_terms & polarity) != bool(second_terms & polarity):
                signals.append("POSSIBLE_POLARITY_DIFFERENCE")
            temporal = {"now", "currently", "formerly", "previously", "today",
                        "yesterday", "since", "until", "still"}
            if (first_terms & temporal) != (second_terms & temporal):
                signals.append("POSSIBLE_TEMPORAL_DIFFERENCE")
            first_numbers = set(re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?", source.content))
            second_numbers = set(re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?", target.content))
            if first_numbers and second_numbers and first_numbers != second_numbers:
                signals.append("POSSIBLE_VALUE_DIFFERENCE")
            review_kind = (
                "POSSIBLE_CONTRADICTION"
                if "POSSIBLE_POLARITY_DIFFERENCE" in signals
                or ("POSSIBLE_VALUE_DIFFERENCE" in signals
                    and "POSSIBLE_TEMPORAL_DIFFERENCE" not in signals)
                else "POSSIBLE_UPDATE"
                if "POSSIBLE_TEMPORAL_DIFFERENCE" in signals
                or "POSSIBLE_VALUE_DIFFERENCE" in signals
                else "RELATED_OR_UNCLEAR"
            )
            earlier_markers = {"previously", "formerly", "earlier"}
            current_markers = {"currently", "now", "today"}
            first_earlier = bool(first_terms & earlier_markers)
            second_earlier = bool(second_terms & earlier_markers)
            first_current = bool(first_terms & current_markers)
            second_current = bool(second_terms & current_markers)
            proposed_supersession = None
            if first_earlier and second_current and not second_earlier:
                proposed_supersession = (source.id, target.id)
            elif second_earlier and first_current and not first_earlier:
                proposed_supersession = (target.id, source.id)
            candidates.append(RevisionReview(
                source.id, target.id, shared, similarity,
                "Similar content may reflect a correction, changed circumstances, a conflicting value, or a related but distinct record; inspect both provenance records before adjudication. Any directional supersession is only a textual proposal.",
                tuple(signals), review_kind,
                EntityEvidence(
                    "LONG_TERM", source.id, source.content, source.origin.value,
                    source.epistemic_status.value, source.source,
                ),
                EntityEvidence(
                    "LONG_TERM", target.id, target.content, target.origin.value,
                    target.epistemic_status.value, target.source,
                ),
                proposed_supersession,
            ))
        candidates.sort(key=lambda item: (-item.similarity, item.second_memory_id))
        return tuple(candidates[:limit])

    @staticmethod
    def _normalize_label(value: str) -> str:
        return " ".join(re.findall(r"[\w'-]+", value.casefold()))

    def propose_entity_resolution(self, *, minimum_records: int = 2, limit: int = 50):
        """Group exact normalized explicit labels; never merge entity records."""
        if minimum_records < 2 or limit < 1:
            raise ValueError("minimum_records must be at least 2 and limit positive")
        grouped = defaultdict(list)
        for record in self.long_term.list(limit=10000):
            for label in record.tags:
                normalized = self._normalize_label(label)
                if normalized:
                    grouped[normalized].append(EntityEvidence(
                        "LONG_TERM", record.id, label, record.origin.value,
                        record.epistemic_status.value, record.source))
        if self.episodic is not None:
            for episode in self.episodic.list(limit=10000):
                for label in episode.participants:
                    normalized = self._normalize_label(label)
                    if normalized:
                        grouped[normalized].append(EntityEvidence(
                            "EPISODIC", episode.id, label, episode.origin.value,
                            episode.epistemic_status.value, episode.source))
        proposals = []
        for label, evidence in grouped.items():
            unique = {(item.source_type, item.record_id) for item in evidence}
            if len(unique) >= minimum_records:
                proposals.append(EntityResolutionProposal(
                    label, tuple(evidence),
                    "The same normalized label appears in multiple records; identity still requires adjudication."))
        proposals.sort(key=lambda item: (-len(item.evidence), item.normalized_label))
        return tuple(proposals[:limit])

    def experience_patterns(self, *, minimum_episodes: int = 2, limit: int = 50):
        """Summarize repeated recorded actor/action/target tuples, not causal rules."""
        if self.episodic is None:
            return ()
        if minimum_episodes < 2 or limit < 1:
            raise ValueError("minimum_episodes must be at least 2 and limit positive")
        groups = defaultdict(list)
        for episode in self.episodic.list(limit=10000):
            for step in self.episodic.steps(episode.id):
                key = tuple(self._normalize_label(value) for value in
                            (step.actor, step.action, step.target))
                if all(key):
                    groups[key].append((episode.id, step))
        patterns = []
        for (actor, action, target), observations in groups.items():
            ids = tuple(sorted({episode_id for episode_id, _ in observations}))
            if len(ids) < minimum_episodes:
                continue
            counts = Counter(step.attribution.value for _, step in observations)
            results = tuple(sorted({step.result for _, step in observations if step.result}))
            patterns.append(ExperiencePattern(
                actor, action, target, ids, results, tuple(sorted(counts.items())),
                "This action tuple recurs in recorded episodes; recurrence does not establish causation or a general rule."))
        patterns.sort(key=lambda item: (-len(item.episode_ids), item.actor, item.action, item.target))
        return tuple(patterns[:limit])

    def retrieve_for_goal(self, goal_memory_id: str, query: str, *, limit: int = 20):
        """Rank retrieval using query score and lexical overlap with a stored goal."""
        goal = self.long_term.get(goal_memory_id, include_archived=False)
        if goal.kind is not MemoryKind.GOAL:
            raise ValueError("goal_memory_id must identify a GOAL memory")
        goal_terms = _terms(goal.content) | _terms(" ".join(goal.tags))
        results = []
        for item in self.retrieve(query, limit=limit * 4):
            if isinstance(item.record, MemoryRecord):
                content = item.record.content
            else:
                content = item.record.title + " " + item.record.summary + " " + " ".join(item.record.tags + item.record.participants)
            overlap = tuple(sorted(goal_terms & _terms(content)))
            coverage = len(overlap) / max(1, len(goal_terms))
            results.append(GoalRetrievalResult(item, goal.id, overlap, 0.65 * item.score + 0.35 * coverage))
        results.sort(key=lambda item: (-item.combined_score, item.result.record.id))
        return tuple(results[:limit])

    def assess_significance(self, memory_id: str) -> SignificanceAssessment:
        """Rank review priority from metadata, not personal value or truth."""
        record = self.long_term.get(memory_id, include_archived=False)
        reasons = [f"Stored importance rating: {record.importance:.2f}."]
        score = 0.65 * record.importance
        weights = {MemoryKind.GOAL: 0.20, MemoryKind.PROJECT: 0.15,
                   MemoryKind.RELATIONSHIP: 0.15, MemoryKind.EXPERIENCE: 0.10,
                   MemoryKind.WAYPOINT: 0.10}
        weight = weights.get(record.kind, 0.0)
        score += weight
        if weight:
            reasons.append(f"Memory kind {record.kind.value} contributes a review-priority signal.")
        if record.epistemic_status is EpistemicStatus.ADJUDICATED:
            score += 0.10
            reasons.append("Adjudicated status contributes review priority; it does not prove truth.")
        if record.origin is MemoryOrigin.USER_CONFIRMED:
            score += 0.05
            reasons.append("User-confirmed origin contributes a review-priority signal.")
        if record.tags:
            reasons.append(f"{len(record.tags)} explicit tags provide retrieval context.")
        return SignificanceAssessment(
            record.id, min(1.0, score), tuple(reasons),
            ("This ranks review priority from stored metadata, not actual personal importance.",
             "The score is not a probability, truth estimate, or emotional judgement.",
             "No memory is modified or automatically retained because of this score."))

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
            MemoryDraft(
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
