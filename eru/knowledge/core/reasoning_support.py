"""Shared read-only helpers for bounded reasoning operations and audits."""

"""Bounded, inspectable orchestration of existing reasoning services."""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
import re
from typing import TYPE_CHECKING, Callable
from uuid import uuid4

if TYPE_CHECKING:
    from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.adaptation import (
    CorrectionDiagnosisRating,
    ErrorAnalysis,
    FeedbackRecord,
    ReasoningTraceSnapshot,
    RuleRevisionTestRecord,
    snapshot_reasoning_trace,
)
from eru.knowledge.core.abduction import AbductiveCandidate
from eru.knowledge.core.deliberation import (
    DeliberatedRule,
    deliberate_on_query,
)
from eru.knowledge.core.planning import PlanResult, PlanningPattern
from eru.knowledge.core.operation_selection import OperationProposal
from eru.knowledge.core.semantic_core import (
    Argument,
    Concept,
    Evidence,
    EvidenceOrigin,
    EvidenceStance,
    Polarity,
    Proposition,
    PropositionAssessment,
    PropositionId,
    Quantification,
    ReferentId,
    SemanticCore,
    Scope,
)
from eru.knowledge.core.triple_rules import (
    InferenceRun,
    PatternTerm,
    TriplePattern,
    TripleRule,
    TripleRuleEngine,
    Variable,
)
from eru.knowledge.core.triple_reasoner import TripleReasoner
from eru.knowledge.core.reasoning_models import (
    CorrectionReview,
    EvidenceContrast,
    EvidenceSourceProfile,
    GoalAssessment,
    InformationGap,
    OperationApplicabilityDiagnostic,
    OperationCandidateScore,
    OperationOutcome,
    OperationSelectionRecord,
    PotentialReasoningError,
    QueryMatch,
    QueryPatternResult,
    ReasoningAdequacyReview,
    ReasoningAdequacyStatus,
    ReasoningOperation,
    ReasoningPlan,
    ReasoningQueryPattern,
    ReasoningReport,
    ReasoningState,
    ReasoningStatus,
    ReasoningStep,
    ReasoningTask,
    RuleRevisionTestResult,
    RuleValidationResult,
    StopReason,
)


def _evidence_source_profile(
    interface: DeveloperInterface,
    source: str,
    records: list[Evidence],
    context: str | None,
) -> EvidenceSourceProfile:
    review_count, mean_reward, scope, review_ids = interface.source_reliability_value(
        source,
        context=context,
    )
    return EvidenceSourceProfile(
        source,
        tuple(str(item.id) for item in records),
        tuple(item.stance.value for item in records),
        tuple(item.origin.value for item in records),
        tuple(item.confidence for item in records),
        tuple(item.content for item in records),
        review_count,
        None if mean_reward is None else float(mean_reward),
        scope,
        review_ids,
    )


def _source_reliability_note(
    profiles: tuple[EvidenceSourceProfile, ...],
) -> str:
    reviewed = tuple(
        item for item in profiles if item.reliability_review_count > 0
    )
    if not reviewed:
        return (
            "There is no validated reliability history; labels and confidence "
            "are provenance only."
        )
    sources = ", ".join(
        f"{item.source} (mean reviewer reward {item.reliability_mean_reward:.3f} "
        f"over {item.reliability_review_count} review(s), {item.reliability_scope} scope)"
        for item in reviewed
    )
    return (
        f"Explicit evaluator history is available for {sources}. These ratings "
        "are advisory and do not resolve conflicting evidence or change claim status."
    )


def _focused_propositions(
    state: ReasoningState,
) -> tuple[Proposition, ...]:
    core = state.interface.workspace.reasoner.core
    focus = set(state.task.focus_referents)
    return tuple(
        cbit.proposition
        for cbit in core.cbits()
        if cbit.proposition.context == state.task.context
        and cbit.proposition.subject in focus
        and cbit.proposition.object is not None
        and cbit.proposition.scope is Scope.INDIVIDUAL
        and cbit.proposition.quantification is Quantification.NONE
        and core.evidence_for(cbit.id)
    )


def _referent_label(core: SemanticCore, referent_id: str) -> str:
    referent = core.resolve_referent(referent_id)
    return getattr(referent, "label", None) or referent_id


def _planning_pattern_for_goal(
    state: ReasoningState,
    proposition_id: str,
) -> PlanningPattern | None:
    proposition = state.interface.workspace.reasoner.core.get_proposition(
        PropositionId(proposition_id)
    )
    if (
        proposition is None
        or proposition.context != state.task.context
        or proposition.polarity is not Polarity.POSITIVE
        or proposition.scope is not Scope.INDIVIDUAL
        or proposition.quantification is not Quantification.NONE
        or len(proposition.arguments) > 6
        or not {"SUBJECT", "OBJECT"}.issubset(
            {argument.role for argument in proposition.arguments}
        )
    ):
        return None

    pattern_arguments = tuple(
        (
            argument.role,
            _referent_label(
                state.interface.workspace.reasoner.core,
                str(argument.referent),
            ),
        )
        for argument in proposition.arguments
    )
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*", proposition.predicate):
        return None
    if any(
        not re.fullmatch(r"[A-Z][A-Z0-9_]*", label)
        for _, label in pattern_arguments
    ):
        return None
    try:
        return PlanningPattern(proposition.predicate, pattern_arguments)
    except ValueError:
        return None



