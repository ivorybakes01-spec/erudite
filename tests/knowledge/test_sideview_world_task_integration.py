from __future__ import annotations

import unittest

from demos.object_world_web.server import SandboxSession
from eru.knowledge.core.sideview_sandbox_environment import (
    SideViewWorldObservationAdapter,
)


class SideViewWorldTaskIntegrationTests(unittest.TestCase):
    def test_initial_snapshot_is_recorded_without_creating_facts_or_actions(self):
        session = SandboxSession(seed=17)

        self.assertEqual(len(session.task_world.observations()), 1)
        self.assertEqual(session.world.history, [])
        self.assertEqual(session.task_observation.cycle.tasks(), ())
        self.assertEqual(session.public_state()["investigations"], [])

    def test_player_movement_does_not_create_camera_or_position_investigations(self):
        session = SandboxSession(seed=17)
        adapter = SideViewWorldObservationAdapter(session.world)
        initial = adapter.observe()

        self.assertTrue(initial)
        self.assertTrue(all(key.startswith("tile:") for key in initial))
        session.set_mode("player")
        action = session.world.available_actions()[0]

        state = session.player_action(action)

        self.assertEqual(len(session.world.history), 1)
        self.assertEqual(state["decisions"][-1]["actor"], "YOU")
        self.assertEqual(session.task_observation.cycle.tasks(), ())
        self.assertEqual(state["investigations"], [])

    def test_terrain_modification_is_exposed_as_coordinate_stable_change(self):
        session = SandboxSession(seed=17)
        adapter = SideViewWorldObservationAdapter(session.world)
        before = adapter.observe()

        # The projection uses world coordinates and omits camera/player metadata.
        self.assertTrue(before)
        self.assertTrue(all(key.startswith("tile:") for key in before))
        self.assertNotIn("viewport", before)
        self.assertNotIn("camera_origin", before)
        self.assertNotIn("agent_position", before)

        # A newly exposed cell is new coverage, not a change to an old cell.
        session.world.execute_action(session.world.available_actions()[0])
        after = adapter.observe()
        changed_existing = {
            key for key, value in after.items()
            if key in before and before[key] != value
        }
        self.assertEqual(changed_existing, set())

    def test_eru_curiosity_actions_also_feed_the_same_task_pipeline(self):
        session = SandboxSession(seed=17)

        state = session.step()

        self.assertEqual(len(session.world.history), 1)
        self.assertEqual(len(session.task_world.observations()), 2)
        # Ordinary movement changes the agent marker, not the observed terrain.
        self.assertEqual(session.task_observation.cycle.tasks(), ())
        self.assertEqual(state["investigations"], [])
        self.assertEqual(state["decisions"][-1]["actor"], "ERU")


if __name__ == "__main__":
    unittest.main()
