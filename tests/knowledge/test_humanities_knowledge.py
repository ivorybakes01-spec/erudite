from __future__ import annotations

import unittest

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.humanities_knowledge import (
    HUMANITIES_KNOWLEDGE_ID,
    HUMANITIES_SOURCE_ID,
    apply_humanities_knowledge,
    humanities_knowledge_v1,
    validate_humanities_knowledge,
)
from eru.knowledge.core.semantic_core import EvidenceOrigin, KnowledgeStatus


class HumanitiesKnowledgeTests(unittest.TestCase):
    def test_catalog_is_large_deterministic_and_valid(self):
        first = humanities_knowledge_v1()
        self.assertEqual(first, humanities_knowledge_v1())
        self.assertEqual(len(first), 433)
        self.assertGreaterEqual(sum(entry.domain == "history" for entry in first), 330)
        self.assertEqual(validate_humanities_knowledge(first), ())
        self.assertEqual(len({entry.id for entry in first}), len(first))
        self.assertEqual(len({entry.cbit for entry in first}), len(first))
        self.assertTrue({
            "history", "biography", "science-history", "literature"
        }.issubset({entry.domain for entry in first}))


    def test_history_relationships_connect_catalog_entities(self):
        entries = humanities_knowledge_v1()
        relationships = tuple(
            entry for entry in entries
            if entry.domain == "history"
            and entry.topic == "historical-relationships"
        )
        established_catalog_entities = {
            token
            for entry in entries
            if entry.topic != "historical-relationships"
            for token in (entry.cbit.subject, entry.cbit.object)
        }
        self.assertEqual(len(relationships), 100)
        self.assertGreaterEqual(sum(
            entry.cbit.subject in established_catalog_entities
            or entry.cbit.object in established_catalog_entities
            for entry in relationships
        ), 90)
        self.assertGreaterEqual(
            len({entry.cbit.subject for entry in relationships}), 60
        )

    def test_entries_are_atomic_triples(self):
        for entry in humanities_knowledge_v1():
            self.assertTrue(entry.cbit.subject)
            self.assertTrue(entry.cbit.predicate)
            self.assertTrue(entry.cbit.object)
            self.assertIsNone(entry.cbit.extra_role)
            self.assertIsNone(entry.cbit.extra_value)

    def test_import_adds_testimony_without_establishing_claims(self):
        interface = DeveloperInterface()
        report = apply_humanities_knowledge(interface)
        self.assertEqual(report.knowledge_id, HUMANITIES_KNOWLEDGE_ID)
        self.assertEqual(report.source_id, HUMANITIES_SOURCE_ID)
        self.assertEqual(report.total_entries, len(humanities_knowledge_v1()))
        self.assertEqual(report.new_evidence, report.total_entries)
        self.assertEqual(report.reused_evidence, 0)
        self.assertEqual(len(report.proposition_ids), report.total_entries)
        self.assertEqual(len(report.evidence_ids), report.total_entries)

        for proposition_id in report.proposition_ids:
            record = interface.inspect(proposition_id)
            self.assertNotEqual(record.knowledge_status, KnowledgeStatus.ESTABLISHED)
            self.assertEqual(len(record.evidence), 1)
            self.assertIs(record.evidence[0].origin, EvidenceOrigin.TESTIMONY)
            self.assertEqual(record.evidence[0].source, HUMANITIES_SOURCE_ID)

    def test_import_is_idempotent(self):
        interface = DeveloperInterface()
        first = apply_humanities_knowledge(interface)
        second = apply_humanities_knowledge(interface)
        self.assertEqual(first.proposition_ids, second.proposition_ids)
        self.assertEqual(first.evidence_ids, second.evidence_ids)
        self.assertEqual(second.new_evidence, 0)
        self.assertEqual(second.reused_evidence, second.total_entries)

    def test_context_is_preserved_and_invalid_context_rejected(self):
        interface = DeveloperInterface()
        report = apply_humanities_knowledge(interface, context="history-study")
        for proposition_id in report.proposition_ids:
            self.assertEqual(
                interface.inspect(proposition_id).proposition.context,
                "history-study",
            )
        with self.assertRaises(ValueError):
            apply_humanities_knowledge(DeveloperInterface(), context="  ")


if __name__ == "__main__":
    unittest.main()
