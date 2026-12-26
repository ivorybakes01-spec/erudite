"""Tests for Minesweeper scenario lookahead using only visible constraints."""
import unittest

from eru.knowledge.core.minesweeper_reasoner import MinesweeperConstraint
from eru.knowledge.core.minesweeper_lookahead import MinesweeperLookahead


class MinesweeperLookaheadTests(unittest.TestCase):
    def setUp(self):
        self.board = ("?????", "?????", "?????", "?????", "?????")
        self.constraints = (
            MinesweeperConstraint(
                frozenset({(0, 0), (0, 1)}), 1, ((4, 0),)
            ),
            MinesweeperConstraint(
                frozenset({(0, 0), (1, 0), (1, 1)}), 2, ((4, 1),)
            ),
        )

    def test_models_mine_and_multiple_safe_clue_outcomes(self):
        analysis = MinesweeperLookahead().analyze(self.board, self.constraints)
        self.assertTrue(analysis.candidates)
        candidate = next(item for item in analysis.candidates if item.cell == (0, 1))
        labels = {item.label for item in candidate.outcomes}
        self.assertIn("MINE_HIT", labels)
        self.assertTrue(any(label.startswith("SAFE_CLUE_") for label in labels))
        self.assertAlmostEqual(sum(item.probability for item in candidate.outcomes), 1.0)
        self.assertEqual(
            len(candidate.scenario_run.nodes),
            len(candidate.outcomes) + 1,
        )
        self.assertFalse(candidate.scenario_run.truncated)
        print("\nMSL01 — Eru explores possible reveal outcomes", flush=True)
        print("GIVEN: two visible clue constraints over four frontier cells.", flush=True)
        print("EXPECTED: separate mine-hit and safe-clue branches, with no hidden-layout access.", flush=True)
        print("ACTUAL: " + ", ".join(
            f"{item.label}={item.assignments}/{item.total_assignments}"
            for item in candidate.outcomes
        ), flush=True)
        print(
            f"SCENARIO ENGINE: {len(candidate.scenario_run.nodes)} nodes; "
            f"expected follow-up deductions={candidate.expected_followup_deductions:.3f}.",
            flush=True,
        )

    def test_lookahead_is_deterministic_and_does_not_mutate_input(self):
        first = MinesweeperLookahead().analyze(self.board, self.constraints)
        second = MinesweeperLookahead().analyze(self.board, self.constraints)
        self.assertEqual(first, second)
        self.assertEqual(self.board, ("?????", "?????", "?????", "?????", "?????"))

    def test_unsupported_large_domain_is_reported(self):
        constraints = (
            MinesweeperConstraint(
                frozenset((0, col) for col in range(19)), 9, ((1, 0),)
            ),
        )
        result = MinesweeperLookahead(max_component_cells=18).analyze(
            ("?" * 19, "?" * 19), constraints
        )
        self.assertFalse(result.candidates)
        self.assertTrue(result.unsupported)
        self.assertIn("limit", result.unsupported[0][1])

    def test_contradictory_constraints_are_not_simulated(self):
        constraints = (
            MinesweeperConstraint(frozenset({(0, 0), (0, 1)}), 0, ((1, 1),)),
            MinesweeperConstraint(frozenset({(0, 0), (0, 1)}), 1, ((1, 0),)),
        )
        result = MinesweeperLookahead().analyze(("??", "??"), constraints)
        self.assertIsNotNone(result.contradiction)
        self.assertFalse(result.candidates)


if __name__ == "__main__":
    unittest.main(verbosity=2)
