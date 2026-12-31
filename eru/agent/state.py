"""Persistent agent state and bounded short-term situation memory.

This module stores goals, affect-like control signals, reflections, and durable
waypoints separately from transient environment observations. It has no
environment adapter and cannot execute actions.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import Enum
import json
import math
import re
import sqlite3
from pathlib import Path
from typing import Any, Mapping

from eru.agent.agency import (
    AffectSignal,
    AffectState,
    GoalOrigin,
    GoalRecord,
    GoalStatus,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AgencyEventType(str, Enum):
    GOAL_PROPOSED = "GOAL_PROPOSED"
    GOAL_REVIEWED = "GOAL_REVIEWED"
    AFFECT_SIGNAL_RECORDED = "AFFECT_SIGNAL_RECORDED"
    REFLECTION_RECORDED = "REFLECTION_RECORDED"
    WAYPOINT_RECORDED = "WAYPOINT_RECORDED"


@dataclass(frozen=True)
class AgencyEvent:
    event_id: int
    event_type: AgencyEventType
    subject_id: str
    payload_json: str
    occurred_at: str


@dataclass(frozen=True)
class ReflectionRecord:
    reflection_id: str
    source_event_id: str
    goal_id: str | None
    prediction: str
    observed_outcome: str
    discrepancy: str
    challenged_assumption: str
    proposed_adjustment: str
    created_at: str = ""


@dataclass(frozen=True)
class WaypointRecord:
    """A durable place identity; coordinates never imply safety or reachability."""

    waypoint_id: str
    label: str
    environment: str
    world_id: str
    x: float | None
    y: float | None
    z: float | None
    purpose: str
    source_event_id: str
    epistemic_status: str
    related_goal_ids: tuple[str, ...] = ()
    notes: str = ""
    created_at: str = ""

    def __post_init__(self) -> None:
        for name in (
            "waypoint_id", "label", "environment", "world_id", "purpose",
            "source_event_id", "epistemic_status",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty text")
        coords = (self.x, self.y, self.z)
        if any(value is None for value in coords) and not all(value is None for value in coords):
            raise ValueError("waypoint coordinates must be all present or all absent")
        for value in coords:
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, (int, float))
            ):
                raise TypeError("waypoint coordinates must be numeric or None")
            if value is not None and not math.isfinite(float(value)):
                raise ValueError("waypoint coordinates must be finite")
        if not isinstance(self.related_goal_ids, (tuple, list)):
            raise TypeError("related_goal_ids must be a tuple or list")
        related = tuple(self.related_goal_ids)
        if any(not isinstance(item, str) or not item.strip() for item in related):
            raise ValueError("related goal IDs must be non-empty strings")
        object.__setattr__(self, "related_goal_ids", related)
        if not isinstance(self.notes, str):
            raise TypeError("notes must be text")
        if not isinstance(self.created_at, str):
            raise TypeError("created_at must be text")


@dataclass(frozen=True)
class SituationObservation:
    """One immutable, sequence-numbered environment observation."""

    sequence: int
    environment: str
    observed_at: float
    payload_json: str

    @classmethod
    def create(
        cls, sequence: int, environment: str, observed_at: float,
        payload: Mapping[str, Any],
    ) -> "SituationObservation":
        if not isinstance(payload, Mapping):
            raise TypeError("payload must be a mapping")
        return cls(sequence, environment, observed_at, json.dumps(
            dict(payload), sort_keys=True, separators=(",", ":"), allow_nan=False
        ))

    def __post_init__(self) -> None:
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 0:
            raise ValueError("sequence must be a non-negative integer")
        if not isinstance(self.environment, str) or not self.environment.strip():
            raise ValueError("environment must be non-empty text")
        if isinstance(self.observed_at, bool) or not isinstance(self.observed_at, (int, float)):
            raise TypeError("observed_at must be numeric")
        if not math.isfinite(float(self.observed_at)) or self.observed_at < 0:
            raise ValueError("observed_at must be finite and non-negative")
        try:
            decoded = json.loads(self.payload_json)
        except (TypeError, json.JSONDecodeError) as error:
            raise ValueError("payload_json must contain valid JSON") from error
        if not isinstance(decoded, dict):
            raise ValueError("observation payload must be a JSON object")

    @property
    def payload(self) -> dict[str, Any]:
        return json.loads(self.payload_json)

    @property
    def available_fields(self) -> tuple[str, ...]:
        return tuple(sorted(self.payload))


class SituationBuffer:
    """Bounded short-term observation history with explicit freshness checks."""

    def __init__(self, *, capacity: int = 64, max_age_seconds: float = 5.0) -> None:
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
            raise ValueError("capacity must be a positive integer")
        if isinstance(max_age_seconds, bool) or not isinstance(max_age_seconds, (int, float)):
            raise TypeError("max_age_seconds must be numeric")
        if not math.isfinite(float(max_age_seconds)) or max_age_seconds <= 0:
            raise ValueError("max_age_seconds must be finite and positive")
        self.capacity = capacity
        self.max_age_seconds = float(max_age_seconds)
        self._observations: deque[SituationObservation] = deque(maxlen=capacity)

    def add(self, observation: SituationObservation) -> None:
        if not isinstance(observation, SituationObservation):
            raise TypeError("observation must be a SituationObservation")
        if self._observations:
            prior = self._observations[-1]
            if observation.sequence <= prior.sequence:
                raise ValueError("observation sequence must strictly increase")
            if observation.observed_at < prior.observed_at:
                raise ValueError("observation timestamps must not move backwards")
            if observation.environment != prior.environment:
                # Environment changes are valid, but old-environment context is discarded.
                self._observations.clear()
        self._observations.append(observation)

    def latest(self, *, now: float) -> SituationObservation | None:
        if isinstance(now, bool) or not isinstance(now, (int, float)):
            raise TypeError("now must be numeric")
        if not math.isfinite(float(now)):
            raise ValueError("now must be finite")
        if not self._observations:
            return None
        latest = self._observations[-1]
        age = float(now) - latest.observed_at
        if age < 0 or age > self.max_age_seconds:
            return None
        return latest

    def history(self, *, now: float) -> tuple[SituationObservation, ...]:
        latest = self.latest(now=now)
        if latest is None:
            return ()
        return tuple(
            item for item in self._observations
            if item.environment == latest.environment
            and 0 <= float(now) - item.observed_at <= self.max_age_seconds
        )

    def clear(self) -> None:
        self._observations.clear()

    def __len__(self) -> int:
        return len(self._observations)


class AgencyStateStore:
    """SQLite-backed, auditable state for goals, affect, reflections and waypoints."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self._db = sqlite3.connect(self.path)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS agency_goals (
                goal_id TEXT PRIMARY KEY,
                cbit TEXT NOT NULL,
                origin TEXT NOT NULL,
                status TEXT NOT NULL,
                priority REAL NOT NULL,
                source_event_id TEXT,
                review_event_id TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS agency_affect_signals (
                signal_id INTEGER PRIMARY KEY AUTOINCREMENT,
                dimension TEXT NOT NULL,
                delta REAL NOT NULL,
                source_event_id TEXT NOT NULL,
                rationale TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS agency_reflections (
                reflection_id TEXT PRIMARY KEY,
                source_event_id TEXT NOT NULL,
                goal_id TEXT,
                prediction TEXT NOT NULL,
                observed_outcome TEXT NOT NULL,
                discrepancy TEXT NOT NULL,
                challenged_assumption TEXT NOT NULL,
                proposed_adjustment TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(goal_id) REFERENCES agency_goals(goal_id)
            );
            CREATE TABLE IF NOT EXISTS agency_waypoints (
                waypoint_id TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                environment TEXT NOT NULL,
                world_id TEXT NOT NULL,
                x REAL, y REAL, z REAL,
                purpose TEXT NOT NULL,
                source_event_id TEXT NOT NULL,
                epistemic_status TEXT NOT NULL,
                related_goal_ids_json TEXT NOT NULL,
                notes TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS agency_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                subject_id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            );
            """
        )
        self._db.commit()

    def _event(self, event_type: AgencyEventType, subject_id: str, payload: Mapping[str, Any]) -> None:
        self._db.execute(
            "INSERT INTO agency_events(event_type, subject_id, payload_json, occurred_at) VALUES (?, ?, ?, ?)",
            (event_type.value, subject_id, json.dumps(dict(payload), sort_keys=True), _now()),
        )

    def events(self, *, after_event_id: int = 0, limit: int = 1000) -> tuple[AgencyEvent, ...]:
        if isinstance(after_event_id, bool) or not isinstance(after_event_id, int) or after_event_id < 0:
            raise ValueError("after_event_id must be a non-negative integer")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        rows = self._db.execute(
            "SELECT * FROM agency_events WHERE event_id>? ORDER BY event_id LIMIT ?",
            (after_event_id, limit),
        ).fetchall()
        return tuple(AgencyEvent(
            int(row["event_id"]), AgencyEventType(row["event_type"]),
            row["subject_id"], row["payload_json"], row["occurred_at"],
        ) for row in rows)

    def propose_goal(self, goal: GoalRecord) -> GoalRecord:
        if not isinstance(goal, GoalRecord):
            raise TypeError("goal must be a GoalRecord")
        if goal.status is not GoalStatus.PROPOSED:
            raise ValueError("new goals must begin as PROPOSED")
        from eru.runtime.cbit_conversation import parse_cbit_tuple

        parsed_goal = parse_cbit_tuple(goal.cbit)
        if any((
            parsed_goal.extra_role is not None, parsed_goal.extra_value is not None,
            parsed_goal.extra_proposition is not None, parsed_goal.modifier is not None,
            parsed_goal.data is not None, parsed_goal.frequency is not None,
            parsed_goal.prevalence is not None, parsed_goal.context is not None,
        )):
            raise ValueError("goal CBit must be one simple triple")
        timestamp = _now()
        payload = {
            "goal_id": goal.goal_id, "cbit": goal.cbit, "origin": goal.origin.value,
            "priority": goal.priority, "source_event_id": goal.source_event_id,
        }
        with self._db:
            self._db.execute(
                """INSERT INTO agency_goals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (goal.goal_id, goal.cbit, goal.origin.value, goal.status.value,
                 float(goal.priority), goal.source_event_id, goal.review_event_id,
                 timestamp, timestamp),
            )
            self._event(AgencyEventType.GOAL_PROPOSED, goal.goal_id, payload)
        return goal

    def get_goal(self, goal_id: str) -> GoalRecord:
        row = self._db.execute(
            "SELECT * FROM agency_goals WHERE goal_id=?", (goal_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"unknown goal: {goal_id}")
        from eru.agent.agency import GoalOrigin
        return GoalRecord(
            row["goal_id"], row["cbit"], GoalOrigin(row["origin"]),
            GoalStatus(row["status"]), float(row["priority"]),
            row["source_event_id"], row["review_event_id"],
        )

    def goals(self, *, status: GoalStatus | None = None, limit: int = 100) -> tuple[GoalRecord, ...]:
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("limit must be a positive integer")
        if status is not None and not isinstance(status, GoalStatus):
            raise TypeError("status must be a GoalStatus or None")
        if status is None:
            rows = self._db.execute(
                "SELECT * FROM agency_goals ORDER BY created_at, goal_id LIMIT ?", (limit,)
            ).fetchall()
        else:
            rows = self._db.execute(
                "SELECT * FROM agency_goals WHERE status=? ORDER BY created_at, goal_id LIMIT ?",
                (status.value, limit),
            ).fetchall()
        return tuple(self.get_goal(row["goal_id"]) for row in rows)

    def review_goal(self, goal_id: str, status: GoalStatus, *, review_event_id: str) -> GoalRecord:
        if not isinstance(status, GoalStatus):
            raise TypeError("status must be a GoalStatus")
        if (
            not isinstance(review_event_id, str)
            or re.fullmatch(r"[A-Z][A-Z0-9_]*", review_event_id) is None
        ):
            raise ValueError("review_event_id must be a valid event identifier")
        current = self.get_goal(goal_id)
        allowed = {
            GoalStatus.PROPOSED: {GoalStatus.ACTIVE, GoalStatus.REJECTED},
            GoalStatus.ACTIVE: {GoalStatus.PAUSED, GoalStatus.COMPLETED, GoalStatus.RETIRED},
            GoalStatus.PAUSED: {GoalStatus.ACTIVE, GoalStatus.RETIRED},
        }
        if status not in allowed.get(current.status, set()):
            raise ValueError(f"invalid goal transition: {current.status.value} -> {status.value}")
        updated = replace(current, status=status, review_event_id=review_event_id)
        timestamp = _now()
        with self._db:
            self._db.execute(
                "UPDATE agency_goals SET status=?, review_event_id=?, updated_at=? WHERE goal_id=?",
                (status.value, review_event_id, timestamp, goal_id),
            )
            self._event(AgencyEventType.GOAL_REVIEWED, goal_id, {
                "from": current.status.value, "to": status.value,
                "review_event_id": review_event_id,
            })
        return updated

    def record_affect_signal(self, signal: AffectSignal) -> AffectState:
        if not isinstance(signal, AffectSignal):
            raise TypeError("signal must be an AffectSignal")
        with self._db:
            self._db.execute(
                """INSERT INTO agency_affect_signals
                   (dimension, delta, source_event_id, rationale, occurred_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (signal.dimension.value, float(signal.delta), signal.source_event_id,
                 signal.rationale, _now()),
            )
            self._event(AgencyEventType.AFFECT_SIGNAL_RECORDED, signal.source_event_id, {
                "dimension": signal.dimension.value, "delta": float(signal.delta),
                "rationale": signal.rationale,
            })
        return self.affect_state()

    def affect_state(self) -> AffectState:
        from eru.agent.agency import AffectDimension
        state = AffectState()
        rows = self._db.execute(
            "SELECT * FROM agency_affect_signals ORDER BY signal_id"
        ).fetchall()
        for row in rows:
            state = state.apply(AffectSignal(
                AffectDimension(row["dimension"]), float(row["delta"]),
                row["source_event_id"], row["rationale"],
            ))
        return state

    def record_reflection(self, reflection: ReflectionRecord) -> ReflectionRecord:
        if not isinstance(reflection, ReflectionRecord):
            raise TypeError("reflection must be a ReflectionRecord")
        for name in (
            "reflection_id", "source_event_id", "prediction", "observed_outcome",
            "discrepancy", "challenged_assumption", "proposed_adjustment",
        ):
            value = getattr(reflection, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")
        if reflection.goal_id is not None:
            self.get_goal(reflection.goal_id)
        if not isinstance(reflection.created_at, str):
            raise TypeError("reflection created_at must be text")
        timestamp = reflection.created_at or _now()
        stored = replace(reflection, created_at=timestamp)
        payload = {
            "source_event_id": stored.source_event_id, "goal_id": stored.goal_id,
            "prediction": stored.prediction, "observed_outcome": stored.observed_outcome,
            "discrepancy": stored.discrepancy,
            "challenged_assumption": stored.challenged_assumption,
            "proposed_adjustment": stored.proposed_adjustment,
        }
        with self._db:
            self._db.execute(
                "INSERT INTO agency_reflections VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (stored.reflection_id, stored.source_event_id, stored.goal_id,
                 stored.prediction, stored.observed_outcome, stored.discrepancy,
                 stored.challenged_assumption, stored.proposed_adjustment, timestamp),
            )
            self._event(AgencyEventType.REFLECTION_RECORDED, stored.reflection_id, payload)
        return stored

    def reflections(self, *, goal_id: str | None = None, limit: int = 100) -> tuple[ReflectionRecord, ...]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        if goal_id is None:
            rows = self._db.execute(
                "SELECT * FROM agency_reflections ORDER BY created_at, reflection_id LIMIT ?",
                (limit,),
            ).fetchall()
        else:
            rows = self._db.execute(
                "SELECT * FROM agency_reflections WHERE goal_id=? ORDER BY created_at, reflection_id LIMIT ?",
                (goal_id, limit),
            ).fetchall()
        return tuple(ReflectionRecord(
            row["reflection_id"], row["source_event_id"], row["goal_id"],
            row["prediction"], row["observed_outcome"], row["discrepancy"],
            row["challenged_assumption"], row["proposed_adjustment"], row["created_at"],
        ) for row in rows)

    def add_waypoint(self, waypoint: WaypointRecord) -> WaypointRecord:
        if not isinstance(waypoint, WaypointRecord):
            raise TypeError("waypoint must be a WaypointRecord")
        for goal_id in waypoint.related_goal_ids:
            self.get_goal(goal_id)
        timestamp = waypoint.created_at or _now()
        stored = replace(waypoint, created_at=timestamp)
        payload = {
            "label": stored.label, "environment": stored.environment,
            "world_id": stored.world_id, "x": stored.x, "y": stored.y, "z": stored.z,
            "purpose": stored.purpose, "source_event_id": stored.source_event_id,
            "epistemic_status": stored.epistemic_status,
            "related_goal_ids": stored.related_goal_ids, "notes": stored.notes,
        }
        with self._db:
            self._db.execute(
                "INSERT INTO agency_waypoints VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (stored.waypoint_id, stored.label, stored.environment, stored.world_id,
                 stored.x, stored.y, stored.z, stored.purpose, stored.source_event_id,
                 stored.epistemic_status, json.dumps(stored.related_goal_ids),
                 stored.notes, timestamp),
            )
            self._event(AgencyEventType.WAYPOINT_RECORDED, stored.waypoint_id, payload)
        return stored

    def get_waypoint(self, waypoint_id: str) -> WaypointRecord:
        row = self._db.execute(
            "SELECT * FROM agency_waypoints WHERE waypoint_id=?", (waypoint_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"unknown waypoint: {waypoint_id}")
        return WaypointRecord(
            row["waypoint_id"], row["label"], row["environment"], row["world_id"],
            row["x"], row["y"], row["z"], row["purpose"], row["source_event_id"],
            row["epistemic_status"], tuple(json.loads(row["related_goal_ids_json"])),
            row["notes"], row["created_at"],
        )

    def waypoints(self, *, environment: str | None = None, world_id: str | None = None, limit: int = 100) -> tuple[WaypointRecord, ...]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        clauses: list[str] = []
        values: list[object] = []
        if environment is not None:
            clauses.append("environment=?")
            values.append(environment)
        if world_id is not None:
            clauses.append("world_id=?")
            values.append(world_id)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self._db.execute(
            f"SELECT waypoint_id FROM agency_waypoints{where} ORDER BY created_at, waypoint_id LIMIT ?",
            (*values, limit),
        ).fetchall()
        return tuple(self.get_waypoint(row["waypoint_id"]) for row in rows)

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> "AgencyStateStore":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


@dataclass(frozen=True)
class AgentStateCBitTurn:
    """A strict CBit request and its CBit-only state response."""

    request_cbit: str
    response_cbits: tuple[str, ...]
    status_cbit: str
    result_id: str | None = None


class AgentStateCBitProtocol:
    """CBit-only goal inspection and review over the persistent agency store."""

    def __init__(self, store: AgencyStateStore) -> None:
        if not isinstance(store, AgencyStateStore):
            raise TypeError("store must be an AgencyStateStore")
        self.store = store

    def handle(
        self, request_cbit: str, *, source_event_id: str | None = None
    ) -> AgentStateCBitTurn:
        from eru.runtime.cbit_conversation import parse_cbit_tuple

        value = parse_cbit_tuple(request_cbit)
        if value.context is not None or value.modifier is not None:
            raise ValueError("agent state operations do not accept context or modifier")
        if value.frequency is not None or value.prevalence is not None:
            raise ValueError("agent state operations do not accept frequency or prevalence")
        if value.subject != "USER":
            raise ValueError("agent state operations require USER as subject")
        if value.predicate == "PROPOSE_GOAL":
            if value.data is not None:
                raise ValueError("PROPOSE_GOAL does not accept DATA")
            if value.extra_role != "GOAL" or value.extra_proposition is None:
                raise ValueError("PROPOSE_GOAL requires FOURTH=GOAL:(CBIT)")
            if (
                not isinstance(source_event_id, str)
                or re.fullmatch(r"[A-Z][A-Z0-9_]*", source_event_id) is None
            ):
                raise ValueError("PROPOSE_GOAL requires a valid source communication event ID")
            goal = GoalRecord(
                value.object,
                f"({' '.join(value.extra_proposition)})",
                GoalOrigin.USER_ASSIGNED,
                GoalStatus.PROPOSED,
                source_event_id=source_event_id,
            )
            self.store.propose_goal(goal)
            return AgentStateCBitTurn(
                request_cbit,
                (
                    f"(ERU GOAL_STATUS {goal.goal_id} FOURTH=STATUS:PROPOSED)",
                    f"(ERU HAS_GOAL {goal.goal_id} FOURTH=CONTENT:({ ' '.join(value.extra_proposition) }))",
                ),
                "(ERU DIALOGUE_STATUS GOAL_PROPOSED)",
                goal.goal_id,
            )
        if value.predicate == "REVIEW_GOAL":
            if value.data is not None:
                raise ValueError("REVIEW_GOAL does not accept DATA")
            if value.extra_role != "STATUS" or value.extra_value is None:
                raise ValueError("REVIEW_GOAL requires FOURTH=STATUS:STATUS_LABEL")
            if (
                not isinstance(source_event_id, str)
                or re.fullmatch(r"[A-Z][A-Z0-9_]*", source_event_id) is None
            ):
                raise ValueError("REVIEW_GOAL requires a valid source communication event ID")
            try:
                status = GoalStatus(value.extra_value)
            except ValueError as error:
                raise ValueError("unsupported goal review status") from error
            goal = self.store.review_goal(
                value.object, status, review_event_id=source_event_id,
            )
            return AgentStateCBitTurn(
                request_cbit,
                (f"(ERU GOAL_STATUS {goal.goal_id} FOURTH=STATUS:{goal.status.value})",),
                "(ERU DIALOGUE_STATUS GOAL_REVIEWED)",
                goal.goal_id,
            )
        if value.predicate == "INSPECT_GOAL":
            if value.data is not None:
                raise ValueError("INSPECT_GOAL does not accept DATA")
            if any((value.extra_role is not None, value.extra_value is not None, value.extra_proposition is not None)):
                raise ValueError("INSPECT_GOAL does not accept a fourth component")
            goal = self.store.get_goal(value.object)
            response = [
                f"(ERU GOAL_STATUS {goal.goal_id} FOURTH=STATUS:{goal.status.value})",
                f"(ERU HAS_GOAL {goal.goal_id} FOURTH=CONTENT:({goal.cbit[1:-1]}))",
                f"(ERU GOAL_ORIGIN {goal.goal_id} FOURTH=ORIGIN:{goal.origin.value})",
            ]
            if goal.source_event_id is not None:
                response.append(
                    f"(ERU GOAL_SOURCE {goal.goal_id} FOURTH=SOURCE_EVENT:{goal.source_event_id})"
                )
            if goal.review_event_id is not None:
                response.append(
                    f"(ERU GOAL_REVIEW {goal.goal_id} FOURTH=REVIEW_EVENT:{goal.review_event_id})"
                )
            return AgentStateCBitTurn(
                request_cbit, tuple(response),
                "(ERU DIALOGUE_STATUS GOAL_INSPECTED)", goal.goal_id,
            )
        if value.predicate == "INSPECT_GOALS":
            if value.data is not None:
                raise ValueError("INSPECT_GOALS does not accept DATA")
            if value.object != "ALL" or any((
                value.extra_role is not None, value.extra_value is not None,
                value.extra_proposition is not None,
            )):
                raise ValueError("INSPECT_GOALS requires ALL and no fourth component")
            goals = self.store.goals()
            response = tuple(
                f"(ERU GOAL_STATUS {goal.goal_id} FOURTH=STATUS:{goal.status.value})"
                for goal in goals
            )
            return AgentStateCBitTurn(
                request_cbit, response,
                "(ERU DIALOGUE_STATUS GOALS_INSPECTED)",
            )

        if value.predicate == "INSPECT_AFFECT":
            if value.object != "ALL" or any((
                value.extra_role is not None, value.extra_value is not None,
                value.extra_proposition is not None, value.data is not None,
            )):
                raise ValueError("INSPECT_AFFECT requires ALL and no optional components")
            state = self.store.affect_state()
            response = tuple(
                f"(ERU AFFECT_LEVEL {dimension} DATA=NUMBER:{format(getattr(state, dimension.casefold()), '.8g')})"
                for dimension in (
                    "CURIOSITY", "CAUTION", "FRUSTRATION",
                    "PROGRESS_SATISFACTION", "SIGNIFICANCE",
                )
            )
            return AgentStateCBitTurn(
                request_cbit, response,
                "(ERU DIALOGUE_STATUS AFFECT_INSPECTED)",
            )
        if value.predicate == "RECORD_WAYPOINT":
            if (
                value.extra_role != "WAYPOINT"
                or value.extra_proposition is None
                or value.data is None
                or value.data.kind != "JSON"
            ):
                raise ValueError("RECORD_WAYPOINT requires FOURTH=WAYPOINT:(ID LOCATED_IN WORLD) and DATA=JSON")
            if (
                value.extra_proposition[0] != value.object
                or value.extra_proposition[1] != "LOCATED_IN"
                or value.extra_proposition[2] != "WORLD"
            ):
                raise ValueError("waypoint proposition must be (WAYPOINT_ID LOCATED_IN WORLD)")
            if (
                not isinstance(source_event_id, str)
                or re.fullmatch(r"[A-Z][A-Z0-9_]*", source_event_id) is None
            ):
                raise ValueError("RECORD_WAYPOINT requires a valid source communication event ID")
            payload = json.loads(value.data.value)
            if not isinstance(payload, dict):
                raise ValueError("waypoint DATA must be a JSON object")
            required = {"label", "environment", "world_id", "purpose", "epistemic_status"}
            if not required.issubset(payload):
                raise ValueError("waypoint DATA is missing required fields")
            allowed = required | {"x", "y", "z", "related_goal_ids", "notes"}
            if set(payload) - allowed:
                raise ValueError("waypoint DATA contains unsupported fields")
            if "related_goal_ids" in payload and not isinstance(payload["related_goal_ids"], list):
                raise ValueError("related_goal_ids must be a JSON array")
            if "notes" in payload and not isinstance(payload["notes"], str):
                raise ValueError("waypoint notes must be text")
            waypoint = WaypointRecord(
                value.object, payload["label"], payload["environment"],
                payload["world_id"], payload.get("x"), payload.get("y"), payload.get("z"),
                payload["purpose"], source_event_id, payload["epistemic_status"],
                tuple(payload.get("related_goal_ids", ())), payload.get("notes", ""),
            )
            self.store.add_waypoint(waypoint)
            return AgentStateCBitTurn(
                request_cbit,
                (self._waypoint_cbit(waypoint),),
                "(ERU DIALOGUE_STATUS WAYPOINT_RECORDED)",
                waypoint.waypoint_id,
            )
        if value.predicate == "INSPECT_WAYPOINT":
            if value.extra_role is not None or value.extra_value is not None or value.extra_proposition is not None or value.data is not None:
                raise ValueError("INSPECT_WAYPOINT accepts only a waypoint ID")
            waypoint = self.store.get_waypoint(value.object)
            return AgentStateCBitTurn(
                request_cbit, (self._waypoint_cbit(waypoint),),
                "(ERU DIALOGUE_STATUS WAYPOINT_INSPECTED)", waypoint.waypoint_id,
            )
        if value.predicate == "INSPECT_WAYPOINTS":
            if value.object != "ALL" or any((
                value.extra_role is not None, value.extra_value is not None,
                value.extra_proposition is not None, value.data is not None,
            )):
                raise ValueError("INSPECT_WAYPOINTS requires ALL and no optional components")
            response = tuple(
                self._waypoint_cbit(waypoint)
                for waypoint in self.store.waypoints()
            )
            return AgentStateCBitTurn(
                request_cbit, response,
                "(ERU DIALOGUE_STATUS WAYPOINTS_INSPECTED)",
            )

        raise ValueError("unsupported agent state CBit operation")

    @staticmethod
    def _waypoint_cbit(waypoint: WaypointRecord) -> str:
        payload = {
            "label": waypoint.label,
            "environment": waypoint.environment,
            "world_id": waypoint.world_id,
            "x": waypoint.x, "y": waypoint.y, "z": waypoint.z,
            "purpose": waypoint.purpose,
            "source_event_id": waypoint.source_event_id,
            "epistemic_status": waypoint.epistemic_status,
            "related_goal_ids": waypoint.related_goal_ids,
            "notes": waypoint.notes,
        }
        encoded = json.dumps(json.dumps(payload, sort_keys=True, separators=(",", ":")))
        return f"(ERU WAYPOINT_DETAILS {waypoint.waypoint_id} DATA=JSON:{encoded})"
