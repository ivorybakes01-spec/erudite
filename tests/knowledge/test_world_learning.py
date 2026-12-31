import unittest
from datetime import datetime, timedelta, timezone

from eru.knowledge.core.semantic_core import (
    Argument, EvidenceStance, KnowledgeStatus, Polarity, Quantification,
    Scope, SemanticCore,
)
from eru.knowledge.core.semantic_core_models import (
    ProvenanceEntityType, ProvenanceRelationKind,
)
from eru.knowledge.situation_model import SituationSnapshot
from eru.knowledge.world_learning import (
    ExperienceRevisionKind, ProvenanceIndependence, WorldExperienceLearner,
)


T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


class WorldExperienceLearnerTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.a = self.core.create_concept(label="entity")
        self.b = self.core.create_concept(label="property")
        self.proposition = self.core.create_proposition(
            "HAS_PROPERTY",
            (Argument("SUBJECT", self.a.id), Argument("PROPERTY", self.b.id)),
            polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        self.learner = WorldExperienceLearner()

    def snapshot(self, at):
        return SituationSnapshot.capture(
            self.core, (self.proposition.id,), captured_at=at,
        )

    def test_new_support_becomes_candidate_not_automatic_learning(self):
        earlier = self.snapshot(T0)
        evidence = self.core.create_evidence(
            self.proposition.id, EvidenceStance.SUPPORTS, "sensor", .9,
        )
        later = self.snapshot(T0 + timedelta(seconds=1))
        before = self.core.to_dict()
        packet = self.learner.review(self.core, earlier, later)
        self.assertEqual(packet.candidates[0].kind, ExperienceRevisionKind.NEW_SUPPORT)
        self.assertIn(evidence.id, packet.candidates[0].new_evidence_ids)
        self.assertTrue(packet.candidates[0].requires_adjudication)
        self.assertFalse(packet.canonical_state_changed)
        self.assertEqual(self.core.to_dict(), before)

    def test_repeated_evidence_with_same_origin_is_flagged_dependent(self):
        earlier = self.snapshot(T0)
        origin = self.core.create_evidence_origin("same sensor capture")
        self.core.create_evidence(
            self.proposition.id, EvidenceStance.SUPPORTS, "sensor A", .8,
            underlying_origin_id=origin.id,
        )
        later = self.snapshot(T0 + timedelta(seconds=1))
        self.core.create_evidence(
            self.proposition.id, EvidenceStance.SUPPORTS, "sensor B", .8,
            underlying_origin_id=origin.id,
        )
        latest = self.snapshot(T0 + timedelta(seconds=2))
        packet = self.learner.review(self.core, later, latest)
        candidate = packet.candidates[0]
        self.assertEqual(candidate.provenance_independence, ProvenanceIndependence.POSSIBLY_DEPENDENT)
        self.assertIn("MULTIPLE_RECORDS_SHARE_AN_UNDERLYING_ORIGIN", candidate.warnings)

    def test_independence_requires_explicit_provenance_relation(self):
        earlier = self.snapshot(T0)
        first = self.core.create_evidence(self.proposition.id, EvidenceStance.SUPPORTS, "s1", .8)
        second = self.core.create_evidence(self.proposition.id, EvidenceStance.SUPPORTS, "s2", .8)
        self.core.create_provenance_relation(
            ProvenanceEntityType.EVIDENCE, str(first.id),
            ProvenanceRelationKind.INDEPENDENCE_SUPPORTED,
            ProvenanceEntityType.EVIDENCE, str(second.id),
            basis="separate instruments and acquisition paths", recorded_by="reviewer",
        )
        later = self.snapshot(T0 + timedelta(seconds=1))
        packet = self.learner.review(self.core, earlier, later)
        self.assertEqual(
            packet.candidates[0].provenance_independence,
            ProvenanceIndependence.EXPLICITLY_SUPPORTED,
        )

    def test_distinct_records_without_independence_claim_remain_unknown(self):
        earlier = self.snapshot(T0)
        self.core.create_evidence(self.proposition.id, EvidenceStance.SUPPORTS, "s1", .8)
        self.core.create_evidence(self.proposition.id, EvidenceStance.SUPPORTS, "s2", .8)
        later = self.snapshot(T0 + timedelta(seconds=1))
        packet = self.learner.review(self.core, earlier, later)
        self.assertEqual(packet.candidates[0].provenance_independence, ProvenanceIndependence.UNKNOWN)

    def test_explicit_challenge_is_review_candidate(self):
        earlier = self.snapshot(T0)
        self.core.create_evidence(self.proposition.id, EvidenceStance.SUPPORTS, "sensor", .9)
        supported = self.snapshot(T0 + timedelta(seconds=1))
        self.core.create_evidence(self.proposition.id, EvidenceStance.CHALLENGES, "review", .9)
        challenged = self.snapshot(T0 + timedelta(seconds=2))
        packet = self.learner.review(self.core, supported, challenged)
        self.assertEqual(packet.candidates[0].kind, ExperienceRevisionKind.SUPPORT_WITHDRAWN)

    def test_unobserved_later_proposition_is_not_negative_evidence(self):
        earlier = self.snapshot(T0)
        later = SituationSnapshot.capture(
            self.core, (), captured_at=T0 + timedelta(seconds=1),
        )
        packet = self.learner.review(self.core, earlier, later)
        self.assertIn(
            "UNOBSERVED_PROPOSITIONS_ARE_NOT_NEGATIVE_EVIDENCE",
            packet.global_warnings,
        )
        self.assertEqual(packet.candidates, ())

    def test_scope_mismatch_is_flagged_and_not_compared(self):
        earlier = SituationSnapshot.capture(
            self.core, (self.proposition.id,), captured_at=T0, scope="ROOM_A",
        )
        later = SituationSnapshot.capture(
            self.core, (self.proposition.id,), captured_at=T0 + timedelta(seconds=1),
            scope="ROOM_B",
        )
        packet = self.learner.review(self.core, earlier, later)
        self.assertIn("SNAPSHOT_SCOPES_DIFFER", packet.global_warnings)
        self.assertEqual(packet.candidates, ())

    def test_user_adjudication_records_audited_status_revision(self):
        earlier = self.snapshot(T0)
        self.core.create_evidence(self.proposition.id, EvidenceStance.SUPPORTS, "sensor", .9)
        later = self.snapshot(T0 + timedelta(seconds=1))
        candidate = self.learner.review(self.core, earlier, later).candidates[0]
        with self.assertRaises(PermissionError):
            self.learner.adjudicate_status(
                self.core, candidate, KnowledgeStatus.OBSERVED,
                actor="automated", reason="automatic",
            )
        revision = self.learner.adjudicate_status(
            self.core, candidate, KnowledgeStatus.OBSERVED,
            actor="user", reason="reviewed the evidence",
        )
        self.assertEqual(revision.new_status, KnowledgeStatus.OBSERVED)
        self.assertIsNone(revision.previous_status)
        self.assertEqual(revision.actor, "user")
        self.assertEqual(revision.reason, "reviewed the evidence")
        self.assertEqual(self.core.status_for(self.proposition.id), KnowledgeStatus.OBSERVED)

    def test_adjudication_requires_reason(self):
        earlier = self.snapshot(T0)
        self.core.create_evidence(self.proposition.id, EvidenceStance.SUPPORTS, "sensor", .9)
        later = self.snapshot(T0 + timedelta(seconds=1))
        candidate = self.learner.review(self.core, earlier, later).candidates[0]
        with self.assertRaises(ValueError):
            self.learner.adjudicate_status(
                self.core, candidate, KnowledgeStatus.OBSERVED,
                actor="user", reason=" ",
            )

    def test_review_packet_preserves_evidence_ids(self):
        earlier = self.snapshot(T0)
        evidence = self.core.create_evidence(
            self.proposition.id, EvidenceStance.SUPPORTS, "sensor", .9,
        )
        later = self.snapshot(T0 + timedelta(seconds=1))
        packet = self.learner.review(self.core, earlier, later)
        self.assertIn(evidence.id, packet.candidates[0].new_evidence_ids)
        self.assertIn(evidence.id, later.observations[0].active_evidence_ids)


if __name__ == "__main__":
    unittest.main()
