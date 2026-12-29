"""Tests for the unified inspectable reasoning cycle."""
from __future__ import annotations

import unittest

from eru.runtime import (
    CycleStageStatus,
    OutputDisposition,
    ReasoningCycle,
    ReasoningCycleRequest,
)

from eru.dev.interface import DeveloperInterface
from eru.ethics.deliberation import (
    ActionOption,
    Consequence,
    DeliberationCase,
    ImpactDirection,
    PossibleOutcome,
)
from eru.ethics.principles import MoralPrincipleRegistry, foundational_moral_proposals_v1
from eru.knowledge.core.planning import PlanningPattern
from eru.knowledge.core.reasoning_controller import ReasoningTask
from eru.knowledge.core.scenario_reasoner import ScenarioAction, ScenarioOutcome, ScenarioState
from eru.knowledge.core.uncertain_decisions import (
    DecisionContext,
    DecisionOutcome,
    UncertainAction,
)


class ReasoningCycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.interface = DeveloperInterface()
        self.cycle = ReasoningCycle(self.interface)

    def request(self, **overrides: object) -> ReasoningCycleRequest:
        values: dict[str, object] = {
            "question": "What should Eru answer?",
            "draft": "The supplied answer is preserved.",
            "upstream_status": "ANSWERED",
            "answer_basis": "A caller supplied a supported answer basis.",
        }
        values.update(overrides)
        return ReasoningCycleRequest(**values)  # type: ignore[arg-type]

    def test_routine_cycle_skips_unrequested_services_and_reviews_output(self) -> None:
        report = self.cycle.run(self.request(), cycle_id="routine")

        self.assertEqual(report.cycle_id, "routine")
        self.assertEqual(
            [stage.status for stage in report.stages],
            [
                CycleStageStatus.SKIPPED,
                CycleStageStatus.SKIPPED,
                CycleStageStatus.SKIPPED,
                CycleStageStatus.SKIPPED,
                CycleStageStatus.SKIPPED,
                CycleStageStatus.COMPLETED,
            ],
        )
        self.assertEqual(report.final_status, OutputDisposition.READY.value)
        self.assertFalse(report.external_action_executed)
        self.assertTrue(report.pre_output.draft_preserved)

    def test_reasoning_task_is_delegated_to_existing_bounded_controller(self) -> None:
        reasoner = self.interface.workspace.reasoner
        goal = reasoner.create_triple(
            reasoner.entity("DOG"), "CAN", reasoner.entity("BARK")
        )
        task = ReasoningTask(
            "Assess whether the supplied knowledge supports the goal.",
            (str(goal.id),),
            None,
        )

        report = self.cycle.run(self.request(reasoning_task=task))

        self.assertIsNotNone(report.reasoning)
        self.assertEqual(report.reasoning.objective, task.objective)
        self.assertEqual(report.stages[0].status, CycleStageStatus.COMPLETED)
        self.assertEqual(report.stages[2].status, CycleStageStatus.SKIPPED)

    def test_planning_is_reported_skipped_when_no_schema_is_applicable(self) -> None:
        reasoner = self.interface.workspace.reasoner
        goal = reasoner.create_triple(
            reasoner.entity("DOG"), "CAN", reasoner.entity("BARK")
        )
        task = ReasoningTask(
            "Plan how to reach the unknown goal.",
            (str(goal.id),),
            None,
            plan_unresolved_goals=True,
        )

        report = self.cycle.run(self.request(reasoning_task=task))

        self.assertEqual(report.stages[2].status, CycleStageStatus.SKIPPED)
        self.assertIn("no grounded unresolved goal", report.stages[2].rationale)

    def test_cycle_runs_bounded_scenario_exploration_without_inventing_probabilities(self) -> None:
        ready = PlanningPattern(
            "READY", (("SUBJECT", "MIRA"), ("OBJECT", "TRUE"))
        )
        done = PlanningPattern(
            "DONE", (("SUBJECT", "?PERSON"), ("OBJECT", "TRUE"))
        )
        initial = ScenarioState.from_patterns((ready,))
        action = ScenarioAction(
            "complete_task",
            (PlanningPattern(
                "READY", (("SUBJECT", "?PERSON"), ("OBJECT", "TRUE"))
            ),),
            (ScenarioOutcome("completed", "Explicit test action model.", (done,), (ready,)),),
        )

        report = self.cycle.run(self.request(
            scenario_initial_state=initial,
            scenario_actions=(action,),
        ))

        self.assertEqual(len(report.possibilities), 1)
        self.assertIsNone(report.possibilities[0].probability)
        self.assertEqual(report.stages[1].status, CycleStageStatus.COMPLETED)
        self.assertIn("truncated=False", report.stages[1].summary)

    def test_deliberation_runs_without_implicitly_selecting_an_action(self) -> None:
        outcome = PossibleOutcome(
            "outcome-1",
            "The explanation is delivered",
            "A bounded hypothetical.",
            "Explicit scenario author input.",
            (Consequence(
                "consequence-1",
                "The user receives an explanation.",
                ImpactDirection.BENEFIT,
                "Explicit scenario author input.",
            ),),
        )
        case = DeliberationCase(
            "case-1",
            "How should the response be handled?",
            ("The answer basis is supplied.",),
            (),
            (ActionOption("explain", "Explain the answer.", (outcome,)),),
        )
        registry = MoralPrincipleRegistry(foundational_moral_proposals_v1())

        report = self.cycle.run(self.request(
            deliberation_case=case,
            principles=registry,
        ))

        self.assertIsNotNone(report.deliberation)
        self.assertIsNone(report.deliberation.selected_option_id)
        self.assertIsNone(report.ethical_decision)
        self.assertEqual(report.stages[3].status, CycleStageStatus.COMPLETED)
        self.assertEqual(report.stages[4].status, CycleStageStatus.SKIPPED)
        self.assertEqual(report.pre_output.disposition, OutputDisposition.READY)

    def test_real_world_decision_blocker_survives_into_output_review(self) -> None:
        outcome = PossibleOutcome(
            "outcome-1",
            "Potentially unresolved result",
            "A hypothetical.",
            "Caller supplied.",
            (Consequence(
                "consequence-1",
                "Impact has not been established.",
                ImpactDirection.UNKNOWN,
                "No impact assessment supplied.",
            ),),
        )
        case = DeliberationCase(
            "real-world-case",
            "Which action should be taken?",
            ("Two options exist.",),
            (),
            (ActionOption("wait", "Wait.", (outcome,)),),
        )
        actions = (
            UncertainAction(
                "wait",
                (DecisionOutcome("Potentially unresolved result", 1.0, 1.0),),
                "Explicit caller estimate.",
            ),
        )
        registry = MoralPrincipleRegistry(foundational_moral_proposals_v1())

        report = self.cycle.run(self.request(
            deliberation_case=case,
            principles=registry,
            uncertain_actions=actions,
            decision_context=DecisionContext.REAL_WORLD,
            ethical_assessment_complete=False,
        ))

        self.assertIsNotNone(report.ethical_decision)
        self.assertEqual(report.ethical_decision.status.value, "REVIEW_REQUIRED")
        self.assertIsNone(report.ethical_decision.selected_action)
        self.assertEqual(report.stages[4].status, CycleStageStatus.BLOCKED)
        self.assertEqual(report.pre_output.content.upstream_status, "NEEDS_REVIEW")
        self.assertEqual(report.pre_output.disposition, OutputDisposition.READY_WITH_CAVEATS)
        self.assertFalse(report.ethical_decision.knowledge_mutated)
        self.assertFalse(report.external_action_executed)

    def test_partial_decision_inputs_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "decision evaluation requires"):
            self.request(decision_context=DecisionContext.GAME)


if __name__ == "__main__":
    unittest.main()
