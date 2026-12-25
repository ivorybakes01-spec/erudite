"""Readable characterization experiments for evidence independence.

These tests intentionally capture CURRENT behavior. They do not prescribe the
future evidence model. Run with:
    python -m unittest -v tests.knowledge.test_evidence_independence_audit
"""

from __future__ import annotations

import unittest

from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    EvidenceSourceKind,
    EvidenceOriginKind,
    IdentityVerification,
    ProvenanceEntityType,
    ProvenanceRelationKind,
    KnowledgeStatus,
    Polarity,
    PropositionAssessment,
    Quantification,
    Scope,
    SemanticCore,
)


class EvidenceIndependenceAuditTests(unittest.TestCase):
    def setUp(self) -> None:
        self.core = SemanticCore()
        dax = self.core.create_concept(label="DAX")
        wings = self.core.create_concept(label="WINGS")
        self.claim = self.core.create_proposition(
            "HAS_PROPERTY",
            (Argument("SUBJECT", dax.id), Argument("OBJECT", wings.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.EVERY,
        )

    def add(self, source: str, content: str, stance=EvidenceStance.SUPPORTS):
        return self.core.create_evidence(
            self.claim.id, stance, source, 1.0, content=content
        )

    def test_a_100_identical_records_from_one_source_are_all_counted(self) -> None:
        """100 copies from one source currently contribute weight 100."""
        records = [
            self.add("Field Report A", "Dax has wings.")
            for _ in range(100)
        ]
        balance = self.core.evidence_balance_for(self.claim.id)

        print("\n[A] 100 identical records / 1 source")
        print("CBits: (DAX HAS_PROPERTY WINGS) [KIND, EVERY, POSITIVE]")
        print("Expected epistemic interpretation: one source, not 100 independent sources")
        print(f"Actual records: {len(records)}; distinct source labels: 1")
        print(f"Actual support weight: {balance.direct_support_weight}")
        print(f"Actual assessment: {self.core.assessment_for(self.claim.id).value}")
        print(f"Actual knowledge status: {self.core.status_for(self.claim.id).value}")

        self.assertEqual(len(records), 100)
        self.assertEqual(balance.direct_support_weight, 100)
        self.assertEqual(self.core.assessment_for(self.claim.id), PropositionAssessment.SUPPORTED)
        self.assertEqual(self.core.status_for(self.claim.id), KnowledgeStatus.UNKNOWN)

    def test_b_slightly_modified_copies_from_one_source_are_all_counted(self) -> None:
        records = [
            self.add("Field Report A", f"Dax has wings. Observation copy {i}.")
            for i in range(100)
        ]
        balance = self.core.evidence_balance_for(self.claim.id)

        print("\n[B] 100 slightly modified records / 1 source")
        print("CBits: (DAX HAS_PROPERTY WINGS) [KIND, EVERY, POSITIVE]")
        print(f"Actual records: {len(records)}; distinct source labels: 1")
        print(f"Actual support weight: {balance.direct_support_weight}")
        print(f"Actual assessment: {self.core.assessment_for(self.claim.id).value}")

        self.assertEqual(balance.direct_support_weight, 100)
        self.assertEqual(self.core.assessment_for(self.claim.id), PropositionAssessment.SUPPORTED)

    def test_c_100_distinct_source_labels_produce_the_same_weight(self) -> None:
        records = [
            self.add(f"Independent Report {i:03d}", "Dax has wings.")
            for i in range(100)
        ]
        balance = self.core.evidence_balance_for(self.claim.id)

        print("\n[C] 100 records / 100 distinct source labels")
        print("CBits: (DAX HAS_PROPERTY WINGS) [KIND, EVERY, POSITIVE]")
        print(f"Actual records: {len(records)}; distinct source labels: {len({r.source for r in records})}")
        print(f"Actual support weight: {balance.direct_support_weight}")
        print(f"Actual assessment: {self.core.assessment_for(self.claim.id).value}")

        self.assertEqual(balance.direct_support_weight, 100)
        self.assertEqual(self.core.assessment_for(self.claim.id), PropositionAssessment.SUPPORTED)

    def test_d_equal_support_and_challenge_records_are_reported_as_conflicting(self) -> None:
        for i in range(50):
            self.add(f"Support source {i}", "Dax has wings.")
        for i in range(50):
            self.add(f"Challenge source {i}", "Dax does not have wings.", EvidenceStance.CHALLENGES)
        balance = self.core.evidence_balance_for(self.claim.id)

        print("\n[D] 50 supporting / 50 challenging records")
        print("CBits: (DAX HAS_PROPERTY WINGS) [KIND, EVERY, POSITIVE]")
        print(f"Actual support weight: {balance.direct_support_weight}")
        print(f"Actual challenge weight: {balance.challenging_weight}")
        print(f"Actual assessment: {self.core.assessment_for(self.claim.id).value}")
        print(f"Actual knowledge status: {self.core.status_for(self.claim.id).value}")

        self.assertEqual(balance.direct_support_weight, 50)
        self.assertEqual(balance.challenging_weight, 50)
        self.assertEqual(self.core.assessment_for(self.claim.id), PropositionAssessment.CONFLICTING)
        self.assertEqual(self.core.status_for(self.claim.id), KnowledgeStatus.UNKNOWN)

    def test_e_evidence_insertion_order_does_not_change_final_balance(self) -> None:
        first = SemanticCore()
        second = SemanticCore()

        def make_claim(core):
            subject = core.create_concept(label="DAX")
            obj = core.create_concept(label="WINGS")
            return core.create_proposition(
                "HAS_PROPERTY",
                (Argument("SUBJECT", subject.id), Argument("OBJECT", obj.id)),
                polarity=Polarity.POSITIVE, scope=Scope.KIND,
                quantification=Quantification.EVERY,
            )

        p1, p2 = make_claim(first), make_claim(second)
        for core, proposition, support_first in (
            (first, p1, True), (second, p2, False)
        ):
            sequence = [EvidenceStance.SUPPORTS, EvidenceStance.CHALLENGES]
            if not support_first:
                sequence.reverse()
            for stance in sequence:
                core.create_evidence(
                    proposition.id, stance, stance.value, 0.8,
                    content=stance.value,
                )

        b1, b2 = first.evidence_balance_for(p1.id), second.evidence_balance_for(p2.id)
        print("\n[E] same evidence in opposite insertion orders")
        print(f"First order: support={b1.direct_support_weight}, challenge={b1.challenging_weight}")
        print(f"Second order: support={b2.direct_support_weight}, challenge={b2.challenging_weight}")
        self.assertEqual(b1.direct_support_weight, b2.direct_support_weight)
        self.assertEqual(b1.challenging_weight, b2.challenging_weight)
        self.assertEqual(first.assessment_for(p1.id), second.assessment_for(p2.id))

    def test_g_legacy_source_labels_do_not_become_verified_source_identities(self) -> None:
        evidence = self.add("Field Report A", "Dax has wings.")
        restored = SemanticCore.from_dict(self.core.to_dict())
        restored_evidence = restored.get_evidence(evidence.id)

        print("\n[G] legacy source label remains only a label")
        print(f"Legacy label: {restored_evidence.source}")
        print(f"Stable source identity: {restored_evidence.source_id}")
        self.assertEqual(restored_evidence.source, "Field Report A")
        self.assertIsNone(restored_evidence.source_id)
        self.assertEqual(restored.evidence_sources(), ())

    def test_h_source_and_underlying_origin_are_distinct_records(self) -> None:
        source_a = self.core.create_evidence_source(
            "Daily Science", kind=EvidenceSourceKind.PUBLICATION,
            verification=IdentityVerification.ASSERTED,
        )
        source_b = self.core.create_evidence_source(
            "News Desk", kind=EvidenceSourceKind.PUBLICATION,
        )
        origin = self.core.create_evidence_origin(
            "Original field observation 2026-12-01",
            kind=EvidenceOriginKind.OBSERVATION,
        )
        first = self.core.create_evidence(
            self.claim.id, EvidenceStance.SUPPORTS, "Daily Science", 0.8,
            content="Dax has wings.", source_id=source_a.id,
            underlying_origin_id=origin.id,
        )
        second = self.core.create_evidence(
            self.claim.id, EvidenceStance.SUPPORTS, "News Desk", 0.8,
            content="Dax has wings.", source_id=source_b.id,
            underlying_origin_id=origin.id,
        )

        print("\n[H] two publishers, one explicitly shared underlying origin")
        print(f"Source identities: {first.source_id}, {second.source_id}")
        print(f"Shared origin identity: {first.underlying_origin_id}")
        self.assertNotEqual(first.source_id, second.source_id)
        self.assertEqual(first.underlying_origin_id, second.underlying_origin_id)
        self.assertEqual(len(self.core.evidence_sources()), 2)
        self.assertEqual(len(self.core.evidence_origins()), 1)

    def test_i_provenance_relations_retain_basis_and_recorder(self) -> None:
        first = self.add("Publication A", "Dax has wings.")
        second = self.add("Publication B", "Dax has wings.")
        relation = self.core.create_provenance_relation(
            ProvenanceEntityType.EVIDENCE, str(second.id),
            ProvenanceRelationKind.POSSIBLE_DUPLICATE,
            ProvenanceEntityType.EVIDENCE, str(first.id),
            basis="Text similarity only; underlying origin not verified.",
            recorded_by="reviewer",
        )
        restored = SemanticCore.from_dict(self.core.to_dict())
        saved = restored.provenance_relations()[0]

        print("\n[I] possible duplicate is a recorded lead, not a confirmed fact")
        print(f"Relation: {saved.relation.value}")
        print(f"Basis: {saved.basis}")
        print(f"Recorded by: {saved.recorded_by}")
        self.assertEqual(saved.id, relation.id)
        self.assertEqual(saved.relation, ProvenanceRelationKind.POSSIBLE_DUPLICATE)
        self.assertIn("not verified", saved.basis)

    def test_j_legacy_snapshot_without_provenance_sections_still_loads(self) -> None:
        self.add("Old source label", "Dax has wings.")
        legacy = self.core.to_dict()
        legacy.pop("evidence_sources", None)
        legacy.pop("evidence_origins", None)
        legacy.pop("provenance_relations", None)
        for raw in legacy["evidence"]:
            raw.pop("source_id", None)
            raw.pop("underlying_origin_id", None)

        restored = SemanticCore.from_dict(legacy)
        records = restored.evidence_for(self.claim.id)
        print("\n[J] old snapshot compatibility")
        print(f"Restored evidence records: {len(records)}")
        print(f"Restored source identity: {records[0].source_id}")
        print(f"Restored underlying origin: {records[0].underlying_origin_id}")
        self.assertEqual(len(records), 1)
        self.assertIsNone(records[0].source_id)
        self.assertIsNone(records[0].underlying_origin_id)

    def test_f_snapshot_preserves_all_duplicate_evidence_records(self) -> None:
        for _ in range(5):
            self.add("Field Report A", "Dax has wings.")
        restored = SemanticCore.from_dict(self.core.to_dict())

        print("\n[F] snapshot/restore after repeated submissions")
        print(f"Original evidence records: {len(self.core.evidence_for(self.claim.id))}")
        print(f"Restored evidence records: {len(restored.evidence_for(self.claim.id))}")
        print(f"Restored support weight: {restored.evidence_balance_for(self.claim.id).direct_support_weight}")

        self.assertEqual(len(restored.evidence_for(self.claim.id)), 5)
        self.assertEqual(restored.evidence_balance_for(self.claim.id).direct_support_weight, 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
