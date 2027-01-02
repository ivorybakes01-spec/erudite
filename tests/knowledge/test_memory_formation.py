from __future__ import annotations

import unittest

from eru.knowledge.stores.memory_core import (
    EpistemicStatus, MemoryDraft, MemoryKind, MemoryOrigin,
)
from eru.knowledge.stores.memory_formation import (
    MemoryFormationPolicy, RetentionRecommendation,
)


class MemoryFormationPolicyTests(unittest.TestCase):
    def draft(self, *, importance=0.5, origin=MemoryOrigin.TOLD):
        return MemoryDraft(
            MemoryKind.EXPERIENCE, "A recorded experience.",
            origin, "test source", EpistemicStatus.REPORTED, importance,
            ("experience",),
        )

    def test_default_experience_stays_in_working_memory(self):
        result = MemoryFormationPolicy().assess(self.draft())
        self.assertEqual(result.recommendation, RetentionRecommendation.WORKING_ONLY)
        self.assertTrue(any("No memory is written" in reason for reason in result.reasons))

    def test_explicit_keep_makes_persistent_candidate(self):
        result = MemoryFormationPolicy().assess(self.draft(), explicitly_keep=True)
        self.assertEqual(result.recommendation, RetentionRecommendation.PERSISTENT_CANDIDATE)

    def test_rehearsal_and_future_relevance_make_persistent_candidate(self):
        result = MemoryFormationPolicy().assess(
            self.draft(importance=0.7), rehearsals=3, future_relevance=0.8,
            uniqueness=0.8, source_quality=0.9
        )
        self.assertEqual(result.recommendation, RetentionRecommendation.PERSISTENT_CANDIDATE)

    def test_high_consequence_and_importance_make_candidate(self):
        result = MemoryFormationPolicy().assess(
            self.draft(importance=0.8), consequence=0.9, source_quality=0.9,
            uniqueness=0.9
        )
        self.assertEqual(result.recommendation, RetentionRecommendation.PERSISTENT_CANDIDATE)

    def test_rehearsal_can_request_review_without_auto_promotion(self):
        result = MemoryFormationPolicy().assess(self.draft(), rehearsals=2)
        self.assertEqual(result.recommendation, RetentionRecommendation.REVIEW_REQUIRED)

    def test_user_confirmed_important_experience_requests_review(self):
        result = MemoryFormationPolicy().assess(
            self.draft(importance=0.7, origin=MemoryOrigin.USER_CONFIRMED)
        )
        self.assertEqual(result.recommendation, RetentionRecommendation.REVIEW_REQUIRED)

    def test_assessment_does_not_change_epistemic_status(self):
        draft = self.draft()
        MemoryFormationPolicy().assess(draft, explicitly_keep=True)
        self.assertEqual(draft.epistemic_status, EpistemicStatus.REPORTED)

    def test_invalid_rehearsals_rejected(self):
        with self.assertRaises(ValueError):
            MemoryFormationPolicy().assess(self.draft(), rehearsals=-1)

    def test_invalid_signal_rejected(self):
        with self.assertRaises(ValueError):
            MemoryFormationPolicy().assess(self.draft(), consequence=1.1)

    def test_policy_thresholds_are_validated(self):
        with self.assertRaises(ValueError):
            MemoryFormationPolicy(review_rehearsals=4, persistent_rehearsals=3)

    def test_repetition_without_uniqueness_or_future_value_is_not_persistent(self):
        result = MemoryFormationPolicy().assess(
            self.draft(importance=0.8), rehearsals=20,
            future_relevance=0.9, uniqueness=0.1, source_quality=0.9,
        )
        self.assertNotEqual(result.recommendation, RetentionRecommendation.PERSISTENT_CANDIDATE)

    def test_low_importance_blocks_persistent_candidate(self):
        result = MemoryFormationPolicy().assess(
            self.draft(importance=0.2), rehearsals=10,
            future_relevance=0.95, uniqueness=0.9, source_quality=0.9,
        )
        self.assertNotEqual(result.recommendation, RetentionRecommendation.PERSISTENT_CANDIDATE)

    def test_low_source_quality_blocks_persistent_candidate(self):
        result = MemoryFormationPolicy().assess(
            self.draft(importance=0.9), rehearsals=10,
            future_relevance=0.95, uniqueness=0.9, source_quality=0.2,
        )
        self.assertNotEqual(result.recommendation, RetentionRecommendation.PERSISTENT_CANDIDATE)

    def test_explicit_keep_overrides_automated_signal_thresholds(self):
        result = MemoryFormationPolicy().assess(
            self.draft(), explicitly_keep=True, uniqueness=0.0, source_quality=0.0,
        )
        self.assertEqual(result.recommendation, RetentionRecommendation.PERSISTENT_CANDIDATE)

    def test_source_quality_and_uniqueness_are_validated(self):
        with self.assertRaises(ValueError):
            MemoryFormationPolicy().assess(self.draft(), uniqueness=1.1)
        with self.assertRaises(ValueError):
            MemoryFormationPolicy().assess(self.draft(), source_quality=-0.1)
        with self.assertRaises(TypeError):
            MemoryFormationPolicy().assess(self.draft(), source_quality=True)
        with self.assertRaises(TypeError):
            MemoryFormationPolicy().assess(self.draft(), explicitly_keep="yes")


if __name__ == "__main__":
    unittest.main()
