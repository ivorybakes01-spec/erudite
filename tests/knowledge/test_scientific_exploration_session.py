from __future__ import annotations

import unittest

from eru.knowledge.core.scientific_environment import EnvironmentExperimentResult
from eru.knowledge.core.scientific_exploration_session import ScientificExplorationSession
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle


ALLOW = lambda action, state: True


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
        self.calls += 1
        return EnvironmentExperimentResult(
            self.environment_id, dict(proposal.state_before), "odd",
            f"selected:{proposal.id}"
        )


class ScientificExplorationSessionTests(unittest.TestCase):
    def test_runs_bootstrap_then_discriminating_experiment_within_budget(self):
        adapter = ScriptedAdapter()
        cycle = ScientificLearningCycle(minimum_support=2)
        session = ScientificExplorationSession(cycle, adapter, action_guard=ALLOW)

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
            cycle, StableAdapter(), action_guard=ALLOW
        ).run(
            candidate_states=({"mode": "fixed"},),
            candidate_actions=("sample",),
            repetitions_per_pair=2,
            max_trials=5,
        )
        self.assertEqual(report.initial_trials, 2)
        self.assertEqual(report.discriminating_experiments, 0)
        self.assertEqual(report.stop_reason, "NO_DISCRIMINATING_EXPERIMENT_AVAILABLE")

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
            ScientificLearningCycle(), LyingAdapter(), action_guard=ALLOW
        )
        with self.assertRaisesRegex(ValueError, "different from the requested"):
            session.run(
                candidate_states=({"mode": "requested"},),
                candidate_actions=("sample",),
                max_trials=1,
            )

    def test_refused_bootstrap_action_never_reaches_adapter(self):
        adapter = ScriptedAdapter()
        session = ScientificExplorationSession(
            ScientificLearningCycle(),
            adapter,
            action_guard=lambda action, state: False,
        )
        with self.assertRaisesRegex(PermissionError, "refused the bootstrap"):
            session.run(
                candidate_states=({"control": "same"},),
                candidate_actions=("sample",),
                max_trials=1,
            )
        self.assertEqual(adapter.calls, 0)

    def test_guard_must_return_a_boolean_before_bootstrap_execution(self):
        adapter = ScriptedAdapter()
        session = ScientificExplorationSession(
            ScientificLearningCycle(),
            adapter,
            action_guard=lambda action, state: "yes",
        )
        with self.assertRaisesRegex(TypeError, "must return a boolean"):
            session.run(
                candidate_states=({"control": "same"},),
                candidate_actions=("sample",),
                max_trials=1,
            )
        self.assertEqual(adapter.calls, 0)

    def test_guard_is_rechecked_before_each_selected_experiment(self):
        adapter = ScriptedAdapter()
        calls = 0

        def guard(action, state):
            nonlocal calls
            calls += 1
            # Four bootstrap actions are allowed; the selected experiment is not.
            return calls <= 4

        session = ScientificExplorationSession(
            ScientificLearningCycle(minimum_support=2),
            adapter,
            action_guard=guard,
        )
        with self.assertRaisesRegex(PermissionError, "refused the experiment"):
            session.run(
                candidate_states=({"control": "same"},),
                candidate_actions=("sample",),
                repetitions_per_pair=4,
                initial_trial_budget=4,
                max_trials=5,
            )
        self.assertEqual(adapter.calls, 4)
        self.assertEqual(calls, 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
