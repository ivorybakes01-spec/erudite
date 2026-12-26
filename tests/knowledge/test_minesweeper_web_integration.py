import unittest

from demos.minesweeper_web.server import (
    GameSession,
    MinesweeperLabActionPolicy,
)
from eru.knowledge.core.interactive_scientific_exploration import (
    InteractiveScientificExplorationSession,
)
from eru.knowledge.core.minesweeper_environment import MinesweeperEnvironmentAdapter


class MinesweeperWebIntegrationTests(unittest.TestCase):
    @staticmethod
    def make_session(rows, mines, *, decision_mode="deductions", max_risk=1.0):
        game = GameSession(
            width=len(rows[0]),
            height=len(rows),
            mine_count=len(mines),
            seed=7,
            decision_mode=decision_mode,
            max_risk=max_risk,
            visible=[list(row) for row in rows],
            status="playing",
        )
        game.adapter = MinesweeperEnvironmentAdapter(
            game.view(), set(mines), first_reveal_safe=False
        )
        game.action_policy = MinesweeperLabActionPolicy(
            decision_mode=game.decision_mode,
            max_risk=game.max_risk,
            tie_breaker=game.tie_breaker,
            reasoner=game.reasoner,
            risk_estimator=game.risk_estimator,
            lookahead_analyzer=game.lookahead_analyzer,
            guess_rng=game.guess_rng,
        )
        game.interactive_session = InteractiveScientificExplorationSession(
            game.learning_cycle,
            game.adapter,
            action_policy=game.action_policy,
            use_discriminating_experiments=False,
        )
        return game

    def test_created_web_game_uses_adapter_for_empty_opening(self):
        game = GameSession.create(5, 5, 1, seed=19)

        self.assertIsNotNone(game.adapter)
        self.assertIn(game.adapter.observe()["status"], {"PLAYING", "WON"})
        self.assertEqual(game.adapter.observe()["board"].split("|")[2][2], "0")
        self.assertNotIn("mines", game.adapter.observe())

    def test_web_step_runs_through_generic_session_and_records_observation(self):
        game = self.make_session(
            ("1?1", "111", "00?"),
            {(0, 1)},
        )

        self.assertNotIn("mines", game.adapter.observe())
        self.assertFalse(hasattr(game.action_policy, "game"))

        state = game.step()

        self.assertEqual(state["status"], "won")
        self.assertEqual(state["visible"], ("1?1", "111", "000"))
        self.assertEqual(len(game.learning_cycle.learning.observations()), 1)
        self.assertEqual(game.history[0]["action"], "REVEAL")
        self.assertEqual(game.history[0]["outcome"], "REVEALED:0")

    def test_risk_mode_executes_uncertain_choice_through_generic_session(self):
        game = self.make_session(
            ("1??", "???"),
            {(0, 1)},
            decision_mode="risk",
        )

        state = game.step()

        self.assertEqual(len(game.learning_cycle.learning.observations()), 1)
        self.assertIn(game.history[-1]["action"], {"GUESS_HIT", "GUESS_REVEAL"})
        self.assertIn(state["status"], {"playing", "lost", "won"})

    def test_risk_mode_abstains_when_all_estimates_exceed_limit(self):
        game = self.make_session(
            ("1??", "???"),
            {(0, 1)},
            decision_mode="risk",
            max_risk=0.25,
        )

        state = game.step()

        self.assertEqual(state["status"], "stalled")
        self.assertEqual(len(game.learning_cycle.learning.observations()), 0)
        self.assertEqual(game.history[-1]["action"], "ABSTAIN")

    def test_deductions_only_web_mode_abstains_without_recording_a_move(self):
        game = self.make_session(("1??", "???"), {(0, 1)})

        state = game.step()

        self.assertEqual(state["status"], "stalled")
        self.assertEqual(len(game.learning_cycle.learning.observations()), 0)
        self.assertEqual(game.history[-1]["action"], "ABSTAIN")


if __name__ == "__main__":
    unittest.main(verbosity=2)
