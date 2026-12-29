from __future__ import annotations

import unittest

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.general_knowledge import (
    GENERAL_KNOWLEDGE_ID,
    GENERAL_KNOWLEDGE_SOURCE_ID,
    apply_general_knowledge,
    general_knowledge_v1,
    validate_general_knowledge,
)
from eru.knowledge.core.semantic_core import EvidenceOrigin, KnowledgeStatus


class GeneralKnowledgeTests(unittest.TestCase):
    def test_catalog_is_large_broad_and_deterministic(self):
        first = general_knowledge_v1()
        second = general_knowledge_v1()
        self.assertEqual(first, second)
        self.assertGreaterEqual(len(first), 300)
        self.assertEqual(validate_general_knowledge(first), ())
        self.assertEqual(len({item.id for item in first}), len(first))
        self.assertEqual(len({item.cbit for item in first}), len(first))

        domains = {item.domain for item in first}
        self.assertGreaterEqual(len(domains), 12)
        self.assertTrue({
            "logic", "mathematics", "physics", "chemistry", "biology",
            "human_biology", "earth_science", "astronomy", "geography",
            "computing", "engineering", "society", "everyday", "systems",
        }.issubset(domains))

    def test_claims_are_atomic_and_do_not_overload_cbit_components(self):
        for item in general_knowledge_v1():
            self.assertEqual(item.cbit.subject.strip(), item.cbit.subject)
            self.assertEqual(item.cbit.predicate.strip(), item.cbit.predicate)
            self.assertEqual(item.cbit.object.strip(), item.cbit.object)
            if item.cbit.extra_role is None:
                self.assertIsNone(item.cbit.extra_value)
            else:
                self.assertTrue(item.cbit.extra_role.strip())
                self.assertTrue(item.cbit.extra_value.strip())

    def test_import_adds_testimony_without_establishing_claims(self):
        interface = DeveloperInterface()
        report = apply_general_knowledge(interface)

        self.assertEqual(report.knowledge_id, GENERAL_KNOWLEDGE_ID)
        self.assertEqual(report.source_id, GENERAL_KNOWLEDGE_SOURCE_ID)
        self.assertEqual(report.total_entries, len(general_knowledge_v1()))
        self.assertEqual(report.new_evidence, report.total_entries)
        self.assertEqual(report.reused_evidence, 0)
        self.assertEqual(len(report.proposition_ids), report.total_entries)
        self.assertEqual(len(report.evidence_ids), report.total_entries)

        for proposition_id in report.proposition_ids:
            record = interface.inspect(proposition_id)
            self.assertNotEqual(record.knowledge_status, KnowledgeStatus.ESTABLISHED)
            self.assertEqual(len(record.evidence), 1)
            self.assertIs(record.evidence[0].origin, EvidenceOrigin.TESTIMONY)
            self.assertEqual(record.evidence[0].source, GENERAL_KNOWLEDGE_SOURCE_ID)

    def test_import_is_idempotent(self):
        interface = DeveloperInterface()
        first = apply_general_knowledge(interface)
        second = apply_general_knowledge(interface)

        self.assertEqual(first.proposition_ids, second.proposition_ids)
        self.assertEqual(first.evidence_ids, second.evidence_ids)
        self.assertEqual(second.new_evidence, 0)
        self.assertEqual(second.reused_evidence, second.total_entries)

    def test_explicit_context_is_preserved(self):
        interface = DeveloperInterface()
        report = apply_general_knowledge(interface, context="science-classroom")
        for proposition_id in report.proposition_ids:
            record = interface.inspect(proposition_id)
            self.assertEqual(record.proposition.context, "science-classroom")

    def test_invalid_context_is_rejected(self):
        with self.assertRaises(ValueError):
            apply_general_knowledge(DeveloperInterface(), context="  ")


if __name__ == "__main__":
    unittest.main()
