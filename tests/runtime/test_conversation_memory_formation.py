from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.dev.interface import DeveloperInterface
from eru.knowledge.stores.memory_core import LongTermMemoryStore, MemoryCore
from eru.knowledge.stores.memory_formation import RetentionRecommendation
from eru.runtime.conversation_loop import ConversationLoop
from eru.runtime.integrated_runtime import EruditeRuntime
from eru.runtime.message import ConversationMessage, MessageAct


class ConversationMemoryFormationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "conversation-memory.sqlite3"
        self.store = LongTermMemoryStore(self.path)
        self.core = MemoryCore(self.store)
        self.loop = ConversationLoop(
            DeveloperInterface(), memory_core=self.core
        )

    def tearDown(self):
        self.loop.close()
        self.store.close()
        self.temp.cleanup()

    def test_disagreement_is_flagged_as_persistent_candidate_not_promoted(self):
        turn = self.loop.handle(ConversationMessage(
            MessageAct.DISAGREEMENT,
            "The previous conclusion about the gate was incorrect.",
            speaker="USER",
        ))
        self.assertIsNotNone(turn.memory_assessment)
        self.assertEqual(
            turn.memory_assessment.recommendation,
            RetentionRecommendation.PERSISTENT_CANDIDATE,
        )
        self.assertIn(turn.memory_capture_id, self.core.working.ids())
        self.assertEqual(self.store.count(), 0)
        self.assertIn("MEMORY FORMATION REVIEW", turn.reasoning)
        self.assertIn("not a truth assessment", turn.reasoning.lower())

    def test_greeting_is_working_only_and_not_a_long_term_candidate(self):
        turn = self.loop.handle(ConversationMessage(
            MessageAct.GREETING, "HELLO", speaker="USER"
        ))
        self.assertEqual(
            turn.memory_assessment.recommendation,
            RetentionRecommendation.WORKING_ONLY,
        )
        self.assertEqual(self.store.count(), 0)
        self.assertIn(turn.memory_capture_id, self.core.working.ids())

    def test_clarification_is_flagged_for_review_without_promotion(self):
        turn = self.loop.handle(ConversationMessage(
            MessageAct.CLARIFICATION,
            "By the gate I mean the eastern gate.",
            speaker="USER",
        ))
        self.assertEqual(
            turn.memory_assessment.recommendation,
            RetentionRecommendation.REVIEW_REQUIRED,
        )
        self.assertEqual(self.store.count(), 0)

    def test_repeated_assertion_reuses_working_memory_and_triggers_review(self):
        message = ConversationMessage(
            MessageAct.ASSERTION, "(GATE CLOSED EASTERN_GATE)", speaker="USER"
        )
        first = self.loop.handle(message)
        second = self.loop.handle(message)
        third = self.loop.handle(message)
        self.assertEqual(first.memory_rehearsals, 0)
        self.assertEqual(second.memory_capture_id, first.memory_capture_id)
        self.assertEqual(second.memory_rehearsals, 1)
        self.assertEqual(third.memory_capture_id, first.memory_capture_id)
        self.assertEqual(third.memory_rehearsals, 2)
        self.assertEqual(
            third.memory_assessment.recommendation,
            RetentionRecommendation.REVIEW_REQUIRED,
        )
        self.assertEqual(len(self.core.working.ids()), 1)
        self.assertEqual(self.store.count(), 0)

    def test_every_message_act_has_a_defined_retention_profile(self):
        for act in MessageAct:
            with self.subTest(act=act):
                importance, future_relevance, consequence = (
                    self.loop._message_retention_profile(act)
                )
                self.assertTrue(0.0 <= importance <= 1.0)
                self.assertTrue(0.0 <= future_relevance <= 1.0)
                self.assertTrue(0.0 <= consequence <= 1.0)

    def test_integrated_runtime_attaches_memory_to_supplied_conversation_loop(self):
        interface = DeveloperInterface()
        custom_loop = ConversationLoop(interface, memory_core=self.core)
        runtime = EruditeRuntime(
            interface, self.path, session_id="custom-conversation",
            conversation_loop=custom_loop,
        )
        try:
            self.assertIs(runtime.memory_runtime, custom_loop.memory_runtime)
            self.assertIs(custom_loop.memory_core, self.core)
            self.assertIs(
                custom_loop.memory_runtime.episodic, custom_loop.episodic_memory
            )
            self.assertFalse(runtime._owns_memory_runtime)
            self.assertFalse(runtime._owns_episodic_memory)
        finally:
            runtime.close()
            custom_loop.close()

    def test_conversation_loop_uses_one_shared_memory_runtime(self):
        self.assertIsNotNone(self.loop.memory_runtime)
        self.assertIs(self.loop.memory_runtime.memory_core, self.core)
        self.assertIs(
            self.loop.memory_runtime.episodic, self.loop.episodic_memory
        )


if __name__ == "__main__":
    unittest.main()
