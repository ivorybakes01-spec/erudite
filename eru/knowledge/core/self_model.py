"""Inspectable persistent self-model state and capability ledger.

This module records operational capabilities, internal computational signals,
commitments, and action attribution. It does not model subjective feelings or
claim consciousness. Every entry is a sourced record, not an automatic truth.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import json
import math
import sqlite3
from pathlib import Path
from typing import Iterable, Mapping

from eru.knowledge.core.agency import AgencyLedger, Objective, ObjectiveStatus
from eru.knowledge.stores.episodic_memory import ActionAttribution


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be non-empty text")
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


class CapabilityStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    LIMITED = "LIMITED"
    UNAVAILABLE = "UNAVAILABLE"
    UNVERIFIED = "UNVERIFIED"


class InternalSignal(str, Enum):
    UNCERTAINTY = "UNCERTAINTY"
    CONFIDENCE = "CONFIDENCE"
    CURIOSITY = "CURIOSITY"
    GOAL_CONFLICT = "GOAL_CONFLICT"
    COGNITIVE_LOAD = "COGNITIVE_LOAD"
    URGENCY = "URGENCY"
    RISK = "RISK"


@dataclass(frozen=True)
class CapabilityAssessment:
    event_id: int
    name: str
    status: CapabilityStatus
    description: str
    limitation: str
    source: str
    evidence_refs: tuple[str, ...]
    occurred_at: str


@dataclass(frozen=True)
class InternalStateSnapshot:
    state_id: int
    context: str
    signals: tuple[tuple[InternalSignal, float], ...]
    source: str
    evidence_refs: tuple[str, ...]
    occurred_at: str


@dataclass(frozen=True)
class ActionAttributionRecord:
    event_id: int
    action_id: str
    attribution: ActionAttribution
    episode_id: str | None
    source: str
    evidence_refs: tuple[str, ...]
    note: str
    occurred_at: str


@dataclass(frozen=True)
class SelfModelGuidance:
    context: str | None
    directives: tuple[str, ...]
    reasons: tuple[str, ...]
    evidence_refs: tuple[str, ...]


@dataclass(frozen=True)
class SelfModelActionGate:
    gate_id: int
    action_id: str
    context: str | None
    state_available: bool
    allowed: bool
    directives: tuple[str, ...]
    blockers: tuple[str, ...]
    evidence_refs: tuple[str, ...]
    occurred_at: str


@dataclass(frozen=True)
class SelfModelSnapshot:
    capabilities: tuple[CapabilityAssessment, ...]
    internal_state: InternalStateSnapshot | None
    commitments: tuple[Objective, ...]
    action_attributions: tuple[ActionAttributionRecord, ...]
    action_gates: tuple[SelfModelActionGate, ...]


class SelfModelLedger:
    """Append-only SQLite ledger for capability, internal state, and attribution."""

    def __init__(self, database_path: str | Path) -> None:
        self.path = str(database_path)
        self._connection = sqlite3.connect(self.path)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS self_capability_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                status TEXT NOT NULL,
                description TEXT NOT NULL,
                limitation TEXT NOT NULL,
                source TEXT NOT NULL,
                evidence_refs_json TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS self_capability_latest "
            "ON self_capability_events(name, event_id)"
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS self_state_snapshots (
                state_id INTEGER PRIMARY KEY AUTOINCREMENT,
                context TEXT NOT NULL,
                signals_json TEXT NOT NULL,
                source TEXT NOT NULL,
                evidence_refs_json TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS self_state_latest "
            "ON self_state_snapshots(context, state_id)"
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS self_action_attributions (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                action_id TEXT NOT NULL,
                attribution TEXT NOT NULL,
                episode_id TEXT,
                source TEXT NOT NULL,
                evidence_refs_json TEXT NOT NULL,
                note TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS self_action_latest "
            "ON self_action_attributions(action_id, event_id)"
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS self_model_action_gates (
                gate_id INTEGER PRIMARY KEY AUTOINCREMENT,
                action_id TEXT NOT NULL,
                context TEXT,
                state_available INTEGER NOT NULL CHECK (state_available IN (0, 1)),
                allowed INTEGER NOT NULL CHECK (allowed IN (0, 1)),
                directives_json TEXT NOT NULL,
                blockers_json TEXT NOT NULL,
                evidence_refs_json TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS self_model_action_gates_latest "
            "ON self_model_action_gates(action_id, gate_id)"
        )
        self._connection.commit()
        self._closed = False

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("self-model ledger is closed")

    def record_capability(
        self,
        name: str,
        status: CapabilityStatus,
        description: str,
        *,
        source: str,
        evidence_refs: Iterable[str] = (),
        limitation: str = "",
    ) -> CapabilityAssessment:
        self._ensure_open()
        name = _text(name, "capability name").upper()
        description = _text(description, "capability description")
        source = _text(source, "capability source")
        limitation = limitation.strip() if isinstance(limitation, str) else None
        if limitation is None:
            raise TypeError("limitation must be text")
        if not isinstance(status, CapabilityStatus):
            raise TypeError("status must be a CapabilityStatus")
        refs = _references(
            evidence_refs, "capability evidence references",
            required=status is not CapabilityStatus.UNVERIFIED,
        )
        if status in {CapabilityStatus.LIMITED, CapabilityStatus.UNAVAILABLE} and not limitation:
            raise ValueError("limited or unavailable capabilities require a limitation")
        occurred = _now()
        self._connection.execute(
            """INSERT INTO self_capability_events
               (name, status, description, limitation, source,
                evidence_refs_json, occurred_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (name, status.value, description, limitation, source,
             json.dumps(refs), occurred),
        )
        self._connection.commit()
        row = self._connection.execute(
            "SELECT * FROM self_capability_events WHERE event_id=last_insert_rowid()"
        ).fetchone()
        return self._capability_from_row(row)

    def capability(self, name: str) -> CapabilityAssessment:
        self._ensure_open()
        name = _text(name, "capability name").upper()
        row = self._connection.execute(
            "SELECT * FROM self_capability_events WHERE name=? "
            "ORDER BY event_id DESC LIMIT 1", (name,)
        ).fetchone()
        if row is None:
            raise KeyError(f"unknown capability: {name}")
        return self._capability_from_row(row)

    def capabilities(self) -> tuple[CapabilityAssessment, ...]:
        self._ensure_open()
        rows = self._connection.execute(
            """SELECT event.* FROM self_capability_events AS event
               JOIN (
                   SELECT name, MAX(event_id) AS latest_id
                   FROM self_capability_events GROUP BY name
               ) AS latest ON event.event_id=latest.latest_id
               ORDER BY event.name"""
        ).fetchall()
        return tuple(self._capability_from_row(row) for row in rows)

    def capability_history(self, name: str) -> tuple[CapabilityAssessment, ...]:
        self._ensure_open()
        name = _text(name, "capability name").upper()
        rows = self._connection.execute(
            "SELECT * FROM self_capability_events WHERE name=? ORDER BY event_id",
            (name,),
        ).fetchall()
        return tuple(self._capability_from_row(row) for row in rows)

    def record_internal_state(
        self,
        context: str,
        signals: Mapping[InternalSignal, float],
        *,
        source: str,
        evidence_refs: Iterable[str],
    ) -> InternalStateSnapshot:
        self._ensure_open()
        context = _text(context, "internal-state context")
        source = _text(source, "internal-state source")
        if not isinstance(signals, Mapping) or not signals:
            raise ValueError("signals must be a non-empty mapping")
        normalized: list[tuple[InternalSignal, float]] = []
        for key, value in signals.items():
            if not isinstance(key, InternalSignal):
                raise TypeError("signal keys must be InternalSignal values")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError("signal values must be numeric")
            numeric = float(value)
            if not math.isfinite(numeric) or not 0.0 <= numeric <= 1.0:
                raise ValueError("signal values must be finite and between 0 and 1")
            normalized.append((key, numeric))
        normalized.sort(key=lambda item: item[0].value)
        refs = _references(evidence_refs, "internal-state evidence references", required=True)
        occurred = _now()
        self._connection.execute(
            """INSERT INTO self_state_snapshots
               (context, signals_json, source, evidence_refs_json, occurred_at)
               VALUES (?, ?, ?, ?, ?)""",
            (context, json.dumps({key.value: value for key, value in normalized}),
             source, json.dumps(refs), occurred),
        )
        self._connection.commit()
        row = self._connection.execute(
            "SELECT * FROM self_state_snapshots WHERE state_id=last_insert_rowid()"
        ).fetchone()
        return self._state_from_row(row)

    def latest_internal_state(
        self, *, context: str | None = None
    ) -> InternalStateSnapshot | None:
        self._ensure_open()
        if context is not None:
            context = _text(context, "internal-state context")
            row = self._connection.execute(
                "SELECT * FROM self_state_snapshots WHERE context=? "
                "ORDER BY state_id DESC LIMIT 1", (context,)
            ).fetchone()
        else:
            row = self._connection.execute(
                "SELECT * FROM self_state_snapshots ORDER BY state_id DESC LIMIT 1"
            ).fetchone()
        return None if row is None else self._state_from_row(row)

    def internal_state_history(
        self, *, context: str | None = None, limit: int = 100
    ) -> tuple[InternalStateSnapshot, ...]:
        self._ensure_open()
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        if context is None:
            rows = self._connection.execute(
                "SELECT * FROM self_state_snapshots ORDER BY state_id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        else:
            context = _text(context, "internal-state context")
            rows = self._connection.execute(
                "SELECT * FROM self_state_snapshots WHERE context=? "
                "ORDER BY state_id DESC LIMIT ?", (context, limit)
            ).fetchall()
        return tuple(self._state_from_row(row) for row in reversed(rows))

    def record_action_gate(
        self,
        action_id: str,
        *,
        context: str | None,
        state_available: bool,
        allowed: bool,
        directives: Iterable[str],
        blockers: Iterable[str],
        evidence_refs: Iterable[str] = (),
    ) -> SelfModelActionGate:
        self._ensure_open()
        action_id = _text(action_id, "action ID")
        if context is not None:
            context = _text(context, "action-gate context")
        if not isinstance(state_available, bool) or not isinstance(allowed, bool):
            raise TypeError("state_available and allowed must be booleans")
        directive_values = _references(directives, "directives", required=False)
        blocker_values = _references(blockers, "blockers", required=False)
        refs = _references(evidence_refs, "action-gate evidence references", required=False)
        occurred = _now()
        self._connection.execute(
            """INSERT INTO self_model_action_gates
               (action_id, context, state_available, allowed, directives_json,
                blockers_json, evidence_refs_json, occurred_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (action_id, context, int(state_available), int(allowed),
             json.dumps(directive_values), json.dumps(blocker_values),
             json.dumps(refs), occurred),
        )
        self._connection.commit()
        row = self._connection.execute(
            "SELECT * FROM self_model_action_gates WHERE gate_id=last_insert_rowid()"
        ).fetchone()
        return self._gate_from_row(row)

    def action_gate_history(
        self, action_id: str | None = None, *, limit: int = 100
    ) -> tuple[SelfModelActionGate, ...]:
        self._ensure_open()
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        if action_id is None:
            rows = self._connection.execute(
                "SELECT * FROM self_model_action_gates ORDER BY gate_id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        else:
            action_id = _text(action_id, "action ID")
            rows = self._connection.execute(
                "SELECT * FROM self_model_action_gates WHERE action_id=? "
                "ORDER BY gate_id DESC LIMIT ?", (action_id, limit)
            ).fetchall()
        return tuple(self._gate_from_row(row) for row in reversed(rows))

    def record_action_attribution(
        self,
        action_id: str,
        attribution: ActionAttribution,
        *,
        source: str,
        evidence_refs: Iterable[str] = (),
        episode_id: str | None = None,
        note: str = "",
    ) -> ActionAttributionRecord:
        self._ensure_open()
        action_id = _text(action_id, "action ID")
        source = _text(source, "action-attribution source")
        if not isinstance(attribution, ActionAttribution):
            raise TypeError("attribution must be an ActionAttribution")
        if episode_id is not None:
            episode_id = _text(episode_id, "episode ID")
        if not isinstance(note, str):
            raise TypeError("note must be text")
        refs = _references(
            evidence_refs, "action-attribution evidence references",
            required=attribution is not ActionAttribution.UNKNOWN,
        )
        occurred = _now()
        self._connection.execute(
            """INSERT INTO self_action_attributions
               (action_id, attribution, episode_id, source, evidence_refs_json,
                note, occurred_at) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (action_id, attribution.value, episode_id, source, json.dumps(refs),
             note.strip(), occurred),
        )
        self._connection.commit()
        row = self._connection.execute(
            "SELECT * FROM self_action_attributions WHERE event_id=last_insert_rowid()"
        ).fetchone()
        return self._attribution_from_row(row)

    def action_attribution_history(
        self, action_id: str | None = None, *, limit: int = 100
    ) -> tuple[ActionAttributionRecord, ...]:
        self._ensure_open()
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        if action_id is None:
            rows = self._connection.execute(
                "SELECT * FROM self_action_attributions ORDER BY event_id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        else:
            action_id = _text(action_id, "action ID")
            rows = self._connection.execute(
                "SELECT * FROM self_action_attributions WHERE action_id=? "
                "ORDER BY event_id DESC LIMIT ?", (action_id, limit)
            ).fetchall()
        return tuple(self._attribution_from_row(row) for row in reversed(rows))

    @staticmethod
    def _capability_from_row(row: sqlite3.Row) -> CapabilityAssessment:
        return CapabilityAssessment(
            row["event_id"], row["name"], CapabilityStatus(row["status"]),
            row["description"], row["limitation"], row["source"],
            tuple(json.loads(row["evidence_refs_json"])), row["occurred_at"],
        )

    @staticmethod
    def _state_from_row(row: sqlite3.Row) -> InternalStateSnapshot:
        payload = json.loads(row["signals_json"])
        signals = tuple(sorted(
            ((InternalSignal(key), float(value)) for key, value in payload.items()),
            key=lambda item: item[0].value,
        ))
        return InternalStateSnapshot(
            row["state_id"], row["context"], signals, row["source"],
            tuple(json.loads(row["evidence_refs_json"])), row["occurred_at"],
        )

    @staticmethod
    def _gate_from_row(row: sqlite3.Row) -> SelfModelActionGate:
        return SelfModelActionGate(
            row["gate_id"], row["action_id"], row["context"],
            bool(row["state_available"]), bool(row["allowed"]),
            tuple(json.loads(row["directives_json"])),
            tuple(json.loads(row["blockers_json"])),
            tuple(json.loads(row["evidence_refs_json"])), row["occurred_at"],
        )

    @staticmethod
    def _attribution_from_row(row: sqlite3.Row) -> ActionAttributionRecord:
        return ActionAttributionRecord(
            row["event_id"], row["action_id"], ActionAttribution(row["attribution"]),
            row["episode_id"], row["source"],
            tuple(json.loads(row["evidence_refs_json"])), row["note"], row["occurred_at"],
        )

    def close(self) -> None:
        if self._closed:
            return
        self._connection.close()
        self._closed = True

    def __enter__(self) -> "SelfModelLedger":
        self._ensure_open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


class SelfModelCoordinator:
    """Compose persistent self-state with existing agency objectives."""

    def __init__(self, ledger: SelfModelLedger, agency: AgencyLedger) -> None:
        if not isinstance(ledger, SelfModelLedger):
            raise TypeError("ledger must be a SelfModelLedger")
        if not isinstance(agency, AgencyLedger):
            raise TypeError("agency must be an AgencyLedger")
        self.ledger = ledger
        self.agency = agency

    def snapshot(self, *, action_limit: int = 50) -> SelfModelSnapshot:
        if isinstance(action_limit, bool) or not isinstance(action_limit, int) or action_limit < 1:
            raise ValueError("action_limit must be a positive integer")
        commitments = self.agency.objectives(include_inactive=True)
        return SelfModelSnapshot(
            capabilities=self.ledger.capabilities(),
            internal_state=self.ledger.latest_internal_state(),
            commitments=commitments,
            action_attributions=self.ledger.action_attribution_history(limit=action_limit),
            action_gates=self.ledger.action_gate_history(limit=action_limit),
        )

    def active_commitments(self) -> tuple[Objective, ...]:
        return tuple(
            item for item in self.agency.prioritized_objectives()
            if item.status is ObjectiveStatus.ACTIVE
        )

    def deliberation_guidance(
        self, *, context: str | None = None
    ) -> SelfModelGuidance:
        """Translate recorded computational signals into explicit review directives.

        These are inspectable prompts for a caller, not automatic actions or
        claims about subjective emotional experience.
        """
        state = self.ledger.latest_internal_state(context=context)
        if state is None:
            return SelfModelGuidance(
                context, ("REQUEST_INTERNAL_STATE_ASSESSMENT",),
                ("No internal-state snapshot is available for this context.",), (),
            )
        values = dict(state.signals)
        directives: list[str] = []
        reasons: list[str] = []
        if values.get(InternalSignal.UNCERTAINTY, 0.0) >= 0.7:
            directives.append("REQUEST_ADDITIONAL_INFORMATION")
            reasons.append("Recorded uncertainty is high.")
        if values.get(InternalSignal.CONFIDENCE, 1.0) <= 0.3:
            directives.append("QUALIFY_CONCLUSIONS")
            reasons.append("Recorded confidence is low.")
        if values.get(InternalSignal.CURIOSITY, 0.0) >= 0.7:
            directives.append("PROPOSE_INFORMATION_ACQUISITION")
            reasons.append("Recorded curiosity signal is high; acquisition still requires authorization.")
        if values.get(InternalSignal.GOAL_CONFLICT, 0.0) >= 0.7:
            directives.append("REVIEW_OBJECTIVE_PRIORITY")
            reasons.append("Recorded objective-conflict signal is high.")
        if values.get(InternalSignal.COGNITIVE_LOAD, 0.0) >= 0.7:
            directives.append("REDUCE_TASK_SCOPE")
            reasons.append("Recorded cognitive-load signal is high.")
        if values.get(InternalSignal.URGENCY, 0.0) >= 0.7:
            directives.append("CHECK_TIME_CONSTRAINTS")
            reasons.append("Recorded urgency signal is high; deadlines must be grounded separately.")
        if values.get(InternalSignal.RISK, 0.0) >= 0.7:
            directives.append("REQUIRE_STRICTER_ACTION_PREFLIGHT")
            reasons.append("Recorded risk signal is high.")
        if not directives:
            directives.append("NO_ADDITIONAL_SELF_MODEL_GATE")
            reasons.append("No configured signal crossed its review threshold.")
        return SelfModelGuidance(
            state.context, tuple(directives), tuple(reasons), state.evidence_refs
        )

    def close(self) -> None:
        """The coordinator does not own either supplied ledger."""
        return None


class SelfModelActionGuard:
    """Combine agency preflight with a persistent self-state safety gate.

    The agency guard always runs first so its evidence and consequence preflight
    is retained. If a current internal-state snapshot signals high uncertainty,
    low confidence, unresolved goal conflict, high cognitive load, or high risk,
    this wrapper abstains and records the self-model gate. Missing state is
    recorded but does not silently override the existing agency policy.
    """

    BLOCKING_DIRECTIVES = frozenset({
        "REQUEST_ADDITIONAL_INFORMATION",
        "QUALIFY_CONCLUSIONS",
        "REVIEW_OBJECTIVE_PRIORITY",
        "REDUCE_TASK_SCOPE",
        "REQUIRE_STRICTER_ACTION_PREFLIGHT",
    })

    def __init__(self, agency_guard, coordinator: SelfModelCoordinator) -> None:
        if not callable(agency_guard):
            raise TypeError("agency_guard must be callable")
        if not isinstance(coordinator, SelfModelCoordinator):
            raise TypeError("coordinator must be a SelfModelCoordinator")
        self.agency_guard = agency_guard
        self.coordinator = coordinator
        self.last_guidance: SelfModelGuidance | None = None
        self.last_gate: SelfModelActionGate | None = None

    @property
    def last_preflight(self):
        return getattr(self.agency_guard, "last_preflight", None)

    def __call__(self, action_id: str, state: Mapping[str, str]) -> bool:
        action_id = _text(action_id, "action ID")
        if not isinstance(state, Mapping):
            raise TypeError("state must be a mapping")
        self.last_guidance = None
        self.last_gate = None
        agency_allowed = bool(self.agency_guard(action_id, dict(state)))
        raw_context = state.get("context")
        context = raw_context.strip() if isinstance(raw_context, str) and raw_context.strip() else None
        snapshot = (
            self.coordinator.ledger.latest_internal_state(context=context)
            if context is not None else None
        )
        self.last_guidance = (
            self.coordinator.deliberation_guidance(context=context)
            if snapshot is not None else SelfModelGuidance(
                context,
                ("REQUEST_INTERNAL_STATE_ASSESSMENT",),
                ("No context-specific internal-state snapshot was supplied for this action.",),
                (),
            )
        )
        blockers = (
            tuple(
                directive for directive in self.last_guidance.directives
                if directive in self.BLOCKING_DIRECTIVES
            )
            if snapshot is not None else ()
        )
        allowed = agency_allowed and not blockers
        self.last_gate = self.coordinator.ledger.record_action_gate(
            action_id,
            context=context,
            state_available=snapshot is not None,
            allowed=allowed,
            directives=self.last_guidance.directives,
            blockers=blockers,
            evidence_refs=self.last_guidance.evidence_refs,
        )
        return allowed
