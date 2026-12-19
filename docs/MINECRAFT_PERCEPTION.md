# Minecraft world observations

This is the Python-side storage and query layer for a Minecraft mod/adapter.
The data model is deliberately direct: blocks and entities are positioned IDs
in a timestamped world snapshot, plus the observer's own position and facing.
It does not store individual rays and does not fetch hidden world state.

## Snapshot shape

- **Blocks:** integer `x`, `y`, `z` plus a block `id`, for example
  `minecraft:oak_log`.
- **Entities:** stable entity `id`, decimal-capable `x`, `y`, `z`, cardinal
  facing (`North`, `East`, `South`, `West`), and optional entity `type_id`.
- **Self:** an `EntityPosition` stored as `self_entity`; it has the same
  coordinates and cardinal facing as any other entity.
- **Snapshot metadata:** unique snapshot ID, world ID, dimension, tick, and
  observation time.

The mod can send the same shape as JSON through `record_payload(...)`:

```json
{
  "format": "eru.minecraft-snapshot",
  "version": 1,
  "snapshot_id": "player-1-tick-1234",
  "world_id": "local-world-7",
  "dimension": "minecraft:overworld",
  "tick": 1234,
  "observed_at_ms": 1733430000000,
  "self": {
    "id": "player-1",
    "x": 10.5,
    "y": 65.0,
    "z": -4.5,
    "facing": "North",
    "type_id": "minecraft:player"
  },
  "blocks": [
    {"x": 12, "y": 65, "z": -5, "id": "minecraft:oak_log"}
  ],
  "entities": [
    {
      "id": "entity-uuid-42",
      "x": 14.25,
      "y": 65.0,
      "z": -3.75,
      "facing": "East",
      "type_id": "minecraft:zombie"
    }
  ]
}
```

Block coordinates must be JSON integers; entity and self coordinates can be
fractional. Every entity, including `self`, requires a cardinal facing. The
adapter should use stable entity IDs across snapshots and can supply the entity
kind separately as `type_id`. Unknown payload fields are rejected so new data
cannot be silently ignored; when the mod adds fields, extend the typed model
and snapshot schema deliberately.

The mod decides which blocks/entities to report based on its player-limited
visibility rules. The storage layer only records supplied observations; it
does not imply that omitted or unseen blocks are air or empty space.

Example:

```python
from eru.runtime.minecraft_perception import (
    BlockPosition,
    EntityPosition,
    Facing,
    MinecraftPerceptionStore,
    MinecraftSnapshot,
)

snapshot = MinecraftSnapshot(
    snapshot_id="player-1-tick-1234",
    world_id="local-world-7",
    dimension="minecraft:overworld",
    tick=1234,
    observed_at_ms=1733430000000,
    self_entity=EntityPosition(
        "player-1", 10.5, 65.0, -4.5, Facing.NORTH, "minecraft:player"
    ),
    blocks=(
        BlockPosition(12, 65, -5, "minecraft:oak_log"),
        BlockPosition(12, 66, -5, "minecraft:oak_log"),
    ),
    entities=(
        EntityPosition(
            "entity-uuid-42", 14.25, 65.0, -3.75,
            Facing.EAST, "minecraft:zombie",
        ),
    ),
)

with MinecraftPerceptionStore("data/minecraft.sqlite") as memory:
    memory.record_snapshot(snapshot)
    nearby_blocks = memory.blocks_near(
        "local-world-7", "minecraft:overworld", (10.5, 65.0, -4.5), 8
    )
    nearby_entities = memory.entities_near(
        "local-world-7", "minecraft:overworld", (10.5, 65.0, -4.5), 16
    )
```

`record_snapshot` stores each block and entity row in an append-only observation
table and updates indexed latest-known state tables for bounded spatial queries.
Snapshots and their entity/block rows remain available after later updates;
`snapshot(id)` reconstructs the original report and `block_history(...)`
returns prior reported IDs at a coordinate. Identical repeated snapshot IDs are
idempotent; reusing an ID with different data is an error. Older snapshots are
retained but do not roll the latest-known index backward. `entity_history(...)`
returns historical positions and facings for any entity, including self.

Entity IDs are unique within each snapshot and should remain stable across
snapshots when the adapter wants Erudite to track one entity over time. The
optional `type_id` carries its reusable kind, such as `minecraft:zombie`.
Block state is keyed by world, dimension, and integer coordinates. Data from
different worlds or dimensions never shares a spatial query.

## Retention and performance

SQLite stores compact typed columns rather than expanding every observation
into an English proposition or duplicating the full dataset in a JSON archive.
Indexes support block coordinate history, current block lookup, entity identity,
entity type, entity spatial searches, and recent world observations. WAL mode
is enabled for persistent database files. Every supplied snapshot is retained;
there is no automatic expiration, deduplication of distinct snapshots, or
silent pruning. Identical retries with the same snapshot ID do not create
duplicates.

The API bounds a snapshot to one million total blocks and entities and bounds
query radii/results to keep requests manageable. A production adapter should
batch observations and monitor database size. The current layer does not define a
compaction or retention policy; any future pruning must be explicit and must
not silently discard observations.

## Reasoning boundary

The store can answer what IDs were observed near a position, where known
entities were last observed, which way they were facing, and how block IDs or
entity coordinates changed across reports. It does not yet infer occlusion,
structures, routes, danger, or intent. Such interpretations should be derived
separately and retain references to the snapshots they relied on.
