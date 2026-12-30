"""Public data contracts for bounded reasoning operations and reports.

The controller re-exports these names for backwards compatibility. Keeping
immutable task, state, selection, and report records here separates the
reasoning API from the controller's execution policy.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Protocol

from eru.knowledge.core.abduction import AbductiveCandidate
from eru.knowledge.core.adaptation import (
    CorrectionDiagnosisRating,
    ErrorAnalysis,
    FeedbackRecord,
    ReasoningTraceSnapshot,
)
from eru.knowledge.core.deliberation import DeliberatedRule
from eru.knowledge.core.operation_selection import OperationProposal
from eru.knowledge.core.planning import PlanResult
from eru.knowledge.core.semantic_core import PropositionAssessment
from eru.knowledge.core.triple_rules import InferenceRun

if TYPE_CHECKING:
    from eru.dev.interface import DeveloperInterface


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
