"""Structured possibility exploration for ethical and practical decisions.

This layer organizes declared possibilities and principle impacts. It does not
invent likelihoods, calculate a universal moral score, or choose an action.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from eru.ethics.principles import MoralPrincipleRegistry, PrincipleStatus


class ImpactDirection(str, Enum):
    BENEFIT = "BENEFIT"
    HARM = "HARM"
    MIXED = "MIXED"
    UNKNOWN = "UNKNOWN"


class PrincipleEffect(str, Enum):
    SUPPORTS = "SUPPORTS"
    CONFLICTS = "CONFLICTS"
    UNCLEAR = "UNCLEAR"


@dataclass(frozen=True)
class PrincipleImpact:
    principle_id: str
    effect: PrincipleEffect
    basis: str

    def __post_init__(self) -> None:
        if not self.principle_id.strip() or not self.basis.strip():
            raise ValueError("principle impact requires an ID and basis")
        if not isinstance(self.effect, PrincipleEffect):
            raise TypeError("effect must be a PrincipleEffect")


@dataclass(frozen=True)
class Consequence:
    id: str
    description: str
    direction: ImpactDirection
    basis: str
    affected_parties: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    principle_impacts: tuple[PrincipleImpact, ...] = ()

    def __post_init__(self) -> None:
        for name in ("id", "description", "basis"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty text")
        if not isinstance(self.direction, ImpactDirection):
            raise TypeError("direction must be an ImpactDirection")
        for field_name in ("affected_parties", "evidence_ids"):
            values = tuple(getattr(self, field_name))
            if any(not isinstance(value, str) or not value.strip() for value in values):
                raise ValueError(f"{field_name} must contain non-empty strings")
            if len(values) != len(set(values)):
                raise ValueError(f"{field_name} must not contain duplicates")
            object.__setattr__(self, field_name, values)
        object.__setattr__(self, "principle_impacts", tuple(self.principle_impacts))


@dataclass(frozen=True)
class PossibleOutcome:
    id: str
    label: str
    description: str
    basis: str
    consequences: tuple[Consequence, ...]
    probability: float | None = None
    probability_basis: str | None = None

    def __post_init__(self) -> None:
        for name in ("id", "label", "description", "basis"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty text")
        if not self.consequences:
            raise ValueError("a possible outcome needs at least one consequence")
        if self.probability is not None:
            if isinstance(self.probability, bool) or not isinstance(self.probability, (int, float)):
                raise ValueError("probability must be a number or None")
            if not 0.0 <= self.probability <= 1.0:
                raise ValueError("probability must be between 0 and 1")
            if not self.probability_basis or not self.probability_basis.strip():
                raise ValueError("a supplied probability requires its basis")
        elif self.probability_basis is not None:
            raise ValueError("probability_basis requires a probability")
        object.__setattr__(self, "consequences", tuple(self.consequences))


@dataclass(frozen=True)
class ActionOption:
    id: str
    description: str
    possible_outcomes: tuple[PossibleOutcome, ...]

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.description.strip():
            raise ValueError("action option ID and description must be non-empty")
        if not self.possible_outcomes:
            raise ValueError("each action option needs at least one possible outcome")
        ids = [outcome.id for outcome in self.possible_outcomes]
        if len(ids) != len(set(ids)):
            raise ValueError("outcome IDs must be unique within an action option")
        object.__setattr__(self, "possible_outcomes", tuple(self.possible_outcomes))


@dataclass(frozen=True)
class DeliberationCase:
    id: str
    question: str
    known_facts: tuple[str, ...]
    unknowns: tuple[str, ...]
    options: tuple[ActionOption, ...]
    constraints: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.question.strip():
            raise ValueError("case ID and question must be non-empty")
        if not self.options:
            raise ValueError("deliberation requires at least one option")
        option_ids = [option.id for option in self.options]
        if len(option_ids) != len(set(option_ids)):
            raise ValueError("action option IDs must be unique")
        for name in ("known_facts", "unknowns", "constraints"):
            values = tuple(getattr(self, name))
            if any(not isinstance(value, str) or not value.strip() for value in values):
                raise ValueError(f"{name} must contain non-empty strings")
            object.__setattr__(self, name, values)
        object.__setattr__(self, "options", tuple(self.options))


@dataclass(frozen=True)
class PrincipleConflict:
    option_id: str
    outcome_id: str
    supporting_principle_id: str
    conflicting_principle_id: str


@dataclass(frozen=True)
class OptionReview:
    option_id: str
    outcome_count: int
    approved_principle_impacts: tuple[PrincipleImpact, ...]
    provisional_principle_impacts: tuple[PrincipleImpact, ...]
    inactive_principle_impacts: tuple[PrincipleImpact, ...]
    unresolved_impacts: int
    harm_consequences: int
    conflicts: tuple[PrincipleConflict, ...]


@dataclass(frozen=True)
class DeliberationReport:
    case_id: str
    reviews: tuple[OptionReview, ...]
    conflicts: tuple[PrincipleConflict, ...]
    selected_option_id: None
    conclusion: str


class DeliberationEngine:
    """Review supplied alternatives without silently ranking or selecting them."""

    def evaluate(
        self, case: DeliberationCase, principles: MoralPrincipleRegistry,
    ) -> DeliberationReport:
        reviews: list[OptionReview] = []
        all_conflicts: list[PrincipleConflict] = []
        for option in case.options:
            approved: list[PrincipleImpact] = []
            provisional: list[PrincipleImpact] = []
            inactive: list[PrincipleImpact] = []
            unresolved = 0
            harms = 0
            conflicts: list[PrincipleConflict] = []
            for outcome in option.possible_outcomes:
                supporting: list[str] = []
                conflicting: list[str] = []
                for consequence in outcome.consequences:
                    if consequence.direction is ImpactDirection.HARM:
                        harms += 1
                    for impact in consequence.principle_impacts:
                        principle = principles.get(impact.principle_id)
                        if impact.effect is PrincipleEffect.UNCLEAR:
                            unresolved += 1
                        if principle.status is PrincipleStatus.APPROVED:
                            approved.append(impact)
                            if impact.effect is PrincipleEffect.SUPPORTS:
                                supporting.append(principle.id)
                            elif impact.effect is PrincipleEffect.CONFLICTS:
                                conflicting.append(principle.id)
                        elif principle.status is PrincipleStatus.PROPOSED:
                            provisional.append(impact)
                        else:
                            inactive.append(impact)
                for supporting_id in sorted(set(supporting)):
                    for conflicting_id in sorted(set(conflicting)):
                        if supporting_id != conflicting_id:
                            conflicts.append(PrincipleConflict(
                                option.id, outcome.id, supporting_id, conflicting_id
                            ))
            review = OptionReview(
                option.id, len(option.possible_outcomes), tuple(approved),
                tuple(provisional), tuple(inactive), unresolved, harms, tuple(conflicts),
            )
            reviews.append(review)
            all_conflicts.extend(conflicts)

        return DeliberationReport(
            case.id, tuple(reviews), tuple(all_conflicts), None,
            "Possibilities were organized and compared against approved principles. "
            "No option was selected: likelihoods, values, missing information, "
            "and unresolved conflicts require explicit human review.",
        )


def possibilities_from_scenario_run(run: object) -> tuple[PossibleOutcome, ...]:
    """Adapt ScenarioReasoner leaves into qualitative possibilities.

    Scenario leaves are hypothetical states. This adapter assigns no probability
    and never converts a scenario into an observed fact.
    """
    leaves = getattr(run, "leaves", None)
    if leaves is None:
        raise TypeError("run must expose ScenarioRun.leaves")
    outcomes: list[PossibleOutcome] = []
    for index, node in enumerate(leaves):
        facts = getattr(getattr(node, "state", None), "facts", ())
        rendered = tuple(
            f"{fact.predicate}({', '.join(f'{role}={value}' for role, value in fact.arguments)})"
            for fact in facts
        )
        description = "; ".join(rendered) if rendered else "No represented facts in this branch."
        label = getattr(node, "outcome", None) or getattr(
            getattr(node, "status", None), "value", "hypothetical_leaf"
        )
        basis = getattr(node, "outcome_basis", None) or (
            "Qualitative leaf from the bounded ScenarioReasoner exploration."
        )
        outcomes.append(PossibleOutcome(
            id=f"scenario-leaf-{index + 1}", label=str(label),
            description=description, basis=str(basis),
            consequences=(Consequence(
                id=f"scenario-consequence-{index + 1}",
                description=description, direction=ImpactDirection.UNKNOWN,
                basis="Scenario state is hypothetical; normative impact has not been assessed.",
            ),),
        ))
    return tuple(outcomes)
