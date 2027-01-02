import unittest
from datetime import datetime, timedelta, timezone

from eru.knowledge.core.semantic_core import (
    Argument, EvidenceStance, Polarity, Quantification, Scope, SemanticCore,
)
from eru.knowledge.core.structured_data import StructuredData
from eru.knowledge.situation_model import SituationSnapshot
from eru.knowledge.world_transition import (
    TransitionReviewStatus, review_action_transition,
)


T0 = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)


class WorldTransitionReviewTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.actor = self.core.create_concept(label="ACTOR")
        self.device = self.core.create_concept(label="DEVICE")
        self.state = self.core.create_concept(label="ON")
        self.action = self.core.create_proposition(
            "SWITCH_ON",
            (Argument("AGENT", self.actor.id), Argument("OBJECT", self.device.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context="ROOM_A",
        )
        self.action_evidence = self.core.create_evidence(
            self.action.id, EvidenceStance.SUPPORTS, "action-observer", 0.95,
        )
        self.before_effect = self.core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", self.device.id), Argument("OBJECT", self.state.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context="ROOM_A",
            data=StructuredData("STATE", "\"OFF\""),
        )
        self.core.create_evidence(
            self.before_effect.id, EvidenceStance.SUPPORTS, "state-sensor-before", 0.95,
        )
        self.effect = self.core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", self.device.id), Argument("OBJECT", self.state.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context="ROOM_A",
            data=StructuredData("STATE", "\"ON\""),
        )
        self.effect_evidence = self.core.create_evidence(
            self.effect.id, EvidenceStance.SUPPORTS, "state-sensor-after", 0.95,
        )

    def snapshots(self, *, event_at=None, scope="DEVICE_SESSION"):
        before = SituationSnapshot.capture(
            self.core, (self.before_effect.id,), captured_at=T0, scope=scope,
        )
        after = SituationSnapshot.capture(
            self.core, (self.effect.id,), captured_at=T0 + timedelta(seconds=5),
            event_times={} if event_at is None else {self.effect.id: event_at},
            scope=scope,
        )
        return before, after

    def review(self, *, event_at=None, action_time=T0 + timedelta(seconds=1),
               scope="DEVICE_SESSION"):
        before, after = self.snapshots(event_at=event_at, scope=scope)
        return review_action_transition(
            self.core, before, after,
            action_proposition_id=str(self.action.id),
            action_observed_at=action_time,
        )

    def test_temporally_ordered_change_is_candidate_not_causal_fact(self):
        result = self.review(event_at=T0 + timedelta(seconds=2))
        self.assertEqual(result.status, TransitionReviewStatus.REVIEW_REQUIRED)
        self.assertEqual(len(result.effect_reviews), 1)
        assessment = result.effect_reviews[0].causal_assessment
        self.assertEqual(assessment.kind.value, "TEMPORAL_PRECEDENCE_ONLY")
        self.assertFalse(assessment.causal_conclusion_established)
        self.assertIn("ALTERNATIVE_CAUSES_AND_CONFOUNDERS_HAVE_NOT_BEEN_EXCLUDED",
                      result.warnings)
        self.assertFalse(result.canonical_state_changed)

    def test_newly_supported_claim_is_not_assumed_to_be_a_new_effect(self):
        before = SituationSnapshot.capture(
            self.core, (), captured_at=T0, scope="DEVICE_SESSION",
        )
        after = SituationSnapshot.capture(
            self.core, (self.effect.id,), captured_at=T0 + timedelta(seconds=5),
            event_times={self.effect.id: T0 + timedelta(seconds=2)},
            scope="DEVICE_SESSION",
        )
        result = review_action_transition(
            self.core, before, after,
            action_proposition_id=str(self.action.id),
            action_observed_at=T0 + timedelta(seconds=1),
        )
        self.assertEqual(result.status, TransitionReviewStatus.NO_SUPPORTED_EFFECTS)
        self.assertEqual(result.effect_reviews, ())
        self.assertIn(
            "NEWLY_SUPPORTED_CLAIMS_ARE_NOT_ASSUMED_TO_BE_NEW_WORLD_EFFECTS",
            result.warnings,
        )

    def test_observation_time_is_not_substituted_for_missing_event_time(self):
        result = self.review()
        self.assertEqual(len(result.effect_reviews), 1)
        self.assertEqual(
            result.effect_reviews[0].causal_assessment.kind.value, "INSUFFICIENT"
        )
        self.assertIsNone(result.effect_reviews[0].event_at)

    def test_effect_before_action_does_not_support_forward_transition(self):
        result = self.review(event_at=T0 + timedelta(milliseconds=500))
        self.assertEqual(
            result.effect_reviews[0].causal_assessment.kind.value, "INSUFFICIENT"
        )
        self.assertEqual(
            result.effect_reviews[0].causal_assessment.temporal_order,
            "EFFECT_PRECEDES_CAUSE",
        )

    def test_effect_event_time_outside_snapshot_interval_is_not_used(self):
        result = self.review(event_at=T0 + timedelta(seconds=8))
        self.assertEqual(
            result.effect_reviews[0].causal_assessment.kind.value, "INSUFFICIENT"
        )
        self.assertIn("EFFECT_EVENT_TIME_OUTSIDE_SNAPSHOT_INTERVAL", result.warnings)

    def test_caller_supplied_timestamps_are_explicitly_flagged(self):
        result = self.review(event_at=T0 + timedelta(seconds=2))
        self.assertIn(
            "CALLER_SUPPLIED_EVENT_TIMESTAMPS_ARE_NOT_AUTHENTICATED_BY_THIS_REVIEW",
            result.warnings,
        )

    def test_action_must_be_inside_snapshot_interval(self):
        before, after = self.snapshots(event_at=T0 + timedelta(seconds=2))
        with self.assertRaisesRegex(ValueError, "within the before/after"):
            review_action_transition(
                self.core, before, after,
                action_proposition_id=str(self.action.id),
                action_observed_at=T0 - timedelta(seconds=1),
            )

    def test_unsupported_action_is_rejected(self):
        self.core.retract_evidence(
            self.action_evidence.id, actor="test", reason="action report withdrawn",
        )
        before, after = self.snapshots(event_at=T0 + timedelta(seconds=2))
        with self.assertRaisesRegex(ValueError, "SUPPORT"):
            review_action_transition(
                self.core, before, after,
                action_proposition_id=str(self.action.id),
                action_observed_at=T0 + timedelta(seconds=1),
            )

    def test_context_mismatch_does_not_create_effect_candidate(self):
        other = self.core.create_proposition(
            "HAS_STATE",
            (Argument("SUBJECT", self.device.id), Argument("OBJECT", self.state.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context="ROOM_B",
        )
        self.core.create_evidence(other.id, EvidenceStance.SUPPORTS, "other-room", 0.9)
        before = SituationSnapshot.capture(self.core, (), captured_at=T0, scope="DEVICE_SESSION")
        after = SituationSnapshot.capture(
            self.core, (other.id,), captured_at=T0 + timedelta(seconds=5),
            event_times={other.id: T0 + timedelta(seconds=2)}, scope="DEVICE_SESSION",
        )
        result = review_action_transition(
            self.core, before, after,
            action_proposition_id=str(self.action.id),
            action_observed_at=T0 + timedelta(seconds=1),
        )
        self.assertEqual(result.status, TransitionReviewStatus.NO_SUPPORTED_EFFECTS)
        self.assertEqual(result.effect_reviews, ())

    def test_different_snapshot_scopes_are_not_compared(self):
        before, after = self.snapshots(event_at=T0 + timedelta(seconds=2), scope="ROOM_A")
        later_other_scope = SituationSnapshot.capture(
            self.core, (self.effect.id,), captured_at=T0 + timedelta(seconds=6),
            scope="ROOM_B",
        )
        result = review_action_transition(
            self.core, before, later_other_scope,
            action_proposition_id=str(self.action.id),
            action_observed_at=T0 + timedelta(seconds=1),
        )
        self.assertEqual(result.status, TransitionReviewStatus.NOT_COMPARABLE)
        self.assertEqual(result.effect_reviews, ())

    def test_review_does_not_mutate_semantic_core(self):
        before, after = self.snapshots(event_at=T0 + timedelta(seconds=2))
        original = self.core.to_dict()
        review_action_transition(
            self.core, before, after,
            action_proposition_id=str(self.action.id),
            action_observed_at=T0 + timedelta(seconds=1),
        )
        self.assertEqual(self.core.to_dict(), original)

    def test_missing_action_is_rejected(self):
        before, after = self.snapshots(event_at=T0 + timedelta(seconds=2))
        with self.assertRaises(KeyError):
            review_action_transition(
                self.core, before, after,
                action_proposition_id="missing",
                action_observed_at=T0 + timedelta(seconds=1),
            )


if __name__ == "__main__":
    unittest.main()
