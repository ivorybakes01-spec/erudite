"""Conservative, observation-bounded local navigation for Minecraft.

Only explicitly observed support and clearance blocks are considered traversable.
The module also translates one approved route hop into camera-relative keys;
it is not a complete physics model or an autonomous movement loop.
"""
from __future__ import annotations

import json
import math
from math import floor
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from eru.runtime.minecraft_agent import MinecraftRawSnapshot


DEFAULT_PROFILE = (
    Path(__file__).resolve().parents[2]
    / "domains"
    / "minecraft"
    / "navigation.json"
)


class NavigationProfileError(ValueError):
    """Invalid declarative Minecraft navigation profile."""


@dataclass(frozen=True)
class MinecraftNavigationProfile:
    passable_blocks: frozenset[str]
    support_blocks: frozenset[str]
    hazard_blocks: frozenset[str]
    fluid_blocks: frozenset[str]

    @classmethod
    def load(cls, path: str | Path = DEFAULT_PROFILE) -> "MinecraftNavigationProfile":
        source = Path(path)
        try:
            payload = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise NavigationProfileError(f"cannot load navigation profile: {error}") from error
        if (
            not isinstance(payload, dict)
            or type(payload.get("schema_version")) is not int
            or payload.get("schema_version") != 1
        ):
            raise NavigationProfileError("unsupported navigation profile schema")
        allowed = {"schema_version", "passable_blocks", "support_blocks", "hazard_blocks", "fluid_blocks"}
        if set(payload) - allowed:
            raise NavigationProfileError(
                "unknown navigation profile fields: " + ", ".join(sorted(set(payload) - allowed))
            )
        parsed: dict[str, frozenset[str]] = {}
        for field in ("passable_blocks", "support_blocks", "hazard_blocks", "fluid_blocks"):
            values = payload.get(field)
            if not isinstance(values, list) or not all(
                isinstance(item, str) and item.startswith("minecraft:") for item in values
            ):
                raise NavigationProfileError(f"{field} must be a list of Minecraft block IDs")
            if len(values) != len(set(values)):
                raise NavigationProfileError(f"{field} contains duplicate block IDs")
            parsed[field] = frozenset(values)
        if parsed["passable_blocks"] & parsed["hazard_blocks"]:
            raise NavigationProfileError("a block cannot be both passable and hazardous")
        if parsed["passable_blocks"] & parsed["fluid_blocks"]:
            raise NavigationProfileError("fluid blocks cannot be classified as passable")
        if parsed["support_blocks"] & (
            parsed["passable_blocks"] | parsed["hazard_blocks"] | parsed["fluid_blocks"]
        ):
            raise NavigationProfileError("support blocks cannot be passable, hazardous, or fluid")
        return cls(**parsed)


@dataclass(frozen=True)
class MinecraftRoute:
    status: str
    start: tuple[int, int, int]
    destination: tuple[int, int, int]
    path: tuple[tuple[int, int, int], ...]
    expanded_cells: int
    snapshot_time_ms: int
    explanation: str


