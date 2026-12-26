from __future__ import annotations

import unittest

from eru.knowledge.core.world_model import WorldModel
from eru.knowledge.core.world_task_cycle import WorldTaskCycle
from eru.knowledge.core.world_task_generation import (
    WorldTask,
    WorldTaskKind,
    WorldTaskStatus,
)
from eru.knowledge.core.world_task_pursuit import (
    WorldTaskPursuitPolicy,
    observation_request_for,
)


class WorldTaskPursuitTests(unittest.TestCase):
    def make_cycle_report(self):
        world = WorldModel("pursuit-test")
        first, _ = world.observe({"door": "closed"}, source="test")
        world.register_entity(first.id)
        second, _ = world.observe({"door": "open"}, source="test")
        cycle = WorldTaskCycle()
        report = cycle.review(world)
        return cycle, report, first, second

    def test_policy_accepts_top_ranked_and_returns_observation_request(self):
        cycle, report, _, _ = self.make_cycle_report()

        result = WorldTaskPursuitPolicy(max_acceptances=1).decide(report, cycle)

        self.assertEqual(len(result.accepted_task_ids), 1)
        self.assertEqual(len(result.observation_requests), 1)
        request = result.observation_requests[0]
        self.assertEqual(request.environment_id, "pursuit-test")
        self.assertTrue(request.question)
        accepted = next(task for task in cycle.tasks() if task.id == request.task_id)
        self.assertIs(accepted.status, WorldTaskStatus.ACCEPTED)

    def test_acceptance_budget_defers_lower_ranked_tasks(self):
        cycle, report, _, _ = self.make_cycle_report()

        result = WorldTaskPursuitPolicy(max_acceptances=1).decide(report, cycle)

        self.assertEqual(len(result.accepted_task_ids), 1)
        self.assertTrue(any(
            item.reason == "ACCEPTANCE_BUDGET_REACHED"
            for item in result.decisions
        ))

    def test_utility_threshold_can_defer_every_task(self):
        cycle, report, _, _ = self.make_cycle_report()

        result = WorldTaskPursuitPolicy(minimum_utility=1.0).decide(report, cycle)

        self.assertEqual(result.accepted_task_ids, ())
        self.assertTrue(result.decisions)
        self.assertTrue(all(
            item.reason == "UTILITY_BELOW_MINIMUM"
            for item in result.decisions
        ))
        self.assertTrue(all(
            task.status is WorldTaskStatus.PROPOSED
            for task in cycle.tasks()
        ))

    def test_decision_is_idempotent_after_tasks_are_accepted(self):
        cycle, report, _, _ = self.make_cycle_report()
        policy = WorldTaskPursuitPolicy(max_acceptances=2)

        first = policy.decide(report, cycle)
        second = policy.decide(report, cycle)

        self.assertTrue(first.accepted_task_ids)
        self.assertEqual(second.decisions, ())

    def test_stale_review_cannot_drive_pursuit_decisions(self):
        cycle, old_report, _, _ = self.make_cycle_report()
        world = WorldModel("pursuit-test")
        world.observe({"window": "open"}, source="test")
        cycle.review(world)

        with self.assertRaises(ValueError):
            WorldTaskPursuitPolicy().decide(old_report, cycle)

    def test_invalid_policy_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            WorldTaskPursuitPolicy(minimum_utility=1.1)
        with self.assertRaises(ValueError):
            WorldTaskPursuitPolicy(max_acceptances=0)
        with self.assertRaises(TypeError):
            WorldTaskPursuitPolicy(minimum_utility=True)

    def test_request_requires_accepted_task(self):
        task = WorldTask(
            id="task-1",
            environment_id="env",
            kind=WorldTaskKind.IDENTIFY_ENTITY,
            status=WorldTaskStatus.PROPOSED,
            evidence_observation_ids=("obs-1",),
            target_entity_id="entity-1",
            required_output=("ENTITY_IDENTITY",),
        )
        with self.assertRaises(ValueError):
            observation_request_for(task)

    def test_identification_request_is_about_the_target_entity(self):
        task = self.make_task(WorldTaskKind.IDENTIFY_ENTITY)
        request = observation_request_for(task)
        self.assertEqual(request.target_kind, "ENTITY")
        self.assertEqual(request.target_id, "entity-1")

    def test_classification_request_does_not_assume_a_type(self):
        task = self.make_task(WorldTaskKind.CLASSIFY_ENTITY)
        request = observation_request_for(task)
        self.assertEqual(request.target_kind, "ENTITY_TYPE")
        self.assertIn("if any", request.question)

    def test_change_request_does_not_assume_a_cause(self):
        task = self.make_task(WorldTaskKind.INVESTIGATE_CHANGE)
        request = observation_request_for(task)
        self.assertEqual(request.target_kind, "STATE_KEY")
        self.assertIn("Do not assume a cause", request.question)

    def test_property_request_does_not_transfer_reference_value(self):
        task = self.make_task(WorldTaskKind.OBSERVE_PROPERTY)
        request = observation_request_for(task)
        self.assertEqual(request.target_kind, "ENTITY_PROPERTY")
        self.assertIn("directly observable", request.question)
        self.assertEqual(request.target_id, "entity-1")

    @staticmethod
    def make_task(kind):
        fields = {
            "id": f"task-{kind.value}",
            "environment_id": "env",
            "kind": kind,
            "status": WorldTaskStatus.ACCEPTED,
            "evidence_observation_ids": ("obs-1", "obs-2")
            if kind is WorldTaskKind.INVESTIGATE_CHANGE
            else ("obs-1",),
            "target_entity_id": "entity-1",
            "required_output": ("RESULT_OR_UNOBSERVED",),
        }
        if kind is WorldTaskKind.INVESTIGATE_CHANGE:
            fields.update({
                "state_key": "door",
                "previous_value": "closed",
                "current_value": "open",
            })
        elif kind is WorldTaskKind.OBSERVE_PROPERTY:
            fields.update({
                "property_name": "color",
                "reference_entity_id": "entity-2",
            })
        return WorldTask(**fields)


if __name__ == "__main__":
    unittest.main()
