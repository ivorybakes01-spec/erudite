from __future__ import annotations

import unittest

from eru.knowledge.core.interactive_scientific_exploration import InteractiveScientificExplorationSession
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle
from demos.object_world_web.server import SandboxSession
from eru.knowledge.core.sideview_sandbox_environment import (
    CuriosityPolicy, SideViewSandbox, STONE, DIRT, EMPTY,
)


class SideViewSandboxTests(unittest.TestCase):
    def test_world_exposes_viewport_inventory_and_no_terminal_goal(self):
        world = SideViewSandbox(seed=17)
        state = world.observe()
        self.assertEqual(len(state["viewport"].split("/")), world.VIEW_HEIGHT)
        self.assertEqual(len(state["viewport"].split("/")[0]), world.VIEW_WIDTH)
        self.assertIn("@", state["viewport"])
        self.assertIn("dirt:0", state["inventory"])
        self.assertFalse(world.is_terminal)
        self.assertNotIn("hidden_map", state)
        self.assertNotIn("goal", state)

    def test_mining_changes_terrain_and_adds_inventory(self):
        world = SideViewSandbox(seed=17)
        x, y = world._agent_x, world._agent_y
        world._tiles[y][x + 1] = STONE
        self.assertIn("mine:right", world.available_actions())
        result = world.execute_action("mine:right")
        self.assertEqual(result.outcome, "COLLECTED_STONE")
        self.assertEqual(world._inventory["stone"], 1)
        self.assertEqual(world._tiles[y][x + 1], EMPTY)
        self.assertEqual(dict(world.history[-1].after), dict(world.observe()))

    def test_placing_a_collected_block_changes_the_world(self):
        world = SideViewSandbox(seed=17)
        x, y = world._agent_x, world._agent_y
        world._tiles[y][x + 1] = STONE
        world.execute_action("mine:right")
        self.assertIn("place:right", world.available_actions())
        result = world.execute_action("place:right")
        self.assertEqual(result.outcome, "PLACED_STONE")
        self.assertEqual(world._tiles[y][x + 1], STONE)
        self.assertEqual(world._inventory["stone"], 0)

    def test_grass_can_be_mined_as_dirt(self):
        world = SideViewSandbox(seed=17)
        x, y = world._agent_x, world._agent_y
        world._tiles[y + 1][x] = "G"
        world._object_ids[y + 1][x] = world._new_object_id()
        result = world.execute_action("mine:down")
        self.assertEqual(result.outcome, "COLLECTED_DIRT")
        self.assertEqual(world._inventory["dirt"], 1)

    def test_digging_supporting_ground_causes_player_to_fall(self):
        world = SideViewSandbox(seed=17)
        x, y = world._agent_x, world._agent_y
        # Make a two-cell shaft below the player with a solid floor beneath it.
        world._tiles[y + 1][x] = DIRT
        world._object_ids[y + 1][x] = world._new_object_id()
        world._tiles[y + 2][x] = DIRT
        world._object_ids[y + 2][x] = world._new_object_id()
        original_y = world._agent_y
        world.execute_action("mine:down")
        self.assertEqual(world._agent_y, original_y + 1)
        self.assertEqual(world._tiles[world._agent_y + 1][x], DIRT)

    def test_jump_requires_ground_support_and_cannot_be_repeated_in_midair(self):
        world = SideViewSandbox(seed=17)
        self.assertIn("jump", world.available_actions())
        world.execute_action("jump")
        self.assertNotIn("jump", world.available_actions())

    def test_experience_records_relative_position_and_object_identity(self):
        world = SideViewSandbox(seed=17)
        x, y = world._agent_x, world._agent_y
        world._tiles[y][x + 1] = STONE
        object_id = world._new_object_id()
        world._object_ids[y][x + 1] = object_id
        result = world.execute_action("mine:right")
        before = dict(result.state_before)
        self.assertEqual(before["target_relative_x"], "1")
        self.assertEqual(before["target_relative_y"], "0")
        self.assertEqual(before["target_relation"], "RIGHT_OF_PLAYER")
        self.assertEqual(before["target_object_id"], object_id)
        self.assertEqual(before["target_tile"], STONE)
        self.assertEqual(before["agent_x"], str(x))
        self.assertEqual(before["agent_y"], str(y))

    def test_same_relative_relation_is_recorded_at_different_world_coordinates(self):
        world = SideViewSandbox(seed=17)
        experiences = []
        for x, y in ((12, 8), (31, 10)):
            world._agent_x, world._agent_y = x, y
            world._tiles[y][x + 1] = STONE
            world._object_ids[y][x + 1] = world._new_object_id()
            experiences.append(dict(world.execute_action("mine:right").state_before))
        first, second = experiences
        self.assertEqual(first["target_relation"], second["target_relation"])
        self.assertEqual(first["target_relative_x"], second["target_relative_x"])
        self.assertEqual(first["target_relative_y"], second["target_relative_y"])
        self.assertNotEqual(first["target_x"], second["target_x"])
        self.assertNotEqual(first["target_object_id"], second["target_object_id"])

    def test_rejects_actions_that_are_not_currently_legal(self):
        world = SideViewSandbox(seed=17)
        with self.assertRaisesRegex(ValueError, "not currently available"):
            world.execute_action("mine:right")

    def test_generic_session_records_each_action_and_keeps_world_open(self):
        world = SideViewSandbox(seed=23)
        cycle = ScientificLearningCycle()
        policy = CuriosityPolicy()
        report = InteractiveScientificExplorationSession(
            cycle, world, action_policy=policy,
            use_discriminating_experiments=False,
            action_guard=lambda action, state: (
                dict(world.observe()) == dict(state)
                and action in world.available_actions()
            ),
        ).run(max_actions=8)
        self.assertEqual(report.actions_executed, 8)
        self.assertEqual(report.observations_recorded, 8)
        self.assertEqual(len(cycle.learning.observations()), 8)
        self.assertEqual(len(world.history), 8)
        self.assertFalse(world.is_terminal)
        self.assertEqual(report.stop_reason, "ACTION_BUDGET_REACHED")
        self.assertTrue(all(
            dict(observation.state_before) == dict(transition.before)
            for observation, transition in zip(cycle.learning.observations(), world.history)
        ))



    def test_player_mode_records_human_actions_for_eru_to_observe(self):
        session = SandboxSession(seed=17)
        session.set_mode("player")
        x, y = session.world._agent_x, session.world._agent_y
        session.world._tiles[y][x + 1] = STONE
        state = session.player_action("mine:right")
        observations = session.cycle.learning.observations()
        self.assertEqual(len(observations), 1)
        self.assertEqual(observations[0].action, "mine:right")
        self.assertEqual(observations[0].outcome, "COLLECTED_STONE")
        self.assertTrue(observations[0].source.startswith("human-player:"))
        self.assertEqual(state["decisions"][-1]["actor"], "YOU")
        self.assertEqual(state["inventory"]["stone"], 1)

    def test_player_mode_cannot_accidentally_run_eru_policy(self):
        session = SandboxSession(seed=17)
        session.set_mode("player")
        with self.assertRaisesRegex(ValueError, "switch to Eru curiosity mode"):
            session.step()

    def test_curiosity_policy_visits_new_positions_instead_of_bouncing(self):
        world = SideViewSandbox(seed=41)
        policy = CuriosityPolicy()
        actions_taken = []
        for _ in range(10):
            actions = world.available_actions()
            selected = policy(world.observe(), actions)
            self.assertIn(selected, actions)
            actions_taken.append(selected)
            world.execute_action(selected)
        self.assertGreaterEqual(len(policy.visited_positions), 6)
        for first, second in zip(actions_taken, actions_taken[1:]):
            self.assertFalse(
                (first == "move:left" and second == "move:right")
                or (first == "move:right" and second == "move:left")
            )

    def test_curiosity_generalizes_interaction_classes_across_coordinates(self):
        policy = CuriosityPolicy()
        first_state = {
            "agent_position": "8,10",
            "adjacent_right_type": STONE,
        }
        self.assertEqual(policy(first_state, ("mine:right",)), "mine:right")
        second_state = {
            "agent_position": "31,10",
            "adjacent_right_type": STONE,
        }
        self.assertEqual(
            policy(second_state, ("mine:right", "move:left")),
            "move:left",
        )

    def test_curiosity_does_not_prioritize_repeated_block_placement(self):
        policy = CuriosityPolicy()
        state = {
            "agent_position": "8,10",
            "adjacent_right_type": EMPTY,
        }
        selected = policy(state, ("place:right", "move:left"))
        self.assertEqual(selected, "move:left")

    def test_curiosity_clears_obstacle_ahead_before_reversing(self):
        policy = CuriosityPolicy()
        policy.preferred_direction = "right"
        policy.visited_columns.add(8)
        policy.column_visits[8] = 1
        state = {
            "agent_position": "8,10",
            "adjacent_right_type": "T",
            "adjacent_left_type": EMPTY,
        }
        self.assertEqual(
            policy(state, ("move:left", "mine:right")),
            "mine:right",
        )

    def test_curiosity_does_not_dig_below_player_when_a_route_is_open(self):
        policy = CuriosityPolicy()
        state = {
            "agent_position": "8,10",
            "adjacent_down_type": "G",
        }
        self.assertEqual(
            policy(state, ("mine:down", "move:right")),
            "move:right",
        )

    def test_curiosity_tracks_actual_column_after_gravity_changes_y(self):
        policy = CuriosityPolicy()
        first = {"agent_position": "8,10"}
        self.assertEqual(policy(first, ("move:right",)), "move:right")

        # The player lands at a different height after moving right.
        second = {"agent_position": "9,12"}
        self.assertEqual(
            policy(second, ("move:left", "move:right")),
            "move:right",
        )
        self.assertIn(9, policy.visited_columns)
        self.assertIn((8, 9, "move:right"), policy.tried_transitions)

    def test_curiosity_jumps_over_rising_terrain_instead_of_reversing(self):
        policy = CuriosityPolicy()
        policy.preferred_direction = "right"
        # Match the real exploration state: the agent has swept from column
        # 8 through 14, and the left-hand route is already explored.
        policy.visited_columns.update(range(8, 15))
        policy.column_visits.update({column: 1 for column in range(8, 15)})

        selected = policy(
            {"agent_position": "14,13"},
            ("move:left", "jump"),
        )

        self.assertEqual(selected, "jump")

    def test_curiosity_keeps_sweep_direction_when_forward_transition_was_tried(self):
        policy = CuriosityPolicy()
        policy.preferred_direction = "right"
        policy.visited_columns.update({7, 8, 9})
        policy.column_visits.update({7: 2, 8: 1, 9: 2})
        policy.tried_transitions.add((8, 9, "move:right"))

        selected = policy(
            {"agent_position": "8,10"},
            ("move:left", "move:right"),
        )
        self.assertEqual(selected, "move:right")

    def test_policy_only_selects_currently_available_actions(self):
        world = SideViewSandbox(seed=41)
        policy = CuriosityPolicy()
        for _ in range(12):
            actions = world.available_actions()
            selected = policy(world.observe(), actions)
            self.assertIn(selected, actions)
            world.execute_action(selected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
