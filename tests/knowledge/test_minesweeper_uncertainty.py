"""Tests for Minesweeper risk estimates derived only from visible constraints."""
import unittest

from eru.knowledge.core.minesweeper_reasoner import MinesweeperConstraint
from eru.knowledge.core.minesweeper_uncertainty import MinesweeperRiskEstimator


class MinesweeperRiskEstimatorTests(unittest.TestCase):
    def test_enumerates_assignments_and_finds_a_lower_risk_cell(self):
        board = ("?????", "?????", "?????", "?????", "?????")
        constraints = (
            MinesweeperConstraint(frozenset({(0, 0), (0, 1)}), 1, ((4, 0),)),
            MinesweeperConstraint(
                frozenset({(0, 0), (1, 0), (1, 1)}), 2, ((4, 1),)
            ),
        )
        result = MinesweeperRiskEstimator().estimate(board, constraints)
        estimates = {item.cell: item for item in result.estimates}

        print("\nMSR01 — Enumerate satisfying clue assignments", flush=True)
        for cell, item in sorted(estimates.items()):
            print(
                f"  {cell}: {item.mine_assignments}/{item.total_assignments} "
                f"assignments => {item.mine_probability:.3f} mine risk"
            )
        print("EXPECTED: (0, 1) is uniquely lowest risk at 1/3.", flush=True)
        print(f"ACTUAL: lowest-risk cell is {min(estimates, key=lambda c: estimates[c].mine_probability)}.", flush=True)

        self.assertAlmostEqual(estimates[(0, 1)].mine_probability, 1 / 3)
        self.assertAlmostEqual(estimates[(0, 0)].mine_probability, 2 / 3)
        self.assertAlmostEqual(estimates[(1, 0)].mine_probability, 2 / 3)
        self.assertAlmostEqual(estimates[(1, 1)].mine_probability, 2 / 3)

    def test_removes_flagged_cells_from_constraints(self):
        board = ("F??", "???", "???")
        constraints = (
            MinesweeperConstraint(
                frozenset({(0, 0), (0, 1), (1, 0)}), 2, ((2, 2),)
            ),
        )
        result = MinesweeperRiskEstimator().estimate(board, constraints)
        estimates = {item.cell: item.mine_probability for item in result.estimates}
        self.assertEqual(estimates, {(0, 1): 1.0, (1, 0): 1.0})

    def test_reports_contradictory_visible_constraints(self):
        board = ("??", "??")
        constraints = (
            MinesweeperConstraint(frozenset({(0, 0), (0, 1)}), 0, ((1, 1),)),
            MinesweeperConstraint(frozenset({(0, 0), (0, 1)}), 1, ((1, 0),)),
        )
        result = MinesweeperRiskEstimator().estimate(board, constraints)
        self.assertIsNotNone(result.contradiction)
        self.assertFalse(result.estimates)

    def test_abstains_when_frontier_is_too_large_to_enumerate(self):
        board = ("?" * 19,)
        constraint = MinesweeperConstraint(
            frozenset((0, col) for col in range(19)), 9, ((0, 0),)
        )
        result = MinesweeperRiskEstimator(max_component_cells=18).estimate(
            board, (constraint,)
        )
        self.assertIn("enumerator limit", result.unsupported_reason)
        self.assertFalse(result.estimates)

    def test_does_not_invent_estimates_without_constraints(self):
        result = MinesweeperRiskEstimator().estimate(("???", "???"), ())
        self.assertFalse(result.available)
        self.assertIn("No unresolved", result.unsupported_reason)


if __name__ == "__main__":
    unittest.main(verbosity=2)
