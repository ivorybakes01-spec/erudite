from __future__ import annotations

import unittest

from eru.knowledge.core.scientific_environment import (
    EnvironmentExperimentResult,
    ScientificExperimentRunner,
)
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle


class RecordingAdapter:
    environment_id = "guarded-lab"

    def __init__(self):
        self.calls = 0

    def execute_experiment(self, proposal):
        self.calls += 1
        return EnvironmentExperimentResult(
            self.environment_id, dict(proposal.state_before), "on", "test-adapter"
        )


class ScientificExperimentAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.cycle = ScientificLearningCycle()
        hypothesis = self.cycle.learning.propose_hypothesis(
            "guarded-lab", "pressing the control changes the state"
        )
        self.proposal = self.cycle.learning.propose_experiment(
            "guarded-lab", {"switch": "off"}, "press", "authorization test",
            {hypothesis.id: "on"},
        )
        self.adapter = RecordingAdapter()

    def test_missing_guard_fails_closed(self):
        runner = ScientificExperimentRunner(self.cycle, self.adapter)
        with self.assertRaisesRegex(PermissionError, "requires an action guard"):
            runner.execute(self.proposal)
        self.assertEqual(self.adapter.calls, 0)

    def test_refused_guard_prevents_execution(self):
        runner = ScientificExperimentRunner(
            self.cycle, self.adapter,
            action_guard=lambda action, state: False,
        )
        with self.assertRaisesRegex(PermissionError, "refused"):
            runner.execute(self.proposal)
        self.assertEqual(self.adapter.calls, 0)

    def test_authorized_guard_receives_exact_action_and_state(self):
        received = []
        runner = ScientificExperimentRunner(
            self.cycle, self.adapter,
            action_guard=lambda action, state: received.append(
                (action, dict(state))
            ) or True,
        )
        result = runner.execute(self.proposal)
        self.assertEqual(received, [("press", {"switch": "off"})])
        self.assertEqual(self.adapter.calls, 1)
        self.assertEqual(result.observation.outcome, "on")

    def test_guard_provider_exception_propagates_without_execution(self):
        def unavailable(action, state):
            raise RuntimeError("authorization provider unavailable")

        runner = ScientificExperimentRunner(
            self.cycle, self.adapter, action_guard=unavailable
        )
        with self.assertRaisesRegex(RuntimeError, "provider unavailable"):
            runner.execute(self.proposal)
        self.assertEqual(self.adapter.calls, 0)

    def test_non_boolean_guard_result_is_rejected_before_execution(self):
        runner = ScientificExperimentRunner(
            self.cycle, self.adapter,
            action_guard=lambda action, state: "yes",
        )
        with self.assertRaisesRegex(TypeError, "must return a boolean"):
            runner.execute(self.proposal)
        self.assertEqual(self.adapter.calls, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
