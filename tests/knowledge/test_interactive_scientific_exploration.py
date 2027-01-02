from __future__ import annotations

import unittest

from eru.knowledge.core.scientific_environment import EnvironmentExperimentResult
from eru.knowledge.core.interactive_scientific_exploration import (
    InteractiveScientificExplorationSession,
)
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle
from eru.knowledge.core.world_context import WorldContextEngine
from eru.knowledge.core.world_model import WorldModel


def current_legal_action(adapter, action, state):
    return dict(adapter.observe()) == dict(state) and action in adapter.available_actions()


class SequentialBoardAdapter:
    environment_id = "sequential-board-test"

    def __init__(self):
        self.position = 0
        self.hidden_layout = ("mine", "safe")
        self.executed = []

    @property
    def is_terminal(self):
        return self.position >= 2

    def observe(self):
        # The hidden layout is intentionally absent from this interface.
        return {"revealed": str(self.position), "status": "done" if self.is_terminal else "playing"}

    def available_actions(self):
        if self.is_terminal:
            return ()
        return (f"reveal:{self.position}",)

    def execute_action(self, action):
        before = dict(self.observe())
        if action not in self.available_actions():
            raise ValueError("illegal action")
        self.executed.append((before, action))
        self.position += 1
        outcome = "safe_reveal" if self.hidden_layout[self.position - 1] == "safe" else "mine_reveal"
        return EnvironmentExperimentResult(
            self.environment_id, before, outcome, f"board-step:{self.position}"
        )


