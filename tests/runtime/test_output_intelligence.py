"""Tests for output-intent recognition, scope, and creative/factual boundaries."""
import unittest

from eru.runtime.output_intelligence import (
    CompositionBackendUnavailable,
    CompositionDraft,
    ContentMode,
    DraftSegment,
    OutputComposer,
    OutputFormat,
    OutputIntent,
    OutputPlanner,
    OutputRequest,
    OutputScope,
    SegmentOrigin,
)


class OutputIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.planner = OutputPlanner()

    def test_yes_no_question_defaults_to_minimum_scope(self):
        plan = self.planner.plan(OutputRequest("Is water wet?", "QUESTION"))
        self.assertEqual(plan.intent, OutputIntent.DIRECT_ANSWER)
        self.assertEqual(plan.scope, OutputScope.MINIMUM)
        self.assertEqual(plan.content_mode, ContentMode.FACTUAL)

    def test_explanation_is_not_comprehensive_by_default(self):
        plan = self.planner.plan(OutputRequest("Explain photosynthesis.", "QUESTION"))
        self.assertEqual(plan.intent, OutputIntent.EXPLANATION)
        self.assertEqual(plan.scope, OutputScope.STANDARD)

    def test_tell_me_about_selects_overview(self):
        plan = self.planner.plan(OutputRequest("Tell me about Isaac Newton.", "QUESTION"))
        self.assertEqual(plan.intent, OutputIntent.OVERVIEW)
        self.assertEqual(plan.scope, OutputScope.STANDARD)

    def test_explicit_detail_selects_detailed_scope(self):
        plan = self.planner.plan(OutputRequest("Explain gravity in detail.", "QUESTION"))
        self.assertEqual(plan.intent, OutputIntent.DETAILED_EXPLANATION)
        self.assertEqual(plan.scope, OutputScope.DETAILED)

    def test_comprehensive_request_selects_comprehensive_scope(self):
        plan = self.planner.plan(OutputRequest("Give me every detail about the Roman Empire.", "REQUEST"))
        self.assertEqual(plan.intent, OutputIntent.COMPREHENSIVE)
        self.assertEqual(plan.scope, OutputScope.COMPREHENSIVE)

    def test_short_answer_overrides_standard_scope(self):
        plan = self.planner.plan(OutputRequest("Explain briefly how rain forms.", "QUESTION"))
        self.assertEqual(plan.scope, OutputScope.MINIMUM)

    def test_story_request_is_creative(self):
        plan = self.planner.plan(OutputRequest("Write a story about a city on Mars.", "REQUEST"))
        self.assertEqual(plan.intent, OutputIntent.CREATIVE_WRITING)
        self.assertEqual(plan.content_mode, ContentMode.CREATIVE)
        self.assertEqual(plan.format, OutputFormat.STORY)
        self.assertTrue(plan.generation_backend_required)

    def test_tell_me_a_story_is_also_creative(self):
        plan = self.planner.plan(OutputRequest("Tell me a story about a tiny planet.", "REQUEST"))
        self.assertEqual(plan.intent, OutputIntent.CREATIVE_WRITING)
        self.assertEqual(plan.format, OutputFormat.STORY)

    def test_song_request_selects_song_format(self):
        plan = self.planner.plan(OutputRequest("Make up a song about a dragon.", "REQUEST"))
        self.assertEqual(plan.intent, OutputIntent.CREATIVE_WRITING)
        self.assertEqual(plan.format, OutputFormat.SONG)

    def test_generic_write_request_is_not_misclassified_as_a_question(self):
        plan = self.planner.plan(OutputRequest("Write something for me.", "REQUEST"))
        self.assertEqual(plan.intent, OutputIntent.PRACTICAL_WRITING)
        self.assertTrue(plan.composition_required)

    def test_output_plan_cannot_enable_knowledge_mutation(self):
        from eru.runtime.output_intelligence import OutputPlan
        with self.assertRaises(ValueError):
            OutputPlan(
                OutputIntent.CREATIVE_WRITING,
                ContentMode.CREATIVE,
                OutputScope.STANDARD,
                OutputFormat.STORY,
                ("explicit creative request",),
                ("keep invention separate",),
                True,
                True,
                factual_knowledge_mutation_allowed=True,
            )

    def test_poem_request_selects_poem_format(self):
        plan = self.planner.plan(OutputRequest("Write a poem about autumn.", "REQUEST"))
        self.assertEqual(plan.format, OutputFormat.POEM)

    def test_practical_writing_is_not_creative_fiction(self):
        plan = self.planner.plan(OutputRequest("Draft an email to my teacher.", "REQUEST"))
        self.assertEqual(plan.intent, OutputIntent.PRACTICAL_WRITING)
        self.assertEqual(plan.content_mode, ContentMode.FACTUAL)
        self.assertEqual(plan.format, OutputFormat.LETTER)

    def test_structured_table_request(self):
        plan = self.planner.plan(OutputRequest("Compare these in a table.", "REQUEST"))
        self.assertEqual(plan.intent, OutputIntent.STRUCTURED_OUTPUT)
        self.assertEqual(plan.format, OutputFormat.TABLE)

    def test_explicit_intent_overrides_heuristics(self):
        plan = self.planner.plan(OutputRequest(
            "Tell me about a fictional kingdom.",
            "REQUEST",
            explicit_intent=OutputIntent.CREATIVE_WRITING,
        ))
        self.assertEqual(plan.intent, OutputIntent.CREATIVE_WRITING)

    def test_explicit_scope_overrides_inferred_scope(self):
        plan = self.planner.plan(OutputRequest(
            "Tell me about gravity.",
            "QUESTION",
            explicit_scope=OutputScope.DETAILED,
        ))
        self.assertEqual(plan.scope, OutputScope.DETAILED)

    def test_explicit_format_overrides_inferred_format(self):
        plan = self.planner.plan(OutputRequest(
            "Write a story about a robot.",
            "REQUEST",
            explicit_format=OutputFormat.POEM,
        ))
        self.assertEqual(plan.format, OutputFormat.POEM)

    def test_social_turn_is_conversational(self):
        plan = self.planner.plan(OutputRequest("Thanks!", "THANKS"))
        self.assertEqual(plan.intent, OutputIntent.CONVERSATIONAL)
        self.assertEqual(plan.scope, OutputScope.MINIMUM)
        self.assertEqual(plan.content_mode, ContentMode.SOCIAL)

    def test_mixed_fiction_preserves_fact_boundary(self):
        plan = self.planner.plan(OutputRequest(
            "Write historical fiction that is historically accurate.",
            "REQUEST",
        ))
        self.assertEqual(plan.content_mode, ContentMode.MIXED)
        self.assertTrue(any("distinguish real-world facts" in item for item in plan.constraints))

    def test_plan_never_allows_factual_knowledge_mutation(self):
        for text, act in (
            ("Is water wet?", "QUESTION"),
            ("Write a story about a fox.", "REQUEST"),
            ("Draft an email.", "REQUEST"),
        ):
            with self.subTest(text=text):
                self.assertFalse(self.planner.plan(OutputRequest(text, act)).factual_knowledge_mutation_allowed)

    def test_creative_draft_can_contain_invented_segments(self):
        plan = self.planner.plan(OutputRequest("Write a story about a moon rabbit.", "REQUEST"))
        draft = CompositionDraft((DraftSegment("A rabbit lived on the moon.", SegmentOrigin.INVENTED),))
        self.assertEqual(draft.validate_for(plan), ())

    def test_factual_plan_rejects_invented_segments(self):
        plan = self.planner.plan(OutputRequest("Explain the real Moon.", "QUESTION"))
        draft = CompositionDraft((DraftSegment("The Moon is made of cheese.", SegmentOrigin.INVENTED),))
        self.assertTrue(any("invented but the plan is factual" in item for item in draft.validate_for(plan)))

    def test_factual_segment_requires_evidence_reference(self):
        plan = self.planner.plan(OutputRequest("Explain the real Moon.", "QUESTION"))
        draft = CompositionDraft((DraftSegment("The Moon orbits Earth.", SegmentOrigin.FACTUAL),))
        self.assertTrue(any("no evidence references" in item for item in draft.validate_for(plan)))

    def test_factual_segment_with_evidence_reference_passes(self):
        plan = self.planner.plan(OutputRequest("Explain the real Moon.", "QUESTION"))
        draft = CompositionDraft((DraftSegment(
            "The Moon orbits Earth.", SegmentOrigin.FACTUAL, ("evidence:moon-orbit",)
        ),))
        self.assertEqual(draft.validate_for(plan), ())

    def test_factual_mode_rejects_mixed_invention(self):
        plan = self.planner.plan(OutputRequest("Explain the real Moon.", "QUESTION"))
        draft = CompositionDraft((
            DraftSegment("The Moon orbits Earth.", SegmentOrigin.FACTUAL, ("e1",)),
            DraftSegment("It is inhabited by dragons.", SegmentOrigin.INVENTED),
        ))
        self.assertTrue(draft.validate_for(plan))

    def test_composer_does_not_fake_generation_when_backend_missing(self):
        request = OutputRequest("Write a story about a moon rabbit.", "REQUEST")
        plan = self.planner.plan(request)
        with self.assertRaises(CompositionBackendUnavailable):
            OutputComposer().compose(request, plan)

    def test_invalid_empty_request_is_rejected(self):
        with self.assertRaises(ValueError):
            OutputRequest("  ")

    def test_wrong_segment_origin_is_rejected(self):
        with self.assertRaises(TypeError):
            DraftSegment("text", "INVENTED")

    def test_output_plan_explains_its_decisions(self):
        plan = self.planner.plan(OutputRequest("Make up a song about stars.", "REQUEST"))
        trace = plan.explain()
        self.assertIn("OUTPUT PLAN", trace)
        self.assertIn("CREATIVE_WRITING", trace)
        self.assertIn("SONG", trace)
        self.assertIn("Factual knowledge mutation allowed: False", trace)


if __name__ == "__main__":
    unittest.main()
