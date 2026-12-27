from __future__ import annotations

import unittest

from eru.knowledge.core.world_model import WorldModel
from eru.knowledge.core.world_context import WorldContextEngine
from eru.knowledge.core.world_task_generation import WorldTaskKind
from eru.knowledge.core.world_task_observation_session import (
    WorldTaskObservationSession,
)


class FakeEnvironment:
    environment_id = "live-test-world"

    def __init__(self):
        self.state = {"door": "closed"}
        self.observe_calls = 0
        self.action_calls = 0

    def observe(self):
        self.observe_calls += 1
        return dict(self.state)

    def available_actions(self):
        self.action_calls += 1
        raise AssertionError("observation session must not request actions")

    def execute_action(self, action):
        self.action_calls += 1
        raise AssertionError("observation session must not execute actions")


class WorldTaskObservationSessionTests(unittest.TestCase):
    def setUp(self):
        self.world = WorldModel("live-test-world")
        self.session = WorldTaskObservationSession(self.world)
        self.environment = FakeEnvironment()

    def test_live_snapshot_is_recorded_and_reviewed(self):
        report = self.session.observe_environment(self.environment)

        self.assertEqual(report.observation.environment_id, "live-test-world")
        self.assertEqual(dict(report.observation.values), {"door": "closed"})
        self.assertEqual(report.changes[0].key, "door")
        self.assertEqual(report.changes[0].previous_value, None)
        self.assertEqual(report.changes[0].current_value, "closed")
        self.assertEqual(report.cycle.environment_id, "live-test-world")
        self.assertEqual(self.environment.observe_calls, 1)

    def test_later_live_change_generates_investigation(self):
        self.session.observe_environment(self.environment)
        self.environment.state["door"] = "open"

        report = self.session.observe_environment(self.environment)

        self.assertEqual(len(report.changes), 1)
        change_tasks = [
            task for task in report.cycle.newly_proposed
            if task.kind is WorldTaskKind.INVESTIGATE_CHANGE
        ]
        self.assertEqual(len(change_tasks), 1)
        self.assertEqual(change_tasks[0].previous_value, "closed")
        self.assertEqual(change_tasks[0].current_value, "open")
        self.assertEqual(len(change_tasks[0].evidence_observation_ids), 2)

    def test_repeated_unchanged_snapshot_does_not_create_duplicate_task(self):
        first = self.session.observe_environment(self.environment)
        second = self.session.observe_environment(self.environment)

        self.assertEqual(first.cycle.newly_proposed, ())
        self.assertEqual(second.cycle.newly_proposed, ())
        self.assertEqual(second.changes, ())

    def test_observation_session_never_requests_or_executes_actions(self):
        self.session.observe_environment(self.environment)
        self.environment.state["door"] = "open"
        self.session.observe_environment(self.environment)

        self.assertEqual(self.environment.action_calls, 0)

    def test_environment_id_must_match_world(self):
        self.environment.environment_id = "different-world"
        with self.assertRaises(ValueError):
            self.session.observe_environment(self.environment)

    def test_environment_must_expose_observe(self):
        class NoObserver:
            environment_id = "live-test-world"

        with self.assertRaises(TypeError):
            self.session.observe_environment(NoObserver())

    def test_observation_must_be_a_mapping(self):
        class InvalidObserver:
            environment_id = "live-test-world"

            def observe(self):
                return ["not", "a", "mapping"]

        with self.assertRaises(TypeError):
            self.session.observe_environment(InvalidObserver())

    def test_observation_report_can_include_bounded_context(self):
        world = WorldModel("live-test-world")
        context = WorldContextEngine(world)
        session = WorldTaskObservationSession(world, context=context)
        first = session.record({"door": "closed"}, source="sensor")
        second = session.record({"door": "open"}, source="sensor")

        self.assertIsNotNone(first.context)
        self.assertEqual(second.context.current_observation.id, second.observation.id)
        self.assertEqual(second.context.changes[0].key, "door")

    def test_context_engine_must_use_the_session_world(self):
        with self.assertRaises(ValueError):
            WorldTaskObservationSession(
                self.world, context=WorldContextEngine(WorldModel("other-world"))
            )

    def test_caller_supplied_snapshot_path(self):
        report = self.session.record(
            {"lever": "down"}, source="manual-observer", observed_at="t1"
        )

        self.assertEqual(report.observation.source, "manual-observer")
        self.assertEqual(report.observation.observed_at, "t1")
        self.assertEqual(dict(report.observation.values), {"lever": "down"})


if __name__ == "__main__":
    unittest.main()
