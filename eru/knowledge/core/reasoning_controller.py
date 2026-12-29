"""Bounded, inspectable orchestration of existing reasoning services."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
import json
import re
from typing import TYPE_CHECKING, Callable, Protocol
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


class ReasoningStatus(str, Enum):
    COMPLETE = "COMPLETE"
    UNRESOLVED = "UNRESOLVED"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"


class StopReason(str, Enum):
    ALL_GOALS_SUPPORTED = "ALL_GOALS_SUPPORTED"
    NO_APPLICABLE_OPERATION = "NO_APPLICABLE_OPERATION"
    STEP_BUDGET_EXHAUSTED = "STEP_BUDGET_EXHAUSTED"
    OPERATION_BUDGET_EXHAUSTED = "OPERATION_BUDGET_EXHAUSTED"

class ReasoningAdequacyStatus(str, Enum):
    TASK_CRITERIA_MET = "TASK_CRITERIA_MET"
    UNRESOLVED_EVIDENCE = "UNRESOLVED_EVIDENCE"
    CHALLENGED_EVIDENCE = "CHALLENGED_EVIDENCE"
    CONFLICTING_EVIDENCE = "CONFLICTING_EVIDENCE"
    SEARCH_EXHAUSTED = "SEARCH_EXHAUSTED"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"


@dataclass(frozen=True)
class OperationCandidateScore:
    name: str
    rationale: str
    expected_progress: float
    relevance: float
    risk: float
    cost: float
    base_utility: float
    feedback_count: int
    feedback_mean_reward: float | None
    feedback_adjustment: float
    final_utility: float


@dataclass(frozen=True)
class OperationApplicabilityDiagnostic:
    operation: str
    status: str
    reason: str
    checked_conditions: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.status not in {"APPLICABLE", "NOT_APPLICABLE", "UNREPORTED"}:
            raise ValueError("invalid operation applicability status")
        if not self.operation.strip() or not self.reason.strip():
            raise ValueError("applicability diagnostics need an operation and reason")


@dataclass(frozen=True)
class OperationSelectionRecord:
    candidates: tuple[OperationCandidateScore, ...]
    selected_operation: str | None
    rationale: str
    applicability_diagnostics: tuple[OperationApplicabilityDiagnostic, ...] = ()


@dataclass(frozen=True)
class ReasoningAdequacyReview:
    status: ReasoningAdequacyStatus
    resolved_goal_ids: tuple[str, ...]
    unresolved_goal_ids: tuple[str, ...]
    unresolved_query_count: int
    unresolved_query_descriptions: tuple[str, ...]
    stop_reason: StopReason
    limitations: tuple[str, ...] = (
        "Task completion is scoped to the supplied goals and query patterns.",
        "SUPPORTED or INFERRED is an epistemic assessment, not universal proof of truth.",
        "No available operation does not establish that no further evidence exists.",
    )


@dataclass(frozen=True)
class ReasoningTask:
    """A structured objective over propositions or open-slot query patterns.

    Goals are queries, not evidence. A caller may create an unknown proposition
    in the SemanticCore to represent a question; this task never supports it.
    Query patterns search existing propositions without creating facts. Focus
    referents constrain read-only comparison to the task's entities.
    """

    objective: str
    goal_ids: tuple[str, ...]
    context: str | None
    focus_referents: tuple[str, ...] = ()
    max_steps: int = 8
    max_inferences: int = 1_000
    explain_supported_goals: bool = False
    plan_unresolved_goals: bool = False
    query_patterns: tuple[ReasoningQueryPattern, ...] = ()

    def __post_init__(self) -> None:
        if not self.objective.strip():
            raise ValueError("reasoning objective must not be empty")
        if not self.goal_ids and not self.query_patterns:
            raise ValueError("reasoning task requires a goal ID or query pattern")
        if any(not item.strip() for item in self.goal_ids):
            raise ValueError("reasoning task goal IDs must not be empty")
        if len(set(self.goal_ids)) != len(self.goal_ids):
            raise ValueError("reasoning goal IDs must be unique")
        if any(not item.strip() for item in self.focus_referents):
            raise ValueError("focus referent IDs must not be empty")
        if len(set(self.focus_referents)) != len(self.focus_referents):
            raise ValueError("focus referent IDs must be unique")
        if self.max_steps < 1:
            raise ValueError("reasoning step budget must be positive")
        if self.max_inferences < 1:
            raise ValueError("inference budget must be positive")


@dataclass(frozen=True)
class GoalAssessment:
    proposition_id: str
    assessment: PropositionAssessment
    explanation: tuple[str, ...]


@dataclass(frozen=True)
class ReasoningQueryPattern:
    """A read-only triple query with at least one known label."""

    subject: str | None = None
    predicate: str | None = None
    object: str | None = None
    predicate_any: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.predicate_any, tuple) or any(
            not isinstance(value, str) for value in self.predicate_any
        ):
            raise ValueError("alternative query predicates must be a tuple of strings")
        values = (self.subject, self.predicate, self.object, *self.predicate_any)
        if any(value is not None and not isinstance(value, str) for value in values):
            raise ValueError("known reasoning query slots must be strings")
        if not any(value is not None for value in values):
            raise ValueError("reasoning query pattern must constrain at least one slot")
        if any(value is not None and not value.strip() for value in values):
            raise ValueError("known reasoning query slots must not be empty")
        if len(set(item.casefold() for item in self.predicate_any)) != len(
            self.predicate_any
        ):
            raise ValueError("alternative query predicates must be unique")


@dataclass(frozen=True)
class QueryMatch:
    proposition_id: str
    claim: str
    assessment: PropositionAssessment
    evidence: tuple[tuple[str, str], ...]
    source_profiles: tuple[EvidenceSourceProfile, ...] = ()
    explanation: tuple[str, ...] = ()
    source_reliability_note: str = (
        "There is no validated reliability history; labels and confidence are provenance only."
    )


@dataclass(frozen=True)
class QueryPatternResult:
    pattern: ReasoningQueryPattern
    matches: tuple[QueryMatch, ...]
    resolved: bool
    next_question: str | None


@dataclass(frozen=True)
class CorrectionReview:
    """Read-only review of recorded feedback; it does not adjudicate a claim."""

    feedback: FeedbackRecord
    previous_analysis: ErrorAnalysis | None
    previous_trace: ReasoningTraceSnapshot | None
    original_analysis: ErrorAnalysis
    current_trace: ReasoningTraceSnapshot
    corrected_analysis: ErrorAnalysis | None
    related_claims: tuple[GoalAssessment, ...]
    root_cause_candidates: tuple[PotentialReasoningError, ...]
    rule_validations: tuple[RuleValidationResult, ...]
    change_summary: str
    trace_changes: tuple[str, ...]
    recommendation: str
    prior_diagnosis_ratings: tuple[CorrectionDiagnosisRating, ...] = ()


@dataclass(frozen=True)
class PotentialReasoningError:
    kind: str
    proposition_id: str
    derivation_id: str
    rule_name: str
    evidence_ids: tuple[str, ...]
    description: str


@dataclass(frozen=True)
class RuleValidationResult:
    rule_name: str
    evaluated: bool
    conclusion_count: int
    conclusions: tuple[str, ...]
    counterexample_proposition_ids: tuple[str, ...]
    note: str


@dataclass(frozen=True)
class RuleRevisionTestResult:
    rule_name: str
    evaluated: bool
    conclusion_count: int
    conclusions: tuple[str, ...]
    predicted_proposition_ids: tuple[str, ...]
    directly_supported_prediction_ids: tuple[str, ...]
    counterexample_proposition_ids: tuple[str, ...]
    inconclusive_predictions: tuple[str, ...]
    generated_example_results: tuple[str, ...]
    truncated: bool
    note: str
    related_rule_results: tuple[str, ...] = ()
    held_out_results: tuple[str, ...] = ()


@dataclass(frozen=True)
class InformationGap:
    proposition_id: str
    claim: str
    context: str | None
    assessment: PropositionAssessment
    evidence: tuple[tuple[str, str], ...]
    next_question: str
    source_profiles: tuple[EvidenceSourceProfile, ...] = ()
    source_reliability_note: str = (
        "There is no validated reliability history; labels and confidence are provenance only."
    )


@dataclass(frozen=True)
class EvidenceSourceProfile:
    """Recorded evidence metadata grouped by its caller-provided source label."""

    source: str
    evidence_ids: tuple[str, ...]
    stances: tuple[str, ...]
    origins: tuple[str, ...]
    confidence_values: tuple[float, ...]
    contents: tuple[str | None, ...]
    reliability_review_count: int = 0
    reliability_mean_reward: float | None = None
    reliability_scope: str = "none"
    reliability_review_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class EvidenceContrast:
    """A directly evidenced positive/negative contrast with shared context."""

    positive_proposition_id: str
    negative_proposition_id: str
    predicate: str
    object_label: str
    positive_subject_label: str
    negative_subject_label: str
    shared_propositions: tuple[str, ...]


@dataclass(frozen=True)
class ReasoningPlan:
    proposition_id: str
    result: PlanResult


@dataclass(frozen=True)
class OperationOutcome:
    summary: str
    contrasts: tuple[EvidenceContrast, ...] = ()
    inference: InferenceRun | None = None
    discovered_rules: tuple[DeliberatedRule, ...] = ()
    abductive_candidates: tuple[AbductiveCandidate, ...] = ()
    plans: tuple[ReasoningPlan, ...] = ()
    query_results: tuple[QueryPatternResult, ...] = ()


@dataclass(frozen=True)
class ReasoningStep:
    operation: str
    rationale: str
    utility: float
    summary: str
    made_progress: bool
    feedback_count: int = 0
    feedback_mean_reward: float | None = None
    feedback_scope: str = "none"


@dataclass(frozen=True)
class ReasoningReport:
    objective: str
    status: ReasoningStatus
    stop_reason: StopReason
    goals: tuple[GoalAssessment, ...]
    contrasts: tuple[EvidenceContrast, ...]
    steps: tuple[ReasoningStep, ...]
    unresolved_goal_ids: tuple[str, ...]
    information_gaps: tuple[InformationGap, ...]
    discovered_rules: tuple[DeliberatedRule, ...]
    abductive_candidates: tuple[AbductiveCandidate, ...]
    plans: tuple[ReasoningPlan, ...]
    task_id: str | None = None
    query_results: tuple[QueryPatternResult, ...] = ()
    unresolved_query_patterns: tuple[ReasoningQueryPattern, ...] = ()
    selection_records: tuple[OperationSelectionRecord, ...] = ()
    adequacy: ReasoningAdequacyReview | None = None


@dataclass(frozen=True)
class ReasoningState:
    interface: DeveloperInterface
    task: ReasoningTask
    goals: tuple[GoalAssessment, ...]
    completed_operations: frozenset[str]

    @property
    def unresolved_goal_ids(self) -> tuple[str, ...]:
        return tuple(
            goal.proposition_id
            for goal in self.goals
            if goal.assessment
            not in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
        )


class ReasoningOperation(Protocol):
    """An operation exposes applicability before it can be selected."""

    name: str

    def propose(self, state: ReasoningState) -> OperationProposal | None: ...

    def execute(self, state: ReasoningState) -> OperationOutcome: ...


class EvidenceContrastOperation:
    """Find explicit polarity contrasts among the task's focused entities."""

    name = "compare_direct_evidence"

    def propose(self, state: ReasoningState) -> OperationProposal | None:
        if self.name in state.completed_operations or len(state.task.focus_referents) < 2:
            return None
        relevant = _focused_propositions(state)
        if len(relevant) < 2:
            return None
        return OperationProposal(
            self.name,
            "Compare directly supported claims about the focused referents without generalizing from one example.",
            expected_progress=0.65,
            relevance=0.9,
            risk=0,
            cost=0.1,
        )

    def execute(self, state: ReasoningState) -> OperationOutcome:
        contrasts = _find_evidence_contrasts(state)
        summary = (
            f"Found {len(contrasts)} directly evidenced contrast(s)."
            if contrasts
            else "No directly evidenced polarity contrast was found among the focused referents."
        )
        return OperationOutcome(summary, contrasts=contrasts)


