"""Tests for the local Minesweeper spectator game adapter.

Run:
    python -m unittest tests.runtime.test_minesweeper_web -v
"""
import unittest

from demos.minesweeper_web.server import GameSession, MinesweeperLabActionPolicy
from eru.knowledge.core.interactive_scientific_exploration import InteractiveScientificExplorationSession
from eru.knowledge.core.minesweeper_environment import MinesweeperEnvironmentAdapter
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle
from eru.knowledge.core.minesweeper_reasoner import (
    MinesweeperAnalysis,
    MinesweeperConstraint,
)


class FixedConstraintReasoner:
    def __init__(self, constraints):
        self.constraints = constraints

    def analyze(self, board):
        return MinesweeperAnalysis((), (), (), self.constraints)


class MinesweeperWebSessionTests(unittest.TestCase):
    @staticmethod
    def configure_board(game, rows, mines, reasoner=None):
        """Replace a fixture board through the adapter, not detached UI state."""
        game.visible = [list(row) for row in rows]
        game.adapter = MinesweeperEnvironmentAdapter(
            tuple(rows), set(mines), first_reveal_safe=False
        )
        game.learning_cycle = ScientificLearningCycle()
        game.reasoner = reasoner or game.reasoner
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
            game.learning_cycle, game.adapter, action_policy=game.action_policy,
            use_discriminating_experiments=False,
            action_guard=lambda action, state: (
                dict(game.adapter.observe()) == dict(state)
                and action in game.adapter.available_actions()
            ),
        )
        game.status = "playing"
        game.moves = 0
        game.history = []

    def test_custom_settings_create_requested_board(self):
        game = GameSession.create(12, 9, 15, seed=42)
        state = game.public_state()
        self.assertEqual((state["width"], state["height"], state["mine_count"]), (12, 9, 15))
        self.assertEqual(len(state["visible"]), 9)
        self.assertTrue(all(len(row) == 12 for row in state["visible"]))

    def test_opening_is_empty_and_expands_without_exposing_mines(self):
        game = GameSession.create(16, 16, 40, seed=123)
        state = game.public_state()
        self.assertNotIn("mines", state)
        self.assertNotIn("seed", state)
        self.assertNotIn("mines", state["history"][0])
        start = tuple(state["history"][0]["cell"])
        self.assertEqual(state["visible"][start[0]][start[1]], "0")
        self.assertNotEqual(game.visible[start[0]][start[1]], "?")

    def test_seed_reproduces_same_hidden_layout_and_visible_start(self):
        first = GameSession.create(16, 16, 40, seed=9876)
        second = GameSession.create(16, 16, 40, seed=9876)
        self.assertEqual(first.adapter._mines, second.adapter._mines)
        self.assertEqual(first.view(), second.view())

    def test_invalid_board_settings_are_rejected(self):
        with self.assertRaises(ValueError):
            GameSession.create(4, 16, 10, seed=1)
        with self.assertRaises(ValueError):
            GameSession.create(10, 10, 92, seed=1)

    def test_step_never_reveals_a_mine(self):
        game = GameSession.create(16, 16, 25, seed=11)
        for _ in range(100):
            if game.status != "playing":
                break
            before = game.view()
            state = game.step()
            for row_index, row in enumerate(state["visible"]):
                for col_index, value in enumerate(row):
                    if value not in ("?", "F"):
                        self.assertNotIn((row_index, col_index), game.adapter._mines)
            if state["status"] == "stalled":
                self.assertEqual(state["history"][-1]["action"], "ABSTAIN")
                self.assertEqual(before, tuple(state["visible"]))
                break

    def test_abstention_is_a_terminal_non_guessing_state(self):
        game = GameSession.create(5, 5, 1, seed=3)
        # Give Eru a visible corner clue with one mine among three hidden
        # neighbors. This is deliberately underdetermined.
        rows = ("1????", "?????", "?????", "?????", "?????")
        self.configure_board(game, rows, {(0, 1)})
        state = game.step()
        self.assertEqual(state["status"], "stalled")
        self.assertEqual(state["history"][-1]["action"], "ABSTAIN")
        self.assertIn("rather than guessing", state["history"][-1]["reason"])
        self.assertEqual(game.moves, 0)

    def test_risk_mode_takes_the_unique_lowest_risk_guess(self):
        constraints = (
            MinesweeperConstraint(
                frozenset({(0, 0), (0, 1)}), 1, ((4, 0),)
            ),
            MinesweeperConstraint(
                frozenset({(0, 0), (1, 0), (1, 1)}), 2, ((4, 1),)
            ),
        )
        game = GameSession.create(
            5, 5, 2, seed=19, decision_mode="risk", max_risk=1.0
        )
        rows = ("?????", "?????", "?????", "?????", "?????")
        self.configure_board(game, rows, {(0, 0), (1, 1)}, FixedConstraintReasoner(constraints))

        state = game.step()

        self.assertEqual(state["history"][-1]["action"], "GUESS_REVEAL")
        self.assertEqual(state["history"][-1]["cell"], [0, 1])
        self.assertAlmostEqual(
            state["history"][-1]["estimated_mine_probability"], 1 / 3
        )
        self.assertNotIn("mines", state)
        self.assertEqual(state["status"], "playing")
        print("\nMW08 — Eru takes an explicitly uncertain move", flush=True)
        print("GIVEN: two visible constraints with six satisfying assignments.", flush=True)
        print("EXPECTED: choose (0, 1), estimated mine risk 1/3.", flush=True)
        print("ACTUAL: " + state["history"][-1]["action"] + " " + str(state["history"][-1]["cell"]), flush=True)
        print("HIDDEN LAYOUT: not included in the public state.", flush=True)

    def test_bad_uncertain_choice_is_reported_as_a_loss_not_a_deduction(self):
        constraints = (
            MinesweeperConstraint(
                frozenset({(0, 0), (0, 1)}), 1, ((4, 0),)
            ),
            MinesweeperConstraint(
                frozenset({(0, 0), (1, 0), (1, 1)}), 2, ((4, 1),)
            ),
        )
        game = GameSession.create(
            5, 5, 3, seed=19, decision_mode="risk", max_risk=1.0
        )
        rows = ("?????", "?????", "?????", "?????", "?????")
        # This is a satisfying assignment in which the selected low-risk
        # square is actually mined.
        self.configure_board(
            game, rows, {(0, 1), (1, 0), (1, 1)},
            FixedConstraintReasoner(constraints),
        )

        state = game.step()

        self.assertEqual(state["status"], "lost")
        self.assertEqual(state["history"][-1]["action"], "GUESS_HIT")
        self.assertEqual(state["visible"][0][1], "*")
        self.assertIn("uncertain decision", state["history"][-1]["reason"].lower())
        print("\\nMW10 — An uncertain decision can be wrong", flush=True)
        print("EXPECTED: Eru records a guess hit and the game ends in loss.", flush=True)
        print(f"ACTUAL: {state['status']} / {state['history'][-1]['action']}.", flush=True)
        print("The failed guess is not rewritten as a deduction.", flush=True)

    def test_exhaustive_zero_probability_is_recorded_as_a_deduction(self):
        constraints = (
            MinesweeperConstraint(
                frozenset({(0, 0), (0, 1)}), 0, ((4, 0),)
            ),
        )
        game = GameSession.create(5, 5, 1, seed=29, decision_mode="risk")
        rows = ("?????", "?????", "?????", "?????", "?????")
        self.configure_board(game, rows, {(4, 4)}, FixedConstraintReasoner(constraints))

        state = game.step()

        reveal = next(
            item for item in state["history"] if item["action"] == "REVEAL"
        )
        self.assertEqual(reveal["cell"], [0, 0])
        self.assertIn("safe in all", reveal["reason"])
        self.assertNotEqual(state["visible"][0][0], "?")
        print("\\nMW12 — Exhaustive 0% mine risk is a deduction", flush=True)
        print("EXPECTED: reveal a cell safe in every satisfying assignment.", flush=True)
        print(f"ACTUAL: {reveal['action']} {reveal['cell']}.", flush=True)

    def test_exhaustive_100_percent_mine_risk_is_recorded_as_a_deduction(self):
        constraints = (
            MinesweeperConstraint(
                frozenset({(0, 0), (0, 1)}), 2, ((4, 0),)
            ),
        )
        game = GameSession.create(5, 5, 2, seed=31, decision_mode="risk")
        rows = ("?????", "?????", "?????", "?????", "?????")
        self.configure_board(game, rows, {(0, 0), (0, 1)}, FixedConstraintReasoner(constraints))

        state = game.step()

        self.assertEqual(state["history"][-1]["action"], "FLAG")
        self.assertIn("mined in all", state["history"][-1]["reason"])
        self.assertEqual(state["visible"][0][0], "F")
        print("\\nMW13 — Exhaustive 100% mine risk is a deduction", flush=True)
        print("EXPECTED: flag a cell mined in every satisfying assignment.", flush=True)
        print(f"ACTUAL: {state['history'][-1]['action']} {state['history'][-1]['cell']}.", flush=True)

    def test_equal_risk_cells_use_the_configured_coordinate_tie_break(self):
        constraints = (
            MinesweeperConstraint(
                frozenset({(0, 0), (0, 1), (1, 0)}), 1, ((4, 0),)
            ),
        )
        game = GameSession.create(
            5, 5, 1, seed=23, decision_mode="risk",
            tie_breaker="stable_id",
        )
        rows = ("?????", "?????", "?????", "?????", "?????")
        self.configure_board(game, rows, {(0, 1)}, FixedConstraintReasoner(constraints))

        state = game.step()

        self.assertEqual(state["history"][-1]["action"], "GUESS_REVEAL")
        self.assertEqual(state["history"][-1]["cell"], [0, 0])
        self.assertIn("stable-ID tie-breaker", state["history"][-1]["reason"])
        print("\\nMW11 — Equal-risk choices use an explicit tie policy", flush=True)
        print("EXPECTED: select (0, 0) by stable coordinate ID, not by claimed safety.", flush=True)
        print(f"ACTUAL: {state['history'][-1]['action']} {state['history'][-1]['cell']}.", flush=True)

    def test_game_context_guesses_even_when_no_risk_information_exists(self):
        def make_game():
            game = GameSession.create(
                5, 5, 3, seed=71, decision_mode="risk"
            )
            rows = ("?????", "?????", "?????", "?????", "?????")
            self.configure_board(
                game, rows, {(0, 0), (2, 2), (4, 4)},
                FixedConstraintReasoner(()),
            )
            return game

        first = make_game()
        second = make_game()
        state = first.step()
        second_state = second.step()

        event = state["history"][-1]
        self.assertIn(
            event["action"],
            {"UNINFORMED_GUESS_HIT", "UNINFORMED_GUESS_REVEAL"},
        )
        self.assertEqual(event["cell"], second_state["history"][-1]["cell"])
        self.assertEqual(state["decision_context"], "GAME")
        self.assertIn("no supported estimate", event["choice_basis"])
        self.assertNotIn("estimated_mine_probability", event)
        self.assertEqual(first.moves, 1)
        print("\\nMW14 — No clue information: game context still permits a guess", flush=True)
        print("GIVEN: a fully hidden board and no usable clue constraints.", flush=True)
        print("EXPECTED: choose one hidden cell, without inventing a probability.", flush=True)
        print(f"ACTUAL: {event['action']} at {event['cell']}.", flush=True)
        print("REPRODUCIBILITY: same seed selects the same cell.", flush=True)
        print("CLASSIFICATION: uninformed game choice, not a deduction.", flush=True)

    def test_risk_tolerance_can_make_eru_abstain(self):
        constraints = (
            MinesweeperConstraint(
                frozenset({(0, 0), (0, 1)}), 1, ((4, 0),)
            ),
            MinesweeperConstraint(
                frozenset({(0, 0), (1, 0), (1, 1)}), 2, ((4, 1),)
            ),
        )
        game = GameSession.create(
            5, 5, 2, seed=19, decision_mode="risk", max_risk=0.2
        )
        rows = ("?????", "?????", "?????", "?????", "?????")
        self.configure_board(game, rows, {(0, 0), (1, 1)}, FixedConstraintReasoner(constraints))

        state = game.step()

        self.assertEqual(state["status"], "stalled")
        self.assertEqual(state["history"][-1]["action"], "ABSTAIN")
        self.assertEqual(game.moves, 0)

    def test_lookahead_mode_uses_scenario_branches_for_uncertain_choice(self):
        constraints = (
            MinesweeperConstraint(
                frozenset({(0, 0), (0, 1)}), 1, ((4, 0),)
            ),
            MinesweeperConstraint(
                frozenset({(0, 0), (1, 0), (1, 1)}), 2, ((4, 1),)
            ),
        )
        game = GameSession.create(
            5, 5, 2, seed=37, decision_mode="lookahead",
            max_risk=1.0, tie_breaker="stable_id",
        )
        rows = ("?????", "?????", "?????", "?????", "?????")
        self.configure_board(game, rows, {(0, 0), (1, 1)}, FixedConstraintReasoner(constraints))

        before = game.view()
        public = game.public_state()
        self.assertTrue(public["analysis"]["lookahead_candidates"])
        self.assertNotIn("mines", public)
        self.assertEqual(game.view(), before)

        state = game.step()
        event = state["history"][-1]
        self.assertIn(
            event["action"],
            {"LOOKAHEAD_GUESS_REVEAL", "LOOKAHEAD_GUESS_HIT"},
        )
        self.assertGreaterEqual(event["scenario_branch_count"], 2)
        self.assertIn("scenario_outcomes", event)
        self.assertIn("expected_followup_deductions", event)
        self.assertIn("visible constraints", event["reason"].lower())
        print("\\nMW15 — Minesweeper uses scenario lookahead", flush=True)
        print("GIVEN: a board with no forced move and locally enumerable clue constraints.", flush=True)
        print("EXPECTED: Eru simulates possible clue outcomes before selecting a reveal.", flush=True)
        print(
            f"ACTUAL: {event['action']} at {event['cell']}; "
            f"{event['scenario_branch_count']} scenario nodes; "
            f"expected follow-up deductions={event['expected_followup_deductions']:.3f}.",
            flush=True,
        )
        print("HIDDEN LAYOUT: absent from public state and not passed to the lookahead analyzer.", flush=True)

    def test_blank_seed_is_generated_and_retained_for_reset(self):
        game = GameSession.create(8, 8, 8, seed=None)
        self.assertIsInstance(game.seed, int)
        same = GameSession.create(8, 8, 8, seed=game.seed)
        self.assertEqual(game.adapter._mines, same.adapter._mines)
        self.assertEqual(game.view(), same.view())


if __name__ == "__main__":
    unittest.main(verbosity=2)
