"""Constraint-derived Minesweeper mine-risk estimates.

The estimator enumerates satisfying assignments independently within each
connected frontier component. It never reads the hidden mine layout. The
resulting frequencies are conditional on the visible local clues and a
uniform-assignment assumption; they are estimates, not guaranteed calibrated
probabilities. The global remaining-mine count is not currently incorporated.
"""
from __future__ import annotations

from dataclasses import dataclass

from eru.knowledge.core.minesweeper_reasoner import (
    Cell,
    MinesweeperConstraint,
)


@dataclass(frozen=True)
class MineRiskEstimate:
    cell: Cell
    mine_probability: float
    mine_assignments: int
    total_assignments: int
    component_size: int


@dataclass(frozen=True)
class MinesweeperRiskAnalysis:
    estimates: tuple[MineRiskEstimate, ...]
    contradiction: str | None = None
    unsupported_reason: str | None = None

    @property
    def available(self) -> bool:
        return bool(self.estimates) and self.contradiction is None and self.unsupported_reason is None


class MinesweeperRiskEstimator:
    """Estimate frontier-cell mine risk from satisfying clue assignments."""

    def __init__(self, *, max_component_cells: int = 18) -> None:
        if (
            isinstance(max_component_cells, bool)
            or not isinstance(max_component_cells, int)
            or max_component_cells < 1
        ):
            raise ValueError("max_component_cells must be a positive integer")
        self.max_component_cells = max_component_cells

    def estimate(
        self,
        board: tuple[str, ...],
        constraints: tuple[MinesweeperConstraint, ...],
    ) -> MinesweeperRiskAnalysis:
        if not board or not board[0] or any(len(row) != len(board[0]) for row in board):
            raise ValueError("board must be non-empty and rectangular")
        height, width = len(board), len(board[0])
        hidden = {
            (r, c)
            for r in range(height)
            for c in range(width)
            if board[r][c] == "?"
        }
        flagged = {
            (r, c)
            for r in range(height)
            for c in range(width)
            if board[r][c] == "F"
        }

        normalized: dict[frozenset[Cell], int] = {}
        for item in constraints:
            cells = frozenset(cell for cell in item.cells if cell in hidden)
            remaining = item.mine_count - len(item.cells & flagged)
            if remaining < 0 or remaining > len(cells):
                return MinesweeperRiskAnalysis(
                    (), contradiction=(
                        f"Constraint from {item.sources} requires {remaining} "
                        f"mines among {len(cells)} still-hidden cells."
                    )
                )
            if not cells:
                if remaining:
                    return MinesweeperRiskAnalysis(
                        (), contradiction="A resolved constraint still requires a mine."
                    )
                continue
            previous = normalized.get(cells)
            if previous is not None and previous != remaining:
                return MinesweeperRiskAnalysis(
                    (), contradiction="Visible constraints assign conflicting counts to the same cells."
                )
            normalized[cells] = remaining

        if not normalized:
            return MinesweeperRiskAnalysis(
                (), unsupported_reason="No unresolved numbered-clue constraints are available."
            )

        cell_constraints: dict[Cell, list[int]] = {}
        items = list(normalized.items())
        for index, (cells, _) in enumerate(items):
            for cell in cells:
                cell_constraints.setdefault(cell, []).append(index)

        unseen = set(cell_constraints)
        components: list[set[Cell]] = []
        while unseen:
            seed = unseen.pop()
            component = {seed}
            stack = [seed]
            while stack:
                current = stack.pop()
                for index in cell_constraints[current]:
                    for neighbor in items[index][0]:
                        if neighbor in unseen:
                            unseen.remove(neighbor)
                            component.add(neighbor)
                            stack.append(neighbor)
            components.append(component)

        estimates: list[MineRiskEstimate] = []
        for component in components:
            ordered_cells = tuple(sorted(component))
            if len(ordered_cells) > self.max_component_cells:
                return MinesweeperRiskAnalysis(
                    (),
                    unsupported_reason=(
                        f"A connected clue frontier has {len(ordered_cells)} cells; "
                        f"the exact enumerator limit is {self.max_component_cells}."
                    ),
                )
            positions = {cell: index for index, cell in enumerate(ordered_cells)}
            local = [
                (cells, count)
                for cells, count in items
                if cells.issubset(component)
            ]
            local_masks = [
                (
                    tuple(positions[cell] for cell in cells),
                    count,
                )
                for cells, count in local
            ]
            total = 0
            mine_totals = [0] * len(ordered_cells)
            for mask in range(1 << len(ordered_cells)):
                valid = True
                for indices, required in local_masks:
                    if sum((mask >> index) & 1 for index in indices) != required:
                        valid = False
                        break
                if not valid:
                    continue
                total += 1
                for index in range(len(ordered_cells)):
                    mine_totals[index] += (mask >> index) & 1
            if total == 0:
                return MinesweeperRiskAnalysis(
                    (), contradiction="No mine assignment satisfies the visible clue constraints."
                )
            estimates.extend(
                MineRiskEstimate(
                    cell,
                    mine_totals[index] / total,
                    mine_totals[index],
                    total,
                    len(ordered_cells),
                )
                for index, cell in enumerate(ordered_cells)
            )

        return MinesweeperRiskAnalysis(
            tuple(sorted(estimates, key=lambda item: item.cell))
        )
