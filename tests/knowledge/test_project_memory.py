"""Tests for explicit project continuity and provenance safeguards."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.knowledge.stores.memory_core import (
    EpistemicStatus, LongTermMemoryStore, MemoryDraft, MemoryKind, MemoryOrigin,
)
from eru.knowledge.stores.project_memory import ProjectEntryKind, ProjectMemory


class ProjectMemoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.store = LongTermMemoryStore(Path(self.temp.name) / "memory.sqlite3")
        self.projects = ProjectMemory(self.store)

    def tearDown(self) -> None:
        self.store.close()
        self.temp.cleanup()

    def test_context_groups_updates_questions_and_next_steps(self):
        project = self.projects.create_project("Eru memory architecture", source="user")
        update = self.projects.add_update(project.id, "Memory ledger implemented.", source="user")
        question = self.projects.add_open_question(
            project.id, "How should corrections be represented?", source="user")
        step = self.projects.add_next_step(
            project.id, "Add explicit correction records.", source="user")
        context = self.projects.context(project.id)
        self.assertEqual(context.project.id, project.id)
        self.assertEqual([item.id for item in context.updates], [update.id])
        self.assertEqual([item.id for item in context.open_questions], [question.id])
        self.assertEqual([item.id for item in context.next_steps], [step.id])

    def test_entries_remain_reported_until_explicitly_adjudicated(self):
        project = self.projects.create_project("A project", source="user")
        entry = self.projects.add_update(project.id, "A feature is complete.", source="user")
        self.assertEqual(entry.origin, MemoryOrigin.TOLD)
        self.assertEqual(entry.epistemic_status, EpistemicStatus.REPORTED)
        self.assertEqual(self.store.get(entry.id).epistemic_status, EpistemicStatus.REPORTED)

    def test_membership_is_explicit_and_bidirectional(self):
        first = self.projects.create_project("First project", source="user")
        second = self.projects.create_project("Second project", source="user")
        entry = self.projects.add_update(first.id, "Only belongs to first.", source="user")
        self.assertIn(entry.id, self.store.get(first.id).related_ids)
        self.assertEqual(entry.related_ids, (first.id,))
        self.assertNotIn(entry.id, self.store.get(second.id).related_ids)

    def test_cannot_attach_to_non_project_record(self):
        note = self.store.add(MemoryDraft(
            MemoryKind.NOTE, "Not a project.", MemoryOrigin.TOLD,
            "user", EpistemicStatus.REPORTED,
        ))
        with self.assertRaisesRegex(ValueError, "project root"):
            self.projects.add_update(note.id, "Update", source="user")

    def test_archived_project_rejects_new_entries_and_context(self):
        project = self.projects.create_project("Archived project", source="user")
        self.store.archive(project.id)
        with self.assertRaises(KeyError):
            self.projects.add_update(project.id, "Late update", source="user")
        with self.assertRaises(KeyError):
            self.projects.context(project.id)

    def test_archived_entry_is_preserved_but_hidden_from_active_context(self):
        project = self.projects.create_project("Project", source="user")
        entry = self.projects.add_update(project.id, "Old update.", source="user")
        self.store.archive(entry.id)
        context = self.projects.context(project.id)
        self.assertEqual(context.updates, ())
        self.assertTrue(self.store.get(entry.id).archived)

    def test_correction_preserves_original_and_links_both_records(self):
        project = self.projects.create_project("Project", source="user")
        original = self.projects.add_update(
            project.id, "The device has eight sensors.", source="user"
        )
        correction = self.projects.add_correction(
            project.id, original.id, "Correction: it has six sensors.", source="user"
        )
        self.assertEqual(original.content, "The device has eight sensors.")
        self.assertIn(original.id, correction.related_ids)
        self.assertIn(f"CORRECTS:{original.id}", correction.tags)
        self.assertEqual(correction.epistemic_status, EpistemicStatus.REPORTED)
        context = self.projects.context(project.id)
        self.assertEqual(context.corrections, (correction,))

    def test_correction_cannot_target_another_project(self):
        first = self.projects.create_project("First", source="user")
        second = self.projects.create_project("Second", source="user")
        original = self.projects.add_update(second.id, "Second project detail.", source="user")
        with self.assertRaisesRegex(ValueError, "same project"):
            self.projects.add_correction(
                first.id, original.id, "Correction.", source="user"
            )

    def test_entry_kinds_have_distinct_explicit_tags(self):
        project = self.projects.create_project("Project", source="user")
        records = (
            self.projects.add_update(project.id, "Update", source="user"),
            self.projects.add_open_question(project.id, "Question?", source="user"),
            self.projects.add_next_step(project.id, "Do something.", source="user"),
        )
        expected = (
            ProjectEntryKind.UPDATE.value,
            ProjectEntryKind.OPEN_QUESTION.value,
            ProjectEntryKind.NEXT_STEP.value,
        )
        for record, tag in zip(records, expected):
            self.assertIn(tag, record.tags)


    def test_project_context_hides_superseded_entries_without_erasing_them(self):
        project = self.projects.create_project("Project lifecycle", source="user")
        old = self.projects.add_update(
            project.id, "The device has eight sensors.", source="user"
        )
        correction = self.projects.add_correction(
            project.id, old.id, "The device has ten sensors.", source="confirmed update"
        )
        self.memory.supersede(
            old.id, correction.id, adjudicator="user", source="confirmed update",
            note="The earlier sensor count was outdated.", approved=True,
        )
        context = self.projects.context(project.id)
        self.assertEqual(context.updates, ())
        self.assertEqual(context.corrections, (correction,))
        self.assertEqual(self.memory.get(old.id).content, "The device has eight sensors.")

if __name__ == "__main__":
    unittest.main()
