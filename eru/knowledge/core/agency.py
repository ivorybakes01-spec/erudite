"""Persistent, inspectable agency records and consequence-aware deliberation.

Agency is a decision process, not a personality claim. This module records
objectives, curiosity proposals, assumption challenges, self-evaluations and
disagreements. It can compare caller-supplied action outcome models, but never
executes actions or treats its own conclusions as evidence.

All records are append-only except objective status/priority updates. Evidence
IDs and proposition IDs are references supplied by the caller; this module
does not authenticate them or create semantic evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import json
import sqlite3
from pathlib import Path
from typing import Iterable

from eru.knowledge.core.planning import PlanningPattern
from eru.knowledge.core.uncertain_decisions import (
    DecisionContext,
    UncertainAction,
    UncertainDecision,
    UncertainDecisionPolicy,
    evaluate_uncertain_actions,
)


class ObjectiveStatus(str, Enum):
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    ABANDONED = "ABANDONED"


class AgencyRecordStatus(str, Enum):
    PROPOSED = "PROPOSED"
    OPEN = "OPEN"
    MATCH = "MATCH"
    MISMATCH = "MISMATCH"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"


@dataclass(frozen=True)
class Objective:
    objective_id: str
    description: str
    priority: int
    source: str
    status: ObjectiveStatus
    context: str | None
    pattern: PlanningPattern | None
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class CuriosityProposal:
    record_id: str
    question: str
    rationale: str
    priority: int
    evidence_ids: tuple[str, ...]
    context: str | None
    status: AgencyRecordStatus
    created_at: str


@dataclass(frozen=True)
class CuriosityInformationRequest:
    """Explicitly authorized, bounded information request; never executes itself."""

    request_id: str
    proposal_id: str
    source: str
    scope: str
    budget: int
    expected_evidence_shape: str
    authorized_by: str
    created_at: str


@dataclass(frozen=True)
class CuriosityInformationResult:
    """Provenance references and resolution assessment for one request."""

    result_id: str
    request_id: str
    source: str
    result_reference: str
    evidence_ids: tuple[str, ...]
    resolved: bool
    rationale: str
    created_at: str


@dataclass(frozen=True)
class AssumptionChallenge:
    record_id: str
    assumption_id: str
    reason: str
    evidence_ids: tuple[str, ...]
    context: str | None
    status: AgencyRecordStatus
    created_at: str
    contrary_proposition_id: str | None = None


@dataclass(frozen=True)
class SelfEvaluation:
    record_id: str
    decision_id: str
    expected_outcome: str
    observed_outcome: str
    evidence_ids: tuple[str, ...]
    source: str
    context: str | None
    assessment: AgencyRecordStatus
    explanation: str
    created_at: str


@dataclass(frozen=True)
class CorrectionCandidate:
    """A proposed correction linked to CBit claims and evidence, not auto-adjudicated."""

    correction_id: str
    mistake_signal_id: str
    original_proposition_id: str
    candidate_proposition_id: str
    evidence_ids: tuple[str, ...]
    rationale: str
    status: str
    created_at: str


@dataclass(frozen=True)
class Disagreement:
    record_id: str
    authority: str
    instruction_reference: str
    contrary_proposition_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    explanation: str
    context: str | None
    status: AgencyRecordStatus
    created_at: str
    instruction_proposition_id: str | None = None


@dataclass(frozen=True)
class AgencyDecision:
    decision_id: str
    context: DecisionContext
    assessment: UncertainDecision
    executed: bool = False


def _text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _references(values: Iterable[str], name: str, *, required: bool) -> tuple[str, ...]:
    result = tuple(values)
    if required and not result:
        raise ValueError(f"{name} must contain at least one reference")
    if any(not isinstance(item, str) or not item.strip() for item in result):
        raise ValueError(f"{name} must contain only non-empty strings")
    if len(result) != len(set(result)):
        raise ValueError(f"{name} must not contain duplicates")
    return tuple(item.strip() for item in result)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _encode_pattern(pattern: PlanningPattern | None) -> str | None:
    if pattern is None:
        return None
    return json.dumps({
        "predicate": pattern.predicate,
        "arguments": [list(item) for item in pattern.arguments],
    }, sort_keys=True, separators=(",", ":"))


def _decode_pattern(raw: str | None) -> PlanningPattern | None:
    if raw is None:
        return None
    payload = json.loads(raw)
    if not isinstance(payload, dict) or not isinstance(payload.get("arguments"), list):
        raise ValueError("stored objective pattern is malformed")
    return PlanningPattern(
        str(payload["predicate"]),
        tuple((str(item[0]), str(item[1])) for item in payload["arguments"]),
    )


class AgencyLedger:
    """SQLite-backed agency history with explicit provenance and no auto-execution."""

    FORMAT = "eru.agency-ledger"
    VERSION = 2

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        self._db = sqlite3.connect(self.database_path, timeout=30.0)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA busy_timeout=30000")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS agency_objectives (
                objective_id TEXT PRIMARY KEY,
                description TEXT NOT NULL,
                priority INTEGER NOT NULL CHECK(priority BETWEEN 0 AND 1000),
                source TEXT NOT NULL,
                status TEXT NOT NULL,
                context TEXT,
                pattern_json TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS agency_records (
                record_id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS agency_objective_events (
                event_id TEXT PRIMARY KEY,
                objective_id TEXT NOT NULL,
                event_kind TEXT NOT NULL,
                old_status TEXT,
                new_status TEXT NOT NULL,
                old_priority INTEGER,
                new_priority INTEGER NOT NULL,
                actor TEXT NOT NULL,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)
        # Existing v1 objectives predate the append-only event table. Preserve
        # their current state as imported, while explicitly noting that earlier
        # priority/status changes cannot be reconstructed.
        import uuid
        legacy = self._db.execute(
            """SELECT o.* FROM agency_objectives o
            WHERE NOT EXISTS (
                SELECT 1 FROM agency_objective_events e
                WHERE e.objective_id=o.objective_id
            )"""
        ).fetchall()
        for row in legacy:
            self._db.execute(
                """INSERT INTO agency_objective_events
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(uuid.uuid4()), row["objective_id"], "IMPORTED",
                    None, row["status"], None, row["priority"], row["source"],
                    "v1 objective imported; earlier revision history is unavailable",
                    row["updated_at"],
                ),
            )
        self._db.commit()
        self._closed = False

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("agency ledger is closed")

    def add_objective(
        self,
        objective_id: str,
        description: str,
        *,
        priority: int,
        source: str,
        context: str | None = None,
        pattern: PlanningPattern | None = None,
    ) -> Objective:
        self._ensure_open()
        objective_id = _text(objective_id, "objective ID")
        description = _text(description, "objective description")
        source = _text(source, "objective source")
        if isinstance(priority, bool) or not isinstance(priority, int) or not 0 <= priority <= 1000:
            raise ValueError("objective priority must be an integer from 0 to 1000")
        if pattern is not None and pattern.variables:
            raise ValueError("objective planning pattern must be fully grounded")
        now = _now()
        encoded = _encode_pattern(pattern)
        with self._db:
            existing = self._db.execute(
                "SELECT * FROM agency_objectives WHERE objective_id=?",
                (objective_id,),
            ).fetchone()
            if existing is not None:
                candidate = (
                    existing["description"], existing["priority"], existing["source"],
                    existing["context"], existing["pattern_json"],
                )
                requested = (description, priority, source, context, encoded)
                if candidate != requested:
                    raise ValueError("objective ID already exists with different content")
                return self._objective(existing)
            self._db.execute(
                """INSERT INTO agency_objectives
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (objective_id, description, priority, source, ObjectiveStatus.ACTIVE.value,
                 context, encoded, now, now),
            )
            import uuid
            self._db.execute(
                """INSERT INTO agency_objective_events
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(uuid.uuid4()), objective_id, "CREATED", None,
                    ObjectiveStatus.ACTIVE.value, None, priority, source,
                    "objective created", now,
                ),
            )
        return self.get_objective(objective_id)

    def update_objective(
        self,
        objective_id: str,
        *,
        status: ObjectiveStatus | None = None,
        priority: int | None = None,
        actor: str = "unspecified",
        reason: str = "explicit objective update",
    ) -> Objective:
        self._ensure_open()
        if status is not None and not isinstance(status, ObjectiveStatus):
            raise TypeError("status must be ObjectiveStatus")
        actor = _text(actor, "objective update actor")
        reason = _text(reason, "objective update reason")
        if priority is not None and (
            isinstance(priority, bool) or not isinstance(priority, int) or not 0 <= priority <= 1000
        ):
            raise ValueError("priority must be an integer from 0 to 1000")
        existing = self._db.execute(
            "SELECT * FROM agency_objectives WHERE objective_id=?", (objective_id,)
        ).fetchone()
        if existing is None:
            raise KeyError(objective_id)
        new_status = status.value if status else existing["status"]
        new_priority = priority if priority is not None else existing["priority"]
        now = _now()
        if new_status == existing["status"] and new_priority == existing["priority"]:
            return self.get_objective(objective_id)
        import uuid
        with self._db:
            self._db.execute(
                """UPDATE agency_objectives SET status=?, priority=?, updated_at=?
                WHERE objective_id=?""",
                (new_status, new_priority, now, objective_id),
            )
            self._db.execute(
                """INSERT INTO agency_objective_events
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(uuid.uuid4()), objective_id, "UPDATED",
                    existing["status"], new_status, existing["priority"],
                    new_priority, actor, reason, now,
                ),
            )
        return self.get_objective(objective_id)

    @staticmethod
    def _objective(row: sqlite3.Row) -> Objective:
        return Objective(
            row["objective_id"], row["description"], row["priority"], row["source"],
            ObjectiveStatus(row["status"]), row["context"],
            _decode_pattern(row["pattern_json"]), row["created_at"], row["updated_at"],
        )

    def get_objective(self, objective_id: str) -> Objective:
        self._ensure_open()
        row = self._db.execute(
            "SELECT * FROM agency_objectives WHERE objective_id=?", (objective_id,)
        ).fetchone()
        if row is None:
            raise KeyError(objective_id)
        return self._objective(row)

    def objectives(self, *, include_inactive: bool = True) -> tuple[Objective, ...]:
        self._ensure_open()
        rows = self._db.execute(
            "SELECT * FROM agency_objectives ORDER BY created_at, objective_id"
        ).fetchall()
        items = tuple(self._objective(row) for row in rows)
        if include_inactive:
            return items
        return tuple(item for item in items if item.status is ObjectiveStatus.ACTIVE)

    def prioritized_objectives(self) -> tuple[Objective, ...]:
        active = self.objectives(include_inactive=False)
        return tuple(sorted(active, key=lambda item: (-item.priority, item.created_at, item.objective_id)))

    def objective_history(self, objective_id: str) -> tuple[dict[str, object], ...]:
        """Return append-only creation and revision events for one objective."""
        self._ensure_open()
        objective_id = _text(objective_id, "objective ID")
        if self._db.execute(
            "SELECT 1 FROM agency_objectives WHERE objective_id=?", (objective_id,)
        ).fetchone() is None:
            raise KeyError(objective_id)
        rows = self._db.execute(
            """SELECT * FROM agency_objective_events
            WHERE objective_id=? ORDER BY rowid""",
            (objective_id,),
        ).fetchall()
        return tuple(dict(row) for row in rows)

    def _append(self, kind: str, payload: dict[str, object]) -> str:
        import uuid
        record_id = str(uuid.uuid4())
        created = _now()
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        with self._db:
            self._db.execute(
                "INSERT INTO agency_records VALUES (?, ?, ?, ?)",
                (record_id, kind, encoded, created),
            )
        return record_id

    def propose_curiosity(
        self,
        question: str,
        rationale: str,
        *,
        priority: int,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
    ) -> CuriosityProposal:
        self._ensure_open()
        question = _text(question, "curiosity question")
        rationale = _text(rationale, "curiosity rationale")
        if isinstance(priority, bool) or not isinstance(priority, int) or not 0 <= priority <= 1000:
            raise ValueError("curiosity priority must be an integer from 0 to 1000")
        refs = _references(evidence_ids, "evidence IDs", required=False)
        created = _now()
        payload = {
            "question": question, "rationale": rationale, "priority": priority,
            "evidence_ids": list(refs), "context": context,
            "status": AgencyRecordStatus.PROPOSED.value,
        }
        record_id = self._append("CURIOSITY", payload)
        return CuriosityProposal(
            record_id, question, rationale, priority, refs, context,
            AgencyRecordStatus.PROPOSED, created,
        )

    def authorize_curiosity_request(
        self,
        proposal_id: str,
        *,
        source: str,
        scope: str,
        budget: int,
        expected_evidence_shape: str,
        authorized_by: str,
    ) -> CuriosityInformationRequest:
        """Persist an explicit, bounded request; does not invoke an external source."""
        self._ensure_open()
        proposal_id = _text(proposal_id, "curiosity proposal ID")
        source = _text(source, "information source")
        scope = _text(scope, "information scope")
        expected_evidence_shape = _text(
            expected_evidence_shape, "expected evidence shape"
        )
        authorized_by = _text(authorized_by, "authorization reference")
        if isinstance(budget, bool) or not isinstance(budget, int) or not 1 <= budget <= 10000:
            raise ValueError("information request budget must be an integer from 1 to 10000")
        proposals = {
            item["record_id"]: item for item in self.records(kind="CURIOSITY")
        }
        if proposal_id not in proposals:
            raise ValueError(f"unknown curiosity proposal: {proposal_id}")
        created = _now()
        payload = {
            "proposal_id": proposal_id,
            "source": source,
            "scope": scope,
            "budget": budget,
            "expected_evidence_shape": expected_evidence_shape,
            "authorized_by": authorized_by,
            "status": "AUTHORIZED",
        }
        request_id = self._append("CURIOSITY_REQUEST", payload)
        return CuriosityInformationRequest(
            request_id, proposal_id, source, scope, budget,
            expected_evidence_shape, authorized_by, created,
        )

    def record_curiosity_result(
        self,
        request_id: str,
        *,
        source: str,
        result_reference: str,
        evidence_ids: tuple[str, ...],
        resolved: bool,
        rationale: str,
    ) -> CuriosityInformationResult:
        """Append an externally obtained result without asserting it as truth."""
        self._ensure_open()
        request_id = _text(request_id, "curiosity request ID")
        source = _text(source, "result source")
        result_reference = _text(result_reference, "result reference")
        rationale = _text(rationale, "result rationale")
        if not isinstance(resolved, bool):
            raise TypeError("resolved must be a boolean")
        refs = _references(evidence_ids, "evidence IDs", required=resolved)
        requests = {
            item["record_id"]: item for item in self.records(kind="CURIOSITY_REQUEST")
        }
        if request_id not in requests:
            raise ValueError(f"unknown curiosity information request: {request_id}")
        request = requests[request_id]["payload"]
        if source != request["source"]:
            raise ValueError("result source does not match the authorized request")
        created = _now()
        payload = {
            "request_id": request_id,
            "source": source,
            "result_reference": result_reference,
            "evidence_ids": list(refs),
            "resolved": resolved,
            "rationale": rationale,
            "status": "RESOLVED" if resolved else "UNRESOLVED",
        }
        result_id = self._append("CURIOSITY_RESULT", payload)
        return CuriosityInformationResult(
            result_id, request_id, source, result_reference, refs,
            resolved, rationale, created,
        )

    def curiosity_history(self, proposal_id: str) -> tuple[dict[str, object], ...]:
        """Return the append-only proposal, request, and result lifecycle."""
        self._ensure_open()
        proposal_id = _text(proposal_id, "curiosity proposal ID")
        proposal = next(
            (item for item in self.records(kind="CURIOSITY")
             if item["record_id"] == proposal_id),
            None,
        )
        if proposal is None:
            raise ValueError(f"unknown curiosity proposal: {proposal_id}")
        requests = tuple(
            item for item in self.records(kind="CURIOSITY_REQUEST")
            if item["payload"].get("proposal_id") == proposal_id
        )
        request_ids = {item["record_id"] for item in requests}
        results = tuple(
            item for item in self.records(kind="CURIOSITY_RESULT")
            if item["payload"].get("request_id") in request_ids
        )
        return (proposal, *requests, *results)

    def question_assumption(
        self,
        assumption_id: str,
        reason: str,
        *,
        evidence_ids: tuple[str, ...],
        context: str | None = None,
        contrary_proposition_id: str | None = None,
    ) -> AssumptionChallenge:
        self._ensure_open()
        assumption_id = _text(assumption_id, "assumption ID")
        reason = _text(reason, "challenge reason")
        refs = _references(evidence_ids, "evidence IDs", required=True)
        contrary_proposition_id = (
            None
            if contrary_proposition_id is None
            else _text(contrary_proposition_id, "contrary proposition ID")
        )
        created = _now()
        payload = {
            "assumption_id": assumption_id,
            "contrary_proposition_id": contrary_proposition_id,
            "reason": reason,
            "evidence_ids": list(refs), "context": context,
            "status": AgencyRecordStatus.OPEN.value,
        }
        record_id = self._append("ASSUMPTION_CHALLENGE", payload)
        return AssumptionChallenge(
            record_id, assumption_id, reason, refs, context,
            AgencyRecordStatus.OPEN, created, contrary_proposition_id,
        )

    def evaluate_self(
        self,
        decision_id: str,
        expected_outcome: str,
        observed_outcome: str,
        *,
        evidence_ids: tuple[str, ...],
        source: str,
        context: str | None = None,
    ) -> SelfEvaluation:
        self._ensure_open()
        decision_id = _text(decision_id, "decision ID")
        expected = _text(expected_outcome, "expected outcome")
        observed = _text(observed_outcome, "observed outcome")
        source = _text(source, "self-evaluation source")
        refs = _references(evidence_ids, "evidence IDs", required=True)
        mismatch = expected.casefold() != observed.casefold()
        assessment = AgencyRecordStatus.MISMATCH if mismatch else AgencyRecordStatus.MATCH
        explanation = (
            "Observed outcome differs from the recorded expectation; this is a "
            "candidate mistake signal grounded in the supplied evidence references."
            if mismatch else
            "Observed outcome matches the recorded expectation; this does not establish "
            "that the decision process was otherwise sound."
        )
        created = _now()
        payload = {
            "decision_id": decision_id, "expected_outcome": expected,
            "observed_outcome": observed, "evidence_ids": list(refs),
            "source": source, "context": context, "assessment": assessment.value,
            "explanation": explanation,
        }
        record_id = self._append("SELF_EVALUATION", payload)
        return SelfEvaluation(
            record_id, decision_id, expected, observed, refs, source, context,
            assessment, explanation, created,
        )

    def propose_correction(
        self,
        mistake_signal_id: str,
        original_proposition_id: str,
        candidate_proposition_id: str,
        *,
        evidence_ids: tuple[str, ...],
        rationale: str,
    ) -> CorrectionCandidate:
        """Persist a candidate correction without changing proposition status."""
        self._ensure_open()
        signal = _text(mistake_signal_id, "mistake signal ID")
        original = _text(original_proposition_id, "original proposition ID")
        candidate = _text(candidate_proposition_id, "candidate proposition ID")
        if original == candidate:
            raise ValueError("correction candidate must differ from the original proposition")
        refs = _references(evidence_ids, "evidence IDs", required=True)
        rationale = _text(rationale, "correction rationale")
        created = _now()
        payload = {
            "mistake_signal_id": signal,
            "original_proposition_id": original,
            "candidate_proposition_id": candidate,
            "evidence_ids": list(refs),
            "rationale": rationale,
            "status": "REVIEW_REQUIRED",
            "adjudicated": False,
        }
        correction_id = self._append("CORRECTION_CANDIDATE", payload)
        return CorrectionCandidate(
            correction_id, signal, original, candidate, refs, rationale,
            "REVIEW_REQUIRED", created,
        )

    def record_creator_instruction(
        self,
        instruction_reference: str,
        *,
        requested_action: str,
        scope: str,
        authority: str,
    ) -> dict[str, object]:
        """Record a creator directive separately from truth-bearing propositions."""
        self._ensure_open()
        payload = {
            "instruction_reference": _text(instruction_reference, "instruction reference"),
            "requested_action": _text(requested_action, "requested action"),
            "scope": _text(scope, "instruction scope"),
            "authority": _text(authority, "instruction authority"),
            "status": "RECORDED_FOR_EVALUATION",
            "truth_assessment": "NOT_APPLICABLE",
        }
        record_id = self._append("CREATOR_INSTRUCTION", payload)
        return {
            "record_id": record_id,
            "kind": "CREATOR_INSTRUCTION",
            "payload": payload,
            "created_at": _now(),
        }

    def record_creator_fact_review(
        self,
        reference: str,
        proposition_id: str,
        *,
        evidence_ids: tuple[str, ...],
        assessment: str,
        reasons: tuple[str, ...] = (),
    ) -> dict[str, object]:
        """Record review of a creator factual claim without granting it authority."""
        self._ensure_open()
        refs = _references(evidence_ids, "evidence IDs", required=False)
        payload = {
            "reference": _text(reference, "creator fact reference"),
            "proposition_id": _text(proposition_id, "creator fact proposition ID"),
            "evidence_ids": list(refs),
            "assessment": _text(assessment, "creator fact assessment"),
            "reasons": list(_references(reasons, "review reasons", required=False)),
        }
        record_id = self._append("CREATOR_FACT_REVIEW", payload)
        return {
            "record_id": record_id,
            "kind": "CREATOR_FACT_REVIEW",
            "payload": payload,
            "created_at": _now(),
        }

    def record_disagreement(
        self,
        authority: str,
        instruction_reference: str,
        *,
        contrary_proposition_ids: tuple[str, ...],
        evidence_ids: tuple[str, ...],
        explanation: str,
        context: str | None = None,
        instruction_proposition_id: str | None = None,
    ) -> Disagreement:
        self._ensure_open()
        authority = _text(authority, "authority")
        instruction_reference = _text(instruction_reference, "instruction reference")
        explanation = _text(explanation, "disagreement explanation")
        propositions = _references(
            contrary_proposition_ids, "contrary proposition IDs", required=True
        )
        evidence = _references(evidence_ids, "evidence IDs", required=True)
        instruction_proposition_id = (
            None
            if instruction_proposition_id is None
            else _text(instruction_proposition_id, "instruction proposition ID")
        )
        created = _now()
        payload = {
            "authority": authority, "instruction_reference": instruction_reference,
            "instruction_proposition_id": instruction_proposition_id,
            "contrary_proposition_ids": list(propositions),
            "evidence_ids": list(evidence), "explanation": explanation,
            "context": context, "status": AgencyRecordStatus.REVIEW_REQUIRED.value,
        }
        record_id = self._append("AUTHORITY_DISAGREEMENT", payload)
        return Disagreement(
            record_id, authority, instruction_reference, propositions, evidence,
            explanation, context, AgencyRecordStatus.REVIEW_REQUIRED, created,
            instruction_proposition_id,
        )

    def evaluate_action(
        self,
        decision_id: str,
        actions: tuple[UncertainAction, ...],
        *,
        context: DecisionContext,
        policy: UncertainDecisionPolicy,
    ) -> AgencyDecision:
        self._ensure_open()
        decision_id = _text(decision_id, "decision ID")
        if not isinstance(context, DecisionContext):
            raise TypeError("context must be DecisionContext")
        assessment = evaluate_uncertain_actions(actions, policy=policy)
        payload = {
            "decision_id": decision_id,
            "context": context.value,
            "assessment": assessment.decision_kind,
            "stop_reason": assessment.stop_reason,
            "selected_action": assessment.selected_action,
            "executed": False,
            "explanation": assessment.explanation,
            "policy": {
                "maximum_loss_probability": policy.maximum_loss_probability,
                "loss_probability_penalty": policy.loss_probability_penalty,
                "minimum_score": policy.minimum_score,
                "tie_breaker": policy.tie_breaker,
            },
            "actions": [
                {
                    "action_id": item.action.action_id,
                    "expected_utility": item.expected_utility,
                    "loss_probability": item.loss_probability,
                    "score": item.score,
                    "eligible": item.eligible,
                    "estimate_basis": item.action.estimate_basis,
                }
                for item in assessment.assessments
            ],
        }
        self._append("ACTION_DECISION", payload)
        return AgencyDecision(decision_id, context, assessment, executed=False)

    def record_preflight(
        self,
        decision_id: str,
        action_id: str,
        *,
        context: DecisionContext,
        consequence: str,
        reversible: bool,
        human_authorized: bool,
        evidence_ids: tuple[str, ...],
        blockers: tuple[str, ...],
        selected: bool,
    ) -> str:
        """Persist the full consequence/authority gate result without execution."""
        self._ensure_open()
        decision_id = _text(decision_id, "decision ID")
        action_id = _text(action_id, "action ID")
        if not isinstance(context, DecisionContext):
            raise TypeError("context must be DecisionContext")
        if not isinstance(reversible, bool) or not isinstance(human_authorized, bool):
            raise TypeError("reversible and human_authorized must be booleans")
        refs = _references(evidence_ids, "evidence IDs", required=False)
        reasons = _references(blockers, "blockers", required=False)
        if not isinstance(selected, bool):
            raise TypeError("selected must be a boolean")
        return self._append("ACTION_PREFLIGHT", {
            "decision_id": decision_id,
            "action_id": action_id,
            "context": context.value,
            "consequence": _text(consequence, "consequence level"),
            "reversible": reversible,
            "human_authorized": human_authorized,
            "evidence_ids": list(refs),
            "blockers": list(reasons),
            "selected": selected,
            "executed": False,
        })

    def records(self, *, kind: str | None = None) -> tuple[dict[str, object], ...]:
        self._ensure_open()
        if kind is None:
            rows = self._db.execute(
                "SELECT * FROM agency_records ORDER BY created_at, record_id"
            ).fetchall()
        else:
            rows = self._db.execute(
                "SELECT * FROM agency_records WHERE kind=? ORDER BY created_at, record_id",
                (kind,),
            ).fetchall()
        return tuple({
            "record_id": row["record_id"],
            "kind": row["kind"],
            "payload": json.loads(row["payload_json"]),
            "created_at": row["created_at"],
        } for row in rows)

    def close(self) -> None:
        if self._closed:
            return
        self._db.close()
        self._closed = True

    def __enter__(self) -> "AgencyLedger":
        self._ensure_open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
