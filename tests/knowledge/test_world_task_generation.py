from __future__ import annotations

import unittest

from eru.knowledge.core.world_model import WorldModel
from eru.knowledge.core.world_task_generation import (
    WorldTaskGenerator,
    WorldTaskKind,
    WorldTaskStatus,
)


class WorldTaskGenerationTests(unittest.TestCase):
    def setUp(self):
        self.world = WorldModel("task-test-world")
        self.first, _ = self.world.observe(
            {"door": "closed", "area": "unknown"}, source="sensor"
        )
        self.generator = WorldTaskGenerator(default_step_budget=3)

    def test_unknown_entity_generates_identity_investigation(self):
        entity = self.world.register_entity(self.first.id)
        tasks = self.generator.generate(self.world)
        self.assertEqual(len(tasks), 1)
        self.assertIs(tasks[0].kind, WorldTaskKind.IDENTIFY_ENTITY)
        self.assertEqual(tasks[0].target_entity_id, entity.id)
        self.assertEqual(tasks[0].evidence_observation_ids, (self.first.id,))
        self.assertEqual(tasks[0].step_budget, 3)

    def test_known_label_without_type_generates_classification_task(self):
        entity = self.world.register_entity(self.first.id, label="lever")
        tasks = self.generator.generate(self.world)
        self.assertEqual(len(tasks), 1)
        self.assertIs(tasks[0].kind, WorldTaskKind.CLASSIFY_ENTITY)
        self.assertEqual(tasks[0].target_entity_id, entity.id)

    def test_observed_change_generates_investigation_with_two_sources(self):
        second, _ = self.world.observe({"door": "open"}, source="sensor")
        tasks = self.generator.generate(self.world)
        change = next(item for item in tasks if item.kind is WorldTaskKind.INVESTIGATE_CHANGE)
        self.assertEqual(change.state_key, "door")
        self.assertEqual((change.previous_value, change.current_value), ("closed", "open"))
        self.assertEqual(change.evidence_observation_ids, (self.first.id, second.id))
        self.assertIn("CHANGE_EXPLANATION_OR_UNRESOLVED", change.required_output)

    def test_omitted_snapshot_key_does_not_create_a_change_task(self):
        self.world.observe({"door": "closed", "area": "unknown"}, source="sensor")
        self.world.observe({"door": "closed"}, source="sensor")
        tasks = self.generator.generate(self.world)
        self.assertFalse(any(item.kind is WorldTaskKind.INVESTIGATE_CHANGE for item in tasks))

    def test_change_back_and_forth_produces_distinct_investigations(self):
        self.world.observe({"door": "open"}, source="sensor")
        self.world.observe({"door": "closed"}, source="sensor")
        tasks = self.generator.generate(self.world)
        changes = [item for item in tasks if item.kind is WorldTaskKind.INVESTIGATE_CHANGE]
        self.assertEqual(len(changes), 2)

    def test_generation_is_idempotent(self):
        self.world.register_entity(self.first.id)
        first = self.generator.generate(self.world)
        second = self.generator.generate(self.world)
        self.assertEqual(len(first), 1)
        self.assertEqual(second, ())

    def test_proposals_are_bounded(self):
        for index in range(5):
            observation, _ = self.world.observe({f"key{index}": "a"}, source="sensor")
            self.world.register_entity(observation.id)
        tasks = self.generator.generate(self.world, max_proposals=2)
        self.assertEqual(len(tasks), 2)

    def test_task_lifecycle_rejects_invalid_transitions(self):
        self.world.register_entity(self.first.id)
        task = self.generator.generate(self.world)[0]
        accepted = self.generator.transition(task.id, WorldTaskStatus.ACCEPTED)
        self.assertIs(accepted.status, WorldTaskStatus.ACCEPTED)
        active = self.generator.transition(task.id, WorldTaskStatus.ACTIVE)
        self.assertIs(active.status, WorldTaskStatus.ACTIVE)
        completed = self.generator.transition(task.id, WorldTaskStatus.COMPLETED)
        self.assertIs(completed.status, WorldTaskStatus.COMPLETED)
        with self.assertRaises(ValueError):
            self.generator.transition(task.id, WorldTaskStatus.ACTIVE)

    def test_known_property_creates_observation_opportunity_for_other_entity(self):
        first_entity = self.world.register_entity(self.first.id, label="first object")
        property_observation, _ = self.world.observe({"object": "visible"}, source="sensor")
        second_entity = self.world.register_entity(property_observation.id, label="second object")
        self.world.record_property(
            first_entity.id, "color", "blue", property_observation.id
        )
        tasks = self.generator.generate(self.world)
        task = next(item for item in tasks if item.kind is WorldTaskKind.OBSERVE_PROPERTY)
        self.assertEqual(task.target_entity_id, second_entity.id)
        self.assertEqual(task.reference_entity_id, first_entity.id)
        self.assertEqual(task.property_name, "color")
        self.assertIn(property_observation.id, task.evidence_observation_ids)
        self.assertIn(second_entity.first_observation_id, task.evidence_observation_ids)
        self.assertEqual(task.required_output, ("PROPERTY_VALUE_OR_UNOBSERVED",))

    def test_property_observation_opportunity_is_not_generated_when_already_covered(self):
        first_entity = self.world.register_entity(self.first.id, label="first object")
        second_observation, _ = self.world.observe({"object": "visible"}, source="sensor")
        second_entity = self.world.register_entity(second_observation.id, label="second object")
        self.world.record_property(first_entity.id, "color", "blue", self.first.id)
        self.world.record_property(second_entity.id, "color", "red", second_observation.id)
        tasks = self.generator.generate(self.world)
        self.assertFalse(any(item.kind is WorldTaskKind.OBSERVE_PROPERTY for item in tasks))

    def test_unknown_is_not_silently_promoted_or_explained(self):
        self.world.observe({"door": "open"}, source="sensor")
        tasks = self.generator.generate(self.world)
        change = next(item for item in tasks if item.kind is WorldTaskKind.INVESTIGATE_CHANGE)
        self.assertEqual(change.required_output, ("CHANGE_EXPLANATION_OR_UNRESOLVED",))
        self.assertEqual(len(self.world.core.propositions()), 0)


if __name__ == "__main__":
    unittest.main()
