"""Conservative constraint reasoning for Minesweeper boards.

The reasoner receives only the visible board. It never reads the hidden mine
layout, never guesses, and returns no move when the visible constraints do not
force one. Coordinates are (row, column), starting at zero.
"""

from __future__ import annotations

from dataclasses import dataclass


Cell = tuple[int, int]
BoardView = tuple[str, ...]


@dataclass(frozen=True)
class MinesweeperConstraint:
    cells: frozenset[Cell]
    mine_count: int
    sources: tuple[Cell, ...]


@dataclass(frozen=True)
class MinesweeperDeduction:
    cell: Cell
    kind: str  # "SAFE" or "MINE"
    explanation: str
    sources: tuple[Cell, ...]


@dataclass(frozen=True)
class MinesweeperAnalysis:
    safe_cells: tuple[Cell, ...]
    mine_cells: tuple[Cell, ...]
    deductions: tuple[MinesweeperDeduction, ...]
    constraints: tuple[MinesweeperConstraint, ...]
    contradiction: str | None = None

    @property
    def has_forced_move(self) -> bool:
        return bool(self.safe_cells or self.mine_cells)


class MinesweeperReasoner:
    """Derive forced safe cells and mines from visible numbered-cell constraints."""

    HIDDEN = "?"
    FLAGGED = "F"

    def analyze(self, board: BoardView) -> MinesweeperAnalysis:
        rows = tuple(board)
        if not rows or not rows[0]:
            raise ValueError("board must not be empty")
        width = len(rows[0])
        if any(len(row) != width for row in rows):
            raise ValueError("board rows must have equal width")
        for row in rows:
            for value in row:
                if value not in "012345678?" and value != self.FLAGGED:
                    raise ValueError(f"invalid visible cell value: {value!r}")

        height = len(rows)
        hidden = {
            (r, c)
            for r in range(height)
            for c in range(width)
            if rows[r][c] == self.HIDDEN
        }
        known_mines = {
            (r, c)
            for r in range(height)
            for c in range(width)
            if rows[r][c] == self.FLAGGED
        }

        raw: list[MinesweeperConstraint] = []
        for r in range(height):
            for c in range(width):
                value = rows[r][c]
                if value not in "012345678":
                    continue
                neighbors = frozenset(
                    (nr, nc)
                    for nr in range(max(0, r - 1), min(height, r + 2))
                    for nc in range(max(0, c - 1), min(width, c + 2))
                    if (nr, nc) != (r, c)
                )
                unknown_neighbors = neighbors & hidden
                flagged_neighbors = neighbors & known_mines
                remaining = int(value) - len(flagged_neighbors)
                if remaining < 0 or remaining > len(unknown_neighbors):
                    return MinesweeperAnalysis(
                        (), (), (), tuple(raw),
                        f"Clue at {(r, c)} requires {remaining} mines among "
                        f"{len(unknown_neighbors)} hidden neighbors.",
                    )
                if unknown_neighbors:
                    raw.append(MinesweeperConstraint(
                        unknown_neighbors, remaining, ((r, c),)
                    ))
                elif remaining:
                    return MinesweeperAnalysis(
                        (), (), (), tuple(raw),
                        f"Clue at {(r, c)} is not satisfied by the visible flags.",
                    )

        known: dict[Cell, str] = {cell: "MINE" for cell in known_mines}
        reasons: dict[Cell, MinesweeperDeduction] = {}
        constraints: dict[frozenset[Cell], tuple[int, set[Cell]]] = {}
        history: dict[frozenset[Cell], tuple[int, set[Cell]]] = {}

        def add_constraint(cells: frozenset[Cell], count: int, sources: tuple[Cell, ...]) -> bool:
            if not cells:
                if count != 0:
                    raise ArithmeticError("empty constraint requires a mine")
                return False
            historical = history.get(cells)
            if historical is not None and historical[0] != count:
                raise ArithmeticError("same cells have conflicting historical mine counts")
            if historical is None:
                history[cells] = (count, set(sources))
            else:
                historical[1].update(sources)
            existing = constraints.get(cells)
            if existing is not None:
                if existing[0] != count:
                    raise ArithmeticError("same cells have conflicting mine counts")
                before = len(existing[1])
                existing[1].update(sources)
                return len(existing[1]) != before
            constraints[cells] = (count, set(sources))
            return True

        try:
            for item in raw:
                add_constraint(item.cells, item.mine_count, item.sources)

            changed = True
            while changed:
                changed = False

                # Remove already classified cells from every constraint.
                normalized: dict[frozenset[Cell], tuple[int, set[Cell]]] = {}
                for cells, (count, sources) in tuple(constraints.items()):
                    remaining_cells = frozenset(cell for cell in cells if cell not in known)
                    remaining_count = count - sum(
                        1 for cell in cells if known.get(cell) == "MINE"
                    )
                    if remaining_count < 0 or remaining_count > len(remaining_cells):
                        raise ArithmeticError("a constraint became impossible")
                    if not remaining_cells:
                        if remaining_count != 0:
                            raise ArithmeticError("a fully resolved constraint is inconsistent")
                        continue
                    existing = normalized.get(remaining_cells)
                    if existing is not None and existing[0] != remaining_count:
                        raise ArithmeticError("overlapping clues conflict")
                    if existing is None:
                        normalized[remaining_cells] = (remaining_count, set(sources))
                    else:
                        existing[1].update(sources)
                constraints = normalized

                # Elementary all-safe / all-mine deductions.
                for cells, (count, sources) in tuple(constraints.items()):
                    if count not in (0, len(cells)):
                        continue
                    kind = "MINE" if count == len(cells) else "SAFE"
                    for cell in cells:
                        if cell in known:
                            if known[cell] != kind:
                                raise ArithmeticError("cell classified both safe and mined")
                            continue
                        known[cell] = kind
                        reasons[cell] = MinesweeperDeduction(
                            cell,
                            kind,
                            (
                                f"{len(cells)} unresolved cell(s) must contain "
                                f"{count} mine(s); therefore every one is {kind.lower()}."
                            ),
                            tuple(sorted(sources)),
                        )
                        changed = True

                # Subset subtraction: A subset B implies B\A has count(B)-count(A).
                items = list(constraints.items())
                for index, (small, (small_count, small_sources)) in enumerate(items):
                    for large, (large_count, large_sources) in items[index + 1:]:
                        if small < large:
                            difference = large - small
                            difference_count = large_count - small_count
                            sources = tuple(sorted(small_sources | large_sources))
                        elif large < small:
                            difference = small - large
                            difference_count = small_count - large_count
                            sources = tuple(sorted(small_sources | large_sources))
                        else:
                            continue
                        if difference_count < 0 or difference_count > len(difference):
                            raise ArithmeticError("subset constraints are inconsistent")
                        if add_constraint(frozenset(difference), difference_count, sources):
                            changed = True

        except ArithmeticError as error:
            return MinesweeperAnalysis(
                (), (), tuple(reasons.values()),
                self._render_constraints(history), str(error),
            )

        safe = tuple(sorted(cell for cell, kind in known.items() if kind == "SAFE"))
        mines = tuple(sorted(cell for cell, kind in known.items() if kind == "MINE" and cell not in known_mines))
        return MinesweeperAnalysis(
            safe,
            mines,
            tuple(reasons[cell] for cell in sorted(reasons)),
            self._render_constraints(history),
        )

    @staticmethod
    def _render_constraints(
        constraints: dict[frozenset[Cell], tuple[int, set[Cell]]],
    ) -> tuple[MinesweeperConstraint, ...]:
        return tuple(
            MinesweeperConstraint(cells, count, tuple(sorted(sources)))
            for cells, (count, sources) in sorted(
                constraints.items(),
                key=lambda item: (len(item[0]), tuple(sorted(item[0]))),
            )
        )
