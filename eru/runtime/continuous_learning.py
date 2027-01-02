"""Continuous, auditable learning over the canonical Erudite knowledge workspace.

This coordinator composes LearningCoordinator, AdaptationLedger, and
WorldExperienceLearner. It keeps an append-only SQLite audit journal for
observations, feedback, outcomes, environment reviews, and evidence freshness.
It never creates a parallel proposition store or silently promotes knowledge.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
import sqlite3
from pathlib import Path
from typing import Any

from eru.knowledge.core.adaptation import AdaptationLedger, FeedbackRecord, DecisionOutcome
from eru.knowledge.core.learning import LearningCoordinator, LearningReview
from eru.knowledge.core.semantic_core import (
    EvidenceId, EvidenceOrigin, EvidenceStance,
    PropositionAssessment, PropositionId,
)
from eru.knowledge.situation_model import SituationSnapshot
from eru.knowledge.world_learning import (
    ExperienceReviewPacket, WorldExperienceLearner,
)
from eru.runtime.learning_evolution import LearningEvolutionEngine


@dataclass(frozen=True)
class FreshnessPolicy:
    policy_id: str
    predicate: str
    context: str | None
    valid_for_seconds: float | None
    reason: str
    actor: str


@dataclass(frozen=True)
class EvidenceFreshness:
    evidence_id: str
    proposition_id: str
    observed_at: str
    expires_at: str | None
    reason: str
    active: bool
    stale: bool


@dataclass(frozen=True)
class StaleEvidenceCandidate:
    evidence_id: str
    proposition_id: str
    predicate: str
    source: str
    expires_at: str
    reason: str
    current_assessment: PropositionAssessment
    active: bool
    requires_adjudication: bool = True


@dataclass(frozen=True)
class ActionLearningRecommendation:
    context: str
    action: str
    observations: int
    mean_reward: Decimal
    disposition: str = "RECOMMENDATION_ONLY"


@dataclass(frozen=True)
class ContinuousLearningReview:
    learning: LearningReview
    freshness: tuple[EvidenceFreshness, ...]
    stale_candidates: tuple[StaleEvidenceCandidate, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class LearningJournalEvent:
    event_id: str
    kind: str
    created_at: str
    payload: dict[str, Any]


def _utc(value: datetime | None = None) -> datetime:
    current = value or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("timestamps must be timezone-aware")
    return current.astimezone(timezone.utc)


def _timestamp(value: datetime) -> str:
    return _utc(value).isoformat(timespec="microseconds")


def _parse_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("stored timestamps must be timezone-aware")
    return parsed.astimezone(timezone.utc)


def _reward(value: Decimal | int | float | str) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("reward must be a finite number between -1 and 1")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError("reward must be a finite number between -1 and 1") from error
    if not result.is_finite() or not Decimal("-1") <= result <= Decimal("1"):
        raise ValueError("reward must be a finite number between -1 and 1")
    return result


class ContinuousLearningCoordinator:
    """Coordinate learning, feedback, adaptation, environment change, and freshness.

    The caller remains responsible for trusted ingress: a new observation must
    already exist as a canonical proposition with direct evidence in the
    shared SemanticCore. This class records and reviews that knowledge; it
    does not infer a proposition from arbitrary text or manufacture evidence.
    """

    FORMAT = "eru.continuous-learning-journal"
    VERSION = 1

    def __init__(
        self,
        developer_interface,
        database_path: str | Path,
        *,
        adaptation: AdaptationLedger | None = None,
    ) -> None:
        self.learning = LearningCoordinator(developer_interface)
        self.interface = developer_interface
        self.core = developer_interface.workspace.reasoner.core
        self.adaptation = adaptation or AdaptationLedger()
        self.world = WorldExperienceLearner()
        self._db = sqlite3.connect(str(database_path), timeout=30)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA busy_timeout=30000")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS continuous_learning_events (
                event_id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                created_at TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS evidence_freshness (
                evidence_id TEXT NOT NULL,
                proposition_id TEXT NOT NULL,
                observed_at TEXT NOT NULL,
                expires_at TEXT,
                reason TEXT NOT NULL,
                event_id TEXT NOT NULL
                    REFERENCES continuous_learning_events(event_id),
                PRIMARY KEY(evidence_id, event_id)
            );
            CREATE TABLE IF NOT EXISTS freshness_policies (
                policy_id TEXT PRIMARY KEY,
                predicate_key TEXT NOT NULL,
                context TEXT,
                valid_for_seconds REAL,
                reason TEXT NOT NULL,
                actor TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_freshness_policy_lookup
                ON freshness_policies(predicate_key, context, created_at);
            CREATE INDEX IF NOT EXISTS idx_continuous_events_kind_time
                ON continuous_learning_events(kind, created_at);
            CREATE INDEX IF NOT EXISTS idx_evidence_freshness_expiry
                ON evidence_freshness(expires_at);
        """)
        self._db.commit()
        self._closed = False
        # Share the canonical workspace and durable database; evolution only
        # adds review candidates and audit records, never a second truth store.
        self.evolution = LearningEvolutionEngine(self, database_path)

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("continuous learning coordinator is closed")

    def _append(self, event_id: str, kind: str, payload: dict[str, Any]) -> LearningJournalEvent:
        self._ensure_open()
        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("event_id must be a non-empty string")
        if not isinstance(kind, str) or not kind.strip():
            raise ValueError("event kind must be a non-empty string")
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        created_at = _timestamp(_utc())
        try:
            self._db.execute(
                "INSERT INTO continuous_learning_events(event_id, kind, created_at, payload_json) "
                "VALUES (?, ?, ?, ?)",
                (event_id, kind, created_at, encoded),
            )
            self._db.commit()
        except sqlite3.IntegrityError as error:
            row = self._db.execute(
                "SELECT kind, payload_json, created_at FROM continuous_learning_events "
                "WHERE event_id=?", (event_id,),
            ).fetchone()
            if row is not None and row["kind"] == kind and row["payload_json"] == encoded:
                return LearningJournalEvent(event_id, kind, row["created_at"], payload)
            raise ValueError(f"learning event ID already used: {event_id}") from error
        return LearningJournalEvent(event_id, kind, created_at, payload)

    def events(self, *, kind: str | None = None, limit: int = 100) -> tuple[LearningJournalEvent, ...]:
        self._ensure_open()
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        if kind is not None and (not isinstance(kind, str) or not kind.strip()):
            raise ValueError("kind must be non-empty when supplied")
        if kind is None:
            rows = self._db.execute(
                "SELECT * FROM continuous_learning_events ORDER BY created_at DESC, event_id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        else:
            rows = self._db.execute(
                "SELECT * FROM continuous_learning_events WHERE kind=? "
                "ORDER BY created_at DESC, event_id DESC LIMIT ?", (kind, limit),
            ).fetchall()
        return tuple(
            LearningJournalEvent(row["event_id"], row["kind"], row["created_at"],
                                 json.loads(row["payload_json"]))
            for row in rows
        )

    def register_freshness_policy(
        self,
        policy_id: str,
        predicate: str,
        *,
        context: str | None,
        valid_for: timedelta | None,
        reason: str,
        actor: str,
    ) -> FreshnessPolicy:
        """Append a user-adjudicated validity policy for one predicate/context.

        A policy with valid_for=None explicitly disables expiry for that
        predicate/context. New policy IDs create new versions; old policies
        remain in the journal for audit.
        """
        self._ensure_open()
        if not all(isinstance(value, str) and value.strip() for value in (
            policy_id, predicate, reason, actor
        )):
            raise ValueError("policy ID, predicate, reason, and actor are required")
        if context is not None and (not isinstance(context, str) or not context.strip()):
            raise ValueError("context must be non-empty when supplied")
        if actor.strip().casefold() != "user":
            raise PermissionError("freshness policy changes require explicit user adjudication")
        if valid_for is not None and (
            not isinstance(valid_for, timedelta) or valid_for.total_seconds() <= 0
        ):
            raise ValueError("valid_for must be a positive timedelta or None")
        normalized = " ".join(predicate.casefold().split())
        seconds = None if valid_for is None else valid_for.total_seconds()
        payload = {
            "predicate_key": normalized,
            "context": context,
            "valid_for_seconds": seconds,
            "reason": reason,
            "actor": "user",
        }
        event = self._append(policy_id, "FRESHNESS_POLICY", payload)
        self._db.execute(
            "INSERT OR IGNORE INTO freshness_policies "
            "(policy_id, predicate_key, context, valid_for_seconds, reason, actor, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (policy_id, normalized, context, seconds, reason, "user", event.created_at),
        )
        self._db.commit()
        row = self._db.execute(
            "SELECT * FROM freshness_policies WHERE policy_id=?", (policy_id,)
        ).fetchone()
        if row is None:
            raise RuntimeError("freshness policy event exists without its policy record")
        return FreshnessPolicy(
            row["policy_id"], row["predicate_key"], row["context"],
            row["valid_for_seconds"], row["reason"], row["actor"],
        )

    def freshness_policy_for(
        self, predicate: str, *, context: str | None
    ) -> FreshnessPolicy | None:
        self._ensure_open()
        if not isinstance(predicate, str) or not predicate.strip():
            raise ValueError("predicate must be non-empty")
        if context is not None and not context.strip():
            raise ValueError("context must be non-empty when supplied")
        normalized = " ".join(predicate.casefold().split())
        row = self._db.execute(
            "SELECT * FROM freshness_policies WHERE predicate_key=? AND context IS ? "
            "ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (normalized, context),
        ).fetchone()
        if row is None:
            return None
        return FreshnessPolicy(
            row["policy_id"], row["predicate_key"], row["context"],
            row["valid_for_seconds"], row["reason"], row["actor"],
        )

    def record_observation(
        self,
        event_id: str,
        proposition_id: PropositionId | str,
        evidence_ids: tuple[EvidenceId | str, ...],
        *,
        source: str,
        notes: str | None = None,
        observed_at: datetime | None = None,
        valid_for: timedelta | None = None,
        freshness_reason: str = "Caller supplied an explicit validity window.",
    ) -> LearningJournalEvent:
        """Record newly acquired knowledge already grounded in canonical evidence."""
        self._ensure_open()
        if not source.strip():
            raise ValueError("observation source must not be empty")
        if notes is not None and not notes.strip():
            raise ValueError("notes must not be empty when supplied")
        if not evidence_ids or len(set(map(str, evidence_ids))) != len(evidence_ids):
            raise ValueError("observation requires unique evidence IDs")
        if valid_for is not None and (not isinstance(valid_for, timedelta) or valid_for.total_seconds() <= 0):
            raise ValueError("valid_for must be a positive timedelta")
        pid = PropositionId(str(proposition_id))
        proposition = self.core.get_proposition(pid)
        if proposition is None:
            raise KeyError(f"unknown proposition: {proposition_id}")
        checked = []
        for raw in evidence_ids:
            evidence = self.core.get_evidence(EvidenceId(str(raw)))
            if evidence is None or evidence.proposition_id != pid:
                raise ValueError("observation evidence must belong to the exact proposition")
            if not self.core.is_evidence_active(evidence.id):
                raise ValueError("inactive evidence cannot ground a new observation")
            if evidence.source != source:
                raise ValueError("observation source must match its canonical evidence source")
            checked.append(evidence)
        policy = (
            self.freshness_policy_for(proposition.predicate, context=proposition.context)
            if valid_for is None else None
        )
        effective_valid_for = valid_for
        if effective_valid_for is None and policy is not None and policy.valid_for_seconds is not None:
            effective_valid_for = timedelta(seconds=policy.valid_for_seconds)
        effective_reason = (
            policy.reason if policy is not None and valid_for is None
            else freshness_reason
        )
        observed = _utc(observed_at)
        expires = observed + effective_valid_for if effective_valid_for is not None else None
        payload = {
            "proposition_id": str(pid),
            "predicate": proposition.predicate,
            "evidence_ids": sorted(str(item.id) for item in checked),
            "source": source,
            "notes": notes,
            "observed_at": _timestamp(observed),
            "expires_at": None if expires is None else _timestamp(expires),
            "freshness_reason": effective_reason if expires is not None else None,
            "freshness_policy_id": (
                policy.policy_id if policy is not None and valid_for is None else None
            ),
        }
        # Persist the audit event before its optional freshness index.
        event = self._append(event_id, "OBSERVATION", payload)
        if expires is not None or policy is not None:
            with self._db:
                for evidence in checked:
                    self._db.execute(
                        "INSERT OR IGNORE INTO evidence_freshness "
                        "(evidence_id, proposition_id, observed_at, expires_at, reason, event_id) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (str(evidence.id), str(pid), payload["observed_at"],
                         payload["expires_at"], effective_reason, event_id),
                    )
        return event

    def record_feedback(
        self,
        event_id: str,
        actual_proposition_id: PropositionId | str,
        corrected_proposition_id: PropositionId | str | None,
        *,
        source: str,
        notes: str | None = None,
    ) -> FeedbackRecord:
        """Record explicit feedback and attach challenge/support evidence via AdaptationLedger."""
        self._ensure_open()
        if not event_id.strip():
            raise ValueError("event_id must not be empty")
        if self._db.execute(
            "SELECT 1 FROM continuous_learning_events WHERE event_id=?", (event_id,)
        ).fetchone() is not None:
            raise ValueError("feedback event ID has already been used")
        actual = self.core.get_proposition(PropositionId(str(actual_proposition_id)))
        if actual is None:
            raise KeyError(f"unknown actual proposition: {actual_proposition_id}")
        if actual.subject is None or actual.object is None:
            raise ValueError(
                "AdaptationLedger feedback currently requires a canonical SUBJECT/OBJECT triple"
            )
        if corrected_proposition_id is not None:
            corrected = self.core.get_proposition(
                PropositionId(str(corrected_proposition_id))
            )
            if corrected is None:
                raise KeyError(f"unknown corrected proposition: {corrected_proposition_id}")
            if corrected.subject is None or corrected.object is None:
                raise ValueError(
                    "AdaptationLedger correction currently requires a canonical SUBJECT/OBJECT triple"
                )
        record = self.adaptation.record_feedback(
            self.interface.workspace.reasoner,
            PropositionId(str(actual_proposition_id)),
            None if corrected_proposition_id is None else PropositionId(str(corrected_proposition_id)),
            source=source,
            notes=notes,
        )
        payload = {
            "actual_proposition_id": record.actual_proposition_id,
            "corrected_proposition_id": record.corrected_proposition_id,
            "challenging_evidence_id": record.challenging_evidence_id,
            "supporting_evidence_id": record.supporting_evidence_id,
            "source": record.source,
            "notes": record.notes,
            "previous_assessment": (
                None if record.previous_analysis is None
                else record.previous_analysis.assessment.value
            ),
            "previous_trace_root": (
                None if record.previous_trace is None
                else record.previous_trace.root_proposition_id
            ),
        }
        try:
            self._append(event_id, "FEEDBACK", payload)
        except Exception:
            # Feedback evidence is already an immutable canonical record. Do
            # not pretend it can be rolled back; expose the failed journal write.
            raise RuntimeError(
                "feedback evidence was recorded in SemanticCore but its journal event failed; "
                "inspect the evidence IDs on the returned AdaptationLedger before retrying"
            )
        return record

    def record_outcome(
        self,
        event_id: str,
        context: str,
        action: str,
        reward: Decimal | int | float | str,
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        notes: str | None = None,
        strategy: str | None = None,
    ) -> DecisionOutcome:
        """Record action outcome for later evidence-grounded strategy evaluation."""
        self._ensure_open()
        normalized = _reward(reward)
        outcome = self.adaptation.record_outcome(
            event_id, context, action, normalized, source=source,
            evidence_ids=evidence_ids, notes=notes, strategy=strategy,
        )
        self._append(event_id, "OUTCOME", {
            "context": context, "action": action, "reward": str(normalized),
            "source": source, "evidence_ids": list(evidence_ids),
            "notes": notes, "strategy": strategy,
        })
        return outcome

    def outcome_summary(self, *, context: str) -> tuple[tuple[str, int, Decimal], ...]:
        """Calculate context-local action means from durable outcome events."""
        self._ensure_open()
        if not context.strip():
            raise ValueError("context must not be empty")
        rows = self._db.execute(
            "SELECT payload_json FROM continuous_learning_events WHERE kind='OUTCOME' "
            "ORDER BY created_at, event_id"
        ).fetchall()
        grouped: dict[str, list[Decimal]] = {}
        for row in rows:
            payload = json.loads(row["payload_json"])
            if payload["context"] == context:
                grouped.setdefault(payload["action"], []).append(Decimal(payload["reward"]))
        return tuple(
            (action, len(values), sum(values, Decimal(0)) / len(values))
            for action, values in sorted(grouped.items())
        )

    def recommend_action(
        self, *, context: str, minimum_observations: int = 3
    ) -> ActionLearningRecommendation | None:
        """Return a cautious context-local recommendation; never execute it."""
        if isinstance(minimum_observations, bool) or not isinstance(minimum_observations, int) or minimum_observations < 1:
            raise ValueError("minimum_observations must be a positive integer")
        eligible = tuple(
            item for item in self.outcome_summary(context=context)
            if item[1] >= minimum_observations
        )
        if not eligible:
            return None
        action, count, mean = max(eligible, key=lambda item: (item[2], item[0]))
        return ActionLearningRecommendation(context, action, count, mean)

    def analyze_proposition(self, proposition_id: PropositionId | str):
        """Inspect a proposition's current reasoning error/uncertainty without changing it."""
        self._ensure_open()
        pid = PropositionId(str(proposition_id))
        if self.core.get_proposition(pid) is None:
            raise KeyError(f"unknown proposition: {proposition_id}")
        return AdaptationLedger.analyze_error(
            self.interface.workspace.reasoner, pid
        )

    def review_environment_change(
        self,
        event_id: str,
        earlier: SituationSnapshot,
        later: SituationSnapshot,
    ) -> ExperienceReviewPacket:
        """Compare two observed situations and persist a non-mutating review packet."""
        self._ensure_open()
        if not isinstance(earlier, SituationSnapshot) or not isinstance(later, SituationSnapshot):
            raise TypeError("earlier and later must be SituationSnapshot instances")
        packet = self.world.review(self.core, earlier, later)
        self._append(event_id, "ENVIRONMENT_REVIEW", {
            "candidate_count": len(packet.candidates),
            "candidates": [
                {
                    "proposition_id": str(item.proposition_id),
                    "kind": item.kind.value,
                    "previous_evidence_ids": [str(value) for value in item.previous_evidence_ids],
                    "new_evidence_ids": [str(value) for value in item.new_evidence_ids],
                    "provenance_independence": item.provenance_independence.value,
                    "warnings": list(item.warnings),
                }
                for item in packet.candidates
            ],
            "global_warnings": list(packet.global_warnings),
            "canonical_state_changed": packet.canonical_state_changed,
        })
        return packet

    def freshness_records(self, *, now: datetime | None = None) -> tuple[EvidenceFreshness, ...]:
        self._ensure_open()
        current = _utc(now)
        rows = self._db.execute(
            "SELECT f.* FROM evidence_freshness f "
            "JOIN continuous_learning_events e ON e.event_id=f.event_id "
            "ORDER BY f.observed_at, e.created_at, f.event_id, f.evidence_id"
        ).fetchall()
        result = []
        for row in rows:
            active = self.core.is_evidence_active(EvidenceId(row["evidence_id"]))
            result.append(EvidenceFreshness(
                row["evidence_id"], row["proposition_id"], row["observed_at"],
                row["expires_at"], row["reason"], active,
                active and row["expires_at"] is not None
                and _parse_timestamp(row["expires_at"]) <= current,
            ))
        return tuple(result)

    def stale_candidates(self, *, now: datetime | None = None) -> tuple[StaleEvidenceCandidate, ...]:
        self._ensure_open()
        result = []
        latest: dict[str, EvidenceFreshness] = {}
        for item in self.freshness_records(now=now):
            previous = latest.get(item.evidence_id)
            if previous is None or item.observed_at >= previous.observed_at:
                latest[item.evidence_id] = item
        for item in latest.values():
            if not item.stale:
                continue
            pid = PropositionId(item.proposition_id)
            proposition = self.core.get_proposition(pid)
            if proposition is None:
                continue
            evidence = self.core.get_evidence(EvidenceId(item.evidence_id))
            if evidence is None:
                continue
            result.append(StaleEvidenceCandidate(
                item.evidence_id, item.proposition_id, proposition.predicate,
                evidence.source, item.expires_at, item.reason,
                self.core.assessment_for(pid), item.active,
            ))
        return tuple(result)

    def adjudicate_stale_evidence(
        self,
        candidate: StaleEvidenceCandidate,
        *,
        replacement_stance: EvidenceStance,
        replacement_source: str,
        replacement_confidence: float,
        reason: str,
        actor: str,
        replacement_content: str | None = None,
        replacement_origin: EvidenceOrigin | None = None,
    ):
        """Explicitly replace an expired evidence record; never auto-delete it."""
        self._ensure_open()
        if not isinstance(candidate, StaleEvidenceCandidate):
            raise TypeError("candidate must be a StaleEvidenceCandidate")
        if actor.strip().casefold() != "user":
            raise PermissionError("stale evidence requires explicit user adjudication")
        if not reason.strip():
            raise ValueError("adjudication reason must not be empty")
        current = {item.evidence_id: item for item in self.stale_candidates()}
        if current.get(candidate.evidence_id) != candidate:
            raise ValueError("stale evidence candidate is no longer current")
        evidence = self.core.get_evidence(EvidenceId(candidate.evidence_id))
        if evidence is None or not self.core.is_evidence_active(evidence.id):
            raise ValueError("stale evidence is no longer active")
        adjudication_event_id = f"STALE_REVIEW:{candidate.evidence_id}:{reason}"
        if self._db.execute(
            "SELECT 1 FROM continuous_learning_events WHERE event_id=?",
            (adjudication_event_id,),
        ).fetchone() is not None:
            raise ValueError("this stale-evidence adjudication was already recorded")
        replacement = self.core.correct_evidence(
            evidence.id, stance=replacement_stance, source=replacement_source,
            confidence=replacement_confidence, actor="user", reason=reason,
            content=replacement_content, origin=replacement_origin,
        )
        self._append(
            adjudication_event_id,
            "STALE_EVIDENCE_ADJUDICATION",
            {
                "old_evidence_id": candidate.evidence_id,
                "replacement_evidence_id": str(replacement.id),
                "proposition_id": candidate.proposition_id,
                "reason": reason,
                "actor": "user",
            },
        )
        return replacement

    def review(self, *, now: datetime | None = None, **learning_options) -> ContinuousLearningReview:
        """Run relationship learning and freshness review as one inspectable cycle."""
        self._ensure_open()
        learning = self.learning.review(**learning_options)
        freshness = self.freshness_records(now=now)
        stale = self.stale_candidates(now=now)
        warnings = (
            "LEARNING_REVIEW_DOES_NOT_CONFIRM_OR_REJECT_HYPOTHESES",
            "STALE_EVIDENCE_IS_FLAGGED_NOT_RETRACTED",
            "UNOBSERVED_CHANGES_ARE_NOT_NEGATIVE_EVIDENCE",
            "CANONICAL_SEMANTICCORE_AND_HYPOTHESIS_WORKSPACE_MUST_BE_RESTORED_SEPARATELY",
        )
        return ContinuousLearningReview(learning, freshness, stale, warnings)

    def close(self) -> None:
        if self._closed:
            return
        self.evolution.close()
        self._db.close()
        self._closed = True

    def __enter__(self) -> "ContinuousLearningCoordinator":
        self._ensure_open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
