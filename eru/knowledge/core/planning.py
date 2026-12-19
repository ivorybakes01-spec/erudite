"""Bounded hypothetical planning over explicitly registered action schemas."""

from __future__ import annotations

from dataclasses import dataclass
import heapq
from itertools import count
import math
import re

from eru.knowledge.core.semantic_core import (
    Polarity,
    PropositionAssessment,
    Quantification,
    Scope,
)
from eru.knowledge.core.triple_reasoner import TripleReasoner

_LABEL = re.compile(r"^[A-Z][A-Z0-9_]*$")
_VARIABLE = re.compile(r"^\?[A-Z][A-Z0-9_]*$")


@dataclass(frozen=True)
class PlanningPattern:
    """A positive individual CBit pattern with uppercase labels or ?VARIABLES."""

    predicate: str
    arguments: tuple[tuple[str, str], ...]

    def __post_init__(self) -> None:
        if not self.predicate.strip():
            raise ValueError("planning pattern predicate must not be empty")
        roles = tuple(role for role, _ in self.arguments)
        if roles.count("SUBJECT") != 1 or roles.count("OBJECT") != 1:
            raise ValueError("planning pattern needs exactly one SUBJECT and OBJECT")
        if len(roles) != len(set(roles)):
            raise ValueError("planning pattern roles must be unique")
        if len(self.arguments) > 6:
            raise ValueError("planning patterns support at most seven CBit components")
        if any(not role.strip() for role in roles):
            raise ValueError("planning pattern roles must not be empty")
        if not _LABEL.fullmatch(self.predicate):
            raise ValueError("planning pattern predicate must be an uppercase CBIT label")
        if any(
            not (_LABEL.fullmatch(value) or _VARIABLE.fullmatch(value))
            for _, value in self.arguments
        ):
            raise ValueError(
                "planning pattern values must be uppercase labels or ?VARIABLES"
            )

    @property
    def variables(self) -> frozenset[str]:
        return frozenset(
            value[1:]
            for _, value in self.arguments
            if value.startswith("?")
        )


