from __future__ import annotations

import unittest

from eru.dev import (
    CBitInput,
    ConversationOption,
    DeveloperInterface,
)
from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.semantic_core import PropositionAssessment


class SocialReasoningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api = DeveloperInterface()
        self.fact, self.evidence = self.api.assert_cbit(
            CBitInput("MIRA", "SHARES", "UMBRELLA", context="rainy-day"),
            source="fixture:observed-sharing",
        )
        self.mira = self.fact.subject
        self.kai = self.api.workspace.reasoner.entity("KAI").id

    def test_intent_candidates_remain_ambiguous_and_provenance_linked(self) -> None:
        reading = self.api.recognize_intent_candidates(
            self.mira,
            "Could you open the window?",
            ("request fresh air", "ask about the window"),
            evidence_ids=(str(self.evidence.id),),
            context="room",
        )

        self.assertEqual(len(reading.candidate_intents), 2)
        self.assertEqual(reading.evidence_ids, (str(self.evidence.id),))
        self.assertEqual(self.api.workspace.social.intents, (reading,))

    def test_perspective_is_attributed_and_not_treated_as_content_truth(self) -> None:
        attributed = self.api.record_perspective(
            self.kai, self.fact.id, source="kai:conversation", context="rainy-day"
        )

        self.assertEqual(self.api.perspective(self.kai, context="rainy-day"), (attributed,))
        self.assertEqual(self.api.perspective(self.kai, context="other"), ())
        self.assertEqual(
            self.api.inspect(self.fact.id).assessment, PropositionAssessment.SUPPORTED
        )

    def test_social_inference_requires_supported_same_context_premises(self) -> None:
        candidate = self.api.propose_social_inference(
            self.mira,
            "Mira may be considerate",
            (self.fact.id,),
            context="rainy-day",
        )
        hypothesis = self.api.workspace.hypotheses.get(candidate.hypothesis_id)

        self.assertEqual(hypothesis.status, HypothesisStatus.CANDIDATE)
        self.assertEqual(candidate.premise_ids, (str(self.fact.id),))
        self.assertEqual(
            self.api.inspect(self.fact.id).assessment, PropositionAssessment.SUPPORTED
        )
        with self.assertRaises(ValueError):
            self.api.propose_social_inference(
                self.mira, "unfounded", (self.fact.id,), context="different"
            )

    def test_relationship_observations_are_directional_and_context_scoped(self) -> None:
        relationship = self.api.record_relationship(
            self.mira,
            "TRUSTS",
            self.kai,
            source="interview",
            evidence_ids=(str(self.evidence.id),),
            context="work",
        )

        self.assertEqual(self.api.relationships(self.kai, context="work"), (relationship,))
        self.assertEqual(self.api.relationships(self.kai, context="home"), ())

    def test_conversation_guidance_ranks_supplied_options_without_sending(self) -> None:
        report = self.api.guide_conversation(
            self.kai,
            "clarify a request",
            (
                ConversationOption("ask a clarifying question", 5, "uncertain intent"),
                ConversationOption("answer directly", 1, "when intent is clear"),
            ),
            context="chat",
            no_response_allowed=True,
        )

        self.assertEqual(report.options[0].strategy, "ask a clarifying question")
        self.assertTrue(report.no_response_allowed)

    def test_emotion_candidates_are_explicit_and_unselected(self) -> None:
        reading = self.api.interpret_emotion_candidates(
            self.kai,
            "voice sounded quieter",
            (("tired", 0.6), ("sad", 0.3)),
            source="caller observation",
            context="chat",
        )

        self.assertEqual(reading.candidate_emotions[0], ("tired", 0.6))
        self.assertEqual(len(reading.candidate_emotions), 2)

    def test_social_memory_keeps_participants_and_source(self) -> None:
        memory = self.api.remember_interaction(
            (self.mira, self.kai),
            "They shared an umbrella.",
            source="conversation:day-1",
            evidence_ids=(str(self.evidence.id),),
            context="rainy-day",
        )

        self.assertEqual(memory.participants, (str(self.mira), str(self.kai)))
        self.assertEqual(memory.evidence_ids, (str(self.evidence.id),))

    def test_negotiation_reports_overlap_without_commitment(self) -> None:
        report = self.api.negotiate(
            self.mira,
            self.kai,
            (("meeting_time", "10:00"), ("location", "library")),
            (("meeting_time", "10:00"), ("location", "cafe")),
        )

        self.assertEqual(report.shared_terms, (("meeting_time", "10:00"),))
        self.assertEqual(report.disagreements, ("location",))
        self.assertEqual(report.candidate_offer, report.shared_terms)
        self.assertFalse(report.committed)

    def test_reputation_report_is_rater_and_context_attributed(self) -> None:
        rating = self.api.record_reputation_rating(
            self.mira,
            self.kai,
            "reliability",
            0.8,
            source="team review",
            evidence_ids=(str(self.evidence.id),),
            context="project-x",
        )

        summary = self.api.reputation_summary(
            self.mira, "reliability", context="project-x"
        )
        self.assertEqual(summary.ratings, (rating,))
        self.assertEqual(summary.mean, 0.8)
        self.assertIsNone(self.api.reputation_summary(
            self.mira, "reliability", context="project-y"
        ).mean)

    def test_social_records_round_trip_and_old_snapshots_restore_empty_ledger(self) -> None:
        self.api.recognize_intent_candidates(
            self.mira, "Are you free?", ("invite", "availability question")
        )
        self.api.record_perspective(
            self.kai, self.fact.id, source="reported", context="rainy-day"
        )
        self.api.propose_social_inference(
            self.mira, "may be considerate", (self.fact.id,), context="rainy-day"
        )
        self.api.record_relationship(
            self.mira, "FRIEND_OF", self.kai, source="user", evidence_ids=()
        )
        self.api.interpret_emotion_candidates(
            self.kai, "smiled", (("happy", 0.7),), source="observation"
        )
        self.api.remember_interaction(
            (self.mira, self.kai), "Talked", source="user"
        )
        self.api.record_reputation_rating(
            self.mira, self.kai, "helpfulness", 0.9, source="review",
            evidence_ids=(), context="team",
        )
        snapshot = self.api.snapshot()
        restored = DeveloperInterface.restore(snapshot)

        self.assertEqual(restored.workspace.social.to_dict(), self.api.workspace.social.to_dict())
        self.assertEqual(
            restored.reputation_summary(self.mira, "helpfulness", context="team").mean,
            0.9,
        )

        old_snapshot = dict(snapshot)
        old_snapshot["version"] = 3
        old_workspace = dict(snapshot["workspace"])
        old_workspace["version"] = 3
        old_workspace.pop("social")
        old_snapshot["workspace"] = old_workspace
        self.assertEqual(
            DeveloperInterface.restore(old_snapshot).workspace.social.intents, ()
        )

    def test_social_inputs_reject_unknown_ids_and_invalid_scores(self) -> None:
        with self.assertRaises(KeyError):
            self.api.recognize_intent_candidates(
                "missing", "hello", ("greeting",)
            )
        with self.assertRaises(ValueError):
            self.api.interpret_emotion_candidates(
                self.kai, "signal", (("happy", 1.1),), source="test"
            )
        with self.assertRaises(ValueError):
            self.api.negotiate(
                self.mira, self.kai,
                (("time", "morning"), ("time", "evening")), (),
            )

    def test_restore_rejects_dangling_social_evidence_reference(self) -> None:
        self.api.record_relationship(
            self.mira,
            "TRUSTS",
            self.kai,
            source="fixture",
            evidence_ids=(str(self.evidence.id),),
        )
        snapshot = self.api.snapshot()
        social = dict(snapshot["workspace"]["social"])
        relationship = dict(social["relationships"][0])
        relationship["evidence_ids"] = ["missing-evidence"]
        social["relationships"] = [relationship]
        workspace = dict(snapshot["workspace"])
        workspace["social"] = social
        snapshot["workspace"] = workspace

        with self.assertRaisesRegex(ValueError, "unknown evidence"):
            DeveloperInterface.restore(snapshot)


if __name__ == "__main__":
    unittest.main()
