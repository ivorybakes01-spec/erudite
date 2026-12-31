import unittest
from datetime import datetime, timedelta, timezone

from eru.knowledge.core.semantic_core import (
    Argument, EvidenceOrigin, EvidenceStance, KnowledgeStatus,
    Polarity, Quantification, Scope, SemanticCore,
)
from eru.knowledge.core.structured_data import StructuredData
from eru.knowledge.situation_model import (
    ChangeKind, SituationSnapshot, compare_situations,
)


UTC = timezone.utc
T0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


class SituationSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.subject = self.core.create_concept(label="subject")
        self.obj = self.core.create_concept(label="object")
        self.proposition = self.core.create_proposition(
            "LOCATED_AT",
            (Argument("SUBJECT", self.subject.id), Argument("LOCATION", self.obj.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )

    def snapshot(self, at, ids=None, scope="EXPLICIT_PROPOSITION_SET"):
        return SituationSnapshot.capture(
            self.core,
            [self.proposition.id] if ids is None else ids,
            captured_at=at,
            scope=scope,
        )

    def test_snapshot_preserves_separate_observation_event_and_valid_times(self):
        event_at = T0 - timedelta(hours=2)
        valid_from = T0 - timedelta(days=1)
        snap = SituationSnapshot.capture(
            self.core, [self.proposition.id], captured_at=T0,
            observed_at=T0 - timedelta(minutes=1),
            event_times={self.proposition.id: event_at},
            valid_intervals={self.proposition.id: (valid_from, None)},
        )
        item = snap.observations[0]
        self.assertEqual(item.observed_at, T0 - timedelta(minutes=1))
        self.assertEqual(item.event_at, event_at)
        self.assertEqual(item.valid_from, valid_from)

    def test_naive_timestamps_are_rejected(self):
        with self.assertRaises(ValueError):
            self.snapshot(datetime(2026, 1, 1, 12, 0))

    def test_unknown_proposition_is_not_accepted_as_an_observation(self):
        with self.assertRaises(KeyError):
            self.snapshot(T0, ["missing"])

    def test_missing_from_later_snapshot_is_not_treated_as_false(self):
        earlier = self.snapshot(T0)
        later = self.snapshot(T0 + timedelta(minutes=1), ids=[])
        result = compare_situations(earlier, later)
        self.assertEqual(result.changes[0].kind, ChangeKind.NOT_COMPARABLE)
        self.assertIn("unknown", result.changes[0].explanation.lower())

    def test_newly_supported_requires_later_supporting_assessment(self):
        earlier = self.snapshot(T0)
        evidence = self.core.create_evidence(
            self.proposition.id, EvidenceStance.SUPPORTS, "sensor", 0.9,
            origin=EvidenceOrigin.OBSERVATION,
        )
        later = self.snapshot(T0 + timedelta(minutes=1))
        result = compare_situations(earlier, later)
        self.assertEqual(result.changes[0].kind, ChangeKind.NEWLY_SUPPORTED)
        self.assertIn(evidence.id, later.observations[0].active_evidence_ids)
        self.assertEqual(self.core.status_for(self.proposition.id), KnowledgeStatus.UNKNOWN)

    def test_retracted_support_is_no_longer_supported_not_false(self):
        evidence = self.core.create_evidence(
            self.proposition.id, EvidenceStance.SUPPORTS, "sensor", 0.9,
            origin=EvidenceOrigin.OBSERVATION,
        )
        earlier = self.snapshot(T0)
        self.core.retract_evidence(
            evidence.id, actor="test", reason="sensor calibration invalid",
        )
        later = self.snapshot(T0 + timedelta(seconds=1))
        result = compare_situations(earlier, later)
        self.assertEqual(result.changes[0].kind, ChangeKind.NO_LONGER_SUPPORTED)
        self.assertIn("does not prove", result.changes[0].explanation)

    def test_structured_value_change_is_detected(self):
        first = self.core.create_proposition(
            "HAS_VALUE",
            (Argument("SUBJECT", self.subject.id), Argument("OBJECT", self.obj.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            data=StructuredData("NUMBER", "12"),
        )
        earlier = self.snapshot(T0, ids=[first.id])
        second = self.core.create_proposition(
            "HAS_VALUE",
            (Argument("SUBJECT", self.subject.id), Argument("OBJECT", self.obj.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            data=StructuredData("NUMBER", "14"),
        )
        later = self.snapshot(T0 + timedelta(seconds=1), ids=[second.id])
        result = compare_situations(earlier, later)
        self.assertEqual(result.changes[0].kind, ChangeKind.VALUE_CHANGED)

    def test_argument_role_change_is_reported_as_relationship_change(self):
        earlier = self.snapshot(T0)
        changed = self.core.create_proposition(
            "LOCATED_AT",
            (Argument("SUBJECT", self.obj.id), Argument("LOCATION", self.subject.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        later = self.snapshot(T0 + timedelta(seconds=1), ids=[changed.id])
        result = compare_situations(earlier, later)
        self.assertEqual(result.changes[0].kind, ChangeKind.RELATION_CHANGED)
        self.assertEqual(result.unobserved_earlier_ids, ())
        self.assertEqual(result.unobserved_later_ids, ())

    def test_time_order_is_required(self):
        with self.assertRaises(ValueError):
            compare_situations(self.snapshot(T0), self.snapshot(T0))

    def test_different_snapshot_scopes_are_not_compared(self):
        earlier = self.snapshot(T0, scope="ROOM_A")
        later = self.snapshot(T0 + timedelta(seconds=1), scope="ROOM_B")
        result = compare_situations(earlier, later)
        self.assertEqual(result.changes[0].kind, ChangeKind.NOT_COMPARABLE)

    def test_comparison_does_not_mutate_semantic_core(self):
        before = self.core.to_dict()
        earlier = self.snapshot(T0)
        later = self.snapshot(T0 + timedelta(seconds=1))
        compare_situations(earlier, later)
        self.assertEqual(self.core.to_dict(), before)

    def test_explicit_contradiction_is_distinguished_from_missing_support(self):
        earlier = self.snapshot(T0)
        self.core.set_status(
            self.proposition.id, KnowledgeStatus.CONTRADICTED,
            actor="user", reason="explicit test adjudication",
        )
        later = self.snapshot(T0 + timedelta(seconds=1))
        result = compare_situations(earlier, later)
        self.assertEqual(result.changes[0].kind, ChangeKind.CONTRADICTED)


if __name__ == "__main__":
    unittest.main()
