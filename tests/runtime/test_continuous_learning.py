from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import tempfile
import unittest
from pathlib import Path

from eru.dev import DeveloperInterface
from eru.knowledge.core.semantic_core import (
    Argument, EvidenceStance, Polarity, Quantification, Scope,
)
from eru.runtime.continuous_learning import ContinuousLearningCoordinator
from eru.runtime.integrated_runtime import EruditeRuntime
from eru.knowledge.situation_model import SituationSnapshot


class ContinuousLearningCoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.interface = DeveloperInterface()
        self.core = self.interface.workspace.reasoner.core
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "continuous-learning.sqlite"
        self.subject = self.core.create_concept(label="copper")
        self.proposition, self.evidence = self._supported(
            self.subject, "CONDUCTIVE", "lab-observation"
        )
        self.learning = ContinuousLearningCoordinator(self.interface, self.path)

    def tearDown(self):
        self.learning.close()
        self.temp.cleanup()

    def _supported(self, subject, predicate, source):
        proposition = self.core.create_proposition(
            predicate,
            (Argument("SUBJECT", subject.id),),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
            context="materials-lab",
        )
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, source, 0.9
        )
        return proposition, evidence

    def test_observation_requires_exact_active_canonical_evidence(self):
        event = self.learning.record_observation(
            "OBS-1", self.proposition.id, (self.evidence.id,),
            source="lab-observation",
        )
        self.assertEqual(event.kind, "OBSERVATION")
        with self.assertRaises(ValueError):
            self.learning.record_observation(
                "OBS-2", self.proposition.id, ("missing-evidence",),
                source="lab-observation",
            )
        self.core.retract_evidence(
            self.evidence.id, actor="reviewer", reason="source withdrawn"
        )
        with self.assertRaises(ValueError):
            self.learning.record_observation(
                "OBS-3", self.proposition.id, (self.evidence.id,),
                source="lab-observation",
            )

    def test_expired_knowledge_is_flagged_but_not_automatically_changed(self):
        observed = datetime(2025, 1, 1, tzinfo=timezone.utc)
        self.learning.record_observation(
            "OBS-STALE", self.proposition.id, (self.evidence.id,),
            source="lab-observation", observed_at=observed,
            valid_for=timedelta(days=1), freshness_reason="Material property needs re-test.",
        )
        stale = self.learning.stale_candidates(
            now=observed + timedelta(days=2)
        )
        self.assertEqual(len(stale), 1)
        self.assertTrue(self.core.is_evidence_active(self.evidence.id))
        self.assertEqual(
            self.core.assessment_for(self.proposition.id).value, "SUPPORTED"
        )

    def test_stale_evidence_replacement_requires_user_and_preserves_history(self):
        observed = datetime(2025, 1, 1, tzinfo=timezone.utc)
        self.learning.record_observation(
            "OBS-STALE", self.proposition.id, (self.evidence.id,),
            source="lab-observation", observed_at=observed,
            valid_for=timedelta(days=1),
        )
        candidate = self.learning.stale_candidates(
            now=observed + timedelta(days=2)
        )[0]
        with self.assertRaises(PermissionError):
            self.learning.adjudicate_stale_evidence(
                candidate, replacement_stance=EvidenceStance.SUPPORTS,
                replacement_source="new-lab-observation",
                replacement_confidence=0.95, reason="retested",
                actor="system",
            )
        replacement = self.learning.adjudicate_stale_evidence(
            candidate, replacement_stance=EvidenceStance.SUPPORTS,
            replacement_source="new-lab-observation",
            replacement_confidence=0.95, reason="retested",
            actor="user", replacement_content="A new direct test supports the property.",
        )
        self.assertFalse(self.core.is_evidence_active(self.evidence.id))
        self.assertTrue(self.core.is_evidence_active(replacement.id))
        lifecycle = self.core.evidence_lifecycle_for(self.evidence.id)
        self.assertEqual(lifecycle[0].replacement_evidence_id, replacement.id)
        self.assertEqual(self.learning.stale_candidates(
            now=observed + timedelta(days=2)
        ), ())

    def test_newer_freshness_review_supersedes_old_expiry_without_erasing_history(self):
        first = datetime(2025, 1, 1, tzinfo=timezone.utc)
        second = datetime(2025, 1, 3, tzinfo=timezone.utc)
        self.learning.record_observation(
            "OBS-OLD", self.proposition.id, (self.evidence.id,),
            source="lab-observation", observed_at=first,
            valid_for=timedelta(days=1),
        )
        self.learning.record_observation(
            "OBS-RENEWED", self.proposition.id, (self.evidence.id,),
            source="lab-observation", observed_at=second,
            valid_for=timedelta(days=10),
        )
        records = self.learning.freshness_records(
            now=first + timedelta(days=2)
        )
        self.assertEqual(len(records), 2)
        self.assertEqual(self.learning.stale_candidates(
            now=first + timedelta(days=2)
        ), ())

    def test_environment_change_review_is_non_mutating_and_provenance_linked(self):
        earlier = SituationSnapshot.capture(
            self.core, (self.proposition.id,),
            captured_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
        )
        challenge = self.core.create_evidence(
            self.proposition.id, EvidenceStance.CHALLENGES,
            "new-lab-observation", 0.95,
        )
        later = SituationSnapshot.capture(
            self.core, (self.proposition.id,),
            captured_at=datetime(2025, 1, 2, tzinfo=timezone.utc),
        )
        packet = self.learning.review_environment_change(
            "ENV-CHANGE-1", earlier, later
        )
        self.assertEqual(len(packet.candidates), 1)
        self.assertEqual(packet.candidates[0].kind.value, "SUPPORT_WITHDRAWN")
        self.assertIn(str(challenge.id), tuple(
            str(item) for item in packet.candidates[0].new_evidence_ids
        ))
        self.assertFalse(packet.canonical_state_changed)
        self.assertEqual(
            self.core.assessment_for(self.proposition.id).value, "CHALLENGED"
        )

    def test_versioned_freshness_policy_applies_and_can_be_disabled(self):
        first = datetime(2025, 1, 1, tzinfo=timezone.utc)
        self.learning.register_freshness_policy(
            "POLICY-MATERIALS-1", "conductive",
            context="materials-lab", valid_for=timedelta(days=1),
            reason="Conductivity measurements require daily confirmation.",
            actor="user",
        )
        self.learning.record_observation(
            "OBS-POLICY-1", self.proposition.id, (self.evidence.id,),
            source="lab-observation", observed_at=first,
        )
        self.assertEqual(len(self.learning.stale_candidates(
            now=first + timedelta(days=2)
        )), 1)
        with self.assertRaises(PermissionError):
            self.learning.register_freshness_policy(
                "POLICY-MATERIALS-BAD", "conductive",
                context="materials-lab", valid_for=timedelta(days=2),
                reason="unauthorized change", actor="system",
            )
        self.learning.register_freshness_policy(
            "POLICY-MATERIALS-2", "CONDUCTIVE",
            context="materials-lab", valid_for=None,
            reason="The domain owner removed the expiry requirement.",
            actor="user",
        )
        self.learning.record_observation(
            "OBS-POLICY-2", self.proposition.id, (self.evidence.id,),
            source="lab-observation",
            observed_at=first + timedelta(days=2),
        )
        records = self.learning.freshness_records(
            now=first + timedelta(days=3)
        )
        self.assertEqual(len(records), 2)
        self.assertIsNone(records[-1].expires_at)
        self.assertEqual(self.learning.stale_candidates(
            now=first + timedelta(days=3)
        ), ())
        self.assertEqual(
            len(self.learning.events(kind="FRESHNESS_POLICY")), 2
        )

    def test_feedback_records_challenge_and_correction_with_provenance(self):
        object_concept = self.core.create_concept(label="electricity")
        actual = self.core.create_triple(
            self.subject.id, "CONDUCTIVE", object_concept.id,
            context="materials-lab",
        )
        self.core.create_evidence(
            actual.id, EvidenceStance.SUPPORTS, "review-source", 0.9
        )
        corrected = self.core.create_triple(
            self.subject.id, "NON_CONDUCTIVE", object_concept.id,
            context="materials-lab",
        )
        before = len(self.core.evidences())
        feedback = self.learning.record_feedback(
            "FEEDBACK-1", actual.id, corrected.id,
            source="review-source", notes="The original conclusion was incorrect.",
        )
        self.assertIsNotNone(feedback.challenging_evidence_id)
        self.assertIsNotNone(feedback.supporting_evidence_id)
        self.assertEqual(len(self.core.evidences()), before + 2)
        self.assertEqual(
            self.core.assessment_for(actual.id).value, "CHALLENGED"
        )
        count = len(self.core.evidences())
        with self.assertRaises(ValueError):
            self.learning.record_feedback(
                "FEEDBACK-1", actual.id, corrected.id,
                source="review-source", notes="retry",
            )
        self.assertEqual(len(self.core.evidences()), count)

    def test_feedback_rejects_unary_propositions_without_mutating_evidence(self):
        before = len(self.core.evidences())
        with self.assertRaisesRegex(ValueError, "SUBJECT/OBJECT triple"):
            self.learning.record_feedback(
                "FEEDBACK-UNARY", self.proposition.id, None,
                source="review-source",
            )
        self.assertEqual(len(self.core.evidences()), before)

    def test_outcome_learning_is_context_scoped_and_durable(self):
        self.learning.record_outcome(
            "DECISION-1", "lab-A", "strategy-X", "0.8", source="experiment",
        )
        self.learning.record_outcome(
            "DECISION-2", "lab-A", "strategy-X", "0.4", source="experiment",
        )
        self.learning.record_outcome(
            "DECISION-3", "lab-B", "strategy-X", "-0.8", source="experiment",
        )
        summary = self.learning.outcome_summary(context="lab-A")
        self.assertEqual(summary, (("strategy-X", 2, summary[0][2]),))
        self.assertEqual(summary[0][2], Decimal('0.6'))
        self.assertIsNone(self.learning.recommend_action(context="lab-A"))
        for index in range(3):
            self.learning.record_outcome(
                f"DECISION-Y-{index}", "lab-A", "strategy-Y", "0.9",
                source="experiment",
            )
        recommendation = self.learning.recommend_action(context="lab-A")
        self.assertEqual(recommendation.action, "strategy-Y")
        self.assertEqual(recommendation.observations, 3)
        self.assertEqual(recommendation.disposition, "RECOMMENDATION_ONLY")
        self.learning.close()
        reopened = ContinuousLearningCoordinator(self.interface, self.path)
        try:
            self.assertEqual(reopened.outcome_summary(context="lab-A")[0][1], 2)
            self.assertEqual(
                len(reopened.events(kind="OUTCOME")), 6
            )
        finally:
            reopened.close()

    def test_review_composes_learning_and_freshness_without_promoting_hypotheses(self):
        report = self.learning.review()
        self.assertEqual(report.stale_candidates, ())
        self.assertIn(
            "LEARNING_REVIEW_DOES_NOT_CONFIRM_OR_REJECT_HYPOTHESES",
            report.warnings,
        )

    def test_integrated_runtime_exposes_and_closes_continuous_learning(self):
        runtime = EruditeRuntime(
            self.interface, self.path, session_id="continuous-test"
        )
        try:
            self.assertIsInstance(
                runtime.continuous_learning, ContinuousLearningCoordinator
            )
        finally:
            runtime.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
