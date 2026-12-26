"""Readable Minesweeper games for Eru's constraint reasoning.

Run:
    python -m unittest tests.knowledge.test_minesweeper_reasoner -v

The reasoner receives only the visible board. The game fixture keeps the
hidden mine layout and checks Eru's moves independently.
"""

import unittest

from eru.knowledge.core.minesweeper_reasoner import MinesweeperReasoner


class TinyMinesweeperGame:
    def __init__(self, visible_rows, mines):
        self.visible = [list(row) for row in visible_rows]
        self.mines = set(mines)

    def reveal(self, cell):
        row, col = cell
        if (row, col) in self.mines:
            return False
        count = sum(
            (nr, nc) in self.mines
            for nr in range(max(0, row - 1), min(len(self.visible), row + 2))
            for nc in range(max(0, col - 1), min(len(self.visible[0]), col + 2))
            if (nr, nc) != (row, col)
        )
        self.visible[row][col] = str(count)
        return True

    def flag(self, cell):
        row, col = cell
        self.visible[row][col] = "F"

    def view(self):
        return tuple("".join(row) for row in self.visible)

    def won(self):
        for row in range(len(self.visible)):
            for col in range(len(self.visible[0])):
                value = self.visible[row][col]
                cell = (row, col)
                if cell in self.mines and value != "F":
                    return False
                if cell not in self.mines and value in ("?", "F"):
                    return False
        return True


class MinesweeperReasonerTests(unittest.TestCase):
    def setUp(self):
        self.reasoner = MinesweeperReasoner()

    def report(self, name, board, expected, analysis, chosen=None, outcome=None):
        print("\n" + "=" * 76)
        print(f"MINESWEEPER SCENARIO: {name}")
        print("VISIBLE BOARD GIVEN TO ERU:")
        for row in board:
            print(f"  {row}")
        print(f"EXPECTED: {expected}")
        print("CONSTRAINTS DERIVED FROM NUMBERED CELLS:")
        if analysis.constraints:
            for item in analysis.constraints:
                cells = ", ".join(map(str, sorted(item.cells)))
                print(
                    f"  {cells} contain {item.mine_count} mine(s); "
                    f"source clue(s): {item.sources}"
                )
        else:
            print("  none")
        print("DEDUCTIONS:")
        if analysis.deductions:
            for item in analysis.deductions:
                print(
                    f"  {item.cell}: {item.kind} — {item.explanation} "
                    f"Source clue(s): {item.sources}"
                )
        else:
            print("  none")
        print(f"SAFE MOVES: {analysis.safe_cells}")
        print(f"MINE FLAGS: {analysis.mine_cells}")
        if analysis.contradiction:
            print(f"CONTRADICTION: {analysis.contradiction}")
        if chosen is not None:
            print(f"ERU'S CHOSEN MOVE: {chosen}")
        if outcome is not None:
            print(f"GAME RESULT: {outcome}")
        print("=" * 76, flush=True)

    def test_plays_a_safe_move_and_wins_a_completed_zero_mine_board(self):
        game = TinyMinesweeperGame(
            ("000", "0?0", "000"),
            mines=(),
        )
        before = game.view()
        analysis = self.reasoner.analyze(before)
        self.report(
            "MS01 — Find a safe square",
            before,
            "The only hidden square is SAFE; reveal (1, 1).",
            analysis,
            chosen=f"REVEAL {analysis.safe_cells[0]}" if analysis.safe_cells else "NO MOVE",
        )
        self.assertEqual(analysis.safe_cells, ((1, 1),))
        self.assertEqual(analysis.mine_cells, ())
        self.assertTrue(game.reveal((1, 1)))
        self.assertTrue(game.won())
        print("ERU ACTION: revealed (1, 1); the game reports 0 adjacent mines.")
        print("FINAL BOARD:")
        for row in game.view():
            print(f"  {row}")
        print("RESULT: WON without guessing.\n", flush=True)

    def test_plays_a_forced_mine_flag_and_wins(self):
        game = TinyMinesweeperGame(
            ("111", "1?1", "111"),
            mines=((1, 1),),
        )
        before = game.view()
        analysis = self.reasoner.analyze(before)
        self.report(
            "MS02 — Identify a mine",
            before,
            "The only hidden square is a MINE; flag (1, 1).",
            analysis,
            chosen=f"FLAG {analysis.mine_cells[0]}" if analysis.mine_cells else "NO MOVE",
        )
        self.assertEqual(analysis.mine_cells, ((1, 1),))
        self.assertEqual(analysis.safe_cells, ())
        game.flag((1, 1))
        self.assertTrue(game.won())
        print("ERU ACTION: flagged (1, 1); the game confirms the flag.")
        print("FINAL BOARD:")
        for row in game.view():
            print(f"  {row}")
        print("RESULT: WON without guessing.\n", flush=True)

    def test_combines_overlapping_clues_using_subset_reasoning(self):
        board = ("121?", "????", "????", "????")
        analysis = self.reasoner.analyze(board)
        self.report(
            "MS03 — Combine overlapping numbered clues",
            board,
            "Infer (1, 0) and (1, 2) are mines; (1, 1) and (1, 3) are safe. (0, 3) remains unknown.",
            analysis,
        )
        self.assertIn((1, 2), analysis.mine_cells)
        self.assertIn((1, 0), analysis.mine_cells)
        self.assertEqual(set(analysis.safe_cells), {(1, 1), (1, 3)})
        self.assertNotIn((0, 3), analysis.safe_cells)
        mine_deduction = next(item for item in analysis.deductions if item.cell == (1, 2))
        self.assertEqual(set(mine_deduction.sources), {(0, 0), (0, 1)})

    def test_abstains_when_the_visible_board_does_not_force_a_move(self):
        board = ("1?", "??")
        analysis = self.reasoner.analyze(board)
        self.report(
            "MS04 — No logically forced move",
            board,
            "Do not guess; three hidden neighbors share one mine.",
            analysis,
            chosen="NO MOVE — request more information or explicitly mark a guess as uncertain",
        )
        self.assertEqual(analysis.safe_cells, ())
        self.assertEqual(analysis.mine_cells, ())
        self.assertFalse(analysis.has_forced_move)

    def test_detects_a_contradictory_flag_instead_of_continuing(self):
        board = ("0F",)
        analysis = self.reasoner.analyze(board)
        self.report(
            "MS05 — Contradictory board state",
            board,
            "Report a contradiction: a zero clue cannot neighbor a flagged mine.",
            analysis,
        )
        self.assertIsNotNone(analysis.contradiction)
        self.assertEqual(analysis.safe_cells, ())
        self.assertEqual(analysis.mine_cells, ())


if __name__ == "__main__":
    unittest.main(verbosity=2)