class RegisteredRuleInferenceOperation:
    """Apply only registered rules explicitly scoped to this task's context."""

    name = "apply_context_scoped_rules"

    def propose(self, state: ReasoningState) -> OperationProposal | None:
        if (
            self.name in state.completed_operations
            or not state.unresolved_goal_ids
            or not state.interface.rules()
        ):
            return None
        rules = _rules_scoped_to(state.interface.rules(), state.task.context)
        if not rules:
            return None
        return OperationProposal(
            self.name,
            "Some unresolved goals may be supported by registered rules whose premises and conclusion are explicitly restricted to this context.",
            expected_progress=0.8,
            relevance=0.9,
            risk=0.2,
            cost=0.2,
        )

    def execute(self, state: ReasoningState) -> OperationOutcome:
        rules = _rules_scoped_to(state.interface.rules(), state.task.context)
        run = state.interface.infer(
            rule_names=tuple(rule.name for rule in rules),
            max_inferences=state.task.max_inferences,
            context_scope=(state.task.context,),
        )
        summary = (
            f"Recorded {len(run.inferences)} inference(s); "
            f"converged={run.converged}"
            + ("" if run.stopped_reason is None else f"; stopped={run.stopped_reason}")
        )
        return OperationOutcome(summary, inference=run)


@dataclass(frozen=True)
class _GoalQuery:
    subject: str | None
    predicate: str | None
    object: str | None
    context: str | None


class RuleDiscoveryOperation:
    """Reuse bounded, counterexample-aware deliberation for an open goal."""

    name = "discover_candidate_rules"

    def propose(self, state: ReasoningState) -> OperationProposal | None:
        if (
            self.name in state.completed_operations
            or not state.unresolved_goal_ids
            or not self._has_direct_examples(state)
        ):
            return None
        return OperationProposal(
            self.name,
            "Search direct, context-matched examples for a query-relevant rule candidate; candidates remain inactive and are checked against counterexamples.",
            expected_progress=0.7,
            relevance=0.85,
            risk=0.3,
            cost=0.4,
        )

    def execute(self, state: ReasoningState) -> OperationOutcome:
        queries = self._queries(state)
        if not queries:
            return OperationOutcome(
                "The unresolved goal has no simple subject-predicate-object query shape; no candidate rule was generated."
            )
        reports = tuple(
            deliberate_on_query(
                state.interface,
                query,
                max_facts=2_000,
                max_candidates=20,
                max_results=10,
            )
            for query in queries
        )
        candidates_by_id = {
            candidate.hypothesis_id: candidate
            for report in reports
            for candidate in report.candidates
        }
        candidates = tuple(candidates_by_id.values())
        summary = (
            f"Checked {sum(report.scanned_claim_count for report in reports)} direct claim/query pair(s); "
            f"found {len(candidates)} query-relevant candidate rule(s). "
            "Candidates remain inactive until explicitly approved."
        )
        if any(report.truncated for report in reports):
            summary += " Search limits were reached; discovery is not exhaustive."
        return OperationOutcome(summary, discovered_rules=candidates)

    @staticmethod
    def _queries(state: ReasoningState) -> tuple[_GoalQuery, ...]:
        core = state.interface.workspace.reasoner.core
        queries = []
        for goal_id in state.unresolved_goal_ids:
            proposition = core.get_proposition(PropositionId(goal_id))
            if (
                proposition is None
                or proposition.subject is None
                or proposition.object is None
                or proposition.polarity is not Polarity.POSITIVE
                or len(proposition.arguments) != 2
            ):
                continue
            queries.append(
                _GoalQuery(
                    _referent_label(core, str(proposition.subject)),
                    proposition.predicate,
                    _referent_label(core, str(proposition.object)),
                    state.task.context,
                )
            )
        return tuple(queries)

    @staticmethod
    def _has_direct_examples(state: ReasoningState) -> bool:
        core = state.interface.workspace.reasoner.core
        for goal_id in state.unresolved_goal_ids:
            goal = core.get_proposition(PropositionId(goal_id))
            if (
                goal is None
                or goal.subject is None
                or goal.object is None
                or goal.polarity is not Polarity.POSITIVE
                or len(goal.arguments) != 2
            ):
                continue
            subjects = {
                str(proposition.subject)
                for proposition in core.propositions()
                if proposition.context == state.task.context
                and proposition.predicate.casefold() == goal.predicate.casefold()
                and proposition.object == goal.object
                and proposition.scope is Scope.INDIVIDUAL
                and proposition.quantification is Quantification.NONE
                and proposition.polarity is Polarity.POSITIVE
                and core.assessment_for(proposition.id) is PropositionAssessment.SUPPORTED
                and any(
                    item.stance is EvidenceStance.SUPPORTS
                    for item in core.evidence_for(proposition.id)
                )
            }
            if len(subjects) >= 2:
                return True
        return False


class AbductiveExplanationOperation:
    """Offer rule-backed explanations for directly supported goal outcomes."""

    name = "generate_explanation_candidates"

    def propose(self, state: ReasoningState) -> OperationProposal | None:
        if (
            self.name in state.completed_operations
            or not state.task.explain_supported_goals
        ):
            return None
        supported_goal_ids = {
            goal.proposition_id
            for goal in state.goals
            if goal.assessment is PropositionAssessment.SUPPORTED
        }
        eligible_rules = _rules_scoped_to(
            state.interface.rules(), state.task.context
        )
        if not supported_goal_ids or not eligible_rules:
            return None
        engine = TripleRuleEngine(state.interface.workspace.reasoner)
        if not any(
            match.triple_id == PropositionId(goal_id)
            for goal_id in supported_goal_ids
            for rule in eligible_rules
            for match in engine.match(rule.conclusion, supported_only=True)
        ):
            return None
        return OperationProposal(
            self.name,
            "Check whether explicitly registered, context-matched rules offer missing conditions that could explain a directly supported goal outcome.",
            expected_progress=0.55,
            relevance=0.75,
            risk=0.25,
            cost=0.25,
        )

    def execute(self, state: ReasoningState) -> OperationOutcome:
        eligible_rules = _rules_scoped_to(
            state.interface.rules(), state.task.context
        )
        candidates = tuple(
            candidate
            for goal in state.goals
            if goal.assessment is PropositionAssessment.SUPPORTED
            for candidate in state.interface.abduce(
                goal.proposition_id,
                rule_names=tuple(rule.name for rule in eligible_rules),
            )
        )
        summary = (
            f"Found {len(candidates)} rule-backed explanation candidate(s)."
            if candidates
            else "No missing antecedent conditions were found under the registered rules."
        )
        if candidates:
            summary += " Candidates are hypotheses; no missing condition was asserted."
        return OperationOutcome(summary, abductive_candidates=candidates)


class GoalPlanningOperation:
    """Request hypothetical plans for explicitly selected, unknown goals."""

    name = "plan_for_unresolved_goals"

    def propose(self, state: ReasoningState) -> OperationProposal | None:
        if (
            self.name in state.completed_operations
            or not state.task.plan_unresolved_goals
            or not state.interface.actions()
        ):
            return None
        if not any(
            goal.assessment is PropositionAssessment.UNKNOWN
            and _planning_pattern_for_goal(state, goal.proposition_id) is not None
            for goal in state.goals
        ):
            return None
        return OperationProposal(
            self.name,
            "Search registered action schemas for bounded hypothetical plans to explicitly requested, currently unknown goals; planning does not execute actions or establish facts.",
            expected_progress=0.65,
            relevance=0.9,
            risk=0.1,
            cost=0.25,
        )

    def execute(self, state: ReasoningState) -> OperationOutcome:
        plans = tuple(
            ReasoningPlan(
                goal.proposition_id,
                state.interface.plan(pattern, context=state.task.context),
            )
            for goal in state.goals
            if goal.assessment is PropositionAssessment.UNKNOWN
            and (
                pattern := _planning_pattern_for_goal(
                    state, goal.proposition_id
                )
            )
            is not None
        )
        found = sum(item.result.found for item in plans)
        summary = (
            f"Found hypothetical plans for {found} of {len(plans)} requested goal(s)."
            if plans
            else "No requested goal could be represented as a grounded planning pattern."
        )
        summary += " Plans are advisory and do not execute actions or support goals."
        return OperationOutcome(summary, plans=plans)


class QueryPatternLookupOperation:
    """Retrieve matching propositions for open-slot goals without asserting facts."""

    name = "lookup_goal_patterns"

    def propose(self, state: ReasoningState) -> OperationProposal | None:
        if not state.task.query_patterns or self.name in state.completed_operations:
            return None
        return OperationProposal(
            self.name,
            "Retrieve existing propositions matching the task's constrained query slots; an empty result remains unknown.",
            expected_progress=0.8,
            relevance=0.95,
            risk=0,
            cost=0.1,
        )

    def execute(self, state: ReasoningState) -> OperationOutcome:
        core = state.interface.workspace.reasoner.core
        results: list[QueryPatternResult] = []
        for pattern in state.task.query_patterns:
            matches: list[QueryMatch] = []
            matched_propositions: list[Proposition] = []
            for proposition in core.propositions():
                if proposition.context != state.task.context:
                    continue
                if (
                    (pattern.predicate is not None or pattern.predicate_any)
                    and proposition.predicate.casefold()
                    not in {
                        value.casefold()
                        for value in (
                            (() if pattern.predicate is None else (pattern.predicate,))
                            + pattern.predicate_any
                        )
                    }
                ):
                    continue
                arguments = {
                    argument.role: argument.referent
                    for argument in proposition.arguments
                }
                subject = arguments.get("SUBJECT", arguments.get("INSTANCE"))
                obj = arguments.get("OBJECT", arguments.get("KIND"))
                if subject is None or obj is None:
                    continue
                if pattern.subject is not None and _referent_label(
                    core, str(subject)
                ).casefold() != pattern.subject.casefold():
                    continue
                if pattern.object is not None and _referent_label(
                    core, str(obj)
                ).casefold() != pattern.object.casefold():
                    continue
                evidence = tuple(
                    (str(item.id), item.stance.value)
                    for item in core.evidence_for(proposition.id)
                )
                evidence_by_source: dict[str, list[Evidence]] = {}
                for item in core.evidence_for(proposition.id):
                    evidence_by_source.setdefault(item.source, []).append(item)
                source_profiles = tuple(
                    _evidence_source_profile(
                        state.interface, source, records, state.task.context
                    )
                    for source, records in sorted(evidence_by_source.items())
                )
                source_reliability_note = _source_reliability_note(source_profiles)
                matches.append(
                    QueryMatch(
                        str(proposition.id),
                        _render_proposition(
                            state.interface.workspace.reasoner, proposition.id
                        ),
                        core.assessment_for(proposition.id),
                        evidence,
                        source_profiles,
                        state.interface.workspace.reasoner.explainability(
                            proposition.id
                        ).steps,
                        source_reliability_note,
                    )
                )
                matched_propositions.append(proposition)
            resolved = bool(matches) and all(
                item.assessment
                in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
                for item in matches
            )
            if resolved and any(
                _are_opposite_claims(left, right)
                for index, left in enumerate(matched_propositions)
                for right in matched_propositions[index + 1 :]
            ):
                resolved = False
            query_text = " ".join(
                value or "?"
                for value in (
                    pattern.subject,
                    pattern.predicate or "|".join(pattern.predicate_any) or None,
                    pattern.object,
                )
            )
            next_question = None
            if not matches:
                next_question = (
                    f"What direct evidence or source could answer the query ({query_text})?"
                )
            elif not resolved:
                next_question = (
                    f"What additional evidence could assess the matching claims for ({query_text})?"
                )
            results.append(
                QueryPatternResult(pattern, tuple(matches), resolved, next_question)
            )
        return OperationOutcome(
            f"Retrieved matches for {len(results)} open-slot query pattern(s).",
            query_results=tuple(results),
        )


