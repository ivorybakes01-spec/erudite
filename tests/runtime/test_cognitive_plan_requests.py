from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.planning import PlanningPattern
from eru.runtime.cognitive_runtime import CognitiveRuntime
from eru.runtime.cbit_conversation import parse_cbit_tuple
from eru.runtime.cbit_planning import parse_action_schema
from eru.runtime.integrated_runtime import EruditeRuntime
from eru.runtime.message import ConversationMessage, MessageAct


class CognitivePlanRequestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "cognitive-plans.sqlite3"
        self.interface = DeveloperInterface()
        self.runtime = EruditeRuntime(
            self.interface, self.path, session_id="cbit-plans",
        )
        self.cognitive = self.runtime.cognitive
        self.interface.assert_cbit(
            parse_cbit_tuple("context=quest (MIRA HAS_KEY IRON_KEY)"),
            source="test-world",
        )
        self.interface.register_action(parse_action_schema(
            "unlock (?PERSON HAS_KEY IRON_KEY) => (?PERSON AT GATE)"
        ))
        self.interface.register_action(parse_action_schema(
            "open_gate (?PERSON HAS_KEY IRON_KEY) => (?PERSON AT GATE)"
        ))
        self.runtime.agency.add_objective(
            "reach-gate", "Reach the gate", priority=80, source="user",
            context="quest",
            pattern=PlanningPattern(
                "AT", (("SUBJECT", "MIRA"), ("OBJECT", "GATE"))
            ),
        )

    def tearDown(self):
        self.runtime.close()
        self.temp.cleanup()

    @staticmethod
    def request(predicate, object_value, subject="ERU"):
        return ConversationMessage(
            MessageAct.REQUEST, f"({subject} {predicate} {object_value})",
            speaker="USER",
        )

    def test_cbit_plan_proposal_uses_existing_planner_without_activation(self):
        objective = CognitiveRuntime.encode_reference("OBJECTIVE_", "reach-gate")
        result = self.cognitive.handle(
            self.request("REQUEST_PLAN_PROPOSAL", objective)
        )
        self.assertEqual(result.operation, "plan_proposal")
        self.assertEqual(result.status, "PROPOSAL_CREATED")
        self.assertEqual(result.plan_record.status.value, "PROPOSED")
        self.assertEqual(len(result.plan_progress.steps) if result.plan_progress else 0, 0)
        self.assertIn("RETURN_PLAN", result.cbit_output)
        self.assertIn("no action was executed", result.english_readback.lower())
        self.assertIn("alternative(s)", result.english_readback)
        for cbit in result.cbit_output.splitlines():
            self.assertIsNotNone(parse_cbit_tuple(cbit))
        alternatives = self.runtime.planning.alternatives(result.plan_record.plan_id)
        self.assertGreaterEqual(len(alternatives), 1)
        self.assertIn("RETURN_PLAN_ALTERNATIVE", result.cbit_output)
        steps = self.runtime.plan_lifecycle_ledger.steps(result.plan_record.plan_id)
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0].status.value, "PENDING")

    def test_cbit_can_propose_a_stored_alternative_without_activating_it(self):
        objective = CognitiveRuntime.encode_reference("OBJECTIVE_", "reach-gate")
        proposal = self.cognitive.handle(
            self.request("REQUEST_PLAN_PROPOSAL", objective)
        )
        alternatives = self.runtime.planning.alternatives(proposal.plan_record.plan_id)
        self.assertGreaterEqual(len(alternatives), 1)
        alternative_token = CognitiveRuntime.encode_reference(
            "ALTERNATIVE_", f"{proposal.plan_record.plan_id}:0"
        )
        selected = self.cognitive.handle(
            self.request("REQUEST_PLAN_ALTERNATIVE", alternative_token)
        )
        self.assertEqual(selected.status, "PROPOSAL_CREATED")
        self.assertEqual(selected.plan_record.status.value, "PROPOSED")
        self.assertEqual(selected.plan_record.version, 2)
        self.assertEqual(
            self.runtime.plan_lifecycle_ledger.steps(
                selected.plan_record.plan_id
            )[0].action,
            alternatives[0].steps[0].action,
        )
        self.assertIn("no action was activated or executed", selected.english_readback)
        for cbit in selected.cbit_output.splitlines():
            self.assertIsNotNone(parse_cbit_tuple(cbit))

    def test_cbit_unknown_plan_alternative_is_refused(self):
        token = CognitiveRuntime.encode_reference(
            "ALTERNATIVE_", "missing-plan:0"
        )
        result = self.cognitive.handle(
            self.request("REQUEST_PLAN_ALTERNATIVE", token)
        )
        self.assertEqual(result.status, "REFUSED")
        self.assertIn("no action was executed", result.english_readback.lower())

    def test_cbit_plan_progress_returns_persisted_status_and_step_references(self):
        objective = CognitiveRuntime.encode_reference("OBJECTIVE_", "reach-gate")
        proposal = self.cognitive.handle(
            self.request("REQUEST_PLAN_PROPOSAL", objective)
        )
        plan_token = CognitiveRuntime.encode_reference(
            "PLAN_", proposal.plan_record.plan_id
        )
        result = self.cognitive.handle(
            self.request("REQUEST_PLAN_PROGRESS", plan_token)
        )
        self.assertEqual(result.operation, "plan_progress")
        self.assertEqual(result.plan_progress.plan.status.value, "PROPOSED")
        self.assertEqual(result.plan_progress.steps[0].status.value, "PENDING")
        self.assertIn("RETURN_PLAN_STATUS PROPOSED", result.cbit_output)
        self.assertIn("RETURN_PLAN_STEP_PENDING", result.cbit_output)
        self.assertIn("RETURN_PLAN_LEARNING_OUTCOME_RECORDED FALSE", result.cbit_output)
        for cbit in result.cbit_output.splitlines():
            self.assertIsNotNone(parse_cbit_tuple(cbit))

    def test_cbit_progress_reports_verified_outcome_learning(self):
        plan = self.runtime.planning.propose_for_objective(
            "reach-gate", risk_estimates={"unlock": 0.1, "open_gate": 0.2}
        )
        activation = self.runtime.planning.activate(
            plan.plan_id, adjudicator="USER",
            rationale="Approve the plan",
            evidence_refs=("evidence:current-world-state",),
        )
        self.assertTrue(activation.activated)
        step = activation.progress.steps[0]
        self.runtime.planning.start_step(
            plan.plan_id, step.step_id, actor="ERU",
            rationale="Begin the reviewed action",
            evidence_refs=("observation:preconditions-current",),
        )
        progress = self.runtime.planning.record_step_outcome(
            plan.plan_id, step.step_id,
            observed_outcome="Mira reached the gate",
            success=True, source="environment-observer",
            evidence_refs=("observation:at-gate",),
        )
        self.assertTrue(progress.learning_outcome_recorded)
        plan_token = CognitiveRuntime.encode_reference("PLAN_", plan.plan_id)
        result = self.cognitive.handle(
            self.request("REQUEST_PLAN_PROGRESS", plan_token)
        )
        self.assertTrue(result.plan_progress.learning_outcome_recorded)
        self.assertIn("RETURN_PLAN_LEARNING_OUTCOME_RECORDED TRUE", result.cbit_output)
        self.assertEqual(
            self.runtime.continuous_learning.outcome_summary(context="quest")[0][1],
            1,
        )

    def test_cbit_plan_history_returns_append_only_events(self):
        objective = CognitiveRuntime.encode_reference("OBJECTIVE_", "reach-gate")
        proposal = self.cognitive.handle(
            self.request("REQUEST_PLAN_PROPOSAL", objective)
        )
        plan_token = CognitiveRuntime.encode_reference(
            "PLAN_", proposal.plan_record.plan_id
        )
        result = self.cognitive.handle(
            self.request("REQUEST_PLAN_HISTORY", plan_token)
        )
        self.assertEqual(result.operation, "plan_history")
        self.assertEqual(result.plan_history[0].event_type, "PROPOSED")
        self.assertIn("RETURN_PLAN_EVENT", result.cbit_output)

    def test_cbit_plan_requests_refuse_bad_subject_and_unknown_ids(self):
        objective = CognitiveRuntime.encode_reference("OBJECTIVE_", "missing-objective")
        wrong_subject = self.cognitive.handle(
            self.request("REQUEST_PLAN_PROPOSAL", objective, subject="CREATOR")
        )
        self.assertEqual(wrong_subject.status, "REFUSED")
        unknown = self.cognitive.handle(
            self.request("REQUEST_PLAN_PROPOSAL", objective)
        )
        self.assertEqual(unknown.status, "REFUSED")
        malformed = self.cognitive.handle(
            self.request("REQUEST_PLAN_PROGRESS", "PLAN_NOTHEX")
        )
        self.assertEqual(malformed.status, "REFUSED")

    def test_plan_proposal_requires_existing_grounded_objective(self):
        self.runtime.agency.add_objective(
            "unplanned", "Unplanned objective", priority=10, source="user"
        )
        token = CognitiveRuntime.encode_reference("OBJECTIVE_", "unplanned")
        result = self.cognitive.handle(
            self.request("REQUEST_PLAN_PROPOSAL", token)
        )
        self.assertEqual(result.status, "REFUSED")


if __name__ == "__main__":
    unittest.main()
