from __future__ import annotations

import unittest

from eru.knowledge.core.interactive_scientific_exploration import (
    InteractiveScientificExplorationSession,
)
from eru.knowledge.core.object_world_environment import (
    LeastTriedActionPolicy,
    ObjectWorldAdapter,
)
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle


class ObjectWorldEnvironmentTests(unittest.TestCase):
    def test_world_is_visible_and_has_no_terminal_condition(self):
        world = ObjectWorldAdapter()
        state = world.observe()
        self.assertEqual(state["agent_position"], "1,1")
        self.assertEqual(state["crate_position"], "1,2")
        self.assertEqual(state["lamp_state"], "OFF")
        self.assertIn("A", state["map"])
        self.assertIn("C", state["map"])
        self.assertIn("V", state["map"])
        self.assertFalse(world.is_terminal)
        self.assertNotIn("goal", state)
        self.assertNotIn("win", state)
        self.assertNotIn("loss", state)

    def test_moving_changes_agent_position(self):
        world = ObjectWorldAdapter()
        before = dict(world.observe())
        result = world.execute_action("move:north")
        self.assertEqual(result.state_before, before)
        self.assertEqual(world.observe()["agent_position"], "0,1")
        self.assertEqual(result.outcome, "AGENT_MOVED_NORTH")
        self.assertEqual(dict(world.history[-1].state_after), dict(world.observe()))

    def test_pushing_changes_crate_position_without_moving_agent(self):
        world = ObjectWorldAdapter()
        before_agent = world.observe()["agent_position"]
        self.assertIn("push:crate:east", world.available_actions())
        world.execute_action("push:crate:east")
        self.assertEqual(world.observe()["crate_position"], "1,3")
        self.assertEqual(world.observe()["agent_position"], before_agent)

    def test_interacting_with_lever_changes_lamp(self):
        world = ObjectWorldAdapter()
        self.assertIn("interact:lever", world.available_actions())
        result = world.execute_action("interact:lever")
        self.assertEqual(result.outcome, "LAMP_TURNED_ON")
        self.assertEqual(world.observe()["lamp_state"], "ON")
        world.execute_action("interact:lever")
        self.assertEqual(world.observe()["lamp_state"], "OFF")

    def test_objects_occupy_their_cells_and_cannot_be_walked_through(self):
        world = ObjectWorldAdapter()
        self.assertNotIn("move:east", world.available_actions())
        self.assertNotIn("move:south", world.available_actions())

    def test_rejects_action_not_in_current_action_list(self):
        world = ObjectWorldAdapter()
        with self.assertRaisesRegex(ValueError, "not currently available"):
            world.execute_action("move:east")  # the crate occupies that cell

    def test_endless_session_records_changes_and_stops_only_at_budget(self):
        world = ObjectWorldAdapter()
        cycle = ScientificLearningCycle()
        policy = LeastTriedActionPolicy()
        report = InteractiveScientificExplorationSession(
            cycle,
            world,
            action_policy=policy,
            use_discriminating_experiments=False,
            action_guard=lambda action, state: (
                dict(world.observe()) == dict(state)
                and action in world.available_actions()
            ),
        ).run(max_actions=10)

        self.assertEqual(report.actions_executed, 10)
        self.assertEqual(report.observations_recorded, 10)
        self.assertEqual(report.stop_reason, "ACTION_BUDGET_REACHED")
        self.assertFalse(world.is_terminal)
        self.assertEqual(len(world.history), 10)
        self.assertEqual(len(cycle.learning.observations()), 10)
        self.assertTrue(all(
            dict(item.state_before) == dict(transition.state_before)
            for item, transition in zip(cycle.learning.observations(), world.history)
        ))
        self.assertTrue(any(
            transition.state_before != transition.state_after
            for transition in world.history
        ))
        self.assertTrue(all(
            "layout" not in dict(item.state_before)
            and "hidden_objects" not in dict(item.state_before)
            for item in cycle.learning.observations()
        ))

    def test_least_tried_policy_only_returns_a_currently_available_action(self):
        world = ObjectWorldAdapter()
        policy = LeastTriedActionPolicy()
        for _ in range(8):
            actions = world.available_actions()
            selected = policy(world.observe(), actions)
            self.assertIn(selected, actions)
            world.execute_action(selected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
