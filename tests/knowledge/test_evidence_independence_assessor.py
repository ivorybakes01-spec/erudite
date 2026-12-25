"""Behavioral tests for the read-only evidence independence assessor."""

from __future__ import annotations

import unittest

from eru.knowledge.core.evidence_independence import (
    EvidenceIndependenceAssessor,
    EvidenceIndependenceOutcome,
)
from eru.knowledge.core.semantic_core import (
    EvidenceOriginKind,
    EvidenceSourceKind,
    EvidenceStance,
    ProvenanceEntityType,
    ProvenanceRelationKind,
    SemanticCore,
)


class EvidenceIndependenceAssessorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.core = SemanticCore()
        subject = self.core.create_concept(label="DAX")
        obj = self.core.create_concept(label="WINGS")
        self.claim = self.core.create_triple(subject.id, "HAS_PROPERTY", obj.id)
        self.assessor = EvidenceIndependenceAssessor(self.core)

    def add(self, source: str, content: str, *, source_id=None, origin_id=None):
        return self.core.create_evidence(
            self.claim.id,
            EvidenceStance.SUPPORTS,
            source,
            1.0,
            content=content,
            source_id=source_id,
            underlying_origin_id=origin_id,
        )

    def relation(self, first, kind, second, basis="Reviewed provenance record."):
        return self.core.create_provenance_relation(
            ProvenanceEntityType.EVIDENCE,
            str(first.id),
            kind,
            ProvenanceEntityType.EVIDENCE,
            str(second.id),
            basis=basis,
            recorded_by="test reviewer",
        )

    def test_same_origin_is_known_dependent_even_when_wording_differs(self):
        origin = self.core.create_evidence_origin(
            "Original observation", kind=EvidenceOriginKind.OBSERVATION
        )
        first = self.add("Publisher A", "Dax has wings.", origin_id=origin.id)
        second = self.add("Publisher B", "The animal possesses wings.", origin_id=origin.id)

        result = self.assessor.assess_pair(first, second)

        print("\n[1] Shared origin, different wording")
        print("Expected: KNOWN_DEPENDENT")
        print(f"Actual: {result.outcome.value}; reasons: {result.reasons}")
        self.assertEqual(result.outcome, EvidenceIndependenceOutcome.KNOWN_DEPENDENT)

    def test_different_source_labels_without_origins_remain_unknown(self):
        first = self.add("Report A", "Dax has wings.")
        second = self.add("Report B", "Dax has wings.")

        result = self.assessor.assess_pair(first, second)

        print("\n[2] Different labels, no provenance")
        print("Expected: UNKNOWN")
        print(f"Actual: {result.outcome.value}; reasons: {result.reasons}")
        self.assertEqual(result.outcome, EvidenceIndependenceOutcome.UNKNOWN)

    def test_different_source_ids_alone_do_not_establish_independence(self):
        source_a = self.core.create_evidence_source(
            "Publisher A", kind=EvidenceSourceKind.PUBLICATION
        )
        source_b = self.core.create_evidence_source(
            "Publisher B", kind=EvidenceSourceKind.PUBLICATION
        )
        first = self.add("Publisher A", "Dax has wings.", source_id=source_a.id)
        second = self.add("Publisher B", "Dax has wings.", source_id=source_b.id)

        result = self.assessor.assess_pair(first, second)

        print("\n[3] Different stable source IDs, no origin evidence")
        print("Expected: UNKNOWN, not INDEPENDENCE_SUPPORTED")
        print(f"Actual: {result.outcome.value}")
        self.assertEqual(result.outcome, EvidenceIndependenceOutcome.UNKNOWN)

    def test_same_source_can_provide_distinct_observations(self):
        source = self.core.create_evidence_source(
            "Researcher A", kind=EvidenceSourceKind.PERSON
        )
        origin_a = self.core.create_evidence_origin("Observation A")
        origin_b = self.core.create_evidence_origin("Observation B")
        first = self.add("Researcher A", "Dax has wings.", source_id=source.id, origin_id=origin_a.id)
        second = self.add("Researcher A", "Dax has wings again.", source_id=source.id, origin_id=origin_b.id)

        result = self.assessor.assess_pair(first, second)

        print("\n[4] Same source, separate origin IDs")
        print("Expected: UNKNOWN; same source is not proof of dependence")
        print(f"Actual: {result.outcome.value}")
        self.assertEqual(result.outcome, EvidenceIndependenceOutcome.UNKNOWN)

    def test_derivation_chain_establishes_dependence(self):
        first = self.add("Original source", "Original report.")
        second = self.add("Republisher", "Republished report.")
        third = self.add("Aggregator", "Aggregated report.")
        self.relation(second, ProvenanceRelationKind.DERIVED_FROM, first)
        self.relation(third, ProvenanceRelationKind.DERIVED_FROM, second)

        result = self.assessor.assess_pair(first, third)

        print("\n[5] Two-step derivation chain")
        print("Expected: KNOWN_DEPENDENT")
        print(f"Actual: {result.outcome.value}; relation IDs: {result.provenance_relation_ids}")
        self.assertEqual(result.outcome, EvidenceIndependenceOutcome.KNOWN_DEPENDENT)
        self.assertEqual(len(result.provenance_relation_ids), 2)

    def test_explicit_independence_is_reported_with_its_basis(self):
        first = self.add("Lab A", "Observation A.")
        second = self.add("Lab B", "Observation B.")
        relation = self.relation(
            first,
            ProvenanceRelationKind.INDEPENDENCE_SUPPORTED,
            second,
            basis="Separate instruments and separately recorded observations were reviewed.",
        )

        result = self.assessor.assess_pair(first, second)

        print("\n[6] Explicit independence assertion")
        print(f"Expected: INDEPENDENCE_SUPPORTED with basis from {relation.id}")
        print(f"Actual: {result.outcome.value}; reasons: {result.reasons}")
        self.assertEqual(result.outcome, EvidenceIndependenceOutcome.INDEPENDENCE_SUPPORTED)
        self.assertTrue(any("Separate instruments" in reason for reason in result.reasons))

    def test_conflicting_dependence_and_independence_assertions_abstain(self):
        origin = self.core.create_evidence_origin("Shared observation")
        first = self.add("Publisher A", "Report A.", origin_id=origin.id)
        second = self.add("Publisher B", "Report B.", origin_id=origin.id)
        self.relation(
            first,
            ProvenanceRelationKind.INDEPENDENCE_SUPPORTED,
            second,
            basis="A reviewer separately asserted independence.",
        )

        result = self.assessor.assess_pair(first, second)

        print("\n[7] Conflicting provenance assertions")
        print("Expected: PROVENANCE_CONFLICT")
        print(f"Actual: {result.outcome.value}; reasons: {result.reasons}")
        self.assertEqual(result.outcome, EvidenceIndependenceOutcome.PROVENANCE_CONFLICT)

    def test_possible_duplicate_is_only_a_warning(self):
        first = self.add("Publisher A", "Identical wording.")
        second = self.add("Publisher B", "Identical wording.")
        self.relation(
            first,
            ProvenanceRelationKind.POSSIBLE_DUPLICATE,
            second,
            basis="Text similarity only; original source not checked.",
        )

        result = self.assessor.assess_pair(first, second)

        print("\n[8] Possible duplicate signal")
        print("Expected: UNKNOWN plus possible_duplicate=True")
        print(f"Actual: {result.outcome.value}; possible_duplicate={result.possible_duplicate}")
        self.assertEqual(result.outcome, EvidenceIndependenceOutcome.UNKNOWN)
        self.assertTrue(result.possible_duplicate)

    def test_proposition_summary_groups_known_dependents_and_preserves_unknowns(self):
        origin = self.core.create_evidence_origin("Shared observation")
        first = self.add("Publisher A", "Report A.", origin_id=origin.id)
        second = self.add("Publisher B", "Report B.", origin_id=origin.id)
        third = self.add("Unresolved source", "Report C.")

        before_weight = self.core.evidence_balance_for(self.claim.id).direct_support_weight
        before_status = self.core.status_for(self.claim.id)
        result = self.assessor.assess_proposition(self.claim.id)

        print("\n[9] Proposition-level summary")
        print("Expected: UNKNOWN overall; two records grouped as known dependent")
        print(f"Actual: {result.outcome.value}; groups={result.known_dependent_groups}")
        self.assertEqual(result.evidence_count, 3)
        self.assertEqual(result.outcome, EvidenceIndependenceOutcome.UNKNOWN)
        self.assertEqual(len(result.known_dependent_groups), 1)
        self.assertEqual(set(result.known_dependent_groups[0]), {first.id, second.id})
        self.assertEqual(result.unknown_pair_count, 2)
        self.assertEqual(self.core.evidence_balance_for(self.claim.id).direct_support_weight, before_weight)
        self.assertEqual(self.core.status_for(self.claim.id), before_status)
        self.assertEqual(before_weight, 3.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
