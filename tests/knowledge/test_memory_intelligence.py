from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.knowledge.stores.episodic_memory import (
    ActionAttribution, EpisodeDraft, EpisodeStepDraft, EpisodicMemoryStore,
)
from eru.knowledge.stores.memory_core import (
    EpistemicStatus, LongTermMemoryStore, MemoryDraft, MemoryKind, MemoryOrigin,
)
from eru.knowledge.stores.memory_intelligence import MemoryIntelligence
from eru.knowledge.stores.memory_structure import MemoryStructureStore


class MemoryIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        path = Path(self.temp.name) / "memory.sqlite3"
        self.memory = LongTermMemoryStore(path)
        self.episodes = EpisodicMemoryStore(path)
        self.structure = MemoryStructureStore(self.memory)
        self.intelligence = MemoryIntelligence(self.memory, episodic=self.episodes)

    def tearDown(self):
        self.structure.close()
        self.episodes.close()
        self.memory.close()
        self.temp.cleanup()

    def add(self, content, *, kind=MemoryKind.NOTE, tags=(), status=EpistemicStatus.REPORTED):
        return self.memory.add(MemoryDraft(
            kind, content, MemoryOrigin.TOLD, "test source", status,
            0.6, tuple(tags),
        ))

    def test_cross_store_retrieval_preserves_source_type(self):
        record = self.add("Eru memory architecture retrieval")
        self.episodes.record(EpisodeDraft(
            "Memory trial", "Eru tested memory architecture retrieval",
            "test", MemoryOrigin.OBSERVED,
        ))
        results = self.intelligence.retrieve("memory architecture retrieval")
        self.assertEqual({item.source_type for item in results}, {"LONG_TERM", "EPISODIC"})
        self.assertIn(record.id, {item.record.id for item in results})

    def test_retrieval_is_empty_for_unmatched_query(self):
        self.add("A distinct topic")
        self.assertEqual(self.intelligence.retrieve("unrelated vocabulary"), ())

    def test_association_proposals_use_overlap_but_do_not_write_links(self):
        first = self.add("Eru memory design and retrieval", tags=("eru", "memory"))
        second = self.add("Memory retrieval improves Eru continuity", tags=("eru", "memory"))
        proposals = self.intelligence.propose_associations(first.id)
        self.assertEqual(proposals[0].target_memory_id, second.id)
        self.assertEqual(self.structure.links_from(first.id), ())

    def test_association_proposals_exclude_self(self):
        first = self.add("Eru memory design", tags=("eru",))
        self.assertEqual(
            [item.target_memory_id for item in self.intelligence.propose_associations(first.id)],
            [],
        )

    def test_association_requires_shared_term_or_tag_threshold(self):
        first = self.add("red apple", tags=("fruit",))
        self.add("blue ocean", tags=("water",))
        self.assertEqual(self.intelligence.propose_associations(
            first.id, minimum_shared_terms=2
        ), ())

    def test_revision_review_is_cautious_and_kind_scoped(self):
        first = self.add("The workshop is located in Melbourne Florida")
        second = self.add("The workshop is located in Melbourne Florida near campus")
        other_kind = self.add(
            "The workshop is located in Melbourne Florida", kind=MemoryKind.PROJECT
        )
        reviews = self.intelligence.review_revisions(first.id, minimum_similarity=0.5)
        self.assertEqual([item.second_memory_id for item in reviews], [second.id])
        self.assertIn("adjudication required", reviews[0].reason)
        self.assertNotIn(other_kind.id, [item.second_memory_id for item in reviews])

    def test_revision_review_does_not_change_records_or_events(self):
        first = self.add("The project uses a local database")
        second = self.add("The project uses a local database today")
        before = self.memory.events(first.id)
        self.intelligence.review_revisions(first.id, minimum_similarity=0.5)
        self.assertEqual(self.memory.events(first.id), before)
        self.assertEqual(self.memory.get(second.id).content, "The project uses a local database today")

    def test_review_report_is_read_only_and_contains_limits(self):
        first = self.add("Eru memory architecture retrieval", tags=("eru", "memory"))
        self.add("Eru memory retrieval and architecture", tags=("eru", "memory"))
        before = self.memory.events(first.id)
        report = self.intelligence.review(first.id, rehearsals=2)
        self.assertEqual(report.memory_id, first.id)
        self.assertTrue(report.association_proposals)
        self.assertTrue(report.limitations)
        self.assertEqual(self.memory.events(first.id), before)

    def test_review_rejects_archived_record(self):
        first = self.add("A memory record")
        self.memory.archive(first.id)
        with self.assertRaises(KeyError):
            self.intelligence.review(first.id)

    def test_bad_limits_are_rejected(self):
        first = self.add("Eru memory")
        with self.assertRaises(ValueError):
            self.intelligence.propose_associations(first.id, limit=0)
        with self.assertRaises(ValueError):
            self.intelligence.review_revisions(first.id, minimum_similarity=1.1)


if __name__ == "__main__":
    unittest.main()
