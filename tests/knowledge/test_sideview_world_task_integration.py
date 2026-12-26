from __future__ import annotations

import unittest

from demos.object_world_web.server import SandboxSession
from eru.knowledge.core.world_task_generation import (
    WorldTaskKind,
    WorldTaskStatus,
)


class SideViewWorldTaskIntegrationTests(unittest.TestCase):
    def test_initial_snapshot_is_recorded_without_creating_facts_or_actions(self):
        session = SandboxSession(seed=17)

        self.assertEqual(len(session.task_world.observations()), 1)
        self.assertEqual(session.world.history, [])
        self.assertEqual(session.task_observation.cycle.tasks(), ())
        self.assertEqual(session.public_state()["investigations"], [])

    def test_player_control_generates_and_surfaces_an_investigation_request(self):
        session = SandboxSession(seed=17)
        session.set_mode("player")
        actions = session.world.available_actions()
        self.assertTrue(actions)
        action = actions[0]

        state = session.player_action(action)

        tasks = session.task_observation.cycle.tasks()
        self.assertTrue(tasks)
        self.assertTrue(any(
            task.kind is WorldTaskKind.INVESTIGATE_CHANGE for task in tasks
        ))
        self.assertEqual(len(session.world.history), 1)
        self.assertEqual(state["decisions"][-1]["actor"], "YOU")
        self.assertTrue(state["investigations"])
        self.assertTrue(any(
            item["status"] == WorldTaskStatus.ACCEPTED.value
            and item["request"] is not None
            and item["request"]["question"]
            for item in state["investigations"]
        ))

    def test_eru_curiosity_actions_also_feed_the_same_task_pipeline(self):
        session = SandboxSession(seed=17)

        state = session.step()

        self.assertEqual(len(session.world.history), 1)
        self.assertEqual(len(session.task_world.observations()), 2)
        self.assertTrue(session.task_observation.cycle.tasks())
        self.assertTrue(state["investigations"])
        self.assertEqual(state["decisions"][-1]["actor"], "ERU")


if __name__ == "__main__":
    unittest.main()
