"""Small visible 2D object world for open-ended interaction experiments.

This is a toy environment adapter, not a goal-oriented game. It has no win,
loss, reward, score, or terminal state. The environment owns the transition
mechanics; the exploration session receives only visible state and legal
actions.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from eru.knowledge.core.scientific_environment import EnvironmentExperimentResult


_DELTAS = {
    "north": (-1, 0),
    "east": (0, 1),
    "south": (1, 0),
    "west": (0, -1),
}
_ENVIRONMENT_ID = "eru.object-world.open-exploration.v1"


@dataclass(frozen=True)
class ObjectWorldTransition:
    step: int
    state_before: tuple[tuple[str, str], ...]
    action: str
    outcome: str
    state_after: tuple[tuple[str, str], ...]


class ObjectWorldAdapter:
    """A fully visible 4x4 world containing an agent, crate, lever, and lamp."""

    environment_id = _ENVIRONMENT_ID
    HEIGHT = 4
    WIDTH = 4

    def __init__(self) -> None:
        self._agent = (1, 1)
        self._crate = (1, 2)
        self._lever = (2, 1)
        self._lamp_on = False
        self._steps = 0
        self.history: list[ObjectWorldTransition] = []

    @property
    def is_terminal(self) -> bool:
        # Deliberately endless: this environment has no win/lose condition.
        return False

    def observe(self) -> Mapping[str, str]:
        grid = [["." for _ in range(self.WIDTH)] for _ in range(self.HEIGHT)]
        crate_row, crate_col = self._crate
        lever_row, lever_col = self._lever
        agent_row, agent_col = self._agent
        grid[crate_row][crate_col] = "C"
        grid[lever_row][lever_col] = "V"
        grid[2][2] = "L" if self._lamp_on else "l"
        grid[agent_row][agent_col] = "A"
        return {
            "map": "/".join("".join(row) for row in grid),
            "agent_position": f"{agent_row},{agent_col}",
            "crate_position": f"{crate_row},{crate_col}",
            "lever_position": f"{lever_row},{lever_col}",
            "lamp_state": "ON" if self._lamp_on else "OFF",
        }

    def available_actions(self) -> tuple[str, ...]:
        actions = []
        row, col = self._agent
        for direction, (dr, dc) in _DELTAS.items():
            target = (row + dr, col + dc)
            if self._inside(target) and target not in {
                self._crate, self._lever, (2, 2)
            }:
                actions.append(f"move:{direction}")
            if target == self._crate:
                destination = (target[0] + dr, target[1] + dc)
                if self._inside(destination) and destination not in {
                    self._lever, (2, 2), self._agent
                }:
                    actions.append(f"push:crate:{direction}")
        if self._distance(self._agent, self._lever) == 1:
            actions.append("interact:lever")
        return tuple(actions)

    def execute_action(self, action: str) -> EnvironmentExperimentResult:
        before = dict(self.observe())
        if action not in self.available_actions():
            raise ValueError(f"action is not currently available: {action}")

        if action.startswith("move:"):
            direction = action.split(":", 1)[1]
            dr, dc = _DELTAS[direction]
            self._agent = (self._agent[0] + dr, self._agent[1] + dc)
            outcome = f"AGENT_MOVED_{direction.upper()}"
        elif action.startswith("push:crate:"):
            direction = action.rsplit(":", 1)[1]
            dr, dc = _DELTAS[direction]
            self._crate = (self._crate[0] + dr, self._crate[1] + dc)
            outcome = f"CRATE_MOVED_{direction.upper()}"
        elif action == "interact:lever":
            self._lamp_on = not self._lamp_on
            outcome = "LAMP_TURNED_ON" if self._lamp_on else "LAMP_TURNED_OFF"
        else:
            raise ValueError(f"unsupported action: {action}")

        self._steps += 1
        after = dict(self.observe())
        self.history.append(ObjectWorldTransition(
            self._steps,
            tuple(sorted(before.items())),
            action,
            outcome,
            tuple(sorted(after.items())),
        ))
        return EnvironmentExperimentResult(
            self.environment_id,
            before,
            outcome,
            f"object-world-step:{self._steps}",
        )

    def render(self) -> str:
        state = self.observe()
        rows = state["map"].split("/")
        legend = "A=you  C=crate  V=lever  l=lamp off  L=lamp on  .=empty"
        return "\n".join(rows) + "\n" + legend

    @classmethod
    def _inside(cls, position: tuple[int, int]) -> bool:
        row, col = position
        return 0 <= row < cls.HEIGHT and 0 <= col < cls.WIDTH

    @staticmethod
    def _distance(left: tuple[int, int], right: tuple[int, int]) -> int:
        return abs(left[0] - right[0]) + abs(left[1] - right[1])


class LeastTriedActionPolicy:
    """Transparent baseline: try currently available actions least often."""

    def __init__(self) -> None:
        self.action_counts: dict[str, int] = {}
        self.last_explanation = ""

    def __call__(self, state: Mapping[str, str], actions: tuple[str, ...]) -> str:
        del state  # This baseline deliberately uses action history, not world semantics.
        action = min(actions, key=lambda item: (self.action_counts.get(item, 0), actions.index(item)))
        count = self.action_counts.get(action, 0)
        self.action_counts[action] = count + 1
        self.last_explanation = (
            f"I chose {action} because I have tried it {count} time(s), "
            "which is fewer than or equal to the other available actions."
        )
        return action
