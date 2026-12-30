"""Integration tests for conversation-loop working and long-term memory."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.dev.interface import DeveloperInterface
from eru.knowledge.stores.memory_core import (
    EpistemicStatus,
    LongTermMemoryStore,
    MemoryCore,
    MemoryDraft,
    MemoryKind,
    MemoryOrigin,
)
from eru.knowledge.stores.project_memory import ProjectMemory
from eru.runtime.conversation_loop import ConversationLoop


class ConversationMemoryIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = LongTermMemoryStore(Path(self.temp_dir.name) / "memory.sqlite3")
        self.memory = MemoryCore(self.store)
        self.projects = ProjectMemory(self.store)
        self.loop = ConversationLoop(
            DeveloperInterface(), memory_core=self.memory, project_memory=self.projects
        )

    def tearDown(self) -> None:
        self.store.close()
        self.temp_dir.cleanup()

    def test_incoming_message_is_captured_in_working_memory_only(self) -> None:
        turn = self.loop.handle("THANKS: THANK_YOU")

        self.assertIsNotNone(turn.memory_capture_id)
        self.assertEqual(len(self.memory.working), 1)
        self.assertEqual(self.store.count(), 0)
        draft = self.memory.working.get(turn.memory_capture_id)
        self.assertEqual(draft.origin, MemoryOrigin.TOLD)
        self.assertEqual(draft.epistemic_status, EpistemicStatus.REPORTED)
        self.assertEqual(draft.kind, MemoryKind.EXPERIENCE)
        self.assertEqual(draft.source, "conversation:USER")

    def test_current_message_is_not_recalled_as_its_own_context(self) -> None:
        turn = self.loop.handle("THANKS: THANK_YOU")

        self.assertEqual(turn.recalled_memories, ())

    def test_relevant_prior_message_is_recalled_with_provenance(self) -> None:
        first = self.loop.handle("REQUEST: remember the observatory project")
        second = self.loop.handle("QUESTION: ASK (OBSERVATORY PROJECT)")

        self.assertEqual(first.recalled_memories, ())
        self.assertTrue(second.recalled_memories)
        recalled = second.recalled_memories[0].record
        self.assertEqual(recalled.content, "remember the observatory project")
        self.assertEqual(recalled.origin, MemoryOrigin.TOLD)
        self.assertEqual(recalled.epistemic_status, EpistemicStatus.REPORTED)
        self.assertIn("RECALLED MEMORY", second.reasoning)

    def test_recalled_memory_does_not_change_reasoning_answer(self) -> None:
        plain = ConversationLoop(DeveloperInterface())
        remembered = self.loop.handle("QUESTION: ASK (STAR CAN SHINE)")
        unremembered = plain.handle("QUESTION: ASK (STAR CAN SHINE)")

        self.assertEqual(remembered.status, unremembered.status)
        self.assertEqual(remembered.english, unremembered.english)

    def test_long_term_memory_can_be_recalled_without_becoming_world_knowledge(self) -> None:
        record = self.store.add(MemoryDraft(
            kind=MemoryKind.PROJECT,
            content="The observatory project uses a small telescope",
            origin=MemoryOrigin.USER_CONFIRMED,
            source="conversation:USER",
            epistemic_status=EpistemicStatus.ADJUDICATED,
            tags=("observatory", "project"),
        ))
        turn = self.loop.handle("REQUEST: tell me about the observatory project")

        self.assertEqual(turn.recalled_memories[0].record.id, record.id)
        self.assertEqual(turn.recalled_memories[0].record.epistemic_status,
                         EpistemicStatus.ADJUDICATED)
        self.assertEqual(self.interface_cbit_count(), 0)

    def test_memory_is_opt_in_and_existing_loop_behavior_is_unchanged(self) -> None:
        loop = ConversationLoop(DeveloperInterface())
        turn = loop.handle("THANKS: THANK_YOU")

        self.assertIsNone(turn.memory_capture_id)
        self.assertEqual(turn.recalled_memories, ())
        self.assertEqual(turn.english, "You're welcome.")

    def test_project_candidates_are_suggestions_not_automatic_context(self) -> None:
        project = self.projects.create_project("Observatory telescope project", source="user")
        self.projects.add_update(project.id, "A small telescope is planned.", source="user")

        turn = self.loop.handle("QUESTION: what about the observatory telescope project?")

        self.assertTrue(turn.project_candidates)
        self.assertEqual(turn.project_candidates[0].record.id, project.id)
        self.assertIsNone(turn.project_context)
        self.assertIn("not selected", turn.reasoning)
        self.assertIn("No project was attached", turn.reasoning)

    def test_explicit_project_id_attaches_history_and_open_questions(self) -> None:
        project = self.projects.create_project("Observatory project", source="user")
        update = self.projects.add_update(
            project.id, "The telescope is selected.", source="user"
        )
        question = self.projects.add_open_question(
            project.id, "Where should it be installed?", source="user"
        )
        self.projects.add_next_step(project.id, "Check the mount.", source="user")

        turn = self.loop.handle(
            "QUESTION: what is next?", project_id=project.id
        )

        self.assertEqual(turn.project_context.project.id, project.id)
        self.assertEqual(turn.project_context.updates[0].id, update.id)
        self.assertEqual(turn.project_context.open_questions[0].id, question.id)
        self.assertIn("EXPLICIT PROJECT CONTEXT", turn.reasoning)
        self.assertIn("Where should it be installed?", turn.reasoning)

    def test_explicit_project_corrections_are_exposed_in_context_trace(self) -> None:
        project = self.projects.create_project("Robot project", source="user")
        original = self.projects.add_update(
            project.id, "The robot uses four wheels.", source="user"
        )
        correction = self.projects.add_correction(
            project.id, original.id, "Correction: the prototype uses two wheels.",
            source="user",
        )

        turn = self.loop.handle(
            "QUESTION: describe the robot project", project_id=project.id
        )

        self.assertEqual(turn.project_context.corrections[0].id, correction.id)
        self.assertIn("CORRECTIONS:", turn.reasoning)
        self.assertIn("The prototype uses two wheels.", turn.reasoning)

    def test_project_id_requires_project_memory_configuration(self) -> None:
        plain = ConversationLoop(DeveloperInterface())
        with self.assertRaisesRegex(ValueError, "requires project_memory"):
            plain.handle("THANKS: THANK_YOU", project_id="missing")

    def test_invalid_explicit_project_id_is_not_silently_ignored(self) -> None:
        with self.assertRaises(KeyError):
            self.loop.handle("QUESTION: continue", project_id="not-a-project")

    def interface_cbit_count(self) -> int:
        return len(self.loop.interface.workspace.reasoner.core.cbits())


if __name__ == "__main__":
    unittest.main()
