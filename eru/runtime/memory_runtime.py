"""Coordinated memory lifecycle over Eru's existing memory stores.

This layer connects working memory, retention review, episodic recall, typed
associations, explicit adjudication, and non-destructive revision. It never
turns a memory into a world fact and never promotes a candidate automatically.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import sqlite3
from typing import Iterable

from eru.knowledge.stores.episodic_memory import (
    Episode, EpisodeDraft, EpisodeStepDraft, EpisodicMemoryStore,
)
from eru.knowledge.stores.memory_core import (
    EpistemicStatus, LongTermMemoryStore, MemoryCore, MemoryDraft, MemoryKind,
    MemoryOrigin, MemoryRecord,
)
from eru.knowledge.stores.memory_formation import (
    MemoryFormationAssessment, MemoryFormationPolicy,
)
from eru.knowledge.stores.memory_intelligence import (
    AssociationProposal, ExperiencePattern, MemoryIntelligence, RevisionReview,
    UnifiedMemoryResult,
)
from eru.knowledge.stores.memory_structure import (
    MemoryLink, MemoryRelationKind, MemoryStructureStore,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class MemoryRetentionSignals:
    """Explicit signals used for retention assessment; none are inferred from prose."""

    rehearsals: int = 0
    explicitly_keep: bool = False
    future_relevance: float = 0.0
    consequence: float = 0.0
    basis: str = "CALLER_SUPPLIED"


@dataclass(frozen=True)
class MemoryCaptureResult:
    memory_id: str
    assessment: MemoryFormationAssessment
    persisted: bool = False
    signal_basis: str = "CALLER_SUPPLIED"


@dataclass(frozen=True)
class MemoryRuntimeReview:
    memory_id: str
    assessment: MemoryFormationAssessment
    associations: tuple[AssociationProposal, ...]
    revisions: tuple[RevisionReview, ...]
    limitations: tuple[str, ...]
    signal_basis: str = "CALLER_SUPPLIED"


@dataclass(frozen=True)
class MemoryDecision:
    decision_id: int
    memory_id: str
    action: str
    adjudicator: str
    rationale: str
    status: str
    occurred_at: str


class MemoryRuntime:
    """A single lifecycle facade over working, long-term, and episodic memory.

    Retention is assessed from caller-supplied signals. Persistence, revision,
    and typed-link creation require explicit adjudication. The wrapped stores
    remain the owners of their existing records and evidence provenance.
    """

    def __init__(
        self,
        memory_core: MemoryCore,
        *,
        episodic: EpisodicMemoryStore | None = None,
        structure: MemoryStructureStore | None = None,
        formation_policy: MemoryFormationPolicy | None = None,
    ) -> None:
        if not isinstance(memory_core, MemoryCore):
            raise TypeError("memory_core must be a MemoryCore")
        if episodic is not None and not isinstance(episodic, EpisodicMemoryStore):
            raise TypeError("episodic must be an EpisodicMemoryStore or None")
        if structure is not None and not isinstance(structure, MemoryStructureStore):
            raise TypeError("structure must be a MemoryStructureStore or None")
        self.memory_core = memory_core
        self.long_term = memory_core.long_term
        self.episodic = episodic
        self.structure = structure or MemoryStructureStore(self.long_term)
        self._owns_structure = structure is None
        self.formation_policy = formation_policy or MemoryFormationPolicy()
        self.intelligence = MemoryIntelligence(
            self.long_term, episodic=episodic,
            formation_policy=self.formation_policy,
        )
        self._connection = sqlite3.connect(self.long_term.path)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS memory_runtime_decisions (
                decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
                memory_id TEXT NOT NULL,
                action TEXT NOT NULL,
                adjudicator TEXT NOT NULL,
                rationale TEXT NOT NULL,
                status TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS memory_runtime_decisions_by_memory "
            "ON memory_runtime_decisions(memory_id, decision_id)"
        )
        self._connection.commit()
        self._closed = False

    @staticmethod
    def _validate_memory_id(memory_id: str) -> None:
        if not isinstance(memory_id, str) or not memory_id.strip():
            raise ValueError("memory_id must be non-empty text")

    @staticmethod
    def _validate_signals(signals: MemoryRetentionSignals) -> None:
        if not isinstance(signals, MemoryRetentionSignals):
            raise TypeError("signals must be MemoryRetentionSignals")
        if (
            isinstance(signals.rehearsals, bool)
            or not isinstance(signals.rehearsals, int)
            or signals.rehearsals < 0
        ):
            raise ValueError("rehearsals must be a non-negative integer")
        if not isinstance(signals.explicitly_keep, bool):
            raise TypeError("explicitly_keep must be bool")
        if not isinstance(signals.basis, str) or not signals.basis.strip():
            raise ValueError("signal basis must be non-empty text")
        for name, value in (
            ("future_relevance", signals.future_relevance),
            ("consequence", signals.consequence),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"{name} must be numeric")
            if not 0.0 <= float(value) <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")

    @staticmethod
    def _validate_adjudication(adjudicator: str, rationale: str) -> None:
        if not isinstance(adjudicator, str) or not adjudicator.strip():
            raise ValueError("adjudicator must be non-empty")
        if not isinstance(rationale, str) or not rationale.strip():
            raise ValueError("rationale must be non-empty")

    @staticmethod
    def _default_signals(draft: MemoryDraft) -> MemoryRetentionSignals:
        """Derive conservative retention signals from typed memory metadata only."""
        if not isinstance(draft, MemoryDraft):
            raise TypeError("draft must be a MemoryDraft")
        LongTermMemoryStore._validate_draft(draft)
        defaults = {
            MemoryKind.GOAL: (0.90, 0.90),
            MemoryKind.PROJECT: (0.85, 0.85),
            MemoryKind.RELATIONSHIP: (0.80, 0.80),
            MemoryKind.WAYPOINT: (0.80, 0.80),
            MemoryKind.ATTITUDE: (0.70, 0.70),
            MemoryKind.CONCEPT: (0.60, 0.60),
            MemoryKind.EXPERIENCE: (0.55, 0.55),
            MemoryKind.NOTE: (0.20, 0.20),
        }
        future_relevance, consequence = defaults[draft.kind]
        if (
            draft.origin is MemoryOrigin.INFERRED
            or draft.epistemic_status in {EpistemicStatus.INFERRED, EpistemicStatus.UNKNOWN}
        ):
            future_relevance = min(future_relevance, 0.65)
            consequence = min(consequence, 0.65)
        return MemoryRetentionSignals(
            future_relevance=future_relevance,
            consequence=consequence,
            basis="TYPED_KIND_AND_EPISTEMIC_STATUS_HEURISTIC",
        )

    def capture(
        self,
        draft: MemoryDraft,
        *,
        signals: MemoryRetentionSignals | None = None,
        memory_id: str | None = None,
    ) -> MemoryCaptureResult:
        """Assess and place a new record in working memory, never auto-persisting."""
        self._ensure_open()
        if signals is None:
            signals = self._default_signals(draft)
        self._validate_signals(signals)
        if memory_id is not None:
            if not isinstance(memory_id, str) or not memory_id.strip():
                raise ValueError("memory_id must be non-empty text")
            try:
                self.long_term.get(memory_id)
            except KeyError:
                pass
            else:
                raise ValueError("memory_id already exists in long-term memory")
        assessment = self.formation_policy.assess(
            draft,
            rehearsals=signals.rehearsals,
            explicitly_keep=signals.explicitly_keep,
            future_relevance=signals.future_relevance,
            consequence=signals.consequence,
        )
        identifier = self.memory_core.remember_now(draft, memory_id=memory_id)
        return MemoryCaptureResult(identifier, assessment, False, signals.basis)

    def rehearse(self, memory_id: str) -> int:
        self._ensure_open()
        self._validate_memory_id(memory_id)
        return self.memory_core.working.rehearse(memory_id)

    def review(
        self,
        memory_id: str,
        *,
        signals: MemoryRetentionSignals | None = None,
        association_limit: int = 10,
        revision_limit: int = 10,
    ) -> MemoryRuntimeReview:
        """Return a read-only retention/association/revision review packet."""
        self._ensure_open()
        self._validate_memory_id(memory_id)
        for name, value in (
            ("association_limit", association_limit),
            ("revision_limit", revision_limit),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if signals is None:
            if memory_id in self.memory_core.working.ids():
                signals = self._default_signals(self.memory_core.working.get(memory_id))
            else:
                record_for_signals = self.long_term.get(memory_id, include_archived=False)
                signals = self._default_signals(MemoryDraft(
                    kind=record_for_signals.kind,
                    content=record_for_signals.content,
                    origin=record_for_signals.origin,
                    source=record_for_signals.source,
                    epistemic_status=record_for_signals.epistemic_status,
                    importance=record_for_signals.importance,
                    tags=record_for_signals.tags,
                    related_ids=record_for_signals.related_ids,
                ))
        self._validate_signals(signals)
        if memory_id in self.memory_core.working.ids():
            draft = self.memory_core.working.get(memory_id)
            assessment = self.formation_policy.assess(
                draft, rehearsals=signals.rehearsals,
                explicitly_keep=signals.explicitly_keep,
                future_relevance=signals.future_relevance,
                consequence=signals.consequence,
            )
            associations: tuple[AssociationProposal, ...] = ()
            revisions: tuple[RevisionReview, ...] = ()
        else:
            record = self.long_term.get(memory_id, include_archived=False)
            assessment = self.formation_policy.assess(
                MemoryDraft(
                    kind=record.kind, content=record.content, origin=record.origin,
                    source=record.source, epistemic_status=record.epistemic_status,
                    importance=record.importance, tags=record.tags,
                    related_ids=record.related_ids,
                ),
                rehearsals=signals.rehearsals,
                explicitly_keep=signals.explicitly_keep,
                future_relevance=signals.future_relevance,
                consequence=signals.consequence,
            )
            associations = self.intelligence.propose_associations(
                memory_id, limit=association_limit
            )
            revisions = self.intelligence.review_revisions(
                memory_id, limit=revision_limit
            )
        return MemoryRuntimeReview(
            memory_id, assessment, associations, revisions,
            (
                "Retention signals are caller-supplied or derived from typed memory metadata; free text is not treated as proof of importance.",
                "Associations and revision candidates are suggestions, not established relationships or contradictions.",
                "This review does not write, promote, revise, archive, or adjudicate any memory.",
                "Default retention signals, when used, are derived from typed memory kind and epistemic status rather than free-text meaning.",
            ),
            signals.basis,
        )

    def promote(
        self,
        memory_id: str,
        *,
        adjudicator: str,
        rationale: str,
        accepted: bool,
    ) -> MemoryRecord | None:
        """Persist a working-memory record only after explicit adjudication."""
        self._ensure_open()
        self._validate_memory_id(memory_id)
        self._validate_adjudication(adjudicator, rationale)
        if not isinstance(accepted, bool):
            raise TypeError("accepted must be bool")
        draft = self.memory_core.working.get(memory_id)
        if not accepted:
            self._record_decision(
                memory_id, "PROMOTION", adjudicator, rationale, "DECLINED"
            )
            return None
        # Store insertion is the authoritative operation. If it fails, the
        # working copy remains available for correction or another review.
        record = self.long_term.add(draft, memory_id=memory_id)
        self._record_decision(
            memory_id, "PROMOTION", adjudicator, rationale, "COMMITTED"
        )
        self.memory_core.working.discard(memory_id)
        return record

    def revise(
        self,
        memory_id: str,
        *,
        content: str,
        adjudicator: str,
        rationale: str,
        importance: float | None = None,
        tags: Iterable[str] | None = None,
        related_ids: Iterable[str] | None = None,
        epistemic_status: EpistemicStatus | None = None,
    ) -> MemoryRecord:
        """Apply an adjudicated revision while the store preserves prior snapshots."""
        self._ensure_open()
        self._validate_memory_id(memory_id)
        self._validate_adjudication(adjudicator, rationale)
        record = self.long_term.revise(
            memory_id, content=content, importance=importance, tags=tags,
            related_ids=related_ids, epistemic_status=epistemic_status,
        )
        self._record_decision(
            memory_id, "REVISION", adjudicator, rationale, "COMMITTED"
        )
        return record

    def link(
        self,
        source_memory_id: str,
        relation: MemoryRelationKind,
        target_memory_id: str,
        *,
        adjudicator: str,
        rationale: str,
        importance: float = 0.5,
    ) -> MemoryLink:
        """Create a typed association only after explicit adjudication."""
        self._ensure_open()
        self._validate_adjudication(adjudicator, rationale)
        if not isinstance(relation, MemoryRelationKind):
            raise TypeError("relation must be a MemoryRelationKind")
        link = self.structure.add_link(
            source_memory_id, relation, target_memory_id,
            origin=MemoryOrigin.USER_CONFIRMED,
            source=f"adjudicated by {adjudicator}: {rationale}",
            epistemic_status=EpistemicStatus.ADJUDICATED,
            importance=importance,
        )
        self._record_decision(
            source_memory_id, f"LINK:{relation.value}", adjudicator,
            f"{rationale}; target={target_memory_id}; link_id={link.id}",
            "COMMITTED",
        )
        return link

    def retrieve(self, query: str, *, limit: int = 20) -> tuple[UnifiedMemoryResult, ...]:
        """Retrieve relevant working, long-term, and episodic records together."""
        self._ensure_open()
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be non-empty")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        results: list[UnifiedMemoryResult] = []
        persisted_ids = {
            item.record.id
            for item in self.long_term.search(query, limit=limit * 4)
        }
        for item in self.memory_core.recall(query, limit=limit * 4):
            source_type = (
                "LONG_TERM" if item.record.id in persisted_ids else "WORKING"
            )
            results.append(UnifiedMemoryResult(
                source_type, item.record, item.score, item.matched_terms
            ))
        if self.episodic is not None:
            for item in self.episodic.search(query, limit=limit * 4):
                results.append(UnifiedMemoryResult(
                    "EPISODIC", item.episode, item.score, item.matched_terms
                ))
        results.sort(key=lambda item: (-item.score, item.source_type, item.record.id))
        return tuple(results[:limit])

    def experience_patterns(
        self, *, minimum_episodes: int = 2, limit: int = 50
    ) -> tuple[ExperiencePattern, ...]:
        self._ensure_open()
        if (
            isinstance(minimum_episodes, bool)
            or not isinstance(minimum_episodes, int)
            or minimum_episodes < 2
        ):
            raise ValueError("minimum_episodes must be an integer of at least 2")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        return self.intelligence.experience_patterns(
            minimum_episodes=minimum_episodes, limit=limit
        )

    def decisions(self, memory_id: str) -> tuple[MemoryDecision, ...]:
        self._ensure_open()
        self._validate_memory_id(memory_id)
        rows = self._connection.execute(
            "SELECT * FROM memory_runtime_decisions WHERE memory_id=? ORDER BY decision_id",
            (memory_id,),
        ).fetchall()
        return tuple(MemoryDecision(
            row["decision_id"], row["memory_id"], row["action"],
            row["adjudicator"], row["rationale"], row["status"], row["occurred_at"],
        ) for row in rows)

    def record_episode(
        self, draft: EpisodeDraft, steps: Iterable[EpisodeStepDraft] = ()
    ) -> Episode:
        self._ensure_open()
        if self.episodic is None:
            raise RuntimeError("episodic memory is not configured")
        return self.episodic.record(draft, steps)

    def _record_decision(
        self, memory_id: str, action: str, adjudicator: str,
        rationale: str, status: str,
    ) -> MemoryDecision:
        self._connection.execute(
            """INSERT INTO memory_runtime_decisions
               (memory_id, action, adjudicator, rationale, status, occurred_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (memory_id, action, adjudicator.strip(), rationale.strip(), status, _now()),
        )
        self._connection.commit()
        row = self._connection.execute(
            "SELECT * FROM memory_runtime_decisions WHERE decision_id=last_insert_rowid()"
        ).fetchone()
        return MemoryDecision(
            row["decision_id"], row["memory_id"], row["action"],
            row["adjudicator"], row["rationale"], row["status"], row["occurred_at"],
        )

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("memory runtime is closed")

    def close(self) -> None:
        if self._closed:
            return
        self._connection.close()
        if self._owns_structure:
            self.structure.close()
        self._closed = True
