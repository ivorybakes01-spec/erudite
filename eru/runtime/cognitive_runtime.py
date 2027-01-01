"""Unified, CBit-native entry point for Eru's existing cognitive services.

This layer orchestrates existing services; it is not a new inference engine.
External communication remains explicit CBit message envelopes. Unsupported
requests are refused rather than translated or guessed.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from eru.knowledge.core.cbit_mathematical_derivation import (
    CBitMathematicalDeriver,
    DerivedCBitMathematicalResult,
)
from eru.knowledge.core.reasoning_controller import ReasoningController
from eru.knowledge.core.reasoning_models import ReasoningReport, ReasoningTask
from eru.runtime.cbit_conversation import parse_cbit_tuple
from eru.runtime.integrated_runtime import (
    AgencyCBitQueryResult,
    EruditeRuntime,
    IntegratedRuntimeTurn,
)
from eru.runtime.message import ConversationMessage, MessageAct, parse_message


@dataclass(frozen=True)
class CognitiveTraceStep:
    operation: str
    status: str
    basis: str
    result_reference: str | None = None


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


class CognitiveRuntime:
    """Coordinate conversation, learning, agency, mathematics, and reasoning.

    Dispatch is driven by explicit message acts and CBit request predicates.
    It never classifies free text into a task. The wrapped EruditeRuntime owns
    the shared DeveloperInterface, conversation loop, learning journal, and
    agency ledger; this class routes requests to those services.
    """

    AGENCY_REQUESTS = frozenset({
        "REQUEST_AGENCY_OBJECTIVES",
        "REQUEST_AGENCY_RECORDS",
        "REQUEST_MISTAKE_SIGNALS",
        "REQUEST_CURIOSITY_HISTORY",
    })

    def __init__(self, runtime: EruditeRuntime) -> None:
        if not isinstance(runtime, EruditeRuntime):
            raise TypeError("runtime must be an EruditeRuntime")
        self.runtime = runtime
        self.reasoning_controller = ReasoningController(runtime.interface)

    def handle(
        self,
        message: ConversationMessage | str,
        *,
        proposition_id: str | None = None,
        answer_event_id: str | None = None,
        project_id: str | None = None,
    ) -> CognitiveRuntimeResult:
        """Dispatch one explicit CBit message without free-text task guessing."""
        incoming = parse_message(message) if isinstance(message, str) else message
        if not isinstance(incoming, ConversationMessage):
            raise TypeError("message must be a ConversationMessage or explicit message envelope")

        if incoming.act is MessageAct.REQUEST:
            try:
                request = parse_cbit_tuple(incoming.content)
            except (TypeError, ValueError) as error:
                return CognitiveRuntimeResult(
                    "cbit_request", "MALFORMED_REQUEST",
                    (CognitiveTraceStep(
                        "parse_cbit_request", "REFUSED",
                        f"REQUEST content must be one valid CBit tuple: {error}",
                    ),),
                )
            if any(value is not None for value in (
                request.extra_role, request.extra_value, request.modifier,
                request.extra_proposition, request.data, request.frequency,
                request.prevalence,
            )):
                return CognitiveRuntimeResult(
                    "cbit_request", "UNSUPPORTED_COMPONENTS",
                    (CognitiveTraceStep(
                        "validate_cbit_request", "REFUSED",
                        "This request operation accepts a simple CBit triple; no components were ignored.",
                    ),),
                )
            predicate = request.predicate.upper()
            if predicate in self.AGENCY_REQUESTS:
                try:
                    agency = self.runtime.query_agency_cbit(request)
                except (TypeError, ValueError, KeyError) as error:
                    return CognitiveRuntimeResult(
                        "agency_query", "REFUSED",
                        (CognitiveTraceStep("agency_query", "REFUSED", str(error)),),
                    )
                return CognitiveRuntimeResult(
                    "agency_query", agency.status,
                    (CognitiveTraceStep(
                        "agency_query", agency.status,
                        "Explicit CBit request routed to the evidence-aware AgencyCoordinator.",
                        f"records:{len(agency.records)}",
                    ),),
                    agency=agency,
                )
            if predicate == "REQUEST_MATHEMATICAL_DERIVATION":
                return self._derive_for_subject(request.subject, request.object)
            return CognitiveRuntimeResult(
                "cbit_request", "UNKNOWN_OPERATION",
                (CognitiveTraceStep(
                    "select_operation", "REFUSED",
                    f"No registered runtime operation handles predicate {request.predicate!r}.",
                ),),
            )

        try:
            result = self.runtime.handle(
                incoming,
                proposition_id=proposition_id,
                answer_event_id=answer_event_id,
                project_id=project_id,
            )
        except (TypeError, ValueError, KeyError) as error:
            return CognitiveRuntimeResult(
                "conversation_or_learning", "REFUSED",
                (CognitiveTraceStep("dispatch_message", "REFUSED", str(error)),),
            )
        if result.learning_answer is not None:
            answer = result.learning_answer
            return CognitiveRuntimeResult(
                "learning_answer", "PROCESSED",
                (CognitiveTraceStep(
                    "learning_answer", "COMPLETED",
                    "Authenticated canonical proposition binding was passed to the durable learning dialogue.",
                    getattr(getattr(answer, "resolution", None), "question_id", None),
                ),),
                conversation=result,
            )
        turn = result.conversation_turn
        return CognitiveRuntimeResult(
            "cbit_conversation",
            turn.status if turn is not None else "NO_RESULT",
            (CognitiveTraceStep(
                "conversation_loop", "COMPLETED" if turn is not None else "SKIPPED",
                "Explicit message act routed to the existing CBit ConversationLoop.",
                turn.status if turn is not None else None,
            ),),
            conversation=result,
            english_readback=turn.english if turn is not None else None,
        )

    def reason(self, task: ReasoningTask) -> CognitiveRuntimeResult:
        """Run the existing bounded ReasoningController for a structured task."""
        report = self.reasoning_controller.run(task)
        return CognitiveRuntimeResult(
            "evidence_reasoning", report.status.value,
            (CognitiveTraceStep(
                "reasoning_controller", report.status.value,
                "A caller supplied an explicit ReasoningTask; no task was inferred from prose.",
                report.task_id,
            ),),
            reasoning=report,
        )

    def review_learning(
        self,
        *,
        minimum_examples: int = 2,
        minimum_validation_examples: int = 2,
        max_questions: int | None = None,
    ) -> CognitiveRuntimeResult:
        """Run the existing learning review and issue its bounded CBit questions."""
        review, questions = self.runtime.review_and_issue(
            minimum_examples=minimum_examples,
            minimum_validation_examples=minimum_validation_examples,
            max_questions=max_questions,
        )
        return CognitiveRuntimeResult(
            "learning_review", "COMPLETED",
            (CognitiveTraceStep(
                "learning_review", "COMPLETED",
                "LearningCoordinator reviewed examples and the durable dialogue bridge issued selected questions.",
                f"questions:{len(questions)}",
            ),),
            english_readback=(\n                f"Learning review found {len(review.candidate_reviews)} candidate review(s), "\n                f"{len(review.structural_candidates)} structural candidate(s), "\n                f"and issued {len(questions)} question(s)."\n            ),
        )

    def _derive_for_subject(self, subject: str, problem_label: str) -> CognitiveRuntimeResult:
        if subject.strip().upper() != "ERU":
            return CognitiveRuntimeResult(
                "mathematical_derivation", "REFUSED",
                (CognitiveTraceStep(
                    "validate_math_request", "REFUSED",
                    "Mathematical derivation requests must use ERU as the subject.",
                ),),
            )
        core = self.runtime.interface.workspace.reasoner.core
        matches = tuple(
            item for item in core.cbits()
            if item.predicate == "MATHEMATICAL_RELATION"
            and getattr(core.resolve_referent(item.subject), "label", "").casefold() == problem_label.casefold()
        )
        if len(matches) != 1:
            status = "UNKNOWN_PROBLEM" if not matches else "AMBIGUOUS_PROBLEM"
            return CognitiveRuntimeResult(
                "mathematical_derivation", status,
                (CognitiveTraceStep(
                    "resolve_math_problem", "REFUSED",
                    f"Expected exactly one MATHEMATICAL_RELATION CBit for {problem_label}; found {len(matches)}.",
                ),),
            )
        try:
            derived = CBitMathematicalDeriver(core).derive(matches[0].id)
        except (KeyError, TypeError, ValueError, ArithmeticError) as error:
            return CognitiveRuntimeResult(
                "mathematical_derivation", "REFUSED",
                (CognitiveTraceStep("derive_mathematics", "REFUSED", str(error)),),
            )
        result_cbit = core.get_cbit(derived.result_cbit_id)
        if result_cbit is None:
            return CognitiveRuntimeResult(
                "mathematical_derivation", "INTEGRITY_FAILURE",
                (CognitiveTraceStep(
                    "verify_math_result", "FAILED",
                    "The derivation returned a result ID that is absent from SemanticCore.",
                ),),
                mathematics=derived,
            )
        verified = derived.verify(core)
        payload = json.loads(derived.payload)
        readback = (
            f"Calculated {payload['result']} {payload['result_unit']} using "
            f"{payload['relationship']}. The result is inferred and provisional; "
            "it has not been promoted to established knowledge."
        )
        return CognitiveRuntimeResult(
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
        )
