"""Small partially observable grid-world benchmark for interactive learning.

The adapter exposes local terrain and legal movement attempts, but never the
full layout or coordinates. The evaluator keeps held-out observations outside
the training ledger and reports UNKNOWN/AMBIGUOUS separately from accuracy.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from eru.knowledge.core.interactive_scientific_exploration import (
    InteractiveScientificExplorationReport,
    InteractiveScientificExplorationSession,
)
from eru.knowledge.core.scientific_environment import (
    ActionAuthorizationError,
    EnvironmentExperimentResult,
)
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle
from eru.knowledge.core.symbolic_action_outcome_models import (
    ActionOutcomeModel,
    SymbolicActionOutcomeModeler,
    SymbolicPredictionEngine,
    UNKNOWN,
)

DIRECTIONS = ("north", "east", "south", "west")
_DELTAS = {
    "north": (-1, 0),
    "east": (0, 1),
    "south": (1, 0),
    "west": (0, -1),
}
_ENVIRONMENT_ID = "eru.grid-world.v1"


class GridWorldAdapter:
    """A live grid world exposing only the current cell's four neighbors."""

    environment_id = _ENVIRONMENT_ID

    def __init__(
        self,
        layout: tuple[str, ...],
        *,
        start: tuple[int, int] = (0, 0),
    ) -> None:
        if not layout or not layout[0] or any(len(row) != len(layout[0]) for row in layout):
            raise ValueError("layout must be a non-empty rectangular grid")
        if any(set(row) - {"#", ".", "G"} for row in layout):
            raise ValueError("layout cells must be wall '#', floor '.', or goal 'G'")
        if sum(row.count("G") for row in layout) != 1:
            raise ValueError("layout must contain exactly one goal")
        self._layout = tuple(layout)
        self._height = len(layout)
        self._width = len(layout[0])
        self._position = tuple(start)
        if not self._inside(*self._position) or self._tile(*self._position) == "#":
            raise ValueError("start must be inside the grid and not a wall")
        self._steps = 0

    @property
    def is_terminal(self) -> bool:
        return self._tile(*self._position) == "G"

    def observe(self) -> dict[str, str]:
        """Return local neighbor categories; no coordinates or global map."""
        row, col = self._position
        visible = {"current": "GOAL" if self.is_terminal else "FLOOR"}
        for direction, (dr, dc) in _DELTAS.items():
            tile = self._tile(row + dr, col + dc)
            visible[f"{direction}_neighbor"] = (
                "WALL" if tile == "#" else "GOAL" if tile == "G" else "OPEN"
            )
        return visible

    def available_actions(self) -> tuple[str, ...]:
        # Attempting to move into a wall is a legal, observable experiment.
        return () if self.is_terminal else DIRECTIONS

    def execute_action(self, action: str) -> EnvironmentExperimentResult:
        if action not in self.available_actions():
            raise ValueError("action is not currently legal")
        before = self.observe()
        dr, dc = _DELTAS[action]
        row, col = self._position
        target = (row + dr, col + dc)
        tile = self._tile(*target)
        if tile == "#":
            outcome = "BLOCKED"
        else:
            self._position = target
            outcome = "REACHED_GOAL" if tile == "G" else "MOVED"
        self._steps += 1
        return EnvironmentExperimentResult(
            self.environment_id, before, outcome, "grid-world-visible-transition"
        )

    def _inside(self, row: int, col: int) -> bool:
        return 0 <= row < self._height and 0 <= col < self._width

    def _tile(self, row: int, col: int) -> str:
        if not self._inside(row, col):
            return "#"
        return self._layout[row][col]


@dataclass(frozen=True)
class GridWorldTrainingReport:
    cycle: ScientificLearningCycle
    episodes: tuple[InteractiveScientificExplorationReport, ...]
    models: tuple[ActionOutcomeModel, ...]


@dataclass(frozen=True)
class GridWorldPredictionCase:
    state_before: tuple[tuple[str, str], ...]
    action: str
    predicted_outcome: str
    actual_outcome: str
    status: str
    model_ids: tuple[str, ...]


