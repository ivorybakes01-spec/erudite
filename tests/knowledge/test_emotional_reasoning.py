from __future__ import annotations

import unittest

from eru.dev import (
    AffectValence,
    CBitInput,
    DeveloperInterface,
    MotivationKind,
)


class EmotionalReasoningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api = DeveloperInterface()
        self.claim, self.evidence = self.api.assert_cbit(
            CBitInput("ERU", "LIKES", "LEARNING", context="development"),
            source="fixture:stated-preference",
        )
        self.eru = self.claim.subject

    def test_explicit_state_is_contextual_and_has_append_only_history(self) -> None:
        first = self.api.record_emotional_state(
            self.eru,
            "curious",
            AffectValence.POSITIVE,
            0.7,
            source="self-report",
            evidence_ids=(str(self.evidence.id),),
            context="development",
            observed_at="session-1",
        )
        second = self.api.record_emotional_state(
            self.eru,
            "uncertain",
            AffectValence.MIXED,
            0.4,
            source="reflection",
            context="development",
        )

        self.assertEqual(
            self.api.emotional_state_history(self.eru, context="development"),
            (first, second),
        )
        self.assertEqual(self.api.emotional_state_history(self.eru, context="other"), ())

    def test_emotion_interpretation_keeps_candidate_labels_unselected(self) -> None:
        reading = self.api.interpret_emotional_signal(
            self.eru,
            "I kept asking questions",
            ("curious", "anxious"),
            source="review",
            evidence_ids=(str(self.evidence.id),),
            context="development",
        )

        self.assertEqual(reading.candidate_labels, ("curious", "anxious"))
        self.assertEqual(len(self.api.workspace.emotional.interpretations), 1)

    def test_preferences_and_motivations_are_explicit_and_unconsumed(self) -> None:
        preference = self.api.form_preference(
            self.eru,
            "learning",
            "PREFER",
            0.8,
            source="self-report",
            evidence_ids=(str(self.evidence.id),),
            context="development",
        )
        desire = self.api.record_motivation_state(
            self.eru,
            MotivationKind.DESIRE,
            "learn Python",
            ("useful for this project",),
            source="self-report",
            context="development",
        )
        interest = self.api.develop_interest(
            self.eru,
            "semantic systems",
            ("repeated exploration",),
            source="observed activity",
            context="development",
        )

        self.assertIn(preference, self.api.workspace.emotional.preferences)
        self.assertIn(desire, self.api.workspace.emotional.motivations)
        self.assertEqual(interest.kind, MotivationKind.INTEREST)
        self.assertEqual(self.api.goals(), ())

    def test_conflicts_are_reports_and_regulation_is_suggestion_only(self) -> None:
        desire = self.api.record_motivation_state(
            self.eru, MotivationKind.DESIRE, "public speaking", ("share ideas",),
            source="reflection", context="event",
        )
        self.api.record_motivation_state(
            self.eru, MotivationKind.AVERSION, "public speaking", ("fear of errors",),
            source="reflection", context="event",
        )
        state = self.api.record_emotional_state(
            self.eru,
            "nervous",
            AffectValence.NEGATIVE,
            0.6,
            source="self-report",
            context="event",
        )

        conflicts = self.api.motivation_conflicts(context="event")
        suggestion = self.api.suggest_emotional_regulation(
            state.id,
            "pause and review the goal",
            "Separate the goal from the anticipated difficulty.",
            source="caller suggestion",
            context="event",
        )

        self.assertEqual(len(conflicts), 1)
        self.assertIn(desire.id, (conflicts[0].first_record_id, conflicts[0].second_record_id))
        self.assertFalse(suggestion.applied)
        self.assertEqual(self.api.emotional_state_history(self.eru, context="event"), (state,))

    def test_state_and_preference_reject_invalid_values(self) -> None:
        with self.assertRaises(ValueError):
            self.api.record_emotional_state(
                self.eru, "happy", AffectValence.POSITIVE, 1.2, source="test"
            )
        with self.assertRaises(ValueError):
            self.api.form_preference(
                self.eru, "tea", "LIKE", float("nan"), source="test"
            )
        with self.assertRaises(KeyError):
            self.api.suggest_emotional_regulation(
                "unknown", "pause", "reason", source="test"
            )

    def test_snapshot_round_trip_and_old_versions(self) -> None:
        state = self.api.record_emotional_state(
            self.eru, "calm", AffectValence.POSITIVE, 0.5,
            source="self-report", evidence_ids=(str(self.evidence.id),),
            context="development",
        )
        self.api.record_motivation_state(
            self.eru, MotivationKind.ATTACHMENT, "project", ("built over time",),
            source="self-report", context="development",
        )
        suggestion = self.api.suggest_emotional_regulation(
            state.id, "continue", "No issue reported.", source="self-report",
            context="development",
        )
        restored = DeveloperInterface.restore(self.api.snapshot())

        self.assertEqual(restored.workspace.emotional.to_dict(), self.api.workspace.emotional.to_dict())
        self.assertEqual(restored.workspace.emotional.regulation_suggestions, (suggestion,))

        old_snapshot = dict(self.api.snapshot())
        old_snapshot["version"] = 5
        old_workspace = dict(old_snapshot["workspace"])
        old_workspace["version"] = 5
        old_workspace.pop("emotional")
        old_snapshot["workspace"] = old_workspace
        self.assertEqual(
            DeveloperInterface.restore(old_snapshot).workspace.emotional.emotional_states,
            (),
        )

    def test_restore_rejects_dangling_emotional_evidence(self) -> None:
        self.api.form_preference(
            self.eru, "learning", "PREFER", 0.5,
            source="self-report", evidence_ids=(str(self.evidence.id),),
        )
        snapshot = self.api.snapshot()
        workspace = dict(snapshot["workspace"])
        emotional = dict(workspace["emotional"])
        preference = dict(emotional["preferences"][0])
        preference["evidence_ids"] = ["missing-evidence"]
        emotional["preferences"] = [preference]
        workspace["emotional"] = emotional
        snapshot["workspace"] = workspace

        with self.assertRaisesRegex(ValueError, "unknown evidence"):
            DeveloperInterface.restore(snapshot)


if __name__ == "__main__":
    unittest.main()
