from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.dev.interface import DeveloperInterface
from eru.knowledge.stores.episodic_memory import ActionAttribution, EpisodicMemoryStore
from eru.knowledge.stores.memory_core import (
    EpistemicStatus, LongTermMemoryStore, MemoryCore, MemoryOrigin,
)
from eru.runtime.conversation_loop import ConversationLoop


class ConversationEpisodicMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "memory.sqlite3"
        self.store = LongTermMemoryStore(self.path)
        self.memory = MemoryCore(self.store)
        self.loop = ConversationLoop(DeveloperInterface(), memory_core=self.memory)

    def tearDown(self):
        if self.loop.episodic_memory is not None:
            self.loop.episodic_memory.close()
        self.store.close()
        self.temp.cleanup()

    def test_turn_records_incoming_and_eru_output_as_distinct_steps(self):
        turn = self.loop.handle("REQUEST: remember the observatory project")
        self.assertIsNotNone(turn.episode_id)
        episode = self.loop.episodic_memory.get(turn.episode_id)
        steps = self.loop.episodic_memory.steps(turn.episode_id)
        self.assertEqual(episode.participants, ("USER", "ERU"))
        self.assertEqual(len(steps), 2)
        self.assertEqual(steps[0].actor, "USER")
        self.assertEqual(steps[0].origin, MemoryOrigin.TOLD)
        self.assertEqual(steps[0].epistemic_status, EpistemicStatus.REPORTED)
        self.assertEqual(steps[0].attribution, ActionAttribution.EXTERNAL)
        self.assertEqual(steps[1].actor, "ERU")
        self.assertEqual(steps[1].origin, MemoryOrigin.SELF_RECORDED)
        self.assertEqual(steps[1].attribution, ActionAttribution.SELF)

    def test_prior_episode_is_recalled_on_a_later_turn(self):
        first = self.loop.handle("REQUEST: remember the observatory project")
        second = self.loop.handle("QUESTION: tell me about the observatory project")
        self.assertEqual(first.recalled_episodes, ())
        self.assertTrue(second.recalled_episodes)
        self.assertEqual(second.recalled_episodes[0].episode.id, first.episode_id)
        self.assertIn("RECALLED EPISODES", second.reasoning)

    def test_generated_reply_is_not_marked_as_verified_truth(self):
        turn = self.loop.handle("QUESTION: ASK (STAR CAN SHINE)")
        step = self.loop.episodic_memory.steps(turn.episode_id)[1]
        self.assertEqual(step.epistemic_status, EpistemicStatus.UNKNOWN)
        self.assertEqual(step.origin, MemoryOrigin.SELF_RECORDED)

    def test_episode_persists_across_store_reopen(self):
        turn = self.loop.handle("REQUEST: remember the observatory project")
        episode_id = turn.episode_id
        self.loop.episodic_memory.close()
        reopened = EpisodicMemoryStore(self.path)
        try:
            self.assertEqual(len(reopened.steps(episode_id)), 2)
        finally:
            reopened.close()

    def test_memory_integration_remains_opt_in(self):
        loop = ConversationLoop(DeveloperInterface())
        turn = loop.handle("THANKS: THANK_YOU")
        self.assertIsNone(turn.episode_id)


if __name__ == "__main__":
    unittest.main()
