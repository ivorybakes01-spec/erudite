from __future__ import annotations

import unittest
from dataclasses import replace

from eru.dev import DeveloperInterface
from eru.knowledge.core.human_knowledge import (
    human_knowledge_sources,
    human_knowledge_v1,
    load_human_knowledge,
    validate_human_knowledge,
)
from eru.knowledge.core.semantic_core import (
    EvidenceOrigin,
    EvidenceStance,
    KnowledgeStatus,
    PropositionAssessment,
)
from eru.knowledge.core.semantic_core_models import (
    EvidenceOriginKind,
    EvidenceSourceKind,
    IdentityVerification,
    ProvenanceEntityType,
    ProvenanceRelationKind,
)


class HumanKnowledgeCatalogTests(unittest.TestCase):
    def test_methodological_limit_is_a_supported_claim_kind(self):
        entry = next(
            item for item in human_knowledge_v1()
            if item.id == "parenting-007"
        )
        self.assertEqual(entry.claim_kind, "METHODOLOGICAL_LIMIT")
        self.assertIn(entry.claim_kind, __import__(
            "eru.knowledge.core.human_knowledge", fromlist=["CLAIM_KINDS"]
        ).CLAIM_KINDS)

    def test_catalog_is_parser_valid_scoped_and_source_complete(self):
        entries = human_knowledge_v1()
        sources = human_knowledge_sources()
        self.assertGreaterEqual(len(entries), 35)
        self.assertGreaterEqual(len(sources), 58)
        self.assertEqual(validate_human_knowledge(entries, sources), ())
        self.assertTrue(all(item.cbit.context for item in entries))
        self.assertTrue(all(item.source_ids for item in entries))
        self.assertTrue(all(item.claim_kind for item in entries))
        topics = {item.topic for item in entries}
        self.assertTrue({
            "learning", "memory", "problem-solving", "intelligence", "stress", "coping",
            "culture", "socialization", "groups", "family", "power", "virtue-ethics",
            "egoism", "social-contract", "utilitarianism", "deontology",
            "self-perception", "self-disclosure", "emotion-communication",
            "listening", "conflict", "relationships", "friendship",
            "family-communication", "development-systems", "family-systems",
            "parenting", "family-engagement",
        }.issubset(topics))

    def test_sources_without_explicit_reuse_terms_are_rejected(self):
        source = human_knowledge_sources()[0]
        with self.assertRaisesRegex(ValueError, "explicit public-domain"):
            replace(source, license_note="Reuse status has not been checked.")

    def test_cc_by_source_with_unstated_version_is_not_mislabeled(self):
        sociology_source = next(
            item for item in human_knowledge_sources()
            if item.id == "sociology-book-license"
        )
        self.assertIn("version", sociology_source.license_note.lower())
        self.assertEqual(
            replace(
                sociology_source,
                license_note="Creative Commons Attribution (CC BY); version not stated.",
            ).license_note,
            "Creative Commons Attribution (CC BY); version not stated.",
        )
        chapter_source = next(
            item for item in human_knowledge_sources()
            if item.id == "coms246-self-concept"
        )
        self.assertIn("CC BY 3.0", chapter_source.license_note)
        replace(
            chapter_source,
            license_note="Creative Commons Attribution (CC BY 3.0).",
        )

    def test_invalid_source_and_duplicate_entry_ids_are_rejected(self):
        entries = human_knowledge_v1()
        sources = human_knowledge_sources()
        invalid_source = replace(entries[0], source_ids=("missing-source",))
        self.assertTrue(
            any("unknown source IDs" in error
                for error in validate_human_knowledge((invalid_source,), sources))
        )
        duplicate = replace(entries[1], id=entries[0].id)
        self.assertIn(
            "duplicate entry IDs",
            validate_human_knowledge((entries[0], duplicate), sources),
        )

    def test_import_creates_document_evidence_and_full_provenance_without_promotion(self):
        interface = DeveloperInterface()
        entries = human_knowledge_v1()
        sources = human_knowledge_sources()
        report = load_human_knowledge(interface)

        expected_evidence = sum(len(item.source_ids) for item in entries)
        self.assertEqual(report.total_entries, len(entries))
        self.assertEqual(report.new_evidence, expected_evidence)
        self.assertEqual(report.reused_evidence, 0)
        self.assertEqual(len(report.proposition_ids), len(entries))
        self.assertEqual(len(set(report.proposition_ids)), len(entries))
        self.assertEqual(len(report.source_record_ids), len({(item.publisher, item.publication) for item in sources}))
        self.assertEqual(len(report.origin_record_ids), len(sources))
        self.assertGreater(report.new_provenance_relations, 0)

        core = interface.workspace.reasoner.core
        source_records = {item.id: item for item in core.evidence_sources()}
        origin_records = {item.id: item for item in core.evidence_origins()}
        self.assertTrue(all(
            item.kind is EvidenceSourceKind.PUBLICATION
            and item.verification is IdentityVerification.UNKNOWN
            for item in source_records.values()
        ))
        self.assertTrue(all(
            item.kind is EvidenceOriginKind.DOCUMENT
            for item in origin_records.values()
        ))
        for source in sources:
            self.assertTrue(any(
                source.url in origin.description
                and source.license_note in origin.description
                for origin in origin_records.values()
            ))

        for proposition_id in report.proposition_ids:
            record = interface.inspect(proposition_id)
            self.assertEqual(record.assessment, PropositionAssessment.SUPPORTED)
            self.assertNotEqual(record.knowledge_status, KnowledgeStatus.ESTABLISHED)
            self.assertTrue(record.evidence)
            for evidence in record.evidence:
                self.assertEqual(evidence.stance, EvidenceStance.SUPPORTS)
                self.assertEqual(evidence.origin, EvidenceOrigin.DOCUMENT)
                self.assertIn(evidence.source_id, source_records)
                self.assertIn(evidence.underlying_origin_id, origin_records)
                self.assertTrue(evidence.source.startswith("https://"))

        relations = core.provenance_relations()
        for evidence_id in report.evidence_ids:
            evidence_relations = tuple(
                item for item in relations
                if item.subject_type is ProvenanceEntityType.EVIDENCE
                and item.subject_id == evidence_id
                and item.relation is ProvenanceRelationKind.DERIVED_FROM
            )
            self.assertEqual(len(evidence_relations), 2)
            self.assertEqual(
                {item.object_type for item in evidence_relations},
                {ProvenanceEntityType.SOURCE, ProvenanceEntityType.ORIGIN},
            )

    def test_import_is_idempotent_for_sources_origins_evidence_and_relations(self):
        interface = DeveloperInterface()
        first = load_human_knowledge(interface)
        second = load_human_knowledge(interface)
        self.assertEqual(second.new_evidence, 0)
        self.assertEqual(second.reused_evidence, first.new_evidence)
        self.assertEqual(second.new_sources, 0)
        self.assertEqual(second.new_origins, 0)
        self.assertEqual(second.new_provenance_relations, 0)
        self.assertEqual(second.source_record_ids, first.source_record_ids)
        self.assertEqual(second.origin_record_ids, first.origin_record_ids)

    def test_invalid_catalog_is_rejected_before_any_workspace_mutation(self):
        interface = DeveloperInterface()
        entries = human_knowledge_v1()
        sources = human_knowledge_sources()
        invalid = replace(entries[0], source_ids=("not-a-source",))
        with self.assertRaisesRegex(ValueError, "unknown source IDs"):
            load_human_knowledge(
                interface, entries=(invalid,), sources=sources
            )
        core = interface.workspace.reasoner.core
        self.assertEqual(core.cbits(), ())
        self.assertEqual(core.evidence_sources(), ())
        self.assertEqual(core.evidence_origins(), ())
        self.assertEqual(core.provenance_relations(), ())


if __name__ == "__main__":
    unittest.main(verbosity=2)
