"""Side-view block sandbox for browser-based open-ended exploration.

The adapter owns the world and exposes only the visible viewport, inventory,
and currently legal actions. It has no score, reward, goal, or win/loss state.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass
from typing import Mapping

from eru.knowledge.core.scientific_environment import EnvironmentExperimentResult

_ENVIRONMENT_ID = "eru.object-world.sideview-sandbox.v1"
EMPTY = " "
GRASS, DIRT, STONE, WOOD, LEAVES, WATER = "G", "D", "S", "T", "L", "W"
SOLID = {GRASS, DIRT, STONE, WOOD, LEAVES}
RESOURCE_FOR = {GRASS: "dirt", DIRT: "dirt", STONE: "stone", WOOD: "wood", LEAVES: "leaves"}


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
        self._object_ids: list[list[str | None]] = [
            [None for _ in range(self.width)] for _ in range(self.height)
        ]
        self._next_object_id = 1
        for object_y in range(self.height):
            for object_x in range(self.width):
                if self._tiles[object_y][object_x] != EMPTY:
                    self._object_ids[object_y][object_x] = self._new_object_id()
        self._agent_x = 8
        self._agent_y = self._surface_y(8) - 1
        # Clear a vertical spawn gap if a generated tree overlaps the starting column.
        for spawn_y in range(self._agent_y + 1):
            self._tiles[spawn_y][self._agent_x] = EMPTY
            self._object_ids[spawn_y][self._agent_x] = None
        self._inventory = {"dirt": 0, "stone": 0, "wood": 0, "leaves": 0}
        self._discovered: set[tuple[int, int]] = set()
        self._steps = 0
        self.history: list[SideViewTransition] = []
        self._mark_visible()

    @property
    def is_terminal(self) -> bool:
        return False

    def _new_object_id(self) -> str:
        object_id = f"block-{self._next_object_id}"
        self._next_object_id += 1
        return object_id

    def _apply_gravity(self) -> None:
        # The player falls through empty cells until supported by terrain or water.
        while (
            self._agent_y + 1 < self.height
            and self._tiles[self._agent_y + 1][self._agent_x] == EMPTY
        ):
            self._agent_y += 1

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

    @staticmethod
    def _visible_tile(tile: str) -> str:
        # The generic observation contract requires non-empty values.
        return "EMPTY" if tile == EMPTY else tile

    def observe(self) -> Mapping[str, str]:
        left, top, rows = self._viewport()
        inv = ",".join(f"{key}:{self._inventory[key]}" for key in sorted(self._inventory))
        return {
            "viewport": "/".join(rows),
            "camera_origin": f"{left},{top}",
            "agent_position": f"{self._agent_x},{self._agent_y}",
            "agent_x": str(self._agent_x),
            "agent_y": str(self._agent_y),
            "adjacent_left_type": self._visible_tile(self._tiles[self._agent_y][self._agent_x - 1]) if self._agent_x > 0 else "EDGE",
            "adjacent_right_type": self._visible_tile(self._tiles[self._agent_y][self._agent_x + 1]) if self._agent_x + 1 < self.width else "EDGE",
            "adjacent_up_type": self._visible_tile(self._tiles[self._agent_y - 1][self._agent_x]) if self._agent_y > 0 else "EDGE",
            "adjacent_down_type": self._visible_tile(self._tiles[self._agent_y + 1][self._agent_x]) if self._agent_y + 1 < self.height else "EDGE",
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
        supported = y + 1 < self.height and self._tiles[y + 1][x] in SOLID | {WATER}
        if supported and y > 0 and self._tiles[y - 1][x] not in SOLID | {WATER}:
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
        # Retain both absolute coordinates and the target's player-relative
        # position so repeated relations can be compared across locations.
        direction = action.split(":", 1)[1] if ":" in action else None
        offsets = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}
        if direction in offsets:
            dx, dy = offsets[direction]
            target_x, target_y = self._agent_x + dx, self._agent_y + dy
            before.update({
                "target_x": str(target_x), "target_y": str(target_y),
                "target_relative_x": str(dx), "target_relative_y": str(dy),
                "target_tile": self._visible_tile(self._tiles[target_y][target_x]),
                "target_object_id": self._object_ids[target_y][target_x] or "EMPTY",
                "target_relation": {
                    "left": "LEFT_OF_PLAYER", "right": "RIGHT_OF_PLAYER",
                    "up": "ABOVE_PLAYER", "down": "BELOW_PLAYER",
                }[direction],
            })
            # This projection intentionally excludes absolute coordinates and
            # unique object IDs. Those remain in the raw observation above, but
            # reusable learning compares the material and spatial relation.
            before["learning_features"] = json.dumps({
                "target_relative_x": str(dx),
                "target_relative_y": str(dy),
                "target_tile": self._tiles[target_y][target_x],
                "target_relation": before["target_relation"],
            }, sort_keys=True, separators=(",", ":"))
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
            removed_id = self._object_ids[ty][tx]
            self._tiles[ty][tx] = EMPTY
            self._object_ids[ty][tx] = None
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
            placed_id = self._new_object_id()
            self._object_ids[ty][tx] = placed_id
            outcome = f"PLACED_{resource.upper()}"
        # Resolve falling after digging away support or stepping off a ledge.
        # A jump is an upward impulse; do not cancel it in the same transition.
        if action != "jump":
            self._apply_gravity()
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
            "objects": [
                {"id": self._object_ids[y][x], "type": self._tiles[y][x],
                 "x": x, "y": y}
                for y in range(top, top + self.VIEW_HEIGHT)
                for x in range(left, left + self.VIEW_WIDTH)
                if self._tiles[y][x] != EMPTY and self._object_ids[y][x] is not None
            ],
            "inventory": dict(self._inventory),
            "step": self._steps,
            "discovered_cells": len(self._discovered),
            "actions": list(self.available_actions()),
            "history": [
                {"step": item.step, "action": item.action, "outcome": item.outcome}
                for item in self.history[-80:]
            ],
        }


class SideViewWorldObservationAdapter:
    """Expose stable, coordinate-addressed terrain observations to WorldModel.

    The raw viewport, camera origin, and agent coordinates are interface state:
    they change during ordinary movement and should not become world-change
    investigations. This projection reports only discovered terrain cells.
    A newly visible cell is a first observation; only a later change to that
    same world coordinate is an INVESTIGATE_CHANGE opportunity.
    """

    def __init__(self, environment: SideViewSandbox) -> None:
        if not isinstance(environment, SideViewSandbox):
            raise TypeError("environment must be a SideViewSandbox")
        self.environment = environment
        self.environment_id = environment.environment_id

    def observe(self) -> Mapping[str, str]:
        rendered = self.environment.render_data()
        left = int(rendered["left"])
        top = int(rendered["top"])
        values: dict[str, str] = {}
        for row_index, row in enumerate(rendered["rows"]):
            for column_index, tile in enumerate(row):
                # Unknown cells and the moving agent marker are not terrain facts.
                if tile in {"?", "@"}:
                    continue
                x = left + column_index
                y = top + row_index
                values[f"tile:{x}:{y}"] = (
                    "EMPTY" if tile == EMPTY else tile
                )
        return values


class CuriosityPolicy:
    """Inspectable frontier-seeking baseline with movement and interaction memory.

    Horizontal exploration is tracked by world column, not a guessed post-move
    coordinate: gravity can change the player's y-coordinate after a move.
    The policy keeps moving in its current direction through explored terrain,
    reverses only when that direction is unavailable, and treats digging below
    the player as a last resort so curiosity does not create needless pits.
    This remains a heuristic, not learned understanding or general planning.
    """

    def __init__(self) -> None:
        self.visited_positions: set[tuple[int, int]] = set()
        self.position_visits: dict[tuple[int, int], int] = {}
        self.visited_columns: set[int] = set()
        self.column_visits: dict[int, int] = {}
        self.tried_interactions: set[tuple[str, str, str]] = set()
        self.tried_transitions: set[tuple[int, int, str]] = set()
        self.previous_position: tuple[int, int] | None = None
        self.last_position: tuple[int, int] | None = None
        self.last_action: str | None = None
        self.preferred_direction = "right"
        self.last_decision: dict[str, str] = {}

    def __call__(self, state: Mapping[str, str], actions: tuple[str, ...]) -> str | None:
        if not actions:
            return None
        try:
            x_text, y_text = state["agent_position"].split(",", 1)
            x, y = int(x_text), int(y_text)
        except (KeyError, ValueError):
            x, y = -1, -1
        current = (x, y)

        # Reconcile the previous action with the actual position after gravity.
        # This records where movement really ended, rather than assuming y stayed
        # constant when the player crossed uneven ground.
        if self.last_position is not None and self.last_action in {"move:left", "move:right"}:
            old_x = self.last_position[0]
            if x != old_x:
                self.tried_transitions.add((old_x, x, self.last_action))
                self.preferred_direction = "right" if x > old_x else "left"

        self.visited_positions.add(current)
        self.position_visits[current] = self.position_visits.get(current, 0) + 1
        self.visited_columns.add(x)
        self.column_visits[x] = self.column_visits.get(x, 0) + 1

        directions = {
            "left": (-1, 0), "right": (1, 0),
            "up": (0, -1), "down": (0, 1),
        }
        scored: list[tuple[tuple[int, int, int, int, str], str, str, tuple[int, int] | None]] = []
        for action in actions:
            parts = action.split(":")
            if len(parts) == 2 and parts[0] in {"mine", "chop", "place"}:
                kind, direction = parts
                dx, dy = directions[direction]
                target = (x + dx, y + dy)
                tile_type = state.get(f"adjacent_{direction}_type", "UNKNOWN")
                interaction_key = (kind, direction, tile_type)
                already_tried = interaction_key in self.tried_interactions

                if kind == "place":
                    priority = 5
                    explanation = "Placing a block does not reveal a new area, so it is low priority."
                elif direction == "down":
                    # Mining below the player changes the terrain underfoot and
                    # can create a pit. Do not do this merely to collect novelty.
                    priority = 5 if not already_tried else 6
                    explanation = "Mining below the player can create a pit; defer it unless there is a specific reason."
                elif direction in {"left", "right"} and kind in {"mine", "chop"}:
                    blocked_direction = f"move:{direction}" not in actions
                    is_preferred_direction = direction == self.preferred_direction
                    if blocked_direction and is_preferred_direction and not already_tried:
                        # Preserve the current sweep: clear a mineable obstacle
                        # ahead before reversing into an already explored column.
                        priority = 0
                        explanation = f"Clear the {tile_type} obstacle {direction} to continue the current unexplored frontier."
                    elif blocked_direction and not already_tried:
                        priority = 2
                        explanation = f"Investigate the {tile_type} obstacle {direction} after checking the preferred exploration route."
                    elif already_tried:
                        priority = 4
                        explanation = f"This {kind} interaction with {tile_type} {direction} has already been tried."
                    else:
                        priority = 3
                        explanation = f"Investigate the {tile_type} {direction} only after available routes."
                else:
                    priority = 3 if not already_tried else 4
                    explanation = (
                        f"Investigate {kind} on {tile_type} {direction} of the player."
                        if not already_tried else
                        f"This {kind} interaction with {tile_type} {direction} has already been tried."
                    )
                score = (priority, 0, 0, 0, action)
                destination = None

            elif action in {"move:left", "move:right", "jump", "drop"}:
                if action.startswith("move:"):
                    direction = parts[1]
                    dx, dy = directions[direction]
                    target_column = x + dx
                    visits = self.column_visits.get(target_column, 0)
                    column_is_new = target_column not in self.visited_columns
                    direction_penalty = 0 if direction == self.preferred_direction else 1
                    movement_priority = 0 if column_is_new else 2
                    transition_seen = (x, target_column, action) in self.tried_transitions
                    reverse_penalty = (
                        1 if direction != self.preferred_direction else 0
                    )
                    # Preserve the active sweep before preferring a novel
                    # transition. Otherwise a previously used forward edge can
                    # make the policy reverse into the previous column, then
                    # reverse again on the following step (a two-column bounce).
                    score = (
                        movement_priority,
                        direction_penalty,
                        visits,
                        reverse_penalty + (2 if transition_seen else 0),
                        action,
                    )
                    explanation = (
                        f"Explore unvisited world column {target_column}."
                        if column_is_new else
                        f"Continue the {direction}ward sweep through an already visited column."
                    )
                    if transition_seen:
                        explanation += " This horizontal transition has occurred before."
                    destination = (target_column, y)
                else:
                    target = (x, y + (-1 if action == "jump" else 1))
                    visits = self.position_visits.get(target, 0)
                    # If the active horizontal route is blocked, jumping is
                    # a continuation of that route, not a detour. Prefer it
                    # over reversing into explored terrain. Interactions
                    # that clear a preferred-direction obstacle retain their
                    # higher priority (0).
                    can_continue_horizontally = f"move:{self.preferred_direction}" in actions
                    jump_continues_frontier = (
                        action == "jump" and not can_continue_horizontally
                    )
                    priority = 1 if jump_continues_frontier else 4
                    score = (priority, visits, 0, 0, action)
                    explanation = (
                        "Jump to continue the preferred horizontal exploration route."
                        if jump_continues_frontier else
                        "Vertical movement is secondary to exploring the horizontal world."
                    )
                    destination = target
            else:
                score = (6, 0, 0, 0, action)
                explanation = "No exploration value has been identified for this action."
                destination = None
            scored.append((score, action, explanation, destination))

        _, selected, explanation, destination = min(scored, key=lambda item: item[0])
        if selected.startswith(("mine:", "chop:", "place:")):
            kind, direction = selected.split(":")
            tile_type = state.get(f"adjacent_{direction}_type", "UNKNOWN")
            self.tried_interactions.add((kind, direction, tile_type))

        self.last_decision = {
            "action": selected,
            "reason": (
                f"Frontier policy selected {selected}. {explanation} "
                "This is a novelty-seeking heuristic, not proof of learned understanding."
            ),
        }
        self.previous_position = current
        self.last_position = current
        self.last_action = selected
        return selected
