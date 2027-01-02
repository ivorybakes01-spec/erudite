from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.agency import AgencyLedger, ObjectiveStatus
from eru.knowledge.core.agency_coordinator import AgencyCoordinator
from eru.knowledge.core.planning import PlanOption, PlanResult, PlannedStep, PlanningPattern
from eru.runtime.continuous_learning import ContinuousLearningCoordinator
from eru.knowledge.core.plan_lifecycle import (
    PlanLifecycleCoordinator, PlanLifecycleLedger, PlanStatus, PlanStepStatus,
)
from eru.runtime.cbit_conversation import parse_cbit_tuple
from eru.runtime.cbit_planning import parse_action_schema
from eru.runtime.integrated_runtime import EruditeRuntime


class PlanLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "plans.sqlite3"
        self.interface = DeveloperInterface()
        self.agency_ledger = AgencyLedger(self.path)
        self.agency = AgencyCoordinator(self.interface, self.agency_ledger)
        self.ledger = PlanLifecycleLedger(self.path)
        self.coordinator = PlanLifecycleCoordinator(self.ledger, self.agency)
        self.agency_ledger.add_objective(
            "reach-gate", "Reach the gate", priority=80, source="user",
            context="quest",
            pattern=PlanningPattern(
                "AT", (("SUBJECT", "MIRA"), ("OBJECT", "GATE"))
            ),
        )

    def tearDown(self):
        self.ledger.close()
        self.agency_ledger.close()
        self.temp.cleanup()

    @staticmethod
    def result(*actions):
        steps = tuple(
            PlannedStep(
                action=action,
                bindings=(("PERSON", "MIRA"),),
                effects=(f"(MIRA COMPLETED_{action.upper()})",),
                cost=1.0,
            )
            for action in actions
        )
        return PlanResult(
            goal="(MIRA AT GATE)", context="quest", found=True,
            steps=steps, explored_states=5, total_cost=float(len(steps)),
        )

    def create_proposal(self, *, actions=("unlock", "cross"), **kwargs):
        return self.ledger.create_plan(
            "reach-gate", self.result(*actions),
            description="Reach the gate", source="test-planner", **kwargs,
        )

    def activate(self, plan):
        return self.ledger.activate_plan(
            plan.plan_id, adjudicator="USER",
            rationale="Reviewed the proposed plan",
            evidence_refs=("evidence:current-world-state",),
        )

    def test_integrated_runtime_exposes_shared_plan_lifecycle(self):
        runtime_path = Path(self.temp.name) / "integrated-runtime.sqlite3"
        runtime = EruditeRuntime(
            DeveloperInterface(), runtime_path, session_id="plan-lifecycle-integration"
        )
        try:
            self.assertIsInstance(runtime.plan_lifecycle_ledger, PlanLifecycleLedger)
            self.assertIsInstance(runtime.planning, PlanLifecycleCoordinator)
            self.assertIs(runtime.planning.agency, runtime.agency_coordinator)
            self.assertIs(runtime.planning.ledger, runtime.plan_lifecycle_ledger)
        finally:
            runtime.close()

    def test_plan_is_persisted_as_proposal_and_never_auto_activated(self):
        plan = self.create_proposal(risk_estimates={"unlock": 0.1, "cross": 0.2})
        self.assertEqual(plan.status, PlanStatus.PROPOSED)
        self.assertEqual(len(self.ledger.steps(plan.plan_id)), 2)
        self.assertEqual(self.ledger.steps(plan.plan_id)[0].status, PlanStepStatus.PENDING)
        self.assertEqual(self.ledger.history(plan.plan_id)[0].event_type, "PROPOSED")

    def test_planner_alternatives_are_persisted_and_can_be_proposed_separately(self):
        primary = PlannedStep(
            "unlock", (("PERSON", "MIRA"),),
            ("(MIRA AT GATE)",), cost=1.0,
        )
        alternative = PlannedStep(
            "open", (("PERSON", "MIRA"),),
            ("(MIRA AT GATE)",), cost=2.0,
        )
        result = PlanResult(
            goal="(MIRA AT GATE)", context="quest", found=True,
            steps=(primary,), explored_states=8, total_cost=1.0,
            alternatives=(PlanOption(
                steps=(alternative,), total_cost=2.0,
            ),),
        )
        plan = self.ledger.create_plan(
            "reach-gate", result, description="Reach the gate",
            source="planner", risk_estimates={"unlock": 0.1},
        )
        alternatives = self.coordinator.alternatives(plan.plan_id)
        self.assertEqual(len(alternatives), 1)
        self.assertEqual(alternatives[0].steps[0].action, "open")
        replacement = self.coordinator.propose_alternative(plan.plan_id, 0)
        self.assertEqual(replacement.version, 2)
        self.assertEqual(
            self.ledger.steps(replacement.plan_id)[0].action, "open"
        )
        self.assertEqual(self.ledger.get_plan(plan.plan_id).status, PlanStatus.PROPOSED)
        self.assertEqual(
            self.ledger.history(replacement.plan_id)[-1].event_type,
            "ALTERNATIVE_DERIVED_FROM",
        )
        with self.assertRaises(ValueError):
            self.coordinator.propose_alternative(plan.plan_id, 1)

    def test_invalid_alternative_shape_and_nonfinite_cost_are_rejected(self):
        step = PlannedStep(
            "unlock", (("PERSON", "MIRA"),),
            ("(MIRA AT GATE)",), cost=1.0,
        )
        invalid_shape = PlanResult(
            goal="(MIRA AT GATE)", context="quest", found=True,
            steps=(step,), explored_states=1, total_cost=1.0,
            alternatives=("not-a-plan-option",),
        )
        with self.assertRaises(TypeError):
            self.ledger.create_plan(
                "reach-gate", invalid_shape, description="Invalid alternative",
                source="test",
            )
        invalid_cost = PlanResult(
            goal="(MIRA AT GATE)", context="quest", found=True,
            steps=(step,), explored_states=1, total_cost=1.0,
            alternatives=(PlanOption(steps=(step,), total_cost=float("nan")),),
        )
        with self.assertRaises(ValueError):
            self.ledger.create_plan(
                "reach-gate", invalid_cost, description="Invalid cost",
                source="test",
            )

    def test_activation_and_step_start_reject_inactive_objectives(self):
        plan = self.create_proposal(
            actions=("unlock",), risk_estimates={"unlock": 0.1}
        )
        self.agency_ledger.update_objective(
            "reach-gate", status=ObjectiveStatus.COMPLETED,
            actor="USER", reason="Goal already achieved",
        )
        with self.assertRaises(ValueError):
            self.coordinator.activate(
                plan.plan_id, adjudicator="USER", rationale="Approve",
                evidence_refs=("evidence:world-state",),
            )
        self.assertEqual(
            self.ledger.get_plan(plan.plan_id).status, PlanStatus.PROPOSED
        )

    def test_active_plan_cannot_start_steps_after_objective_closes(self):
        plan = self.create_proposal(
            actions=("unlock",), risk_estimates={"unlock": 0.1}
        )
        activation = self.activate(plan)
        step = activation.progress.steps[0]
        self.agency_ledger.update_objective(
            "reach-gate", status=ObjectiveStatus.COMPLETED,
            actor="USER", reason="Goal achieved externally",
        )
        with self.assertRaises(ValueError):
            self.coordinator.start_step(
                plan.plan_id, step.step_id, actor="ERU",
                rationale="Attempt stale plan",
                evidence_refs=("observation:preconditions",),
            )
        self.assertEqual(
            self.ledger.get_step(plan.plan_id, step.step_id).status,
            PlanStepStatus.PENDING,
        )

    def test_activation_requires_risk_and_resource_assessments(self):
        plan = self.create_proposal(
            resource_requirements={0: {"key": 1.0}},
        )
        activation = self.activate(plan)
        self.assertFalse(activation.activated)
        self.assertIn("MISSING_RISK:unlock", activation.blockers)
        self.assertIn("MISSING_RESOURCE_BUDGET:key", activation.blockers)
        self.assertEqual(activation.progress.plan.status, PlanStatus.PROPOSED)

    def test_zero_resource_requirement_does_not_require_a_budget(self):
        plan = self.create_proposal(
            risk_estimates={"unlock": 0.1, "cross": 0.2},
            resource_requirements={0: {"key": 0.0}},
        )
        self.assertTrue(self.activate(plan).activated)

    def test_activation_rejects_insufficient_resource_budget(self):
        plan = self.create_proposal(
            risk_estimates={"unlock": 0.1, "cross": 0.2},
            resource_budget={"key": 0.5},
            resource_requirements={0: {"key": 1.0}},
        )
        activation = self.activate(plan)
        self.assertFalse(activation.activated)
        self.assertTrue(any(item.startswith("INSUFFICIENT_RESOURCE:key") for item in activation.blockers))

    def test_activation_and_step_outcomes_track_progress_to_completion(self):
        plan = self.create_proposal(
            risk_estimates={"unlock": 0.1, "cross": 0.2},
            resource_budget={"key": 1.0},
            resource_requirements={0: {"key": 1.0}},
        )
        activation = self.activate(plan)
        self.assertTrue(activation.activated)
        first, second = activation.progress.steps
        self.assertEqual(first.status, PlanStepStatus.READY)
        self.assertEqual(second.status, PlanStepStatus.PENDING)

        with self.assertRaises(ValueError):
            self.ledger.start_step(
                plan.plan_id, first.step_id, actor="ERU",
                rationale="Missing fresh evidence", evidence_refs=(),
            )
        started = self.ledger.start_step(
            plan.plan_id, first.step_id, actor="ERU",
            rationale="Begin the first reviewed step",
            evidence_refs=("observation:ready-state",),
        )
        self.assertEqual(started.status, PlanStepStatus.IN_PROGRESS)
        self.assertEqual(
            started.start_evidence_refs, ("observation:ready-state",)
        )
        progress = self.ledger.record_step_outcome(
            plan.plan_id, first.step_id,
            observed_outcome="The gate is unlocked",
            success=True, source="environment-observer",
            evidence_refs=("observation:gate-unlocked",),
        )
        self.assertEqual(progress.steps[1].status, PlanStepStatus.READY)
        self.ledger.start_step(
            plan.plan_id, second.step_id, actor="ERU",
            rationale="Begin the next reviewed step",
            evidence_refs=("observation:next-step-ready",),
        )
        progress = self.ledger.record_step_outcome(
            plan.plan_id, second.step_id,
            observed_outcome="Mira reached the gate",
            success=True, source="environment-observer",
            evidence_refs=("observation:at-gate",),
        )
        self.assertEqual(progress.plan.status, PlanStatus.COMPLETED)
        self.assertEqual(progress.completion_ratio, 1.0)
        self.assertEqual(progress.completed_steps, 2)

    def test_failed_outcome_marks_plan_failed_without_automatic_replanning(self):
        plan = self.create_proposal(risk_estimates={"unlock": 0.1, "cross": 0.2})
        self.activate(plan)
        first = self.ledger.steps(plan.plan_id)[0]
        self.ledger.start_step(
            plan.plan_id, first.step_id, actor="ERU", rationale="Attempt step",
            evidence_refs=("observation:step-preconditions",),
        )
        progress = self.ledger.record_step_outcome(
            plan.plan_id, first.step_id,
            observed_outcome="The gate remained locked",
            success=False, source="environment-observer",
            evidence_refs=("observation:gate-still-locked",),
        )
        self.assertEqual(progress.plan.status, PlanStatus.FAILED)
        self.assertEqual(progress.steps[0].status, PlanStepStatus.FAILED)
        self.assertEqual(len(self.ledger.plans_for_objective("reach-gate")), 1)

    def test_block_and_unblock_require_evidence_and_explicit_adjudication(self):
        plan = self.create_proposal(risk_estimates={"unlock": 0.1, "cross": 0.2})
        self.activate(plan)
        first = self.ledger.steps(plan.plan_id)[0]
        blocked = self.ledger.block_step(
            plan.plan_id, first.step_id, actor="environment",
            reason="The required key is not present",
            evidence_refs=("observation:key-missing",),
        )
        self.assertEqual(blocked.plan.status, PlanStatus.BLOCKED)
        self.assertEqual(blocked.blockers, (f"{first.step_id}:The required key is not present",))
        with self.assertRaises(ValueError):
            self.ledger.unblock_step(
                plan.plan_id, first.step_id, adjudicator="USER",
                rationale="No evidence supplied", evidence_refs=(),
            )
        unblocked = self.ledger.unblock_step(
            plan.plan_id, first.step_id, adjudicator="USER",
            rationale="The key was obtained",
            evidence_refs=("observation:key-obtained",),
        )
        self.assertEqual(unblocked.plan.status, PlanStatus.ACTIVE)
        self.assertEqual(unblocked.steps[0].status, PlanStepStatus.READY)

    def test_replanning_preserves_old_plan_and_creates_new_version(self):
        plan = self.create_proposal(risk_estimates={"unlock": 0.1, "cross": 0.2})
        self.activate(plan)
        first = self.ledger.steps(plan.plan_id)[0]
        self.ledger.start_step(
            plan.plan_id, first.step_id, actor="ERU", rationale="Attempt first step",
            evidence_refs=("observation:step-preconditions",),
        )
        self.ledger.record_step_outcome(
            plan.plan_id, first.step_id,
            observed_outcome="Gate cannot be unlocked",
            success=False, source="environment",
            evidence_refs=("observation:gate-failure",),
        )
        replacement = self.ledger.replan(
            plan.plan_id, self.result("find-key", "unlock", "cross"),
            adjudicator="USER", rationale="Use the newly observed constraint",
            evidence_refs=("observation:key-missing",),
            risk_estimates={"find-key": 0.2, "unlock": 0.1, "cross": 0.2},
        )
        self.assertEqual(replacement.version, 2)
        self.assertEqual(self.ledger.get_plan(plan.plan_id).status, PlanStatus.SUPERSEDED)
        self.assertEqual(replacement.status, PlanStatus.PROPOSED)
        self.assertEqual(self.ledger.history(plan.plan_id)[-1].event_type, "SUPERSEDED")
        self.assertEqual(self.ledger.history(replacement.plan_id)[-1].event_type, "REPLANNED_FROM")

    def test_zero_step_plan_requires_activation_evidence_and_then_completes(self):
        result = PlanResult(
            goal="(MIRA AT GATE)", context="quest", found=True,
            steps=(), explored_states=1, total_cost=0.0,
        )
        plan = self.ledger.create_plan(
            "reach-gate", result, description="Goal already satisfied",
            source="planner",
        )
        activation = self.activate(plan)
        self.assertTrue(activation.activated)
        self.assertEqual(activation.progress.plan.status, PlanStatus.COMPLETED)
        self.assertEqual(activation.progress.completion_ratio, 1.0)

    def test_failed_plan_result_and_invalid_risk_are_rejected(self):
        failed = PlanResult(
            goal="(MIRA AT GATE)", context="quest", found=False,
            steps=(), explored_states=10,
        )
        with self.assertRaises(ValueError):
            self.ledger.create_plan(
                "reach-gate", failed, description="No plan", source="planner",
            )
        with self.assertRaises(ValueError):
            self.create_proposal(risk_estimates={"unlock": 1.1, "cross": 0.2})

    def test_plan_progress_persists_across_reopen(self):
        plan = self.create_proposal(risk_estimates={"unlock": 0.1, "cross": 0.2})
        self.activate(plan)
        self.ledger.close()
        self.ledger = PlanLifecycleLedger(self.path)
        self.coordinator = PlanLifecycleCoordinator(self.ledger, self.agency)
        progress = self.coordinator.progress(plan.plan_id)
        self.assertEqual(progress.plan.status, PlanStatus.ACTIVE)
        self.assertEqual(progress.steps[0].status, PlanStepStatus.READY)
        self.assertEqual(len(self.ledger.history(plan.plan_id)), 2)

    def test_verified_plan_outcome_flows_into_continuous_learning(self):
        learning = ContinuousLearningCoordinator(self.interface, self.path)
        coordinator = PlanLifecycleCoordinator(
            self.ledger, self.agency, continuous_learning=learning
        )
        try:
            plan = self.create_proposal(
                actions=("unlock",),
                risk_estimates={"unlock": 0.1},
            )
            coordinator.activate(
                plan.plan_id, adjudicator="USER",
                rationale="Approve the reviewed plan",
                evidence_refs=("evidence:world-state",),
            )
            step = self.ledger.steps(plan.plan_id)[0]
            coordinator.start_step(
                plan.plan_id, step.step_id, actor="ERU",
                rationale="Begin reviewed step",
                evidence_refs=("observation:preconditions-current",),
            )
            progress = coordinator.record_step_outcome(
                plan.plan_id, step.step_id,
                observed_outcome="Gate unlocked",
                success=True, source="environment-observer",
                evidence_refs=("observation:gate-unlocked",),
            )
            self.assertTrue(progress.learning_outcome_recorded)
            self.assertIsNone(progress.learning_error)
            summary = learning.outcome_summary(context="quest")
            self.assertEqual(len(summary), 1)
            self.assertEqual(summary[0][0], "unlock")
            self.assertEqual(summary[0][1], 1)
            self.assertEqual(str(summary[0][2]), "1.0")
            self.assertIn(
                "LEARNING_OUTCOME_RECORDED",
                [event.event_type for event in self.ledger.history(plan.plan_id)],
            )
        finally:
            learning.close()

    def test_learning_integration_failure_is_reported_and_journalled(self):
        class FailingLearning:
            def record_outcome(self, *args, **kwargs):
                raise RuntimeError("learning journal unavailable")

        coordinator = PlanLifecycleCoordinator(
            self.ledger, self.agency, continuous_learning=FailingLearning()
        )
        plan = self.create_proposal(actions=("unlock",), risk_estimates={"unlock": 0.1})
        coordinator.activate(
            plan.plan_id, adjudicator="USER", rationale="Approve",
            evidence_refs=("evidence:world-state",),
        )
        step = self.ledger.steps(plan.plan_id)[0]
        coordinator.start_step(
            plan.plan_id, step.step_id, actor="ERU", rationale="Start",
            evidence_refs=("observation:preconditions",),
        )
        progress = coordinator.record_step_outcome(
            plan.plan_id, step.step_id, observed_outcome="Gate unlocked",
            success=True, source="environment",
            evidence_refs=("observation:gate-unlocked",),
        )
        self.assertFalse(progress.learning_outcome_recorded)
        self.assertIn("learning journal unavailable", progress.learning_error)
        self.assertEqual(
            self.ledger.history(plan.plan_id)[-1].event_type,
            "LEARNING_INTEGRATION_FAILED",
        )

    def test_failed_learning_integration_can_be_retried_idempotently(self):
        class FailingLearning:
            def record_outcome(self, *args, **kwargs):
                raise RuntimeError("temporary learning failure")

        coordinator = PlanLifecycleCoordinator(
            self.ledger, self.agency, continuous_learning=FailingLearning()
        )
        plan = self.create_proposal(actions=("unlock",), risk_estimates={"unlock": 0.1})
        coordinator.activate(
            plan.plan_id, adjudicator="USER", rationale="Approve",
            evidence_refs=("evidence:world-state",),
        )
        step = self.ledger.steps(plan.plan_id)[0]
        coordinator.start_step(
            plan.plan_id, step.step_id, actor="ERU", rationale="Start",
            evidence_refs=("observation:preconditions",),
        )
        failed = coordinator.record_step_outcome(
            plan.plan_id, step.step_id, observed_outcome="Gate unlocked",
            success=True, source="environment",
            evidence_refs=("observation:gate-unlocked",),
        )
        self.assertFalse(failed.learning_outcome_recorded)

        learning = ContinuousLearningCoordinator(self.interface, self.path)
        try:
            coordinator.continuous_learning = learning
            retried = coordinator.retry_learning_outcome(plan.plan_id, step.step_id)
            self.assertTrue(retried.learning_outcome_recorded)
            self.assertIsNone(retried.learning_error)
            summary = learning.outcome_summary(context="quest")
            self.assertEqual(summary[0][1], 1)
            self.assertEqual(str(summary[0][2]), "1.0")
            event_types = [
                event.event_type for event in self.ledger.history(plan.plan_id)
            ]
            self.assertIn("LEARNING_INTEGRATION_FAILED", event_types)
            self.assertIn("LEARNING_OUTCOME_RECORDED", event_types)
            retried_again = coordinator.retry_learning_outcome(plan.plan_id, step.step_id)
            self.assertTrue(retried_again.learning_outcome_recorded)
            self.assertEqual(
                len(learning.outcome_summary(context="quest")), 1
            )
        finally:
            learning.close()

    def test_missing_plan_context_is_not_fabricated_for_learning(self):
        learning = ContinuousLearningCoordinator(self.interface, self.path)
        coordinator = PlanLifecycleCoordinator(
            self.ledger, self.agency, continuous_learning=learning
        )
        try:
            result = PlanResult(
                goal="(MIRA AT GATE)", context=None, found=True,
                steps=(PlannedStep(
                    "unlock", (("PERSON", "MIRA"),),
                    ("(MIRA COMPLETED_UNLOCK)",), cost=1.0,
                ),),
                explored_states=1, total_cost=1.0,
            )
            plan = self.ledger.create_plan(
                "reach-gate", result, description="No context plan",
                source="test-planner", risk_estimates={"unlock": 0.1},
            )
            coordinator.activate(
                plan.plan_id, adjudicator="USER",
                rationale="Approve the plan",
                evidence_refs=("evidence:world-state",),
            )
            step = self.ledger.steps(plan.plan_id)[0]
            coordinator.start_step(
                plan.plan_id, step.step_id, actor="ERU",
                rationale="Begin step",
                evidence_refs=("observation:preconditions-current",),
            )
            progress = coordinator.record_step_outcome(
                plan.plan_id, step.step_id,
                observed_outcome="Gate unlocked",
                success=True, source="environment-observer",
                evidence_refs=("observation:gate-unlocked",),
            )
            self.assertFalse(progress.learning_outcome_recorded)
            self.assertIn("no explicit context", progress.learning_error)
            self.assertFalse(any(
                event.event_type == "LEARNING_OUTCOME_RECORDED"
                for event in self.ledger.history(plan.plan_id)
            ))
        finally:
            learning.close()

    def test_coordinator_uses_existing_agency_planner(self):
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
        plan = self.coordinator.propose_for_objective(
            "reach-gate", risk_estimates={"unlock": 0.1, "open_gate": 0.2}
        )
        self.assertEqual(plan.objective_id, "reach-gate")
        self.assertEqual(plan.status, PlanStatus.PROPOSED)
        primary_action = self.ledger.steps(plan.plan_id)[0].action
        alternatives = self.coordinator.alternatives(plan.plan_id)
        self.assertGreaterEqual(len(alternatives), 1)
        self.assertNotEqual(alternatives[0].steps[0].action, primary_action)

    def test_coordinator_rejects_inactive_objective(self):
        self.agency_ledger.update_objective(
            "reach-gate", status=ObjectiveStatus.PAUSED,
            actor="USER", reason="Pause objective",
        )
        with self.assertRaises(ValueError):
            self.coordinator.propose_for_objective("reach-gate")

    def test_starting_non_ready_step_is_rejected(self):
        plan = self.create_proposal(risk_estimates={"unlock": 0.1, "cross": 0.2})
        self.activate(plan)
        second = self.ledger.steps(plan.plan_id)[1]
        with self.assertRaises(ValueError):
            self.ledger.start_step(
                plan.plan_id, second.step_id, actor="ERU",
                rationale="Cannot skip first step",
                evidence_refs=("observation:step-preconditions",),
            )

    def test_future_pending_step_cannot_be_blocked_out_of_order(self):
        plan = self.create_proposal(risk_estimates={"unlock": 0.1, "cross": 0.2})
        self.activate(plan)
        second = self.ledger.steps(plan.plan_id)[1]
        with self.assertRaises(ValueError):
            self.ledger.block_step(
                plan.plan_id, second.step_id, actor="environment",
                reason="Cannot block an unready step",
                evidence_refs=("observation:future-blocker",),
            )

    def test_in_progress_plan_cannot_be_abandoned(self):
        plan = self.create_proposal(risk_estimates={"unlock": 0.1, "cross": 0.2})
        self.activate(plan)
        first = self.ledger.steps(plan.plan_id)[0]
        self.ledger.start_step(
            plan.plan_id, first.step_id, actor="ERU",
            rationale="Begin current step",
            evidence_refs=("observation:step-preconditions",),
        )
        with self.assertRaisesRegex(ValueError, "in progress"):
            self.ledger.abandon(
                plan.plan_id, actor="USER", reason="Cannot abandon an active step",
            )

    def test_invalid_resource_requirement_container_is_rejected(self):
        with self.assertRaises(TypeError):
            self.create_proposal(
                risk_estimates={"unlock": 0.1, "cross": 0.2},
                resource_requirements=[],
            )

    def test_abandonment_is_append_only_and_terminal(self):
        plan = self.create_proposal(risk_estimates={"unlock": 0.1, "cross": 0.2})
        abandoned = self.ledger.abandon(
            plan.plan_id, actor="USER", reason="Objective no longer needed",
        )
        self.assertEqual(abandoned.status, PlanStatus.ABANDONED)
        self.assertEqual(self.ledger.history(plan.plan_id)[-1].event_type, "ABANDONED")
        with self.assertRaises(ValueError):
            self.ledger.abandon(
                plan.plan_id, actor="USER", reason="Already abandoned",
            )


if __name__ == "__main__":
    unittest.main()
