from __future__ import annotations

import unittest

from eru.knowledge.core.world_vocabulary import (
    WorldConcept,
    WorldConceptKind,
    WorldVocabulary,
    general_world_vocabulary,
)


class WorldVocabularyTests(unittest.TestCase):
    def test_general_vocabulary_covers_basic_world_concepts(self):
        vocabulary = general_world_vocabulary()
        ids = {item.id for item in vocabulary.all()}
        self.assertTrue({
            "entity", "agent", "object", "location", "resource",
            "property", "relationship", "action", "event", "state",
            "change", "observation", "unknown",
        }.issubset(ids))

    def test_entity_subtypes_are_explicitly_related_to_entity(self):
        vocabulary = general_world_vocabulary()
        self.assertEqual(
            {item.id for item in vocabulary.children_of("entity")},
            {"agent", "object", "location", "resource"},
        )
        self.assertTrue(all(
            item.kind is WorldConceptKind.ENTITY
            for item in vocabulary.children_of("entity")
        ))

    def test_action_event_and_change_are_distinct_concepts(self):
        vocabulary = general_world_vocabulary()
        self.assertNotEqual(vocabulary.get("action"), vocabulary.get("event"))
        self.assertNotEqual(vocabulary.get("event"), vocabulary.get("change"))

    def test_vocabulary_does_not_seed_environment_specific_rules(self):
        vocabulary = general_world_vocabulary()
        text = " ".join(
            item.definition.lower() + " " + item.limitations.lower()
            for item in vocabulary.all()
        )
        self.assertNotIn("mine", text)
        self.assertNotIn("lever opens", text)

    def test_unknown_is_not_defined_as_false_or_absent(self):
        unknown = general_world_vocabulary().get("unknown")
        self.assertIn("not currently established", unknown.definition)
        self.assertIn("distinct from false", unknown.limitations)

    def test_duplicate_identical_concept_is_idempotent(self):
        vocabulary = general_world_vocabulary()
        concept = vocabulary.get("entity")
        self.assertIs(vocabulary.add(concept), concept)
        self.assertEqual(len(vocabulary.all()), 13)

    def test_conflicting_duplicate_id_is_rejected(self):
        vocabulary = general_world_vocabulary()
        with self.assertRaises(ValueError):
            vocabulary.add(WorldConcept(
                "entity", "Different", WorldConceptKind.ENTITY, "Different definition"
            ))

    def test_unknown_parent_is_rejected(self):
        vocabulary = WorldVocabulary()
        with self.assertRaises(ValueError):
            vocabulary.add(WorldConcept(
                "agent", "Agent", WorldConceptKind.ENTITY, "An agent.",
                parent_id="entity",
            ))

    def test_snapshot_round_trip(self):
        original = general_world_vocabulary()
        restored = WorldVocabulary.from_dict(original.to_dict())
        self.assertEqual(restored.all(), original.all())

    def test_unsupported_snapshot_version_is_rejected(self):
        payload = general_world_vocabulary().to_dict()
        payload["version"] = 999
        with self.assertRaises(ValueError):
            WorldVocabulary.from_dict(payload)


if __name__ == "__main__":
    unittest.main()