class InteractiveScientificExplorationTests(unittest.TestCase):
    def test_advances_live_state_without_replaying_or_exposing_hidden_layout(self):
        adapter = SequentialBoardAdapter()
        cycle = ScientificLearningCycle()
        report = InteractiveScientificExplorationSession(
            cycle, adapter,
            action_guard=lambda action, state: current_legal_action(adapter, action, state),
        ).run(max_actions=5)

        self.assertEqual(report.bootstrap_actions, 2)
        self.assertEqual(report.discriminating_experiments, 0)
        self.assertEqual(report.actions_executed, 2)
        self.assertEqual(report.observations_recorded, 2)
        self.assertEqual(report.stop_reason, "ENVIRONMENT_TERMINAL")
        self.assertEqual(
            [state["revealed"] for state, _ in adapter.executed],
            ["0", "1"],
        )
        self.assertEqual(
            [action for _, action in adapter.executed],
            ["reveal:0", "reveal:1"],
        )
        self.assertTrue(all(
            "hidden_layout" not in dict(item.state_before)
            for item in cycle.learning.observations()
        ))

    def test_optional_world_context_tracks_visible_action_transitions(self):
        adapter = SequentialBoardAdapter()
        world = WorldModel(adapter.environment_id)
        context = WorldContextEngine(world)
        report = InteractiveScientificExplorationSession(
            ScientificLearningCycle(),
            adapter,
            context=context,
            action_guard=lambda action, state: current_legal_action(adapter, action, state),
        ).run(max_actions=2)

        self.assertIsNotNone(report.context)
        self.assertEqual(len(context.actions()), 2)
        self.assertTrue(all(item.after_observation_id for item in context.actions()))
        self.assertEqual(len(world.observations()), 3)
        self.assertTrue(all(
            "hidden_layout" not in dict(item.values)
            for item in world.observations()
        ))
        self.assertTrue(any(item.key == "revealed" for item in report.context.changes))

    def test_context_aware_policy_receives_current_context_before_choosing(self):
        adapter = SequentialBoardAdapter()
        world = WorldModel(adapter.environment_id)
        context = WorldContextEngine(world)

        class ContextAwarePolicy:
            def __init__(self):
                self.received = []

            def __call__(self, state, actions):
                raise AssertionError("context-aware method should be used")

            def choose_with_context(self, state, actions, snapshot):
                self.received.append(snapshot)
                self.assert_visible_state = dict(state)
                return actions[0]

        policy = ContextAwarePolicy()
        session = InteractiveScientificExplorationSession(
            ScientificLearningCycle(),
            adapter,
            action_policy=policy,
            context=context,
            use_discriminating_experiments=False,
            action_guard=lambda action, state: current_legal_action(adapter, action, state),
        )

        session.run(max_actions=1)

        self.assertEqual(len(policy.received), 1)
        self.assertEqual(len(policy.received[0].recent_observations), 1)
        self.assertEqual(policy.received[0].environment_id, adapter.environment_id)
        self.assertEqual(policy.assert_visible_state["revealed"], "0")

    def test_action_guard_can_abstain_before_live_environment_execution(self):
        adapter = SequentialBoardAdapter()
        received = []
        session = InteractiveScientificExplorationSession(
            ScientificLearningCycle(),
            adapter,
            use_discriminating_experiments=False,
            action_guard=lambda action, state: received.append((action, dict(state))) or False,
        )
        report = session.run(max_actions=2)
        self.assertEqual(report.stop_reason, "ACTION_GUARD_ABSTAINED")
        self.assertEqual(report.actions_executed, 0)
        self.assertEqual(adapter.executed, [])
        self.assertEqual(received, [("reveal:0", {"revealed": "0", "status": "playing"})])

    def test_action_guard_must_return_a_boolean(self):
        adapter = SequentialBoardAdapter()
        session = InteractiveScientificExplorationSession(
            ScientificLearningCycle(),
            adapter,
            action_guard=lambda action, state: "yes",
        )
        with self.assertRaisesRegex(TypeError, "must return a boolean"):
            session.run(max_actions=1)
        self.assertEqual(adapter.executed, [])

    def test_live_state_change_during_authorization_prevents_execution(self):
        adapter = SequentialBoardAdapter()

        def guard(action, state):
            self.assertEqual(action, "reveal:0")
            self.assertEqual(state["revealed"], "0")
            # Simulate an external actor changing the world while the guard
            # evaluates the captured observation.
            adapter.position = 1
            return True

        report = InteractiveScientificExplorationSession(
            ScientificLearningCycle(),
            adapter,
            use_discriminating_experiments=False,
            action_guard=guard,
        ).run(max_actions=1)

        self.assertEqual(
            report.stop_reason, "LIVE_STATE_CHANGED_AFTER_AUTHORIZATION"
        )
        self.assertEqual(report.actions_executed, 0)
        self.assertEqual(adapter.executed, [])
        self.assertEqual(dict(report.final_observation)["revealed"], "1")

    def test_action_removed_during_authorization_prevents_execution(self):
        class ChangingLegalActionsAdapter(SequentialBoardAdapter):
            def __init__(self):
                super().__init__()
                self.authorization_started = False

            def available_actions(self):
                if self.authorization_started:
                    return ()
                return super().available_actions()

        adapter = ChangingLegalActionsAdapter()

        def guard(action, state):
            adapter.authorization_started = True
            return True

        report = InteractiveScientificExplorationSession(
            ScientificLearningCycle(),
            adapter,
            use_discriminating_experiments=False,
            action_guard=guard,
        ).run(max_actions=1)

        self.assertEqual(
            report.stop_reason, "LIVE_STATE_CHANGED_AFTER_AUTHORIZATION"
        )
        self.assertEqual(report.actions_executed, 0)
        self.assertEqual(adapter.executed, [])

    def test_rejects_context_for_a_different_environment(self):
        adapter = SequentialBoardAdapter()
        context = WorldContextEngine(WorldModel("another-environment"))
        with self.assertRaisesRegex(ValueError, "context environment"):
            InteractiveScientificExplorationSession(
                ScientificLearningCycle(),
                adapter,
                context=context,
                action_guard=lambda action, state: current_legal_action(adapter, action, state),
            )

    def test_rejects_action_policy_choice_outside_current_legal_actions(self):
        adapter = SequentialBoardAdapter()
        session = InteractiveScientificExplorationSession(
            ScientificLearningCycle(),
            adapter,
            action_policy=lambda state, actions: "reveal:999",
            action_guard=lambda action, state: current_legal_action(adapter, action, state),
        )
        with self.assertRaisesRegex(ValueError, "currently legal"):
            session.run(max_actions=1)

    def test_rejects_adapter_result_from_stale_state(self):
        class StaleAdapter(SequentialBoardAdapter):
            def execute_action(self, action):
                return EnvironmentExperimentResult(
                    self.environment_id, {"revealed": "99", "status": "playing"},
                    "anything", "stale",
                )

        adapter = StaleAdapter()
        with self.assertRaisesRegex(ValueError, "different from the current observation"):
            InteractiveScientificExplorationSession(
                ScientificLearningCycle(),
                adapter,
                action_guard=lambda action, state: current_legal_action(adapter, action, state),
            ).run(max_actions=1)

    def test_missing_guard_is_rejected_at_construction(self):
        adapter = SequentialBoardAdapter()
        with self.assertRaises(TypeError):
            InteractiveScientificExplorationSession(ScientificLearningCycle(), adapter)


if __name__ == "__main__":
    unittest.main(verbosity=2)
