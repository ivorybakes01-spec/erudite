"""Ethical gate coordinating possibility review and uncertain action selection.

This is a decision boundary, not a moral scoring model. It only evaluates
possibilities and principle impacts explicitly supplied by callers. It never
changes knowledge, executes an action, or invents missing outcomes.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from eru.ethics.deliberation import (
    DeliberationCase,
    DeliberationEngine,
    DeliberationReport,
    ImpactDirection,
)
from eru.ethics.principles import MoralPrincipleRegistry
from eru.knowledge.core.uncertain_decisions import (
    DecisionContext,
    UncertainAction,
    UncertainDecision,
    UncertainDecisionPolicy,
    evaluate_uncertain_actions,
)


class EthicalDecisionStatus(str, Enum):
    DECIDED = "DECIDED"
    ABSTAINED = "ABSTAINED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"


@dataclass(frozen=True)
class EthicalDecisionResult:
    status: EthicalDecisionStatus
    deliberation: DeliberationReport
    decision: UncertainDecision | None
    blockers: tuple[str, ...]
    warnings: tuple[str, ...]
    context: DecisionContext
    knowledge_mutated: bool = False

    @property
    def selected_action(self) -> str | None:
        if self.decision is None:
            return None
        return self.decision.selected_action


class EthicalDecisionCoordinator:
    """Require explicit ethical review before selecting among candidate actions.

    REAL_WORLD decisions require an explicit completeness declaration, at least
    one user-approved principle, and no unresolved scenario unknowns or
    unknown-direction consequences. GAME decisions may proceed with declared
    uncertainty, matching the existing DecisionContext policy, but principle
    conflicts and incomplete ethical assessment still require review.
    """

    def __init__(self, engine: DeliberationEngine | None = None) -> None:
        self.engine = engine or DeliberationEngine()

    def decide(
        self,
        case: DeliberationCase,
        principles: MoralPrincipleRegistry,
        actions: tuple[UncertainAction, ...],
        *,
        context: DecisionContext,
        ethical_assessment_complete: bool,
        policy: UncertainDecisionPolicy = UncertainDecisionPolicy(),
    ) -> EthicalDecisionResult:
        if not isinstance(context, DecisionContext):
            raise TypeError("context must be an explicit DecisionContext")
        if not isinstance(ethical_assessment_complete, bool):
            raise TypeError("ethical_assessment_complete must be a bool")
        actions = tuple(actions)
        action_ids = tuple(action.action_id for action in actions)
        option_ids = tuple(option.id for option in case.options)
        if len(action_ids) != len(set(action_ids)):
            raise ValueError("uncertain action IDs must be unique")
        if set(action_ids) != set(option_ids):
            raise ValueError(
                "uncertain action IDs must exactly match deliberation option IDs"
            )
        for option in case.options:
            action = next(item for item in actions if item.action_id == option.id)
            if len(action.outcomes) != len(option.possible_outcomes):
                raise ValueError(
                    f"outcome count mismatch for action {option.id!r}"
                )
            for estimated, possibility in zip(action.outcomes, option.possible_outcomes):
                if estimated.label != possibility.label:
                    raise ValueError(
                        f"outcome label mismatch for action {option.id!r}"
                    )
                if (
                    possibility.probability is not None
                    and abs(estimated.probability - possibility.probability) > 1e-9
                ):
                    raise ValueError(
                        f"probability mismatch for action {option.id!r}; "
                        "the decision estimate must match the declared possibility"
                    )

        report = self.engine.evaluate(case, principles)
        blockers: list[str] = []
        warnings: list[str] = []

        if not ethical_assessment_complete:
            blockers.append(
                "The caller has not declared the ethical impact assessment complete."
            )
        if report.conflicts:
            blockers.append(
                f"{len(report.conflicts)} conflict(s) between approved principles need review."
            )
        if case.constraints:
            blockers.append(
                "Declared case constraints are not yet interpreted by a typed constraint policy; review them before deciding."
            )
        harm_count = sum(review.harm_consequences for review in report.reviews)
        if harm_count:
            blockers.append(
                f"{harm_count} potential harm consequence(s) were declared; no approved harm-justification policy has resolved them."
            )
        provisional_count = sum(
            len(review.provisional_principle_impacts) for review in report.reviews
        )
        if provisional_count:
            warnings.append(
                f"{provisional_count} impact(s) refer to proposed, not user-approved, principles; they are disclosed but not treated as binding."
            )
        unresolved = sum(review.unresolved_impacts for review in report.reviews)
        if unresolved:
            blockers.append(
                f"{unresolved} principle impact(s) remain unclear."
            )
        if context is DecisionContext.REAL_WORLD:
            if not principles.approved():
                blockers.append(
                    "No user-approved moral principles are active for this real-world decision."
                )
            if case.unknowns:
                blockers.append(
                    "Material unknowns remain; investigate or clarify before deciding."
                )
            unknown_directions = sum(
                consequence.direction is ImpactDirection.UNKNOWN
                for option in case.options
                for outcome in option.possible_outcomes
                for consequence in outcome.consequences
            )
            if unknown_directions:
                blockers.append(
                    f"{unknown_directions} consequence direction(s) are unknown."
                )
        elif context is DecisionContext.UNKNOWN:
            blockers.append(
                "The decision context is unknown; Eru cannot assume this is a game."
            )
        else:
            if case.unknowns:
                warnings.append(
                    "The game decision contains declared unknowns; exploratory choice is permitted by context."
                )
            if any(
                consequence.direction is ImpactDirection.UNKNOWN
                for option in case.options
                for outcome in option.possible_outcomes
                for consequence in outcome.consequences
            ):
                warnings.append(
                    "Some hypothetical consequence directions remain unknown."
                )

        if blockers:
            return EthicalDecisionResult(
                EthicalDecisionStatus.REVIEW_REQUIRED,
                report,
                None,
                tuple(blockers),
                tuple(warnings),
                context,
            )

        decision = evaluate_uncertain_actions(actions, policy=policy)
        status = (
            EthicalDecisionStatus.DECIDED
            if decision.selected is not None
            else EthicalDecisionStatus.ABSTAINED
        )
        return EthicalDecisionResult(
            status,
            report,
            decision,
            (),
            tuple(warnings),
            context,
        )
