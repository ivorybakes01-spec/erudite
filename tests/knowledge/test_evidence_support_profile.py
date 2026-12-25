"""Tests for provenance-aware evidence support profiles."""

from __future__ import annotations

import unittest

from eru.knowledge.core.evidence_independence import EvidenceIndependenceAssessor
from eru.knowledge.core.semantic_core import (
    EvidenceOriginKind,
    EvidenceStance,
    ProvenanceEntityType,
    ProvenanceRelationKind,
    SemanticCore,
)


class EvidenceSupportProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.core = SemanticCore()
        subject = self.core.create_concept(label="DAX")
        obj = self.core.create_concept(label="WINGS")
        self.claim = self.core.create_triple(subject.id, "HAS_PROPERTY", obj.id)
        self.assessor = EvidenceIndependenceAssessor(self.core)

    def add(self, source: str, content: str, stance=EvidenceStance.SUPPORTS, *, origin_id=None):
        return self.core.create_evidence(
            self.claim.id,
            stance,
            source,
            1.0,
            content=content,
            underlying_origin_id=origin_id,
        )

    def test_repeated_legacy_label_is_not_mistaken_for_stable_identity_or_independence(self):
        for index in range(100):
            self.add("Field Report A", f"Dax has wings. Copy {index}.")

        before = self.core.evidence_balance_for(self.claim.id)
        profile = self.assessor.assess_support_profile(self.claim.id)
        after = self.core.evidence_balance_for(self.claim.id)
        support = profile.supporting

        print("\n[A] 100 records with one repeated legacy source label")
        print(f"Raw confidence sum: {support.raw_confidence_sum}")
        print(f"Distinct source labels: {len(support.distinct_source_labels)}")
        print(f"Stable source identities: {len(support.stable_source_ids)}")
        print(f"Unknown pair relationships: {support.unknown_pair_count}")
        print(f"Independence-supported pairs: {support.independence_supported_pair_count}")
        print("Interpretation: 100 submissions; independence remains UNKNOWN.")

        self.assertEqual(support.evidence_count, 100)
        self.assertEqual(support.raw_confidence_sum, 100)
        self.assertEqual(support.distinct_source_labels, ("Field Report A",))
        self.assertEqual(support.stable_source_ids, ())
        self.assertEqual(support.unknown_pair_count, 4950)
        self.assertEqual(support.independence_supported_pair_count, 0)
        self.assertEqual(before, after)

    def test_distinct_legacy_labels_do_not_establish_independence(self):
        for index in range(100):
            self.add(f"Publisher {index}", "Dax has wings.")

        support = self.assessor.assess_support_profile(self.claim.id).supporting

        print("\n[B] 100 distinct legacy source labels without stable IDs")
        print(f"Distinct source labels: {len(support.distinct_source_labels)}")
        print(f"Stable source identities: {len(support.stable_source_ids)}")
        print(f"Unknown pair relationships: {support.unknown_pair_count}")

        self.assertEqual(len(support.distinct_source_labels), 100)
        self.assertEqual(support.stable_source_ids, ())
        self.assertEqual(support.unknown_pair_count, 4950)
        self.assertEqual(support.independence_supported_pair_count, 0)

    def test_shared_origin_is_reported_as_known_dependence(self):
        origin = self.core.create_evidence_origin(
            "One original observation", kind=EvidenceOriginKind.OBSERVATION
        )
        self.add("Publisher A", "Dax has wings.", origin_id=origin.id)
        self.add("Publisher B", "The animal possesses wings.", origin_id=origin.id)

        support = self.assessor.assess_support_profile(self.claim.id).supporting

        print("\n[C] Two publishers, one shared underlying origin")
        print(f"Known dependent groups: {len(support.known_dependent_groups)}")
        print(f"Group size: {len(support.known_dependent_groups[0])}")

        self.assertEqual(len(support.known_dependent_groups), 1)
        self.assertEqual(len(support.known_dependent_groups[0]), 2)
        self.assertEqual(support.unknown_pair_count, 0)

    def test_explicit_independence_is_counted_separately_from_raw_volume(self):
        first = self.add("Lab A", "Observation A.")
        second = self.add("Lab B", "Observation B.")
        self.core.create_provenance_relation(
            ProvenanceEntityType.EVIDENCE,
            str(first.id),
            ProvenanceRelationKind.INDEPENDENCE_SUPPORTED,
            ProvenanceEntityType.EVIDENCE,
            str(second.id),
            basis="Separate instruments and separately recorded observations were reviewed.",
            recorded_by="test reviewer",
        )

        support = self.assessor.assess_support_profile(self.claim.id).supporting

        print("\n[D] Two records with an explicit independence assertion")
        print(f"Raw confidence sum: {support.raw_confidence_sum}")
        print(f"Independence-supported pairs: {support.independence_supported_pair_count}")

        self.assertEqual(support.raw_confidence_sum, 2)
        self.assertEqual(support.independence_supported_pair_count, 1)
        self.assertEqual(support.unknown_pair_count, 0)

    def test_repeated_records_with_one_shared_origin_contribute_once(self):
        origin = self.core.create_evidence_origin("One original observation")
        for index in range(3):
            self.add("Publisher", f"Copied report {index}", origin_id=origin.id)

        support = self.assessor.assess_support_profile(self.claim.id).supporting

        self.assertEqual(support.raw_confidence_sum, 3)
        self.assertEqual(support.provenance_adjusted_weight, 1)
        self.assertTrue(support.confidence_aggregation_complete)

    def test_fully_independent_records_can_contribute_additively(self):
        records = [
            self.add(f"Lab {index}", f"Separate observation {index}")
            for index in range(3)
        ]
        for left_index, left in enumerate(records):
            for right in records[left_index + 1:]:
                self.core.create_provenance_relation(
                    ProvenanceEntityType.EVIDENCE,
                    str(left.id),
                    ProvenanceRelationKind.INDEPENDENCE_SUPPORTED,
                    ProvenanceEntityType.EVIDENCE,
                    str(right.id),
                    basis="Separate observations independently reviewed.",
                    recorded_by="test reviewer",
                )

        support = self.assessor.assess_support_profile(self.claim.id).supporting

        self.assertEqual(support.raw_confidence_sum, 3)
        self.assertEqual(support.provenance_adjusted_weight, 3)
        self.assertTrue(support.confidence_aggregation_complete)
        self.assertEqual(support.independence_supported_pair_count, 3)

    def test_partial_independence_does_not_allow_unresolved_records_to_add_weight(self):
        first = self.add("Lab A", "Observation A")
        second = self.add("Lab B", "Observation B")
        self.add("Lab C", "Observation C")
        self.core.create_provenance_relation(
            ProvenanceEntityType.EVIDENCE,
            str(first.id),
            ProvenanceRelationKind.INDEPENDENCE_SUPPORTED,
            ProvenanceEntityType.EVIDENCE,
            str(second.id),
            basis="A and B were separately observed.",
            recorded_by="test reviewer",
        )

        support = self.assessor.assess_support_profile(self.claim.id).supporting

        self.assertEqual(support.raw_confidence_sum, 3)
        self.assertEqual(support.provenance_adjusted_weight, 1)
        self.assertFalse(support.confidence_aggregation_complete)
        self.assertEqual(support.unknown_pair_count, 2)

    def test_provenance_conflict_blocks_additive_weight(self):
        origin = self.core.create_evidence_origin("One original observation")
        first = self.add("Publisher A", "Report A", origin_id=origin.id)
        second = self.add("Publisher B", "Report B", origin_id=origin.id)
        self.core.create_provenance_relation(
            ProvenanceEntityType.EVIDENCE,
            str(first.id),
            ProvenanceRelationKind.INDEPENDENCE_SUPPORTED,
            ProvenanceEntityType.EVIDENCE,
            str(second.id),
            basis="A reviewer asserted independence.",
            recorded_by="test reviewer",
        )

        support = self.assessor.assess_support_profile(self.claim.id).supporting

        self.assertEqual(support.provenance_conflict_pair_count, 1)
        self.assertEqual(support.provenance_adjusted_weight, 1)
        self.assertFalse(support.confidence_aggregation_complete)

    def test_single_record_contributes_its_own_confidence(self):
        self.add("One source", "One observation")
        support = self.assessor.assess_support_profile(self.claim.id).supporting

        self.assertEqual(support.provenance_adjusted_weight, 1)
        self.assertTrue(support.confidence_aggregation_complete)

    def test_epistemic_assessment_does_not_let_copied_support_outweigh_independent_challenges(self):
        origin = self.core.create_evidence_origin("One original supporting observation")
        for index in range(100):
            self.add("Republishing source", f"Copied supporting report {index}", origin_id=origin.id)

        challenge_a = self.add("Independent reviewer A", "Separate challenge A", EvidenceStance.CHALLENGES)
        challenge_b = self.add("Independent reviewer B", "Separate challenge B", EvidenceStance.CHALLENGES)
        self.core.create_provenance_relation(
            ProvenanceEntityType.EVIDENCE,
            str(challenge_a.id),
            ProvenanceRelationKind.INDEPENDENCE_SUPPORTED,
            ProvenanceEntityType.EVIDENCE,
            str(challenge_b.id),
            basis="Separate observations were independently reviewed.",
            recorded_by="test reviewer",
        )

        raw = self.core.evidence_balance_for(self.claim.id)
        epistemic = self.core.epistemic_evidence_balance_for(self.claim.id)

        self.assertEqual(raw.direct_support_weight, 100)
        self.assertEqual(raw.challenging_weight, 2)
        self.assertEqual(epistemic.direct_support_weight, 1)
        self.assertEqual(epistemic.challenging_weight, 2)
        self.assertEqual(
            self.core.assessment_for(self.claim.id).value,
            "CHALLENGED",
        )

    def test_unresolved_provenance_cannot_create_additive_corroboration(self):
        for index in range(100):
            self.add(f"Unknown source {index}", f"Unverified copy {index}")
        self.add("One challenger", "One challenge", EvidenceStance.CHALLENGES)

        raw = self.core.evidence_balance_for(self.claim.id)
        epistemic = self.core.epistemic_evidence_balance_for(self.claim.id)

        self.assertEqual(raw.direct_support_weight, 100)
        self.assertEqual(epistemic.direct_support_weight, 1)
        self.assertEqual(epistemic.challenging_weight, 1)
        self.assertEqual(
            self.core.assessment_for(self.claim.id).value,
            "CONFLICTING",
        )

    def test_support_and_challenge_profiles_are_separate(self):
        self.add("Support report", "Dax has wings.")
        self.add("Challenge report", "Dax does not have wings.", EvidenceStance.CHALLENGES)

        profile = self.assessor.assess_support_profile(self.claim.id)

        self.assertEqual(profile.supporting.evidence_count, 1)
        self.assertEqual(profile.supporting.raw_confidence_sum, 1)
        self.assertEqual(profile.challenging.evidence_count, 1)
        self.assertEqual(profile.challenging.raw_confidence_sum, 1)
        self.assertEqual(profile.supporting.pair_assessments, ())
        self.assertEqual(profile.challenging.pair_assessments, ())


if __name__ == "__main__":
    unittest.main(verbosity=2)