@dataclass(frozen=True)
class GridWorldEvaluationReport:
    cases: tuple[GridWorldPredictionCase, ...]
    correct: int
    incorrect: int
    unknown: int
    ambiguous: int

    @property
    def determinate(self) -> int:
        return self.correct + self.incorrect

    @property
    def accuracy(self) -> float | None:
        return self.correct / self.determinate if self.determinate else None

    @property
    def coverage(self) -> float:
        return self.determinate / len(self.cases) if self.cases else 0.0


class GridWorldBenchmark:
    """Train on supplied layouts, then score without learning from held-out play."""

    def __init__(self, *, cycle: ScientificLearningCycle | None = None) -> None:
        self.cycle = cycle or ScientificLearningCycle()

    def train(
        self,
        layouts: tuple[tuple[str, ...], ...],
        *,
        max_actions_per_layout: int = 80,
        action_guard: Callable[[str, dict[str, str]], bool] | None = None,
    ) -> GridWorldTrainingReport:
        if action_guard is None:
            raise ActionAuthorizationError("grid-world training requires an action guard")
        if not callable(action_guard):
            raise TypeError("action_guard must be callable")
        if not layouts:
            raise ValueError("at least one training layout is required")
        episodes = []
        for index, layout in enumerate(layouts):
            adapter = GridWorldAdapter(layout)
            direction_index = [index]

            def sweep_policy(state, actions):
                action = actions[direction_index[0] % len(actions)]
                direction_index[0] += 1
                return action

            episodes.append(
                InteractiveScientificExplorationSession(
                    self.cycle, adapter, action_policy=sweep_policy,
                    action_guard=action_guard,
                ).run(max_actions=max_actions_per_layout)
            )
        models = SymbolicActionOutcomeModeler(self.cycle.learning).generate()
        return GridWorldTrainingReport(self.cycle, tuple(episodes), models)

    def evaluate(
        self,
        adapter: GridWorldAdapter,
        models: tuple[ActionOutcomeModel, ...],
        *,
        max_actions: int = 80,
        action_guard: Callable[[str, dict[str, str]], bool] | None = None,
    ) -> GridWorldEvaluationReport:
        if isinstance(max_actions, bool) or not isinstance(max_actions, int) or max_actions < 1:
            raise ValueError("max_actions must be a positive integer")
        engine = SymbolicPredictionEngine()
        cases = []
        correct = incorrect = unknown = ambiguous = 0
        action_index = 0

        for _ in range(max_actions):
            state = adapter.observe()
            if adapter.is_terminal:
                break
            actions = adapter.available_actions()
            if not actions:
                break
            action = actions[action_index % len(actions)]
            action_index += 1
            predictions = [
                engine.predict(model, adapter.environment_id, state, action)
                for model in models
                if model.environment_id == adapter.environment_id and model.action == action
            ]
            concrete = [item for item in predictions if item.outcome != UNKNOWN]
            outcomes = sorted({item.outcome for item in concrete})
            if action_guard is None:
                raise ActionAuthorizationError("grid-world evaluation requires an action guard")
            if not callable(action_guard):
                raise TypeError("action_guard must be callable")
            authorized = action_guard(action, dict(state))
            if not isinstance(authorized, bool):
                raise TypeError("action_guard must return a boolean")
            if not authorized:
                raise ActionAuthorizationError("agency action guard refused grid-world evaluation")
            if adapter.observe() != state:
                raise ValueError("grid-world state changed after action authorization")
            if action not in adapter.available_actions():
                raise ValueError("grid-world action is no longer legal after authorization")
            result = adapter.execute_action(action)
            if not outcomes:
                predicted, status = UNKNOWN, "UNKNOWN"
                unknown += 1
            elif len(outcomes) > 1:
                predicted, status = UNKNOWN, "AMBIGUOUS"
                ambiguous += 1
            else:
                predicted = outcomes[0]
                status = "CORRECT" if predicted == result.outcome else "INCORRECT"
                if status == "CORRECT":
                    correct += 1
                else:
                    incorrect += 1
            cases.append(GridWorldPredictionCase(
                tuple(sorted(state.items())), action, predicted, result.outcome,
                status, tuple(sorted({item.model_id for item in concrete})),
            ))

        return GridWorldEvaluationReport(
            tuple(cases), correct, incorrect, unknown, ambiguous
        )
