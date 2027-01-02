import unittest

from eru.knowledge.core.grid_world_benchmark import (
    GridWorldAdapter,
    GridWorldBenchmark,
)
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle


class GridWorldBenchmarkTests(unittest.TestCase):
    def test_observation_does_not_expose_coordinates_or_global_layout(self):
        adapter = GridWorldAdapter(("..G", ".#.", "..."))
        observation = adapter.observe()
        self.assertEqual(observation["east_neighbor"], "OPEN")
        self.assertNotIn("row", observation)
        self.assertNotIn("column", observation)
        self.assertNotIn("layout", observation)
        self.assertNotIn("goal_coordinates", observation)

    def test_wall_attempt_is_observable_and_does_not_move(self):
        adapter = GridWorldAdapter((".G",))
        before = adapter.observe()
        result = adapter.execute_action("north")
        self.assertEqual(result.outcome, "BLOCKED")
        self.assertEqual(dict(result.state_before), before)
        self.assertEqual(adapter.observe(), before)

    def test_goal_ends_episode(self):
        adapter = GridWorldAdapter((".G",))
        result = adapter.execute_action("east")
        self.assertEqual(result.outcome, "REACHED_GOAL")
        self.assertTrue(adapter.is_terminal)
        self.assertEqual(adapter.available_actions(), ())

    def test_rejects_invalid_layouts_and_start(self):
        with self.assertRaises(ValueError):
            GridWorldAdapter(())
        with self.assertRaises(ValueError):
            GridWorldAdapter(("..",))
        with self.assertRaises(ValueError):
            GridWorldAdapter((".G",), start=(0, 2))

    def test_training_and_held_out_evaluation_are_separate(self):
        benchmark = GridWorldBenchmark(cycle=ScientificLearningCycle())
        training = benchmark.train(
            (("..G", ".#.", "..."), ("...", "#..", "..G")),
            max_actions_per_layout=30,
        )
        before_count = len(training.cycle.learning.observations())
        held_out = GridWorldAdapter(("...", ".#G", "..."))
        report = benchmark.evaluate(held_out, training.models, max_actions=12)

        self.assertGreater(before_count, 0)
        self.assertGreater(len(report.cases), 0)
        self.assertEqual(
            len(training.cycle.learning.observations()), before_count,
            "held-out evaluation must not add observations to the training ledger",
        )
        self.assertEqual(
            report.correct + report.incorrect + report.unknown + report.ambiguous,
            len(report.cases),
        )
        self.assertGreaterEqual(report.coverage, 0.0)
        self.assertLessEqual(report.coverage, 1.0)

    def test_unmatched_conditions_are_reported_as_unknown(self):
        benchmark = GridWorldBenchmark()
        adapter = GridWorldAdapter((".G",))
        report = benchmark.evaluate(adapter, (), max_actions=1)
        self.assertEqual(report.unknown, 1)
        self.assertEqual(report.cases[0].predicted_outcome, "UNKNOWN")

    def test_held_out_evaluation_refuses_state_change_before_execution(self):
        class ChangingAdapter(GridWorldAdapter):
            def __init__(self):
                super().__init__((".G",))
                self.legal_action_calls = 0
                self.execution_calls = 0

            def available_actions(self):
                self.legal_action_calls += 1
                if self.legal_action_calls == 2:
                    # Simulate an external transition after selection but
                    # before the evaluation guard's final check.
                    self._position = (0, 1)
                return super().available_actions()

            def execute_action(self, action):
                self.execution_calls += 1
                return super().execute_action(action)

        adapter = ChangingAdapter()
        with self.assertRaisesRegex(
            PermissionError, "no longer current and legal"
        ):
            GridWorldBenchmark().evaluate(adapter, (), max_actions=1)
        self.assertEqual(adapter.execution_calls, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
