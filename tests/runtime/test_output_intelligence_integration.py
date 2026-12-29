"""Conversation and pre-output integration tests for Output Intelligence."""
import unittest

from eru.dev.interface import DeveloperInterface
from eru.runtime.conversation_loop import ConversationLoop
from eru.runtime.message import MessageAct
from eru.runtime.output_intelligence import (
    CompositionDraft,
    DraftSegment,
    OutputComposer,
    OutputFormat,
    OutputIntent,
    OutputScope,
    SegmentOrigin,
)


class _TestCreativeBackend:
    def compose(self, request, plan):
        return CompositionDraft((
            DraftSegment("A clockwork whale crossed the moonlit sea.", SegmentOrigin.INVENTED),
        ))


class OutputIntelligenceIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.loop = ConversationLoop(DeveloperInterface())

    def test_every_conversation_turn_receives_an_output_plan(self):
        turn = self.loop.handle("QUESTION: not-a-valid-question")
        self.assertIsNotNone(turn.output_plan)
        self.assertIs(turn.output_plan.intent, OutputIntent.DIRECT_ANSWER)
        self.assertIs(turn.output_plan.scope, OutputScope.MINIMUM)
        self.assertEqual(
            turn.pre_output_deliberation.communication.output_intent,
            OutputIntent.DIRECT_ANSWER.value,
        )

    def test_pre_output_trace_contains_scope_and_format(self):
        turn = self.loop.handle("QUESTION: not-a-valid-question")
        trace = turn.pre_output_deliberation.explain()
        self.assertIn("Output intent: DIRECT_ANSWER", trace)
        self.assertIn("Scope: MINIMUM", trace)
        self.assertIn("Requested format: PROSE", trace)

    def test_creative_request_is_recognized_without_fake_generation(self):
        turn = self.loop.handle("REQUEST: Write a story about a clockwork whale.")
        self.assertEqual(turn.status, "COMPOSITION_BACKEND_UNAVAILABLE")
        self.assertIn("creative writing", turn.english)
        self.assertIs(turn.output_plan.intent, OutputIntent.CREATIVE_WRITING)
        self.assertIs(turn.output_plan.format, OutputFormat.STORY)
        self.assertIn("No composition was generated", turn.reasoning)
        self.assertFalse(turn.reasoning_cycle.external_action_executed)

    def test_configured_backend_can_return_validated_creative_draft(self):
        loop = ConversationLoop(
            DeveloperInterface(),
            output_composer=OutputComposer(_TestCreativeBackend()),
        )
        turn = loop.handle("REQUEST: Write a story about a clockwork whale.")
        self.assertEqual(turn.status, "COMPOSED")
        self.assertEqual(turn.english, "A clockwork whale crossed the moonlit sea.")
        self.assertIsNotNone(turn.composition_draft)
        self.assertEqual(
            turn.composition_draft.segments[0].origin,
            SegmentOrigin.INVENTED,
        )

    def test_song_request_is_recognized(self):
        turn = self.loop.handle("REQUEST: Make up a song about a comet.")
        self.assertEqual(turn.status, "COMPOSITION_BACKEND_UNAVAILABLE")
        self.assertIs(turn.output_plan.format, OutputFormat.SONG)

    def test_normal_question_does_not_expand_to_comprehensive_scope(self):
        turn = self.loop.handle("QUESTION: not-a-valid-question")
        self.assertIsNot(turn.output_plan.scope, OutputScope.COMPREHENSIVE)

    def test_output_plan_is_not_a_knowledge_mutation_instruction(self):
        turn = self.loop.handle("REQUEST: Write a story about a glass forest.")
        self.assertFalse(turn.output_plan.factual_knowledge_mutation_allowed)
        self.assertTrue(any(
            "knowledge" in item.lower() and "not" in item.lower()
            for item in turn.output_plan.constraints
        ))


if __name__ == "__main__":
    unittest.main()