def find_local_route(
    snapshot: MinecraftRawSnapshot,
    destination: tuple[int, int, int],
    profile: MinecraftNavigationProfile,
    *,
    max_expanded_cells: int = 10_000,
) -> MinecraftRoute:
    """Find a shortest four-direction, same-height route inside the visible sample.

    Missing blocks are unknown, not air. The algorithm requires a confirmed
    solid support block and two explicitly observed passable blocks at each cell.
    """
    if not isinstance(snapshot, MinecraftRawSnapshot):
        raise TypeError("snapshot must be a validated MinecraftRawSnapshot")
    if not isinstance(destination, tuple) or len(destination) != 3 or any(
        type(value) is not int for value in destination
    ):
        raise ValueError("destination must be an (x, y, z) tuple of integers")
    if type(max_expanded_cells) is not int or max_expanded_cells < 1:
        raise ValueError("max_expanded_cells must be a positive integer")

    player_x, player_y, player_z = snapshot.player_position
    if abs(player_y - floor(player_y)) > 0.1:
        unstable_start = (floor(player_x), floor(player_y), floor(player_z))
        return _route(
            "UNSTABLE_PLAYER_HEIGHT", unstable_start, destination, (), 0, snapshot,
            "The player is not at a stable block-height level; wait for a fresh grounded observation.",
        )
    start = (floor(player_x), floor(player_y), floor(player_z))
    target = destination
    if target[1] != start[1]:
        return _route("UNSUPPORTED_VERTICAL_ROUTE", start, target, (), 0, snapshot,
                      "This route preview only handles same-height walking; jumping, climbing, and falling are not modeled.")
    if start == target:
        return _route("ALREADY_THERE", start, target, (start,), 0, snapshot,
                      "The player is already in the requested block column.")

    blocks: dict[tuple[int, int, int], str] = {}
    conflicts: set[tuple[int, int, int]] = set()
    for block in snapshot.blocks:
        pos = tuple(int(value) for value in block["pos"])
        block_id = str(block["id"])
        previous = blocks.get(pos)
        if previous is not None and previous != block_id:
            conflicts.add(pos)
        else:
            blocks[pos] = block_id

    occupied: set[tuple[int, int, int]] = set()
    for entity in snapshot.entities:
        ex, ey, ez = (int(floor(float(v))) for v in entity["pos"])
        occupied.add((ex, ey, ez))

    def cell_state(cell: tuple[int, int, int]) -> tuple[bool, str]:
        x, y, z = cell
        floor_pos, feet_pos, head_pos = (x, y - 1, z), (x, y, z), (x, y + 1, z)
        required = (floor_pos, feet_pos, head_pos)
        if any(pos in conflicts for pos in required):
            return False, "conflicting block reports"
        if any(pos not in blocks for pos in required):
            return False, "incomplete visibility (support, feet, or head block not observed)"
        floor_id, feet_id, head_id = (blocks[pos] for pos in required)
        if floor_id in profile.hazard_blocks or floor_id in profile.fluid_blocks:
            return False, f"unsafe support block {floor_id}"
        if floor_id not in profile.support_blocks:
            return False, f"support block is not approved by the profile ({floor_id})"
        for block_id in (feet_id, head_id):
            if block_id in profile.hazard_blocks:
                return False, f"hazard in player clearance ({block_id})"
            if block_id in profile.fluid_blocks:
                return False, f"fluid in player clearance ({block_id})"
            if block_id not in profile.passable_blocks:
                return False, f"blocked player clearance ({block_id})"
        if any((x, level, z) in occupied for level in (y, y + 1)):
            return False, "an observed entity occupies the player's clearance"
        return True, "confirmed support and clearance"

    start_ok, start_reason = cell_state(start)
    if not start_ok:
        return _route("UNSAFE_OR_UNKNOWN_START", start, target, (), 0, snapshot,
                      f"Cannot route from the player's current cell: {start_reason}.")
    target_ok, target_reason = cell_state(target)
    if not target_ok:
        return _route("UNSAFE_OR_UNKNOWN_DESTINATION", start, target, (), 0, snapshot,
                      f"Destination is not confirmed walkable: {target_reason}.")

    queue = deque([start])
    parent: dict[tuple[int, int, int], tuple[int, int, int] | None] = {start: None}
    expanded = 0
    directions = ((0, 0, -1), (1, 0, 0), (0, 0, 1), (-1, 0, 0))
    while queue and expanded < max_expanded_cells:
        current = queue.popleft()
        expanded += 1
        if current == target:
            break
        for dx, dy, dz in directions:
            neighbor = (current[0] + dx, current[1] + dy, current[2] + dz)
            if neighbor in parent:
                continue
            valid, _ = cell_state(neighbor)
            if valid:
                parent[neighbor] = current
                queue.append(neighbor)

    if target not in parent:
        status = "SEARCH_LIMIT" if queue else "NO_ROUTE_IN_OBSERVED_AREA"
        reason = (
            f"Search reached its {max_expanded_cells}-cell expansion limit."
            if queue else
            "No route exists using only confirmed walkable cells in this snapshot. The world outside the sample is unknown."
        )
        return _route(status, start, target, (), expanded, snapshot, reason)

    path: list[tuple[int, int, int]] = []
    cursor: tuple[int, int, int] | None = target
    while cursor is not None:
        path.append(cursor)
        cursor = parent[cursor]
    path.reverse()
    return _route(
        "ROUTE_FOUND", start, target, tuple(path), expanded, snapshot,
        f"Found a shortest route of {len(path) - 1} horizontal step(s) using only explicitly observed safe cells.",
    )


