"""One-step Minesweeper lookahead using visible-board scenario branches.

The hidden mine layout is never consulted. For each candidate frontier cell,
the analyzer enumerates assignments consistent with the visible clue constraints,
models the possible reveal outcomes with ScenarioReasoner, and measures which
new forced deductions each safe clue outcome would expose.
"""
from __future__ import annotations

from dataclasses import dataclass

from eru.knowledge.core.minesweeper_reasoner import (
    BoardView,
    Cell,
    MinesweeperConstraint,
    MinesweeperReasoner,
)
from eru.knowledge.core.planning import PlanningPattern
from eru.knowledge.core.scenario_reasoner import (
    ScenarioAction,
    ScenarioOutcome,
    ScenarioReasoner,
    ScenarioRun,
    ScenarioState,
)


@dataclass(frozen=True)
class MinesweeperScenarioOutcome:
    label: str
    assignments: int
    total_assignments: int
    probability: float
    followup_safe: int = 0
    followup_mines: int = 0


@dataclass(frozen=True)
class MinesweeperCandidateLookahead:
    cell: Cell
    mine_probability: float
    expected_followup_deductions: float
    outcomes: tuple[MinesweeperScenarioOutcome, ...]
    scenario_run: ScenarioRun
    supported: bool = True
    unsupported_reason: str | None = None


@dataclass(frozen=True)
class MinesweeperLookaheadAnalysis:
    candidates: tuple[MinesweeperCandidateLookahead, ...]
    unsupported: tuple[tuple[Cell, str], ...] = ()
    contradiction: str | None = None


