from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from pathlib import Path

from eru.dev import DeveloperInterface
from eru.contracts.cbit import CBitInput
from eru.knowledge.core.advanced_reasoning import AdvancedReasoningRequest, ProblemDecomposition, ProblemPart
from eru.knowledge.core.reasoning_models import ReasoningTask
from eru.knowledge.core.agency_coordinator import (
    ActionDeliberationSpec, ConsequenceLevel,
)
from eru.knowledge.core.uncertain_decisions import (
    DecisionContext, DecisionOutcome, UncertainAction, UncertainDecisionPolicy,
)
from eru.knowledge.core.action_evaluation import (
    ActionEvaluation, AssessmentBasis, AssessmentDirection, AssessmentMagnitude,
    ConfidenceLevel, DimensionAssessment, EvaluationDimension,
)
from eru.knowledge.core.semantic_core import (
    Argument, EvidenceStance, Polarity, Quantification, Scope,
)
from eru.knowledge.core.structured_data import StructuredData
from eru.knowledge.situation_model import SituationSnapshot
from eru.runtime.cognitive_runtime import CognitiveRuntime
from eru.knowledge.core.planning import PlanningPattern
from eru.knowledge.core.scenario_reasoner import ScenarioAction, ScenarioOutcome, ScenarioState
from eru.runtime.integrated_runtime import EruditeRuntime
from eru.runtime.message import ConversationMessage, MessageAct, format_message, parse_message
from eru.runtime.reasoning_cycle import ReasoningCycleRequest
from eru.runtime.cbit_conversation import parse_cbit_tuple


class CognitiveRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.interface = DeveloperInterface()
        self.directory = tempfile.TemporaryDirectory()
        self.database = Path(self.directory.name) / "runtime.sqlite"
        self.integrated = EruditeRuntime(
            self.interface, self.database, session_id="cognitive-test"
        )
        self.cognitive = CognitiveRuntime(self.integrated)

    def tearDown(self):
        self.integrated.close()
        self.directory.cleanup()

    def test_cbit_question_routes_to_existing_conversation_loop(self):
        result = self.cognitive.handle("QUESTION: ASK (DOG CAN FLY)")
        self.assertEqual(result.operation, "cbit_conversation")
        self.assertEqual(result.status, "UNKNOWN")
        self.assertIsNotNone(result.conversation)
        self.assertIsNotNone(result.english_readback)
        self.assertEqual(result.trace[0].operation, "conversation_loop")
        self.assertIsNotNone(result.reasoning_cycle)
        self.assertEqual(result.outgoing.act.value, "ANSWER")
        self.assertIn("STATUS: UNKNOWN", result.outgoing.content)
        self.assertIn("CBIT: NONE", result.outgoing.content)
        self.assertEqual(parse_message(format_message(result.outgoing), default_speaker="ERU"), result.outgoing)

    def test_dispatch_failure_still_receives_universal_pre_output_review(self):
        with patch.object(
            self.integrated, "handle", side_effect=ValueError("invalid binding")
        ):
            result = self.cognitive.handle("QUESTION: ASK (DOG CAN FLY)")
        self.assertEqual(result.status, "REFUSED")
        self.assertIsNotNone(result.reasoning_cycle)
        self.assertEqual(result.trace[-1].operation, "universal_pre_output_review")

    def test_agency_request_routes_by_explicit_cbit_predicate(self):
        self.integrated.agency.add_objective(
            "objective-1", "Review evidence quality", priority=50, source="test"
        )
        result = self.cognitive.handle(
            "REQUEST: (ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)"
        )
        self.assertEqual(result.operation, "agency_query")
        self.assertEqual(result.status, "OK")
        self.assertEqual(result.agency.records[0].objective_id, "objective-1")
        self.assertIsNotNone(result.reasoning_cycle)
        self.assertEqual(result.trace[-1].operation, "universal_pre_output_review")

    def test_malformed_or_unknown_requests_are_not_guessed(self):
        malformed = self.cognitive.handle("REQUEST: maybe do the thing")
        unknown = self.cognitive.handle("REQUEST: (ERU REQUEST_UNKNOWN_THING ALL)")
        self.assertEqual(malformed.status, "MALFORMED_REQUEST")
        self.assertEqual(unknown.status, "UNKNOWN_OPERATION")
        self.assertIsNone(malformed.conversation)
        self.assertIsNone(unknown.conversation)
        self.assertEqual(malformed.trace[-1].operation, "universal_pre_output_review")
        self.assertEqual(unknown.trace[-1].operation, "universal_pre_output_review")

    def test_mathematical_request_derives_only_supported_cbit_graph(self):
        core = self.interface.workspace.reasoner.core
        problem = core.create_concept(label="PROBLEM_A")
        relationship = core.create_concept(label="TOTAL_OF_PARTS")
        item_kind = core.create_concept(label="APPLES")
        relation = core.create_cbit(
            problem.id, "MATHEMATICAL_RELATION", relationship.id,
            context="COGNITIVE_TEST",
        )
        core.create_evidence(
            relation.id, EvidenceStance.SUPPORTS, "test:relationship", 1.0
        )
        for label, value in (("PART_A", "3"), ("PART_B", "4")):
            item = core.create_concept(label=label)
            operand = core.create_cbit(
                problem.id, "HAS_MATH_OPERAND", item.id,
                fourth_component=item_kind.id, fourth_role="PART",
                context="COGNITIVE_TEST",
                data=StructuredData(
                    "QUANTITY", json.dumps({"value": value, "unit": "ITEMS"})
                ),
            )
            core.create_evidence(
                operand.id, EvidenceStance.SUPPORTS, f"test:{label}", 1.0
            )

        result = self.cognitive.handle(
            "REQUEST: (ERU REQUEST_MATHEMATICAL_DERIVATION PROBLEM_A)"
        )
        self.assertEqual(result.operation, "mathematical_derivation")
        self.assertEqual(result.status, "INFERRED_PROVISIONAL")
        self.assertTrue(result.mathematics.verify(core))
        self.assertIn("7 ITEMS", result.english_readback)
        self.assertIn("HAS_MATHEMATICAL_RESULT", result.cbit_output)
        self.assertEqual(result.outgoing.act.value, "ANSWER")
        self.assertIn(result.cbit_output, result.outgoing.content)
        parsed_output = parse_cbit_tuple(result.cbit_output)
        self.assertEqual(parsed_output.predicate, "HAS_MATHEMATICAL_RESULT")
        self.assertEqual(parse_message(format_message(result.outgoing), default_speaker="ERU"), result.outgoing)
        self.assertEqual(len(result.trace), 3)
        self.assertIsNotNone(result.reasoning_cycle)
        self.assertEqual(result.reasoning_cycle.final_status, "READY_WITH_CAVEATS")

    def test_unlabelled_math_subject_does_not_crash_problem_lookup(self):
        core = self.interface.workspace.reasoner.core
        subject = core.create_concept()
        relationship = core.create_concept(label="TOTAL_OF_PARTS")
        proposition = core.create_cbit(subject.id, "MATHEMATICAL_RELATION", relationship.id)
        core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, "test:unlabelled", 1.0
        )
        result = self.cognitive.handle(
            "REQUEST: (ERU REQUEST_MATHEMATICAL_DERIVATION UNLABELLED_PROBLEM)"
        )
        self.assertEqual(result.status, "UNKNOWN_PROBLEM")
        self.assertIsNotNone(result.reasoning_cycle)

    def test_mathematical_request_refuses_missing_and_ambiguous_problem(self):
        missing = self.cognitive.handle(
            "REQUEST: (ERU REQUEST_MATHEMATICAL_DERIVATION NO_SUCH_PROBLEM)"
        )
        self.assertEqual(missing.status, "UNKNOWN_PROBLEM")
        self.assertIsNotNone(missing.reasoning_cycle)
        self.assertEqual(missing.trace[-1].operation, "universal_pre_output_review")

    def test_reasoning_task_uses_existing_bounded_reasoning_controller(self):
        reasoner = self.interface.workspace.reasoner
        goal = reasoner.create_triple(
            reasoner.entity("DEVICE"), "IS_A", reasoner.entity("APPLIANCE"),
            context="COGNITIVE_REASONING",
        )
        result = self.cognitive.reason(ReasoningTask(
            "Determine whether the device is an appliance.",
            (str(goal.id),),
            "COGNITIVE_REASONING",
            max_steps=2,
        ))
        self.assertEqual(result.operation, "evidence_reasoning")
        self.assertEqual(result.reasoning.status.value, "UNRESOLVED")
        self.assertEqual(result.trace[0].operation, "reasoning_controller")
        self.assertIsNotNone(result.reasoning_cycle)

    def test_run_cycle_accepts_explicit_structured_cycle_request(self):
        result = self.cognitive.run_cycle(ReasoningCycleRequest(
            question="Review this explicit structured request.",
            draft="The supplied information is insufficient.",
            upstream_status="UNKNOWN",
            answer_basis="No evidence was supplied.",
        ))
        self.assertEqual(result.operation, "cognitive_cycle")
        self.assertIsNotNone(result.reasoning_cycle)
        self.assertEqual(result.reasoning_cycle.stages[-1].name, "communication_review")
        self.assertEqual(result.trace[-1].operation, "communication_review")

    def test_explicit_scenario_cycle_uses_shared_orchestrator(self):
        precondition = PlanningPattern(
            "HAS_STATE", (("SUBJECT", "DEVICE"), ("OBJECT", "OFF"))
        )
        goal = PlanningPattern(
            "HAS_STATE", (("SUBJECT", "DEVICE"), ("OBJECT", "ON"))
        )
        state = ScenarioState.from_patterns((precondition,))
        action = ScenarioAction(
            "switch_on",
            (precondition,),
            (ScenarioOutcome("success", "explicit test model", (goal,)),),
        )
        result = self.cognitive.run_cycle(ReasoningCycleRequest(
            question="What could happen if the device is switched on?",
            draft="The scenario model contains one declared outcome.",
            upstream_status="SCENARIO_SUPPLIED",
            answer_basis="The caller supplied a complete hypothetical state and action model.",
            scenario_initial_state=state,
            scenario_actions=(action,),
            scenario_goal=goal,
        ))
        self.assertEqual(result.operation, "cognitive_cycle")
        self.assertIsNotNone(result.reasoning_cycle)
        possibility_stage = next(
            stage for stage in result.reasoning_cycle.stages
            if stage.name == "possibility_exploration"
        )
        self.assertEqual(possibility_stage.status.value, "COMPLETED")
        self.assertEqual(result.trace[-1].operation, "communication_review")

    def test_cbit_request_resumes_saved_reasoning_task(self):
        reasoner = self.interface.workspace.reasoner
        goal = reasoner.create_triple(
            reasoner.entity("SENSOR"), "IS_A", reasoner.entity("DEVICE"),
            context="RESUME_TEST",
        )
        initial = self.interface.run_reasoning_task(
            "Assess the sensor classification.",
            (str(goal.id),),
            "RESUME_TEST",
            max_steps=2,
        )
        reference = self.cognitive.reasoning_task_reference(initial.task_id)
        self.assertTrue(reference.startswith("TASK_"))
        self.assertEqual(bytes.fromhex(reference[5:]).decode("utf-8"), initial.task_id)
        result = self.cognitive.handle(
            f"REQUEST: (ERU REQUEST_REASONING_TASK {reference})"
        )
        self.assertEqual(result.operation, "evidence_reasoning")
        self.assertEqual(result.reasoning.task_id, initial.task_id)
        self.assertIsNotNone(result.reasoning_cycle)
        self.assertEqual(result.reasoning_cycle.final_status, "READY_WITH_CAVEATS")
        self.assertEqual(result.trace[-1].operation, "universal_pre_output_review")

    def test_cbit_request_runs_explicit_goal_through_reasoning_controller(self):
        reasoner = self.interface.workspace.reasoner
        goal = reasoner.create_triple(
            reasoner.entity("SENSOR"), "IS_A", reasoner.entity("DEVICE"),
            context="CBIT_GOAL_TEST",
        )
        reference = self.cognitive.reasoning_goal_reference(str(goal.id))
        self.assertTrue(reference.startswith("GOAL_"))
        self.assertEqual(
            bytes.fromhex(reference[5:]).decode("utf-8"), str(goal.id)
        )
        result = self.cognitive.handle(
            f"REQUEST: (ERU REQUEST_REASONING_TASK {reference})"
        )
        self.assertEqual(result.operation, "evidence_reasoning")
        self.assertEqual(result.status, "UNRESOLVED")
        self.assertEqual(result.reasoning.goals[0].proposition_id, str(goal.id))
        self.assertEqual(result.reasoning_cycle.stages[0].status.value, "COMPLETED")
        self.assertEqual(result.reasoning_cycle.final_status, "READY_WITH_CAVEATS")
        self.assertEqual(result.trace[-1].operation, "universal_pre_output_review")
        self.assertEqual(result.outgoing.act, MessageAct.ANSWER)
        task_reference = self.cognitive.reasoning_task_reference(result.reasoning.task_id)
        self.assertIn(f"TASK_REFERENCE: {task_reference}", result.outgoing.content)
        resumed = self.cognitive.handle(
            f"REQUEST: (ERU REQUEST_REASONING_TASK {task_reference})"
        )
        self.assertEqual(resumed.reasoning.task_id, result.reasoning.task_id)

    def test_supported_cbit_goal_is_returned_as_cbit_not_english_guess(self):
        reasoner = self.interface.workspace.reasoner
        core = self.interface.workspace.reasoner.core
        goal = reasoner.create_triple(
            reasoner.entity("DOG"), "IS_A", reasoner.entity("ANIMAL"),
            context="SUPPORTED_GOAL_TEST",
        )
        core.create_evidence(
            goal.id, EvidenceStance.SUPPORTS, "test:supported-goal", 1.0
        )
        reference = self.cognitive.reasoning_goal_reference(str(goal.id))
        result = self.cognitive.handle(
            f"REQUEST: (ERU REQUEST_REASONING_TASK {reference})"
        )
        self.assertEqual(result.status, "COMPLETE")
        self.assertIsNotNone(result.cbit_output)
        self.assertEqual(parse_cbit_tuple(result.cbit_output).predicate, "IS_A")
        self.assertIn(result.cbit_output, result.outgoing.content)

    def test_cbit_request_rejects_missing_explicit_goal(self):
        reference = self.cognitive.reasoning_goal_reference("missing-proposition")
        result = self.cognitive.handle(
            f"REQUEST: (ERU REQUEST_REASONING_TASK {reference})"
        )
        self.assertEqual(result.status, "UNKNOWN_GOAL")
        self.assertEqual(result.trace[-1].operation, "universal_pre_output_review")

    def test_malformed_saved_task_reference_is_refused_and_reviewed(self):
        result = self.cognitive.handle(
            "REQUEST: (ERU REQUEST_REASONING_TASK TASK_NOT_A_VALID_REFERENCE)"
        )
        self.assertEqual(result.status, "REFUSED")
        self.assertEqual(result.trace[0].operation, "validate_reasoning_task_reference")
        self.assertEqual(result.trace[-1].operation, "universal_pre_output_review")

    def test_learning_review_returns_issued_questions_as_cbit(self):
        core = self.interface.workspace.reasoner.core

        def property_for(subject, predicate):
            proposition = core.create_proposition(
                predicate, (Argument("SUBJECT", subject.id),),
                polarity=Polarity.POSITIVE, scope=Scope.KIND,
                quantification=Quantification.GENERIC, context="materials-lab",
            )
            core.create_evidence(
                proposition.id, EvidenceStance.SUPPORTS,
                f"{subject.label}:{predicate}", 1.0,
            )

        for label in ("metal-a", "metal-b"):
            subject = core.create_concept(label=label)
            property_for(subject, "METALLIC")
            property_for(subject, "CONDUCTIVE")
        unknown = core.create_concept(label="metal-unknown")
        property_for(unknown, "METALLIC")

        result = self.cognitive.handle(
            "REQUEST: (ERU REQUEST_LEARNING_REVIEW ACTIVE)"
        )
        self.assertEqual(result.status, "COMPLETED")
        self.assertTrue(result.learning_questions)
        self.assertEqual(result.outgoing.act, MessageAct.ANSWER)
        for index, question in enumerate(result.learning_questions, start=1):
            self.assertIn(
                f"QUESTION_{index}: {question.cbit}",
                result.outgoing.content,
            )
        self.assertIsNotNone(result.reasoning_cycle)

    def test_cbit_request_runs_learning_review_through_shared_cycle(self):
        result = self.cognitive.handle(
            "REQUEST: (ERU REQUEST_LEARNING_REVIEW ACTIVE)"
        )
        self.assertEqual(result.operation, "learning_review")
        self.assertEqual(result.status, "COMPLETED")
        self.assertIsNotNone(result.reasoning_cycle)

    def test_request_rejects_unhandled_optional_components(self):
        result = self.cognitive.handle(
            "REQUEST: (ERU REQUEST_AGENCY_OBJECTIVES ACTIVE FOURTH=CAUSE)"
        )
        self.assertEqual(result.status, "UNSUPPORTED_COMPONENTS")
        self.assertEqual(result.trace[-1].operation, "universal_pre_output_review")


    def test_direct_request_rejects_ignored_project_context(self):
        with self.assertRaisesRegex(ValueError, "do not accept"):
            self.cognitive.handle(
                "REQUEST: (ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)",
                project_id="project-1",
            )

    def test_cognitive_runtime_close_does_not_close_wrapped_runtime(self):
        self.cognitive.close()
        with self.assertRaisesRegex(RuntimeError, "cognitive runtime is closed"):
            self.cognitive.handle("QUESTION: ASK (DOG CAN FLY)")
        self.assertEqual(self.integrated.open_learning_questions(), ())


    def test_cognitive_runtime_builds_shared_agency_action_guard(self):
        core = self.interface.workspace.reasoner.core
        subject = core.create_concept(label="GUARD_SUBJECT")
        state = core.create_concept(label="GUARD_STATE")
        claim = core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", subject.id), Argument("OBJECT", state.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        evidence = core.create_evidence(
            claim.id, EvidenceStance.SUPPORTS, "guard-sensor", 0.95
        )
        supplied = []

        def provide(action_id, visible_state):
            supplied.append((action_id, dict(visible_state)))
            return ActionDeliberationSpec(
                model=UncertainAction(
                    action_id,
                    (DecisionOutcome("success", 1.0, 1.0),),
                    "state-specific reviewed outcome model",
                ),
                context=DecisionContext.GAME,
                consequence=ConsequenceLevel.LOW,
                reversible=True,
                human_authorized=False,
                evidence_basis=((str(claim.id), (str(evidence.id),)),),
                policy=UncertainDecisionPolicy(),
            )

        guard = self.cognitive.create_action_guard(provide)
        self.assertTrue(guard("inspect-state", {"visible": "current"}))
        self.assertEqual(supplied, [("inspect-state", {"visible": "current"})])
        self.assertIsNotNone(guard.last_preflight)
        self.assertEqual(guard.last_preflight.action_id, "inspect-state")
        self.assertEqual(len(self.integrated.agency.records(kind="ACTION_PREFLIGHT")), 1)


    def test_self_model_state_can_block_otherwise_approved_action(self):
        from eru.knowledge.core.self_model import InternalSignal

        core = self.interface.workspace.reasoner.core
        subject = core.create_concept(label="SELF_MODEL_GUARD_SUBJECT")
        state = core.create_concept(label="SELF_MODEL_GUARD_STATE")
        claim = core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", subject.id), Argument("OBJECT", state.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        evidence = core.create_evidence(
            claim.id, EvidenceStance.SUPPORTS, "self-model-guard-sensor", 0.95
        )
        self.integrated.self_model_ledger.record_internal_state(
            "high-risk-context",
            {InternalSignal.RISK: 0.95},
            source="risk-assessor",
            evidence_refs=("trace:self-model-risk",),
        )

        def provide(action_id, visible_state):
            return ActionDeliberationSpec(
                model=UncertainAction(
                    action_id,
                    (DecisionOutcome("success", 1.0, 1.0),),
                    "agency preflight is otherwise approved",
                ),
                context=DecisionContext.GAME,
                consequence=ConsequenceLevel.LOW,
                reversible=True,
                human_authorized=False,
                evidence_basis=((str(claim.id), (str(evidence.id),)),),
                policy=UncertainDecisionPolicy(),
            )

        guard = self.cognitive.create_action_guard(provide)
        self.assertFalse(guard(
            "advance", {"visible": "current", "context": "high-risk-context"}
        ))
        self.assertIsNotNone(guard.last_preflight)
        self.assertTrue(guard.last_preflight.may_request_execution)
        gate = self.integrated.self_model_ledger.action_gate_history("advance")[0]
        self.assertFalse(gate.allowed)
        self.assertEqual(gate.blockers, ("REQUIRE_STRICTER_ACTION_PREFLIGHT",))

    def _action_evaluations(self, evidence_ids):
        predicted = ActionEvaluation(
            "switch-on", "test-lab",
            (DimensionAssessment(
                EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE,
                AssessmentMagnitude.HIGH,
                AssessmentBasis.PREDICTED,
                ConfidenceLevel.MODERATE,
                ("prediction:goal-progress",),
                "The action is expected to make strong goal progress.",
            ),),
        )
        observed = ActionEvaluation(
            "switch-on", "test-lab",
            (DimensionAssessment(
                EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE,
                AssessmentMagnitude.LOW,
                AssessmentBasis.OBSERVED,
                ConfidenceLevel.HIGH,
                tuple(evidence_ids),
                "The observed goal progress was smaller than predicted.",
            ),),
        )
        return predicted, observed

    def test_action_outcome_mismatch_creates_evidence_backed_mistake_signal(self):
        core = self.interface.workspace.reasoner.core
        subject = core.create_concept(label="OUTCOME_SUBJECT")
        state = core.create_concept(label="OUTCOME_STATE")
        proposition = core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", subject.id), Argument("OBJECT", state.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context="OUTCOME_TEST",
        )
        evidence = core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, "outcome-sensor", 0.95
        )
        predicted, observed = self._action_evaluations((str(evidence.id),))
        original_status = core.status_for(proposition.id)

        result = self.cognitive.review_action_outcome(
            predicted, observed,
            decision_id="decision-outcome-1",
            evidence_basis=((str(proposition.id), (str(evidence.id),)),),
            source="outcome-review-test",
        )

        self.assertEqual(result.status, "MISMATCH_RECORDED")
        self.assertEqual(
            result.action_outcome_review.self_evaluation.assessment.value, "MISMATCH"
        )
        signals = self.integrated.agency_coordinator.mistake_signals()
        self.assertEqual(len(signals), 1)
        self.assertTrue(signals[0].evidence_current)
        self.assertEqual(core.status_for(proposition.id), original_status)
        self.assertEqual(self.integrated.agency.records(kind="CORRECTION_CANDIDATE"), ())
        self.assertEqual(result.outgoing.act, MessageAct.ANSWER)

    def test_mistake_signal_can_only_produce_a_provisional_supported_correction(self):
        core = self.interface.workspace.reasoner.core
        subject = core.create_concept(label="CORRECTION_SUBJECT")
        old_state = core.create_concept(label="CORRECTION_OLD_STATE")
        new_state = core.create_concept(label="CORRECTION_NEW_STATE")
        original = core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", subject.id), Argument("OBJECT", old_state.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context="CORRECTION_TEST",
        )
        original_evidence = core.create_evidence(
            original.id, EvidenceStance.SUPPORTS, "outcome-sensor", 0.9
        )
        candidate = core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", subject.id), Argument("OBJECT", new_state.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context="CORRECTION_TEST",
        )
        candidate_evidence = core.create_evidence(
            candidate.id, EvidenceStance.SUPPORTS, "independent-review", 0.95
        )
        predicted, observed = self._action_evaluations((str(original_evidence.id),))
        self.cognitive.review_action_outcome(
            predicted, observed,
            decision_id="decision-correction-1",
            evidence_basis=((str(original.id), (str(original_evidence.id),)),),
            source="correction-review-test",
        )
        signal = self.integrated.agency_coordinator.mistake_signals()[0]
        original_status = core.status_for(original.id)

        correction = self.integrated.agency_coordinator.propose_correction(
            signal.signal_id,
            str(original.id),
            str(candidate.id),
            evidence_ids=(str(candidate_evidence.id),),
            rationale="A separately supported candidate explanation should be reviewed.",
        )

        self.assertEqual(correction.status, "REVIEW_REQUIRED")
        self.assertEqual(core.status_for(original.id), original_status)
        record = self.integrated.agency.records(kind="CORRECTION_CANDIDATE")[-1]
        self.assertFalse(record["payload"]["adjudicated"])

    def test_withdrawn_mistake_evidence_blocks_correction_proposal(self):
        core = self.interface.workspace.reasoner.core
        subject = core.create_concept(label="WITHDRAWN_CORRECTION_SUBJECT")
        old_state = core.create_concept(label="WITHDRAWN_OLD_STATE")
        new_state = core.create_concept(label="WITHDRAWN_NEW_STATE")
        original = core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", subject.id), Argument("OBJECT", old_state.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        original_evidence = core.create_evidence(
            original.id, EvidenceStance.SUPPORTS, "outcome-sensor", 0.9
        )
        candidate = core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", subject.id), Argument("OBJECT", new_state.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        candidate_evidence = core.create_evidence(
            candidate.id, EvidenceStance.SUPPORTS, "candidate-source", 0.95
        )
        predicted, observed = self._action_evaluations((str(original_evidence.id),))
        self.cognitive.review_action_outcome(
            predicted, observed,
            decision_id="decision-correction-stale",
            evidence_basis=((str(original.id), (str(original_evidence.id),)),),
            source="correction-review-test",
        )
        signal = self.integrated.agency_coordinator.mistake_signals()[0]
        core.retract_evidence(
            original_evidence.id, actor="test", reason="original evidence withdrawn"
        )

        with self.assertRaisesRegex(ValueError, "no longer current"):
            self.integrated.agency_coordinator.propose_correction(
                signal.signal_id,
                str(original.id),
                str(candidate.id),
                evidence_ids=(str(candidate_evidence.id),),
                rationale="This must not proceed after signal evidence is withdrawn.",
            )

    def test_action_outcome_mismatch_without_explicit_evidence_binding_is_unverified(self):
        predicted, observed = self._action_evaluations(("unbound-evidence",))
        result = self.cognitive.review_action_outcome(
            predicted, observed,
            decision_id="decision-outcome-2",
            evidence_basis=(),
            source="outcome-review-test",
        )
        self.assertEqual(result.status, "UNVERIFIED_MISMATCH")
        self.assertIsNone(result.action_outcome_review.self_evaluation)
        self.assertEqual(self.integrated.agency.records(kind="SELF_EVALUATION"), ())

    def test_action_outcome_mismatch_with_wrong_proposition_binding_is_rejected(self):
        core = self.interface.workspace.reasoner.core
        first = core.create_concept(label="OUTCOME_FIRST")
        second = core.create_concept(label="OUTCOME_SECOND")
        first_claim = core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", first.id), Argument("OBJECT", second.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        second_claim = core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", second.id), Argument("OBJECT", first.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        evidence = core.create_evidence(
            first_claim.id, EvidenceStance.SUPPORTS, "outcome-sensor", 0.9
        )
        predicted, observed = self._action_evaluations((str(evidence.id),))
        result = self.cognitive.review_action_outcome(
            predicted, observed,
            decision_id="decision-outcome-3",
            evidence_basis=((str(second_claim.id), (str(evidence.id),)),),
            source="outcome-review-test",
        )
        self.assertEqual(result.status, "EVIDENCE_REJECTED")
        self.assertEqual(self.integrated.agency.records(kind="SELF_EVALUATION"), ())

    def test_stale_outcome_evidence_cannot_create_mistake_signal(self):
        core = self.interface.workspace.reasoner.core
        subject = core.create_concept(label="STALE_OUTCOME_SUBJECT")
        state = core.create_concept(label="STALE_OUTCOME_STATE")
        proposition = core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", subject.id), Argument("OBJECT", state.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        evidence = core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, "outcome-sensor", 0.9
        )
        core.retract_evidence(
            evidence.id, actor="test", reason="outcome evidence withdrawn"
        )
        predicted, observed = self._action_evaluations((str(evidence.id),))
        result = self.cognitive.review_action_outcome(
            predicted, observed,
            decision_id="decision-outcome-stale",
            evidence_basis=((str(proposition.id), (str(evidence.id),)),),
            source="outcome-review-test",
        )
        self.assertEqual(result.status, "EVIDENCE_REJECTED")
        self.assertEqual(self.integrated.agency.records(kind="SELF_EVALUATION"), ())

    def test_extra_unrelated_evidence_is_not_attached_to_mismatch(self):
        core = self.interface.workspace.reasoner.core
        concepts = [core.create_concept(label=f"EXTRA_EVIDENCE_{i}") for i in range(4)]
        observed_claim = core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", concepts[0].id), Argument("OBJECT", concepts[1].id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        unrelated_claim = core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", concepts[2].id), Argument("OBJECT", concepts[3].id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        observed_evidence = core.create_evidence(
            observed_claim.id, EvidenceStance.SUPPORTS, "outcome-sensor", 0.9
        )
        unrelated_evidence = core.create_evidence(
            unrelated_claim.id, EvidenceStance.SUPPORTS, "other-sensor", 0.9
        )
        predicted, observed = self._action_evaluations((str(observed_evidence.id),))
        result = self.cognitive.review_action_outcome(
            predicted, observed,
            decision_id="decision-outcome-extra",
            evidence_basis=(
                (str(observed_claim.id), (str(observed_evidence.id),)),
                (str(unrelated_claim.id), (str(unrelated_evidence.id),)),
            ),
            source="outcome-review-test",
        )
        self.assertEqual(result.status, "UNVERIFIED_MISMATCH")
        self.assertEqual(self.integrated.agency.records(kind="SELF_EVALUATION"), ())

    def test_matching_action_outcome_does_not_create_mistake_signal(self):
        predicted, observed = self._action_evaluations(("prediction:observed",))
        matching = ActionEvaluation(
            observed.action_id, observed.environment_id,
            (DimensionAssessment(
                EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE,
                AssessmentMagnitude.HIGH,
                AssessmentBasis.OBSERVED,
                ConfidenceLevel.HIGH,
                ("observation:matched",),
                "Observed outcome matched the prediction.",
            ),),
        )
        result = self.cognitive.review_action_outcome(
            predicted, matching,
            decision_id="decision-outcome-4",
            evidence_basis=(),
            source="outcome-review-test",
        )
        self.assertEqual(result.status, "MATCH")
        self.assertIsNone(result.action_outcome_review.self_evaluation)
        self.assertEqual(self.integrated.agency.records(kind="SELF_EVALUATION"), ())

    def test_action_transition_review_uses_shared_cycle_without_promoting_causation(self):
        core = self.interface.workspace.reasoner.core
        actor = core.create_concept(label="TRANSITION_ACTOR")
        device = core.create_concept(label="TRANSITION_DEVICE")
        on = core.create_concept(label="TRANSITION_ON")
        action = core.create_proposition(
            "SWITCH_ON",
            (Argument("AGENT", actor.id), Argument("OBJECT", device.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context="TRANSITION_TEST",
        )
        core.create_evidence(action.id, EvidenceStance.SUPPORTS, "action-observer", 0.9)
        before_effect = core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", device.id), Argument("OBJECT", on.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context="TRANSITION_TEST",
            data=StructuredData("STATE", "\"OFF\""),
        )
        core.create_evidence(
            before_effect.id, EvidenceStance.SUPPORTS, "state-sensor-before", 0.9
        )
        effect = core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", device.id), Argument("OBJECT", on.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context="TRANSITION_TEST",
            data=StructuredData("STATE", "\"ON\""),
        )
        core.create_evidence(effect.id, EvidenceStance.SUPPORTS, "state-sensor-after", 0.9)
        t0 = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)
        before = SituationSnapshot.capture(
            core, (before_effect.id,), captured_at=t0, scope="TRANSITION_SESSION"
        )
        after = SituationSnapshot.capture(
            core, (effect.id,), captured_at=t0 + timedelta(seconds=5),
            event_times={effect.id: t0 + timedelta(seconds=2)},
            scope="TRANSITION_SESSION",
        )
        original = core.to_dict()

        result = self.cognitive.review_action_transition(
            before, after,
            action_proposition_id=str(action.id),
            action_observed_at=t0 + timedelta(seconds=1),
        )

        self.assertEqual(result.operation, "action_transition_review")
        self.assertEqual(result.status, "REVIEW_REQUIRED")
        self.assertIsNotNone(result.transition_review)
        self.assertEqual(len(result.transition_review.effect_reviews), 1)
        self.assertEqual(
            result.transition_review.effect_reviews[0].causal_assessment.kind.value,
            "TEMPORAL_PRECEDENCE_ONLY",
        )
        self.assertIsNotNone(result.reasoning_cycle)
        self.assertEqual(result.reasoning_cycle.final_status, "READY_WITH_CAVEATS")
        self.assertEqual(result.outgoing.act, MessageAct.ANSWER)
        self.assertIn("STATUS: REVIEW_REQUIRED", result.outgoing.content)
        self.assertEqual(result.transition_review.action_proposition_id, str(action.id))
        self.assertEqual(core.to_dict(), original)

    def test_advanced_reasoning_is_exposed_through_cognitive_runtime(self):
        proposition, _ = self.interface.assert_cbit(
            CBitInput("DEVICE", "IS_A", "APPLIANCE", context="ADVANCED_RUNTIME"),
            source="test:advanced-runtime",
        )
        request = AdvancedReasoningRequest(
            ProblemDecomposition((
                ProblemPart("classification", "Check the device classification.", (str(proposition.id),)),
            )),
            context="ADVANCED_RUNTIME",
        )
        report = self.cognitive.reason_advanced(request)
        self.assertEqual(report.completed_parts, ("classification",))
        self.assertEqual(report.part_results[0].status, "COMPLETE")
        self.assertIn("No external action is executed", report.limitations[-2])

if __name__ == "__main__":
    unittest.main(verbosity=2)
