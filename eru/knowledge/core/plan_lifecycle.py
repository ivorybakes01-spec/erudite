"""Persistent, adjudicated plan lifecycle over the existing symbolic planner.

Plans are proposals until explicitly activated. This ledger tracks progress and
outcomes; it never executes actions or turns predicted effects into facts.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import json
import math
import sqlite3
from pathlib import Path
from typing import Mapping
from uuid import uuid4

from eru.knowledge.core.agency import ObjectiveStatus
from eru.knowledge.core.agency_coordinator import AgencyCoordinator
from eru.knowledge.core.planning import PlanOption, PlanResult, PlannedStep


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be non-empty text")
    return value.strip()


def _refs(values, name: str, *, required: bool) -> tuple[str, ...]:
    result = tuple(values)
    if required and not result:
        raise ValueError(f"{name} must contain at least one reference")
    if any(not isinstance(item, str) or not item.strip() for item in result):
        raise ValueError(f"{name} must contain only non-empty strings")
    if len(result) != len(set(result)):
        raise ValueError(f"{name} must not contain duplicates")
    return tuple(item.strip() for item in result)


def _quantities(values: Mapping[str, float] | None, name: str) -> tuple[tuple[str, float], ...]:
    if values is None:
        return ()
    if not isinstance(values, Mapping):
        raise TypeError(f"{name} must be a mapping")
    normalized = []
    for key, value in values.items():
        label = _text(key, f"{name} key")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"{name} values must be numeric")
        number = float(value)
        if not math.isfinite(number) or number < 0:
            raise ValueError(f"{name} values must be finite and non-negative")
        normalized.append((label, number))
    return tuple(sorted(normalized))


class PlanStatus(str, Enum):
    PROPOSED = "PROPOSED"
    ACTIVE = "ACTIVE"
    BLOCKED = "BLOCKED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SUPERSEDED = "SUPERSEDED"
    ABANDONED = "ABANDONED"


class PlanStepStatus(str, Enum):
    PENDING = "PENDING"
    READY = "READY"
    IN_PROGRESS = "IN_PROGRESS"
    BLOCKED = "BLOCKED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class PlanRecord:
    plan_id: str
    objective_id: str
    version: int
    description: str
    context: str | None
    status: PlanStatus
    source: str
    total_cost: float
    resource_budget: tuple[tuple[str, float], ...]
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class PlanStepRecord:
    step_id: str
    plan_id: str
    ordinal: int
    action: str
    bindings: tuple[tuple[str, str], ...]
    effects: tuple[str, ...]
    deleted_effects: tuple[str, ...]
    cost: float
    risk: float | None
    resource_requirements: tuple[tuple[str, float], ...]
    status: PlanStepStatus
    expected_outcome: str
    observed_outcome: str | None
    evidence_refs: tuple[str, ...]
    start_evidence_refs: tuple[str, ...]
    blocker: str | None
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class PlanEvent:
    event_id: int
    plan_id: str
    step_id: str | None
    event_type: str
    actor: str
    reason: str
    payload: dict[str, object]
    occurred_at: str


@dataclass(frozen=True)
class PlanAlternativeRecord:
    ordinal: int
    total_cost: float
    steps: tuple[PlannedStep, ...]


@dataclass(frozen=True)
class PlanProgress:
    plan: PlanRecord
    steps: tuple[PlanStepRecord, ...]
    completed_steps: int
    total_steps: int
    completion_ratio: float
    blockers: tuple[str, ...]
    learning_outcome_recorded: bool = False
    learning_error: str | None = None


@dataclass(frozen=True)
class PlanActivation:
    progress: PlanProgress
    activated: bool
    blockers: tuple[str, ...]


class PlanLifecycleLedger:
    """Append-only plan event history with materialized current plan/step state."""

    def __init__(self, database_path: str | Path) -> None:
        self.path = str(database_path)
        self._connection = sqlite3.connect(self.path, timeout=30.0)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA busy_timeout=30000")
        self._connection.execute("PRAGMA foreign_keys=ON")
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS lifecycle_plans (
                plan_id TEXT PRIMARY KEY,
                objective_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                description TEXT NOT NULL,
                context TEXT,
                status TEXT NOT NULL,
                source TEXT NOT NULL,
                total_cost REAL NOT NULL,
                resource_budget_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(objective_id, version)
            );
            CREATE INDEX IF NOT EXISTS lifecycle_plans_by_objective
                ON lifecycle_plans(objective_id, version);
            CREATE TABLE IF NOT EXISTS lifecycle_plan_steps (
                step_id TEXT PRIMARY KEY,
                plan_id TEXT NOT NULL REFERENCES lifecycle_plans(plan_id),
                ordinal INTEGER NOT NULL,
                action TEXT NOT NULL,
                bindings_json TEXT NOT NULL,
                effects_json TEXT NOT NULL,
                deleted_effects_json TEXT NOT NULL,
                cost REAL NOT NULL,
                risk REAL,
                resource_requirements_json TEXT NOT NULL,
                status TEXT NOT NULL,
                expected_outcome TEXT NOT NULL,
                observed_outcome TEXT,
                evidence_refs_json TEXT NOT NULL,
                start_evidence_refs_json TEXT NOT NULL DEFAULT '[]',
                blocker TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(plan_id, ordinal)
            );
            CREATE INDEX IF NOT EXISTS lifecycle_steps_by_plan
                ON lifecycle_plan_steps(plan_id, ordinal);
            CREATE TABLE IF NOT EXISTS lifecycle_plan_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                plan_id TEXT NOT NULL REFERENCES lifecycle_plans(plan_id),
                step_id TEXT,
                event_type TEXT NOT NULL,
                actor TEXT NOT NULL,
                reason TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS lifecycle_events_by_plan
                ON lifecycle_plan_events(plan_id, event_id);
            """
        )
        columns = {
            row["name"]
            for row in self._connection.execute(
                "PRAGMA table_info(lifecycle_plan_steps)"
            ).fetchall()
        }
        if "start_evidence_refs_json" not in columns:
            self._connection.execute(
                "ALTER TABLE lifecycle_plan_steps ADD COLUMN "
                "start_evidence_refs_json TEXT NOT NULL DEFAULT '[]'"
            )
        self._connection.commit()
        self._closed = False

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("plan lifecycle ledger is closed")

    def create_plan(
        self,
        objective_id: str,
        result: PlanResult,
        *,
        description: str,
        source: str,
        risk_estimates: Mapping[str, float] | None = None,
        resource_budget: Mapping[str, float] | None = None,
        resource_requirements: Mapping[int, Mapping[str, float]] | None = None,
        plan_id: str | None = None,
    ) -> PlanRecord:
        self._ensure_open()
        objective_id = _text(objective_id, "objective ID")
        description = _text(description, "plan description")
        source = _text(source, "plan source")
        if not isinstance(result, PlanResult):
            raise TypeError("result must be a PlanResult")
        if not result.found:
            raise ValueError("cannot create a plan from an unsuccessful planning result")
        _text(result.goal, "plan goal")
        if result.context is not None:
            _text(result.context, "plan context")
        if any(not isinstance(step, PlannedStep) for step in result.steps):
            raise TypeError("planning result contains an invalid step")
        def validate_steps(steps: tuple[PlannedStep, ...]) -> None:
            for step in steps:
                if not isinstance(step, PlannedStep):
                    raise TypeError("planning result contains an invalid step")
                _text(step.action, "planned action")
                if (
                    isinstance(step.cost, bool)
                    or not isinstance(step.cost, (int, float))
                    or not math.isfinite(float(step.cost))
                    or step.cost < 0
                ):
                    raise ValueError("planned step cost must be finite and non-negative")
                if not isinstance(step.bindings, tuple) or any(
                    not isinstance(pair, tuple) or len(pair) != 2
                    or not all(isinstance(value, str) and value.strip() for value in pair)
                    for pair in step.bindings
                ):
                    raise ValueError("planned step bindings must be non-empty text pairs")
                if not isinstance(step.effects, tuple) or not isinstance(step.deleted_effects, tuple):
                    raise TypeError("planned step effects must be tuples")
                if any(
                    not isinstance(item, str) or not item.strip()
                    for item in (*step.effects, *step.deleted_effects)
                ):
                    raise ValueError("planned step effects must be non-empty text")

        validate_steps(result.steps)
        if not isinstance(result.alternatives, tuple):
            raise TypeError("planning result alternatives must be a tuple")
        alternatives_payload = []
        for ordinal, option in enumerate(result.alternatives):
            if not isinstance(option, PlanOption):
                raise TypeError("planning result contains an invalid alternative")
            if (
                isinstance(option.total_cost, bool)
                or not isinstance(option.total_cost, (int, float))
                or not math.isfinite(float(option.total_cost))
                or option.total_cost < 0
            ):
                raise ValueError("alternative total cost must be finite and non-negative")
            validate_steps(option.steps)
            alternatives_payload.append({
                "ordinal": ordinal,
                "total_cost": float(option.total_cost),
                "steps": [
                    {
                        "action": step.action,
                        "bindings": step.bindings,
                        "effects": step.effects,
                        "deleted_effects": step.deleted_effects,
                        "cost": float(step.cost),
                    }
                    for step in option.steps
                ],
            })
        identifier = _text(plan_id, "plan ID") if plan_id is not None else f"PLAN_{uuid4().hex.upper()}"
        if risk_estimates is not None and not isinstance(risk_estimates, Mapping):
            raise TypeError("risk_estimates must be a mapping")
        risks = {} if risk_estimates is None else dict(risk_estimates)
        if any(not isinstance(key, str) or not key.strip() for key in risks):
            raise ValueError("risk estimate action names must be non-empty text")
        used_actions = {step.action for step in result.steps}
        for alternative in result.alternatives:
            used_actions.update(step.action for step in alternative.steps)
        unknown_risks = set(risks) - used_actions
        if unknown_risks:
            raise ValueError("risk estimates contain unknown actions: " + ", ".join(sorted(unknown_risks)))
        normalized_risks: dict[str, float] = {}
        for action, value in risks.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError("risk estimates must be numeric")
            numeric = float(value)
            if not math.isfinite(numeric) or not 0.0 <= numeric <= 1.0:
                raise ValueError("risk estimates must be finite and between 0 and 1")
            normalized_risks[action] = numeric
        budget = _quantities(resource_budget, "resource budget")
        requirements = {} if resource_requirements is None else resource_requirements
        if not isinstance(requirements, Mapping):
            raise TypeError("resource_requirements must be a mapping")
        normalized_requirements: dict[int, tuple[tuple[str, float], ...]] = {}
        for ordinal, values in requirements.items():
            if isinstance(ordinal, bool) or not isinstance(ordinal, int) or not 0 <= ordinal < len(result.steps):
                raise ValueError("resource requirement keys must be valid zero-based step ordinals")
            normalized_requirements[ordinal] = _quantities(values, "resource requirements")
        total_cost = (
            float(result.total_cost)
            if result.total_cost is not None
            else sum(float(step.cost) for step in result.steps)
        )
        if not math.isfinite(total_cost) or total_cost < 0:
            raise ValueError("plan total cost must be finite and non-negative")
        now = _now()
        with self._connection:
            version_row = self._connection.execute(
                "SELECT COALESCE(MAX(version), 0) + 1 AS next_version "
                "FROM lifecycle_plans WHERE objective_id=?", (objective_id,)
            ).fetchone()
            version = int(version_row["next_version"])
            self._connection.execute(
                """INSERT INTO lifecycle_plans
                   (plan_id, objective_id, version, description, context, status,
                    source, total_cost, resource_budget_json, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    identifier, objective_id, version, description, result.context,
                    PlanStatus.PROPOSED.value, source, total_cost,
                    json.dumps(budget), now, now,
                ),
            )
            for ordinal, step in enumerate(result.steps):
                step_id = f"{identifier}_STEP_{ordinal + 1}"
                expected = "; ".join(step.effects)
                self._connection.execute(
                    """INSERT INTO lifecycle_plan_steps
                       (step_id, plan_id, ordinal, action, bindings_json, effects_json,
                        deleted_effects_json, cost, risk, resource_requirements_json,
                        status, expected_outcome, observed_outcome, evidence_refs_json,
                        start_evidence_refs_json, blocker, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, '[]', '[]', NULL, ?, ?)""",
                    (
                        step_id, identifier, ordinal, step.action,
                        json.dumps(step.bindings), json.dumps(step.effects),
                        json.dumps(step.deleted_effects), float(step.cost),
                        normalized_risks.get(step.action),
                        json.dumps(normalized_requirements.get(ordinal, ())),
                        PlanStepStatus.PENDING.value, expected, now, now,
                    ),
                )
            self._append_event(
                identifier, None, "PROPOSED", source,
                "Plan stored as a proposal; no action was executed.",
                {
                    "objective_id": objective_id,
                    "version": version,
                    "steps": len(result.steps),
                    "risk_estimates": normalized_risks,
                    "resource_budget": budget,
                    "resource_requirements": normalized_requirements,
                    "goal": result.goal,
                    "explored_states": result.explored_states,
                    "stop_reason": result.stop_reason,
                    "alternatives": alternatives_payload,
                },
            )
        return self.get_plan(identifier)

    def activate_plan(
        self,
        plan_id: str,
        *,
        adjudicator: str,
        rationale: str,
        evidence_refs=(),
    ) -> PlanActivation:
        self._ensure_open()
        plan_id = _text(plan_id, "plan ID")
        adjudicator = _text(adjudicator, "adjudicator")
        rationale = _text(rationale, "activation rationale")
        refs = _refs(evidence_refs, "activation evidence references", required=True)
        plan = self.get_plan(plan_id)
        if plan.status is not PlanStatus.PROPOSED:
            raise ValueError("only proposed plans can be activated")
        steps = self.steps(plan_id)
        budget = dict(plan.resource_budget)
        blockers: list[str] = []
        for step in steps:
            if step.risk is None:
                blockers.append(f"MISSING_RISK:{step.action}")
            for resource, amount in step.resource_requirements:
                if amount == 0:
                    continue
                if resource not in budget:
                    blockers.append(f"MISSING_RESOURCE_BUDGET:{resource}")
                elif amount > budget[resource]:
                    blockers.append(
                        f"INSUFFICIENT_RESOURCE:{resource}:required={amount}:available={budget[resource]}"
                    )
        now = _now()
        with self._connection:
            if blockers:
                self._append_event(
                    plan_id, None, "ACTIVATION_BLOCKED", adjudicator, rationale,
                    {"blockers": blockers, "evidence_refs": refs},
                )
                return PlanActivation(self.progress(plan_id), False, tuple(blockers))
            if not steps:
                self._connection.execute(
                    "UPDATE lifecycle_plans SET status=?, updated_at=? WHERE plan_id=?",
                    (PlanStatus.COMPLETED.value, now, plan_id),
                )
                self._append_event(
                    plan_id, None, "GOAL_ALREADY_SATISFIED", adjudicator, rationale,
                    {"evidence_refs": refs},
                )
            else:
                self._connection.execute(
                    "UPDATE lifecycle_plans SET status=?, updated_at=? WHERE plan_id=?",
                    (PlanStatus.ACTIVE.value, now, plan_id),
                )
                self._connection.execute(
                    "UPDATE lifecycle_plan_steps SET status=?, updated_at=? "
                    "WHERE plan_id=? AND ordinal=0",
                    (PlanStepStatus.READY.value, now, plan_id),
                )
                self._append_event(
                    plan_id, None, "ACTIVATED", adjudicator, rationale,
                    {"evidence_refs": refs},
                )
        return PlanActivation(self.progress(plan_id), True, ())

    def start_step(
        self, plan_id: str, step_id: str, *, actor: str, rationale: str,
        evidence_refs,
    ) -> PlanStepRecord:
        self._ensure_open()
        plan_id = _text(plan_id, "plan ID")
        step_id = _text(step_id, "step ID")
        actor = _text(actor, "step actor")
        rationale = _text(rationale, "step start rationale")
        refs = _refs(evidence_refs, "step-start evidence references", required=True)
        plan = self.get_plan(plan_id)
        if plan.status is not PlanStatus.ACTIVE:
            raise ValueError("steps can start only on an active plan")
        step = self.get_step(plan_id, step_id)
        if step.status is not PlanStepStatus.READY:
            raise ValueError("step is not ready")
        now = _now()
        with self._connection:
            self._connection.execute(
                "UPDATE lifecycle_plan_steps SET status=?, start_evidence_refs_json=?, updated_at=? WHERE step_id=?",
                (PlanStepStatus.IN_PROGRESS.value, json.dumps(refs), now, step_id),
            )
            self._append_event(
                plan_id, step_id, "STEP_STARTED", actor, rationale,
                {"action": step.action, "precondition_evidence_refs": refs},
            )
        return self.get_step(plan_id, step_id)

    def record_step_outcome(
        self,
        plan_id: str,
        step_id: str,
        *,
        observed_outcome: str,
        success: bool,
        source: str,
        evidence_refs,
    ) -> PlanProgress:
        self._ensure_open()
        plan_id = _text(plan_id, "plan ID")
        step_id = _text(step_id, "step ID")
        observed = _text(observed_outcome, "observed outcome")
        source = _text(source, "outcome source")
        if not isinstance(success, bool):
            raise TypeError("success must be bool")
        refs = _refs(evidence_refs, "outcome evidence references", required=True)
        plan = self.get_plan(plan_id)
        if plan.status is not PlanStatus.ACTIVE:
            raise ValueError("outcomes can be recorded only for an active plan")
        step = self.get_step(plan_id, step_id)
        if step.status is not PlanStepStatus.IN_PROGRESS:
            raise ValueError("step must be in progress before an outcome is recorded")
        new_step_status = PlanStepStatus.COMPLETED if success else PlanStepStatus.FAILED
        now = _now()
        with self._connection:
            self._connection.execute(
                """UPDATE lifecycle_plan_steps
                   SET status=?, observed_outcome=?, evidence_refs_json=?, updated_at=?
                   WHERE step_id=?""",
                (new_step_status.value, observed, json.dumps(refs), now, step_id),
            )
            if not success:
                self._connection.execute(
                    "UPDATE lifecycle_plans SET status=?, updated_at=? WHERE plan_id=?",
                    (PlanStatus.FAILED.value, now, plan_id),
                )
                event_type = "STEP_FAILED"
            else:
                remaining = self._connection.execute(
                    "SELECT step_id, ordinal FROM lifecycle_plan_steps "
                    "WHERE plan_id=? AND status!=? ORDER BY ordinal LIMIT 1",
                    (plan_id, PlanStepStatus.COMPLETED.value),
                ).fetchone()
                if remaining is None:
                    self._connection.execute(
                        "UPDATE lifecycle_plans SET status=?, updated_at=? WHERE plan_id=?",
                        (PlanStatus.COMPLETED.value, now, plan_id),
                    )
                    event_type = "PLAN_COMPLETED"
                else:
                    self._connection.execute(
                        "UPDATE lifecycle_plan_steps SET status=?, updated_at=? "
                        "WHERE step_id=? AND status=?",
                        (PlanStepStatus.READY.value, now, remaining["step_id"],
                         PlanStepStatus.PENDING.value),
                    )
                    event_type = "STEP_COMPLETED"
            self._append_event(
                plan_id, step_id, event_type, source, observed,
                {
                    "success": success,
                    "expected_outcome": step.expected_outcome,
                    "observed_outcome": observed,
                    "evidence_refs": refs,
                },
            )
        return self.progress(plan_id)

    def block_step(
        self,
        plan_id: str,
        step_id: str,
        *,
        actor: str,
        reason: str,
        evidence_refs,
    ) -> PlanProgress:
        self._ensure_open()
        plan_id = _text(plan_id, "plan ID")
        step_id = _text(step_id, "step ID")
        actor = _text(actor, "blocker actor")
        reason = _text(reason, "blocker reason")
        refs = _refs(evidence_refs, "blocker evidence references", required=True)
        plan = self.get_plan(plan_id)
        if plan.status is not PlanStatus.ACTIVE:
            raise ValueError("only active plans can be blocked")
        step = self.get_step(plan_id, step_id)
        if step.status not in {PlanStepStatus.READY, PlanStepStatus.IN_PROGRESS}:
            raise ValueError("step cannot be blocked from its current status")
        now = _now()
        with self._connection:
            self._connection.execute(
                "UPDATE lifecycle_plan_steps SET status=?, blocker=?, evidence_refs_json=?, updated_at=? WHERE step_id=?",
                (PlanStepStatus.BLOCKED.value, reason, json.dumps(refs), now, step_id),
            )
            self._connection.execute(
                "UPDATE lifecycle_plans SET status=?, updated_at=? WHERE plan_id=?",
                (PlanStatus.BLOCKED.value, now, plan_id),
            )
            self._append_event(
                plan_id, step_id, "STEP_BLOCKED", actor, reason,
                {"evidence_refs": refs, "prior_status": step.status.value},
            )
        return self.progress(plan_id)

    def unblock_step(
        self,
        plan_id: str,
        step_id: str,
        *,
        adjudicator: str,
        rationale: str,
        evidence_refs,
    ) -> PlanProgress:
        self._ensure_open()
        plan_id = _text(plan_id, "plan ID")
        step_id = _text(step_id, "step ID")
        adjudicator = _text(adjudicator, "adjudicator")
        rationale = _text(rationale, "unblock rationale")
        refs = _refs(evidence_refs, "unblock evidence references", required=True)
        plan = self.get_plan(plan_id)
        if plan.status is not PlanStatus.BLOCKED:
            raise ValueError("plan is not blocked")
        step = self.get_step(plan_id, step_id)
        if step.status is not PlanStepStatus.BLOCKED:
            raise ValueError("step is not blocked")
        steps = self.steps(plan_id)
        previous = [item for item in steps if item.ordinal < step.ordinal]
        new_status = (
            PlanStepStatus.READY
            if all(item.status is PlanStepStatus.COMPLETED for item in previous)
            else PlanStepStatus.PENDING
        )
        now = _now()
        with self._connection:
            self._connection.execute(
                "UPDATE lifecycle_plan_steps SET status=?, blocker=NULL, evidence_refs_json=?, updated_at=? WHERE step_id=?",
                (new_status.value, json.dumps(refs), now, step_id),
            )
            remaining_blocked = self._connection.execute(
                "SELECT COUNT(*) AS count FROM lifecycle_plan_steps WHERE plan_id=? AND status=?",
                (plan_id, PlanStepStatus.BLOCKED.value),
            ).fetchone()["count"]
            if not remaining_blocked:
                self._connection.execute(
                    "UPDATE lifecycle_plans SET status=?, updated_at=? WHERE plan_id=?",
                    (PlanStatus.ACTIVE.value, now, plan_id),
                )
            self._append_event(
                plan_id, step_id, "STEP_UNBLOCKED", adjudicator, rationale,
                {"evidence_refs": refs, "new_step_status": new_status.value},
            )
        return self.progress(plan_id)

    def replan(
        self,
        plan_id: str,
        result: PlanResult,
        *,
        adjudicator: str,
        rationale: str,
        evidence_refs,
        risk_estimates: Mapping[str, float] | None = None,
        resource_budget: Mapping[str, float] | None = None,
        resource_requirements: Mapping[int, Mapping[str, float]] | None = None,
        source: str = "replanning",
    ) -> PlanRecord:
        self._ensure_open()
        plan_id = _text(plan_id, "plan ID")
        adjudicator = _text(adjudicator, "adjudicator")
        rationale = _text(rationale, "replan rationale")
        refs = _refs(evidence_refs, "replan evidence references", required=True)
        old = self.get_plan(plan_id)
        if old.status not in {PlanStatus.ACTIVE, PlanStatus.BLOCKED, PlanStatus.FAILED}:
            raise ValueError("only active, blocked, or failed plans can be replanned")
        if any(step.status is PlanStepStatus.IN_PROGRESS for step in self.steps(plan_id)):
            raise ValueError("cannot replan while a step is in progress")
        new_plan = self.create_plan(
            old.objective_id, result, description=old.description,
            source=f"{_text(source, 'replan source')}:{plan_id}",
            risk_estimates=risk_estimates, resource_budget=resource_budget,
            resource_requirements=resource_requirements,
        )
        now = _now()
        with self._connection:
            self._connection.execute(
                "UPDATE lifecycle_plans SET status=?, updated_at=? WHERE plan_id=?",
                (PlanStatus.SUPERSEDED.value, now, plan_id),
            )
            self._append_event(
                plan_id, None, "SUPERSEDED", adjudicator, rationale,
                {"replacement_plan_id": new_plan.plan_id, "evidence_refs": refs},
            )
            self._append_event(
                new_plan.plan_id, None, "REPLANNED_FROM", adjudicator, rationale,
                {"prior_plan_id": plan_id, "evidence_refs": refs},
            )
        return new_plan

    def abandon(self, plan_id: str, *, actor: str, reason: str) -> PlanRecord:
        self._ensure_open()
        plan_id = _text(plan_id, "plan ID")
        actor = _text(actor, "actor")
        reason = _text(reason, "abandonment reason")
        plan = self.get_plan(plan_id)
        if plan.status in {PlanStatus.COMPLETED, PlanStatus.SUPERSEDED, PlanStatus.ABANDONED}:
            raise ValueError("plan cannot be abandoned from its current status")
        if any(step.status is PlanStepStatus.IN_PROGRESS for step in self.steps(plan_id)):
            raise ValueError("cannot abandon a plan while a step is in progress")
        now = _now()
        with self._connection:
            self._connection.execute(
                "UPDATE lifecycle_plans SET status=?, updated_at=? WHERE plan_id=?",
                (PlanStatus.ABANDONED.value, now, plan_id),
            )
            self._append_event(plan_id, None, "ABANDONED", actor, reason, {})
        return self.get_plan(plan_id)

    def progress(self, plan_id: str) -> PlanProgress:
        plan = self.get_plan(plan_id)
        steps = self.steps(plan_id)
        completed = sum(item.status is PlanStepStatus.COMPLETED for item in steps)
        ratio = 1.0 if not steps and plan.status is PlanStatus.COMPLETED else (
            completed / len(steps) if steps else 0.0
        )
        blockers = tuple(
            f"{item.step_id}:{item.blocker or 'BLOCKED'}"
            for item in steps if item.status is PlanStepStatus.BLOCKED
        )
        learning_events = self._connection.execute(
            """SELECT event_type, reason, payload_json
               FROM lifecycle_plan_events
               WHERE plan_id=? AND event_type IN (
                   'LEARNING_OUTCOME_RECORDED',
                   'LEARNING_INTEGRATION_FAILED',
                   'LEARNING_INTEGRATION_SKIPPED'
               )
               ORDER BY event_id""",
            (plan_id,),
        ).fetchall()
        learning_recorded = False
        learning_error = None
        for event in learning_events:
            payload = json.loads(event["payload_json"])
            if event["event_type"] == "LEARNING_OUTCOME_RECORDED":
                learning_recorded = True
                learning_error = None
            else:
                learning_error = payload.get("error") or event["reason"]
        return PlanProgress(
            plan, steps, completed, len(steps), ratio, blockers,
            learning_recorded, learning_error,
        )

    def get_plan(self, plan_id: str) -> PlanRecord:
        self._ensure_open()
        plan_id = _text(plan_id, "plan ID")
        row = self._connection.execute(
            "SELECT * FROM lifecycle_plans WHERE plan_id=?", (plan_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"unknown plan: {plan_id}")
        return PlanRecord(
            row["plan_id"], row["objective_id"], row["version"],
            row["description"], row["context"], PlanStatus(row["status"]),
            row["source"], row["total_cost"],
            tuple((str(item[0]), float(item[1])) for item in json.loads(row["resource_budget_json"])),
            row["created_at"], row["updated_at"],
        )

    def get_step(self, plan_id: str, step_id: str) -> PlanStepRecord:
        self._ensure_open()
        plan_id = _text(plan_id, "plan ID")
        step_id = _text(step_id, "step ID")
        row = self._connection.execute(
            "SELECT * FROM lifecycle_plan_steps WHERE plan_id=? AND step_id=?",
            (plan_id, step_id),
        ).fetchone()
        if row is None:
            raise KeyError(f"unknown plan step: {step_id}")
        return self._step_from_row(row)

    def steps(self, plan_id: str) -> tuple[PlanStepRecord, ...]:
        self._ensure_open()
        plan_id = _text(plan_id, "plan ID")
        rows = self._connection.execute(
            "SELECT * FROM lifecycle_plan_steps WHERE plan_id=? ORDER BY ordinal",
            (plan_id,),
        ).fetchall()
        return tuple(self._step_from_row(row) for row in rows)

    def proposal_metadata(self, plan_id: str) -> dict[str, object]:
        self._ensure_open()
        plan_id = _text(plan_id, "plan ID")
        row = self._connection.execute(
            "SELECT payload_json FROM lifecycle_plan_events "
            "WHERE plan_id=? AND event_type='PROPOSED' ORDER BY event_id LIMIT 1",
            (plan_id,),
        ).fetchone()
        if row is None:
            raise KeyError(f"proposal metadata unavailable for plan: {plan_id}")
        return json.loads(row["payload_json"])

    def alternatives(self, plan_id: str) -> tuple[PlanAlternativeRecord, ...]:
        metadata = self.proposal_metadata(plan_id)
        result = []
        for item in metadata.get("alternatives", ()):
            steps = tuple(
                PlannedStep(
                    action=step["action"],
                    bindings=tuple((str(pair[0]), str(pair[1])) for pair in step["bindings"]),
                    effects=tuple(step["effects"]),
                    deleted_effects=tuple(step["deleted_effects"]),
                    cost=float(step["cost"]),
                )
                for step in item["steps"]
            )
            result.append(
                PlanAlternativeRecord(
                    int(item["ordinal"]), float(item["total_cost"]), steps,
                )
            )
        return tuple(result)

    def plans_for_objective(self, objective_id: str) -> tuple[PlanRecord, ...]:
        self._ensure_open()
        objective_id = _text(objective_id, "objective ID")
        rows = self._connection.execute(
            "SELECT * FROM lifecycle_plans WHERE objective_id=? ORDER BY version",
            (objective_id,),
        ).fetchall()
        return tuple(self._plan_from_row(row) for row in rows)

    def record_integration_event(
        self, plan_id: str, event_type: str, *, actor: str,
        reason: str, payload: dict[str, object],
    ) -> PlanEvent:
        self._ensure_open()
        plan_id = _text(plan_id, "plan ID")
        event_type = _text(event_type, "integration event type")
        actor = _text(actor, "integration event actor")
        reason = _text(reason, "integration event reason")
        if not isinstance(payload, dict):
            raise TypeError("integration event payload must be a dict")
        with self._connection:
            self._append_event(plan_id, None, event_type, actor, reason, payload)
            row = self._connection.execute(
                "SELECT * FROM lifecycle_plan_events WHERE event_id=last_insert_rowid()"
            ).fetchone()
        return PlanEvent(
            row["event_id"], row["plan_id"], row["step_id"], row["event_type"],
            row["actor"], row["reason"], json.loads(row["payload_json"]),
            row["occurred_at"],
        )

    def history(self, plan_id: str) -> tuple[PlanEvent, ...]:
        self._ensure_open()
        plan_id = _text(plan_id, "plan ID")
        rows = self._connection.execute(
            "SELECT * FROM lifecycle_plan_events WHERE plan_id=? ORDER BY event_id",
            (plan_id,),
        ).fetchall()
        return tuple(PlanEvent(
            row["event_id"], row["plan_id"], row["step_id"], row["event_type"],
            row["actor"], row["reason"], json.loads(row["payload_json"]),
            row["occurred_at"],
        ) for row in rows)

    def _append_event(
        self, plan_id: str, step_id: str | None, event_type: str,
        actor: str, reason: str, payload: dict[str, object],
    ) -> None:
        self._connection.execute(
            """INSERT INTO lifecycle_plan_events
               (plan_id, step_id, event_type, actor, reason, payload_json, occurred_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (plan_id, step_id, event_type, actor, reason,
             json.dumps(payload, sort_keys=True), _now()),
        )

    @staticmethod
    def _step_from_row(row: sqlite3.Row) -> PlanStepRecord:
        return PlanStepRecord(
            row["step_id"], row["plan_id"], row["ordinal"], row["action"],
            tuple((str(item[0]), str(item[1])) for item in json.loads(row["bindings_json"])),
            tuple(json.loads(row["effects_json"])),
            tuple(json.loads(row["deleted_effects_json"])), row["cost"],
            None if row["risk"] is None else float(row["risk"]),
            tuple((str(item[0]), float(item[1])) for item in json.loads(row["resource_requirements_json"])),
            PlanStepStatus(row["status"]), row["expected_outcome"],
            row["observed_outcome"], tuple(json.loads(row["evidence_refs_json"])),
            tuple(json.loads(row["start_evidence_refs_json"])),
            row["blocker"], row["created_at"], row["updated_at"],
        )

    @staticmethod
    def _plan_from_row(row: sqlite3.Row) -> PlanRecord:
        return PlanRecord(
            row["plan_id"], row["objective_id"], row["version"],
            row["description"], row["context"], PlanStatus(row["status"]),
            row["source"], row["total_cost"],
            tuple((str(item[0]), float(item[1])) for item in json.loads(row["resource_budget_json"])),
            row["created_at"], row["updated_at"],
        )

    def close(self) -> None:
        if self._closed:
            return
        self._connection.close()
        self._closed = True


class PlanLifecycleCoordinator:
    """Compose AgencyCoordinator's planner with durable plan tracking."""

    def __init__(
        self, ledger: PlanLifecycleLedger, agency: AgencyCoordinator,
        continuous_learning=None,
    ) -> None:
        if not isinstance(ledger, PlanLifecycleLedger):
            raise TypeError("ledger must be a PlanLifecycleLedger")
        if not isinstance(agency, AgencyCoordinator):
            raise TypeError("agency must be an AgencyCoordinator")
        if continuous_learning is not None and not callable(
            getattr(continuous_learning, "record_outcome", None)
        ):
            raise TypeError("continuous_learning must expose record_outcome")
        self.ledger = ledger
        self.agency = agency
        self.continuous_learning = continuous_learning

    def propose_for_objective(
        self,
        objective_id: str,
        *,
        risk_estimates: Mapping[str, float] | None = None,
        resource_budget: Mapping[str, float] | None = None,
        resource_requirements: Mapping[int, Mapping[str, float]] | None = None,
        max_depth: int = 8,
        max_states: int = 2_000,
        max_cost: float | None = None,
        max_plans: int = 3,
    ) -> PlanRecord:
        objective = self.agency.ledger.get_objective(objective_id)
        if objective.status is not ObjectiveStatus.ACTIVE:
            raise ValueError("only active objectives can receive a plan proposal")
        result = self.agency.plan_objective(
            objective_id, max_depth=max_depth, max_states=max_states,
            max_cost=max_cost, max_plans=max_plans,
        )
        return self.ledger.create_plan(
            objective_id, result, description=objective.description,
            source=f"agency-planner:{objective.source}",
            risk_estimates=risk_estimates, resource_budget=resource_budget,
            resource_requirements=resource_requirements,
        )


    def _require_active_objective(self, plan: PlanRecord) -> None:
        objective = self.agency.ledger.get_objective(plan.objective_id)
        if objective.status is not ObjectiveStatus.ACTIVE:
            raise ValueError(
                f"plan objective is not active: {objective.status.value}"
            )

    def alternatives(self, plan_id: str) -> tuple[PlanAlternativeRecord, ...]:
        return self.ledger.alternatives(plan_id)

    def propose_alternative(
        self, plan_id: str, ordinal: int, *,
        risk_estimates: Mapping[str, float] | None = None,
        resource_budget: Mapping[str, float] | None = None,
        resource_requirements: Mapping[int, Mapping[str, float]] | None = None,
    ) -> PlanRecord:
        plan = self.ledger.get_plan(plan_id)
        if plan.status is not PlanStatus.PROPOSED:
            raise ValueError("alternatives can be selected only from a proposed plan")
        self._require_active_objective(plan)
        if isinstance(ordinal, bool) or not isinstance(ordinal, int) or ordinal < 0:
            raise ValueError("alternative ordinal must be a non-negative integer")
        alternatives = self.ledger.alternatives(plan_id)
        if ordinal >= len(alternatives):
            raise ValueError("alternative ordinal is out of range")
        metadata = self.ledger.proposal_metadata(plan_id)
        alternative = alternatives[ordinal]
        result = PlanResult(
            goal=str(metadata["goal"]),
            context=plan.context,
            found=True,
            steps=alternative.steps,
            explored_states=int(metadata.get("explored_states", 0)),
            total_cost=alternative.total_cost,
            stop_reason=metadata.get("stop_reason"),
        )
        replacement = self.ledger.create_plan(
            plan.objective_id, result,
            description=plan.description,
            source=f"alternative:{plan_id}:{ordinal}",
            risk_estimates=risk_estimates,
            resource_budget=resource_budget,
            resource_requirements=resource_requirements,
        )
        self.ledger.record_integration_event(
            plan_id, "ALTERNATIVE_PROPOSED", actor="PLANNER",
            reason="A stored alternative was selected as a separate proposal.",
            payload={
                "alternative_ordinal": ordinal,
                "replacement_plan_id": replacement.plan_id,
            },
        )
        self.ledger.record_integration_event(
            replacement.plan_id, "ALTERNATIVE_DERIVED_FROM", actor="PLANNER",
            reason="This proposal was derived from a stored alternative.",
            payload={
                "source_plan_id": plan_id,
                "alternative_ordinal": ordinal,
            },
        )
        return replacement

    def activate(
        self, plan_id: str, *, adjudicator: str, rationale: str, evidence_refs
    ) -> PlanActivation:
        self._require_active_objective(self.ledger.get_plan(plan_id))
        return self.ledger.activate_plan(
            plan_id, adjudicator=adjudicator, rationale=rationale,
            evidence_refs=evidence_refs,
        )

    def start_step(
        self, plan_id: str, step_id: str, *, actor: str, rationale: str,
        evidence_refs,
    ) -> PlanStepRecord:
        self._require_active_objective(self.ledger.get_plan(plan_id))
        return self.ledger.start_step(
            plan_id, step_id, actor=actor, rationale=rationale,
            evidence_refs=evidence_refs,
        )

    def record_step_outcome(
        self, plan_id: str, step_id: str, *, observed_outcome: str,
        success: bool, source: str, evidence_refs,
    ) -> PlanProgress:
        refs = _refs(
            evidence_refs, "outcome evidence references", required=True
        )
        progress = self.ledger.record_step_outcome(
            plan_id, step_id, observed_outcome=observed_outcome,
            success=success, source=source, evidence_refs=refs,
        )
        if self.continuous_learning is None:
            return progress
        step = self.ledger.get_step(plan_id, step_id)
        if progress.plan.context is None:
            reason = (
                "Plan has no explicit context; outcome was not assigned to a fabricated context."
            )
            self.ledger.record_integration_event(
                plan_id, "LEARNING_INTEGRATION_SKIPPED", actor=source,
                reason=reason,
                payload={"step_id": step_id, "reason": "MISSING_CONTEXT"},
            )
            return PlanProgress(
                progress.plan, progress.steps, progress.completed_steps,
                progress.total_steps, progress.completion_ratio, progress.blockers,
                False, reason,
            )
        event_id = f"plan-outcome:{plan_id}:{step_id}"
        learning_committed = False
        try:
            self.continuous_learning.record_outcome(
                event_id, progress.plan.context, step.action,
                1.0 if success else 0.0,
                source=source,
                evidence_ids=refs,
                notes=(
                    f"Plan {plan_id} v{progress.plan.version}; "
                    f"expected={step.expected_outcome}; observed={observed_outcome}"
                ),
                strategy=f"plan-v{progress.plan.version}",
            )
            learning_committed = True
            self.ledger.record_integration_event(
                plan_id, "LEARNING_OUTCOME_RECORDED", actor=source,
                reason="Plan step outcome forwarded to ContinuousLearning.",
                payload={
                    "step_id": step_id, "event_id": event_id,
                    "context": progress.plan.context, "action": step.action,
                    "reward": 1.0 if success else 0.0,
                    "evidence_refs": refs,
                },
            )
            return PlanProgress(
                progress.plan, progress.steps, progress.completed_steps,
                progress.total_steps, progress.completion_ratio, progress.blockers,
                True, None,
            )
        except Exception as error:
            try:
                self.ledger.record_integration_event(
                    plan_id, "LEARNING_INTEGRATION_FAILED", actor=source,
                    reason="Plan outcome and learning integration did not fully complete.",
                    payload={
                        "step_id": step_id, "event_id": event_id,
                        "learning_committed": learning_committed,
                        "error": str(error),
                    },
                )
            except Exception:
                # Preserve the primary error in the returned progress report.
                pass
            return PlanProgress(
                progress.plan, progress.steps, progress.completed_steps,
                progress.total_steps, progress.completion_ratio, progress.blockers,
                learning_committed, str(error),
            )

    def block_step(
        self, plan_id: str, step_id: str, *, actor: str, reason: str,
        evidence_refs,
    ) -> PlanProgress:
        return self.ledger.block_step(
            plan_id, step_id, actor=actor, reason=reason,
            evidence_refs=evidence_refs,
        )

    def unblock_step(
        self, plan_id: str, step_id: str, *, adjudicator: str,
        rationale: str, evidence_refs,
    ) -> PlanProgress:
        self._require_active_objective(self.ledger.get_plan(plan_id))
        return self.ledger.unblock_step(
            plan_id, step_id, adjudicator=adjudicator,
            rationale=rationale, evidence_refs=evidence_refs,
        )

    def replan(
        self, plan_id: str, result: PlanResult, *, adjudicator: str,
        rationale: str, evidence_refs,
        risk_estimates: Mapping[str, float] | None = None,
        resource_budget: Mapping[str, float] | None = None,
        resource_requirements: Mapping[int, Mapping[str, float]] | None = None,
        source: str = "replanning",
    ) -> PlanRecord:
        self._require_active_objective(self.ledger.get_plan(plan_id))
        return self.ledger.replan(
            plan_id, result, adjudicator=adjudicator, rationale=rationale,
            evidence_refs=evidence_refs, risk_estimates=risk_estimates,
            resource_budget=resource_budget,
            resource_requirements=resource_requirements, source=source,
        )

    def abandon(self, plan_id: str, *, actor: str, reason: str) -> PlanRecord:
        return self.ledger.abandon(plan_id, actor=actor, reason=reason)


    def retry_learning_outcome(
        self, plan_id: str, step_id: str
    ) -> PlanProgress:
        """Idempotently retry forwarding one already-recorded outcome."""
        if self.continuous_learning is None:
            raise RuntimeError("ContinuousLearning is not configured")
        plan_id = _text(plan_id, "plan ID")
        step_id = _text(step_id, "step ID")
        plan = self.ledger.get_plan(plan_id)
        if plan.context is None:
            progress = self.ledger.progress(plan_id)
            reason = (
                "Plan has no explicit context; outcome was not assigned to a fabricated context."
            )
            self.ledger.record_integration_event(
                plan_id, "LEARNING_INTEGRATION_SKIPPED", actor="retry",
                reason=reason,
                payload={"step_id": step_id, "reason": "MISSING_CONTEXT", "retry": True},
            )
            return PlanProgress(
                progress.plan, progress.steps, progress.completed_steps,
                progress.total_steps, progress.completion_ratio, progress.blockers,
                False, reason,
            )
        outcome_events = tuple(
            event for event in self.ledger.history(plan_id)
            if event.step_id == step_id
            and event.event_type in {"STEP_COMPLETED", "STEP_FAILED", "PLAN_COMPLETED"}
            and isinstance(event.payload, dict)
            and isinstance(event.payload.get("success"), bool)
        )
        if not outcome_events:
            raise KeyError(f"no recorded outcome for plan step: {step_id}")
        outcome_event = outcome_events[-1]
        event_id = f"plan-outcome:{plan_id}:{step_id}"
        already_recorded = any(
            event.event_type == "LEARNING_OUTCOME_RECORDED"
            and event.payload.get("event_id") == event_id
            for event in self.ledger.history(plan_id)
        )
        if already_recorded:
            progress = self.ledger.progress(plan_id)
            return PlanProgress(
                progress.plan, progress.steps, progress.completed_steps,
                progress.total_steps, progress.completion_ratio, progress.blockers,
                True, None,
            )
        step = self.ledger.get_step(plan_id, step_id)
        success = outcome_event.payload["success"]
        refs = tuple(outcome_event.payload.get("evidence_refs", ()))
        observed = str(outcome_event.payload.get("observed_outcome", ""))
        try:
            self.continuous_learning.record_outcome(
                event_id, plan.context, step.action, 1.0 if success else 0.0,
                source=outcome_event.actor, evidence_ids=refs,
                notes=(
                    f"Plan {plan_id} v{plan.version}; "
                    f"expected={step.expected_outcome}; observed={observed}"
                ),
                strategy=f"plan-v{plan.version}",
            )
            self.ledger.record_integration_event(
                plan_id, "LEARNING_OUTCOME_RECORDED", actor=outcome_event.actor,
                reason="Retried plan outcome forwarding to ContinuousLearning.",
                payload={
                    "step_id": step_id, "event_id": event_id,
                    "context": plan.context, "action": step.action,
                    "reward": 1.0 if success else 0.0,
                    "evidence_refs": refs, "retry": True,
                },
            )
            progress = self.ledger.progress(plan_id)
            return PlanProgress(
                progress.plan, progress.steps, progress.completed_steps,
                progress.total_steps, progress.completion_ratio, progress.blockers,
                True, None,
            )
        except Exception as error:
            try:
                self.ledger.record_integration_event(
                    plan_id, "LEARNING_INTEGRATION_FAILED", actor=outcome_event.actor,
                    reason="Retry of plan outcome forwarding failed.",
                    payload={"step_id": step_id, "event_id": event_id, "error": str(error)},
                )
            except Exception:
                pass
            progress = self.ledger.progress(plan_id)
            return PlanProgress(
                progress.plan, progress.steps, progress.completed_steps,
                progress.total_steps, progress.completion_ratio, progress.blockers,
                False, str(error),
            )

    def progress(self, plan_id: str) -> PlanProgress:
        return self.ledger.progress(plan_id)

    def history(self, plan_id: str) -> tuple[PlanEvent, ...]:
        return self.ledger.history(plan_id)

    def close(self) -> None:
        return None