class MinesweeperLookahead:
    """Compare candidate reveals by their modeled next-clue consequences."""

    def __init__(self, *, max_component_cells: int = 18) -> None:
        if isinstance(max_component_cells, bool) or not isinstance(max_component_cells, int) or max_component_cells < 1:
            raise ValueError("max_component_cells must be a positive integer")
        self.max_component_cells = max_component_cells
        self.reasoner = MinesweeperReasoner()
        self.scenario_reasoner = ScenarioReasoner()

    def analyze(
        self,
        board: BoardView,
        constraints: tuple[MinesweeperConstraint, ...],
    ) -> MinesweeperLookaheadAnalysis:
        rows = tuple(board)
        if not rows or not rows[0] or any(len(row) != len(rows[0]) for row in rows):
            raise ValueError("board must be non-empty and rectangular")
        height, width = len(rows), len(rows[0])
        hidden = {(r, c) for r in range(height) for c in range(width) if rows[r][c] == "?"}
        flagged = {(r, c) for r in range(height) for c in range(width) if rows[r][c] == "F"}
        normalized: list[tuple[frozenset[Cell], int]] = []
        for item in constraints:
            cells = frozenset(cell for cell in item.cells if cell in hidden)
            remaining = item.mine_count - len(item.cells & flagged)
            if remaining < 0 or remaining > len(cells):
                return MinesweeperLookaheadAnalysis((), contradiction="Visible constraints are inconsistent.")
            if cells:
                normalized.append((cells, remaining))
            elif remaining:
                return MinesweeperLookaheadAnalysis((), contradiction="A resolved clue still requires a mine.")

        frontier = set().union(*(set(cells) for cells, _ in normalized)) if normalized else set()
        candidates: list[MinesweeperCandidateLookahead] = []
        unsupported: list[tuple[Cell, str]] = []
        for candidate in sorted(frontier):
            domain = {candidate}
            changed = True
            while changed:
                changed = False
                for cells, _ in normalized:
                    if domain.intersection(cells) and not cells.issubset(domain):
                        domain.update(cells)
                        changed = True
            neighbors = {
                (nr, nc)
                for nr in range(max(0, candidate[0] - 1), min(height, candidate[0] + 2))
                for nc in range(max(0, candidate[1] - 1), min(width, candidate[1] + 2))
                if (nr, nc) != candidate and rows[nr][nc] == "?"
            }
            domain.update(neighbors)
            # Neighbor cells may themselves participate in another visible clue.
            # Close over every such constraint before enumerating assignments.
            changed = True
            while changed:
                changed = False
                for cells, _ in normalized:
                    if domain.intersection(cells) and not cells.issubset(domain):
                        domain.update(cells)
                        changed = True
            if len(domain) > self.max_component_cells:
                unsupported.append((candidate, f"Lookahead domain has {len(domain)} cells; limit is {self.max_component_cells}."))
                continue

            ordered = tuple(sorted(domain))
            positions = {cell: index for index, cell in enumerate(ordered)}
            local_constraints = [
                (tuple(positions[cell] for cell in cells), count)
                for cells, count in normalized if cells.issubset(domain)
            ]
            frequencies: dict[str, int] = {}
            total = 0
            for mask in range(1 << len(ordered)):
                if any(sum((mask >> index) & 1 for index in indices) != count for indices, count in local_constraints):
                    continue
                total += 1
                is_mine = bool((mask >> positions[candidate]) & 1)
                if is_mine:
                    label = "MINE_HIT"
                else:
                    adjacent_mines = sum(
                        1 for cell in neighbors if (mask >> positions[cell]) & 1
                    ) + sum(
                        1 for cell in flagged
                        if max(abs(cell[0] - candidate[0]), abs(cell[1] - candidate[1])) == 1
                    )
                    label = f"SAFE_CLUE_{adjacent_mines}"
                frequencies[label] = frequencies.get(label, 0) + 1
            if total == 0:
                return MinesweeperLookaheadAnalysis((), contradiction="No assignment satisfies the visible clue constraints.")

            outcome_records: list[MinesweeperScenarioOutcome] = []
            scenario_outcomes: list[ScenarioOutcome] = []
            expected_deductions = 0.0
            for label, count in sorted(frequencies.items()):
                safe_count = mine_count = 0
                if label.startswith("SAFE_CLUE_"):
                    clue = int(label.rsplit("_", 1)[1])
                    hypothetical = [list(row) for row in rows]
                    hypothetical[candidate[0]][candidate[1]] = str(clue)
                    followup = self.reasoner.analyze(tuple("".join(row) for row in hypothetical))
                    if followup.contradiction:
                        return MinesweeperLookaheadAnalysis((), contradiction="A simulated clue produced inconsistent follow-up constraints.")
                    safe_count = sum(cell != candidate for cell in followup.safe_cells)
                    mine_count = sum(cell != candidate for cell in followup.mine_cells)
                    scenario_outcomes.append(ScenarioOutcome(
                        label, f"{count}/{total} visible-constraint-consistent assignments produce clue {clue}",
                        (
                            _pattern("REVEALED_SAFE", _cell_label(candidate)),
                            _pattern(label, _cell_label(candidate)),
                        ),
                        (_pattern("HIDDEN_CELL", _cell_label(candidate)),),
                    ))
                else:
                    scenario_outcomes.append(ScenarioOutcome(
                        label, f"{count}/{total} visible-constraint-consistent assignments place a mine here",
                        (_pattern("MINE_HIT", _cell_label(candidate)),),
                        (_pattern("HIDDEN_CELL", _cell_label(candidate)),),
                    ))
                probability = count / total
                expected_deductions += probability * (safe_count + mine_count)
                outcome_records.append(MinesweeperScenarioOutcome(
                    label, count, total, probability, safe_count, mine_count
                ))

            initial = ScenarioState.from_patterns(
                tuple(_pattern("HIDDEN_CELL", _cell_label(cell)) for cell in sorted(hidden))
            )
            action = ScenarioAction(
                f"REVEAL_{_cell_label(candidate)}",
                (_pattern("HIDDEN_CELL", _cell_label(candidate)),),
                tuple(scenario_outcomes),
            )
            run = self.scenario_reasoner.simulate(
                initial, (action,), max_depth=1,
                max_scenarios=len(scenario_outcomes) + 1,
            )
            mine_assignments = frequencies.get("MINE_HIT", 0)
            candidates.append(MinesweeperCandidateLookahead(
                candidate, mine_assignments / total, expected_deductions,
                tuple(outcome_records), run,
            ))

        return MinesweeperLookaheadAnalysis(tuple(candidates), tuple(unsupported))


def _cell_label(cell: Cell) -> str:
    return f"R{cell[0]}_C{cell[1]}"


def _pattern(predicate: str, cell: str) -> PlanningPattern:
    return PlanningPattern(predicate, (("SUBJECT", "BOARD"), ("OBJECT", cell)))
