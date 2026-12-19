"""Explicit goal agendas, plan risk reports, and decision comparisons."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Callable

from eru.knowledge.core.emotional_reasoning import (
    MotivationKind,
    MotivationRecord as AffectiveMotivationRecord,
    PreferenceRecord,
)
from eru.knowledge.core.planning import (
    PlanOption,
    PlanResult,
    PlannedStep,
    PlanningPattern,
)


@dataclass(frozen=True)
class GoalRecord:
    id: str
    pattern: PlanningPattern
    context: str | None
    priority: int
    description: str
    source: str


class GoalAgenda:
    """Persist explicit goals and order them by declared priority only."""

    FORMAT = "eru.goal-agenda"
    VERSION = 1

    def __init__(self) -> None:
        self._goals: dict[str, GoalRecord] = {}

    def add(
        self,
        goal_id: str,
        pattern: PlanningPattern,
        *,
        context: str | None,
        priority: int,
        description: str,
        source: str,
    ) -> GoalRecord:
        if not goal_id.strip() or not description.strip() or not source.strip():
            raise ValueError("goal ID, description, and source must not be empty")
        if isinstance(priority, bool) or not isinstance(priority, int) or not 0 <= priority <= 1000:
            raise ValueError("goal priority must be an integer from 0 to 1000")
        if pattern.variables:
            raise ValueError("agenda goals must be fully grounded")
        record = GoalRecord(goal_id, pattern, context, priority, description, source)
        existing = self._goals.get(goal_id)
        if existing is not None and existing != record:
            raise ValueError(f"goal ID already registered with different content: {goal_id}")
        self._goals[goal_id] = record
        return record

    def all(self) -> tuple[GoalRecord, ...]:
        return tuple(self._goals.values())

    def prioritized(self) -> tuple[GoalRecord, ...]:
        return tuple(
            sorted(self._goals.values(), key=lambda item: (-item.priority, item.id))
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "goals": [
                {
                    "id": item.id,
                    "predicate": item.pattern.predicate,
                    "arguments": [list(argument) for argument in item.pattern.arguments],
                    "context": item.context,
                    "priority": item.priority,
                    "description": item.description,
                    "source": item.source,
                }
                for item in self._goals.values()
            ],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "GoalAgenda":
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported goal agenda snapshot")
        raw_goals = payload.get("goals")
        if not isinstance(raw_goals, list):
            raise TypeError("goal agenda goals must be a list")
        agenda = cls()
        for raw in raw_goals:
            if not isinstance(raw, dict):
                raise TypeError("goal agenda entries must be objects")
            arguments = raw.get("arguments")
            if not isinstance(arguments, list):
                raise TypeError("goal arguments must be a list")
            priority = raw.get("priority")
            if isinstance(priority, bool) or not isinstance(priority, int):
                raise TypeError("goal priority snapshot must be an integer")
            agenda.add(
                str(raw["id"]),
                PlanningPattern(
                    str(raw["predicate"]),
                    tuple((str(item[0]), str(item[1])) for item in arguments),
                ),
                context=None if raw.get("context") is None else str(raw["context"]),
                priority=priority,
                description=str(raw["description"]),
                source=str(raw["source"]),
            )
        return agenda


@dataclass(frozen=True)
class GoalPlan:
    goal: GoalRecord
    result: PlanResult


def plan_agenda(
    agenda: GoalAgenda,
    planner: Callable[..., PlanResult],
    *,
    max_depth: int,
    max_states: int,
    max_cost: float | None,
    max_plans: int,
) -> tuple[GoalPlan, ...]:
    """Plan each goal independently in priority order; do not imply execution."""
    return tuple(
        GoalPlan(
            goal,
            planner(
                goal.pattern,
                context=goal.context,
                max_depth=max_depth,
                max_states=max_states,
                max_cost=max_cost,
                max_plans=max_plans,
            ),
        )
        for goal in agenda.prioritized()
    )


@dataclass(frozen=True)
class PlanRisk:
    plan: PlanOption
    action_risks: tuple[tuple[str, float], ...]
    additive_risk_score: float
    note: str


@dataclass(frozen=True)
class DecisionOption:
    plan: PlanOption
    risk_score: float
    weighted_score: float


@dataclass(frozen=True)
class DecisionEvaluation:
    options: tuple[DecisionOption, ...]
    cost_weight: float
    risk_weight: float
    selected: DecisionOption | None
    policy_note: str


@dataclass(frozen=True)
class PreferenceMatch:
    action: str
    record: PreferenceRecord
    contribution: float


@dataclass(frozen=True)
class MotivationMatch:
    action: str
    record: AffectiveMotivationRecord
    contribution: float


@dataclass(frozen=True)
class MotivatedDecisionOption:
    plan: PlanOption
    risk_score: float
    base_score: float
    preference_score: float
    motivation_score: float
    weighted_score: float
    preference_matches: tuple[PreferenceMatch, ...]
    motivation_matches: tuple[MotivationMatch, ...]


@dataclass(frozen=True)
class MotivatedDecisionEvaluation:
    options: tuple[MotivatedDecisionOption, ...]
    cost_weight: float
    risk_weight: float
    preference_weight: float
    motivation_weight: float
    selected: MotivatedDecisionOption | None
    conflicts: tuple[str, ...]
    policy_note: str


def evaluate_plan_risk(
    plan: PlanOption,
    *,
    action_risks: dict[str, float],
) -> PlanRisk:
    """Aggregate caller-declared per-action risk points, not probabilities."""
    used_actions = {step.action for step in plan.steps}
    missing = used_actions - action_risks.keys()
    if missing:
        raise ValueError("risk estimate missing for actions: " + ", ".join(sorted(missing)))
    declared: list[tuple[str, float]] = []
    for action in (step.action for step in plan.steps):
        risk = action_risks[action]
        if (
            isinstance(risk, bool)
            or not isinstance(risk, (int, float))
            or not math.isfinite(risk)
            or not 0 <= risk <= 1
        ):
            raise ValueError("each action risk must be finite and between 0 and 1")
        declared.append((action, float(risk)))
    return PlanRisk(
        plan,
        tuple(declared),
        sum(risk for _, risk in declared),
        "Additive caller-declared risk points; not a calibrated probability.",
    )


def evaluate_decisions(
    plans: tuple[PlanOption, ...],
    *,
    action_risks: dict[str, float],
    cost_weight: float = 1.0,
    risk_weight: float = 1.0,
) -> DecisionEvaluation:
    """Rank available plans under caller-specified cost/risk trade-off weights."""
    for name, value in (("cost_weight", cost_weight), ("risk_weight", risk_weight)):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
        ):
            raise ValueError(f"{name} must be finite and non-negative")
    if cost_weight + risk_weight == 0:
        raise ValueError("at least one decision weight must be positive")
    scored: list[DecisionOption] = []
    for plan in plans:
        risk = evaluate_plan_risk(plan, action_risks=action_risks).additive_risk_score
        scored.append(
            DecisionOption(
                plan,
                risk,
                cost_weight * plan.total_cost + risk_weight * risk,
            )
        )
    ranked = tuple(sorted(
        scored,
        key=lambda item: (
            item.weighted_score,
            item.plan.total_cost,
            tuple((step.action, step.bindings) for step in item.plan.steps),
        ),
    ))
    return DecisionEvaluation(
        ranked,
        float(cost_weight),
        float(risk_weight),
        ranked[0] if ranked else None,
        "Weights and risk points are caller-defined decision criteria, not learned probabilities.",
    )


def evaluate_motivated_decisions(
    plans: tuple[PlanOption, ...],
    *,
    action_risks: dict[str, float],
    preferences: tuple[PreferenceRecord, ...],
    motivations: tuple[AffectiveMotivationRecord, ...],
    subject_id: str,
    context: str | None,
    cost_weight: float = 1.0,
    risk_weight: float = 1.0,
    preference_weight: float = 1.0,
    motivation_weight: float = 1.0,
) -> MotivatedDecisionEvaluation:
    """Rank plans using exact action matches to explicit, attributed records."""
    for name, value in (
        ("cost_weight", cost_weight),
        ("risk_weight", risk_weight),
        ("preference_weight", preference_weight),
        ("motivation_weight", motivation_weight),
    ):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
        ):
            raise ValueError(f"{name} must be finite and non-negative")
    if cost_weight + risk_weight + preference_weight + motivation_weight == 0:
        raise ValueError("at least one decision weight must be positive")

    active_preferences = tuple(
        item
        for item in preferences
        if item.subject_id == subject_id and item.context == context
    )
    active_motivations = tuple(
        item
        for item in motivations
        if item.subject_id == subject_id
        and item.context == context
        and item.kind in {MotivationKind.DESIRE, MotivationKind.AVERSION}
    )
    directions = {
        "PREFER": 1.0,
        "LIKE": 1.0,
        "FAVOR": 1.0,
        "AVOID": -1.0,
        "DISLIKE": -1.0,
    }
    candidate_actions = {
        step.action.casefold()
        for plan in plans
        for step in plan.steps
    }

    preference_directions: dict[str, set[float]] = {}
    for item in active_preferences:
        sign = directions.get(item.direction.strip().upper())
        if sign is not None and item.target.casefold() in candidate_actions:
            preference_directions.setdefault(item.target.casefold(), set()).add(sign)
    preference_conflicts = {
        target for target, signs in preference_directions.items() if len(signs) > 1
    }

    motivation_kinds: dict[str, set[MotivationKind]] = {}
    for item in active_motivations:
        if item.target.casefold() in candidate_actions:
            motivation_kinds.setdefault(item.target.casefold(), set()).add(item.kind)
    motivation_conflicts = {
        target
        for target, kinds in motivation_kinds.items()
        if {MotivationKind.DESIRE, MotivationKind.AVERSION}.issubset(kinds)
    }
    conflicts = tuple(
        sorted(
            f"conflicting explicit records for action target {target!r}"
            for target in preference_conflicts | motivation_conflicts
        )
    )

    ranked: list[MotivatedDecisionOption] = []
    for plan in plans:
        risk = evaluate_plan_risk(plan, action_risks=action_risks).additive_risk_score
        base_score = cost_weight * plan.total_cost + risk_weight * risk
        preference_matches: list[PreferenceMatch] = []
        motivation_matches: list[MotivationMatch] = []
        for step in plan.steps:
            action_key = step.action.casefold()
            for item in active_preferences:
                if item.target.casefold() != action_key:
                    continue
                direction = item.direction.strip().upper()
                sign = directions.get(direction)
                if sign is None:
                    raise ValueError(
                        f"unsupported preference direction for matched target: {item.direction!r}"
                    )
                preference_matches.append(
                    PreferenceMatch(step.action, item, sign * item.strength)
                )
            for item in active_motivations:
                if item.target.casefold() != action_key:
                    continue
                contribution = (
                    1.0 if item.kind is MotivationKind.DESIRE else -1.0
                )
                motivation_matches.append(
                    MotivationMatch(step.action, item, contribution)
                )
        preference_score = sum(item.contribution for item in preference_matches)
        motivation_score = sum(item.contribution for item in motivation_matches)
        ranked.append(
            MotivatedDecisionOption(
                plan,
                risk,
                base_score,
                preference_score,
                motivation_score,
                base_score
                - preference_weight * preference_score
                - motivation_weight * motivation_score,
                tuple(preference_matches),
                tuple(motivation_matches),
            )
        )

    options = tuple(
        sorted(
            ranked,
            key=lambda item: (
                item.weighted_score,
                item.base_score,
                tuple((step.action, step.bindings) for step in item.plan.steps),
            ),
        )
    )
    conflicting_targets = preference_conflicts | motivation_conflicts
    selected = next(
        (
            item
            for item in options
            if not conflicting_targets.intersection(
                step.action.casefold() for step in item.plan.steps
            )
        ),
        None,
    )
    return MotivatedDecisionEvaluation(
        options,
        float(cost_weight),
        float(risk_weight),
        float(preference_weight),
        float(motivation_weight),
        selected,
        conflicts,
        (
            "Preference and desire/aversion matches are exact, context-scoped, "
            "and traced to their source records. Plans involving conflicting "
            "targets are not selected; a conflict-free option may still be "
            "selected. This ranks plans only; it does not execute them."
        ),
    )


@dataclass(frozen=True)
class ReplanReport:
    previous_steps: tuple[PlannedStep, ...]
    current: PlanResult
    changed: bool
    reason: str


def describe_replan(previous: PlanResult, current: PlanResult) -> ReplanReport:
    previous_steps = previous.steps
    changed = previous.found != current.found or previous_steps != current.steps
    if not previous.found and current.found:
        reason = "a plan is now available from the current supported state"
    elif previous.found and not current.found:
        reason = f"the prior plan is no longer available: {current.stop_reason}"
    elif changed:
        reason = "the best available steps changed under the current state or planning bounds"
    else:
        reason = "the available plan is unchanged"
    return ReplanReport(previous_steps, current, changed, reason)
