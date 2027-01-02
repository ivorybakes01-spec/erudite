import unittest

from eru.knowledge.core.interactive_scientific_exploration import (
    InteractiveScientificExplorationSession,
)
from eru.knowledge.core.minesweeper_environment import (
    MinesweeperEnvironmentAdapter,
    MinesweeperReasoningPolicy,
)
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle


class MinesweeperEnvironmentTests(unittest.TestCase):
    def test_adapter_exposes_only_visible_board_and_action_result(self):
        adapter = MinesweeperEnvironmentAdapter(
            ("0?",),
            mines=frozenset(),
        )
        observation = dict(adapter.observe())
        self.assertEqual(observation["board"], "0?")
        self.assertNotIn("mines", observation)
        self.assertNotIn("hidden_layout", observation)

        result = adapter.execute_action("reveal:0:1")
        self.assertEqual(result.outcome, "REVEALED:0")
        self.assertEqual(dict(result.state_before), observation)
        self.assertNotIn("mines", result.state_before)
        self.assertEqual(dict(adapter.observe())["board"], "00")
        self.assertTrue(adapter.is_terminal)

    def test_flag_result_does_not_reveal_whether_the_flag_is_correct(self):
        adapter = MinesweeperEnvironmentAdapter(
            ("1??",),
            mines=frozenset({(0, 1)}),
        )
        result = adapter.execute_action("flag:0:1")
        self.assertEqual(result.outcome, "FLAGGED")
        self.assertEqual(dict(adapter.observe())["board"], "1F?")
        self.assertNotIn("mine", result.outcome.lower())

    def test_flag_can_be_reversed_without_revealing_hidden_layout(self):
        adapter = MinesweeperEnvironmentAdapter(
            ("1??",),
            mines=frozenset({(0, 1)}),
        )
        adapter.execute_action("flag:0:1")
        self.assertIn("unflag:0:1", adapter.available_actions())

        result = adapter.execute_action("unflag:0:1")

        self.assertEqual(result.outcome, "UNFLAGGED")
        self.assertEqual(dict(adapter.observe())["board"], "1??")
        self.assertNotIn("mines", result.state_before)

    def test_generic_interactive_session_runs_minesweeper_policy(self):
        adapter = MinesweeperEnvironmentAdapter(
            ("000", "0?0", "000"),
            mines=frozenset(),
        )
        cycle = ScientificLearningCycle()
        report = InteractiveScientificExplorationSession(
            cycle,
            adapter,
            action_policy=MinesweeperReasoningPolicy(),
            use_discriminating_experiments=False,
            action_guard=lambda action, state: (
                dict(adapter.observe()) == dict(state)
                and action in adapter.available_actions()
            ),
        ).run(max_actions=5)

        self.assertEqual(report.actions_executed, 1)
        self.assertEqual(report.bootstrap_actions, 1)
        self.assertEqual(report.discriminating_experiments, 0)
        self.assertEqual(report.stop_reason, "ENVIRONMENT_TERMINAL")
        self.assertEqual(dict(report.final_observation)["board"], "000|000|000")
        self.assertEqual(len(cycle.learning.observations()), 1)

    def test_full_session_uses_safe_opening_then_deduces_last_mine(self):
        adapter = MinesweeperEnvironmentAdapter(
            ("???", "???", "???"),
            mines=frozenset({(0, 2)}),
        )
        cycle = ScientificLearningCycle()
        report = InteractiveScientificExplorationSession(
            cycle,
            adapter,
            action_policy=MinesweeperReasoningPolicy(),
            use_discriminating_experiments=False,
            action_guard=lambda action, state: (
                dict(adapter.observe()) == dict(state)
                and action in adapter.available_actions()
            ),
        ).run(max_actions=5)

        # The opening zero flood-reveals every safe cell. Standard Minesweeper
        # considers the game won at that point; flagging the final mine is not
        # required and the terminal adapter correctly stops the episode.
        self.assertEqual(report.actions_executed, 1)
        self.assertEqual(report.stop_reason, "ENVIRONMENT_TERMINAL")
        self.assertEqual(dict(report.final_observation)["status"], "WON")
        self.assertEqual(dict(report.final_observation)["board"], "01?|011|000")
        self.assertEqual(len(cycle.learning.observations()), 1)

    def test_safe_opening_relocates_a_mine_if_first_cell_would_hit_it(self):
        adapter = MinesweeperEnvironmentAdapter(
            ("??", "??"),
            mines=frozenset({(0, 0)}),
        )
        result = adapter.execute_action("reveal:0:0")
        self.assertEqual(result.outcome, "REVEALED:1")
        self.assertNotEqual(dict(adapter.observe())["status"], "LOST")
        self.assertNotIn("mines", adapter.observe())

    def test_domain_policy_can_abstain_when_no_move_is_forced(self):
        adapter = MinesweeperEnvironmentAdapter(
            ("1?", "??"),
            mines=frozenset({(0, 1)}),
        )
        cycle = ScientificLearningCycle()
        report = InteractiveScientificExplorationSession(
            cycle,
            adapter,
            action_policy=MinesweeperReasoningPolicy(),
            use_discriminating_experiments=False,
            action_guard=lambda action, state: (
                dict(adapter.observe()) == dict(state)
                and action in adapter.available_actions()
            ),
        ).run(max_actions=5)

        self.assertEqual(report.actions_executed, 0)
        self.assertEqual(report.observations_recorded, 0)
        self.assertEqual(report.stop_reason, "ACTION_POLICY_ABSTAINED")
        self.assertEqual(len(cycle.learning.observations()), 0)

    def test_adapter_rejects_revealed_and_out_of_range_cells(self):
        with self.assertRaises(ValueError):
            MinesweeperEnvironmentAdapter(("0",), mines=frozenset({(0, 0)}))
        with self.assertRaises(ValueError):
            MinesweeperEnvironmentAdapter(("0",), mines=frozenset({(2, 2)}))
        adapter = MinesweeperEnvironmentAdapter(("0?",), mines=frozenset())
        with self.assertRaises(ValueError):
            adapter.execute_action("reveal:0:0")


if __name__ == "__main__":
    unittest.main(verbosity=2)
