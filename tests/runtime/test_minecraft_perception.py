from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.runtime.minecraft_perception import (
    BlockPosition,
    EntityPosition,
    Facing,
    MinecraftPerceptionStore,
    MinecraftSnapshot,
)


def snapshot(
    snapshot_id: str,
    *,
    tick: int,
    observed_at_ms: int,
    blocks: tuple[BlockPosition, ...] = (),
    entities: tuple[EntityPosition, ...] = (),
    self_entity: EntityPosition | None = None,
    world_id: str = "world-a",
    dimension: str = "minecraft:overworld",
) -> MinecraftSnapshot:
    return MinecraftSnapshot(
        snapshot_id,
        world_id,
        dimension,
        tick,
        observed_at_ms,
        self_entity
        or EntityPosition(
            "player-1", 0.5, 64.0, 0.5, Facing.NORTH, "minecraft:player"
        ),
        blocks,
        entities,
    )


class MinecraftPerceptionStoreTests(unittest.TestCase):
    def test_snapshot_stores_integer_blocks_and_fractional_entities(self) -> None:
        value = snapshot(
            "snapshot-1",
            tick=10,
            observed_at_ms=1_000,
            blocks=(
                BlockPosition(2, 64, 0, "minecraft:oak_log"),
                BlockPosition(3, 64, 0, "minecraft:air"),
            ),
            entities=(
                EntityPosition(
                    "entity-42",
                    2.25,
                    64.0,
                    0.75,
                    Facing.EAST,
                    "minecraft:zombie",
                ),
            ),
        )

        with MinecraftPerceptionStore() as store:
            self.assertTrue(store.record_snapshot(value))
            self.assertEqual(store.snapshot("snapshot-1"), value)
            self.assertEqual(store.object_counts("snapshot-1"), (2, 1))

    def test_json_payload_matches_mod_friendly_xyz_id_shape(self) -> None:
        payload = {
            "format": "eru.minecraft-snapshot",
            "version": 1,
            "snapshot_id": "json-1",
            "world_id": "world-a",
            "dimension": "minecraft:overworld",
            "tick": 20,
            "observed_at_ms": 2_000,
            "self": {
                "id": "player-1",
                "x": 0.5,
                "y": 64.0,
                "z": -0.25,
                "facing": "North",
                "type_id": "minecraft:player",
            },
            "blocks": [{"x": 1, "y": 64, "z": -1, "id": "minecraft:stone"}],
            "entities": [
                {
                    "id": "entity-42",
                    "x": 1.25,
                    "y": 64.0,
                    "z": -0.5,
                    "facing": "West",
                    "type_id": "minecraft:zombie",
                }
            ],
        }

        with MinecraftPerceptionStore() as store:
            self.assertTrue(store.record_payload(payload))
            restored = store.snapshot("json-1")

        self.assertEqual(restored.to_dict(), payload)

    def test_json_payload_rejects_unrecognized_fields_to_prevent_silent_loss(self) -> None:
        payload = {
            "format": "eru.minecraft-snapshot",
            "version": 1,
            "snapshot_id": "json-extra",
            "world_id": "world-a",
            "dimension": "minecraft:overworld",
            "tick": 20,
            "observed_at_ms": 2_000,
            "self": {
                "id": "player-1",
                "x": 0.5,
                "y": 64.0,
                "z": -0.25,
                "facing": "North",
            },
            "blocks": [],
            "entities": [],
            "unmodeled_data": "do not discard",
        }
        with self.assertRaisesRegex(ValueError, "extra"):
            MinecraftSnapshot.from_dict(payload)

    def test_self_and_every_entity_keep_cardinal_facing(self) -> None:
        value = snapshot(
            "snapshot-facing",
            tick=1,
            observed_at_ms=1,
            self_entity=EntityPosition(
                "player-1", 5.5, 70.0, -3.25, Facing.WEST, "minecraft:player"
            ),
            entities=(
                EntityPosition(
                    "villager-9", 8.0, 70.0, -2.0, Facing.SOUTH,
                    "minecraft:villager",
                ),
            ),
        )

        with MinecraftPerceptionStore() as store:
            store.record_snapshot(value)
            nearby = store.entities_near(
                "world-a",
                "minecraft:overworld",
                (5.5, 70.0, -3.25),
                10,
            )
            self.assertEqual(len(nearby), 1)
            self.assertEqual(nearby[0].facing, Facing.SOUTH)
            self.assertFalse(nearby[0].is_self)
            with_self = store.entities_near(
                "world-a",
                "minecraft:overworld",
                (5.5, 70.0, -3.25),
                0,
                include_self=True,
            )
            self.assertEqual(len(with_self), 1)
            self.assertEqual(with_self[0].facing, Facing.WEST)
            self.assertTrue(with_self[0].is_self)

    def test_multiple_entities_of_one_type_keep_unique_instance_ids(self) -> None:
        value = snapshot(
            "same-type",
            tick=1,
            observed_at_ms=1,
            entities=(
                EntityPosition("zombie-a", 1.0, 64.0, 1.0, Facing.NORTH, "minecraft:zombie"),
                EntityPosition("zombie-b", 2.0, 64.0, 2.0, Facing.SOUTH, "minecraft:zombie"),
            ),
        )
        with MinecraftPerceptionStore() as store:
            store.record_snapshot(value)
            zombies = store.entities_near(
                "world-a",
                "minecraft:overworld",
                (1.0, 64.0, 1.0),
                5,
                entity_type="minecraft:zombie",
            )
        self.assertEqual({item.id for item in zombies}, {"zombie-a", "zombie-b"})

    def test_history_retains_old_positions_and_block_changes(self) -> None:
        first = snapshot(
            "snapshot-old",
            tick=12,
            observed_at_ms=1_200,
            blocks=(BlockPosition(4, 70, -3, "minecraft:stone"),),
            entities=(
                EntityPosition("entity-1", 4.25, 70.0, -3.5, Facing.NORTH),
            ),
        )
        second = snapshot(
            "snapshot-new",
            tick=13,
            observed_at_ms=1_300,
            blocks=(BlockPosition(4, 70, -3, "minecraft:air"),),
            entities=(
                EntityPosition("entity-1", 5.75, 70.0, -3.5, Facing.EAST),
            ),
        )

        with MinecraftPerceptionStore() as store:
            store.record_snapshot(first)
            store.record_snapshot(second)
            self.assertEqual(
                [item.id for item in store.block_history(
                    "world-a", "minecraft:overworld", 4, 70, -3
                )],
                ["minecraft:air", "minecraft:stone"],
            )
            self.assertEqual(store.snapshot_count(), 2)
            self.assertEqual(store.snapshot("snapshot-old"), first)
            latest_entity = store.entities_near(
                "world-a",
                "minecraft:overworld",
                (5.75, 70.0, -3.5),
                0,
            )[0]
            self.assertEqual(latest_entity.facing, Facing.EAST)
            self.assertEqual(latest_entity.snapshot_id, "snapshot-new")
            entity_history = store.entity_history(
                "world-a", "minecraft:overworld", "entity-1"
            )
            self_history = store.entity_history(
                "world-a", "minecraft:overworld", "player-1"
            )
            self.assertEqual(
                [(item.x, item.facing) for item in entity_history],
                [(5.75, Facing.EAST), (4.25, Facing.NORTH)],
            )
            self.assertEqual(len(self_history), 2)
            self.assertTrue(all(item.is_self for item in self_history))

    def test_duplicate_snapshot_delivery_is_idempotent_but_conflicts_reject(self) -> None:
        value = snapshot(
            "snapshot-repeat",
            tick=1,
            observed_at_ms=1,
            blocks=(BlockPosition(1, 2, 3, "minecraft:dirt"),),
        )
        conflicting = snapshot(
            "snapshot-repeat",
            tick=1,
            observed_at_ms=1,
            blocks=(BlockPosition(1, 2, 3, "minecraft:grass_block"),),
        )
        with MinecraftPerceptionStore() as store:
            self.assertTrue(store.record_snapshot(value))
            self.assertFalse(store.record_snapshot(value))
            with self.assertRaisesRegex(ValueError, "different data"):
                store.record_snapshot(conflicting)
            self.assertEqual(store.snapshot_count(), 1)

    def test_out_of_order_snapshots_are_kept_without_overwriting_latest_state(self) -> None:
        newest = snapshot(
            "snapshot-latest",
            tick=30,
            observed_at_ms=3_000,
            blocks=(BlockPosition(1, 2, 3, "minecraft:dirt"),),
        )
        stale = snapshot(
            "snapshot-stale",
            tick=29,
            observed_at_ms=2_900,
            blocks=(BlockPosition(1, 2, 3, "minecraft:grass_block"),),
        )

        with MinecraftPerceptionStore() as store:
            store.record_snapshot(newest)
            store.record_snapshot(stale)
            latest = store.blocks_near(
                "world-a", "minecraft:overworld", (1.5, 2.5, 3.5), 0
            )
            self.assertEqual(latest[0].id, "minecraft:dirt")
            self.assertEqual(store.snapshot("snapshot-stale"), stale)

    def test_unreported_blocks_are_not_deleted_or_reclassified(self) -> None:
        seen = snapshot(
            "snapshot-seen",
            tick=1,
            observed_at_ms=1_000,
            blocks=(BlockPosition(7, 8, 9, "minecraft:stone"),),
        )
        later_view = snapshot(
            "snapshot-no-longer-in-view",
            tick=2,
            observed_at_ms=2_000,
            blocks=(),
        )

        with MinecraftPerceptionStore() as store:
            store.record_snapshot(seen)
            store.record_snapshot(later_view)
            nearby = store.blocks_near(
                "world-a", "minecraft:overworld", (7.5, 8.5, 9.5), 0
            )
            history = store.block_history(
                "world-a", "minecraft:overworld", 7, 8, 9
            )

        self.assertEqual(nearby[0].id, "minecraft:stone")
        self.assertEqual([item.id for item in history], ["minecraft:stone"])

    def test_spatial_queries_are_scoped_by_world_dimension_radius_and_type(self) -> None:
        with MinecraftPerceptionStore() as store:
            for value in (
                snapshot(
                    "overworld",
                    tick=1,
                    observed_at_ms=1,
                    blocks=(BlockPosition(1, 64, 1, "minecraft:stone"),),
                    entities=(
                        EntityPosition("zombie-1", 1.5, 64.0, 1.5, Facing.EAST, "minecraft:zombie"),
                    ),
                ),
                snapshot(
                    "nether",
                    tick=1,
                    observed_at_ms=1,
                    blocks=(BlockPosition(1, 64, 1, "minecraft:netherrack"),),
                    world_id="world-a",
                    dimension="minecraft:the_nether",
                ),
                snapshot(
                    "other-world",
                    tick=1,
                    observed_at_ms=1,
                    blocks=(BlockPosition(1, 64, 1, "minecraft:diamond_ore"),),
                    world_id="world-b",
                ),
            ):
                store.record_snapshot(value)

            blocks = store.blocks_near(
                "world-a",
                "minecraft:overworld",
                (0.5, 64.5, 0.5),
                2,
                block_id="minecraft:stone",
            )
            entities = store.entities_near(
                "world-a",
                "minecraft:overworld",
                (0.5, 64.0, 0.5),
                2,
                entity_type="minecraft:zombie",
            )
            self.assertEqual(len(blocks), 1)
            self.assertEqual(len(entities), 1)
            self.assertEqual(store.blocks_near(
                "world-a", "minecraft:overworld", (0.5, 64.5, 0.5), 0
            ), ())

    def test_sqlite_preserves_snapshots_after_reopen(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "minecraft.sqlite"
            value = snapshot(
                "persistent",
                tick=55,
                observed_at_ms=55_000,
                blocks=(BlockPosition(15, 80, -8, "minecraft:oak_log"),),
                entities=(
                    EntityPosition("cow-1", 15.125, 80.0, -8.875, Facing.WEST, "minecraft:cow"),
                ),
            )
            with MinecraftPerceptionStore(path) as store:
                store.record_snapshot(value)
            with MinecraftPerceptionStore(path) as restored:
                self.assertEqual(restored.snapshot("persistent"), value)
                self.assertEqual(restored.snapshot_count(), 1)

    def test_invalid_types_coordinates_and_facing_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "integer"):
            BlockPosition(1.5, 2, 3, "minecraft:stone")
        with self.assertRaisesRegex(ValueError, "numeric"):
            EntityPosition("entity-1", True, 2.0, 3.0, Facing.NORTH)
        with self.assertRaisesRegex(ValueError, "unique"):
            snapshot(
                "duplicate-id",
                tick=1,
                observed_at_ms=1,
                entities=(
                    EntityPosition("player-1", 1.0, 2.0, 3.0, Facing.NORTH),
                ),
            )
        with self.assertRaises(TypeError):
            EntityPosition("entity-1", 1.0, 2.0, 3.0, "North")


if __name__ == "__main__":
    unittest.main()