def _operation_applicability_diagnostic(
    operation: ReasoningOperation,
    state: ReasoningState,
    proposal: OperationProposal | None,
) -> OperationApplicabilityDiagnostic:
    """Explain a built-in operation's proposal decision without guessing."""
    name = operation.name
    completed = name in state.completed_operations
    if completed:
        return OperationApplicabilityDiagnostic(
            name,
            "NOT_APPLICABLE",
            "The operation already ran during this reasoning task.",
            ("operation name is present in completed_operations",),
        )

    if proposal is not None:
        return OperationApplicabilityDiagnostic(
            name,
            "APPLICABLE",
            "The operation declared itself applicable and supplied a proposal.",
            (proposal.rationale,),
        )

    if isinstance(operation, EvidenceContrastOperation):
        if len(state.task.focus_referents) < 2:
            return OperationApplicabilityDiagnostic(
                name, "NOT_APPLICABLE",
                "Evidence comparison requires at least two focused referents.",
                (f"focused referent count is {len(state.task.focus_referents)}",),
            )
        relevant = _focused_propositions(state)
        if len(relevant) < 2:
            return OperationApplicabilityDiagnostic(
                name, "NOT_APPLICABLE",
                "Fewer than two relevant propositions were available for comparison.",
                (f"relevant proposition count is {len(relevant)}",),
            )
        return OperationApplicabilityDiagnostic(
            name, "UNREPORTED",
            "The operation declined despite meeting its visible focus and evidence-count preconditions.",
            (f"relevant proposition count is {len(relevant)}",),
        )

    if isinstance(operation, RegisteredRuleInferenceOperation):
        if not state.unresolved_goal_ids:
            reason = "There are no unresolved goals for rule inference to address."
            checks = ("unresolved goal count is zero",)
        elif not state.interface.rules():
            reason = "No registered rules are available."
            checks = ("registered rule count is zero",)
        else:
            eligible = _rules_scoped_to(state.interface.rules(), state.task.context)
            if eligible:
                return OperationApplicabilityDiagnostic(
                    name, "UNREPORTED",
                    "The operation declined despite registered rules being scoped to the task context.",
                    (f"context-scoped rule count is {len(eligible)}",),
                )
            reason = "No registered rule is explicitly scoped to the task context."
            checks = (
                f"registered rule count is {len(state.interface.rules())}",
                f"context-scoped rule count is {len(eligible)}",
                f"task context is {state.task.context!r}",
            )
        return OperationApplicabilityDiagnostic(name, "NOT_APPLICABLE", reason, checks)

    if isinstance(operation, RuleDiscoveryOperation):
        if not state.unresolved_goal_ids:
            return OperationApplicabilityDiagnostic(
                name, "NOT_APPLICABLE",
                "There are no unresolved goals for candidate-rule discovery.",
                ("unresolved goal count is zero",),
            )
        has_examples = operation._has_direct_examples(state)
        if has_examples:
            return OperationApplicabilityDiagnostic(
                name, "UNREPORTED",
                "The operation declined despite qualifying direct examples being present.",
                ("qualifying direct-example condition is true",),
            )
        return OperationApplicabilityDiagnostic(
            name, "NOT_APPLICABLE",
            "No unresolved goal has the required pair of directly supported, context-matched examples.",
            ("qualifying direct-example condition is false",),
        )

    if isinstance(operation, AbductiveExplanationOperation):
        if not state.task.explain_supported_goals:
            return OperationApplicabilityDiagnostic(
                name, "NOT_APPLICABLE",
                "The task did not request explanations for supported goals.",
                ("explain_supported_goals is false",),
            )
        supported = tuple(
            goal for goal in state.goals
            if goal.assessment is PropositionAssessment.SUPPORTED
        )
        rules = _rules_scoped_to(state.interface.rules(), state.task.context)
        if not supported:
            reason = "There are no directly supported goals to explain."
        elif not rules:
            reason = "No registered rule is explicitly scoped to the task context."
        else:
            engine = TripleRuleEngine(state.interface.workspace.reasoner)
            matching = any(
                match.triple_id == PropositionId(goal.proposition_id)
                for goal in supported
                for rule in rules
                for match in engine.match(rule.conclusion, supported_only=True)
            )
            if matching:
                return OperationApplicabilityDiagnostic(
                    name, "UNREPORTED",
                    "The operation declined despite an eligible rule conclusion matching a directly supported goal.",
                    (f"supported goal count is {len(supported)}", f"context-scoped rule count is {len(rules)}"),
                )
            reason = "No eligible rule conclusion matches a directly supported goal."
        return OperationApplicabilityDiagnostic(
            name, "NOT_APPLICABLE", reason,
            (
                f"supported goal count is {len(supported)}",
                f"context-scoped rule count is {len(rules)}",
            ),
        )

    if isinstance(operation, GoalPlanningOperation):
        if not state.task.plan_unresolved_goals:
            reason = "The task did not request planning for unresolved goals."
            checks = ("plan_unresolved_goals is false",)
        elif not state.interface.actions():
            reason = "No action schemas are registered for planning."
            checks = ("registered action schema count is zero",)
        else:
            eligible = tuple(
                goal for goal in state.goals
                if goal.assessment is PropositionAssessment.UNKNOWN
                and _planning_pattern_for_goal(state, goal.proposition_id) is not None
            )
            if eligible:
                return OperationApplicabilityDiagnostic(
                    name, "UNREPORTED",
                    "The operation declined despite an unknown goal having a grounded planning pattern.",
                    (f"eligible unknown goal count is {len(eligible)}",),
                )
            reason = "No currently unknown goal has a grounded planning pattern."
            checks = ("eligible unknown goal count is zero",)
        return OperationApplicabilityDiagnostic(name, "NOT_APPLICABLE", reason, checks)

    if isinstance(operation, QueryPatternLookupOperation):
        if not state.task.query_patterns:
            reason = "The task contains no open-slot query patterns."
            checks = ("query pattern count is zero",)
        else:
            return OperationApplicabilityDiagnostic(
                name, "UNREPORTED",
                "The operation declined despite open-slot query patterns being present.",
                (f"query pattern count is {len(state.task.query_patterns)}",),
            )
        return OperationApplicabilityDiagnostic(name, "NOT_APPLICABLE", reason, checks)

    custom_diagnostic = getattr(operation, "diagnose_applicability", None)
    if callable(custom_diagnostic):
        diagnostic = custom_diagnostic(state)
        if (
            isinstance(diagnostic, OperationApplicabilityDiagnostic)
            and diagnostic.operation == name
        ):
            return diagnostic
        return OperationApplicabilityDiagnostic(
            name,
            "UNREPORTED",
            "The custom applicability diagnostic returned an invalid record.",
            ("diagnose_applicability did not return a matching OperationApplicabilityDiagnostic",),
        )

    return OperationApplicabilityDiagnostic(
        name,
        "UNREPORTED",
        "The operation returned no proposal and provides no structured non-applicability explanation.",
        ("no proposal was returned", "no built-in or custom diagnostic applies"),
    )


