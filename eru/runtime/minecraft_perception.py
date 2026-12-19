"""Compact, historical XYZ/ID observations for Minecraft blocks and entities."""

from __future__ import annotations

import math
import re
import sqlite3
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Mapping


_ID: re.Pattern[str] = re.compile(r"^[A-Za-z0-9_.:/#-]{1,256}$")
_MAX_OBJECTS_PER_SNAPSHOT: int = 1_000_000
_MAX_QUERY_RADIUS: float = 4096.0
_MAX_QUERY_LIMIT: int = 10_000
_SNAPSHOT_FORMAT: str = "eru.minecraft-snapshot"
_SNAPSHOT_VERSION: int = 1


class Facing(str, Enum):
    NORTH = "North"
    EAST = "East"
    SOUTH = "South"
    WEST = "West"


def _validate_id(value: str, label: str) -> None:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f"{label} must be a non-empty ID of at most 256 characters")


def _require_mapping(value: object, label: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping) or not all(
        isinstance(key, str) for key in value
    ):
        raise TypeError(f"{label} must be an object with string keys")
    return value


def _require_list(value: object, label: str) -> list[object]:
    if not isinstance(value, list):
        raise TypeError(f"{label} must be an array")
    return value


def _require_string(value: object, label: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{label} must be a string")
    return value


def _require_integer(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{label} must be an integer")
    return value


def _require_number(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"{label} must be a JSON number")
    return float(value)


def _entity_from_dict(payload: Mapping[str, object]) -> EntityPosition:
    expected = {"id", "x", "y", "z", "facing"}
    extra = payload.keys() - (expected | {"type_id"})
    missing = expected - payload.keys()
    if missing or extra:
        raise ValueError(
            f"entity fields mismatch; missing={sorted(missing)}, extra={sorted(extra)}"
        )
    return EntityPosition(
        _require_string(payload["id"], "entity id"),
        _require_number(payload["x"], "entity x"),
        _require_number(payload["y"], "entity y"),
        _require_number(payload["z"], "entity z"),
        Facing(_require_string(payload["facing"], "entity facing")),
        None if "type_id" not in payload else _require_string(payload["type_id"], "type_id"),
    )


def _block_from_dict(payload: Mapping[str, object]) -> BlockPosition:
    expected = {"x", "y", "z", "id"}
    if payload.keys() != expected:
        raise ValueError(
            f"block fields mismatch; expected={sorted(expected)}, "
            f"received={sorted(payload.keys())}"
        )
    return BlockPosition(
        _require_integer(payload["x"], "block x"),
        _require_integer(payload["y"], "block y"),
        _require_integer(payload["z"], "block z"),
        _require_string(payload["id"], "block id"),
    )


def _entity_to_dict(entity: EntityPosition) -> dict[str, object]:
    result: dict[str, object] = {
        "id": entity.id,
        "x": entity.x,
        "y": entity.y,
        "z": entity.z,
        "facing": entity.facing.value,
    }
    if entity.type_id is not None:
        result["type_id"] = entity.type_id
    return result


def _validate_coordinate(value: int | float, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"{label} must be numeric")
    if not math.isfinite(value) or abs(value) >= 2**31:
        raise ValueError(f"{label} must be finite and within Minecraft world bounds")


@dataclass(frozen=True)
class BlockPosition:
    """A block ID at integer world coordinates."""

    x: int
    y: int
    z: int
    id: str

    def __post_init__(self) -> None:
        for axis, value in (("x", self.x), ("y", self.y), ("z", self.z)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"block {axis} coordinate must be an integer")
            _validate_coordinate(value, f"block {axis}")
        _validate_id(self.id, "block ID")


@dataclass(frozen=True)
class EntityPosition:
    """A uniquely identified entity at possibly fractional coordinates."""

    id: str
    x: float
    y: float
    z: float
    facing: Facing
    type_id: str | None = None

    def __post_init__(self) -> None:
        _validate_id(self.id, "entity ID")
        for axis, value in (("x", self.x), ("y", self.y), ("z", self.z)):
            _validate_coordinate(value, f"entity {axis}")
        if not isinstance(self.facing, Facing):
            raise TypeError("entity facing must be a Facing value")
        if self.type_id is not None:
            _validate_id(self.type_id, "entity type ID")


@dataclass(frozen=True)
class MinecraftSnapshot:
    """One bounded player-visible sample of blocks, entities, and the observer."""

    snapshot_id: str
    world_id: str
    dimension: str
    tick: int
    observed_at_ms: int
    self_entity: EntityPosition
    blocks: tuple[BlockPosition, ...] = ()
    entities: tuple[EntityPosition, ...] = ()

    def __post_init__(self) -> None:
        for label, value in (
            ("snapshot ID", self.snapshot_id),
            ("world ID", self.world_id),
            ("dimension", self.dimension),
        ):
            _validate_id(value, label)
        if isinstance(self.tick, bool) or not isinstance(self.tick, int) or self.tick < 0:
            raise ValueError("tick must be a non-negative integer")
        if (
            isinstance(self.observed_at_ms, bool)
            or not isinstance(self.observed_at_ms, int)
            or self.observed_at_ms < 0
        ):
            raise ValueError("observed_at_ms must be a non-negative integer")
        if not isinstance(self.self_entity, EntityPosition):
            raise TypeError("self_entity must be an EntityPosition")
        if len(self.blocks) + len(self.entities) > _MAX_OBJECTS_PER_SNAPSHOT:
            raise ValueError(
                f"a snapshot cannot contain more than {_MAX_OBJECTS_PER_SNAPSHOT} objects"
            )
        if any(not isinstance(item, BlockPosition) for item in self.blocks):
            raise TypeError("blocks must contain BlockPosition values")
        if any(not isinstance(item, EntityPosition) for item in self.entities):
            raise TypeError("entities must contain EntityPosition values")
        object.__setattr__(
            self,
            "blocks",
            tuple(sorted(self.blocks, key=lambda item: (item.x, item.y, item.z, item.id))),
        )
        object.__setattr__(
            self,
            "entities",
            tuple(sorted(self.entities, key=lambda item: item.id)),
        )
        entity_ids = [self.self_entity.id, *(item.id for item in self.entities)]
        if len(entity_ids) != len(set(entity_ids)):
            raise ValueError("entity IDs must be unique within a snapshot")
        block_coordinates = [(item.x, item.y, item.z) for item in self.blocks]
        if len(block_coordinates) != len(set(block_coordinates)):
            raise ValueError("block coordinates must be unique within a snapshot")

    def to_dict(self) -> dict[str, object]:
        """Return the transport-neutral JSON shape expected from a mod adapter."""
        return {
            "format": _SNAPSHOT_FORMAT,
            "version": _SNAPSHOT_VERSION,
            "snapshot_id": self.snapshot_id,
            "world_id": self.world_id,
            "dimension": self.dimension,
            "tick": self.tick,
            "observed_at_ms": self.observed_at_ms,
            "self": _entity_to_dict(self.self_entity),
            "blocks": [
                {"x": item.x, "y": item.y, "z": item.z, "id": item.id}
                for item in self.blocks
            ],
            "entities": [_entity_to_dict(item) for item in self.entities],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> MinecraftSnapshot:
        """Parse the versioned JSON shape, rejecting unknown/lost data fields."""
        if not isinstance(payload, Mapping):
            raise TypeError("snapshot payload must be an object")
        expected = {
            "format", "version",
            "snapshot_id", "world_id", "dimension", "tick", "observed_at_ms",
            "self", "blocks", "entities",
        }
        if payload.keys() != expected:
            missing = expected - payload.keys()
            extra = payload.keys() - expected
            raise ValueError(
                f"snapshot fields mismatch; missing={sorted(missing)}, "
                f"extra={sorted(extra)}"
            )
        if payload["format"] != _SNAPSHOT_FORMAT or payload["version"] != _SNAPSHOT_VERSION:
            raise ValueError("unsupported Minecraft snapshot payload format/version")
        self_payload = _require_mapping(payload["self"], "self")
        blocks_payload = _require_list(payload["blocks"], "blocks")
        entities_payload = _require_list(payload["entities"], "entities")
        blocks = tuple(
            _block_from_dict(_require_mapping(item, "block"))
            for item in blocks_payload
        )
        entities = tuple(
            _entity_from_dict(_require_mapping(item, "entity"))
            for item in entities_payload
        )
        return cls(
            _require_string(payload["snapshot_id"], "snapshot_id"),
            _require_string(payload["world_id"], "world_id"),
            _require_string(payload["dimension"], "dimension"),
            _require_integer(payload["tick"], "tick"),
            _require_integer(payload["observed_at_ms"], "observed_at_ms"),
            _entity_from_dict(self_payload),
            blocks,
            entities,
        )


@dataclass(frozen=True)
class KnownBlock:
    world_id: str
    dimension: str
    x: int
    y: int
    z: int
    id: str
    snapshot_id: str
    tick: int
    observed_at_ms: int
    distance_squared: float | None = None


@dataclass(frozen=True)
class KnownEntity:
    world_id: str
    dimension: str
    id: str
    type_id: str | None
    x: float
    y: float
    z: float
    facing: Facing
    snapshot_id: str
    tick: int
    observed_at_ms: int
    is_self: bool = False
    distance_squared: float | None = None


class MinecraftPerceptionStore:
    """Append every snapshot; index latest known blocks, entities, and self pose.

    The producer decides which visible objects to include. This store does not
    query hidden world state or infer unseen blocks. It retains each submitted
    object row and snapshot metadata in SQLite and does not expire old data.
    """

    FORMAT_VERSION: int = 2

    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = (
            ":memory:" if str(path) == ":memory:" else str(Path(path).expanduser())
        )
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path, isolation_level=None)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA busy_timeout = 5000")
        if self.path != ":memory:":
            self._connection.execute("PRAGMA journal_mode = WAL")
            self._connection.execute("PRAGMA synchronous = NORMAL")
        self._initialize()

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> MinecraftPerceptionStore:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def record_snapshot(self, snapshot: MinecraftSnapshot) -> bool:
        """Record one snapshot atomically; identical retries are idempotent.

        Returns True for a new snapshot and False for an exact retry. Conflicting
        reuse of a snapshot ID is rejected and cannot overwrite prior evidence.
        """
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            existing = self._connection.execute(
                "SELECT world_id, dimension, tick, observed_at_ms, self_id, "
                "self_type_id, self_x, self_y, self_z, self_facing "
                "FROM minecraft_snapshots WHERE snapshot_id = ?",
                (snapshot.snapshot_id,),
            ).fetchone()
            if existing is not None:
                if self._snapshot_matches(existing, snapshot):
                    self._connection.execute("ROLLBACK")
                    return False
                raise ValueError(
                    f"snapshot ID already exists with different data: {snapshot.snapshot_id}"
                )

            self._connection.execute(
                """
                INSERT INTO minecraft_snapshots (
                    snapshot_id, world_id, dimension, tick, observed_at_ms,
                    self_id, self_type_id, self_x, self_y, self_z, self_facing,
                    block_count, entity_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot.snapshot_id,
                    snapshot.world_id,
                    snapshot.dimension,
                    snapshot.tick,
                    snapshot.observed_at_ms,
                    snapshot.self_entity.id,
                    snapshot.self_entity.type_id,
                    snapshot.self_entity.x,
                    snapshot.self_entity.y,
                    snapshot.self_entity.z,
                    snapshot.self_entity.facing.value,
                    len(snapshot.blocks),
                    len(snapshot.entities),
                ),
            )
            block_rows = (
                (
                    snapshot.snapshot_id,
                    snapshot.world_id,
                    snapshot.dimension,
                    block.x,
                    block.y,
                    block.z,
                    block.id,
                    snapshot.tick,
                    snapshot.observed_at_ms,
                )
                for block in snapshot.blocks
            )
            self._connection.executemany(
                """
                INSERT INTO observed_blocks (
                    snapshot_id, world_id, dimension, x, y, z, id, tick,
                    observed_at_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                block_rows,
            )
            entity_rows = (
                (
                    snapshot.snapshot_id,
                    snapshot.world_id,
                    snapshot.dimension,
                    entity.id,
                    entity.type_id,
                    entity.x,
                    entity.y,
                    entity.z,
                    entity.facing.value,
                    0,
                    snapshot.tick,
                    snapshot.observed_at_ms,
                )
                for entity in snapshot.entities
            )
            self._connection.executemany(
                """
                INSERT INTO observed_entities (
                    snapshot_id, world_id, dimension, id, type_id, x, y, z,
                    facing, is_self, tick, observed_at_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                entity_rows,
            )
            self._upsert_latest(snapshot)
            self._connection.execute("COMMIT")
        except Exception:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise
        return True

    def record_payload(self, payload: Mapping[str, object]) -> bool:
        """Validate and store one JSON-like mod snapshot."""
        return self.record_snapshot(MinecraftSnapshot.from_dict(payload))

    def snapshot(self, snapshot_id: str) -> MinecraftSnapshot:
        """Reconstruct one exact snapshot from the append-only observation rows."""
        row = self._connection.execute(
            "SELECT * FROM minecraft_snapshots WHERE snapshot_id = ?",
            (snapshot_id,),
        ).fetchone()
        if row is None:
            raise KeyError(f"unknown Minecraft snapshot: {snapshot_id}")
        blocks = self._connection.execute(
            "SELECT x, y, z, id FROM observed_blocks "
            "WHERE snapshot_id = ? ORDER BY x, y, z",
            (snapshot_id,),
        ).fetchall()
        entities = self._connection.execute(
            "SELECT id, type_id, x, y, z, facing FROM observed_entities "
            "WHERE snapshot_id = ? ORDER BY id",
            (snapshot_id,),
        ).fetchall()
        return MinecraftSnapshot(
            str(row["snapshot_id"]),
            str(row["world_id"]),
            str(row["dimension"]),
            int(row["tick"]),
            int(row["observed_at_ms"]),
            EntityPosition(
                str(row["self_id"]),
                float(row["self_x"]),
                float(row["self_y"]),
                float(row["self_z"]),
                Facing(str(row["self_facing"])),
                None if row["self_type_id"] is None else str(row["self_type_id"]),
            ),
            tuple(
                BlockPosition(int(item["x"]), int(item["y"]), int(item["z"]), str(item["id"]))
                for item in blocks
            ),
            tuple(
                EntityPosition(
                    str(item["id"]),
                    float(item["x"]),
                    float(item["y"]),
                    float(item["z"]),
                    Facing(str(item["facing"])),
                    None if item["type_id"] is None else str(item["type_id"]),
                )
                for item in entities
            ),
        )

    def blocks_near(
        self,
        world_id: str,
        dimension: str,
        position: tuple[float, float, float],
        radius: float,
        *,
        block_id: str | None = None,
        limit: int = 256,
    ) -> tuple[KnownBlock, ...]:
        """Return latest observed blocks in a radius around an XYZ position."""
        _validate_query(position, radius, limit)
        if block_id is not None:
            _validate_id(block_id, "block ID")
        extent = radius + math.sqrt(3) / 2
        lower = tuple(math.floor(value - extent) for value in position)
        upper = tuple(math.ceil(value + extent) for value in position)
        sql = """
            SELECT world_id, dimension, x, y, z, id, snapshot_id, tick,
                   observed_at_ms
            FROM latest_blocks
            WHERE world_id = ? AND dimension = ?
              AND x BETWEEN ? AND ? AND y BETWEEN ? AND ? AND z BETWEEN ? AND ?
        """
        parameters: list[object] = [
            world_id, dimension,
            lower[0], upper[0], lower[1], upper[1], lower[2], upper[2],
        ]
        if block_id is not None:
            sql += " AND id = ?"
            parameters.append(block_id)
        sql += " ORDER BY ((x + 0.5 - ?) * (x + 0.5 - ?) + "
        sql += "(y + 0.5 - ?) * (y + 0.5 - ?) + "
        sql += "(z + 0.5 - ?) * (z + 0.5 - ?)) LIMIT ?"
        parameters.extend(
            (
                position[0], position[0],
                position[1], position[1],
                position[2], position[2],
                min(limit * 4, _MAX_QUERY_LIMIT),
            )
        )
        rows = self._connection.execute(sql, parameters).fetchall()
        radius_squared = radius * radius
        result = []
        for row in rows:
            distance_squared = sum(
                (float(row[axis]) + 0.5 - coordinate) ** 2
                for axis, coordinate in zip(("x", "y", "z"), position, strict=True)
            )
            if distance_squared <= radius_squared:
                result.append(_known_block(row, distance_squared))
        result.sort(
            key=lambda item: (
                item.distance_squared or 0.0,
                item.x,
                item.y,
                item.z,
            )
        )
        return tuple(result[:limit])

    def entities_near(
        self,
        world_id: str,
        dimension: str,
        position: tuple[float, float, float],
        radius: float,
        *,
        entity_type: str | None = None,
        include_self: bool = False,
        limit: int = 256,
    ) -> tuple[KnownEntity, ...]:
        """Return the latest positions of observed entities near an XYZ point."""
        _validate_query(position, radius, limit)
        if entity_type is not None:
            _validate_id(entity_type, "entity type ID")
        extent = radius
        lower = tuple(math.floor(value - extent) for value in position)
        upper = tuple(math.ceil(value + extent) for value in position)
        sql = """
            SELECT world_id, dimension, id, type_id, x, y, z, facing,
                   snapshot_id, tick, observed_at_ms, is_self
            FROM latest_entities
            WHERE world_id = ? AND dimension = ?
              AND x BETWEEN ? AND ? AND y BETWEEN ? AND ? AND z BETWEEN ? AND ?
        """
        parameters: list[object] = [
            world_id, dimension,
            lower[0], upper[0], lower[1], upper[1], lower[2], upper[2],
        ]
        if entity_type is not None:
            sql += " AND type_id = ?"
            parameters.append(entity_type)
        if not include_self:
            sql += " AND is_self = 0"
        sql += " ORDER BY ((x - ?) * (x - ?) + (y - ?) * (y - ?) + "
        sql += "(z - ?) * (z - ?)) LIMIT ?"
        parameters.extend(
            (
                position[0], position[0],
                position[1], position[1],
                position[2], position[2],
                min(limit * 4, _MAX_QUERY_LIMIT),
            )
        )
        rows = self._connection.execute(sql, parameters).fetchall()
        radius_squared = radius * radius
        result = []
        for row in rows:
            distance_squared = sum(
                (float(row[axis]) - coordinate) ** 2
                for axis, coordinate in zip(("x", "y", "z"), position, strict=True)
            )
            if distance_squared <= radius_squared:
                result.append(_known_entity(row, distance_squared))
        result.sort(
            key=lambda item: (
                item.distance_squared or 0.0,
                item.id,
            )
        )
        return tuple(result[:limit])

    def block_history(
        self,
        world_id: str,
        dimension: str,
        x: int,
        y: int,
        z: int,
        *,
        limit: int = 256,
    ) -> tuple[KnownBlock, ...]:
        """Return every reported block state at a coordinate, newest first."""
        for axis, value in (("x", x), ("y", y), ("z", z)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"block {axis} coordinate must be an integer")
        _validate_limit(limit)
        rows = self._connection.execute(
            """
            SELECT world_id, dimension, x, y, z, id, snapshot_id, tick,
                   observed_at_ms
            FROM observed_blocks
            WHERE world_id = ? AND dimension = ? AND x = ? AND y = ? AND z = ?
            ORDER BY observed_at_ms DESC, tick DESC, snapshot_id DESC
            LIMIT ?
            """,
            (world_id, dimension, x, y, z, limit),
        ).fetchall()
        return tuple(_known_block(row) for row in rows)

    def entity_history(
        self,
        world_id: str,
        dimension: str,
        entity_id: str,
        *,
        limit: int = 256,
    ) -> tuple[KnownEntity, ...]:
        """Return historical positions and facings, including self observations."""
        _validate_id(entity_id, "entity ID")
        _validate_limit(limit)
        rows = self._connection.execute(
            """
            SELECT world_id, dimension, id, type_id, x, y, z, facing,
                   snapshot_id, tick, observed_at_ms, is_self
            FROM observed_entities
            WHERE world_id = ? AND dimension = ? AND id = ?
            UNION ALL
            SELECT world_id, dimension, self_id AS id, self_type_id AS type_id,
                   self_x AS x, self_y AS y, self_z AS z,
                   self_facing AS facing, snapshot_id, tick, observed_at_ms,
                   1 AS is_self
            FROM minecraft_snapshots
            WHERE world_id = ? AND dimension = ? AND self_id = ?
            ORDER BY observed_at_ms DESC, tick DESC, snapshot_id DESC
            LIMIT ?
            """,
            (
                world_id,
                dimension,
                entity_id,
                world_id,
                dimension,
                entity_id,
                limit,
            ),
        ).fetchall()
        return tuple(_known_entity(row) for row in rows)

    def snapshot_count(self) -> int:
        row = self._connection.execute(
            "SELECT COUNT(*) AS count FROM minecraft_snapshots"
        ).fetchone()
        return int(row["count"])

    def object_counts(self, snapshot_id: str) -> tuple[int, int]:
        row = self._connection.execute(
            "SELECT block_count, entity_count FROM minecraft_snapshots "
            "WHERE snapshot_id = ?",
            (snapshot_id,),
        ).fetchone()
        if row is None:
            raise KeyError(f"unknown Minecraft snapshot: {snapshot_id}")
        return int(row["block_count"]), int(row["entity_count"])

    def _snapshot_matches(self, row: sqlite3.Row, snapshot: MinecraftSnapshot) -> bool:
        if (
            row["world_id"] != snapshot.world_id
            or row["dimension"] != snapshot.dimension
            or int(row["tick"]) != snapshot.tick
            or int(row["observed_at_ms"]) != snapshot.observed_at_ms
            or row["self_id"] != snapshot.self_entity.id
            or row["self_type_id"] != snapshot.self_entity.type_id
            or float(row["self_x"]) != float(snapshot.self_entity.x)
            or float(row["self_y"]) != float(snapshot.self_entity.y)
            or float(row["self_z"]) != float(snapshot.self_entity.z)
            or row["self_facing"] != snapshot.self_entity.facing.value
        ):
            return False
        blocks = self._connection.execute(
            "SELECT x, y, z, id FROM observed_blocks WHERE snapshot_id = ?",
            (snapshot.snapshot_id,),
        ).fetchall()
        entities = self._connection.execute(
            "SELECT id, type_id, x, y, z, facing FROM observed_entities "
            "WHERE snapshot_id = ?",
            (snapshot.snapshot_id,),
        ).fetchall()
        return (
            {(int(row["x"]), int(row["y"]), int(row["z"]), row["id"]) for row in blocks}
            == {(item.x, item.y, item.z, item.id) for item in snapshot.blocks}
            and {
                (
                    row["id"], row["type_id"], float(row["x"]), float(row["y"]),
                    float(row["z"]), row["facing"],
                )
                for row in entities
            }
            == {
                (
                    item.id, item.type_id, float(item.x), float(item.y),
                    float(item.z), item.facing.value,
                )
                for item in snapshot.entities
            }
        )

    def _upsert_latest(self, snapshot: MinecraftSnapshot) -> None:
        self._connection.executemany(
            """
            INSERT INTO latest_blocks (
                world_id, dimension, x, y, z, id, snapshot_id, tick, observed_at_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(world_id, dimension, x, y, z) DO UPDATE SET
                id = excluded.id, snapshot_id = excluded.snapshot_id,
                tick = excluded.tick, observed_at_ms = excluded.observed_at_ms
            WHERE excluded.observed_at_ms > latest_blocks.observed_at_ms
               OR (excluded.observed_at_ms = latest_blocks.observed_at_ms
                   AND excluded.tick >= latest_blocks.tick)
            """,
            [
                (
                    snapshot.world_id, snapshot.dimension, block.x, block.y,
                    block.z, block.id, snapshot.snapshot_id, snapshot.tick,
                    snapshot.observed_at_ms,
                )
                for block in snapshot.blocks
            ],
        )
        entity_rows = (
            (
                snapshot.world_id, snapshot.dimension, entity.id, entity.type_id,
                entity.x, entity.y, entity.z, entity.facing.value, 0,
                snapshot.snapshot_id, snapshot.tick, snapshot.observed_at_ms,
            )
            for entity in snapshot.entities
        )
        self._connection.execute(
            """
            INSERT INTO latest_entities (
                world_id, dimension, id, type_id, x, y, z, facing, is_self,
                snapshot_id, tick, observed_at_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(world_id, dimension, id) DO UPDATE SET
                type_id = excluded.type_id, x = excluded.x, y = excluded.y,
                z = excluded.z, facing = excluded.facing, is_self = excluded.is_self,
                snapshot_id = excluded.snapshot_id, tick = excluded.tick,
                observed_at_ms = excluded.observed_at_ms
            WHERE excluded.observed_at_ms > latest_entities.observed_at_ms
               OR (excluded.observed_at_ms = latest_entities.observed_at_ms
                   AND excluded.tick >= latest_entities.tick)
            """,
            (
                snapshot.world_id, snapshot.dimension, snapshot.self_entity.id,
                snapshot.self_entity.type_id, snapshot.self_entity.x,
                snapshot.self_entity.y, snapshot.self_entity.z,
                snapshot.self_entity.facing.value, 1, snapshot.snapshot_id,
                snapshot.tick, snapshot.observed_at_ms,
            ),
        )
        self._connection.executemany(
            """
            INSERT INTO latest_entities (
                world_id, dimension, id, type_id, x, y, z, facing, is_self,
                snapshot_id, tick, observed_at_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(world_id, dimension, id) DO UPDATE SET
                type_id = excluded.type_id, x = excluded.x, y = excluded.y,
                z = excluded.z, facing = excluded.facing, is_self = excluded.is_self,
                snapshot_id = excluded.snapshot_id, tick = excluded.tick,
                observed_at_ms = excluded.observed_at_ms
            WHERE excluded.observed_at_ms > latest_entities.observed_at_ms
               OR (excluded.observed_at_ms = latest_entities.observed_at_ms
                   AND excluded.tick >= latest_entities.tick)
            """,
            entity_rows,
        )

    def _initialize(self) -> None:
        version = int(self._connection.execute("PRAGMA user_version").fetchone()[0])
        if version not in (0, self.FORMAT_VERSION):
            raise ValueError(f"unsupported Minecraft perception schema version: {version}")
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS minecraft_snapshots (
                snapshot_id TEXT PRIMARY KEY,
                world_id TEXT NOT NULL,
                dimension TEXT NOT NULL,
                tick INTEGER NOT NULL,
                observed_at_ms INTEGER NOT NULL,
                self_id TEXT NOT NULL,
                self_type_id TEXT,
                self_x REAL NOT NULL,
                self_y REAL NOT NULL,
                self_z REAL NOT NULL,
                self_facing TEXT NOT NULL CHECK (
                    self_facing IN ('North', 'East', 'South', 'West')
                ),
                block_count INTEGER NOT NULL,
                entity_count INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS minecraft_snapshots_world_time
                ON minecraft_snapshots(world_id, dimension, observed_at_ms);
            CREATE INDEX IF NOT EXISTS minecraft_snapshots_self_history
                ON minecraft_snapshots(world_id, dimension, self_id, observed_at_ms);
            CREATE TABLE IF NOT EXISTS observed_blocks (
                snapshot_id TEXT NOT NULL REFERENCES minecraft_snapshots(snapshot_id),
                world_id TEXT NOT NULL,
                dimension TEXT NOT NULL,
                x INTEGER NOT NULL,
                y INTEGER NOT NULL,
                z INTEGER NOT NULL,
                id TEXT NOT NULL,
                tick INTEGER NOT NULL,
                observed_at_ms INTEGER NOT NULL,
                PRIMARY KEY (snapshot_id, x, y, z)
            ) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS observed_blocks_history
                ON observed_blocks(world_id, dimension, x, y, z, observed_at_ms);
            CREATE TABLE IF NOT EXISTS observed_entities (
                snapshot_id TEXT NOT NULL REFERENCES minecraft_snapshots(snapshot_id),
                world_id TEXT NOT NULL,
                dimension TEXT NOT NULL,
                id TEXT NOT NULL,
                type_id TEXT,
                x REAL NOT NULL,
                y REAL NOT NULL,
                z REAL NOT NULL,
                facing TEXT NOT NULL CHECK (facing IN ('North', 'East', 'South', 'West')),
                is_self INTEGER NOT NULL CHECK (is_self IN (0, 1)),
                tick INTEGER NOT NULL,
                observed_at_ms INTEGER NOT NULL,
                PRIMARY KEY (snapshot_id, id)
            ) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS observed_entities_history
                ON observed_entities(world_id, dimension, id, observed_at_ms);
            CREATE TABLE IF NOT EXISTS latest_blocks (
                world_id TEXT NOT NULL,
                dimension TEXT NOT NULL,
                x INTEGER NOT NULL,
                y INTEGER NOT NULL,
                z INTEGER NOT NULL,
                id TEXT NOT NULL,
                snapshot_id TEXT NOT NULL REFERENCES minecraft_snapshots(snapshot_id),
                tick INTEGER NOT NULL,
                observed_at_ms INTEGER NOT NULL,
                PRIMARY KEY (world_id, dimension, x, y, z)
            ) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS latest_blocks_by_type
                ON latest_blocks(world_id, dimension, id, x, y, z);
            CREATE TABLE IF NOT EXISTS latest_entities (
                world_id TEXT NOT NULL,
                dimension TEXT NOT NULL,
                id TEXT NOT NULL,
                type_id TEXT,
                x REAL NOT NULL,
                y REAL NOT NULL,
                z REAL NOT NULL,
                facing TEXT NOT NULL CHECK (facing IN ('North', 'East', 'South', 'West')),
                is_self INTEGER NOT NULL CHECK (is_self IN (0, 1)),
                snapshot_id TEXT NOT NULL REFERENCES minecraft_snapshots(snapshot_id),
                tick INTEGER NOT NULL,
                observed_at_ms INTEGER NOT NULL,
                PRIMARY KEY (world_id, dimension, id)
            ) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS latest_entities_by_type
                ON latest_entities(world_id, dimension, type_id, id);
            CREATE INDEX IF NOT EXISTS latest_entities_spatial
                ON latest_entities(world_id, dimension, x, y, z, id);
            """
        )
        self._connection.execute(f"PRAGMA user_version = {self.FORMAT_VERSION}")


def _validate_limit(limit: int) -> None:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= _MAX_QUERY_LIMIT:
        raise ValueError(f"limit must be between 1 and {_MAX_QUERY_LIMIT}")


def _validate_query(
    position: tuple[float, float, float],
    radius: float,
    limit: int,
) -> None:
    if len(position) != 3:
        raise ValueError("query position must have three coordinates")
    for axis, value in zip(("x", "y", "z"), position, strict=True):
        _validate_coordinate(value, f"query {axis}")
    if not math.isfinite(radius) or not 0 <= radius <= _MAX_QUERY_RADIUS:
        raise ValueError(
            f"radius must be finite and between 0 and {_MAX_QUERY_RADIUS:g}"
        )
    _validate_limit(limit)


def _known_block(
    row: sqlite3.Row,
    distance_squared: float | None = None,
) -> KnownBlock:
    return KnownBlock(
        str(row["world_id"]),
        str(row["dimension"]),
        int(row["x"]),
        int(row["y"]),
        int(row["z"]),
        str(row["id"]),
        str(row["snapshot_id"]),
        int(row["tick"]),
        int(row["observed_at_ms"]),
        distance_squared,
    )


def _known_entity(
    row: sqlite3.Row,
    distance_squared: float | None = None,
) -> KnownEntity:
    return KnownEntity(
        str(row["world_id"]),
        str(row["dimension"]),
        str(row["id"]),
        None if row["type_id"] is None else str(row["type_id"]),
        float(row["x"]),
        float(row["y"]),
        float(row["z"]),
        Facing(str(row["facing"])),
        str(row["snapshot_id"]),
        int(row["tick"]),
        int(row["observed_at_ms"]),
        bool(row["is_self"]),
        distance_squared,
    )
