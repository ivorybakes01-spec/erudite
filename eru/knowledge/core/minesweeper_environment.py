"""Minesweeper game adapter and optional domain action policy.

The adapter owns the hidden mine layout. Its observation contains only the
visible board. The policy uses the existing visible-board constraint reasoner;
it abstains when no move is logically forced.
"""
from __future__ import annotations

from typing import Mapping

from eru.knowledge.core.minesweeper_reasoner import MinesweeperReasoner
from eru.knowledge.core.scientific_environment import EnvironmentExperimentResult


class MinesweeperEnvironmentAdapter:
    """Small deterministic Minesweeper environment with a visible-only view.

    Coordinates are zero-based. Visible cells use '?' for hidden, 'F' for
    flagged, and digits for revealed cells. The hidden mine set is never
    included in observations or transition results.
    """

    environment_id = "eru.minesweeper.v1"

    def __init__(
        self,
        visible_board: tuple[str, ...],
        mines: frozenset[tuple[int, int]] | set[tuple[int, int]],
        *,
        first_reveal_safe: bool = True,
    ) -> None:
        if (
            not visible_board
            or not visible_board[0]
            or any(len(row) != len(visible_board[0]) for row in visible_board)
        ):
            raise ValueError("visible_board must be a non-empty rectangle")
        if any(set(row) - set("?F012345678") for row in visible_board):
            raise ValueError("visible cells must be '?', 'F', or digits 0 through 8")
        self._height = len(visible_board)
        self._width = len(visible_board[0])
        self._visible = [list(row) for row in visible_board]
        self._mines = set(mines)
        self._lost = False
        self._first_reveal_safe = first_reveal_safe
        self._first_reveal_done = any(
            value.isdigit() for row in self._visible for value in row
        )
        if any(
            not self._inside(row, col)
            for row, col in self._mines
        ):
            raise ValueError("mine coordinates must be inside the board")
        if any(
            self._visible[row][col] != "?"
            for row, col in self._mines
        ):
            raise ValueError("mines must begin hidden")
        for row in range(self._height):
            for col in range(self._width):
                value = self._visible[row][col]
                if value.isdigit() and int(value) != self._adjacent_mines(row, col):
                    raise ValueError("initial revealed clues must match the hidden layout")

    @property
    def is_terminal(self) -> bool:
        if self._lost:
            return True
        return all(
            (row, col) in self._mines or self._visible[row][col].isdigit()
            for row in range(self._height)
            for col in range(self._width)
        )

    def observe(self) -> Mapping[str, str]:
        """Return the visible board only; never return the mine coordinates."""
        return {
            "board": "|".join("".join(row) for row in self._visible),
            "height": str(self._height),
            "width": str(self._width),
            "status": "LOST" if self._lost else "WON" if self.is_terminal else "PLAYING",
        }

    def available_actions(self) -> tuple[str, ...]:
        if self.is_terminal:
            return ()
        actions = []
        for row in range(self._height):
            for col in range(self._width):
                if self._visible[row][col] == "?":
                    actions.append(f"reveal:{row}:{col}")
                    actions.append(f"flag:{row}:{col}")
                elif self._visible[row][col] == "F":
                    actions.append(f"unflag:{row}:{col}")
        return tuple(actions)

    def execute_action(self, action: str) -> EnvironmentExperimentResult:
        if action not in self.available_actions():
            raise ValueError("action is not currently legal")
        before = dict(self.observe())
        operation, row_text, col_text = action.split(":")
        row, col = int(row_text), int(col_text)
        if operation == "flag":
            self._visible[row][col] = "F"
            outcome = "FLAGGED"
        elif operation == "unflag":
            self._visible[row][col] = "?"
            outcome = "UNFLAGGED"
        else:
            if not self._first_reveal_done and self._first_reveal_safe and (row, col) in self._mines:
                replacement = next(
                    (
                        (candidate_row, candidate_col)
                        for candidate_row in range(self._height)
                        for candidate_col in range(self._width)
                        if (candidate_row, candidate_col) != (row, col)
                        and (candidate_row, candidate_col) not in self._mines
                        and self._visible[candidate_row][candidate_col] == "?"
                    ),
                    None,
                )
                if replacement is None:
                    raise ValueError("cannot guarantee a safe opening on this board")
                self._mines.remove((row, col))
                self._mines.add(replacement)
            self._first_reveal_done = True
            if (row, col) in self._mines:
                self._lost = True
                outcome = "MINE_HIT"
            else:
                self._reveal_region(row, col)
                outcome = f"REVEALED:{self._visible[row][col]}"
        return EnvironmentExperimentResult(
            self.environment_id,
            before,
            outcome,
            "minesweeper-visible-action-result",
        )

    def _reveal_region(self, row: int, col: int) -> None:
        """Reveal a safe cell and expand through connected zero cells."""
        pending = [(row, col)]
        visited: set[tuple[int, int]] = set()
        while pending:
            current_row, current_col = pending.pop()
            cell = (current_row, current_col)
            if cell in visited or not self._inside(*cell):
                continue
            visited.add(cell)
            if self._visible[current_row][current_col] != "?":
                continue
            if cell in self._mines:
                continue
            clue = self._adjacent_mines(current_row, current_col)
            self._visible[current_row][current_col] = str(clue)
            if clue == 0:
                pending.extend(
                    (neighbor_row, neighbor_col)
                    for neighbor_row in range(max(0, current_row - 1), min(self._height, current_row + 2))
                    for neighbor_col in range(max(0, current_col - 1), min(self._width, current_col + 2))
                    if (neighbor_row, neighbor_col) != cell
                )

    def _inside(self, row: int, col: int) -> bool:
        return 0 <= row < self._height and 0 <= col < self._width

    def _adjacent_mines(self, row: int, col: int) -> int:
        return sum(
            (neighbor_row, neighbor_col) in self._mines
            for neighbor_row in range(max(0, row - 1), min(self._height, row + 2))
            for neighbor_col in range(max(0, col - 1), min(self._width, col + 2))
            if (neighbor_row, neighbor_col) != (row, col)
        )


class MinesweeperReasoningPolicy:
    """Choose a forced safe reveal or forced mine flag; otherwise abstain."""

    def __init__(self, reasoner: MinesweeperReasoner | None = None) -> None:
        self.reasoner = reasoner or MinesweeperReasoner()

    def __call__(
        self,
        state: Mapping[str, str],
        legal_actions: tuple[str, ...],
    ) -> str | None:
        rows = tuple(state["board"].split("|"))
        if not any(value.isdigit() or value == "F" for row in rows for value in row):
            # The first click is an explicit opening move. The adapter's
            # first_reveal_safe rule guarantees it cannot hit a mine.
            return next(
                (action for action in legal_actions if action.startswith("reveal:")),
                None,
            )
        analysis = self.reasoner.analyze(rows)
        if analysis.contradiction:
            return None

        for row, col in analysis.safe_cells:
            action = f"reveal:{row}:{col}"
            if action in legal_actions:
                return action
        for row, col in analysis.mine_cells:
            action = f"flag:{row}:{col}"
            if action in legal_actions:
                return action
        return None
