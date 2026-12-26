"""Tests for the experience-driven Minesweeper learning policy."""
import json
import random
import unittest

from demos.minesweeper_web.learning import MinesweeperExperienceLearner
from demos.minesweeper_web.server import GameSession, MinesweeperLabActionPolicy
from eru.knowledge.core.minesweeper_lookahead import MinesweeperLookahead
from eru.knowledge.core.minesweeper_uncertainty import MinesweeperRiskEstimator


class ForbiddenReasoner:
    def analyze(self, board):
        raise AssertionError("learning mode must not call the supplied Minesweeper solver")


class MinesweeperLearningModeTests(unittest.TestCase):
    def setUp(self):
        self.learner = MinesweeperExperienceLearner()
        self.state = {
            "board": "???|?1?|???",
            "height": "3",
            "width": "3",
            "status": "PLAYING",
        }
        self.action = "reveal:0:0"

    def test_completed_game_counters_count_wins_and_losses_but_not_abstentions(self):
        self.learner.record_game_started()
        self.learner.record_game_started()
        self.learner.record_game_started()
        self.learner.record_game_result("won")
        self.learner.record_game_result("lost")
        self.learner.record_game_result("stalled")
        self.learner.record_game_result("error")

        summary = self.learner.public_summary()

        self.assertEqual(summary["games_played"], 3)
        self.assertEqual(summary["games_won"], 1)
        self.assertEqual(summary["games_lost"], 1)

    def test_features_preserve_directional_neighborhood_and_visible_board_context(self):
        features = self.learner.features_for_target(self.state, self.action)

        self.assertEqual(features["neighbor_N"], "EDGE")
        self.assertEqual(features["neighbor_NE"], "EDGE")
        self.assertEqual(features["neighbor_E"], "HIDDEN")
        self.assertEqual(features["neighbor_SE"], "CLUE_1")
        clue_context = json.loads(features["nearby_clue_context"])
        self.assertEqual(clue_context["SE"]["value"], "1")
        self.assertEqual(clue_context["SE"]["hidden"], "8")
        self.assertEqual(features["board_height"], "3")
        self.assertEqual(features["board_width"], "3")
        self.assertEqual(features["target_position"], "corner")
        self.assertEqual(features["board_revealed_count"], "1")
        self.assertNotIn("mine_count", features)

    def test_teacher_guidance_is_recorded_as_investigation_not_truth(self):
        guidance = self.learner.submit_guidance(
            "QUESTION", "Are diagonal neighbors informative?",
            "directional_neighborhood",
        )

        self.assertEqual(guidance["review"], "INVESTIGATING")
        self.assertEqual(guidance["scope"], "directional_neighborhood")
        self.assertEqual(len(self.learner.guidance_summary()), 1)
        self.assertIn("does not select an action", guidance["review_rationale"].lower())
        self.assertNotIn("truth", guidance)

    def test_teacher_scope_changes_visible_investigation_priority(self):
        features = self.learner.features_for_target(self.state, self.action)
        before = self.learner._guidance_focus_score(features)
        self.learner.submit_guidance(
            "REDIRECT", "Inspect directional relationships.",
            "directional_neighborhood",
        )
        after = self.learner._guidance_focus_score(features)

        self.assertGreater(after, before)
        self.assertTrue(self.learner._condition_matches_focus(
            (("neighbor_SE", "CLUE_1"),)
        ))
        self.assertFalse(self.learner._condition_matches_focus(
            (("board_width", "3"),)
        ))

    def test_teacher_guidance_rejects_unknown_investigation_scope(self):
        with self.assertRaises(ValueError):
            self.learner.submit_guidance(
                "TEACH", "Try this rule.", "hidden_mine_map"
            )

    def test_learning_policy_explores_without_calling_domain_solver(self):
        policy = MinesweeperLabActionPolicy(
            decision_mode="learn",
            max_risk=1.0,
            tie_breaker="stable_id",
            reasoner=ForbiddenReasoner(),
            risk_estimator=MinesweeperRiskEstimator(),
            lookahead_analyzer=MinesweeperLookahead(),
            guess_rng=random.Random(7),
            learning_memory=self.learner,
        )

        action = policy(self.state, ("reveal:0:0", "flag:0:0", "reveal:0:1"))

        self.assertIn(action, {"reveal:0:0", "reveal:0:1"})
        self.assertTrue(action.startswith("reveal:"))
        self.assertEqual(policy.last_decision["history_action"], "LEARNING_EXPLORATION")

    def test_web_game_learn_mode_skips_solver_and_exposes_learning_summary(self):
        game = GameSession.create(16, 16, 40, seed=123, decision_mode="learn")
        game.action_policy.learning_memory = self.learner
        game.action_policy.reasoner = ForbiddenReasoner()

        state = game.step()

        self.assertIsNone(state["analysis"])
        self.assertEqual(state["decision_mode"], "learn")
        self.assertEqual(state["learning"]["observations"], 1)
        self.assertIn(
            state["history"][-1]["action"],
            {"LEARNING_EXPLORATION_REVEAL", "LEARNING_EXPLORATION_HIT",
             "LEARNED_PREDICTION_REVEAL", "LEARNED_PREDICTION_HIT"},
        )

    def test_repeated_visible_experience_generates_and_uses_a_provisional_pattern(self):
        self.learner.record_transition(self.state, self.action, "REVEALED:1")
        self.learner.record_transition(self.state, self.action, "REVEALED:2")

        action, decision = self.learner.choose_action(
            self.state, (self.action, "flag:0:0"), random.Random(1)
        )

        self.assertEqual(action, self.action)
        self.assertEqual(decision["history_action"], "LEARNED_PREDICTION")
        self.assertEqual(decision["learned_support"], 2)
        self.assertIn("not a proof", decision["reason"])
        summary = self.learner.public_summary()
        self.assertEqual(summary["observations"], 2)
        self.assertTrue(summary["hypotheses"])

    def test_repeated_mine_hit_pattern_is_avoided_without_flagging(self):
        state = {"board": "?????|?????|??1??|?????|?????"}
        risky = "reveal:1:1"
        self.learner.record_transition(state, risky, "MINE_HIT")
        self.learner.record_transition(state, risky, "MINE_HIT")

        action, decision = self.learner.choose_action(
            state, (risky, "reveal:0:0"), random.Random(1)
        )

        self.assertEqual(action, "reveal:0:0")
        self.assertEqual(decision["history_action"], "LEARNING_EXPLORATION")
        self.assertNotEqual(action.split(":")[0], "flag")

    def test_abstains_when_every_available_cell_matches_a_mine_pattern(self):
        self.learner.record_transition(self.state, self.action, "MINE_HIT")
        self.learner.record_transition(self.state, self.action, "MINE_HIT")

        action, decision = self.learner.choose_action(
            self.state, (self.action,), random.Random(1)
        )

        self.assertIsNone(action)
        self.assertIn("abstained", decision["reason"])

    def test_conflicting_experience_prevents_learned_safe_recommendation(self):
        for outcome in ("REVEALED:1", "REVEALED:2", "MINE_HIT", "MINE_HIT"):
            self.learner.record_transition(self.state, self.action, outcome)

        action, decision = self.learner.choose_action(
            self.state, (self.action, "flag:0:0"), random.Random(1)
        )

        self.assertEqual(action, self.action)
        self.assertEqual(decision["history_action"], "LEARNING_EXPLORATION")
        self.assertNotIn("learned_support", decision)


if __name__ == "__main__":
    unittest.main(verbosity=2)
