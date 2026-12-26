from __future__ import annotations

import unittest

from eru.knowledge.core.background_knowledge import (
    BackgroundKnowledge,
    BackgroundKnowledgeEntry,
    BackgroundKnowledgeRole,
    general_reasoning_foundations,
)


class BackgroundKnowledgeTests(unittest.TestCase):
    def test_general_foundations_are_explicit_and_environment_agnostic(self):
        catalog = general_reasoning_foundations()
        self.assertGreaterEqual(len(catalog.all()), 7)
        self.assertTrue(all(item.domain in {"general", "interactive-environments"} for item in catalog.all()))
        self.assertIn("association-not-causation", {item.id for item in catalog.all()})
        self.assertIn("missing-is-unknown", {item.id for item in catalog.all()})

    def test_foundations_are_labeled_by_epistemic_role(self):
        catalog = general_reasoning_foundations()
        assumptions = catalog.by_role(BackgroundKnowledgeRole.STRUCTURAL_ASSUMPTION)
        principles = catalog.by_role(BackgroundKnowledgeRole.METHODOLOGICAL_PRINCIPLE)
        self.assertEqual({item.id for item in assumptions}, {"actions-may-change-state"})
        self.assertGreaterEqual(len(principles), 6)

    def test_no_environment_specific_game_rules_are_seeded(self):
        catalog = general_reasoning_foundations()
        text = " ".join(item.statement.lower() for item in catalog.all())
        self.assertNotIn("mine", text)
        self.assertNotIn("flag", text)
        self.assertNotIn("adjacent", text)

    def test_duplicate_identical_entry_is_idempotent(self):
        catalog = general_reasoning_foundations()
        entry = catalog.get("missing-is-unknown")
        self.assertIs(catalog.add(entry), entry)
        self.assertEqual(len(catalog.all()), 8)

    def test_conflicting_duplicate_id_is_rejected(self):
        catalog = general_reasoning_foundations()
        with self.assertRaises(ValueError):
            catalog.add(BackgroundKnowledgeEntry(
                "missing-is-unknown", "Different", "Different statement",
                BackgroundKnowledgeRole.DEFINITION, "general", "Reason", "Limit",
            ))

    def test_invalid_entry_is_rejected(self):
        with self.assertRaises(ValueError):
            BackgroundKnowledgeEntry(
                "", "Label", "Statement", BackgroundKnowledgeRole.DEFINITION,
                "general", "Reason", "Limit",
            )

    def test_snapshot_round_trip(self):
        original = general_reasoning_foundations()
        restored = BackgroundKnowledge.from_dict(original.to_dict())
        self.assertEqual(restored.all(), original.all())

    def test_unsupported_snapshot_version_is_rejected(self):
        payload = general_reasoning_foundations().to_dict()
        payload["version"] = 999
        with self.assertRaises(ValueError):
            BackgroundKnowledge.from_dict(payload)


if __name__ == "__main__":
    unittest.main()