def _route(status, start, destination, path, expanded, snapshot, explanation):
    return MinecraftRoute(
        status, start, destination, tuple(path), expanded,
        snapshot.observed_at_ms, explanation,
    )



def keys_for_world_step(
    yaw_degrees: object,
    current: tuple[int, int, int],
    following: tuple[int, int, int],
) -> tuple[str, ...]:
    """Translate one cardinal world-space step into camera-relative keys.

    Minecraft yaw 0 faces +Z; negative yaw turns toward +X. Combining a
    forward/back key with a strafe key preserves a cardinal world direction
    when the camera is diagonally oriented.
    """
    if (
        isinstance(yaw_degrees, bool)
        or not isinstance(yaw_degrees, (int, float))
        or not math.isfinite(float(yaw_degrees))
    ):
        raise ValueError("player yaw must be a finite numeric degree value")
    if (
        not isinstance(current, tuple) or len(current) != 3
        or not isinstance(following, tuple) or len(following) != 3
        or any(type(value) is not int for value in (*current, *following))
    ):
        raise ValueError("navigation cells must be integer coordinate triples")
    dx = following[0] - current[0]
    dz = following[2] - current[2]
    if current[1] != following[1] or abs(dx) + abs(dz) != 1:
        raise ValueError("movement step must be one horizontal cardinal block")

    angle = math.radians(float(yaw_degrees) % 360.0)
    forward_x, forward_z = -math.sin(angle), math.cos(angle)
    right_x, right_z = -math.cos(angle), -math.sin(angle)
    forward_component = dx * forward_x + dz * forward_z
    right_component = dx * right_x + dz * right_z

    keys: list[str] = []
    if forward_component > 1e-8:
        keys.append("w")
    elif forward_component < -1e-8:
        keys.append("s")
    if right_component > 1e-8:
        keys.append("d")
    elif right_component < -1e-8:
        keys.append("a")
    if not keys:
        raise ValueError("could not resolve world-space movement direction")

    # Keyboard diagonals combine forward and strafe at equal input strength.
    # Refuse intermediate camera angles where that would drift off the chosen
    # cardinal route instead of pretending a key combination is exact.
    actual_x = (
        (1 if "w" in keys else -1 if "s" in keys else 0) * forward_x
        + (1 if "d" in keys else -1 if "a" in keys else 0) * right_x
    )
    actual_z = (
        (1 if "w" in keys else -1 if "s" in keys else 0) * forward_z
        + (1 if "d" in keys else -1 if "a" in keys else 0) * right_z
    )
    alignment = dx * actual_x + dz * actual_z
    magnitude = math.hypot(actual_x, actual_z)
    if magnitude == 0 or alignment / magnitude < math.cos(math.radians(8.0)):
        raise ValueError(
            "camera yaw is not aligned closely enough for a cardinal step; "
            "turn the camera toward the route and request a fresh step"
        )
    return tuple(keys)


def format_route(route: MinecraftRoute) -> str:
    lines = [
        f"Navigation: {route.status}",
        f"From: {route.start}  To: {route.destination}",
        f"Snapshot: {route.snapshot_time_ms} ms; expanded: {route.expanded_cells}",
        route.explanation,
    ]
    if route.path:
        lines.append("Path: " + " -> ".join(str(cell) for cell in route.path))
    return "\n".join(lines)
