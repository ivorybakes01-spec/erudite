from __future__ import annotations

import unittest

from eru.runtime.minecraft_agent import MinecraftRawSnapshot
from eru.runtime.minecraft_navigation import (
    MinecraftNavigationProfile,
    find_local_route,
    keys_for_world_step,
)


PROFILE = MinecraftNavigationProfile(
    passable_blocks=frozenset({"minecraft:air"}),
    support_blocks=frozenset({"minecraft:stone"}),
    hazard_blocks=frozenset({"minecraft:lava", "minecraft:cactus"}),
    fluid_blocks=frozenset({"minecraft:water"}),
)


def snapshot(*, player=(0.5, 64.0, 0.5), blocks=None, entities=None):
    if blocks is None:
        blocks = []
        for x in range(-2, 5):
            for z in range(-2, 4):
                blocks.append({"pos": [x, 63, z], "id": "minecraft:stone"})
                blocks.append({"pos": [x, 64, z], "id": "minecraft:air"})
                blocks.append({"pos": [x, 65, z], "id": "minecraft:air"})
    return MinecraftRawSnapshot.parse({
        "time": 1000,
        "player": {"pos": list(player), "dimension": "minecraft:overworld"},
        "blocks": blocks,
        "entities": entities or [],
        "chat": [],
    })


class MinecraftLocalNavigationTests(unittest.TestCase):
    def test_finds_shortest_route_inside_observed_walkable_cells(self):
        result = find_local_route(snapshot(), (3, 64, 2), PROFILE)
        self.assertEqual(result.status, "ROUTE_FOUND")
        self.assertEqual(result.path[0], (0, 64, 0))
        self.assertEqual(result.path[-1], (3, 64, 2))
        self.assertEqual(len(result.path) - 1, 5)

    def test_routes_around_a_wall_without_crossing_it(self):
        sample = snapshot()
        # Block the direct middle cell with a solid block at player height.
        blocks = [dict(item) for item in sample.blocks]
        blocks = [
            item for item in blocks
            if tuple(item["pos"]) != (1, 64, 0)
        ]
        blocks.append({"pos": [1, 64, 0], "id": "minecraft:stone"})
        result = find_local_route(
            snapshot(blocks=blocks), (2, 64, 0), PROFILE
        )
        self.assertEqual(result.status, "ROUTE_FOUND")
        self.assertNotIn((1, 64, 0), result.path)

    def test_never_treats_missing_blocks_as_air(self):
        sample = snapshot()
        sparse = [
            item for item in sample.blocks
            if tuple(item["pos"]) in {(0, 63, 0), (0, 64, 0), (0, 65, 0)}
        ]
        result = find_local_route(snapshot(blocks=sparse), (1, 64, 0), PROFILE)
        self.assertEqual(result.status, "UNSAFE_OR_UNKNOWN_DESTINATION")

    def test_avoids_hazards_and_fluids(self):
        sample = snapshot()
        blocks = [dict(item) for item in sample.blocks]
        blocks = [
            item for item in blocks
            if tuple(item["pos"]) != (1, 63, 0)
        ]
        blocks.append({"pos": [1, 63, 0], "id": "minecraft:lava"})
        result = find_local_route(snapshot(blocks=blocks), (2, 64, 0), PROFILE)
        self.assertEqual(result.status, "ROUTE_FOUND")
        self.assertNotIn((1, 64, 0), result.path)

    def test_avoids_observed_entities(self):
        result = find_local_route(
            snapshot(entities=[{
                "uuid": "mob", "id": "minecraft:zombie", "pos": [1.5, 64.0, 0.5]
            }]),
            (2, 64, 0),
            PROFILE,
        )
        self.assertEqual(result.status, "ROUTE_FOUND")
        self.assertNotIn((1, 64, 0), result.path)

    def test_waits_until_player_is_grounded_before_routing(self):
        result = find_local_route(
            snapshot(player=(0.5, 64.4, 0.5)), (2, 64, 0), PROFILE
        )
        self.assertEqual(result.status, "UNSTABLE_PLAYER_HEIGHT")

    def test_entity_above_feet_still_blocks_head_clearance(self):
        result = find_local_route(
            snapshot(entities=[{
                "uuid": "mob", "id": "minecraft:zombie", "pos": [1.5, 65.0, 0.5]
            }]),
            (2, 64, 0),
            PROFILE,
        )
        self.assertEqual(result.status, "ROUTE_FOUND")
        self.assertNotIn((1, 64, 0), result.path)

    def test_refuses_vertical_route_and_reports_already_there(self):
        vertical = find_local_route(snapshot(), (0, 65, 0), PROFILE)
        same = find_local_route(snapshot(), (0, 64, 0), PROFILE)
        self.assertEqual(vertical.status, "UNSUPPORTED_VERTICAL_ROUTE")
        self.assertEqual(same.status, "ALREADY_THERE")

    def test_entity_or_block_conflicts_do_not_become_safe_cells(self):
        sample = snapshot()
        blocks = [dict(item) for item in sample.blocks]
        blocks.append({"pos": [1, 64, 0], "id": "minecraft:stone"})
        result = find_local_route(snapshot(blocks=blocks), (1, 64, 0), PROFILE)
        self.assertNotEqual(result.status, "ROUTE_FOUND")

    def test_route_search_respects_expansion_budget(self):
        result = find_local_route(
            snapshot(), (3, 64, 2), PROFILE, max_expanded_cells=1
        )
        self.assertEqual(result.status, "SEARCH_LIMIT")
        self.assertLessEqual(result.expanded_cells, 1)

    def test_unknown_start_is_not_assumed_walkable(self):
        sample = snapshot()
        sparse = [
            item for item in sample.blocks
            if tuple(item["pos"]) not in {(0, 63, 0), (0, 64, 0), (0, 65, 0)}
        ]
        result = find_local_route(snapshot(blocks=sparse), (2, 64, 0), PROFILE)
        self.assertEqual(result.status, "UNSAFE_OR_UNKNOWN_START")


    def test_camera_relative_keys_cover_cardinal_and_diagonal_yaws(self):
        self.assertEqual(keys_for_world_step(0, (0, 64, 0), (1, 64, 0)), ("d",))
        self.assertEqual(keys_for_world_step(0, (0, 64, 0), (0, 64, 1)), ("w",))
        self.assertEqual(keys_for_world_step(90, (0, 64, 0), (1, 64, 0)), ("s",))
        self.assertEqual(keys_for_world_step(45, (0, 64, 0), (1, 64, 0)), ("s", "d"))

    def test_camera_relative_keys_reject_missing_yaw_and_non_cardinal_steps(self):
        with self.assertRaisesRegex(ValueError, "finite numeric"):
            keys_for_world_step(None, (0, 64, 0), (1, 64, 0))
        with self.assertRaisesRegex(ValueError, "cardinal"):
            keys_for_world_step(0, (0, 64, 0), (1, 65, 0))

    def test_camera_relative_keys_reject_off_axis_yaw_that_would_drift(self):
        with self.assertRaisesRegex(ValueError, "camera yaw is not aligned"):
            keys_for_world_step(22.5, (0, 64, 0), (1, 64, 0))

    def test_profile_loader_rejects_unknown_fields(self):
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            path.write_text(json.dumps({
                "schema_version": 1,
                "passable_blocks": ["minecraft:air"],
                "support_blocks": ["minecraft:stone"],
                "hazard_blocks": [],
                "fluid_blocks": [],
                "execute_python": True,
            }))
            with self.assertRaises(ValueError):
                MinecraftNavigationProfile.load(path)


if __name__ == "__main__":
    unittest.main()
