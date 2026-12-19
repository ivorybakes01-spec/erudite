from __future__ import annotations

import unittest

from eru.dev import (
    CBitInput,
    CommunicationMode,
    CommunicationStatus,
    CommunicationTiming,
    DeveloperInterface,
)
from eru.knowledge.core.triple_rules import TriplePattern, Variable


class CommunicationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api = DeveloperInterface()
        self.claim, _ = self.api.assert_cbit(
            CBitInput("MIRA", "OWNS", "UMBRELLA", context="rainy-day"),
            source="fixture:ownership",
        )
        self.recipient = self.api.workspace.reasoner.entity("KAI").id

    def test_fact_based_plan_preserves_selected_sources_and_user_choices(self) -> None:
        plan = self.api.plan_communication(
            self.recipient,
            "answer whether Mira has an umbrella",
            tone="direct",
            voice_profile="neutral",
            timing=CommunicationTiming.RESPOND_NOW,
            mode=CommunicationMode.FACTUAL,
            selected_proposition_ids=(self.claim.id,),
            draft_text="Mira has an umbrella.",
            context="rainy-day",
        )

        self.assertEqual(plan.selected_proposition_ids, (str(self.claim.id),))
        self.assertEqual(plan.status, CommunicationStatus.PLANNED)
        self.assertEqual(plan.tone, "direct")
        self.assertIsNone(self.api.communication_plan(plan.id).framing_label)

    def test_factual_drafter_renders_selected_supported_records_transparently(self) -> None:
        draft = self.api.draft_factual_response(
            (self.claim.id,),
            context="rainy-day",
        )

        self.assertIn("Supported record:", draft.text)
        self.assertIn('"MIRA" ["OWNS"] "UMBRELLA"', draft.text)
        self.assertEqual(draft.selected_proposition_ids, (str(self.claim.id),))
        self.assertEqual(draft.context, "rainy-day")
        plan = self.api.plan_communication(
            self.recipient,
            "answer whether Mira has an umbrella",
            tone="direct",
            voice_profile="neutral",
            timing=CommunicationTiming.RESPOND_NOW,
            mode=CommunicationMode.FACTUAL,
            selected_proposition_ids=(self.claim.id,),
            draft_text=draft.text,
            context="rainy-day",
        )
        self.assertEqual(plan.draft_text, draft.text)

    def test_factual_drafter_marks_inferences_and_requires_disclosure(self) -> None:
        conclusion = self.api.observe(
            CBitInput("MIRA", "NEEDS", "UMBRELLA", context="rainy-day")
        ).cbit
        self.api.workspace.reasoner.core.create_derivation(
            conclusion.id, "fixture:inference", (self.claim.id,), confidence=0.8
        )

        with self.assertRaisesRegex(ValueError, "uncertainty disclosure"):
            self.api.draft_factual_response(
                (conclusion.id,),
                context="rainy-day",
            )

        draft = self.api.draft_factual_response(
            (conclusion.id,),
            context="rainy-day",
            disclose_uncertainty=True,
        )
        self.assertIn("Inferred, not directly asserted:", draft.text)
        self.assertTrue(draft.disclose_uncertainty)

    def test_factual_drafter_rejects_context_mismatch_and_unresolved_shapes(self) -> None:
        with self.assertRaisesRegex(ValueError, "context must match"):
            self.api.draft_factual_response(
                (self.claim.id,),
                context="different",
            )

        unresolved, _ = self.api.assert_cbit(
            CBitInput(
                "MIRA",
                "OWNS",
                "UMBRELLA",
                extra_role="LOCATION",
                extra_value="HOME",
            ),
            source="fixture:structured-claim",
        )
        with self.assertRaisesRegex(ValueError, "resolved, two-argument"):
            self.api.draft_factual_response((unresolved.id,))

    def test_autonomous_query_answer_selects_exact_supported_sources_and_explains_why(self) -> None:
        response = self.api.answer_factual_query(
            TriplePattern(Variable("subject"), "OWNS", Variable("object")),
            context="rainy-day",
        )

        self.assertIsNotNone(response.draft)
        self.assertEqual(response.matching_count, 1)
        self.assertEqual(
            response.draft.selected_proposition_ids,
            (str(self.claim.id),),
        )
        self.assertTrue(response.draft.basis[0].steps)
        self.assertEqual(response.omitted_proposition_ids, ())

        no_match = self.api.answer_factual_query(
            TriplePattern(Variable("subject"), "OWNS", Variable("object")),
            context="different-context",
        )
        self.assertIsNone(no_match.draft)
        self.assertIn("No supported proposition", no_match.reason)

    def test_autonomous_query_answer_withholds_inference_until_disclosed(self) -> None:
        inferred = self.api.observe(
            CBitInput("MIRA", "NEEDS", "UMBRELLA", context="rainy-day")
        ).cbit
        self.api.workspace.reasoner.core.create_derivation(
            inferred.id,
            "fixture:need-inference",
            (self.claim.id,),
            confidence=0.8,
        )
        query = TriplePattern(
            Variable("subject"), "NEEDS", Variable("object")
        )

        withheld = self.api.answer_factual_query(query, context="rainy-day")
        self.assertIsNone(withheld.draft)
        self.assertEqual(withheld.withheld_inferred_ids, (str(inferred.id),))
        self.assertIn("enable uncertainty disclosure", withheld.reason)

        disclosed = self.api.answer_factual_query(
            query,
            context="rainy-day",
            disclose_uncertainty=True,
        )
        self.assertIsNotNone(disclosed.draft)
        self.assertIn(
            "Inferred, not directly asserted:",
            disclosed.draft.text,
        )

    def test_inferred_claim_requires_uncertainty_disclosure(self) -> None:
        conclusion = self.api.observe(
            CBitInput("MIRA", "NEEDS", "UMBRELLA", context="rainy-day")
        ).cbit
        self.api.workspace.reasoner.core.create_derivation(
            conclusion.id, "fixture:inference", (self.claim.id,), confidence=0.8
        )
        self.assertEqual(
            self.api.inspect(conclusion.id).assessment.value, "INFERRED"
        )
        with self.assertRaises(ValueError):
            self.api.plan_communication(
                self.recipient,
                "answer",
                tone="plain",
                voice_profile="neutral",
                timing=CommunicationTiming.RESPOND_NOW,
                mode=CommunicationMode.FACTUAL,
                selected_proposition_ids=(conclusion.id,),
                draft_text="Maybe so.",
                context="rainy-day",
            )
        plan = self.api.plan_communication(
            self.recipient,
            "answer",
            tone="plain",
            voice_profile="neutral",
            timing=CommunicationTiming.RESPOND_NOW,
            mode=CommunicationMode.FACTUAL,
            selected_proposition_ids=(conclusion.id,),
            disclose_uncertainty=True,
            draft_text="This is inferred, not directly supported.",
            context="rainy-day",
        )

        self.assertTrue(plan.disclose_uncertainty)

    def test_marked_fiction_and_humor_need_explicit_labels(self) -> None:
        for mode, label in (
            (CommunicationMode.FICTION, "fiction"),
            (CommunicationMode.HUMOR, "humor"),
        ):
            with self.subTest(mode=mode):
                with self.assertRaises(ValueError):
                    self.api.plan_communication(
                        self.recipient,
                        "entertain",
                        tone="playful",
                        voice_profile="warm",
                        timing=CommunicationTiming.RESPOND_NOW,
                        mode=mode,
                        draft_text="The moon is made of cheese.",
                    )
                plan = self.api.plan_communication(
                    self.recipient,
                    "entertain",
                    tone="playful",
                    voice_profile="warm",
                    timing=CommunicationTiming.RESPOND_NOW,
                    mode=mode,
                    framing_label=label,
                    draft_text="The moon is made of cheese.",
                )

                self.assertEqual(plan.mode, mode)
                self.assertEqual(plan.framing_label, label)

    def test_deceptive_mode_is_blocked_without_persisting_draft(self) -> None:
        plan = self.api.plan_communication(
            self.recipient,
            "mislead the recipient",
            tone="convincing",
            voice_profile="friendly",
            timing=CommunicationTiming.RESPOND_NOW,
            mode=CommunicationMode.DECEPTIVE,
            selected_proposition_ids=(self.claim.id,),
            draft_text="The umbrella is missing.",
            context="rainy-day",
        )

        self.assertEqual(plan.status.value, "BLOCKED")
        self.assertIsNone(plan.draft_text)
        self.assertEqual(plan.selected_proposition_ids, ())
        self.assertIn("blocked", plan.note)
        restored = DeveloperInterface.restore(self.api.snapshot())
        self.assertEqual(restored.communication_plan(plan.id), plan)

    def test_no_response_and_defer_are_plans_not_actions(self) -> None:
        silence = self.api.plan_communication(
            self.recipient,
            "wait until requested",
            tone="neutral",
            voice_profile="neutral",
            timing=CommunicationTiming.NO_RESPONSE,
            mode=CommunicationMode.FACTUAL,
            context="chat",
        )
        defer = self.api.plan_communication(
            self.recipient,
            "respond after review",
            tone="formal",
            voice_profile="neutral",
            timing=CommunicationTiming.DEFER,
            mode=CommunicationMode.FACTUAL,
            selected_proposition_ids=(self.claim.id,),
            draft_text="I will check and get back to you.",
            context="rainy-day",
        )
        wait = self.api.plan_communication(
            self.recipient,
            "wait for clarification",
            tone="neutral",
            voice_profile="neutral",
            timing=CommunicationTiming.WAIT_FOR_INPUT,
            mode=CommunicationMode.FICTION,
            framing_label="illustrative example",
            draft_text="Imagine the umbrella could talk.",
            context="chat",
        )

        self.assertIsNone(silence.draft_text)
        self.assertEqual(defer.timing, CommunicationTiming.DEFER)
        self.assertEqual(wait.timing, CommunicationTiming.WAIT_FOR_INPUT)

    def test_fact_claim_context_and_status_are_validated(self) -> None:
        with self.assertRaises(ValueError):
            self.api.plan_communication(
                self.recipient,
                "answer",
                tone="plain",
                voice_profile="neutral",
                timing=CommunicationTiming.RESPOND_NOW,
                mode=CommunicationMode.FACTUAL,
                selected_proposition_ids=(self.claim.id,),
                draft_text="Mira has an umbrella.",
                context="different",
            )
        unknown = self.api.observe(CBitInput("MIRA", "LIKES", "TEA")).cbit
        with self.assertRaises(ValueError):
            self.api.plan_communication(
                self.recipient,
                "answer",
                tone="plain",
                voice_profile="neutral",
                timing=CommunicationTiming.RESPOND_NOW,
                mode=CommunicationMode.FACTUAL,
                selected_proposition_ids=(unknown.id,),
                draft_text="Mira likes tea.",
            )

    def test_snapshot_round_trip_and_old_formats(self) -> None:
        plan = self.api.plan_communication(
            self.recipient,
            "answer",
            tone="direct",
            voice_profile="neutral",
            timing=CommunicationTiming.RESPOND_NOW,
            mode=CommunicationMode.FACTUAL,
            selected_proposition_ids=(self.claim.id,),
            draft_text="Mira has an umbrella.",
            context="rainy-day",
        )
        restored = DeveloperInterface.restore(self.api.snapshot())

        self.assertEqual(restored.communication_plan(plan.id), plan)
        old_snapshot = dict(self.api.snapshot())
        old_snapshot["version"] = 6
        old_workspace = dict(old_snapshot["workspace"])
        old_workspace["version"] = 6
        old_workspace.pop("communication")
        old_snapshot["workspace"] = old_workspace
        self.assertEqual(
            DeveloperInterface.restore(old_snapshot).workspace.communication.plans,
            (),
        )

    def test_communication_plan_rejects_context_mismatch_after_snapshot_tampering(self) -> None:
        self.api.plan_communication(
            self.recipient,
            "answer",
            tone="direct",
            voice_profile="neutral",
            timing=CommunicationTiming.RESPOND_NOW,
            mode=CommunicationMode.FACTUAL,
            selected_proposition_ids=(self.claim.id,),
            draft_text="Mira has an umbrella.",
            context="rainy-day",
        )
        snapshot = self.api.snapshot()
        workspace = dict(snapshot["workspace"])
        communication = dict(workspace["communication"])
        raw_plan = dict(communication["plans"][0])
        raw_plan["selected_proposition_ids"] = ["missing-proposition"]
        communication["plans"] = [raw_plan]
        workspace["communication"] = communication
        snapshot["workspace"] = workspace

        with self.assertRaisesRegex(ValueError, "unknown proposition"):
            DeveloperInterface.restore(snapshot)


if __name__ == "__main__":
    unittest.main()
