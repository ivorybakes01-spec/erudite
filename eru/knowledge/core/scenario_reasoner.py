"""Bounded branching simulation and counterfactual reasoning.

Scenarios are isolated hypothetical states. They never mutate SemanticCore or
promote predicted effects to observations. Outcomes are alternatives declared
by an environment/model; this module does not invent probabilities.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from itertools import count

from eru.knowledge.core.planning import ActionSchema, PlanningPattern
from eru.knowledge.core.semantic_core import (
    Polarity,
    PropositionAssessment,
    Quantification,
    Scope,
)
from eru.knowledge.core.triple_reasoner import TripleReasoner


class ScenarioChangeKind(str, Enum):
    ADD = "ADD"
    REMOVE = "REMOVE"


class ScenarioStatus(str, Enum):
    EXPANDED = "EXPANDED"
    GOAL_REACHED = "GOAL_REACHED"
    DEAD_END = "DEAD_END"
    DEPTH_LIMIT = "DEPTH_LIMIT"
    CYCLE = "CYCLE"
    SCENARIO_LIMIT = "SCENARIO_LIMIT"


@dataclass(frozen=True)
class ScenarioFact:
    """One grounded fact in a hypothetical state."""

    predicate: str
    arguments: tuple[tuple[str, str], ...]

    def __post_init__(self) -> None:
        if not self.predicate.strip():
            raise ValueError("scenario fact predicate must not be empty")
        roles = tuple(role for role, _ in self.arguments)
        if len(roles) != len(set(roles)):
            raise ValueError("scenario fact roles must be unique")
        if not roles or "SUBJECT" not in roles or "OBJECT" not in roles:
            raise ValueError("scenario facts require SUBJECT and OBJECT roles")
        if any(not role.strip() or not value.strip() for role, value in self.arguments):
            raise ValueError("scenario fact roles and values must not be empty")
        object.__setattr__(self, "arguments", tuple(sorted(self.arguments)))

    @classmethod
    def from_pattern(cls, pattern: PlanningPattern) -> "ScenarioFact":
        if pattern.variables:
            raise ValueError("scenario facts must be fully grounded")
        return cls(pattern.predicate, tuple(sorted(pattern.arguments)))

    def as_pattern(self) -> PlanningPattern:
        return PlanningPattern(self.predicate, self.arguments)


@dataclass(frozen=True)
class ScenarioState:
    """Immutable set-like snapshot used only inside a hypothetical branch."""

    facts: tuple[ScenarioFact, ...]

    def __post_init__(self) -> None:
        if len(set(self.facts)) != len(self.facts):
            raise ValueError("scenario state cannot contain duplicate facts")
        object.__setattr__(
            self, "facts",
            tuple(sorted(self.facts, key=lambda fact: (fact.predicate, fact.arguments))),
        )

    @classmethod
    def from_patterns(
        cls, patterns: tuple[PlanningPattern, ...]
    ) -> "ScenarioState":
        return cls(tuple(ScenarioFact.from_pattern(item) for item in patterns))

    @classmethod
    def from_reasoner(
        cls,
        reasoner: TripleReasoner,
        *,
        context: str | None = None,
    ) -> "ScenarioState":
        """Snapshot only directly supported, positive individual facts.

        Context matching is exact: None means unscoped facts only. Observations,
        hypotheses, challenged claims, inferred claims, quantified statements,
        and non-positive propositions are not silently treated as world state.
        """
        core = reasoner.core
        facts = []
        for proposition in reasoner.triples():
            if proposition.context != context:
                continue
            if (
                proposition.polarity is not Polarity.POSITIVE
                or proposition.scope is not Scope.INDIVIDUAL
                or proposition.quantification is not Quantification.NONE
                or core.assessment_for(proposition.id)
                is not PropositionAssessment.SUPPORTED
            ):
                continue
            arguments = []
            for argument in proposition.arguments:
                referent = core.resolve_referent(argument.referent)
                label = getattr(referent, "label", None)
                if not isinstance(label, str) or not label.strip():
                    arguments = []
                    break
                arguments.append((argument.role, label))
            if arguments and {"SUBJECT", "OBJECT"}.issubset(
                {role for role, _ in arguments}
            ):
                facts.append(
                    ScenarioFact(proposition.predicate, tuple(arguments))
                )
        return cls(tuple(facts))

    def contains(self, pattern: PlanningPattern) -> bool:
        if pattern.variables:
            raise ValueError("goal patterns must be fully grounded")
        expected = ScenarioFact.from_pattern(pattern)
        return any(_same_fact(fact, expected) for fact in self.facts)


@dataclass(frozen=True)
class ScenarioOutcome:
    """One explicitly declared possible result of an action.

    This is a qualitative alternative, not a probability estimate.
    """

    label: str
    basis: str
    add_effects: tuple[PlanningPattern, ...] = ()
    delete_effects: tuple[PlanningPattern, ...] = ()

    def __post_init__(self) -> None:
        if not self.label.strip():
            raise ValueError("scenario outcome label must not be empty")
        if not self.basis.strip():
            raise ValueError("scenario outcome basis must not be empty")
        if set(self.add_effects) & set(self.delete_effects):
            raise ValueError("an outcome cannot add and delete the same effect")

    def to_dict(self) -> dict[str, object]:
        return {
            "label": self.label,
            "basis": self.basis,
            "add_effects": [_encode_pattern(item) for item in self.add_effects],
            "delete_effects": [_encode_pattern(item) for item in self.delete_effects],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "ScenarioOutcome":
        if not isinstance(payload, dict):
            raise TypeError("scenario outcome snapshot must be an object")
        raw_add = payload.get("add_effects", [])
        raw_delete = payload.get("delete_effects", [])
        if not isinstance(raw_add, list) or not isinstance(raw_delete, list):
            raise TypeError("scenario outcome effects must be lists")
        return cls(
            str(payload.get("label", "")),
            str(payload.get("basis", "")),
            tuple(_decode_pattern(item) for item in raw_add),
            tuple(_decode_pattern(item) for item in raw_delete),
        )


@dataclass(frozen=True)
class ScenarioAction:
    """An action with explicit preconditions and one or more possible outcomes."""

    name: str
    preconditions: tuple[PlanningPattern, ...]
    outcomes: tuple[ScenarioOutcome, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "preconditions": [_encode_pattern(item) for item in self.preconditions],
            "outcomes": [item.to_dict() for item in self.outcomes],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "ScenarioAction":
        if not isinstance(payload, dict):
            raise TypeError("scenario action snapshot must be an object")
        raw_preconditions = payload.get("preconditions")
        raw_outcomes = payload.get("outcomes")
        if not isinstance(raw_preconditions, list) or not isinstance(raw_outcomes, list):
            raise TypeError("scenario action preconditions and outcomes must be lists")
        return cls(
            str(payload.get("name", "")),
            tuple(_decode_pattern(item) for item in raw_preconditions),
            tuple(ScenarioOutcome.from_dict(item) for item in raw_outcomes),
        )

    @classmethod
    def from_action_schema(cls, action: ActionSchema) -> "ScenarioAction":
        """Adapt one registered deterministic planning action into a scenario action.

        Exactly one declared-effects outcome is created. Failure modes and
        probabilities are not invented; callers needing alternatives must supply
        an explicit ScenarioAction with multiple ScenarioOutcome records.
        """
        return cls(
            action.name,
            action.preconditions,
            (
                ScenarioOutcome(
                    "declared_effects",
                    f"registered deterministic action schema: {action.name}",
                    action.effects,
                    action.delete_effects,
                ),
            ),
        )

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("scenario action name must not be empty")
        if not self.preconditions:
            raise ValueError("scenario action requires preconditions")
        if not self.outcomes:
            raise ValueError("scenario action requires at least one outcome")
        bound = frozenset().union(*(item.variables for item in self.preconditions))
        for outcome in self.outcomes:
            unbound = frozenset().union(
                *(item.variables for item in (*outcome.add_effects, *outcome.delete_effects))
            ) - bound
            if unbound:
                raise ValueError(
                    "scenario outcome contains variables not bound by preconditions: "
                    + ", ".join(sorted(unbound))
                )


@dataclass(frozen=True)
class ScenarioChange:
    """A deliberate alteration to the starting state for a counterfactual."""

    kind: ScenarioChangeKind
    fact: PlanningPattern
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ScenarioChangeKind):
            raise TypeError("counterfactual change kind must be ScenarioChangeKind")
        if self.fact.variables:
            raise ValueError("counterfactual changes must be fully grounded")
        if not self.reason.strip():
            raise ValueError("counterfactual change requires a reason")


@dataclass(frozen=True)
class ScenarioNode:
    id: str
    parent_id: str | None
    depth: int
    state: ScenarioState
    action: str | None
    bindings: tuple[tuple[str, str], ...]
    outcome: str | None
    outcome_basis: str | None
    status: ScenarioStatus
    goal_satisfied: bool | None


@dataclass(frozen=True)
class ScenarioRun:
    """Complete bounded exploration, including explicit truncation information."""

    kind: str
    initial_state: ScenarioState
    starting_state: ScenarioState
    changes: tuple[ScenarioChange, ...]
    nodes: tuple[ScenarioNode, ...]
    max_depth: int
    max_scenarios: int
    truncated: bool
    stop_reason: str | None

    @property
    def leaves(self) -> tuple[ScenarioNode, ...]:
        parents = {node.parent_id for node in self.nodes if node.parent_id is not None}
        return tuple(node for node in self.nodes if node.id not in parents)

    @property
    def successful_nodes(self) -> tuple[ScenarioNode, ...]:
        return tuple(node for node in self.nodes if node.goal_satisfied is True)


class ScenarioReasoner:
    """Explore declared hypothetical action outcomes without mutating knowledge."""

    def simulate(
        self,
        initial_state: ScenarioState,
        actions: tuple[ScenarioAction, ...],
        *,
        goal: PlanningPattern | None = None,
        max_depth: int = 4,
        max_scenarios: int = 256,
    ) -> ScenarioRun:
        return self._run(
            initial_state, actions, goal=goal, max_depth=max_depth,
            max_scenarios=max_scenarios, kind="FORWARD", changes=(),
        )

    def simulate_counterfactual(
        self,
        initial_state: ScenarioState,
        changes: tuple[ScenarioChange, ...],
        actions: tuple[ScenarioAction, ...],
        *,
        goal: PlanningPattern | None = None,
        max_depth: int = 4,
        max_scenarios: int = 256,
    ) -> ScenarioRun:
        """Explore futures from an explicitly modified copy of the starting state."""
        modified = _apply_changes(initial_state, changes)
        return self._run(
            initial_state, actions, goal=goal, max_depth=max_depth,
            max_scenarios=max_scenarios, kind="COUNTERFACTUAL", changes=changes,
            starting_state=modified,
        )

    def _run(
        self,
        initial_state: ScenarioState,
        actions: tuple[ScenarioAction, ...],
        *,
        goal: PlanningPattern | None,
        max_depth: int,
        max_scenarios: int,
        kind: str,
        changes: tuple[ScenarioChange, ...],
        starting_state: ScenarioState | None = None,
    ) -> ScenarioRun:
        if max_depth < 0:
            raise ValueError("maximum scenario depth must be non-negative")
        if isinstance(max_scenarios, bool) or not isinstance(max_scenarios, int) or max_scenarios < 1:
            raise ValueError("maximum scenario count must be a positive integer")
        if goal is not None and goal.variables:
            raise ValueError("scenario goal must be fully grounded")

        start = starting_state or initial_state
        sequence = count()
        root_id = f"S{next(sequence)}"
        root_goal = None if goal is None else start.contains(goal)
        root_status = (
            ScenarioStatus.GOAL_REACHED if root_goal
            else ScenarioStatus.DEPTH_LIMIT if max_depth == 0
            else ScenarioStatus.EXPANDED
        )
        nodes = [ScenarioNode(
            root_id, None, 0, start, None, (), None, None, root_status, root_goal
        )]
        # Each frontier item carries its ancestor state signatures for cycle detection.
        frontier = [(root_id, start, 0, frozenset({_state_signature(start)}))]
        truncated = False
        stop_reason = None

        while frontier:
            parent_id, state, depth, ancestors = frontier.pop(0)
            parent = next(node for node in nodes if node.id == parent_id)
            if parent.status is not ScenarioStatus.EXPANDED:
                continue
            applicable = []
            for action in actions:
                for bindings in _ground_preconditions(action.preconditions, state):
                    applicable.append((action, bindings))
            if not applicable:
                _replace_node_status(nodes, parent_id, ScenarioStatus.DEAD_END)
                continue
            if depth >= max_depth:
                _replace_node_status(nodes, parent_id, ScenarioStatus.DEPTH_LIMIT)
                continue

            for action, bindings in applicable:
                for outcome in action.outcomes:
                    next_state = _apply_outcome(state, outcome, bindings)
                    signature = _state_signature(next_state)
                    child_id = f"S{next(sequence)}"
                    goal_satisfied = None if goal is None else next_state.contains(goal)
                    if goal_satisfied:
                        status = ScenarioStatus.GOAL_REACHED
                    elif signature in ancestors:
                        status = ScenarioStatus.CYCLE
                    elif len(nodes) >= max_scenarios:
                        truncated = True
                        stop_reason = "max_scenarios"
                        break
                    elif depth + 1 >= max_depth:
                        status = ScenarioStatus.DEPTH_LIMIT
                    else:
                        status = ScenarioStatus.EXPANDED
                    if len(nodes) >= max_scenarios:
                        truncated = True
                        stop_reason = "max_scenarios"
                        break
                    child = ScenarioNode(
                        child_id, parent_id, depth + 1, next_state, action.name,
                        tuple(sorted(bindings.items())), outcome.label, outcome.basis,
                        status, goal_satisfied,
                    )
                    nodes.append(child)
                    if status is ScenarioStatus.EXPANDED:
                        frontier.append((child_id, next_state, depth + 1, ancestors | {signature}))
                if truncated:
                    break
            if truncated:
                _replace_node_status(nodes, parent_id, ScenarioStatus.SCENARIO_LIMIT)
                break
            _replace_node_status(nodes, parent_id, ScenarioStatus.EXPANDED)

        if truncated:
            for index, node in enumerate(nodes):
                if node.status is ScenarioStatus.EXPANDED:
                    nodes[index] = ScenarioNode(
                        node.id, node.parent_id, node.depth, node.state,
                        node.action, node.bindings, node.outcome, node.outcome_basis,
                        ScenarioStatus.SCENARIO_LIMIT, node.goal_satisfied,
                    )

        return ScenarioRun(
            kind, initial_state, start, changes, tuple(nodes), max_depth,
            max_scenarios, truncated, stop_reason,
        )


def _same_fact(first: ScenarioFact, second: ScenarioFact) -> bool:
    return first.predicate.casefold() == second.predicate.casefold() and first.arguments == second.arguments


def _state_signature(state: ScenarioState) -> frozenset[ScenarioFact]:
    return frozenset(state.facts)


def _match_pattern(
    pattern: PlanningPattern,
    fact: ScenarioFact,
    bindings: dict[str, str],
) -> dict[str, str] | None:
    if pattern.predicate.casefold() != fact.predicate.casefold():
        return None
    if {role for role, _ in pattern.arguments} != {role for role, _ in fact.arguments}:
        return None
    result = dict(bindings)
    values = dict(fact.arguments)
    for role, expected in pattern.arguments:
        actual = values[role]
        if expected.startswith("?"):
            variable = expected[1:]
            if variable in result and result[variable] != actual:
                return None
            result[variable] = actual
        elif expected != actual:
            return None
    return result


def _ground_preconditions(
    preconditions: tuple[PlanningPattern, ...],
    state: ScenarioState,
) -> tuple[dict[str, str], ...]:
    matches = [{}]
    for pattern in preconditions:
        expanded = []
        for binding in matches:
            for fact in state.facts:
                matched = _match_pattern(pattern, fact, binding)
                if matched is not None:
                    expanded.append(matched)
        unique = {tuple(sorted(item.items())): item for item in expanded}
        matches = list(unique.values())
        if not matches:
            return ()
    return tuple(matches)


def _instantiate(pattern: PlanningPattern, bindings: dict[str, str]) -> ScenarioFact:
    arguments = []
    for role, value in pattern.arguments:
        if value.startswith("?"):
            variable = value[1:]
            if variable not in bindings:
                raise ValueError(f"unbound scenario variable: {value}")
            value = bindings[variable]
        arguments.append((role, value))
    return ScenarioFact(pattern.predicate, tuple(sorted(arguments)))


def _apply_outcome(
    state: ScenarioState,
    outcome: ScenarioOutcome,
    bindings: dict[str, str],
) -> ScenarioState:
    deleted = {_instantiate(item, bindings) for item in outcome.delete_effects}
    added = {_instantiate(item, bindings) for item in outcome.add_effects}
    remaining = {fact for fact in state.facts if not any(_same_fact(fact, item) for item in deleted)}
    remaining.update(added)
    return ScenarioState(tuple(remaining))


def _apply_changes(
    initial: ScenarioState,
    changes: tuple[ScenarioChange, ...],
) -> ScenarioState:
    facts = list(initial.facts)
    for change in changes:
        fact = ScenarioFact.from_pattern(change.fact)
        matches = [item for item in facts if _same_fact(item, fact)]
        if change.kind is ScenarioChangeKind.ADD:
            if not matches:
                facts.append(fact)
        elif not matches:
            raise ValueError("counterfactual REMOVE change refers to a fact absent from the initial state")
        else:
            facts = [item for item in facts if not _same_fact(item, fact)]
    return ScenarioState(tuple(facts))


def _replace_node_status(
    nodes: list[ScenarioNode], node_id: str, status: ScenarioStatus
) -> None:
    for index, node in enumerate(nodes):
        if node.id == node_id:
            nodes[index] = ScenarioNode(
                node.id, node.parent_id, node.depth, node.state, node.action,
                node.bindings, node.outcome, node.outcome_basis, status,
                node.goal_satisfied,
            )
            return


def _encode_pattern(pattern: PlanningPattern) -> dict[str, object]:
    return {
        "predicate": pattern.predicate,
        "arguments": [list(argument) for argument in pattern.arguments],
    }


def _decode_pattern(raw: object) -> PlanningPattern:
    if not isinstance(raw, dict):
        raise TypeError("scenario pattern snapshot must be an object")
    arguments = raw.get("arguments")
    if not isinstance(arguments, list):
        raise TypeError("scenario pattern arguments must be a list")
    try:
        decoded = tuple((str(item[0]), str(item[1])) for item in arguments)
    except (IndexError, TypeError) as error:
        raise TypeError("scenario pattern arguments must contain role/value pairs") from error
    return PlanningPattern(str(raw.get("predicate", "")), decoded)
