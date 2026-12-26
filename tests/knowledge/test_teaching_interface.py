"""Tests for generic, provenance-preserving teacher guidance."""
from __future__ import annotations

import unittest

from eru.knowledge.core.teaching_interface import (
    GuidanceKind,
    GuidanceReviewStatus,
    TeachingInterface,
)


class TeachingInterfaceTests(unittest.TestCase):
    def test_records_guidance_kind_source_scope_and_visible_context(self):
        teaching = TeachingInterface()
        item = teaching.submit(
            "minesweeper",
            GuidanceKind.REDIRECT,
            "Inspect the diagonal clue relationships.",
            source="human_teacher",
            teacher_id="teacher-1",
            scope="diagonal-neighborhoods",
            context={"board_region": "upper-left", "mode": "learn"},
        )

        self.assertEqual(item.kind, GuidanceKind.REDIRECT)
        self.assertEqual(item.source, "human_teacher")
        self.assertEqual(item.teacher_id, "teacher-1")
        self.assertEqual(dict(item.context)["mode"], "learn")
        self.assertIsNone(teaching.latest_review(item.id))

    def test_guidance_kinds_are_generic_and_not_domain_specific(self):
        teaching = TeachingInterface()
        items = [
            teaching.submit("chess", GuidanceKind.QUESTION, "Compare the two candidate lines."),
            teaching.submit("lab-x", GuidanceKind.TEACH, "Consider whether the switch changes the result."),
            teaching.submit("lab-y", GuidanceKind.CORRECT, "The earlier explanation ignored a visible condition."),
        ]
        self.assertEqual(
            [item.kind for item in items],
            [GuidanceKind.QUESTION, GuidanceKind.TEACH, GuidanceKind.CORRECT],
        )
        self.assertEqual(
            {item.environment_id for item in teaching.all_guidance()},
            {"chess", "lab-x", "lab-y"},
        )

    def test_review_is_separate_from_guidance_and_can_be_revised_append_only(self):
        teaching = TeachingInterface()
        item = teaching.submit("lab", "TEACH", "A rough surface may affect the outcome.")
        first = teaching.record_review(
            item.id,
            GuidanceReviewStatus.INVESTIGATING,
            "Eru will compare observations with and without the surface condition.",
        )
        second = teaching.record_review(
            item.id,
            GuidanceReviewStatus.SUPPORTED_AS_HYPOTHESIS,
            "Repeated observations support a provisional pattern, not a confirmed rule.",
            evidence_ids=("observation-1", "observation-2"),
            hypothesis_ids=("hypothesis-1",),
        )

        self.assertEqual(len(teaching.reviews(item.id)), 2)
        self.assertEqual(teaching.reviews(item.id), (first, second))
        self.assertEqual(teaching.latest_review(item.id), second)
        self.assertEqual(item.content, "A rough surface may affect the outcome.")
        self.assertNotEqual(second.status, GuidanceReviewStatus.UNREVIEWED)

    def test_reviews_cannot_use_truth_or_confirmation_as_a_status(self):
        teaching = TeachingInterface()
        item = teaching.submit("lab", "TEACH", "Candidate explanation.")
        with self.assertRaisesRegex(ValueError, "unsupported guidance review status"):
            teaching.record_review(item.id, "CONFIRMED_TRUE", "Teacher says it is true.")

    def test_unknown_guidance_cannot_be_reviewed(self):
        teaching = TeachingInterface()
        with self.assertRaises(KeyError):
            teaching.record_review("missing", "INVESTIGATING", "No matching guidance.")

    def test_snapshot_round_trip_preserves_provenance_and_review_history(self):
        teaching = TeachingInterface()
        item = teaching.submit(
            "minesweeper", "QUESTION", "Does the north clue constrain this reveal?",
            source="automated_teacher", teacher_id="coach-v1",
            context={"N": "CLUE_1"},
        )
        teaching.record_review(
            item.id, "NEEDS_MORE_EVIDENCE", "Only one matching trial exists.",
            evidence_ids=("observation-1",),
        )

        restored = TeachingInterface.from_dict(teaching.to_dict())
        self.assertEqual(restored.guidance(item.id), item)
        self.assertEqual(restored.reviews(item.id), teaching.reviews(item.id))
        self.assertEqual(restored.latest_review(item.id).status,
                         GuidanceReviewStatus.NEEDS_MORE_EVIDENCE)

    def test_rejects_empty_content_and_invalid_references(self):
        teaching = TeachingInterface()
        with self.assertRaisesRegex(ValueError, "guidance content"):
            teaching.submit("lab", "REDIRECT", " ")
        item = teaching.submit("lab", "REDIRECT", "Inspect this observation.")
        with self.assertRaisesRegex(ValueError, "references must not be empty"):
            teaching.record_review(
                item.id, "INVESTIGATING", "Inspecting.", evidence_ids=("",)
            )


if __name__ == "__main__":
    unittest.main()
