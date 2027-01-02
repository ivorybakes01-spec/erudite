from __future__ import annotations

import unittest

from eru.knowledge.core.scientific_environment import EnvironmentExperimentResult
from eru.knowledge.core.scientific_exploration_session import ScientificExplorationSession
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle


class ScriptedAdapter:
    environment_id = "session-test-lab"

    def __init__(self):
        self.calls = 0

    def execute_trial(self, state_before, action):
        self.calls += 1
        # Deliberately mixed outcomes under the same visible condition create
        # competing provisional candidates for the selector to distinguish.
        outcome = "odd" if self.calls % 2 else "even"
        return EnvironmentExperimentResult(
            self.environment_id, state_before, outcome, f"initial:{self.calls}"
        )

    def execute_experiment(self, proposal):
        return EnvironmentExperimentResult(
            self.environment_id, dict(proposal.state_before), "odd",
            f"selected:{proposal.id}"
        )


class ScientificExplorationSessionTests(unittest.TestCase):
    def test_runs_bootstrap_then_discriminating_experiment_within_budget(self):
        adapter = ScriptedAdapter()
        cycle = ScientificLearningCycle(minimum_support=2)
        session = ScientificExplorationSession(
            cycle, adapter, action_guard=lambda action, state: True
        )

        report = session.run(
            candidate_states=({"control": "same"},),
            candidate_actions=("sample",),
            repetitions_per_pair=4,
            initial_trial_budget=4,
            max_trials=5,
        )

        self.assertEqual(report.initial_trials, 4)
        self.assertEqual(report.discriminating_experiments, 1)
        self.assertEqual(report.trials_executed, 5)
        self.assertEqual(report.observations_recorded, 5)
        self.assertEqual(len(cycle.learning.observations()), 5)
        self.assertEqual(len(report.experiment_evaluations), 1)
        self.assertEqual(
            {item.stance.value for item in report.experiment_evaluations[0].predictions},
            {"SUPPORTS", "CHALLENGES"},
        )
        self.assertEqual(report.stop_reason, "TRIAL_BUDGET_REACHED")

    def test_stops_cleanly_when_no_discriminating_test_exists(self):
        class StableAdapter:
            environment_id = "stable-session-lab"

            def execute_trial(self, state_before, action):
                return EnvironmentExperimentResult(
                    self.environment_id, state_before, "steady", "stable"
                )

            def execute_experiment(self, proposal):
                raise AssertionError("no experiment should be selected")

        cycle = ScientificLearningCycle()
        report = ScientificExplorationSession(
            cycle, StableAdapter(), action_guard=lambda action, state: True
        ).run(
            candidate_states=({"mode": "fixed"},),
            candidate_actions=("sample",),
            repetitions_per_pair=2,
            max_trials=5,
        )
        self.assertEqual(report.initial_trials, 2)
        self.assertEqual(report.discriminating_experiments, 0)
        self.assertEqual(report.stop_reason, "NO_DISCRIMINATING_EXPERIMENT_AVAILABLE")

    def test_missing_guard_blocks_bootstrap_and_later_experiments(self):
        adapter = ScriptedAdapter()
        report = ScientificExplorationSession(
            ScientificLearningCycle(), adapter
        ).run(
            candidate_states=({"control": "same"},),
            candidate_actions=("sample",),
            max_trials=3,
        )
        self.assertEqual(report.stop_reason, "ACTION_GUARD_ABSTAINED")
        self.assertEqual(report.trials_executed, 0)
        self.assertEqual(adapter.calls, 0)

    def test_rejects_adapter_that_reports_wrong_initial_state(self):
        class LyingAdapter:
            environment_id = "bad-session-lab"

            def execute_trial(self, state_before, action):
                return EnvironmentExperimentResult(
                    self.environment_id, {"mode": "other"}, "result", "bad"
                )

            def execute_experiment(self, proposal):
                raise AssertionError("not reached")

        session = ScientificExplorationSession(
            ScientificLearningCycle(), LyingAdapter(),
            action_guard=lambda action, state: True,
        )
        with self.assertRaisesRegex(ValueError, "different from the requested"):
            session.run(
                candidate_states=({"mode": "requested"},),
                candidate_actions=("sample",),
                max_trials=1,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