def _are_opposite_claims(
    candidate: Proposition,
    predicted: Proposition,
) -> bool:
    return (
        candidate.context == predicted.context
        and candidate.predicate.casefold() == predicted.predicate.casefold()
        and candidate.polarity is not predicted.polarity
        and candidate.scope is predicted.scope
        and candidate.quantification is predicted.quantification
        and candidate.data == predicted.data
        and tuple(
            (argument.role, str(argument.referent))
            for argument in candidate.arguments
        )
        == tuple(
            (argument.role, str(argument.referent))
            for argument in predicted.arguments
        )
    )


def _has_direct_support(
    core: SemanticCore,
    proposition_id: PropositionId,
) -> bool:
    return any(
        evidence.stance is EvidenceStance.SUPPORTS
        for evidence in core.evidence_for(proposition_id)
    )


def _matching_proposition(
    core: SemanticCore,
    proposed: Proposition,
) -> Proposition | None:
    return next(
        (
            candidate
            for candidate in core.propositions()
            if candidate.predicate == proposed.predicate
            and candidate.arguments == proposed.arguments
            and candidate.polarity is proposed.polarity
            and candidate.scope is proposed.scope
            and candidate.quantification is proposed.quantification
            and candidate.context == proposed.context
            and candidate.data == proposed.data
        ),
        None,
    )



def _render_proposition(reasoner: TripleReasoner, proposition_id: PropositionId) -> str:
    proposition = reasoner.core.get_proposition(proposition_id)
    if proposition is None:
        raise RuntimeError(f"proposition disappeared during rule test: {proposition_id}")
    arguments = " ".join(
        f"{argument.role}={_referent_label(reasoner.core, str(argument.referent))}"
        for argument in proposition.arguments
    )
    return (
        f"{proposition.polarity.value} ({proposition.predicate} {arguments}) "
        f"context={proposition.context!r}"
    )


def _find_evidence_contrasts(state: ReasoningState) -> tuple[EvidenceContrast, ...]:
    interface = state.interface
    core = interface.workspace.reasoner.core
    relevant = _focused_propositions(state)
    supported: dict[
        tuple[str, str, str], dict[Polarity, list[Proposition]]
    ] = {}
    for proposition in relevant:
        if proposition.polarity not in {Polarity.POSITIVE, Polarity.NEGATIVE}:
            continue
        evidence = core.evidence_for(proposition.id)
        if (
            core.assessment_for(proposition.id) is not PropositionAssessment.SUPPORTED
            or not any(item.stance is EvidenceStance.SUPPORTS for item in evidence)
        ):
            continue
        key = (
            str(proposition.subject),
            proposition.predicate.casefold(),
            str(proposition.object),
        )
        supported.setdefault(key, {}).setdefault(proposition.polarity, []).append(
            proposition
        )

    contrasts: list[EvidenceContrast] = []
    for (positive_subject, predicate, object_id), polarities in supported.items():
        positive_claims = polarities.get(Polarity.POSITIVE, [])
        if not positive_claims:
            continue
        negative_claims = [
            proposition
            for (subject_id, other_predicate, other_object), items in supported.items()
            if other_predicate == predicate
            and other_object == object_id
            for proposition in items.get(Polarity.NEGATIVE, [])
            if subject_id != positive_subject
        ]
        for positive in positive_claims:
            for negative in negative_claims:
                common = _shared_positive_facts(
                    core,
                    positive_subject,
                    str(negative.subject),
                    state.task.context,
                )
                contrasts.append(
                    EvidenceContrast(
                        str(positive.id),
                        str(negative.id),
                        positive.predicate,
                        _referent_label(core, object_id),
                        _referent_label(core, positive_subject),
                        _referent_label(core, str(negative.subject)),
                        common,
                    )
                )
    return tuple(contrasts)


def _shared_positive_facts(
    core: SemanticCore,
    first_subject: str,
    second_subject: str,
    context: str | None,
) -> tuple[str, ...]:
    by_subject: dict[str, set[tuple[str, str]]] = {
        first_subject: set(),
        second_subject: set(),
    }
    for cbit in core.cbits():
        proposition = cbit.proposition
        subject = str(proposition.subject)
        object_id = proposition.object
        if (
            subject not in by_subject
            or object_id is None
            or proposition.context != context
            or proposition.polarity is not Polarity.POSITIVE
            or proposition.scope is not Scope.INDIVIDUAL
            or proposition.quantification is not Quantification.NONE
            or core.assessment_for(proposition.id) is not PropositionAssessment.SUPPORTED
            or not any(
                item.stance is EvidenceStance.SUPPORTS
                for item in core.evidence_for(proposition.id)
            )
        ):
            continue
        by_subject[subject].add((proposition.predicate, str(object_id)))
    shared = by_subject[first_subject] & by_subject[second_subject]
    return tuple(
        sorted(
            f"({_referent_label(core, first_subject)} {predicate} {_referent_label(core, object_id)})"
            for predicate, object_id in shared
        )
    )


def _rules_scoped_to(
    rules: tuple[TripleRule, ...],
    context: str | None,
) -> tuple[TripleRule, ...]:
    def pattern_is_scoped(pattern: TriplePattern) -> bool:
        if not pattern.context_is_set or pattern.context != context:
            return False
        nested = (pattern.subject, pattern.object, *(term for _, term in pattern.roles))
        return all(
            pattern_is_scoped(term)
            for term in nested
            if isinstance(term, TriplePattern)
        )

    return tuple(
        rule
        for rule in rules
        if all(
            pattern_is_scoped(pattern)
            for pattern in (*rule.premises, rule.conclusion, *rule.exceptions)
        )
    )

