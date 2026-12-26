"""Side-view block sandbox for browser-based open-ended exploration.

The adapter owns the world and exposes only the visible viewport, inventory,
and currently legal actions. It has no score, reward, goal, or win/loss state.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Mapping

from eru.knowledge.core.scientific_environment import EnvironmentExperimentResult

_ENVIRONMENT_ID = "eru.object-world.sideview-sandbox.v1"
EMPTY = " "
GRASS, DIRT, STONE, WOOD, LEAVES, WATER = "G", "D", "S", "T", "L", "W"
SOLID = {GRASS, DIRT, STONE, WOOD, LEAVES}
RESOURCE_FOR = {DIRT: "dirt", STONE: "stone", WOOD: "wood", LEAVES: "leaves"}


@dataclass(frozen=True)
class SideViewTransition:
    step: int
    action: str
    outcome: str
    before: tuple[tuple[str, str], ...]
    after: tuple[tuple[str, str], ...]


class SideViewSandbox:
    """Small deterministic side-view world with mining, trees, water and building."""

    environment_id = _ENVIRONMENT_ID
    VIEW_WIDTH = 25
    VIEW_HEIGHT = 15

    def __init__(self, seed: int = 17) -> None:
        self.seed = int(seed)
        self.width, self.height = 72, 24
        self._rng = random.Random(self.seed)
        self._tiles = [[EMPTY for _ in range(self.width)] for _ in range(self.height)]
        self._generate_world()
        self._agent_x = 8
        self._agent_y = self._surface_y(8) - 1
        # Clear a vertical spawn gap if a generated tree overlaps the starting column.
        for spawn_y in range(self._agent_y + 1):
            self._tiles[spawn_y][self._agent_x] = EMPTY
        self._inventory = {"dirt": 0, "stone": 0, "wood": 0, "leaves": 0}
        self._discovered: set[tuple[int, int]] = set()
        self._steps = 0
        self.history: list[SideViewTransition] = []
        self._mark_visible()

    @property
    def is_terminal(self) -> bool:
        return False

    def _surface_y(self, x: int) -> int:
        return next((y for y in range(self.height) if self._tiles[y][x] in {GRASS, WATER}), self.height - 1)

    def _generate_world(self) -> None:
        surface = 13
        heights = []
        for x in range(self.width):
            if x and x % 5 == 0:
                surface += self._rng.choice((-1, 0, 0, 1))
            surface = max(9, min(16, surface))
            heights.append(surface)
            self._tiles[surface][x] = GRASS
            for y in range(surface + 1, self.height):
                self._tiles[y][x] = DIRT if y < surface + 4 else STONE
            if 5 < x < self.width - 5 and self._rng.random() < 0.075:
                # Small cave pockets are real empty spaces inside the terrain.
                cy = self._rng.randint(surface + 5, min(self.height - 3, surface + 8))
                self._tiles[cy][x] = EMPTY
        for x in range(3, self.width - 3):
            if self._tiles[heights[x]][x] == GRASS and self._rng.random() < 0.11:
                trunk_h = self._rng.randint(2, 4)
                for offset in range(1, trunk_h + 1):
                    y = heights[x] - offset
                    if y >= 1:
                        self._tiles[y][x] = WOOD
                top = heights[x] - trunk_h
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        xx, yy = x + dx, top + dy
                        if 0 <= xx < self.width and 0 <= yy < self.height and self._tiles[yy][xx] == EMPTY:
                            self._tiles[yy][xx] = LEAVES
        # A shallow pond interrupts the surface in one deterministic region.
        pond_x = 34 + (self.seed % 5)
        for x in range(pond_x, pond_x + 4):
            y = heights[x]
            self._tiles[y][x] = WATER
            if y + 1 < self.height:
                self._tiles[y + 1][x] = WATER

    def _mark_visible(self) -> None:
        left = max(0, min(self.width - self.VIEW_WIDTH, self._agent_x - self.VIEW_WIDTH // 2))
        top = max(0, min(self.height - self.VIEW_HEIGHT, self._agent_y - self.VIEW_HEIGHT // 2))
        for y in range(top, top + self.VIEW_HEIGHT):
            for x in range(left, left + self.VIEW_WIDTH):
                self._discovered.add((x, y))

    def _viewport(self) -> tuple[int, int, list[str]]:
        left = max(0, min(self.width - self.VIEW_WIDTH, self._agent_x - self.VIEW_WIDTH // 2))
        top = max(0, min(self.height - self.VIEW_HEIGHT, self._agent_y - self.VIEW_HEIGHT // 2))
        rows = []
        for y in range(top, top + self.VIEW_HEIGHT):
            row = []
            for x in range(left, left + self.VIEW_WIDTH):
                if (x, y) not in self._discovered:
                    row.append("?")
                elif (x, y) == (self._agent_x, self._agent_y):
                    row.append("@")
                else:
                    row.append(self._tiles[y][x])
            rows.append("".join(row))
        return left, top, rows

    def observe(self) -> Mapping[str, str]:
        left, top, rows = self._viewport()
        inv = ",".join(f"{key}:{self._inventory[key]}" for key in sorted(self._inventory))
        return {
            "viewport": "/".join(rows),
            "camera_origin": f"{left},{top}",
            "agent_position": f"{self._agent_x},{self._agent_y}",
            "inventory": inv,
            "discovered_cells": str(len(self._discovered)),
        }

    def available_actions(self) -> tuple[str, ...]:
        actions: list[str] = []
        x, y = self._agent_x, self._agent_y
        if x > 0 and self._tiles[y][x - 1] not in SOLID | {WATER}:
            actions.append("move:left")
        if x < self.width - 1 and self._tiles[y][x + 1] not in SOLID | {WATER}:
            actions.append("move:right")
        if y > 0 and self._tiles[y - 1][x] not in SOLID | {WATER}:
            actions.append("jump")
        for direction, (dx, dy) in (("left", (-1, 0)), ("right", (1, 0)), ("up", (0, -1)), ("down", (0, 1))):
            tx, ty = x + dx, y + dy
            if 0 <= tx < self.width and 0 <= ty < self.height and self._tiles[ty][tx] in RESOURCE_FOR:
                actions.append(f"mine:{direction}")
            if 0 <= tx < self.width and 0 <= ty < self.height and self._tiles[ty][tx] == WOOD:
                actions.append(f"chop:{direction}")
        if y + 1 < self.height and self._tiles[y + 1][x] not in SOLID | {WATER}:
            actions.append("drop")
        for direction, (dx, dy) in (("left", (-1, 0)), ("right", (1, 0)), ("up", (0, -1)), ("down", (0, 1))):
            tx, ty = x + dx, y + dy
            if (0 <= tx < self.width and 0 <= ty < self.height and self._tiles[ty][tx] == EMPTY
                    and self._inventory["dirt"] + self._inventory["stone"] + self._inventory["wood"] > 0):
                actions.append(f"place:{direction}")
        return tuple(actions)

    def execute_action(self, action: str) -> EnvironmentExperimentResult:
        before = dict(self.observe())
        legal = self.available_actions()
        if action not in legal:
            raise ValueError(f"action is not currently available: {action}")
        outcome = "NO_CHANGE"
        x, y = self._agent_x, self._agent_y
        if action == "move:left":
            self._agent_x -= 1
            outcome = "MOVED_LEFT"
        elif action == "move:right":
            self._agent_x += 1
            outcome = "MOVED_RIGHT"
        elif action == "jump":
            self._agent_y -= 1
            outcome = "JUMPED_UP"
        elif action == "drop":
            self._agent_y += 1
            outcome = "DROPPED_DOWN"
        elif action.startswith(("mine:", "chop:")):
            direction = action.split(":", 1)[1]
            dx, dy = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}[direction]
            tx, ty = x + dx, y + dy
            tile = self._tiles[ty][tx]
            resource = "wood" if tile == WOOD else RESOURCE_FOR[tile]
            self._inventory[resource] += 1
            self._tiles[ty][tx] = EMPTY
            outcome = f"COLLECTED_{resource.upper()}"
        elif action.startswith("place:"):
            direction = action.split(":", 1)[1]
            dx, dy = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}[direction]
            tx, ty = x + dx, y + dy
            resource = next((name for name in ("dirt", "stone", "wood") if self._inventory[name] > 0), None)
            if resource is None:
                raise ValueError("no placeable blocks in inventory")
            self._inventory[resource] -= 1
            self._tiles[ty][tx] = {"dirt": DIRT, "stone": STONE, "wood": WOOD}[resource]
            outcome = f"PLACED_{resource.upper()}"
        self._steps += 1
        self._mark_visible()
        after = dict(self.observe())
        self.history.append(SideViewTransition(
            self._steps, action, outcome, tuple(sorted(before.items())), tuple(sorted(after.items()))
        ))
        return EnvironmentExperimentResult(
            self.environment_id, before, outcome, f"sideview-step:{self._steps}"
        )

    def render_data(self) -> dict:
        left, top, rows = self._viewport()
        return {
            "rows": rows, "left": left, "top": top,
            "agent": {"x": self._agent_x, "y": self._agent_y},
            "inventory": dict(self._inventory),
            "step": self._steps,
            "discovered_cells": len(self._discovered),
            "actions": list(self.available_actions()),
            "history": [
                {"step": item.step, "action": item.action, "outcome": item.outcome}
                for item in self.history[-80:]
            ],
        }


class CuriosityPolicy:
    """Novelty-seeking baseline that explores new cells and interactions.

    This is deliberately inspectable: it remembers visited positions and
    interaction targets, prefers an untried visible interaction, then moves
    into an unvisited cell. It does not claim to understand object meanings.
    """

    def __init__(self) -> None:
        self.visited_positions: set[tuple[int, int]] = set()
        self.tried_interactions: set[tuple[int, int, str]] = set()
        self.last_action: str | None = None
        self.last_decision: dict[str, str] = {}

    def __call__(self, state: Mapping[str, str], actions: tuple[str, ...]) -> str | None:
        if not actions:
            return None
        try:
            x_text, y_text = state["agent_position"].split(",", 1)
            x, y = int(x_text), int(y_text)
        except (KeyError, ValueError):
            x, y = -1, -1
        self.visited_positions.add((x, y))
        directions = {
            "left": (-1, 0), "right": (1, 0),
            "up": (0, -1), "down": (0, 1),
        }
        scored: list[tuple[tuple[int, int, str], str, str]] = []
        for action in actions:
            parts = action.split(":")
            if len(parts) == 2 and parts[0] in {"mine", "chop", "place"}:
                dx, dy = directions[parts[1]]
                target = (x + dx, y + dy)
                interaction_key = (target[0], target[1], action.split(":")[0])
                already_tried = interaction_key in self.tried_interactions
                # A new interaction is more informative than revisiting a cell.
                priority = 0 if not already_tried else 3
                score = (priority, 0, action)
                explanation = (
                    f"Investigate a currently reachable object at {target}; "
                    "this interaction has not been tried before."
                    if not already_tried else
                    f"This interaction at {target} has already been tried; prefer a new observation."
                )
            elif action in {"move:left", "move:right"}:
                direction = action.split(":")[1]
                dx, dy = directions[direction]
                target = (x + dx, y + dy)
                visited = target in self.visited_positions
                reversing = (
                    (self.last_action == "move:left" and direction == "right")
                    or (self.last_action == "move:right" and direction == "left")
                )
                priority = 1 if not visited else 4
                score = (priority, 1 if reversing else 0, action)
                explanation = (
                    f"Explore unvisited position {target}."
                    if not visited else
                    f"Position {target} has already been visited."
                )
            elif action in {"jump", "drop"}:
                target = (x, y - 1 if action == "jump" else y + 1)
                visited = target in self.visited_positions
                score = (1 if not visited else 4, 0, action)
                explanation = (
                    f"Explore unvisited vertical position {target}."
                    if not visited else f"Vertical position {target} has already been visited."
                )
            else:
                score = (5, 0, action)
                explanation = "This action is legal but offers no currently identified novelty."
            scored.append((score, action, explanation))

        _, selected, explanation = min(scored, key=lambda item: item[0])
        if selected.startswith(("mine:", "chop:", "place:")):
            direction = selected.split(":")[1]
            dx, dy = directions[direction]
            self.tried_interactions.add((x + dx, y + dy, selected.split(":")[0]))
        self.last_decision = {
            "action": selected,
            "reason": (
                f"Curiosity heuristic selected {selected}. {explanation} "
                "This is a novelty-seeking strategy, not proof of learned understanding."
            ),
        }
        self.last_action = selected
        return selected
