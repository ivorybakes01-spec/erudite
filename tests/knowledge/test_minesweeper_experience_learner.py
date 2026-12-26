import random
import unittest

from demos.minesweeper_web.learning import MinesweeperExperienceLearner


class MinesweeperExperienceLearnerTests(unittest.TestCase):
    def test_repeated_mine_hit_pattern_causes_a_flag_not_another_reveal(self):
        learner = MinesweeperExperienceLearner()
        state = {"board": "1??|???"}

        learner.record_transition(state, "reveal:0:1", "MINE_HIT")
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")

        action, decision = learner.choose_action(
            state,
            (
                "reveal:0:1", "flag:0:1",
                "reveal:0:2", "flag:0:2",
            ),
            random.Random(4),
        )

        self.assertEqual(action, "flag:0:1")
        self.assertEqual(decision["history_action"], "LEARNED_MINE_FLAG")
        self.assertEqual(decision["learned_support"], 2)
        self.assertIn("not a proof", decision["reason"])

    def test_flag_is_kept_while_its_mine_hit_pattern_still_matches(self):
        learner = MinesweeperExperienceLearner()
        state = {"board": "1??|???"}
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")

        flagged_state = {"board": "1F?|???"}
        action, decision = learner.choose_action(
            flagged_state,
            ("unflag:0:1", "reveal:0:2", "flag:0:2"),
            random.Random(4),
        )

        self.assertNotEqual(action, "unflag:0:1")
        self.assertNotEqual(decision.get("history_action"), "LEARNED_FLAG_REVIEW")

    def test_flag_review_still_runs_when_no_hidden_reveal_actions_remain(self):
        learner = MinesweeperExperienceLearner()
        state = {"board": "1??|???"}
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")

        changed_state = {"board": "1F1|?2?"}
        action, decision = learner.choose_action(
            changed_state,
            ("unflag:0:1",),
            random.Random(4),
        )

        self.assertEqual(action, "unflag:0:1")
        self.assertEqual(decision["history_action"], "LEARNED_FLAG_REVIEW")

    def test_flag_is_reconsidered_when_visible_context_changes(self):
        learner = MinesweeperExperienceLearner()
        state = {"board": "1??|???"}
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")

        changed_state = {"board": "1F1|?2?"}
        action, decision = learner.choose_action(
            changed_state,
            ("unflag:0:1", "reveal:1:0", "flag:1:0"),
            random.Random(4),
        )

        self.assertEqual(action, "unflag:0:1")
        self.assertEqual(decision["history_action"], "LEARNED_FLAG_REVIEW")


if __name__ == "__main__":
    unittest.main(verbosity=2)
