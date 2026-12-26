from __future__ import annotations

import unittest

from eru.knowledge.core.scientific_learning import ScientificLearningSystem
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle


class ScientificLearningCycleTests(unittest.TestCase):
    def test_full_observe_discover_select_execute_review_cycle(self):
        cycle = ScientificLearningCycle()
        trials = ("warm", "warm", "cold", "cold")
        final_report = None

        # A mock environment exposes only its visible state and returned
        # outcomes. The cycle is never given the hidden mechanism.
        for index, outcome in enumerate(trials):
            final_report = cycle.process_observation(
                environment_id="unfamiliar-lab",
                state_before={"dial": "high"},
                action="activate",
                outcome=outcome,
                source=f"mock-environment-trial-{index}",
                candidate_states=({"dial": "high"},),
                candidate_actions=("activate",),
            )

        self.assertIsNotNone(final_report)
        self.assertEqual(len(cycle.learning.observations()), 4)
        self.assertEqual(final_report.hypothesis_discovery.generated_count, 2)
        self.assertEqual(final_report.experiment_selection.selected_count, 1)

        proposal = final_report.experiment_selection.selected[0].proposal

        # The adapter executes the selected action and returns an outcome.
        # This fake environment returns "warm"; no hidden state is exposed.
        evaluation = cycle.record_experiment_result(
            proposal.id,
            "warm",
            source="mock-environment-follow-up",
            state_before={"dial": "high"},
        )
        stances = {item.expected_outcome: item.stance.value
                   for item in evaluation.predictions}
        self.assertEqual(stances, {"cold": "CHALLENGES", "warm": "SUPPORTS"})
        self.assertTrue(evaluation.proposal.is_evaluated)
        self.assertEqual(len(cycle.learning.observations()), 5)

        print(
            "\nSCIENTIFIC LEARNING CYCLE REPORT SLC01\n"
            "GIVEN: Four visible trials in an unfamiliar environment: "
            "warm, warm, cold, cold.\n"
            "EXPECTED: Retain both explanations, select a discriminating "
            "experiment, and compare the returned result with both predictions.\n"
            "ACTUAL: 2 candidate explanations; 1 experiment selected; "
            "follow-up result supports warm and challenges cold.\n"
            "BOUNDARY: The mock environment supplied the action result; "
            "the learning cycle did not inspect hidden state or execute it.\n"
            "RESULT: PASS"
        )

    def test_unpredicted_observations_are_preserved_in_snapshot(self):
        learning = ScientificLearningSystem()
        first = learning.record_observation(
            "lab", {"switch": "off"}, "press", "light_on", source="sensor"
        )
        restored = ScientificLearningSystem.from_dict(learning.to_dict())
        self.assertEqual(restored.observations(), (first,))
        self.assertEqual(restored.proposals(), ())

    def test_process_observation_is_environment_and_action_scoped(self):
        cycle = ScientificLearningCycle()
        report = cycle.process_observation(
            environment_id="lab-a",
            state_before={"door": "closed"},
            action="push",
            outcome="open",
            source="trial",
            candidate_states=({"door": "closed"},),
            candidate_actions=("push",),
        )
        self.assertEqual(report.observation.environment_id, "lab-a")
        self.assertEqual(report.hypothesis_discovery.action, "push")
        self.assertEqual(report.hypothesis_discovery.observations_considered, 1)
        self.assertEqual(report.experiment_selection.environment_id, "lab-a")

    def test_invalid_observation_is_rejected(self):
        cycle = ScientificLearningCycle()
        with self.assertRaises(ValueError):
            cycle.process_observation(
                environment_id="lab",
                state_before={"door": ""},
                action="push",
                outcome="open",
                source="trial",
                candidate_states=({"door": "closed"},),
                candidate_actions=("push",),
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
