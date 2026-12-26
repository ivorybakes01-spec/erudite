from __future__ import annotations

import unittest

from eru.knowledge.core.semantic_core import (
    EvidenceOrigin,
    KnowledgeStatus,
    Polarity,
    SemanticCore,
)
from eru.knowledge.core.world_model import ObservationCoverage, WorldChange, WorldModel


class WorldModelTests(unittest.TestCase):
    def setUp(self):
        self.model = WorldModel("test-world")
        self.observation, _ = self.model.observe(
            {"view": "unknown object at 2,3", "lamp": "off"},
            source="test sensor",
        )

    def test_observation_is_stored_without_creating_a_claim(self):
        observation, changes = self.model.observe({"view": "wall"}, source="camera")
        self.assertEqual(observation.sequence, 2)
        self.assertEqual(len(changes), 1)
        self.assertEqual(len(self.model.core.propositions()), 0)

    def test_unknown_entity_identity_does_not_require_a_type(self):
        entity = self.model.register_entity(self.observation.id)
        self.assertIsNone(entity.label)
        self.assertIsNone(entity.type_label)
        self.assertIsNotNone(self.model.core.get_concept(entity.concept_id))
        self.assertEqual(self.model.core.propositions()[0].predicate, "OBSERVED_IN")

    def test_property_evidence_is_attached_to_canonical_proposition(self):
        entity = self.model.register_entity(self.observation.id, label="lamp")
        proposition = self.model.record_property(
            entity.id, "state", "off", self.observation.id
        )
        evidence = self.model.core.evidence_for(proposition.id)
        self.assertEqual(len(evidence), 1)
        self.assertIs(evidence[0].origin, EvidenceOrigin.OBSERVATION)
        self.assertEqual(self.model.core.status_for(proposition.id), KnowledgeStatus.UNKNOWN)
        self.assertIs(proposition.polarity, Polarity.POSITIVE)

    def test_missing_property_is_not_reported_as_absent(self):
        entity = self.model.register_entity(self.observation.id)
        self.assertIs(
            self.model.property_coverage(entity.id, "color", "blue"),
            ObservationCoverage.NOT_OBSERVED,
        )

    def test_explicit_absence_requires_and_records_observation(self):
        entity = self.model.register_entity(self.observation.id)
        proposition = self.model.record_property(
            entity.id, "light", "on", self.observation.id, present=False
        )
        self.assertIs(proposition.polarity, Polarity.NEGATIVE)
        self.assertIs(
            self.model.property_coverage(entity.id, "light", "on"),
            ObservationCoverage.OBSERVED_ABSENT,
        )

    def test_present_property_is_reported_as_present(self):
        entity = self.model.register_entity(self.observation.id)
        self.model.record_property(entity.id, "state", "off", self.observation.id)
        self.assertIs(
            self.model.property_coverage(entity.id, "state", "off"),
            ObservationCoverage.OBSERVED_PRESENT,
        )

    def test_relationship_is_evidence_backed_and_not_causal_by_default(self):
        first = self.model.register_entity(self.observation.id, label="lever")
        second = self.model.register_entity(self.observation.id, label="lamp")
        proposition = self.model.record_relationship(
            first.id, "beside", second.id, self.observation.id
        )
        self.assertEqual(proposition.predicate, "HAS_RELATIONSHIP")
        self.assertEqual(proposition.context, "test-world")
        self.assertEqual(len(self.model.core.evidence_for(proposition.id)), 1)
        self.assertNotIn("CAUSES", proposition.predicate)

    def test_snapshot_round_trip_preserves_observations_and_entity_identity(self):
        entity = self.model.register_entity(self.observation.id)
        self.model.record_property(entity.id, "state", "unknown", self.observation.id)
        restored = WorldModel.from_dict(self.model.to_dict())
        self.assertEqual(restored.observations(), self.model.observations())
        self.assertEqual(restored.entities(), self.model.entities())
        self.assertEqual(
            restored.core.evidence_for(restored.core.propositions()[-1].id),
            self.model.core.evidence_for(self.model.core.propositions()[-1].id),
        )

    def test_snapshot_rejects_missing_entity_concept(self):
        payload = self.model.to_dict()
        payload["entities"] = [{
            "id": "e1", "concept_id": "missing",
            "environment_id": "test-world", "label": None,
            "type_label": None,
            "first_observation_id": self.observation.id,
            "last_observation_id": self.observation.id,
        }]
        with self.assertRaises(ValueError):
            WorldModel.from_dict(payload)

    def test_observation_cannot_be_attached_across_environments(self):
        other = WorldModel("other-world")
        other_observation, _ = other.observe({"x": "1"}, source="sensor")
        entity = self.model.register_entity(self.observation.id)
        with self.assertRaises(KeyError):
            self.model.record_property(entity.id, "x", "1", other_observation.id)

    def test_snapshot_changes_report_present_keys_but_ignore_missing_keys(self):
        first, _ = self.model.observe({"left": "wall", "right": "empty"}, source="sensor")
        second, changes = self.model.observe({"left": "empty"}, source="sensor")
        self.assertEqual(
            changes,
            (WorldChange("left", "wall", "empty"),),
        )
        self.assertEqual(dict(second.values), {"left": "empty"})
        self.assertEqual(dict(first.values)["right"], "empty")


if __name__ == "__main__":
    unittest.main()