class ReasoningController:
    """Select and sequence bounded operations without owning inference logic."""

    def __init__(
        self,
        interface: DeveloperInterface,
        operations: tuple[ReasoningOperation, ...] | None = None,
    ) -> None:
        self.interface = interface
        self.operations = (
            (
                EvidenceContrastOperation(),
                RegisteredRuleInferenceOperation(),
                RuleDiscoveryOperation(),
                AbductiveExplanationOperation(),
                GoalPlanningOperation(),
                QueryPatternLookupOperation(),
            )
            if operations is None
            else operations
        )
        names = [operation.name for operation in self.operations]
        if len(names) != len(set(names)):
            raise ValueError("reasoning operation names must be unique")

    def review_feedback(self, feedback: FeedbackRecord) -> CorrectionReview:
        """Analyze a recorded correction and nearby claims without accepting it."""
        if feedback not in self.interface.workspace.adaptation.feedback:
            raise ValueError("feedback must be recorded before it can be reviewed")

        core = self.interface.workspace.reasoner.core
        actual_id = PropositionId(feedback.actual_proposition_id)
        actual = core.get_proposition(actual_id)
        if actual is None:
            raise RuntimeError(f"feedback target disappeared: {actual_id}")
        challenge = next(
            (
                item
                for item in core.evidence_for(actual_id)
                if str(item.id) == feedback.challenging_evidence_id
            ),
            None,
        )
        if challenge is None or challenge.stance is not EvidenceStance.CHALLENGES:
            raise RuntimeError(
                f"feedback challenge evidence is missing or inconsistent: {feedback.challenging_evidence_id}"
            )

        corrected_analysis = None
        if feedback.corrected_proposition_id is not None:
            corrected_id = PropositionId(feedback.corrected_proposition_id)
            corrected = core.get_proposition(corrected_id)
            if corrected is None:
                raise RuntimeError(f"corrected proposition disappeared: {corrected_id}")
            supporting = next(
                (
                    item
                    for item in core.evidence_for(corrected_id)
                    if str(item.id) == feedback.supporting_evidence_id
                ),
                None,
            )
            if supporting is None or supporting.stance is not EvidenceStance.SUPPORTS:
                raise RuntimeError(
                    "feedback correction evidence is missing or inconsistent: "
                    f"{feedback.supporting_evidence_id}"
                )
            corrected_analysis = self.interface.analyze_error(corrected_id)

        related_claims = tuple(
            GoalAssessment(
                str(proposition.id),
                core.assessment_for(proposition.id),
                self.interface.workspace.reasoner.explainability(
                    proposition.id
                ).steps,
            )
            for proposition in core.propositions()
            if proposition.context == actual.context
            and proposition.subject == actual.subject
            and proposition.predicate.casefold() == actual.predicate.casefold()
            and proposition.scope is actual.scope
            and proposition.quantification is actual.quantification
            and proposition.polarity is Polarity.POSITIVE
        )
        original_analysis = self.interface.analyze_error(actual_id)
        current_trace = snapshot_reasoning_trace(
            self.interface.workspace.reasoner,
            actual_id,
        )
        if feedback.previous_analysis is None:
            change_summary = (
                "No pre-feedback analysis was preserved, so the change in assessment cannot be compared."
            )
        else:
            change_summary = (
                f"Original assessment changed from "
                f"{feedback.previous_analysis.assessment.value} to "
                f"{original_analysis.assessment.value} after feedback was recorded."
            )
        trace_changes = _trace_changes(feedback.previous_trace, current_trace)
        root_cause_candidates = _potential_reasoning_errors(
            self.interface,
            feedback,
            current_trace,
        )
        rule_validations = _validate_feedback_rules(
            self.interface,
            feedback,
        )
        prior_ratings_by_id: dict[str, CorrectionDiagnosisRating] = {}
        for candidate in root_cause_candidates:
            for rating in self.interface.workspace.adaptation.correction_diagnosis_precedents(
                candidate.kind,
                candidate.rule_name,
            ):
                prior_ratings_by_id[rating.rating_id] = rating

        if corrected_analysis is not None:
            recommendation = (
                "The proposed correction currently has direct support. Review the original derivation and related claims; no claim was automatically accepted or withdrawn."
                if corrected_analysis.assessment is PropositionAssessment.SUPPORTED
                else "The proposed correction is not currently supported. Gather or review evidence before revising the original conclusion."
            )
        else:
            recommendation = (
                "The original claim is challenged without a replacement. Review its provenance and seek evidence; do not infer a corrected value."
            )
        return CorrectionReview(
            feedback,
            feedback.previous_analysis,
            feedback.previous_trace,
            original_analysis,
            current_trace,
            corrected_analysis,
            related_claims,
            root_cause_candidates,
            rule_validations,
            change_summary,
            trace_changes,
            recommendation,
            tuple(
                prior_ratings_by_id[key]
                for key in sorted(prior_ratings_by_id)
            ),
        )

    def record_review_candidate_rating(
        self,
        review: CorrectionReview,
        candidate: PotentialReasoningError,
        reward: float,
        *,
        rating_id: str,
        reviewer: str,
        notes: str | None = None,
    ) -> CorrectionDiagnosisRating:
        """Retain explicit feedback about a diagnostic lead, without applying it."""
        if review.feedback not in self.interface.workspace.adaptation.feedback:
            raise ValueError("review feedback must be recorded in this workspace")
        fresh_review = self.review_feedback(review.feedback)
        if candidate not in fresh_review.root_cause_candidates:
            raise ValueError("diagnostic candidate is stale or not part of this review")
        previous_trace = review.feedback.previous_trace
        if previous_trace is None:
            raise ValueError("diagnostic rating requires a saved pre-feedback trace")
        root = next(
            (
                node for node in previous_trace.nodes
                if node.proposition_id == previous_trace.root_proposition_id
            ),
            None,
        )
        if root is None:
            raise ValueError("diagnostic rating trace has no root proposition")
        return self.interface.workspace.adaptation.record_correction_diagnosis_rating(
            rating_id,
            review.feedback.challenging_evidence_id,
            candidate.kind,
            candidate.proposition_id,
            candidate.derivation_id,
            candidate.rule_name,
            root.context,
            reward,
            reviewer=reviewer,
            evidence_ids=candidate.evidence_ids,
            notes=notes,
        )

    def test_rule_revision(
        self,
        feedback: FeedbackRecord,
        revised_rule: TripleRule,
        *,
        max_conclusions: int = 100,
        generated_examples: int = 10,
    ) -> RuleRevisionTestResult:
        """Test a proposed rule revision in a disposable copy of the workspace."""
        if feedback not in self.interface.workspace.adaptation.feedback:
            raise ValueError("feedback must be recorded before a rule revision can be tested")
        if max_conclusions < 1:
            raise ValueError("maximum test conclusions must be positive")
        if not 1 <= generated_examples <= 20:
            raise ValueError("generated example count must be between 1 and 20")

        previous_trace = feedback.previous_trace
        if previous_trace is None:
            raise ValueError("feedback has no preserved reasoning trace")
        implicated_rule_names = {
            derivation.rule
            for node in previous_trace.nodes
            for derivation in node.derivations
        }
        saved_definitions = dict(feedback.previous_rule_definitions)
        if revised_rule.name not in implicated_rule_names or revised_rule.name not in saved_definitions:
            raise ValueError(
                "revised rule must match a rule in the feedback-time derivation"
            )

        raw_definition = json.loads(saved_definitions[revised_rule.name])
        if not isinstance(raw_definition, dict):
            raise RuntimeError(
                f"saved rule definition is invalid: {revised_rule.name}"
            )
        original_rule = TripleRule.from_dict(raw_definition)
        core = self.interface.workspace.reasoner.core
        target = core.get_proposition(
            PropositionId(feedback.actual_proposition_id)
        )
        if target is None:
            raise RuntimeError(
                f"feedback target disappeared: {feedback.actual_proposition_id}"
            )

        def finish(result: RuleRevisionTestResult) -> RuleRevisionTestResult:
            self.interface.workspace.adaptation.record_rule_revision_test(
                RuleRevisionTestRecord(
                    feedback.challenging_evidence_id,
                    revised_rule.name,
                    json.dumps(
                        revised_rule.to_dict(),
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
                    result.evaluated,
                    result.conclusion_count,
                    result.conclusions,
                    result.directly_supported_prediction_ids,
                    result.counterexample_proposition_ids,
                    result.inconclusive_predictions,
                    result.generated_example_results,
                    result.truncated,
                    result.note,
                    result.related_rule_results,
                    result.held_out_results,
                )
            )
            return result

        if not _rules_scoped_to((revised_rule,), target.context):
            return finish(RuleRevisionTestResult(
                revised_rule.name,
                False,
                0,
                (),
                (),
                (),
                (),
                (),
                (),
                False,
                "Revision was not tested because its patterns are not all explicitly scoped to the feedback context.",
            ))
        current_rule = next(
            (
                rule
                for rule in self.interface.rules()
                if rule.name == original_rule.name
            ),
            None,
        )
        if current_rule != original_rule:
            return finish(RuleRevisionTestResult(
                revised_rule.name,
                False,
                0,
                (),
                (),
                (),
                (),
                (),
                (),
                False,
                "Revision was not tested because the feedback-time rule is no longer registered unchanged.",
            ))

        sandbox = TripleReasoner.from_dict(
            self.interface.workspace.reasoner.to_dict()
        )
        sandbox.core.remove_rule_engine_derivations(
            (revised_rule.name,),
            context_scope=(target.context,),
        )
        results = TripleRuleEngine(sandbox).apply(
            revised_rule,
            max_new=max_conclusions + 1,
        )
        truncated = len(results) > max_conclusions
        tested_results = results[:max_conclusions]
        existing_predictions = tuple(
            existing
            for result in tested_results
            if (existing := _matching_proposition(core, result.conclusion))
            is not None
        )
        predicted_ids = tuple(
            str(proposition.id) for proposition in dict.fromkeys(existing_predictions)
        )
        direct_support_ids = tuple(
            str(proposition.id)
            for proposition in dict.fromkeys(existing_predictions)
            if _has_direct_support(core, proposition.id)
        )
        counterexample_ids = tuple(
            sorted(
                {
                    str(candidate.id)
                    for result in tested_results
                    for candidate in core.propositions()
                    if _are_opposite_claims(candidate, result.conclusion)
                    and core.assessment_for(candidate.id)
                    is PropositionAssessment.SUPPORTED
                    and _has_direct_support(core, candidate.id)
                }
            )
        )
        inconclusive_predictions = tuple(
            _render_proposition(sandbox, result.conclusion.id)
            for result in tested_results
            if not (
                (existing := _matching_proposition(core, result.conclusion))
                is not None
                and _has_direct_support(core, existing.id)
            )
            and not any(
                _are_opposite_claims(candidate, result.conclusion)
                and core.assessment_for(candidate.id)
                is PropositionAssessment.SUPPORTED
                and _has_direct_support(core, candidate.id)
                for candidate in core.propositions()
            )
        )
        generated_results = _test_generated_rule_examples(
            self.interface,
            revised_rule,
            target.context,
            generated_examples,
        )
        related_rule_results = _compare_related_rule_predictions(
            self.interface,
            original_rule,
            revised_rule,
            target.context,
            max_conclusions=max_conclusions,
        )
        held_out_results = _test_held_out_predictions(
            self.interface,
            revised_rule,
            target.context,
            direct_support_ids,
            max_conclusions=max_conclusions,
        )
        return finish(RuleRevisionTestResult(
            revised_rule.name,
            True,
            len(tested_results),
            tuple(
                _render_proposition(sandbox, result.conclusion.id)
                for result in tested_results
            ),
            predicted_ids,
            direct_support_ids,
            counterexample_ids,
            inconclusive_predictions,
            generated_results,
            truncated,
            "Revision was tested against existing supported/inferred premises in an isolated copy. Direct support and opposite-claim matches are evidence checks, not approval; inconclusive predictions remain unresolved, and the proposed rule was not installed. Related-rule results compare bounded isolated replays of predicate-connected rules. Held-out results remove each target conclusion's evidence and derivations before reapplying the proposed rule.",
            related_rule_results,
            held_out_results,
        ))

    def run(
        self, task: ReasoningTask, *, task_id: str | None = None
    ) -> ReasoningReport:
        """Run and persist a task summary that can be inspected or resumed."""
        self._validate_task(task)
        stable_id = str(uuid4()) if task_id is None else task_id
        task_record = {
            "objective": task.objective,
            "goal_ids": list(task.goal_ids),
            "context": task.context,
            "focus_referents": list(task.focus_referents),
            "max_steps": task.max_steps,
            "max_inferences": task.max_inferences,
            "explain_supported_goals": task.explain_supported_goals,
            "plan_unresolved_goals": task.plan_unresolved_goals,
            "query_patterns": [
                {
                    "subject": item.subject,
                    "predicate": item.predicate,
                    "object": item.object,
                    "predicate_any": list(item.predicate_any),
                }
                for item in task.query_patterns
            ],
        }
        run_number = self.interface.begin_reasoning_run(stable_id, task_record)

        def checkpoint(progress: dict[str, object]) -> None:
            self.interface.record_reasoning_run(
                stable_id,
                task_record,
                progress,
                run_number=run_number,
            )

        report = self._run(task, checkpoint=checkpoint)
        report = replace(report, task_id=stable_id)
        self.interface.record_reasoning_run(
            stable_id,
            task_record,
            {
                "status": report.status.value,
                "stop_reason": report.stop_reason.value,
                "adequacy": {
                    "status": report.adequacy.status.value,
                    "resolved_goal_ids": list(report.adequacy.resolved_goal_ids),
                    "unresolved_goal_ids": list(report.adequacy.unresolved_goal_ids),
                    "unresolved_query_count": report.adequacy.unresolved_query_count,
                    "unresolved_query_descriptions": list(report.adequacy.unresolved_query_descriptions),
                    "limitations": list(report.adequacy.limitations),
                },
                "selection_records": [
                    {
                        "selected_operation": item.selected_operation,
                        "rationale": item.rationale,
                        "applicability_diagnostics": [
                            {
                                "operation": diagnostic.operation,
                                "status": diagnostic.status,
                                "reason": diagnostic.reason,
                                "checked_conditions": list(diagnostic.checked_conditions),
                            }
                            for diagnostic in item.applicability_diagnostics
                        ],
                        "candidates": [
                            {
                                "name": candidate.name,
                                "rationale": candidate.rationale,
                                "expected_progress": candidate.expected_progress,
                                "relevance": candidate.relevance,
                                "risk": candidate.risk,
                                "cost": candidate.cost,
                                "base_utility": candidate.base_utility,
                                "feedback_count": candidate.feedback_count,
                                "feedback_mean_reward": candidate.feedback_mean_reward,
                                "feedback_adjustment": candidate.feedback_adjustment,
                                "final_utility": candidate.final_utility,
                            }
                            for candidate in item.candidates
                        ],
                    }
                    for item in report.selection_records
                ],
                "goals": [
                    {
                        "proposition_id": item.proposition_id,
                        "assessment": item.assessment.value,
                        "explanation": list(item.explanation),
                    }
                    for item in report.goals
                ],
                "steps": [
                    {
                        "operation": item.operation,
                        "rationale": item.rationale,
                        "utility": item.utility,
                        "summary": item.summary,
                        "made_progress": item.made_progress,
                        "feedback_count": item.feedback_count,
                        "feedback_mean_reward": item.feedback_mean_reward,
                        "feedback_scope": item.feedback_scope,
                    }
                    for item in report.steps
                ],
                "unresolved_goal_ids": list(report.unresolved_goal_ids),
                "query_results": [
                    {
                        "pattern": {
                            "subject": item.pattern.subject,
                            "predicate": item.pattern.predicate,
                            "object": item.pattern.object,
                        },
                        "matches": [
                            {
                                "proposition_id": match.proposition_id,
                                "claim": match.claim,
                                "assessment": match.assessment.value,
                                "evidence": [list(pair) for pair in match.evidence],
                                "explanation": list(match.explanation),
                                "source_reliability_note": match.source_reliability_note,
                                "source_profiles": [
                                    {
                                        "source": profile.source,
                                        "evidence_ids": list(profile.evidence_ids),
                                        "stances": list(profile.stances),
                                        "origins": list(profile.origins),
                                        "confidence_values": list(profile.confidence_values),
                                        "contents": list(profile.contents),
                                        "reliability_review_count": profile.reliability_review_count,
                                        "reliability_mean_reward": profile.reliability_mean_reward,
                                        "reliability_scope": profile.reliability_scope,
                                        "reliability_review_ids": list(profile.reliability_review_ids),
                                    }
                                    for profile in match.source_profiles
                                ],
                            }
                            for match in item.matches
                        ],
                        "resolved": item.resolved,
                        "next_question": item.next_question,
                    }
                    for item in report.query_results
                ],
                "unresolved_query_patterns": [
                    {
                        "subject": item.subject,
                        "predicate": item.predicate,
                        "object": item.object,
                    }
                    for item in report.unresolved_query_patterns
                ],
                "information_gaps": [
                    {
                        "proposition_id": item.proposition_id,
                        "assessment": item.assessment.value,
                        "evidence": [list(pair) for pair in item.evidence],
                        "next_question": item.next_question,
                        "source_reliability_note": item.source_reliability_note,
                        "source_profiles": [
                            {
                                "source": profile.source,
                                "evidence_ids": list(profile.evidence_ids),
                                "stances": list(profile.stances),
                                "origins": list(profile.origins),
                                "confidence_values": list(profile.confidence_values),
                                "contents": list(profile.contents),
                                "reliability_review_count": profile.reliability_review_count,
                                "reliability_mean_reward": profile.reliability_mean_reward,
                                "reliability_scope": profile.reliability_scope,
                                "reliability_review_ids": list(profile.reliability_review_ids),
                            }
                            for profile in item.source_profiles
                        ],
                    }
                    for item in report.information_gaps
                ],
            },
            run_number=run_number,
        )
        return report

    def resume(self, task_id: str) -> ReasoningReport:
        """Reassess current knowledge and continue a previously saved task."""
        record = self.interface.reasoning_task(task_id)
        raw = record["task"]
        if not isinstance(raw, dict):
            raise RuntimeError("saved reasoning task definition is invalid")
        task = ReasoningTask(
            str(raw["objective"]),
            tuple(str(item) for item in raw["goal_ids"]),
            raw["context"],
            tuple(str(item) for item in raw.get("focus_referents", [])),
            int(raw.get("max_steps", 8)),
            int(raw.get("max_inferences", 1_000)),
            bool(raw.get("explain_supported_goals", False)),
            bool(raw.get("plan_unresolved_goals", False)),
            tuple(
                ReasoningQueryPattern(
                    item.get("subject"), item.get("predicate"), item.get("object"),
                    tuple(item.get("predicate_any", [])),
                )
                for item in raw.get("query_patterns", [])
            ),
        )
        self.interface.mark_unfinished_reasoning_runs_interrupted(task_id)
        return self.run(task, task_id=task_id)

    def _operation_feedback(
        self,
        task: ReasoningTask,
        operation_name: str,
    ) -> tuple[int, float, str]:
        count, score, scope = self.interface.workspace.adaptation.reasoning_feedback_value(
            context=task.context or "__unscoped__",
            action=f"reasoning-operation:{operation_name}",
            strategy="reasoning-controller-v1",
        )
        if scope == "exact rule":
            scope = "exact operation"
        elif scope == "strategy":
            scope = "controller strategy"
        return count, float(score), scope

    def _run(
        self,
        task: ReasoningTask,
        *,
        checkpoint: Callable[[dict[str, object]], None] | None = None,
    ) -> ReasoningReport:
        self._validate_task(task)
        completed: set[str] = set()
        steps: list[ReasoningStep] = []
        contrasts: list[EvidenceContrast] = []
        discovered_rules: list[DeliberatedRule] = []
        abductive_candidates: list[AbductiveCandidate] = []
        plans: list[ReasoningPlan] = []
        query_results: list[QueryPatternResult] = []
        inference_incomplete = False
        selection_records: list[OperationSelectionRecord] = []

        def persist_progress(current_goals: tuple[GoalAssessment, ...]) -> None:
            if checkpoint is None:
                return
            partial_gaps = self._information_gaps(task, current_goals)
            checkpoint(
                {
                    "status": "RUNNING",
                    "stop_reason": "IN_PROGRESS",
                    "selection_records": [
                        {
                            "selected_operation": item.selected_operation,
                            "rationale": item.rationale,
                            "applicability_diagnostics": [
                                {
                                    "operation": diagnostic.operation,
                                    "status": diagnostic.status,
                                    "reason": diagnostic.reason,
                                    "checked_conditions": list(diagnostic.checked_conditions),
                                }
                                for diagnostic in item.applicability_diagnostics
                            ],
                            "candidates": [
                                {
                                    "name": candidate.name,
                                    "base_utility": candidate.base_utility,
                                    "feedback_adjustment": candidate.feedback_adjustment,
                                    "final_utility": candidate.final_utility,
                                }
                                for candidate in item.candidates
                            ],
                        }
                        for item in selection_records
                    ],
                    "goals": [
                        {
                            "proposition_id": item.proposition_id,
                            "assessment": item.assessment.value,
                            "explanation": list(item.explanation),
                        }
                        for item in current_goals
                    ],
                    "steps": [
                        {
                            "operation": item.operation,
                            "rationale": item.rationale,
                            "utility": item.utility,
                            "summary": item.summary,
                            "made_progress": item.made_progress,
                            "feedback_count": item.feedback_count,
                            "feedback_mean_reward": item.feedback_mean_reward,
                            "feedback_scope": item.feedback_scope,
                        }
                        for item in steps
                    ],
                    "unresolved_goal_ids": [
                        item.proposition_id
                        for item in current_goals
                        if item.assessment
                        not in {
                            PropositionAssessment.SUPPORTED,
                            PropositionAssessment.INFERRED,
                        }
                    ],
                    "query_results": [
                        {
                            "pattern": {
                                "subject": item.pattern.subject,
                                "predicate": item.pattern.predicate,
                                "object": item.pattern.object,
                                "predicate_any": list(item.pattern.predicate_any),
                            },
                            "matches": [
                                {
                                    "proposition_id": match.proposition_id,
                                    "claim": match.claim,
                                    "assessment": match.assessment.value,
                                    "evidence": [list(pair) for pair in match.evidence],
                                }
                                for match in item.matches
                            ],
                            "resolved": item.resolved,
                            "next_question": item.next_question,
                        }
                        for item in query_results
                    ],
                    "information_gaps": [
                        {
                            "proposition_id": gap.proposition_id,
                            "assessment": gap.assessment.value,
                            "evidence": [list(pair) for pair in gap.evidence],
                            "next_question": gap.next_question,
                        }
                        for gap in partial_gaps
                    ],
                }
            )

        while True:
            goals = self._assess_goals(task)
            state = ReasoningState(
                self.interface, task, goals, frozenset(completed)
            )
            operation_evaluations = [
                (
                    operation,
                    proposal := operation.propose(state),
                    _operation_applicability_diagnostic(
                        operation, state, proposal
                    ),
                )
                for operation in self.operations
            ]
            applicability_diagnostics = tuple(
                item[2] for item in operation_evaluations
            )
            proposals = [
                (proposal, operation)
                for operation, proposal, _diagnostic in operation_evaluations
                if proposal is not None and operation.name not in completed
            ]
            if not proposals:
                selection_records.append(OperationSelectionRecord(
                    (),
                    None,
                    "No registered operation declared itself applicable to the current task state.",
                    applicability_diagnostics,
                ))
                break

            evaluated_proposals = []
            for proposal, operation in proposals:
                count, mean_reward, scope = self._operation_feedback(
                    task, proposal.name
                )
                adjustment = 0.1 * mean_reward if count else 0.0
                evaluated_proposals.append(
                    (
                        proposal,
                        operation,
                        proposal.utility + adjustment,
                        count,
                        mean_reward if count else None,
                        scope,
                    )
                )
            candidate_scores = tuple(
                OperationCandidateScore(
                    item[0].name,
                    item[0].rationale,
                    item[0].expected_progress,
                    item[0].relevance,
                    item[0].risk,
                    item[0].cost,
                    item[0].utility,
                    item[3],
                    item[4],
                    item[2] - item[0].utility,
                    item[2],
                )
                for item in sorted(
                    evaluated_proposals,
                    key=lambda value: (-value[2], value[0].name),
                )
            )
            if len(steps) >= task.max_steps:
                selection_records.append(OperationSelectionRecord(
                    candidate_scores,
                    None,
                    "Useful operations remained applicable, but the task step budget was exhausted before another could run.",
                    applicability_diagnostics,
                ))
                return self._report(
                    task,
                    goals,
                    contrasts,
                    steps,
                    ReasoningStatus.BUDGET_EXHAUSTED,
                    StopReason.STEP_BUDGET_EXHAUSTED,
                    discovered_rules,
                    abductive_candidates,
                    plans,
                    query_results,
                    selection_records,
                )

            (
                proposal,
                selected,
                selected_utility,
                feedback_count,
                feedback_mean_reward,
                feedback_scope,
            ) = max(
                evaluated_proposals,
                key=lambda item: (
                    item[2],
                    item[0].relevance,
                    item[0].expected_progress,
                    item[0].name,
                ),
            )
            selection_records.append(OperationSelectionRecord(
                candidate_scores,
                selected.name,
                "Selected the highest adjusted utility; ties are resolved by relevance, expected progress, then operation name.",
                applicability_diagnostics,
            ))
            step_rationale = (
                proposal.rationale
                if not feedback_count
                else (
                    f"{proposal.rationale} Historical evaluator feedback: "
                    f"{feedback_count} rating(s), mean reward "
                    f"{feedback_mean_reward:.3f} ({feedback_scope}); "
                    "bounded selection adjustment applied."
                )
            )
            steps.append(
                ReasoningStep(
                    selected.name,
                    step_rationale,
                    selected_utility,
                    "Operation started; outcome not yet recorded.",
                    False,
                    feedback_count,
                    feedback_mean_reward,
                    feedback_scope,
                )
            )
            persist_progress(goals)
            try:
                outcome = selected.execute(state)
            except Exception as error:
                steps[-1] = ReasoningStep(
                    selected.name,
                    step_rationale,
                    selected_utility,
                    f"Operation failed ({type(error).__name__}); no outcome was recorded.",
                    False,
                    feedback_count,
                    feedback_mean_reward,
                    feedback_scope,
                )
                persist_progress(goals)
                raise
            completed.add(selected.name)
            contrasts.extend(outcome.contrasts)
            discovered_rules.extend(outcome.discovered_rules)
            abductive_candidates.extend(outcome.abductive_candidates)
            plans.extend(outcome.plans)
            query_results.extend(outcome.query_results)
            if outcome.inference is not None and not outcome.inference.converged:
                inference_incomplete = True
            updated_goals = self._assess_goals(task)
            made_progress = self._goal_progress(goals, updated_goals)
            if outcome.contrasts:
                made_progress = True
            if outcome.discovered_rules:
                made_progress = True
            if outcome.abductive_candidates:
                made_progress = True
            if any(item.result.found for item in outcome.plans):
                made_progress = True
            if outcome.inference is not None and outcome.inference.inferences:
                made_progress = True
            if outcome.query_results:
                made_progress = True
            steps[-1] = ReasoningStep(
                selected.name,
                step_rationale,
                selected_utility,
                outcome.summary,
                made_progress,
                feedback_count,
                feedback_mean_reward,
                feedback_scope,
            )
            persist_progress(updated_goals)
            if inference_incomplete:
                break
            if updated_goals and all(
                item.assessment
                in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
                for item in updated_goals
            ) and (
                not task.query_patterns
                or "lookup_goal_patterns" in completed
            ):
                break

        final_goals = self._assess_goals(task)
        unresolved = tuple(
            item.proposition_id
            for item in final_goals
            if item.assessment
            not in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
        )
        query_results_by_pattern = {item.pattern: item for item in query_results}
        unresolved_patterns = tuple(
            pattern
            for pattern in task.query_patterns
            if pattern not in query_results_by_pattern
            or not query_results_by_pattern[pattern].resolved
        )
        if inference_incomplete:
            status = ReasoningStatus.BUDGET_EXHAUSTED
            stop_reason = StopReason.OPERATION_BUDGET_EXHAUSTED
        elif not unresolved and not unresolved_patterns:
            status = ReasoningStatus.COMPLETE
            stop_reason = StopReason.ALL_GOALS_SUPPORTED
        else:
            status = ReasoningStatus.UNRESOLVED
            stop_reason = StopReason.NO_APPLICABLE_OPERATION
        return self._report(
            task,
            final_goals,
            contrasts,
            steps,
            status,
            stop_reason,
            discovered_rules,
            abductive_candidates,
            plans,
            query_results,
            selection_records,
        )

    def _validate_task(self, task: ReasoningTask) -> None:
        core = self.interface.workspace.reasoner.core
        for proposition_id in task.goal_ids:
            proposition = core.get_proposition(PropositionId(proposition_id))
            if proposition is None:
                raise KeyError(f"unknown goal proposition ID: {proposition_id}")
            if proposition.context != task.context:
                raise ValueError(
                    "each goal proposition context must match the reasoning task context"
                )
        for referent_id in task.focus_referents:
            core.resolve_referent(referent_id)

    def _assess_goals(self, task: ReasoningTask) -> tuple[GoalAssessment, ...]:
        reasoner = self.interface.workspace.reasoner
        assessments = []
        for raw_id in task.goal_ids:
            proposition_id = PropositionId(raw_id)
            explanation = reasoner.explainability(proposition_id)
            assessments.append(
                GoalAssessment(
                    raw_id,
                    self.interface.inspect(proposition_id).assessment,
                    explanation.steps,
                )
            )
        return tuple(assessments)

    @staticmethod
    def _goal_progress(
        before: tuple[GoalAssessment, ...],
        after: tuple[GoalAssessment, ...],
    ) -> bool:
        return any(
            previous.assessment
            not in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
            and current.assessment
            in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
            for previous, current in zip(before, after, strict=True)
        )

    def _report(
        self,
        task: ReasoningTask,
        goals: tuple[GoalAssessment, ...],
        contrasts: list[EvidenceContrast],
        steps: list[ReasoningStep],
        status: ReasoningStatus,
        stop_reason: StopReason,
        discovered_rules: list[DeliberatedRule],
        abductive_candidates: list[AbductiveCandidate],
        plans: list[ReasoningPlan],
        query_results: list[QueryPatternResult],
        selection_records: list[OperationSelectionRecord],
    ) -> ReasoningReport:
        unresolved = tuple(
            item.proposition_id
            for item in goals
            if item.assessment
            not in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
        )
        query_results_by_pattern = {item.pattern: item for item in query_results}
        unresolved_patterns = tuple(
            pattern
            for pattern in task.query_patterns
            if pattern not in query_results_by_pattern
            or not query_results_by_pattern[pattern].resolved
        )
        return ReasoningReport(
            task.objective,
            status,
            stop_reason,
            goals,
            tuple(contrasts),
            tuple(steps),
            unresolved,
            self._information_gaps(task, goals),
            tuple(discovered_rules),
            tuple(abductive_candidates),
            tuple(plans),
            None,
            tuple(query_results),
            unresolved_patterns,
            tuple(selection_records),
            self._adequacy_review(
                status, stop_reason, goals, unresolved_patterns, query_results
            ),
        )

    @staticmethod
    def _adequacy_review(
        status: ReasoningStatus,
        stop_reason: StopReason,
        goals: tuple[GoalAssessment, ...],
        unresolved_patterns: tuple[ReasoningQueryPattern, ...],
        query_results: list[QueryPatternResult],
    ) -> ReasoningAdequacyReview:
        resolved_ids = tuple(
            item.proposition_id
            for item in goals
            if item.assessment in {
                PropositionAssessment.SUPPORTED,
                PropositionAssessment.INFERRED,
            }
        )
        unresolved_ids = tuple(
            item.proposition_id
            for item in goals
            if item.assessment not in {
                PropositionAssessment.SUPPORTED,
                PropositionAssessment.INFERRED,
            }
        )
        assessments = {item.assessment for item in goals}
        unresolved_results = tuple(
            item for item in query_results if not item.resolved
        )
        query_assessments = {
            match.assessment
            for result in unresolved_results
            for match in result.matches
        }
        query_has_supported_dispute = any(
            result.matches
            and all(
                match.assessment in {
                    PropositionAssessment.SUPPORTED,
                    PropositionAssessment.INFERRED,
                }
                for match in result.matches
            )
            for result in unresolved_results
        )
        all_assessments = assessments | query_assessments
        if status is ReasoningStatus.BUDGET_EXHAUSTED:
            adequacy_status = ReasoningAdequacyStatus.BUDGET_EXHAUSTED
        elif status is ReasoningStatus.COMPLETE:
            adequacy_status = ReasoningAdequacyStatus.TASK_CRITERIA_MET
        elif (
            PropositionAssessment.CONFLICTING in all_assessments
            or query_has_supported_dispute
        ):
            adequacy_status = ReasoningAdequacyStatus.CONFLICTING_EVIDENCE
        elif PropositionAssessment.CHALLENGED in all_assessments:
            adequacy_status = ReasoningAdequacyStatus.CHALLENGED_EVIDENCE
        elif unresolved_ids or any(result.matches for result in unresolved_results):
            adequacy_status = ReasoningAdequacyStatus.UNRESOLVED_EVIDENCE
        else:
            adequacy_status = ReasoningAdequacyStatus.SEARCH_EXHAUSTED
        descriptions = tuple(
            " ".join(
                value or "?"
                for value in (
                    pattern.subject,
                    pattern.predicate or "|".join(pattern.predicate_any) or None,
                    pattern.object,
                )
            )
            for pattern in unresolved_patterns
        )
        return ReasoningAdequacyReview(
            adequacy_status,
            resolved_ids,
            unresolved_ids,
            len(unresolved_patterns),
            descriptions,
            stop_reason,
        )

    def _information_gaps(
        self,
        task: ReasoningTask,
        goals: tuple[GoalAssessment, ...],
    ) -> tuple[InformationGap, ...]:
        core = self.interface.workspace.reasoner.core
        gaps: list[InformationGap] = []
        for goal in goals:
            if goal.assessment not in {
                PropositionAssessment.UNKNOWN,
                PropositionAssessment.CHALLENGED,
                PropositionAssessment.CONFLICTING,
            }:
                continue
            proposition = core.get_proposition(PropositionId(goal.proposition_id))
            if proposition is None:
                raise RuntimeError(
                    f"reasoning goal disappeared during execution: {goal.proposition_id}"
                )
            arguments = {
                argument.role: _referent_label(core, str(argument.referent))
                for argument in proposition.arguments
            }
            claim = (
                f"({arguments.get('SUBJECT', '?')} {proposition.predicate} "
                f"{arguments.get('OBJECT', '?')}"
            )
            extra_roles = sorted(set(arguments) - {"SUBJECT", "OBJECT"})
            if extra_roles:
                claim += "".join(
                    f" {role}={arguments[role]}" for role in extra_roles
                )
            claim += ")"
            evidence = tuple(
                (str(item.id), item.stance.value)
                for item in core.evidence_for(proposition.id)
            )
            evidence_by_source: dict[str, list[Evidence]] = {}
            for item in core.evidence_for(proposition.id):
                evidence_by_source.setdefault(item.source, []).append(item)
            source_profiles = tuple(
                _evidence_source_profile(
                    self.interface, source, records, task.context
                )
                for source, records in sorted(evidence_by_source.items())
            )
            source_reliability_note = _source_reliability_note(source_profiles)
            if goal.assessment is PropositionAssessment.UNKNOWN:
                next_question = f"What direct source or observation bears on {claim}?"
            elif goal.assessment is PropositionAssessment.CHALLENGED:
                next_question = f"What additional evidence could assess the challenge to {claim}?"
            else:
                next_question = f"Which sources should be reviewed to resolve conflicting evidence about {claim}?"
            gaps.append(
                InformationGap(
                    goal.proposition_id,
                    claim,
                    task.context,
                    goal.assessment,
                    evidence,
                    next_question,
                    source_profiles,
                    source_reliability_note,
                )
            )
        return tuple(gaps)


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


def _trace_changes(
    previous: ReasoningTraceSnapshot | None,
    current: ReasoningTraceSnapshot,
) -> tuple[str, ...]:
    if previous is None:
        return ("No pre-feedback provenance trace was preserved.",)

    changes: list[str] = []
    previous_nodes = {item.proposition_id: item for item in previous.nodes}
    current_nodes = {item.proposition_id: item for item in current.nodes}
    previous_root = previous_nodes.get(previous.root_proposition_id)
    current_root = current_nodes.get(current.root_proposition_id)
    if previous_root is not None and current_root is not None:
        if previous_root.assessment is not current_root.assessment:
            changes.append(
                f"Root assessment changed from {previous_root.assessment.value} to {current_root.assessment.value}."
            )

    previous_evidence = {
        evidence.id
        for node in previous.nodes
        for evidence in node.evidence
    }
    current_evidence = {
        evidence.id
        for node in current.nodes
        for evidence in node.evidence
    }
    added_evidence = tuple(sorted(current_evidence - previous_evidence))
    removed_evidence = tuple(sorted(previous_evidence - current_evidence))
    if added_evidence:
        changes.append(f"Evidence added since review baseline: {', '.join(added_evidence)}.")
    if removed_evidence:
        changes.append(f"Evidence no longer present: {', '.join(removed_evidence)}.")

    previous_derivations = {
        derivation.id
        for node in previous.nodes
        for derivation in node.derivations
    }
    current_derivations = {
        derivation.id
        for node in current.nodes
        for derivation in node.derivations
    }
    added_derivations = tuple(sorted(current_derivations - previous_derivations))
    removed_derivations = tuple(sorted(previous_derivations - current_derivations))
    if added_derivations:
        changes.append(
            f"Derivations added since review baseline: {', '.join(added_derivations)}."
        )
    if removed_derivations:
        changes.append(
            f"Derivations no longer present: {', '.join(removed_derivations)}."
        )
    return tuple(changes) or ("No provenance changes were detected.",)


def _potential_reasoning_errors(
    interface: DeveloperInterface,
    feedback: FeedbackRecord,
    current: ReasoningTraceSnapshot,
) -> tuple[PotentialReasoningError, ...]:
    previous = feedback.previous_trace
    if previous is None:
        return ()

    previous_nodes = {item.proposition_id: item for item in previous.nodes}
    current_nodes = {item.proposition_id: item for item in current.nodes}
    previous_rules = dict(feedback.previous_rule_definitions)
    current_rules = {
        rule.name: json.dumps(rule.to_dict(), sort_keys=True, separators=(",", ":"))
        for rule in interface.rules()
    }
    new_evidence_ids = {
        evidence.id
        for node in current.nodes
        for evidence in node.evidence
    } - {
        evidence.id
        for node in previous.nodes
        for evidence in node.evidence
    }
    findings: list[PotentialReasoningError] = []
    root = previous_nodes.get(previous.root_proposition_id)
    if root is None:
        return ()

    for derivation in root.derivations:
        rule_snapshot = previous_rules.get(derivation.rule)
        current_rule = current_rules.get(derivation.rule)
        if rule_snapshot is not None and current_rule is None:
            findings.append(
                PotentialReasoningError(
                    "RULE_NO_LONGER_REGISTERED",
                    root.proposition_id,
                    derivation.id,
                    derivation.rule,
                    (),
                    "The derivation used a rule that is not currently registered; this is a review lead, not proof the rule was invalid.",
                )
            )
        elif (
            rule_snapshot is not None
            and current_rule is not None
            and rule_snapshot != current_rule
        ):
            findings.append(
                PotentialReasoningError(
                    "RULE_DEFINITION_CHANGED",
                    root.proposition_id,
                    derivation.id,
                    derivation.rule,
                    (),
                    "The registered rule definition differs from its feedback-time snapshot; this does not establish that the earlier application was wrong.",
                )
            )

        for premise_id in derivation.premise_ids:
            before = previous_nodes.get(premise_id)
            after = current_nodes.get(premise_id)
            if before is None or after is None:
                continue
            if (
                before.assessment
                in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
                and after.assessment
                in {
                    PropositionAssessment.UNKNOWN,
                    PropositionAssessment.CHALLENGED,
                    PropositionAssessment.CONFLICTING,
                }
            ):
                premise_evidence = tuple(
                    evidence.id
                    for evidence in after.evidence
                    if evidence.id in new_evidence_ids
                )
                findings.append(
                    PotentialReasoningError(
                        "PREMISE_SUPPORT_CHANGED",
                        premise_id,
                        derivation.id,
                        derivation.rule,
                        premise_evidence,
                        f"A premise's assessment changed from {before.assessment.value} to {after.assessment.value}; review that premise and its new evidence before attributing the conclusion's error.",
                    )
                )

        if (
            not any(
                item.derivation_id == derivation.id
                for item in findings
            )
            and any(
                evidence.id == feedback.challenging_evidence_id
                for node in current.nodes
                for evidence in node.evidence
            )
        ):
            findings.append(
                PotentialReasoningError(
                    "DERIVATION_REVIEW_REQUIRED",
                    root.proposition_id,
                    derivation.id,
                    derivation.rule,
                    (feedback.challenging_evidence_id,),
                    "The derived conclusion was challenged while no premise-support change or rule-definition change was detected; review rule validity, exceptions, and missing conditions. This is not a root-cause finding.",
                )
            )
    return tuple(findings)


def _validate_feedback_rules(
    interface: DeveloperInterface,
    feedback: FeedbackRecord,
) -> tuple[RuleValidationResult, ...]:
    if feedback.previous_trace is None:
        return ()
    prior_rule_names = {
        derivation.rule
        for node in feedback.previous_trace.nodes
        for derivation in node.derivations
    }
    definitions = dict(feedback.previous_rule_definitions)
    if not prior_rule_names or not definitions:
        return ()

    original_core = interface.workspace.reasoner.core
    target = original_core.get_proposition(
        PropositionId(feedback.actual_proposition_id)
    )
    if target is None:
        raise RuntimeError(f"feedback target disappeared: {feedback.actual_proposition_id}")

    registered_rules = {rule.name: rule for rule in interface.rules()}
    validations: list[RuleValidationResult] = []
    for rule_name in sorted(prior_rule_names & definitions.keys()):
        saved = json.loads(definitions[rule_name])
        if not isinstance(saved, dict):
            raise RuntimeError(f"saved rule definition is invalid: {rule_name}")
        rule = TripleRule.from_dict(saved)
        if not _rules_scoped_to((rule,), target.context):
            validations.append(
                RuleValidationResult(
                    rule_name,
                    False,
                    0,
                    (),
                    (),
                    "Rule validation was skipped because its patterns are not all explicitly scoped to the feedback context.",
                )
            )
            continue

        current_rule = registered_rules.get(rule_name)
        if current_rule is None:
            validations.append(
                RuleValidationResult(
                    rule_name,
                    False,
                    0,
                    (),
                    (),
                    "Rule validation was skipped because the feedback-time rule is no longer registered.",
                )
            )
            continue
        if current_rule != rule:
            validations.append(
                RuleValidationResult(
                    rule_name,
                    False,
                    0,
                    (),
                    (),
                    "Rule validation was skipped because its current definition differs from the feedback-time rule.",
                )
            )
            continue

        sandbox = TripleReasoner.from_dict(interface.workspace.reasoner.to_dict())
        sandbox.core.remove_rule_engine_derivations(
            (rule_name,),
            context_scope=(target.context,),
        )
        engine = TripleRuleEngine(sandbox)
        results = engine.apply(rule, max_new=100)
        predictions = tuple(
            _render_proposition(sandbox, result.conclusion.id)
            for result in results
        )
        counterexamples = tuple(
            sorted(
                str(candidate.id)
                for result in results
                for candidate in original_core.propositions()
                if _are_opposite_claims(
                    candidate,
                    result.conclusion,
                )
                and original_core.assessment_for(candidate.id)
                is PropositionAssessment.SUPPORTED
                and any(
                    evidence.stance is EvidenceStance.SUPPORTS
                    for evidence in original_core.evidence_for(candidate.id)
                )
            )
        )
        validations.append(
            RuleValidationResult(
                rule_name,
                True,
                len(results),
                predictions,
                counterexamples,
                "Rule was applied in an isolated copy using current supported/inferred premises; counterexamples are directly supported opposite claims in the original workspace. This is a bounded diagnostic, not rule approval.",
            )
        )
    return tuple(validations)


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


def _test_held_out_predictions(
    interface: DeveloperInterface,
    revised_rule: TripleRule,
    context: str | None,
    directly_supported_prediction_ids: tuple[str, ...],
    *,
    max_conclusions: int,
    max_examples: int = 20,
) -> tuple[str, ...]:
    """Leave out direct conclusion evidence, then check whether premises predict it."""
    core = interface.workspace.reasoner.core
    targets = tuple(
        proposition
        for proposition_id in directly_supported_prediction_ids[:max_examples]
        if (proposition := core.get_proposition(PropositionId(proposition_id)))
        is not None
    )
    if not targets:
        return (
            "No directly supported revised-rule prediction was available for leave-one-conclusion-evidence-out checks.",
        )

    scoped_rule_names = tuple(
        rule.name for rule in _rules_scoped_to(interface.rules(), context)
    )
    results = [
        f"Held out conclusion evidence for {len(targets)} directly supported prediction(s) "
        f"(maximum {max_examples}); each replay is capped at {max_conclusions} conclusions."
    ]
    for target in targets:
        snapshot = interface.workspace.reasoner.to_dict()
        core_snapshot = snapshot.get("core")
        if not isinstance(core_snapshot, dict):
            raise RuntimeError("reasoner snapshot has no semantic core")
        target_id = str(target.id)
        evidence = core_snapshot.get("evidence")
        if not isinstance(evidence, list):
            raise RuntimeError("semantic core snapshot evidence is invalid")
        held_out_evidence_ids = {
            item.get("id")
            for item in evidence
            if isinstance(item, dict) and item.get("proposition_id") == target_id
        }
        core_snapshot["evidence"] = [
            item
            for item in evidence
            if not isinstance(item, dict) or item.get("proposition_id") != target_id
        ]
        for collection_name in (
            "quantity_measurements",
            "spatial_positions",
            "spatial_regions",
        ):
            collection = core_snapshot.get(collection_name, [])
            if isinstance(collection, list):
                core_snapshot[collection_name] = [
                    item
                    for item in collection
                    if not isinstance(item, dict)
                    or item.get("evidence_id") not in held_out_evidence_ids
                ]
        derivations = core_snapshot.get("derivations")
        if not isinstance(derivations, list):
            raise RuntimeError("semantic core snapshot derivations are invalid")
        core_snapshot["derivations"] = [
            item
            for item in derivations
            if not isinstance(item, dict) or item.get("conclusion") != target_id
        ]
        sandbox = TripleReasoner.from_dict(snapshot)
        sandbox.core.remove_rule_engine_derivations(
            scoped_rule_names,
            context_scope=(context,),
        )
        predictions = TripleRuleEngine(sandbox).apply(
            revised_rule,
            max_new=max_conclusions + 1,
        )
        matched = any(
            _matching_proposition(core, item.conclusion) is not None
            and str(_matching_proposition(core, item.conclusion).id) == target_id
            for item in predictions
        )
        label = _render_proposition(interface.workspace.reasoner, target.id)
        result = "PREDICTED_WITH_EVIDENCE_WITHHELD" if matched else "NOT_PREDICTED"
        results.append(f"{target_id}: {result} {label}")
        if len(predictions) > max_conclusions:
            results.append(f"{target_id}: replay exceeded its conclusion cap.")
    if len(directly_supported_prediction_ids) > len(targets):
        results.append("Held-out checking stopped at its example cap.")
    return tuple(results)


def _compare_related_rule_predictions(
    interface: DeveloperInterface,
    original_rule: TripleRule,
    revised_rule: TripleRule,
    context: str | None,
    *,
    max_conclusions: int,
) -> tuple[str, ...]:
    """Compare linked rule outputs after replaying each revision in isolation."""
    scoped_rules = _rules_scoped_to(interface.rules(), context)
    def rule_predicates(rule: TripleRule) -> set[str]:
        return {
            pattern.predicate.casefold()
            for pattern in (*rule.premises, rule.conclusion, *rule.exceptions)
        }

    connected_predicates = rule_predicates(revised_rule)
    unvisited_rules = {
        rule.name: rule
        for rule in scoped_rules
        if rule.name != original_rule.name
    }
    related_rules_list: list[TripleRule] = []
    related_rules_truncated = False
    while True:
        newly_connected = sorted(
            (
                rule
                for rule in unvisited_rules.values()
                if rule_predicates(rule) & connected_predicates
            ),
            key=lambda item: item.name,
        )
        if not newly_connected:
            break
        for rule in newly_connected:
            unvisited_rules.pop(rule.name)
            if len(related_rules_list) >= 20:
                related_rules_truncated = True
                continue
            related_rules_list.append(rule)
            connected_predicates.update(rule_predicates(rule))
    related_rules = tuple(related_rules_list)
    if not related_rules:
        return (
            "No other context-scoped registered rule shares a premise or conclusion predicate with this revision.",
        )

    managed_rule_names = tuple(rule.name for rule in scoped_rules)

    def replay(primary_rule: TripleRule) -> tuple[dict[str, set[str]], bool]:
        reasoner = TripleReasoner.from_dict(
            interface.workspace.reasoner.to_dict()
        )
        reasoner.core.remove_rule_engine_derivations(
            managed_rule_names,
            context_scope=(context,),
        )
        TripleRuleEngine(reasoner).apply(
            primary_rule,
            max_new=max_conclusions + 1,
        )
        predictions: dict[str, set[str]] = {
            rule.name: set() for rule in related_rules
        }
        used = 0
        truncated = False
        for _ in range(max(1, len(related_rules))):
            pass_progress = False
            for rule in related_rules:
                remaining = max_conclusions - used
                if remaining <= 0:
                    truncated = True
                    break
                run = TripleRuleEngine(reasoner).apply(
                    rule,
                    max_new=remaining + 1,
                )
                accepted = run[:remaining]
                for inference in accepted:
                    predictions[rule.name].add(
                        _render_proposition(reasoner, inference.conclusion.id)
                    )
                used += len(accepted)
                pass_progress = pass_progress or bool(accepted)
                if len(run) > remaining:
                    truncated = True
                    break
            if truncated or not pass_progress:
                break
        return predictions, truncated

    original_predictions, original_truncated = replay(original_rule)
    revised_predictions, revised_truncated = replay(revised_rule)
    results = [
        (
            f"Related-rule replay compared {len(related_rules)} transitively "
            f"predicate-connected rule(s) with a budget of {max_conclusions} "
            "new conclusions per replay and a 20-rule cap."
        )
    ]
    for rule in related_rules:
        before = original_predictions[rule.name]
        after = revised_predictions[rule.name]
        added = sorted(after - before)
        removed = sorted(before - after)
        if added or removed:
            parts = []
            if added:
                parts.append("candidate adds " + " | ".join(added))
            if removed:
                parts.append("candidate removes " + " | ".join(removed))
            results.append(f"{rule.name}: " + "; ".join(parts))
        else:
            results.append(
                f"{rule.name}: no changed predictions under the bounded replay."
            )
    if original_truncated or revised_truncated or related_rules_truncated:
        results.append("Related-rule replay was truncated by its rule or conclusion budget.")
    return tuple(results)


def _test_generated_rule_examples(
    interface: DeveloperInterface,
    rule: TripleRule,
    context: str | None,
    example_count: int,
) -> tuple[str, ...]:
    if rule.exceptions and example_count < 2:
        raise ValueError(
            "rules with exceptions require at least two generated examples"
        )
    patterns = (*rule.premises, *rule.exceptions, rule.conclusion)
    if any(
        isinstance(term, TriplePattern)
        for pattern in patterns
        for term in (pattern.subject, pattern.object, *(value for _, value in pattern.roles))
    ):
        raise ValueError(
            "generated rule tests currently require flat, non-nested patterns"
        )

    scenarios: list[
        tuple[str, int | None, bool, int | None, tuple[int, str] | None]
    ] = [("positive-control", None, False, None, None)]
    if rule.exceptions:
        scenarios.append(("exception-block", None, True, None, None))
    for premise_index in range(len(rule.premises)):
        scenarios.append(
            (f"missing-premise-{premise_index + 1}", premise_index, False, None, None)
        )
    for premise_index in range(len(rule.premises)):
        scenarios.append(
            (f"wrong-context-premise-{premise_index + 1}", None, False, premise_index, None)
        )
    premise_variables = [
        {
            term.name
            for term in (
                pattern.subject,
                pattern.object,
                *(value for _, value in pattern.roles),
            )
            if isinstance(term, Variable)
        }
        for pattern in rule.premises
    ]
    for variable in sorted(set.union(*premise_variables) if premise_variables else set()):
        occurrences = [
            index
            for index, variables in enumerate(premise_variables)
            if variable in variables
        ]
        if len(occurrences) > 1:
            for premise_index in occurrences[1:]:
                scenarios.append(
                    (
                        f"binding-mismatch-{variable}-premise-{premise_index + 1}",
                        None,
                        False,
                        None,
                        (premise_index, variable),
                    )
                )
    scenario_index = 0
    while len(scenarios) < example_count:
        scenario_index += 1
        scenario_name = (
            f"positive-alias-all-{scenario_index}"
            if scenario_index == 1
            else f"positive-alias-groups-{scenario_index}"
        )
        scenarios.append(
            (scenario_name, None, False, None, None)
        )
    scenarios = scenarios[:example_count]

    results: list[str] = []
    source_core = interface.workspace.reasoner.core
    for index, (
        scenario_name,
        missing_premise,
        is_exception_case,
        wrong_context_premise,
        binding_mismatch,
    ) in enumerate(scenarios):
        sandbox = TripleReasoner()
        constant_bindings: dict[str, str] = {}
        for pattern in patterns:
            for term in (
                pattern.subject,
                pattern.object,
                *(value for _, value in pattern.roles),
            ):
                if isinstance(term, str) and term not in constant_bindings:
                    referent = source_core.resolve_referent(term)
                    if not isinstance(referent, Concept):
                        raise ValueError(
                            "generated rule tests currently require concept-valued literal terms"
                        )
                    constant_bindings[term] = str(
                        sandbox.entity(
                            f"REVISION_TEST_CONSTANT_{index + 1}_{referent.label}"
                        ).id
                    )

        def map_term(term: PatternTerm) -> PatternTerm:
            if isinstance(term, str):
                return constant_bindings[term]
            return term

        def map_pattern(pattern: TriplePattern) -> TriplePattern:
            return TriplePattern(
                map_term(pattern.subject),
                pattern.predicate,
                map_term(pattern.object),
                tuple(
                    (role, map_term(term))
                    for role, term in pattern.roles
                ),
                pattern.scope,
                pattern.quantification,
                pattern.polarity,
                pattern.context,
                pattern.context_is_set,
            )

        generated_rule = TripleRule(
            rule.name,
            tuple(map_pattern(pattern) for pattern in rule.premises),
            map_pattern(rule.conclusion),
            rule.safety,
            tuple(map_pattern(pattern) for pattern in rule.exceptions),
        )
        default_bindings = {
            variable: sandbox.entity(
                f"REVISION_TEST_{re.sub(r'[^A-Z0-9_]+', '_', rule.name.upper())}_{index + 1}_{re.sub(r'[^A-Z0-9_]+', '_', variable.upper())}"
            ).id
            for variable in generated_rule.variables
        }
        if scenario_name.startswith("positive-alias-"):
            variables = generated_rule.variables
            if len(variables) > 1:
                if scenario_name.startswith("positive-alias-all-"):
                    shared = default_bindings[variables[0]]
                    for variable in variables[1:]:
                        default_bindings[variable] = shared
                elif len(variables) > 2:
                    even_anchor = default_bindings[variables[0]]
                    odd_anchor = default_bindings[variables[1]]
                    for variable_index, variable in enumerate(variables[2:], start=2):
                        default_bindings[variable] = (
                            even_anchor if variable_index % 2 == 0 else odd_anchor
                        )
                else:
                    default_bindings[variables[-1]] = default_bindings[variables[0]]

        def referent(
            term: PatternTerm,
            bindings: dict[str, ReferentId] | None = None,
        ) -> ReferentId:
            active_bindings = bindings or default_bindings
            if isinstance(term, Variable):
                return active_bindings[term.name]
            if isinstance(term, str):
                sandbox.core.resolve_referent(term)
                return term
            raise TypeError(f"unsupported generated rule term: {term!r}")

        def add_supported_pattern(
            pattern: TriplePattern,
            label: str,
            *,
            pattern_bindings: dict[str, ReferentId] | None = None,
            evidence_context: str | None = None,
            override_context: bool = False,
        ) -> None:
            arguments = [
                Argument("SUBJECT", referent(pattern.subject, pattern_bindings)),
                Argument("OBJECT", referent(pattern.object, pattern_bindings)),
            ]
            arguments.extend(
                Argument(role, referent(term, pattern_bindings))
                for role, term in pattern.roles
            )
            proposition = sandbox.core.create_proposition(
                pattern.predicate,
                tuple(arguments),
                polarity=pattern.polarity or Polarity.POSITIVE,
                scope=pattern.scope or Scope.INDIVIDUAL,
                quantification=pattern.quantification or Quantification.NONE,
                context=(
                    evidence_context
                    if override_context
                    else pattern.context
                    if pattern.context is not None
                    else context
                ),
            )
            sandbox.add_evidence(
                proposition.id,
                EvidenceStance.SUPPORTS,
                f"generated-rule-example:{rule.name}:{index + 1}:{label}",
                1.0,
                content="Synthetic premise generated only for isolated rule-revision testing.",
                origin=EvidenceOrigin.UNSPECIFIED,
            )

        for premise_index, premise in enumerate(generated_rule.premises):
            if premise_index == missing_premise:
                continue
            premise_bindings = dict(default_bindings)
            if binding_mismatch is not None and binding_mismatch[0] == premise_index:
                variable = binding_mismatch[1]
                premise_bindings[variable] = sandbox.entity(
                    f"REVISION_TEST_{rule.name}_{index + 1}_MISMATCH_{variable}"
                ).id
            wrong_context = wrong_context_premise == premise_index
            other_context = (
                f"{context or 'UNSCOPED'}::REVISION_TEST_OTHER_CONTEXT_{index + 1}"
            )
            add_supported_pattern(
                premise,
                f"premise-{premise_index + 1}",
                pattern_bindings=premise_bindings,
                evidence_context=other_context if wrong_context else None,
                override_context=wrong_context,
            )
        if scenario_name.startswith("positive-alias-"):
            unrelated = sandbox.core.create_proposition(
                "UNRELATED_GENERATED_FACT",
                (
                    Argument(
                        "SUBJECT",
                        sandbox.entity(
                            f"REVISION_TEST_UNRELATED_SUBJECT_{index + 1}"
                        ).id,
                    ),
                    Argument(
                        "OBJECT",
                        sandbox.entity(
                            f"REVISION_TEST_UNRELATED_OBJECT_{index + 1}"
                        ).id,
                    ),
                ),
                polarity=Polarity.POSITIVE,
                scope=Scope.INDIVIDUAL,
                quantification=Quantification.NONE,
                context=context,
            )
            sandbox.add_evidence(
                unrelated.id,
                EvidenceStance.SUPPORTS,
                f"generated-rule-example:{rule.name}:{index + 1}:unrelated-fact",
                1.0,
                content="Unrelated synthetic fact for noise-resistance testing.",
                origin=EvidenceOrigin.UNSPECIFIED,
            )
        if is_exception_case:
            for exception_index, exception in enumerate(generated_rule.exceptions, start=1):
                add_supported_pattern(exception, f"exception-{exception_index}")

        inferred = TripleRuleEngine(sandbox).apply(generated_rule, max_new=1)
        if inferred:
            result = _render_proposition(sandbox, inferred[0].conclusion.id)
            results.append(f"generated-{index + 1} [{scenario_name}]: INFERRED {result}")
        elif is_exception_case:
            results.append(f"generated-{index + 1} [{scenario_name}]: BLOCKED_BY_EXCEPTION")
        else:
            results.append(f"generated-{index + 1} [{scenario_name}]: NO_CONCLUSION")
    return tuple(results)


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
