"""Explicit decision evaluation when action outcomes are uncertain.

Likelihoods are estimates supplied by a caller. This module does not infer
probabilities from missing evidence or convert a selected action into a fact.
A selected action is always marked as an uncertain choice.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math


def _finite_number(value: float, name: str) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise ValueError(f"{name} must be a finite number")


def _finite_probability(value: float, name: str) -> None:
    _finite_number(value, name)
    if not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be between 0 and 1")


class DecisionContext(str, Enum):
    """Declared environment in which an action is being considered.

    Context is supplied by the environment/runtime, not guessed from the
    action name. Only GAME currently permits an uninformed exploratory choice.
    """

    GAME = "GAME"
    REAL_WORLD = "REAL_WORLD"
    UNKNOWN = "UNKNOWN"

    @property
    def permits_uninformed_choice(self) -> bool:
        return self is DecisionContext.GAME


@dataclass(frozen=True)
class DecisionOutcome:
    """One possible outcome of an action and its estimated utility."""

    label: str
    probability: float
    utility: float

    def __post_init__(self) -> None:
        if not self.label.strip():
            raise ValueError("outcome label must not be empty")
        _finite_probability(self.probability, "outcome probability")
        _finite_number(self.utility, "outcome utility")


@dataclass(frozen=True)
class UncertainAction:
    """An action with an explicit outcome model and evidence basis."""

    action_id: str
    outcomes: tuple[DecisionOutcome, ...]
    estimate_basis: str

    def __post_init__(self) -> None:
        if not self.action_id.strip():
            raise ValueError("action ID must not be empty")
        if not self.estimate_basis.strip():
            raise ValueError("estimate basis must not be empty")
        if not self.outcomes:
            raise ValueError("an uncertain action needs at least one outcome")
        total = sum(item.probability for item in self.outcomes)
        if not math.isclose(total, 1.0, rel_tol=0.0, abs_tol=1e-9):
            raise ValueError(
                f"outcome probabilities must sum to 1.0; received {total:.12g}"
            )


@dataclass(frozen=True)
class UncertainDecisionPolicy:
    """Explicit risk tolerance for selecting among uncertain actions."""

    maximum_loss_probability: float = 1.0
    loss_probability_penalty: float = 0.0
    minimum_score: float | None = None
    tie_breaker: str = "abstain"

    def __post_init__(self) -> None:
        _finite_probability(
            self.maximum_loss_probability, "maximum loss probability"
        )
        _finite_number(self.loss_probability_penalty, "loss probability penalty")
        if self.loss_probability_penalty < 0:
            raise ValueError("loss probability penalty must be non-negative")
        if self.minimum_score is not None:
            _finite_number(self.minimum_score, "minimum score")
        if self.tie_breaker not in {"abstain", "stable_id"}:
            raise ValueError("tie_breaker must be abstain or stable_id")


@dataclass(frozen=True)
class UncertainActionAssessment:
    action: UncertainAction
    expected_utility: float
    loss_probability: float
    score: float
    eligible: bool


@dataclass(frozen=True)
class UncertainDecision:
    """Result of comparing uncertain actions; never a proof or fact."""

    assessments: tuple[UncertainActionAssessment, ...]
    selected: UncertainActionAssessment | None
    decision_kind: str
    stop_reason: str | None
    policy: UncertainDecisionPolicy
    explanation: str

    @property
    def selected_action(self) -> str | None:
        return None if self.selected is None else self.selected.action.action_id


def evaluate_uncertain_actions(
    actions: tuple[UncertainAction, ...],
    *,
    policy: UncertainDecisionPolicy = UncertainDecisionPolicy(),
) -> UncertainDecision:
    """Choose the highest-scoring eligible action using caller estimates.

    Expected utility is sum(probability * utility). Loss probability is the
    estimated probability of an outcome with negative utility. The score
    subtracts the policy's explicit loss-probability penalty.

    Exact top-score ties abstain rather than selecting arbitrarily. With the
    default policy, Eru is permitted to choose even when every action has
    some chance of a bad outcome.
    """
    if len({item.action_id for item in actions}) != len(actions):
        raise ValueError("uncertain action IDs must be unique")

    assessments = []
    for action in actions:
        expected = sum(
            outcome.probability * outcome.utility
            for outcome in action.outcomes
        )
        loss_probability = sum(
            outcome.probability
            for outcome in action.outcomes
            if outcome.utility < 0
        )
        score = expected - policy.loss_probability_penalty * loss_probability
        eligible = (
            loss_probability <= policy.maximum_loss_probability
            and (
                policy.minimum_score is None
                or score >= policy.minimum_score
            )
        )
        assessments.append(
            UncertainActionAssessment(
                action, expected, loss_probability, score, eligible
            )
        )

    ranked = tuple(sorted(
        assessments,
        key=lambda item: (-item.score, item.action.action_id),
    ))
    eligible = tuple(item for item in ranked if item.eligible)
    if not eligible:
        return UncertainDecision(
            ranked, None, "ABSTAIN", "no_action_meets_policy", policy,
            "No action satisfies the declared risk and score limits. "
            "No outcome has been asserted as fact.",
        )
    best_score = eligible[0].score
    tied = tuple(item for item in eligible if math.isclose(
        item.score, best_score, rel_tol=0.0, abs_tol=1e-12
    ))
    tie_note = ""
    if len(tied) > 1:
        if policy.tie_breaker == "abstain":
            return UncertainDecision(
                ranked, None, "ABSTAIN", "tied_best_options", policy,
                "The best eligible actions have equal scores. Eru abstains "
                "because the supplied criteria do not distinguish them.",
            )
        tie_note = (
            " Several actions tied; the configured stable-ID tie-breaker "
            "selected the first action ID. This tie-breaker is not evidence "
            "that the selected action is safer."
        )
    selected = tied[0]
    return UncertainDecision(
        ranked, selected, "UNCERTAIN_CHOICE", None, policy,
        (
            f"Eru selected {selected.action.action_id!r} by expected utility. "
            f"Estimated loss probability: {selected.loss_probability:.3f}. "
            "This is an uncertain decision based on supplied estimates, "
            "not a proven-safe action or a factual conclusion."
            + tie_note
        ),
    )
