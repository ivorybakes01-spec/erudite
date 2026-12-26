"""Append-only evidence retraction and correction lifecycle tests."""

from __future__ import annotations

import unittest
from decimal import Decimal

from eru.knowledge.core.semantic_core import (
    EvidenceLifecycleAction,
    EvidenceStance,
    PropositionAssessment,
    SemanticCore,
)


class EvidenceLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.core = SemanticCore()
        subject = self.core.create_concept(label="DAX")
        obj = self.core.create_concept(label="WINGS")
        self.claim = self.core.create_triple(subject.id, "HAS_PROPERTY", obj.id)

    def add_support(self, source="Field Report A", confidence=0.8):
        return self.core.create_evidence(
            self.claim.id, EvidenceStance.SUPPORTS, source, confidence,
            content="Observed wings.",
        )

    def test_retraction_preserves_record_but_removes_active_assessment_weight(self):
        evidence = self.add_support()
        self.assertEqual(self.core.assessment_for(self.claim.id), PropositionAssessment.SUPPORTED)

        event = self.core.retract_evidence(
            evidence.id, actor="Field Report A", reason="The observation was withdrawn."
        )

        self.assertEqual(self.core.get_evidence(evidence.id), evidence)
        self.assertFalse(self.core.is_evidence_active(evidence.id))
        self.assertEqual(self.core.active_evidence_for(self.claim.id), ())
        self.assertEqual(self.core.evidence_balance_for(self.claim.id).direct_support_weight, 0)
        self.assertEqual(self.core.assessment_for(self.claim.id), PropositionAssessment.UNKNOWN)
        self.assertEqual(event.action, EvidenceLifecycleAction.RETRACTED)
        self.assertEqual(event.actor, "Field Report A")
        self.assertEqual(event.reason, "The observation was withdrawn.")

    def test_retraction_does_not_affect_unrelated_evidence(self):
        first = self.add_support("Source A", 0.6)
        second = self.add_support("Source B", 0.9)
        self.core.retract_evidence(first.id, actor="Source A", reason="Mistaken record.")

        self.assertFalse(self.core.is_evidence_active(first.id))
        self.assertTrue(self.core.is_evidence_active(second.id))
        self.assertEqual(self.core.evidence_balance_for(self.claim.id).direct_support_weight, Decimal("0.9"))

    def test_correction_supersedes_old_record_and_adds_replacement(self):
        original = self.add_support(confidence=0.9)
        corrected = self.core.correct_evidence(
            original.id,
            stance=EvidenceStance.CHALLENGES,
            source="Field Report A",
            confidence=0.7,
            content="Corrected observation: the claim is false.",
            actor="Field Report A",
            reason="The initial observation was recorded incorrectly.",
        )

        self.assertEqual(self.core.get_evidence(original.id), original)
        self.assertFalse(self.core.is_evidence_active(original.id))
        self.assertTrue(self.core.is_evidence_active(corrected.id))
        self.assertEqual(corrected.stance, EvidenceStance.CHALLENGES)
        self.assertEqual(self.core.active_evidence_for(self.claim.id), (corrected,))
        self.assertEqual(self.core.evidence_balance_for(self.claim.id).direct_support_weight, 0)
        self.assertEqual(self.core.evidence_balance_for(self.claim.id).challenging_weight, Decimal("0.7"))
        events = self.core.evidence_lifecycle_for(original.id)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].action, EvidenceLifecycleAction.SUPERSEDED)
        self.assertEqual(events[0].replacement_evidence_id, corrected.id)

    def test_invalid_lifecycle_operations_do_not_partially_mutate_state(self):
        evidence = self.add_support()
        with self.assertRaises(ValueError):
            self.core.retract_evidence(evidence.id, actor="", reason="Withdrawal.")
        self.assertTrue(self.core.is_evidence_active(evidence.id))
        self.assertEqual(self.core.evidence_lifecycle_events(), ())

        self.core.retract_evidence(evidence.id, actor="Source", reason="Withdrawn.")
        before = self.core.evidences()
        with self.assertRaises(ValueError):
            self.core.retract_evidence(evidence.id, actor="Source", reason="Again.")
        self.assertEqual(self.core.evidences(), before)
        self.assertEqual(len(self.core.evidence_lifecycle_events()), 1)

    def test_invalid_correction_does_not_create_replacement_or_lifecycle_event(self):
        original = self.add_support()
        with self.assertRaises(ValueError):
            self.core.correct_evidence(
                original.id, stance=EvidenceStance.SUPPORTS, source="Source",
                confidence=0.5, actor="Source", reason="",
            )
        self.assertEqual(self.core.evidences(), (original,))
        self.assertTrue(self.core.is_evidence_active(original.id))
        self.assertEqual(self.core.evidence_lifecycle_events(), ())

    def test_retracted_evidence_invalidates_dependent_typed_records(self):
        evidence = self.add_support()
        self.core.record_quantity_measurement(self.claim.id, evidence.id, 4, "items")
        self.core.record_spatial_position(
            self.claim.id, evidence.id, frame="world",
            coordinates=(1, 2), unit="m",
        )
        self.core.retract_evidence(evidence.id, actor="Source", reason="Withdrawn.")

        self.assertEqual(self.core.quantity_measurements_for(self.claim.id), ())
        self.assertEqual(self.core.spatial_positions_for(self.claim.id), ())
        with self.assertRaises(ValueError):
            self.core.record_quantity_measurement(self.claim.id, evidence.id, 4, "items")
        with self.assertRaises(ValueError):
            self.core.record_spatial_position(
                self.claim.id, evidence.id, frame="world",
                coordinates=(1, 2), unit="m",
            )

    def test_snapshot_round_trip_preserves_lifecycle_and_active_assessment(self):
        evidence = self.add_support()
        self.core.record_quantity_measurement(self.claim.id, evidence.id, 4, "items")
        self.core.record_spatial_position(
            self.claim.id, evidence.id, frame="world",
            coordinates=(1, 2), unit="m",
        )
        self.core.retract_evidence(evidence.id, actor="Source", reason="Withdrawn.")
        snapshot = self.core.to_dict()
        restored = SemanticCore.from_dict(snapshot)

        self.assertEqual(restored.evidences(), self.core.evidences())
        self.assertEqual(restored.evidence_lifecycle_events(), self.core.evidence_lifecycle_events())
        self.assertFalse(restored.is_evidence_active(evidence.id))
        self.assertEqual(restored.assessment_for(self.claim.id), self.core.assessment_for(self.claim.id))
        self.assertEqual(restored.quantity_measurements_for(self.claim.id), ())
        self.assertEqual(restored.spatial_positions_for(self.claim.id), ())
        self.assertEqual(snapshot["format_version"], 10)

    def test_correction_history_survives_snapshot_round_trip(self):
        original = self.add_support()
        corrected = self.core.correct_evidence(
            original.id, stance=EvidenceStance.SUPPORTS, source="Source",
            confidence=0.6, content="Corrected observation.",
            actor="Source", reason="Corrected measurement.",
        )
        restored = SemanticCore.from_dict(self.core.to_dict())

        self.assertEqual(restored.get_evidence(original.id), original)
        self.assertEqual(restored.get_evidence(corrected.id), corrected)
        self.assertFalse(restored.is_evidence_active(original.id))
        self.assertTrue(restored.is_evidence_active(corrected.id))
        self.assertEqual(restored.evidence_lifecycle_for(original.id)[0].replacement_evidence_id, corrected.id)

    def test_retracting_last_support_flags_established_status_without_changing_it(self):
        from eru.knowledge.core.semantic_core import KnowledgeStatus

        evidence = self.add_support(confidence=0.9)
        self.core.set_status(
            self.claim.id, KnowledgeStatus.ESTABLISHED,
            actor="user", reason="Reviewed and established.",
        )
        revisions_before = self.core.revisions_for(self.claim.id)

        self.core.retract_evidence(
            evidence.id, actor="Field Report A", reason="The observation was withdrawn."
        )

        review = self.core.status_review_for(self.claim.id)
        self.assertEqual(self.core.status_for(self.claim.id), KnowledgeStatus.ESTABLISHED)
        self.assertEqual(review.status, KnowledgeStatus.ESTABLISHED)
        self.assertEqual(review.assessment, PropositionAssessment.UNKNOWN)
        self.assertTrue(review.requires_review)
        self.assertIn("no longer has active supporting evidence", review.reason)
        self.assertEqual(self.core.revisions_for(self.claim.id), revisions_before)

    def test_retracting_one_of_multiple_supports_does_not_flag_review(self):
        from eru.knowledge.core.semantic_core import KnowledgeStatus

        first = self.add_support("Source A", 0.8)
        self.add_support("Source B", 0.9)
        self.core.set_status(
            self.claim.id, KnowledgeStatus.ESTABLISHED,
            actor="user", reason="Reviewed and established.",
        )

        self.core.retract_evidence(
            first.id, actor="Source A", reason="One observation was withdrawn."
        )

        review = self.core.status_review_for(self.claim.id)
        self.assertEqual(review.assessment, PropositionAssessment.SUPPORTED)
        self.assertFalse(review.requires_review)

    def test_retracted_support_can_be_replaced_and_clear_computed_review(self):
        from eru.knowledge.core.semantic_core import KnowledgeStatus

        evidence = self.add_support(confidence=0.9)
        self.core.set_status(
            self.claim.id, KnowledgeStatus.ESTABLISHED,
            actor="user", reason="Reviewed and established.",
        )
        self.core.retract_evidence(
            evidence.id, actor="Source", reason="Original observation withdrawn."
        )
        self.assertTrue(self.core.status_review_for(self.claim.id).requires_review)

        self.add_support("Replacement Source", 0.85)

        review = self.core.status_review_for(self.claim.id)
        self.assertEqual(self.core.status_for(self.claim.id), KnowledgeStatus.ESTABLISHED)
        self.assertEqual(review.assessment, PropositionAssessment.SUPPORTED)
        self.assertFalse(review.requires_review)

    def test_challenges_flag_established_status_for_review_without_adjudicating_it(self):
        from eru.knowledge.core.semantic_core import KnowledgeStatus

        self.add_support(confidence=0.9)
        self.core.set_status(
            self.claim.id, KnowledgeStatus.ESTABLISHED,
            actor="user", reason="Reviewed and established.",
        )
        self.core.create_evidence(
            self.claim.id, EvidenceStance.CHALLENGES, "Counter-source", 0.95,
            content="Counterevidence.",
        )
        revisions_before = self.core.revisions_for(self.claim.id)

        review = self.core.status_review_for(self.claim.id)
        self.assertEqual(self.core.status_for(self.claim.id), KnowledgeStatus.ESTABLISHED)
        self.assertEqual(review.assessment, PropositionAssessment.CHALLENGED)
        self.assertTrue(review.requires_review)
        self.assertEqual(self.core.revisions_for(self.claim.id), revisions_before)

    def test_non_established_status_does_not_create_established_truth_review(self):
        from eru.knowledge.core.semantic_core import KnowledgeStatus

        evidence = self.add_support()
        self.core.set_status(
            self.claim.id, KnowledgeStatus.PROVISIONAL,
            actor="system", reason="Pending user review.",
        )
        self.core.retract_evidence(
            evidence.id, actor="Source", reason="Observation withdrawn."
        )

        review = self.core.status_review_for(self.claim.id)
        self.assertEqual(review.status, KnowledgeStatus.PROVISIONAL)
        self.assertEqual(review.assessment, PropositionAssessment.UNKNOWN)
        self.assertFalse(review.requires_review)


if __name__ == "__main__":
    unittest.main()
