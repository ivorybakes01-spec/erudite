"""Unified, CBit-native entry point for Eru's existing cognitive services.

This layer orchestrates existing services; it is not a new inference engine.
External communication remains explicit CBit message envelopes. Unsupported
requests are refused rather than translated or guessed.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Callable, Mapping

from eru.knowledge.core.agency import SelfEvaluation
from eru.knowledge.core.advanced_reasoning import (
    AdvancedReasoningCoordinator,
    AdvancedReasoningReport,
    AdvancedReasoningRequest,
)
from eru.knowledge.core.agency_coordinator import (
    ActionDeliberationSpec,
    AgencyActionGuard,
)
from eru.knowledge.core.action_evaluation import (
    ActionEvaluation,
    ActionEvaluator,
    ActionOutcomeComparison,
    OutcomeComparisonStatus,
)
from eru.knowledge.core.cbit_mathematical_derivation import (
    CBitMathematicalDeriver,
    DerivedCBitMathematicalResult,
)
from eru.knowledge.core.reasoning_models import ReasoningReport, ReasoningTask
from eru.runtime.cbit_conversation import format_cbit, parse_cbit_tuple
from eru.runtime.integrated_runtime import (
    AgencyCBitQueryResult,
    EruditeRuntime,
    IntegratedLearningQuestion,
    IntegratedRuntimeTurn,
)
from eru.runtime.message import ConversationMessage, MessageAct, parse_message
from eru.runtime.output_intelligence import OutputPlanner, OutputRequest
from eru.runtime.reasoning_cycle import ReasoningCycle, ReasoningCycleReport, ReasoningCycleRequest
from eru.knowledge.situation_model import SituationSnapshot
from eru.knowledge.world_transition import (
    ActionTransitionReview,
    review_action_transition as assess_action_transition,
)
from eru.knowledge.core.self_model import (
    SelfModelActionGuard, SelfModelGuidance, SelfModelSnapshot,
)
from eru.knowledge.stores.episodic_memory import Episode
from eru.knowledge.stores.memory_core import MemoryRecord
from eru.knowledge.stores.memory_intelligence import UnifiedMemoryResult
from eru.runtime.memory_runtime import MemoryDecision, MemoryRuntimeReview
from eru.knowledge.core.plan_lifecycle import PlanEvent, PlanProgress, PlanRecord

@dataclass(frozen=True)
class CognitiveTraceStep:
    operation: str
    status: str
    basis: str
    result_reference: str | None = None


class ActionOutcomeReviewStatus(str, Enum):
    MATCH = "MATCH"
    INCONCLUSIVE = "INCONCLUSIVE"
    UNVERIFIED_MISMATCH = "UNVERIFIED_MISMATCH"
    EVIDENCE_REJECTED = "EVIDENCE_REJECTED"
    MISMATCH_RECORDED = "MISMATCH_RECORDED"


@dataclass(frozen=True)
class ActionOutcomeReview:
    """Prediction/observation comparison plus any evidence-validated mistake signal."""

    comparison: ActionOutcomeComparison
    status: ActionOutcomeReviewStatus
    self_evaluation: SelfEvaluation | None
    evidence_basis: tuple[tuple[str, tuple[str, ...]], ...]
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class CognitiveRuntimeResult:
    """One dispatch result with the selected operation and an inspectable trace."""

    operation: str
    status: str
    trace: tuple[CognitiveTraceStep, ...]
    conversation: IntegratedRuntimeTurn | None = None
    agency: AgencyCBitQueryResult | None = None
    mathematics: DerivedCBitMathematicalResult | None = None
    reasoning: ReasoningReport | None = None
    english_readback: str | None = None
    reasoning_cycle: ReasoningCycleReport | None = None
    cbit_output: str | None = None
    outgoing: ConversationMessage | None = None
    learning_questions: tuple[IntegratedLearningQuestion, ...] = ()
    transition_review: ActionTransitionReview | None = None
    action_outcome_review: ActionOutcomeReview | None = None
    memory_results: tuple[UnifiedMemoryResult, ...] = ()
    memory_review: MemoryRuntimeReview | None = None
    memory_decisions: tuple[MemoryDecision, ...] = ()
    self_model_snapshot: SelfModelSnapshot | None = None
    self_model_guidance_result: SelfModelGuidance | None = None
    plan_record: PlanRecord | None = None
    plan_progress: PlanProgress | None = None
    plan_history: tuple[PlanEvent, ...] = ()


class CognitiveRuntime:
    """Coordinate conversation, learning, agency, mathematics, and reasoning.

    Dispatch is driven by explicit message acts and CBit request predicates.
    It never classifies free text into a task. The wrapped EruditeRuntime owns
    the shared DeveloperInterface, conversation loop, learning journal, and
    agency ledger; this class routes requests to those services.
    """

    MEMORY_REQUESTS = frozenset({
        "REQUEST_MEMORY_SEARCH",
        "REQUEST_MEMORY_REVIEW",
        "REQUEST_MEMORY_DECISIONS",
    })
    PLAN_REQUESTS = frozenset({
        "REQUEST_PLAN_PROPOSAL",
        "REQUEST_PLAN_PROGRESS",
        "REQUEST_PLAN_HISTORY",
        "REQUEST_PLAN_ALTERNATIVE",
    })
    SELF_MODEL_REQUESTS = frozenset({
        "REQUEST_SELF_MODEL_SNAPSHOT",
        "REQUEST_SELF_MODEL_GUIDANCE",
    })
    AGENCY_REQUESTS = frozenset({
        "REQUEST_AGENCY_OBJECTIVES",
        "REQUEST_AGENCY_RECORDS",
        "REQUEST_MISTAKE_SIGNALS",
        "REQUEST_CURIOSITY_HISTORY",
    })
    REVIEW_REQUIRED_STATUSES = frozenset({
        "REFUSED", "MALFORMED_REQUEST", "UNSUPPORTED_COMPONENTS",
        "UNKNOWN_OPERATION", "UNKNOWN_QUERY", "UNKNOWN_PROBLEM",
        "AMBIGUOUS_PROBLEM", "INTEGRITY_FAILURE", "NO_RESULT", "UNKNOWN_GOAL",
        "UNRESOLVED", "REVIEW_REQUIRED", "MISMATCH_RECORDED",
        "UNVERIFIED_MISMATCH", "EVIDENCE_REJECTED", "INCONCLUSIVE",
        "BUDGET_EXHAUSTED", "UNKNOWN_TASK",
        "AMBIGUOUS_TASK_REFERENCE", "NOT_ESTABLISHED", "UNVERIFIED",
        "REVIEW_READY",
    })

    def __init__(self, runtime: EruditeRuntime) -> None:
        if not isinstance(runtime, EruditeRuntime):
            raise TypeError("runtime must be an EruditeRuntime")
        self.runtime = runtime
        self.reasoning_cycle = ReasoningCycle(runtime.interface)
        self.advanced_reasoning = AdvancedReasoningCoordinator(runtime.interface)
        self.output_planner = OutputPlanner()
        self._closed = False

    def inspect_self_model(self, *, action_limit: int = 50) -> SelfModelSnapshot:
        """Return persisted capabilities, internal state, commitments, and attribution."""
        self._ensure_open()
        return self.runtime.self_model.snapshot(action_limit=action_limit)

    def self_model_guidance(
        self, *, context: str | None = None
    ) -> SelfModelGuidance:
        """Return explicit review directives derived from the latest recorded state."""
        self._ensure_open()
        return self.runtime.self_model.deliberation_guidance(context=context)

    def reason_advanced(self, request: AdvancedReasoningRequest) -> AdvancedReasoningReport:
        """Run the integrated symbolic problem-solving pipeline over explicit inputs."""
        self._ensure_open()
        if not isinstance(request, AdvancedReasoningRequest):
            raise TypeError("request must be an AdvancedReasoningRequest")
        return self.advanced_reasoning.reason(request)

    def handle(
        self,
        message: ConversationMessage | str,
        *,
        proposition_id: str | None = None,
        answer_event_id: str | None = None,
        project_id: str | None = None,
    ) -> CognitiveRuntimeResult:
        """Dispatch one explicit CBit message without free-text task guessing."""
        self._ensure_open()
        incoming = parse_message(message) if isinstance(message, str) else message
        if not isinstance(incoming, ConversationMessage):
            raise TypeError("message must be a ConversationMessage or explicit message envelope")

        if incoming.act is MessageAct.REQUEST:
            if proposition_id is not None or answer_event_id is not None or project_id is not None:
                raise ValueError(
                    "REQUEST messages do not accept answer bindings or project context"
                )
            try:
                request = parse_cbit_tuple(incoming.content)
            except (TypeError, ValueError) as error:
                return self._review_result(CognitiveRuntimeResult(
                    "cbit_request", "MALFORMED_REQUEST",
                    (CognitiveTraceStep(
                        "parse_cbit_request", "REFUSED",
                        f"REQUEST content must be one valid CBit tuple: {error}",
                    ),),
                ), incoming.content, "The CBit request was malformed and was not executed.")
            if any(value is not None for value in (
                request.extra_role, request.extra_value, request.modifier,
                request.extra_proposition, request.data, request.context, request.frequency,
                request.prevalence,
            )):
                return self._review_result(CognitiveRuntimeResult(
                    "cbit_request", "UNSUPPORTED_COMPONENTS",
                    (CognitiveTraceStep(
                        "validate_cbit_request", "REFUSED",
                        "This request operation accepts a simple CBit triple; no components were ignored.",
                    ),),
                ), incoming.content, "The request used unsupported components and was not executed.")
            predicate = request.predicate.upper()
            if predicate in self.AGENCY_REQUESTS:
                try:
                    agency = self.runtime.query_agency_cbit(request)
                except (TypeError, ValueError, KeyError) as error:
                    return self._review_result(CognitiveRuntimeResult(
                        "agency_query", "REFUSED",
                        (CognitiveTraceStep("agency_query", "REFUSED", str(error)),),
                    ), incoming.content, "The agency request could not be completed.")
                return self._review_result(CognitiveRuntimeResult(
                    "agency_query", agency.status,
                    (CognitiveTraceStep(
                        "agency_query", agency.status,
                        "Explicit CBit request routed to the evidence-aware AgencyCoordinator.",
                        f"records:{len(agency.records)}",
                    ),),
                    agency=agency,
                    english_readback=agency.message,
                ), incoming.content, agency.message)
            if predicate in self.MEMORY_REQUESTS:
                return self._query_memory_cbit(request, incoming.content)
            if predicate in self.SELF_MODEL_REQUESTS:
                return self._query_self_model_cbit(request, incoming.content)
            if predicate in self.PLAN_REQUESTS:
                return self._query_plan_cbit(request, incoming.content)
            if predicate == "REQUEST_MATHEMATICAL_DERIVATION":
                return self._derive_for_subject(
                    request.subject, request.object, incoming.content
                )
            if predicate == "REQUEST_REASONING_TASK":
                return self._resume_task(request.subject, request.object, incoming.content)
            if predicate == "REQUEST_LEARNING_REVIEW":
                if request.subject.strip().upper() != "ERU" or request.object.strip().upper() != "ACTIVE":
                    return self._review_result(CognitiveRuntimeResult(
                        "learning_review", "REFUSED",
                        (CognitiveTraceStep(
                            "validate_learning_request", "REFUSED",
                            "Learning review requests require (ERU REQUEST_LEARNING_REVIEW ACTIVE).",
                        ),),
                    ), incoming.content, "The learning review request was invalid and was not executed.")
                return self.review_learning()
            return self._review_result(CognitiveRuntimeResult(
                "cbit_request", "UNKNOWN_OPERATION",
                (CognitiveTraceStep(
                    "select_operation", "REFUSED",
                    f"No registered runtime operation handles predicate {request.predicate!r}.",
                ),),
            ), incoming.content, "No runtime operation is registered for this CBit request.")

        try:
            result = self.runtime.handle(
                incoming,
                proposition_id=proposition_id,
                answer_event_id=answer_event_id,
                project_id=project_id,
            )
        except (TypeError, ValueError, KeyError) as error:
            return self._review_result(CognitiveRuntimeResult(
                "conversation_or_learning", "REFUSED",
                (CognitiveTraceStep("dispatch_message", "REFUSED", str(error)),),
            ), incoming.content, "The CBit message could not be processed safely.")
        if result.learning_answer is not None:
            answer = result.learning_answer
            return self._review_result(CognitiveRuntimeResult(
                "learning_answer", "PROCESSED",
                (CognitiveTraceStep(
                    "learning_answer", "COMPLETED",
                    "Authenticated canonical proposition binding was passed to the durable learning dialogue.",
                    getattr(getattr(answer, "resolution", None), "question_id", None),
                ),),
                conversation=result,
            ), incoming.content, "The authenticated learning answer was recorded for review.")
        turn = result.conversation_turn
        return CognitiveRuntimeResult(
            "cbit_conversation",
            turn.status if turn is not None else "NO_RESULT",
            (CognitiveTraceStep(
                "conversation_loop", "COMPLETED" if turn is not None else "SKIPPED",
                "Explicit message act routed to the existing CBit ConversationLoop and its universal reasoning cycle.",
                turn.status if turn is not None else None,
            ),),
            conversation=result,
            english_readback=turn.english if turn is not None else None,
            reasoning_cycle=turn.reasoning_cycle if turn is not None else None,
            cbit_output=turn.cbit_output if turn is not None else None,
            outgoing=turn.outgoing if turn is not None else None,
        )

    def reason(self, task: ReasoningTask) -> CognitiveRuntimeResult:
        """Run an explicit task through the shared reasoning-cycle coordinator."""
        self._ensure_open()
        if not isinstance(task, ReasoningTask):
            raise TypeError("task must be a ReasoningTask")
        report = self.reasoning_cycle.run(ReasoningCycleRequest(
            question=task.objective,
            draft="Reasoning completed; inspect the report for supported conclusions and unresolved goals.",
            upstream_status="NEEDS_REVIEW",
            answer_basis="The structured ReasoningTask and its inspectable controller report.",
            reasoning_task=task,
        ))
        reasoning = report.reasoning
        if reasoning is None:
            raise RuntimeError("reasoning cycle did not execute the supplied task")
        return CognitiveRuntimeResult(
            "evidence_reasoning", reasoning.status.value,
            (CognitiveTraceStep(
                "reasoning_controller", reasoning.status.value,
                "A caller supplied an explicit ReasoningTask; the shared cycle delegated it to the existing bounded controller.",
                reasoning.task_id,
            ),),
            reasoning=reasoning,
            reasoning_cycle=report,
        )

    def run_cycle(self, request: ReasoningCycleRequest) -> CognitiveRuntimeResult:
        """Run any explicitly structured reasoning, scenario, planning, or ethics cycle."""
        self._ensure_open()
        if not isinstance(request, ReasoningCycleRequest):
            raise TypeError("request must be a ReasoningCycleRequest")
        cycle = self.reasoning_cycle.run(request)
        trace = tuple(
            CognitiveTraceStep(
                stage.name,
                stage.status.value,
                f"{stage.rationale} {stage.summary}",
            )
            for stage in cycle.stages
        )
        return CognitiveRuntimeResult(
            "cognitive_cycle",
            cycle.final_status,
            trace,
            reasoning=cycle.reasoning,
            reasoning_cycle=cycle,
        )

    def create_action_guard(
        self,
        spec_provider: Callable[[str, Mapping[str, str]], ActionDeliberationSpec],
    ) -> SelfModelActionGuard:
        """Build the shared agency preflight adapter for environment action guards.

        The environment supplies a fresh, state-specific ActionDeliberationSpec
        for each exact action/state pair. The returned callable can be passed
        to scientific runners and interactive environment sessions.
        """
        self._ensure_open()
        agency_guard = AgencyActionGuard(self.runtime.agency_coordinator, spec_provider)
        return SelfModelActionGuard(agency_guard, self.runtime.self_model)

    def review_action_outcome(
        self,
        predicted: ActionEvaluation,
        observed: ActionEvaluation,
        *,
        decision_id: str,
        evidence_basis: tuple[tuple[str, tuple[str, ...]], ...],
        source: str,
        context: str | None = None,
    ) -> CognitiveRuntimeResult:
        """Compare predicted/observed action outcomes and record evidenced mismatches."""
        self._ensure_open()
        if not isinstance(predicted, ActionEvaluation) or not isinstance(observed, ActionEvaluation):
            raise TypeError("predicted and observed must be ActionEvaluation instances")
        comparison = ActionEvaluator().compare_prediction_to_observation(
            predicted, observed
        )
        mismatches = tuple(
            item for item in comparison.dimensions
            if item.status is OutcomeComparisonStatus.DIFFERENT
        )
        uncertain = tuple(
            item for item in comparison.dimensions
            if item.status is not OutcomeComparisonStatus.MATCH
            and item.status is not OutcomeComparisonStatus.DIFFERENT
        )
        normalized_basis = tuple(
            (str(proposition_id), tuple(str(item) for item in evidence_ids))
            for proposition_id, evidence_ids in evidence_basis
        )
        reasons = [
            "ACTION_EVIDENCE_TO_DIMENSION_LINKS_ARE_CALLER_SUPPLIED",
            "DECISION_REFERENCE_IS_CALLER_SUPPLIED",
            "A_PREDICTION_MISMATCH_DOES_NOT_IDENTIFY_ITS_ROOT_CAUSE",
        ]
        self_evaluation = None
        if not mismatches:
            status = (
                ActionOutcomeReviewStatus.INCONCLUSIVE
                if uncertain else ActionOutcomeReviewStatus.MATCH
            )
            if uncertain:
                reasons.append("ONE_OR_MORE_DIMENSIONS_ARE_UNKNOWN_OR_UNPAIRED")
        else:
            required_evidence = {
                evidence_id
                for item in mismatches
                if item.observed is not None
                for evidence_id in item.observed.evidence_ids
            }
            supplied_evidence = {
                evidence_id
                for _, evidence_ids in normalized_basis
                for evidence_id in evidence_ids
            }
            if not required_evidence or required_evidence != supplied_evidence:
                status = ActionOutcomeReviewStatus.UNVERIFIED_MISMATCH
                reasons.append(
                    "EVIDENCE_BINDING_MUST_MATCH_MISMATCHED_OBSERVATIONS_EXACTLY"
                )
            else:
                expected = "; ".join(
                    f"{item.dimension.value}={item.predicted.direction.value}/{item.predicted.magnitude.value}"
                    for item in mismatches if item.predicted is not None
                )
                actual = "; ".join(
                    f"{item.dimension.value}={item.observed.direction.value}/{item.observed.magnitude.value}"
                    for item in mismatches if item.observed is not None
                )
                try:
                    self_evaluation = self.runtime.agency_coordinator.evaluate_self(
                        decision_id,
                        expected,
                        actual,
                        evidence_basis=normalized_basis,
                        source=source,
                        context=context,
                    )
                except (KeyError, TypeError, ValueError) as error:
                    status = ActionOutcomeReviewStatus.EVIDENCE_REJECTED
                    reasons.append(str(error))
                else:
                    status = ActionOutcomeReviewStatus.MISMATCH_RECORDED
                    reasons.append(
                        "MISMATCH_RECORDED_AS_A_REVIEW_SIGNAL_ONLY_NO_CORRECTION_WAS_PROMOTED"
                    )

        review = ActionOutcomeReview(
            comparison, status, self_evaluation, normalized_basis, tuple(reasons)
        )
        readback = (
            f"Action outcome review: {status.value}; "
            f"{len(mismatches)} mismatched dimension(s); "
            f"{len(uncertain)} inconclusive dimension(s)."
        )
        cycle = self.reasoning_cycle.run(ReasoningCycleRequest(
            question="Review the predicted and observed action outcomes.",
            draft=readback,
            upstream_status=(
                "NEEDS_REVIEW"
                if status in {
                    ActionOutcomeReviewStatus.UNVERIFIED_MISMATCH,
                    ActionOutcomeReviewStatus.EVIDENCE_REJECTED,
                    ActionOutcomeReviewStatus.MISMATCH_RECORDED,
                    ActionOutcomeReviewStatus.INCONCLUSIVE,
                } else "COMPLETED"
            ),
            answer_basis=(
                "Existing ActionEvaluator comparison plus AgencyCoordinator evidence validation."
            ),
            context_considerations=review.reasons,
        ))
        trace = (
            CognitiveTraceStep(
                "action_outcome_comparison",
                status.value,
                f"Compared {len(comparison.dimensions)} independent evaluation dimensions.",
                comparison.predicted_evaluation_id,
            ),
            *tuple(
                CognitiveTraceStep(
                    stage.name, stage.status.value,
                    f"{stage.rationale} {stage.summary}",
                )
                for stage in cycle.stages
            ),
        )
        return self._review_result(CognitiveRuntimeResult(
            "action_outcome_review",
            status.value,
            trace,
            english_readback=readback,
            reasoning_cycle=cycle,
            action_outcome_review=review,
        ), "REVIEW PREDICTED ACTION OUTCOME", readback, cycle=cycle)

    def review_action_transition(
        self,
        before: SituationSnapshot,
        after: SituationSnapshot,
        *,
        action_proposition_id: str,
        action_observed_at: datetime,
    ) -> CognitiveRuntimeResult:
        """Review one observed action/state sequence without promoting a model."""
        self._ensure_open()
        review = assess_action_transition(
            self.runtime.interface.workspace.reasoner.core,
            before,
            after,
            action_proposition_id=action_proposition_id,
            action_observed_at=action_observed_at,
        )
        readback = (
            f"Action-transition review: {review.status.value}; "
            f"{len(review.effect_reviews)} supported post-action change candidate(s); "
            f"{len(review.causal_effect_ids)} with temporal precedence evidence. "
            "No causal fact or planning action was established."
        )
        cycle = self.reasoning_cycle.run(ReasoningCycleRequest(
            question="Review the supplied observed action-to-state transition.",
            draft=readback,
            upstream_status="NEEDS_REVIEW",
            answer_basis=(
                "The caller supplied before/after SituationSnapshots, an exact "
                "supported action proposition, and its observed event time."
            ),
            context_considerations=review.warnings,
        ))
        trace = (
            CognitiveTraceStep(
                "action_transition_review",
                review.status.value,
                "Existing situation comparison and conservative causal assessment were composed; no transition was promoted.",
                action_proposition_id,
            ),
            *tuple(
                CognitiveTraceStep(
                    stage.name, stage.status.value,
                    f"{stage.rationale} {stage.summary}",
                )
                for stage in cycle.stages
            ),
        )
        return self._review_result(CognitiveRuntimeResult(
            "action_transition_review",
            review.status.value,
            trace,
            english_readback=readback,
            reasoning_cycle=cycle,
            transition_review=review,
        ), "REVIEW OBSERVED ACTION TRANSITION", readback, cycle=cycle)

    def review_learning(
        self,
        *,
        minimum_examples: int = 2,
        minimum_validation_examples: int = 2,
        max_questions: int | None = None,
    ) -> CognitiveRuntimeResult:
        """Run the existing learning review and issue its bounded CBit questions."""
        self._ensure_open()
        review, questions = self.runtime.review_and_issue(
            minimum_examples=minimum_examples,
            minimum_validation_examples=minimum_validation_examples,
            max_questions=max_questions,
        )
        readback = (
            f"Learning review found {len(review.candidate_reviews)} candidate review(s), "
            f"{len(review.structural_candidates)} structural candidate(s), "
            f"and issued {len(questions)} question(s)."
        )
        return self._review_result(CognitiveRuntimeResult(
            "learning_review", "COMPLETED",
            (CognitiveTraceStep(
                "learning_review", "COMPLETED",
                "LearningCoordinator reviewed examples and the durable dialogue bridge issued selected questions.",
                f"questions:{len(questions)}",
            ),),
            english_readback=readback,
            learning_questions=questions,
        ), "REQUEST LEARNING REVIEW", readback)

    @staticmethod
    def reasoning_task_reference(task_id: str) -> str:
        """Encode any saved task ID as a reversible legal uppercase CBit label."""
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("task_id must be non-empty text")
        return "TASK_" + task_id.encode("utf-8").hex().upper()

    @staticmethod
    def reasoning_goal_reference(proposition_id: str) -> str:
        """Encode an existing CBit proposition ID as a legal CBit goal reference."""
        if not isinstance(proposition_id, str) or not proposition_id.strip():
            raise ValueError("proposition_id must be non-empty text")
        return "GOAL_" + proposition_id.encode("utf-8").hex().upper()

    def _resume_task(
        self, subject: str, task_reference: str, request_text: str
    ) -> CognitiveRuntimeResult:
        if subject.strip().upper() != "ERU":
            return self._review_result(CognitiveRuntimeResult(
                "evidence_reasoning", "REFUSED",
                (CognitiveTraceStep(
                    "validate_reasoning_request", "REFUSED",
                    "Saved reasoning-task requests must use ERU as the subject.",
                ),),
            ), request_text, "The saved reasoning-task request used an invalid subject and was refused.")
        if task_reference.startswith("TASK_"):
            reference_kind = "TASK"
        elif task_reference.startswith("GOAL_"):
            reference_kind = "GOAL"
        else:
            reference_kind = ""
        encoded_task_id = task_reference[5:] if reference_kind else ""
        if (
            not encoded_task_id
            or len(encoded_task_id) % 2 != 0
            or any(character not in "0123456789ABCDEF" for character in encoded_task_id)
        ):
            return self._review_result(CognitiveRuntimeResult(
                "evidence_reasoning", "REFUSED",
                (CognitiveTraceStep(
                    "validate_reasoning_task_reference", "REFUSED",
                    "Task references must use TASK_ or GOAL_ followed by an even-length uppercase hexadecimal UTF-8 encoding.",
                ),),
            ), request_text, "The CBit reasoning-task reference was malformed.")
        try:
            original_task_id = bytes.fromhex(encoded_task_id).decode("utf-8")
            if reference_kind == "GOAL":
                return self._run_cbit_goal(original_task_id, request_text)
            report = self.runtime.interface.resume_reasoning_task(original_task_id)
        except (KeyError, TypeError, ValueError, RuntimeError) as error:
            return self._review_result(CognitiveRuntimeResult(
                "evidence_reasoning", "REFUSED",
                (CognitiveTraceStep("resume_reasoning_task", "REFUSED", str(error)),),
            ), request_text, "The saved reasoning task could not be resumed.")
        readback = (
            f"Reasoning task {original_task_id} finished with status {report.status.value}; "
            f"{len(report.goals)} goal assessment(s), "
            f"{len(report.unresolved_goal_ids)} unresolved goal(s), "
            f"{len(report.steps)} reasoning step(s)."
        )
        return self._review_result(CognitiveRuntimeResult(
            "evidence_reasoning", report.status.value,
            (CognitiveTraceStep(
                "resume_reasoning_task", report.status.value,
                "Explicit CBit request resumed an existing saved task; no task was inferred from prose.",
                original_task_id,
            ),),
            reasoning=report,
            english_readback=readback,
            cbit_output=self._reasoning_cbit_output(report),
        ), request_text, readback)

    def _run_cbit_goal(
        self, proposition_id: str, request_text: str
    ) -> CognitiveRuntimeResult:
        core = self.runtime.interface.workspace.reasoner.core
        goal = core.get_cbit(proposition_id)
        if goal is None:
            return self._review_result(CognitiveRuntimeResult(
                "evidence_reasoning", "UNKNOWN_GOAL",
                (CognitiveTraceStep(
                    "resolve_reasoning_goal", "REFUSED",
                    f"No canonical CBit proposition exists for goal reference {proposition_id}.",
                    proposition_id,
                ),),
            ), request_text, "The requested CBit reasoning goal does not exist.")
        task = ReasoningTask(
            "Evaluate the explicitly referenced CBit goal.",
            (str(goal.id),),
            goal.proposition.context,
        )
        cycle = self.reasoning_cycle.run(ReasoningCycleRequest(
            question=request_text,
            draft="The explicitly referenced CBit goal was evaluated; inspect its assessment and proof trace.",
            upstream_status="NEEDS_REVIEW",
            answer_basis="The goal proposition ID was supplied explicitly in a CBit request; no goal was inferred from prose.",
            reasoning_task=task,
        ))
        report = cycle.reasoning
        if report is None:
            return self._review_result(CognitiveRuntimeResult(
                "evidence_reasoning", "INTEGRITY_FAILURE",
                (CognitiveTraceStep(
                    "run_reasoning_goal", "FAILED",
                    "The shared reasoning cycle did not return a reasoning report for the supplied goal.",
                    proposition_id,
                ),),
            ), request_text, "The CBit reasoning request did not produce a report.")
        readback = (
            f"Evaluated CBit goal {proposition_id}: {report.status.value}; "
            f"{len(report.goals)} goal assessment(s), "
            f"{len(report.unresolved_goal_ids)} unresolved goal(s), "
            f"{len(report.steps)} reasoning step(s)."
        )
        result = CognitiveRuntimeResult(
            "evidence_reasoning",
            report.status.value,
            (CognitiveTraceStep(
                "run_cbit_reasoning_goal", report.status.value,
                "The explicit CBit proposition was passed to the existing bounded reasoning controller through the shared reasoning cycle.",
                report.task_id,
            ),),
            reasoning=report,
            english_readback=readback,
            cbit_output=self._reasoning_cbit_output(report),
        )
        return self._review_result(result, request_text, readback, cycle=cycle)

    def _reasoning_cbit_output(self, report: ReasoningReport) -> str | None:
        """Serialize only existing CBit goals whose assessments support them."""
        core = self.runtime.interface.workspace.reasoner.core
        outputs = []
        for goal in report.goals:
            if goal.assessment.value not in {"SUPPORTED", "INFERRED"}:
                continue
            cbit = core.get_cbit(goal.proposition_id)
            if cbit is not None:
                outputs.append(format_cbit(core, cbit.proposition))
        return "\n".join(outputs) if outputs else None


    @staticmethod
    def encode_reference(prefix: str, value: str) -> str:
        """Encode arbitrary UTF-8 text as a CBit-safe uppercase hexadecimal label."""
        if prefix not in {
            "QUERY_", "MEMORY_", "EPISODE_", "CONTEXT_",
            "OBJECTIVE_", "PLAN_", "STEP_", "EVENT_", "ALTERNATIVE_",
        }:
            raise ValueError("unsupported CBit reference prefix")
        return CognitiveRuntime._encode_cbit_reference(prefix, value)

    @staticmethod
    def _encode_cbit_reference(prefix: str, value: str) -> str:
        if not isinstance(prefix, str) or not prefix.endswith("_"):
            raise ValueError("CBit reference prefix must end with an underscore")
        if not isinstance(value, str) or not value:
            raise ValueError("CBit reference value must be non-empty text")
        return prefix + value.encode("utf-8").hex().upper()

    @staticmethod
    def _decode_cbit_reference(token: str, prefix: str) -> str:
        if not isinstance(token, str) or not token.startswith(prefix):
            raise ValueError(f"reference must use the {prefix} prefix")
        encoded = token[len(prefix):]
        if (
            not encoded
            or len(encoded) % 2
            or any(character not in "0123456789ABCDEF" for character in encoded)
        ):
            raise ValueError(f"reference must contain uppercase hexadecimal UTF-8 after {prefix}")
        try:
            value = bytes.fromhex(encoded).decode("utf-8")
        except (ValueError, UnicodeDecodeError) as error:
            raise ValueError("reference does not contain valid UTF-8") from error
        if not value or CognitiveRuntime._encode_cbit_reference(prefix, value) != token:
            raise ValueError("reference is not canonical")
        return value

    def _query_memory_cbit(self, request, request_text: str) -> CognitiveRuntimeResult:
        if request.subject.strip().upper() != "ERU":
            return self._review_result(CognitiveRuntimeResult(
                "memory_query", "REFUSED",
                (CognitiveTraceStep(
                    "validate_memory_request", "REFUSED",
                    "Memory requests must use ERU as the subject.",
                ),),
            ), request_text, "The memory request used an invalid subject.")
        memory = self.runtime.memory_runtime
        if memory is None:
            return self._review_result(CognitiveRuntimeResult(
                "memory_query", "MEMORY_UNAVAILABLE",
                (CognitiveTraceStep(
                    "resolve_memory_runtime", "REFUSED",
                    "No autobiographical MemoryCore is configured for this runtime.",
                ),),
            ), request_text, "Autobiographical memory is not configured.")
        predicate = request.predicate.upper()
        try:
            if predicate == "REQUEST_MEMORY_SEARCH":
                query = self._decode_cbit_reference(request.object, "QUERY_")
                if len(query) > 256:
                    raise ValueError("memory search query is limited to 256 characters")
                results = memory.retrieve(query, limit=20)
                output = []
                lines = []
                for item in results:
                    record = item.record
                    if isinstance(record, MemoryRecord):
                        ref = self._encode_cbit_reference("MEMORY_", record.id)
                        output.append(f"(ERU RETURN_MEMORY_MATCH {ref})")
                        detail = record.content
                        kind = record.kind.value
                    elif isinstance(record, Episode):
                        ref = self._encode_cbit_reference("EPISODE_", record.id)
                        output.append(f"(ERU RETURN_EPISODE_MATCH {ref})")
                        detail = f"{record.title}: {record.summary}"
                        kind = "EPISODIC"
                    else:
                        continue
                    lines.append(
                        f"- [{kind} {record.id}] {detail} "
                        f"(origin={record.origin.value}; "
                        f"status={record.epistemic_status.value}; "
                        f"source={record.source}; score={item.score:.3f}; "
                        f"matched={','.join(item.matched_terms)})"
                    )
                readback = (
                    f"Memory search returned {len(lines)} record(s). "
                    "Records are historical context, not proof of current truth."
                    + ("\n" + "\n".join(lines) if lines else "")
                )
                result = CognitiveRuntimeResult(
                    "memory_query", "COMPLETED" if results else "NO_MATCHES",
                    (CognitiveTraceStep(
                        "retrieve_memory", "COMPLETED" if results else "NO_MATCHES",
                        "Explicit CBit query searched working, long-term, and episodic memory without promoting records.",
                        f"results:{len(results)}",
                    ),),
                    memory_results=results,
                    english_readback=readback,
                    cbit_output="\n".join(output) if output else None,
                )
                return self._review_result(result, request_text, readback)
            if predicate == "REQUEST_MEMORY_REVIEW":
                memory_id = self._decode_cbit_reference(request.object, "MEMORY_")
                review = memory.review(memory_id)
                output = [f"(ERU RETURN_MEMORY_REVIEW {self._encode_cbit_reference('MEMORY_', memory_id)})"]
                output.extend(
                    f"(ERU RETURN_MEMORY_ASSOCIATION_CANDIDATE {self._encode_cbit_reference('MEMORY_', item.target_memory_id)})"
                    for item in review.associations
                )
                output.extend(
                    f"(ERU RETURN_MEMORY_REVISION_CANDIDATE {self._encode_cbit_reference('MEMORY_', item.second_memory_id)})"
                    for item in review.revisions
                )
                readback = (
                    f"Memory review for {memory_id}: {review.assessment.recommendation.value} "
                    f"using {review.signal_basis}. "
                    f"{len(review.associations)} association candidate(s), "
                    f"{len(review.revisions)} possible revision candidate(s). "
                    + " ".join(review.assessment.reasons)
                )
                result = CognitiveRuntimeResult(
                    "memory_review", "REVIEW_READY",
                    (CognitiveTraceStep(
                        "review_memory", "COMPLETED",
                        "Read-only retention, association, and revision review; no memory was changed.",
                        memory_id,
                    ),),
                    memory_review=review,
                    english_readback=readback,
                    cbit_output="\n".join(output),
                )
                return self._review_result(result, request_text, readback)
            if predicate == "REQUEST_MEMORY_DECISIONS":
                memory_id = self._decode_cbit_reference(request.object, "MEMORY_")
                decisions = memory.decisions(memory_id)
                output = "\n".join(
                    f"(ERU RETURN_MEMORY_DECISION DECISION_{item.decision_id})"
                    for item in decisions
                )
                lines = [
                    f"- [{item.decision_id}] {item.action}: {item.status}; "
                    f"adjudicator={item.adjudicator}; rationale={item.rationale}"
                    for item in decisions
                ]
                readback = (
                    f"Memory {memory_id} has {len(decisions)} recorded adjudication decision(s)."
                    + ("\n" + "\n".join(lines) if lines else "")
                )
                result = CognitiveRuntimeResult(
                    "memory_decisions", "COMPLETED" if decisions else "NO_DECISIONS",
                    (CognitiveTraceStep(
                        "retrieve_memory_decisions", "COMPLETED",
                        "Read-only retrieval of the memory adjudication journal.",
                        memory_id,
                    ),),
                    memory_decisions=decisions,
                    english_readback=readback,
                    cbit_output=output or None,
                )
                return self._review_result(result, request_text, readback)
        except (TypeError, ValueError, KeyError, RuntimeError) as error:
            return self._review_result(CognitiveRuntimeResult(
                "memory_query", "REFUSED",
                (CognitiveTraceStep("validate_memory_request", "REFUSED", str(error)),),
            ), request_text, "The memory request was refused; no memory was changed.")

    def _query_self_model_cbit(self, request, request_text: str) -> CognitiveRuntimeResult:
        if request.subject.strip().upper() != "ERU":
            return self._review_result(CognitiveRuntimeResult(
                "self_model_query", "REFUSED",
                (CognitiveTraceStep(
                    "validate_self_model_request", "REFUSED",
                    "Self-model requests must use ERU as the subject.",
                ),),
            ), request_text, "The self-model request used an invalid subject.")
        predicate = request.predicate.upper()
        try:
            if predicate == "REQUEST_SELF_MODEL_SNAPSHOT":
                if request.object.strip().upper() != "LATEST":
                    raise ValueError("self-model snapshot requests require object LATEST")
                snapshot = self.inspect_self_model()
                output = []
                lines = []
                for item in snapshot.capabilities:
                    output.append(
                        f"(ERU RETURN_SELF_MODEL_CAPABILITY "
                        f"{self._encode_cbit_reference('CAPABILITY_', item.name)})"
                    )
                    lines.append(
                        f"- Capability {item.name}: {item.status.value}; "
                        f"{item.description}; limitation={item.limitation or 'NONE'}; "
                        f"source={item.source}; evidence={','.join(item.evidence_refs)}"
                    )
                for item in snapshot.commitments:
                    output.append(
                        f"(ERU RETURN_SELF_MODEL_COMMITMENT "
                        f"{self._encode_cbit_reference('OBJECTIVE_', item.objective_id)})"
                    )
                    lines.append(
                        f"- Commitment {item.objective_id}: {item.status.value}; "
                        f"priority={item.priority}; {item.description}"
                    )
                if snapshot.internal_state is not None:
                    output.append(
                        f"(ERU RETURN_SELF_MODEL_STATE STATE_{snapshot.internal_state.state_id})"
                    )
                    lines.append(
                        "- Internal state: "
                        + ", ".join(
                            f"{signal.value}={value:.3f}"
                            for signal, value in snapshot.internal_state.signals
                        )
                        + f"; source={snapshot.internal_state.source}; "
                        f"evidence={','.join(snapshot.internal_state.evidence_refs)}"
                    )
                for item in snapshot.action_attributions:
                    output.append(
                        f"(ERU RETURN_SELF_MODEL_ACTION "
                        f"{self._encode_cbit_reference('ACTION_', item.action_id)})"
                    )
                    lines.append(
                        f"- Action {item.action_id}: {item.attribution.value}; "
                        f"source={item.source}; evidence={','.join(item.evidence_refs)}"
                    )
                for item in snapshot.action_gates:
                    output.append(
                        f"(ERU RETURN_SELF_MODEL_ACTION_GATE GATE_{item.gate_id})"
                    )
                    lines.append(
                        f"- Action gate {item.gate_id} for {item.action_id}: "
                        f"{'ALLOWED' if item.allowed else 'BLOCKED'}; "
                        f"state_available={item.state_available}; "
                        f"blockers={','.join(item.blockers) or 'NONE'}"
                    )
                readback = (
                    f"Self-model snapshot: {len(snapshot.capabilities)} capability(s), "
                    f"{len(snapshot.commitments)} commitment(s), "
                    f"{1 if snapshot.internal_state is not None else 0} latest internal-state snapshot, "
                    f"{len(snapshot.action_attributions)} action-attribution record(s), "
                    f"{len(snapshot.action_gates)} action-gate record(s)."
                    + ("\n" + "\n".join(lines) if lines else "")
                )
                result = CognitiveRuntimeResult(
                    "self_model_snapshot", "COMPLETED",
                    (CognitiveTraceStep(
                        "inspect_self_model", "COMPLETED",
                        "Read-only snapshot composed from the capability ledger, internal-state ledger, and AgencyLedger.",
                    ),),
                    self_model_snapshot=snapshot,
                    english_readback=readback,
                    cbit_output="\n".join(output) if output else None,
                )
                return self._review_result(result, request_text, readback)
            if predicate == "REQUEST_SELF_MODEL_GUIDANCE":
                raw = request.object.strip()
                if raw.upper() == "LATEST":
                    context = None
                else:
                    context = self._decode_cbit_reference(raw, "CONTEXT_")
                guidance = self.self_model_guidance(context=context)
                output = "\n".join(
                    f"(ERU RETURN_SELF_MODEL_DIRECTIVE {item})"
                    for item in guidance.directives
                )
                readback = (
                    f"Self-model guidance for {guidance.context or 'latest context'}: "
                    + ", ".join(guidance.directives)
                    + (" " + " ".join(guidance.reasons) if guidance.reasons else "")
                )
                result = CognitiveRuntimeResult(
                    "self_model_guidance", "COMPLETED",
                    (CognitiveTraceStep(
                        "derive_self_model_guidance", "COMPLETED",
                        "Deterministic guidance was derived from the latest recorded computational state; no action was executed.",
                    ),),
                    self_model_guidance_result=guidance,
                    english_readback=readback,
                    cbit_output=output,
                )
                return self._review_result(result, request_text, readback)
        except (TypeError, ValueError, KeyError, RuntimeError) as error:
            return self._review_result(CognitiveRuntimeResult(
                "self_model_query", "REFUSED",
                (CognitiveTraceStep("validate_self_model_request", "REFUSED", str(error)),),
            ), request_text, "The self-model request was refused.")


    def _query_plan_cbit(self, request, request_text: str) -> CognitiveRuntimeResult:
        if request.subject.strip().upper() != "ERU":
            return self._review_result(CognitiveRuntimeResult(
                "plan_query", "REFUSED",
                (CognitiveTraceStep(
                    "validate_plan_request", "REFUSED",
                    "Plan requests must use ERU as the subject.",
                ),),
            ), request_text, "The plan request used an invalid subject.")
        predicate = request.predicate.upper()
        try:
            if predicate == "REQUEST_PLAN_PROPOSAL":
                objective_id = self._decode_cbit_reference(request.object, "OBJECTIVE_")
                plan = self.runtime.planning.propose_for_objective(objective_id)
                token = self._encode_cbit_reference("PLAN_", plan.plan_id)
                alternatives = self.runtime.planning.alternatives(plan.plan_id)
                primary_steps = self.runtime.plan_lifecycle_ledger.steps(plan.plan_id)
                alternative_summary = [
                    f"Alternative {alternative.ordinal}: cost={alternative.total_cost}; "
                    f"actions={', '.join(step.action for step in alternative.steps)}"
                    for alternative in alternatives
                ]
                alternative_tokens = [
                    self._encode_cbit_reference(
                        "ALTERNATIVE_", f"{plan.plan_id}:{alternative.ordinal}"
                    )
                    for alternative in alternatives
                ]
                readback = (
                    f"Created plan proposal {plan.plan_id} version {plan.version} "
                    f"for objective {objective_id}; primary cost={plan.total_cost}; "
                    f"primary actions={', '.join(step.action for step in primary_steps)}; "
                    f"{len(alternatives)} alternative(s). "
                    + ("\n" + "\n".join(alternative_summary) if alternative_summary else "")
                    + "\nThe proposal is not activated and no action was executed. "
                    "Risk and resource assessments are required before activation."
                )
                result = CognitiveRuntimeResult(
                    "plan_proposal", "PROPOSAL_CREATED",
                    (CognitiveTraceStep(
                        "propose_objective_plan", "COMPLETED",
                        "Existing symbolic planner produced a persistent proposal; no action was executed.",
                        plan.plan_id,
                    ),),
                    plan_record=plan,
                    english_readback=readback,
                    cbit_output="\n".join(
                        [f"(ERU RETURN_PLAN {token})"]
                        + [
                            f"(ERU RETURN_PLAN_ALTERNATIVE {alternative_token})"
                            for alternative_token in alternative_tokens
                        ]
                    ),
                )
                return self._review_result(result, request_text, readback)
            if predicate == "REQUEST_PLAN_ALTERNATIVE":
                encoded = self._decode_cbit_reference(
                    request.object, "ALTERNATIVE_"
                )
                try:
                    source_plan_id, ordinal_text = encoded.rsplit(":", 1)
                    ordinal = int(ordinal_text)
                except (ValueError, TypeError) as error:
                    raise ValueError(
                        "alternative reference must encode plan ID and ordinal"
                    ) from error
                plan = self.runtime.planning.propose_alternative(
                    source_plan_id, ordinal
                )
                token = self._encode_cbit_reference("PLAN_", plan.plan_id)
                readback = (
                    f"Created separate proposal {plan.plan_id} from alternative "
                    f"{ordinal} of {source_plan_id}. It remains PROPOSED; "
                    "no action was activated or executed."
                )
                result = CognitiveRuntimeResult(
                    "plan_alternative", "PROPOSAL_CREATED",
                    (CognitiveTraceStep(
                        "propose_plan_alternative", "COMPLETED",
                        "Stored alternative as a separate proposal; no action was executed.",
                        plan.plan_id,
                    ),),
                    plan_record=plan,
                    english_readback=readback,
                    cbit_output=f"(ERU RETURN_PLAN {token})",
                )
                return self._review_result(result, request_text, readback)
            if predicate == "REQUEST_PLAN_PROGRESS":
                plan_id = self._decode_cbit_reference(request.object, "PLAN_")
                progress = self.runtime.planning.progress(plan_id)
                output = [
                    f"(ERU RETURN_PLAN_STATUS {progress.plan.status.value})",
                    f"(ERU RETURN_PLAN_LEARNING_OUTCOME_RECORDED {'TRUE' if progress.learning_outcome_recorded else 'FALSE'})",
                ]
                if progress.learning_error:
                    output.append(
                        f"(ERU RETURN_PLAN_LEARNING_ERROR "
                        f"{self._encode_cbit_reference('EVENT_', progress.learning_error)})"
                    )
                output.extend(
                    f"(ERU RETURN_PLAN_STEP_{step.status.value} "
                    f"{self._encode_cbit_reference('STEP_', step.step_id)})"
                    for step in progress.steps
                )
                lines = [
                    f"- Step {step.ordinal + 1} {step.step_id}: {step.status.value}; "
                    f"action={step.action}; risk={step.risk}; "
                    f"expected={step.expected_outcome}; observed={step.observed_outcome or 'NOT_RECORDED'}"
                    for step in progress.steps
                ]
                readback = (
                    f"Plan {plan_id}: {progress.plan.status.value}; "
                    f"{progress.completed_steps}/{progress.total_steps} steps completed; "
                    f"progress={progress.completion_ratio:.1%}; "
                    f"learning_outcome_recorded={progress.learning_outcome_recorded}."
                    + ("\n" + "\n".join(lines) if lines else "")
                    + ("\nBlockers: " + "; ".join(progress.blockers) if progress.blockers else "")
                    + ("\nLearning integration: " + progress.learning_error if progress.learning_error else "")
                )
                result = CognitiveRuntimeResult(
                    "plan_progress", "COMPLETED",
                    (CognitiveTraceStep(
                        "inspect_plan_progress", "COMPLETED",
                        "Read-only inspection of persisted plan and step state.",
                        plan_id,
                    ),),
                    plan_progress=progress,
                    english_readback=readback,
                    cbit_output="\n".join(output),
                )
                return self._review_result(result, request_text, readback)
            if predicate == "REQUEST_PLAN_HISTORY":
                plan_id = self._decode_cbit_reference(request.object, "PLAN_")
                events = self.runtime.plan_lifecycle_ledger.history(plan_id)
                output = "\n".join(
                    f"(ERU RETURN_PLAN_EVENT EVENT_{event.event_id})"
                    for event in events
                )
                lines = [
                    f"- [{event.event_id}] {event.event_type}; actor={event.actor}; "
                    f"reason={event.reason}; payload={event.payload}"
                    for event in events
                ]
                readback = (
                    f"Plan {plan_id} has {len(events)} historical event(s)."
                    + ("\n" + "\n".join(lines) if lines else "")
                )
                result = CognitiveRuntimeResult(
                    "plan_history", "COMPLETED" if events else "NO_HISTORY",
                    (CognitiveTraceStep(
                        "inspect_plan_history", "COMPLETED",
                        "Read-only retrieval of append-only plan lifecycle events.",
                        plan_id,
                    ),),
                    plan_history=events,
                    english_readback=readback,
                    cbit_output=output or None,
                )
                return self._review_result(result, request_text, readback)
        except (TypeError, ValueError, KeyError, RuntimeError) as error:
            return self._review_result(CognitiveRuntimeResult(
                "plan_query", "REFUSED",
                (CognitiveTraceStep("validate_plan_request", "REFUSED", str(error)),),
            ), request_text, "The plan request was refused; no action was executed.")

    def _derive_for_subject(
        self, subject: str, problem_label: str, request_text: str
    ) -> CognitiveRuntimeResult:
        if subject.strip().upper() != "ERU":
            return self._review_result(CognitiveRuntimeResult(
                "mathematical_derivation", "REFUSED",
                (CognitiveTraceStep(
                    "validate_math_request", "REFUSED",
                    "Mathematical derivation requests must use ERU as the subject.",
                ),),
            ), request_text, "The mathematical request used an invalid subject and was refused.")
        core = self.runtime.interface.workspace.reasoner.core
        matches = tuple(
            item for item in core.cbits()
            if item.predicate == "MATHEMATICAL_RELATION"
            and (
                getattr(core.resolve_referent(item.subject), "label", None) or ""
            ).casefold() == problem_label.casefold()
        )
        if len(matches) != 1:
            status = "UNKNOWN_PROBLEM" if not matches else "AMBIGUOUS_PROBLEM"
            return self._review_result(CognitiveRuntimeResult(
                "mathematical_derivation", status,
                (CognitiveTraceStep(
                    "resolve_math_problem", "REFUSED",
                    f"Expected exactly one MATHEMATICAL_RELATION CBit for {problem_label}; found {len(matches)}.",
                ),),
            ), request_text, "The mathematical problem reference was missing or ambiguous.")
        try:
            derived = CBitMathematicalDeriver(core).derive(matches[0].id)
        except (KeyError, TypeError, ValueError, ArithmeticError) as error:
            return self._review_result(CognitiveRuntimeResult(
                "mathematical_derivation", "REFUSED",
                (CognitiveTraceStep("derive_mathematics", "REFUSED", str(error)),),
            ), request_text, "The mathematical CBit graph could not be safely derived.")
        result_cbit = core.get_cbit(derived.result_cbit_id)
        if result_cbit is None:
            return self._review_result(CognitiveRuntimeResult(
                "mathematical_derivation", "INTEGRITY_FAILURE",
                (CognitiveTraceStep(
                    "verify_math_result", "FAILED",
                    "The derivation returned a result ID that is absent from SemanticCore.",
                ),),
                mathematics=derived,
            ), request_text, "The mathematical derivation failed its integrity check.")
        verified = derived.verify(core)
        payload = json.loads(derived.payload)
        readback = (
            f"Calculated {payload['result']} {payload['result_unit']} using "
            f"{payload['relationship']}. The result is inferred and provisional; "
            "it has not been promoted to established knowledge."
        )
        return self._review_result(CognitiveRuntimeResult(
            "mathematical_derivation",
            "INFERRED_PROVISIONAL" if verified else "INTEGRITY_FAILURE",
            (
                CognitiveTraceStep(
                    "derive_mathematics", "COMPLETED",
                    "CBitMathematicalDeriver used supported relationship and operand CBits.",
                    str(derived.derivation_id),
                ),
                CognitiveTraceStep(
                    "replay_verification", "VERIFIED" if verified else "FAILED",
                    "The calculation and SemanticCore derivation were replay-checked.",
                    str(derived.result_cbit_id),
                ),
            ),
            mathematics=derived,
            english_readback=readback,
            cbit_output=format_cbit(core, result_cbit.proposition) if verified else None,
        ), request_text, readback)

    def _review_result(
        self,
        result: CognitiveRuntimeResult,
        question: str,
        answer: str,
        *,
        cycle: ReasoningCycleReport | None = None,
    ) -> CognitiveRuntimeResult:
        """Apply the same content, communication, and context review to direct operations."""
        upstream = (
            "NEEDS_REVIEW"
            if result.status in self.REVIEW_REQUIRED_STATUSES
            else result.status
        )
        if cycle is None:
            cycle = self.reasoning_cycle.run(ReasoningCycleRequest(
                question=question,
                draft=answer,
                upstream_status=upstream,
                answer_basis="; ".join(step.basis for step in result.trace),
                output_plan=self.output_planner.plan(OutputRequest(question, "REQUEST")),
            ))
        task_reference_line = (
            f"\nTASK_REFERENCE: {self.reasoning_task_reference(result.reasoning.task_id)}"
            if result.reasoning is not None else ""
        )
        return CognitiveRuntimeResult(
            operation=result.operation,
            status=result.status,
            trace=result.trace + (CognitiveTraceStep(
                "universal_pre_output_review",
                cycle.final_status,
                "The same content, communication, and context review used by conversation turns was applied to this operation.",
                cycle.cycle_id,
            ),),
            conversation=result.conversation,
            agency=result.agency,
            mathematics=result.mathematics,
            reasoning=result.reasoning,
            english_readback=result.english_readback or answer,
            reasoning_cycle=cycle,
            cbit_output=result.cbit_output,
            learning_questions=result.learning_questions,
            transition_review=result.transition_review,
            action_outcome_review=result.action_outcome_review,
            memory_results=result.memory_results,
            memory_review=result.memory_review,
            memory_decisions=result.memory_decisions,
            self_model_snapshot=result.self_model_snapshot,
            self_model_guidance_result=result.self_model_guidance_result,
            plan_record=result.plan_record,
            plan_progress=result.plan_progress,
            plan_history=result.plan_history,
            outgoing=ConversationMessage(
                act=MessageAct.ANSWER,
                content=(
                    f"STATUS: {result.status}\n"
                    f"CBIT: {result.cbit_output if result.cbit_output is not None else 'NONE'}\n"
                    f"REVIEW: {cycle.final_status}"
                    f"{task_reference_line}"
                    + (
                        "\n" + "\n".join(
                            f"QUESTION_{index}: {item.cbit}"
                            for index, item in enumerate(result.learning_questions, start=1)
                        )
                        if result.learning_questions else ""
                    )
                ),
                speaker="ERU",
            ),
        )

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("cognitive runtime is closed")

    def close(self) -> None:
        """Close this dispatcher without taking ownership of its wrapped runtime."""
        self._closed = True