@dataclass(frozen=True)
class ActionSchema:
    """An explicitly registered action with preconditions and state effects."""

    name: str
    preconditions: tuple[PlanningPattern, ...]
    effects: tuple[PlanningPattern, ...]
    delete_effects: tuple[PlanningPattern, ...] = ()
    cost: float = 1.0

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("action name must not be empty")
        if (
            isinstance(self.cost, bool)
            or not isinstance(self.cost, (int, float))
            or not math.isfinite(self.cost)
            or self.cost < 0
        ):
            raise ValueError("action cost must be finite and non-negative")
        if not self.preconditions or not self.effects:
            raise ValueError("an action needs at least one precondition and effect")
        bound = frozenset().union(
            *(pattern.variables for pattern in self.preconditions)
        )
        outcome_patterns = (*self.effects, *self.delete_effects)
        unbound = frozenset().union(
            *(pattern.variables for pattern in outcome_patterns)
        ) - bound
        if unbound:
            raise ValueError(
                "action effects contain variables not bound by preconditions: "
                + ", ".join(sorted(unbound))
            )
        if set(self.effects) & set(self.delete_effects):
            raise ValueError("the same pattern cannot be both added and deleted")

    def to_dict(self) -> dict[str, object]:
        def encode(pattern: PlanningPattern) -> dict[str, object]:
            return {
                "predicate": pattern.predicate,
                "arguments": [list(argument) for argument in pattern.arguments],
            }

        return {
            "name": self.name,
            "preconditions": [encode(pattern) for pattern in self.preconditions],
            "effects": [encode(pattern) for pattern in self.effects],
            "delete_effects": [encode(pattern) for pattern in self.delete_effects],
            "cost": self.cost,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "ActionSchema":
        def decode(raw: object) -> PlanningPattern:
            if not isinstance(raw, dict):
                raise TypeError("action pattern snapshot must be an object")
            arguments = raw.get("arguments")
            if not isinstance(arguments, list):
                raise TypeError("action pattern arguments must be a list")
            return PlanningPattern(
                str(raw.get("predicate", "")),
                tuple((str(item[0]), str(item[1])) for item in arguments),
            )

        raw_preconditions = payload.get("preconditions")
        raw_effects = payload.get("effects")
        raw_deletes = payload.get("delete_effects", [])
        raw_cost = payload.get("cost", 1.0)
        if (
            not isinstance(raw_preconditions, list)
            or not isinstance(raw_effects, list)
            or not isinstance(raw_deletes, list)
        ):
            raise TypeError("action preconditions, effects, and deletes must be lists")
        if isinstance(raw_cost, bool) or not isinstance(raw_cost, (int, float)):
            raise TypeError("action cost must be a number")
        return cls(
            str(payload.get("name", "")),
            tuple(decode(item) for item in raw_preconditions),
            tuple(decode(item) for item in raw_effects),
            tuple(decode(item) for item in raw_deletes),
            float(raw_cost),
        )


@dataclass(frozen=True)
class PlannedStep:
    action: str
    bindings: tuple[tuple[str, str], ...]
    effects: tuple[str, ...]
    deleted_effects: tuple[str, ...] = ()
    cost: float = 1.0


@dataclass(frozen=True)
class PlanOption:
    steps: tuple[PlannedStep, ...]
    total_cost: float


@dataclass(frozen=True)
class PlanResult:
    goal: str
    context: str | None
    found: bool
    steps: tuple[PlannedStep, ...]
    explored_states: int
    stop_reason: str | None = None
    total_cost: float | None = None
    alternatives: tuple[PlanOption, ...] = ()


@dataclass(frozen=True)
class _Fact:
    predicate: str
    arguments: tuple[tuple[str, str], ...]


def plan_to_goal(
    reasoner: TripleReasoner,
    actions: tuple[ActionSchema, ...],
    goal: PlanningPattern,
    *,
    context: str | None = None,
    max_depth: int = 8,
    max_states: int = 2_000,
    max_cost: float | None = None,
    max_plans: int = 1,
) -> PlanResult:
    """Search for one grounded goal without mutating SemanticCore."""
    return plan_to_goals(
        reasoner,
        actions,
        (goal,),
        context=context,
        max_depth=max_depth,
        max_states=max_states,
        max_cost=max_cost,
        max_plans=max_plans,
    )


def plan_to_goals(
    reasoner: TripleReasoner,
    actions: tuple[ActionSchema, ...],
    goals: tuple[PlanningPattern, ...],
    *,
    context: str | None = None,
    max_depth: int = 8,
    max_states: int = 2_000,
    max_cost: float | None = None,
    max_plans: int = 1,
) -> PlanResult:
    """Find a bounded, least-cost plan satisfying every grounded goal."""
    if max_depth < 0:
        raise ValueError("max_depth must be non-negative")
    if max_states < 1:
        raise ValueError("max_states must be at least one")
    if isinstance(max_plans, bool) or not isinstance(max_plans, int) or max_plans < 1:
        raise ValueError("maximum plan count must be at least one")
    if max_cost is not None and (
        isinstance(max_cost, bool)
        or not isinstance(max_cost, (int, float))
        or not math.isfinite(max_cost)
        or max_cost < 0
    ):
        raise ValueError("maximum plan cost must be finite and non-negative")
    if not goals:
        raise ValueError("planning requires at least one goal")
    if any(goal.variables for goal in goals):
        raise ValueError("planning goals must be fully grounded")

    core = reasoner.core
    initial = frozenset(
        _Fact(
            proposition.predicate,
            tuple(
                sorted(
                    (
                        argument.role,
                        _referent_label(core.resolve_referent(argument.referent)),
                    )
                    for argument in proposition.arguments
                )
            ),
        )
        for proposition in reasoner.triples()
        if proposition.context == context
        and proposition.scope is Scope.INDIVIDUAL
        and proposition.quantification is Quantification.NONE
        and proposition.polarity is Polarity.POSITIVE
        and core.assessment_for(proposition.id) is PropositionAssessment.SUPPORTED
    )
    goal_text = " AND ".join(_render_pattern(goal, {}) for goal in goals)
    if _matches_all(goals, initial):
        return PlanResult(goal_text, context, True, (), 1, total_cost=0.0)

    sequence = count()
    frontier: list[
        tuple[float, int, frozenset[_Fact], tuple[PlannedStep, ...]]
    ] = [(0.0, next(sequence), initial, ())]
    best_paths: dict[
        frozenset[_Fact],
        list[tuple[float, int, tuple[tuple[str, tuple[tuple[str, str], ...]], ...]]],
    ] = {
        initial: [(0.0, 0, ())]
    }
    explored = 0
    reached_depth_limit = False
    reached_cost_limit = False
    proposals: list[PlanOption] = []

    while frontier:
        path_cost, _, state, steps = heapq.heappop(frontier)
        path_depth = len(steps)
        path_signature = _path_signature(steps)
        if (path_cost, path_depth, path_signature) not in best_paths.get(state, ()):
            continue
        explored += 1
        if explored > max_states:
            if proposals:
                return _successful_result(
                    goal_text, context, proposals, max_states, "max_states"
                )
            return PlanResult(
                goal_text, context, False, (), max_states, "max_states"
            )
        if _matches_all(goals, state):
            proposals.append(PlanOption(steps, path_cost))
            if len(proposals) >= max_plans:
                return _successful_result(
                    goal_text, context, proposals, explored
                )
            continue
        if path_depth >= max_depth:
            reached_depth_limit = True
            continue

        for action in actions:
            for bindings in _ground_action(action, state):
                effects = tuple(_instantiate(pattern, bindings) for pattern in action.effects)
                deleted_effects = tuple(
                    _instantiate(pattern, bindings)
                    for pattern in action.delete_effects
                )
                next_state = frozenset(
                    (state - frozenset(deleted_effects)) | frozenset(effects)
                )
                if next_state == state:
                    continue
                rendered_effects = tuple(
                    _render_fact(effect) for effect in effects
                )
                step = PlannedStep(
                    action.name,
                    tuple(sorted(bindings.items())),
                    rendered_effects,
                    tuple(_render_fact(effect) for effect in deleted_effects),
                    action.cost,
                )
                next_steps = (*steps, step)
                next_cost = path_cost + action.cost
                if not math.isfinite(next_cost):
                    raise OverflowError("plan total cost is not finite")
                if max_cost is not None and next_cost > max_cost:
                    reached_cost_limit = True
                    continue
                next_depth = path_depth + 1
                next_signature = _path_signature(next_steps)
                existing_paths = best_paths.get(next_state, [])
                equal_rank_paths = [
                    path
                    for path in existing_paths
                    if path[0] == next_cost and path[1] == next_depth
                ]
                if any(
                    existing_signature == next_signature
                    or (
                        existing_cost <= next_cost
                        and existing_depth <= next_depth
                        and (
                            existing_cost < next_cost
                            or existing_depth < next_depth
                        )
                    )
                    for existing_cost, existing_depth, existing_signature
                    in existing_paths
                ):
                    continue
                if len(equal_rank_paths) >= max_plans:
                    continue
                if next_state not in best_paths and len(best_paths) >= max_states:
                    if proposals:
                        return _successful_result(
                            goal_text, context, proposals, explored, "max_states"
                        )
                    return PlanResult(
                        goal_text, context, False, (), explored, "max_states"
                    )
                best_paths[next_state] = [
                    (existing_cost, existing_depth, existing_signature)
                    for existing_cost, existing_depth, existing_signature
                    in existing_paths
                    if not (
                        next_cost <= existing_cost
                        and next_depth <= existing_depth
                        and (next_cost < existing_cost or next_depth < existing_depth)
                    )
                ]
                best_paths[next_state].append(
                    (next_cost, next_depth, next_signature)
                )
                heapq.heappush(
                    frontier,
                    (next_cost, next(sequence), next_state, next_steps),
                )

    if proposals:
        return _successful_result(goal_text, context, proposals, explored)

    return PlanResult(
        goal_text,
        context,
        False,
        (),
        explored,
        (
            "max_cost"
            if reached_cost_limit
            else "max_depth"
            if reached_depth_limit
            else "no_plan"
        ),
    )


def _successful_result(
    goal: str,
    context: str | None,
    proposals: list[PlanOption],
    explored: int,
    stop_reason: str | None = None,
) -> PlanResult:
    primary, *alternatives = proposals
    return PlanResult(
        goal,
        context,
        True,
        primary.steps,
        explored,
        stop_reason,
        total_cost=primary.total_cost,
        alternatives=tuple(alternatives),
    )


def _path_signature(
    steps: tuple[PlannedStep, ...],
) -> tuple[tuple[str, tuple[tuple[str, str], ...]], ...]:
    return tuple((step.action, step.bindings) for step in steps)


def _ground_action(
    action: ActionSchema,
    state: frozenset[_Fact],
) -> tuple[dict[str, str], ...]:
    matches: list[dict[str, str]] = [{}]
    for precondition in action.preconditions:
        expanded = []
        for bindings in matches:
            for fact in sorted(state, key=lambda item: (item.predicate, item.arguments)):
                matched = _match(precondition, fact, bindings)
                if matched is not None:
                    expanded.append(matched)
        matches = _deduplicate_bindings(expanded)
        if not matches:
            return ()
    return tuple(matches)


def _deduplicate_bindings(
    bindings_list: list[dict[str, str]],
) -> list[dict[str, str]]:
    unique: dict[tuple[tuple[str, str], ...], dict[str, str]] = {}
    for bindings in bindings_list:
        unique[tuple(sorted(bindings.items()))] = bindings
    return list(unique.values())


def _match(
    pattern: PlanningPattern,
    fact: _Fact,
    bindings: dict[str, str],
) -> dict[str, str] | None:
    if pattern.predicate.casefold() != fact.predicate.casefold():
        return None
    if {role for role, _ in pattern.arguments} != {
        role for role, _ in fact.arguments
    }:
        return None
    result = dict(bindings)
    actual_arguments = dict(fact.arguments)
    for role, expected in pattern.arguments:
        actual = actual_arguments[role]
        if expected.startswith("?"):
            variable = expected[1:]
            previous = result.get(variable)
            if previous is not None and previous.casefold() != actual.casefold():
                return None
            result[variable] = actual
        elif expected.casefold() != actual.casefold():
            return None
    return result


def _instantiate(
    pattern: PlanningPattern,
    bindings: dict[str, str],
) -> _Fact:
    arguments = tuple(
        sorted(
            (
                role,
                bindings[value[1:]] if value.startswith("?") else value,
            )
            for role, value in pattern.arguments
        )
    )
    return _Fact(pattern.predicate, arguments)


def _matches_all(
    patterns: tuple[PlanningPattern, ...],
    state: frozenset[_Fact],
) -> bool:
    return all(
        any(_match(pattern, fact, {}) is not None for fact in state)
        for pattern in patterns
    )


def _render_pattern(
    pattern: PlanningPattern,
    bindings: dict[str, str],
) -> str:
    return _render_fact(_instantiate(pattern, bindings))


def _render_fact(fact: _Fact) -> str:
    args = dict(fact.arguments)
    rendered = f"({args['SUBJECT']} {fact.predicate} {args['OBJECT']}"
    for role, value in fact.arguments:
        if role in {"SUBJECT", "OBJECT"}:
            continue
        if role == "MODIFIER":
            rendered += f" MODIFIER={value}"
        else:
            rendered += f" FOURTH={role}:{value}"
    return rendered + ")"


def _referent_label(referent: object) -> str:
    return getattr(referent, "label", None) or str(getattr(referent, "id", referent))
