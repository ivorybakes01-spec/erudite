"""Evidence-gated agency orchestration over the persistent AgencyLedger.

The coordinator connects existing agency records to the live SemanticCore.
It validates provenance at the point of use, treats disagreement as review
rather than override, and makes consequence checks mandatory before an action
can be recommended. It never executes an action or creates semantic evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Callable, Iterable, Mapping
from uuid import uuid4

from eru.knowledge.core.agency import (
    AgencyDecision,
    AgencyLedger,
    AssumptionChallenge,
    CuriosityInformationRequest,
    CuriosityInformationResult,
    CuriosityProposal,
    CorrectionCandidate,
    Disagreement,
    SelfEvaluation,
)
from eru.knowledge.core.semantic_core import (
    EvidenceId,
    EvidenceStance,
    Proposition,
    PropositionAssessment,
    PropositionId,
    Polarity,
)
from eru.knowledge.core.uncertain_decisions import (
    DecisionContext,
    UncertainAction,
    UncertainDecisionPolicy,
)


class ConsequenceLevel(IntEnum):
    """Declared consequence severity; supplied by a trusted environment."""

    LOW = 0
    MODERATE = 1
    HIGH = 2
    CRITICAL = 3


@dataclass(frozen=True)
class EvidenceReview:
    """A point-in-time audit of evidence references against SemanticCore."""

    proposition_id: str
    evidence_ids: tuple[str, ...]
    assessment: PropositionAssessment
    active_supporting_evidence: tuple[str, ...]
    accepted: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class MistakeSignalReview:
    """Current evidence review of an observed prediction/outcome mismatch."""

    signal_id: str
    decision_id: str
    expected_outcome: str
    observed_outcome: str
    evidence_ids: tuple[str, ...]
    evidence_current: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class ActionPreflight:
    """Consequence and authority gate; a recommendation is not execution."""

    decision_id: str
    action_id: str
    context: DecisionContext
    consequence: ConsequenceLevel
    reversible: bool
    human_authorized: bool
    evidence_reviews: tuple[EvidenceReview, ...]
    blockers: tuple[str, ...]
    decision: AgencyDecision

    @property
    def may_request_execution(self) -> bool:
        return not self.blockers and self.decision.assessment.selected_action == self.action_id



@dataclass(frozen=True)
class ActionDeliberationSpec:
    """Trusted action model and evidence basis supplied by an environment."""

    model: UncertainAction
    context: DecisionContext
    consequence: ConsequenceLevel
    reversible: bool
    human_authorized: bool
    evidence_basis: tuple[tuple[str, tuple[str, ...]], ...]
    policy: UncertainDecisionPolicy


class AgencyActionGuard:
    """Adapt AgencyCoordinator preflight into an environment ActionGuard.

    The provider must construct a fresh action model and current evidence basis
    from each immediately observed action/state pair. The coordinator persists
    every preflight. This callable only returns a boolean authorization result;
    it never executes the action.
    """

    def __init__(
        self,
        coordinator: "AgencyCoordinator",
        spec_provider: Callable[[str, Mapping[str, str]], ActionDeliberationSpec],
    ) -> None:
        if not isinstance(coordinator, AgencyCoordinator):
            raise TypeError("coordinator must be an AgencyCoordinator")
        if not callable(spec_provider):
            raise TypeError("spec_provider must be callable")
        self.coordinator = coordinator
        self.spec_provider = spec_provider
        self.last_preflight: ActionPreflight | None = None

    def __call__(self, action_id: str, state: Mapping[str, str]) -> bool:
        spec = self.spec_provider(action_id, dict(state))
        if not isinstance(spec, ActionDeliberationSpec):
            raise TypeError("spec_provider must return ActionDeliberationSpec")
        if spec.model.action_id != action_id:
            raise ValueError("action model ID does not match the requested action")
        self.last_preflight = self.coordinator.preflight_action(
            f"AGENCY_PREFLIGHT_{uuid4().hex.upper()}",
            spec.model,
            context=spec.context,
            consequence=spec.consequence,
            reversible=spec.reversible,
            human_authorized=spec.human_authorized,
            evidence_basis=spec.evidence_basis,
            policy=spec.policy,
        )
        return self.last_preflight.may_request_execution


def _unique_text(values: Iterable[str], name: str, *, required: bool) -> tuple[str, ...]:
    result = tuple(values)
    if required and not result:
        raise ValueError(f"{name} must contain at least one reference")
    if any(not isinstance(value, str) or not value.strip() for value in result):
        raise ValueError(f"{name} must contain only non-empty strings")
    if len(result) != len(set(result)):
        raise ValueError(f"{name} must not contain duplicates")
    return tuple(value.strip() for value in result)


def _is_exact_opposition(left: Proposition, right: Proposition) -> bool:
    """Whether two propositions express the same statement with opposite polarity."""
    return (
        left.predicate.casefold() == right.predicate.casefold()
        and left.arguments == right.arguments
        and left.scope is right.scope
        and left.quantification is right.quantification
        and left.context == right.context
        and left.data == right.data
        and left.polarity is not right.polarity
    )


class AgencyCoordinator:
    """Evidence-aware agency facade bound to one DeveloperInterface and ledger.

    Evidence is revalidated on every call, so withdrawn evidence cannot
    continue authorizing an old assumption challenge or action preflight.
    """

    def __init__(self, interface: object, ledger: AgencyLedger) -> None:
        from eru.dev.interface import DeveloperInterface

        if not isinstance(interface, DeveloperInterface):
            raise TypeError("interface must be a DeveloperInterface")
        if not isinstance(ledger, AgencyLedger):
            raise TypeError("ledger must be an AgencyLedger")
        self.interface = interface
        self.ledger = ledger

    def prioritized_objectives(self):
        """Return active persistent objectives in explicit priority order."""
        return self.ledger.prioritized_objectives()

    def plan_objective(
        self,
        objective_id: str,
        *,
        max_depth: int = 8,
        max_states: int = 2_000,
        max_cost: float | None = None,
        max_plans: int = 1,
    ):
        """Plan one active objective through the existing DeveloperInterface planner."""
        objective = self.ledger.get_objective(objective_id)
        from eru.knowledge.core.agency import ObjectiveStatus

        if objective.status is not ObjectiveStatus.ACTIVE:
            raise ValueError("only active objectives can be planned")
        if objective.pattern is None:
            raise ValueError("objective has no grounded planning pattern")
        return self.interface.plan(
            objective.pattern,
            context=objective.context,
            max_depth=max_depth,
            max_states=max_states,
            max_cost=max_cost,
            max_plans=max_plans,
        )

    def inspect_reasoning(self, proposition_id: str):
        """Connect agency self-review to the existing proof and error-analysis service."""
        return self.interface.introspect_proposition(proposition_id)

    def review_feedback(self, feedback: object):
        """Run the existing correction-diagnosis workflow on recorded feedback."""
        from eru.knowledge.core.reasoning_controller import ReasoningController

        return ReasoningController(self.interface).review_feedback(feedback)

    @property
    def core(self):
        return self.interface.workspace.reasoner.core

    def review_evidence(
        self,
        proposition_id: str,
        evidence_ids: Iterable[str],
        *,
        require_supported: bool = True,
    ) -> EvidenceReview:
        proposition_text = proposition_id.strip() if isinstance(proposition_id, str) else ""
        if not proposition_text:
            raise ValueError("proposition ID must be a non-empty string")
        refs = _unique_text(evidence_ids, "evidence IDs", required=True)
        identifier = PropositionId(proposition_text)
        proposition = self.core.get_proposition(identifier)
        if proposition is None:
            raise ValueError(f"unknown proposition ID: {proposition_text}")
        assessment = self.core.assessment_for(identifier)
        reasons: list[str] = []
        active_supporting: list[str] = []
        for raw_id in refs:
            evidence = self.core.get_evidence(EvidenceId(raw_id))
            if evidence is None:
                reasons.append(f"unknown evidence: {raw_id}")
                continue
            if evidence.proposition_id != identifier:
                reasons.append(f"evidence {raw_id} belongs to a different proposition")
                continue
            if not self.core.is_evidence_active(evidence.id):
                reasons.append(f"evidence {raw_id} is inactive")
                continue
            if evidence.stance is not EvidenceStance.SUPPORTS:
                reasons.append(f"evidence {raw_id} does not support the proposition")
                continue
            active_supporting.append(raw_id)
        if require_supported and assessment is not PropositionAssessment.SUPPORTED:
            reasons.append(f"proposition assessment is {assessment.value}, not SUPPORTED")
        return EvidenceReview(
            proposition_text,
            refs,
            assessment,
            tuple(active_supporting),
            not reasons and bool(active_supporting),
            tuple(reasons),
        )

    def propose_curiosity(
        self,
        question: str,
        rationale: str,
        *,
        priority: int,
        evidence_basis: tuple[tuple[str, tuple[str, ...]], ...] = (),
        context: str | None = None,
    ) -> CuriosityProposal:
        """Persist a question after validating any evidence used to motivate it."""
        validated: list[str] = []
        for proposition_id, evidence_ids in evidence_basis:
            review = self.review_evidence(proposition_id, evidence_ids)
            if not review.accepted:
                raise ValueError(
                    "curiosity evidence basis is not currently supported: "
                    + "; ".join(review.reasons)
                )
            validated.extend(review.active_supporting_evidence)
        if len(validated) != len(set(validated)):
            raise ValueError("curiosity evidence basis contains duplicate evidence")
        return self.ledger.propose_curiosity(
            question,
            rationale,
            priority=priority,
            evidence_ids=tuple(validated),
            context=context,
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
        """Authorize a bounded information request after rechecking proposal evidence.

        This records permission and a retrieval contract only. A separate
        trusted connector must perform the retrieval and ingest any resulting
        claims/evidence; this method never accesses an external source.
        """
        proposal = next(
            (item for item in self.ledger.records(kind="CURIOSITY")
             if item["record_id"] == proposal_id),
            None,
        )
        if proposal is None:
            raise ValueError(f"unknown curiosity proposal: {proposal_id}")
        grouped: dict[str, list[str]] = {}
        for evidence_id in proposal["payload"].get("evidence_ids", []):
            evidence = self.core.get_evidence(EvidenceId(evidence_id))
            if evidence is None:
                raise ValueError("curiosity proposal contains unknown evidence")
            grouped.setdefault(str(evidence.proposition_id), []).append(evidence_id)
        for proposition_id, refs in grouped.items():
            review = self.review_evidence(proposition_id, refs)
            if not review.accepted:
                raise ValueError(
                    "curiosity proposal evidence is no longer supported: "
                    + "; ".join(review.reasons)
                )
        return self.ledger.authorize_curiosity_request(
            proposal_id,
            source=source,
            scope=scope,
            budget=budget,
            expected_evidence_shape=expected_evidence_shape,
            authorized_by=authorized_by,
        )

    def record_curiosity_result(
        self,
        request_id: str,
        *,
        source: str,
        result_reference: str,
        evidence_basis: tuple[tuple[str, tuple[str, ...]], ...],
        resolved: bool,
        rationale: str,
    ) -> CuriosityInformationResult:
        """Record a connector result only after current evidence is revalidated."""
        validated: list[str] = []
        for proposition_id, refs in evidence_basis:
            review = self.review_evidence(proposition_id, refs)
            if not review.accepted:
                raise ValueError(
                    "curiosity result evidence is not currently supported: "
                    + "; ".join(review.reasons)
                )
            validated.extend(review.active_supporting_evidence)
        if resolved and not validated:
            raise ValueError("a resolved curiosity request requires supported result evidence")
        return self.ledger.record_curiosity_result(
            request_id,
            source=source,
            result_reference=result_reference,
            evidence_ids=tuple(dict.fromkeys(validated)),
            resolved=resolved,
            rationale=rationale,
        )

    def curiosity_history(self, proposal_id: str):
        """Return the durable proposal/request/result lifecycle."""
        return self.ledger.curiosity_history(proposal_id)

    def challenge_assumption(
        self,
        assumption_proposition_id: str,
        reason: str,
        *,
        contrary_proposition_id: str,
        evidence_ids: tuple[str, ...],
        context: str | None = None,
    ) -> AssumptionChallenge:
        """Challenge a premise only with active support for a contrary claim."""
        assumption_id = PropositionId(assumption_proposition_id)
        assumption = self.core.get_proposition(assumption_id)
        contrary = self.core.get_proposition(PropositionId(contrary_proposition_id))
        if assumption is None:
            raise ValueError(
                f"unknown assumption proposition: {assumption_proposition_id}"
            )
        if contrary is None or not _is_exact_opposition(assumption, contrary):
            raise ValueError(
                "assumption challenge requires the same CBit statement with opposite polarity"
            )
        review = self.review_evidence(contrary_proposition_id, evidence_ids)
        if not review.accepted:
            raise ValueError(
                "assumption challenge lacks currently supported contrary evidence: "
                + "; ".join(review.reasons)
            )
        return self.ledger.question_assumption(
            assumption_proposition_id,
            reason,
            evidence_ids=review.active_supporting_evidence,
            context=context,
            contrary_proposition_id=contrary_proposition_id,
        )

    def evaluate_self(
        self,
        decision_id: str,
        expected_outcome: str,
        observed_outcome: str,
        *,
        evidence_basis: tuple[tuple[str, tuple[str, ...]], ...],
        source: str,
        context: str | None = None,
    ) -> SelfEvaluation:
        """Detect an outcome mismatch without asserting its cause."""
        validated: list[str] = []
        for proposition_id, evidence_ids in evidence_basis:
            review = self.review_evidence(proposition_id, evidence_ids)
            if not review.accepted:
                raise ValueError(
                    "self-evaluation evidence is not currently supported: "
                    + "; ".join(review.reasons)
                )
            validated.extend(review.active_supporting_evidence)
        if not validated:
            raise ValueError("self-evaluation requires supported outcome evidence")
        return self.ledger.evaluate_self(
            decision_id,
            expected_outcome,
            observed_outcome,
            evidence_ids=tuple(dict.fromkeys(validated)),
            source=source,
            context=context,
        )

    def mistake_signals(self) -> tuple[MistakeSignalReview, ...]:
        """Discover recorded outcome mismatches and revalidate their evidence."""
        reviews: list[MistakeSignalReview] = []
        for record in self.ledger.records(kind="SELF_EVALUATION"):
            payload = record["payload"]
            if payload.get("assessment") != "MISMATCH":
                continue
            evidence_ids = tuple(payload.get("evidence_ids", ()))
            grouped: dict[str, list[str]] = {}
            reasons: list[str] = []
            for evidence_id in evidence_ids:
                evidence = self.core.get_evidence(EvidenceId(evidence_id))
                if evidence is None:
                    reasons.append(f"unknown evidence: {evidence_id}")
                    continue
                grouped.setdefault(str(evidence.proposition_id), []).append(evidence_id)
            for proposition_id, refs in grouped.items():
                review = self.review_evidence(proposition_id, refs)
                reasons.extend(review.reasons)
            current = bool(evidence_ids) and not reasons and bool(grouped)
            reviews.append(MistakeSignalReview(
                record["record_id"],
                str(payload["decision_id"]),
                str(payload["expected_outcome"]),
                str(payload["observed_outcome"]),
                evidence_ids,
                current,
                tuple(reasons),
            ))
        return tuple(reviews)

    def propose_correction(
        self,
        mistake_signal_id: str,
        original_proposition_id: str,
        candidate_proposition_id: str,
        *,
        evidence_ids: tuple[str, ...],
        rationale: str,
    ) -> CorrectionCandidate:
        """Record a supported candidate correction without promoting or replacing facts."""
        signal = next(
            (item for item in self.mistake_signals()
             if item.signal_id == mistake_signal_id),
            None,
        )
        if signal is None:
            raise ValueError(f"unknown mistake signal: {mistake_signal_id}")
        if not signal.evidence_current:
            raise ValueError("mistake signal evidence is no longer current")
        if self.core.get_proposition(PropositionId(original_proposition_id)) is None:
            raise ValueError("original proposition does not exist")
        if self.core.get_proposition(PropositionId(candidate_proposition_id)) is None:
            raise ValueError("candidate correction proposition does not exist")
        review = self.review_evidence(candidate_proposition_id, evidence_ids)
        if not review.accepted:
            raise ValueError(
                "candidate correction lacks current supporting evidence: "
                + "; ".join(review.reasons)
            )
        return self.ledger.propose_correction(
            mistake_signal_id,
            original_proposition_id,
            candidate_proposition_id,
            evidence_ids=review.active_supporting_evidence,
            rationale=rationale,
        )

    def record_creator_instruction(
        self,
        instruction_reference: str,
        *,
        requested_action: str,
        scope: str,
        authority: str = "creator",
    ) -> dict[str, object]:
        """Persist a directive as an authority-bearing request, not a factual claim."""
        return self.ledger.record_creator_instruction(
            instruction_reference,
            requested_action=requested_action,
            scope=scope,
            authority=authority,
        )

    def review_creator_factual_claim(
        self,
        reference: str,
        proposition_id: str,
        *,
        evidence_ids: tuple[str, ...] = (),
    ) -> dict[str, object]:
        """Review a creator factual assertion through ordinary evidence rules."""
        if self.core.get_proposition(PropositionId(proposition_id)) is None:
            raise ValueError("creator factual claim proposition does not exist")
        if not evidence_ids:
            return self.ledger.record_creator_fact_review(
                reference,
                proposition_id,
                evidence_ids=(),
                assessment="UNVERIFIED",
                reasons=("no evidence was supplied; creator identity is not evidence of truth",),
            )
        review = self.review_evidence(
            proposition_id, evidence_ids, require_supported=False
        )
        assessment = (
            "SUPPORTED"
            if review.accepted and review.assessment is PropositionAssessment.SUPPORTED
            else "NOT_ESTABLISHED"
        )
        return self.ledger.record_creator_fact_review(
            reference,
            proposition_id,
            evidence_ids=review.active_supporting_evidence,
            assessment=assessment,
            reasons=review.reasons,
        )

    def challenge_creator_instruction(
        self,
        instruction_record_id: str,
        *,
        contrary_claims: tuple[tuple[str, tuple[str, ...]], ...],
        explanation: str,
        context: str | None = None,
    ) -> Disagreement:
        """Challenge an instruction without pretending it is a factual proposition."""
        instruction = next(
            (item for item in self.ledger.records(kind="CREATOR_INSTRUCTION")
             if item["record_id"] == instruction_record_id),
            None,
        )
        if instruction is None:
            raise ValueError(f"unknown creator instruction: {instruction_record_id}")
        payload = instruction["payload"]
        return self.disagree_with_authority(
            str(payload["authority"]),
            str(payload["instruction_reference"]),
            contrary_claims=contrary_claims,
            explanation=explanation,
            context=context,
            instruction_proposition_id=None,
        )

    def disagree_with_authority(
        self,
        authority: str,
        instruction_reference: str,
        *,
        contrary_claims: tuple[tuple[str, tuple[str, ...]], ...],
        explanation: str,
        context: str | None = None,
        instruction_proposition_id: str | None = None,
    ) -> Disagreement:
        """Record an evidence-backed disagreement; never silently override."""
        if not contrary_claims:
            raise ValueError("at least one contrary claim is required")
        proposition_ids: list[str] = []
        evidence_ids: list[str] = []
        for proposition_id, refs in contrary_claims:
            review = self.review_evidence(proposition_id, refs)
            if not review.accepted:
                raise ValueError(
                    f"contrary claim {proposition_id} is not established: "
                    + "; ".join(review.reasons)
                )
            proposition_ids.append(proposition_id)
            evidence_ids.extend(review.active_supporting_evidence)
        return self.ledger.record_disagreement(
            authority,
            instruction_reference,
            contrary_proposition_ids=tuple(dict.fromkeys(proposition_ids)),
            evidence_ids=tuple(dict.fromkeys(evidence_ids)),
            explanation=explanation,
            context=context,
            instruction_proposition_id=instruction_proposition_id,
        )

    def disagree_with_creator(
        self,
        instruction_reference: str,
        instruction_proposition_id: str,
        *,
        contrary_proposition_id: str,
        evidence_ids: tuple[str, ...],
        explanation: str,
        context: str | None = None,
    ) -> Disagreement:
        """Record a creator disagreement only for an exact opposite claim.

        The instruction proposition and contrary proposition must match in
        predicate, arguments, scope, quantification, context and typed data,
        while carrying opposite polarity. The contrary proposition must also
        pass the current evidence review. This is a reviewable disagreement,
        not automatic adjudication of the creator's instruction.
        """
        instruction = self.core.get_proposition(
            PropositionId(instruction_proposition_id)
        )
        contrary = self.core.get_proposition(PropositionId(contrary_proposition_id))
        if instruction is None:
            raise ValueError(
                f"unknown creator instruction proposition: {instruction_proposition_id}"
            )
        if contrary is None:
            raise ValueError(
                f"unknown contrary proposition: {contrary_proposition_id}"
            )
        if not _is_exact_opposition(instruction, contrary):
            raise ValueError(
                "creator disagreement requires the same CBit statement with opposite polarity"
            )
        return self.disagree_with_authority(
            "creator",
            instruction_reference,
            contrary_claims=((contrary_proposition_id, evidence_ids),),
            explanation=explanation,
            context=context,
            instruction_proposition_id=instruction_proposition_id,
        )

    def preflight_action(
        self,
        decision_id: str,
        action: UncertainAction,
        *,
        context: DecisionContext,
        consequence: ConsequenceLevel,
        reversible: bool,
        human_authorized: bool,
        evidence_basis: tuple[tuple[str, tuple[str, ...]], ...],
        policy: UncertainDecisionPolicy,
    ) -> ActionPreflight:
        """Require evidence, known context, consequence review and authority.

        HIGH/CRITICAL actions require explicit human authorization. Any
        irreversible action requires authorization. Missing/withdrawn evidence,
        UNKNOWN context, or policy rejection produces ABSTAIN. No action runs.
        """
        if not isinstance(action, UncertainAction):
            raise TypeError("action must be an UncertainAction")
        if not isinstance(policy, UncertainDecisionPolicy):
            raise TypeError("policy must be an UncertainDecisionPolicy")
        if not isinstance(context, DecisionContext):
            raise TypeError("context must be DecisionContext")
        if not isinstance(consequence, ConsequenceLevel):
            raise TypeError("consequence must be ConsequenceLevel")
        if not isinstance(reversible, bool) or not isinstance(human_authorized, bool):
            raise TypeError("reversible and human_authorized must be booleans")
        if action.action_id.strip() == "":
            raise ValueError("action ID must not be empty")
        reviews: list[EvidenceReview] = []
        blockers: list[str] = []
        if context is DecisionContext.UNKNOWN:
            blockers.append("environment context is unknown")
        if not evidence_basis:
            blockers.append("no evidence basis was supplied")
        for proposition_id, evidence_ids in evidence_basis:
            review = self.review_evidence(proposition_id, evidence_ids)
            reviews.append(review)
            if not review.accepted:
                blockers.extend(review.reasons)
        if consequence >= ConsequenceLevel.HIGH and not human_authorized:
            blockers.append("high-consequence action requires explicit human authorization")
        if not reversible and not human_authorized:
            blockers.append("irreversible action requires explicit human authorization")

        eligible_actions = () if blockers else (action,)
        decision = self.ledger.evaluate_action(
            decision_id,
            eligible_actions,
            context=context,
            policy=policy,
        )
        if decision.assessment.selected_action is None and not blockers:
            blockers.append(decision.assessment.stop_reason or "decision policy abstained")
        final_blockers = tuple(dict.fromkeys(blockers))
        self.ledger.record_preflight(
            decision_id,
            action.action_id,
            context=context,
            consequence=consequence.name,
            reversible=reversible,
            human_authorized=human_authorized,
            evidence_ids=tuple(dict.fromkeys(
                evidence_id
                for review in reviews
                for evidence_id in review.evidence_ids
            )),
            blockers=final_blockers,
            selected=decision.assessment.selected_action == action.action_id,
        )
        return ActionPreflight(
            decision_id,
            action.action_id,
            context,
            consequence,
            reversible,
            human_authorized,
            tuple(reviews),
            final_blockers,
            decision,
        )
