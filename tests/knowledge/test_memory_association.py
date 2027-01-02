from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.knowledge.stores.episodic_memory import EpisodeDraft, EpisodicMemoryStore
from eru.knowledge.stores.memory_association import AssociativeMemoryRetriever
from eru.knowledge.stores.memory_core import (
    EpistemicStatus, LongTermMemoryStore, MemoryDraft, MemoryKind, MemoryOrigin,
)
from eru.knowledge.stores.memory_intelligence import MemoryIntelligence
from eru.knowledge.stores.memory_structure import MemoryRelationKind, MemoryStructureStore


class AssociativeMemoryRetrieverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        path = Path(self.temp.name) / "memory.sqlite3"
        self.memory = LongTermMemoryStore(path)
        self.episodes = EpisodicMemoryStore(path)
        self.structure = MemoryStructureStore(self.memory)
        self.intelligence = MemoryIntelligence(self.memory, episodic=self.episodes)
        self.retriever = AssociativeMemoryRetriever(
            self.intelligence, self.structure, self.memory, self.episodes
        )

    def tearDown(self):
        self.structure.close()
        self.episodes.close()
        self.memory.close()
        self.temp.cleanup()

    def add(self, content, *, kind=MemoryKind.NOTE, status=EpistemicStatus.REPORTED):
        return self.memory.add(MemoryDraft(
            kind, content, MemoryOrigin.TOLD, "user testimony",
            status, 0.7, ("memory",),
        ))

    def test_follows_typed_links_and_episode_references_with_provenance(self):
        project = self.add("Eru memory integration project", kind=MemoryKind.PROJECT,
                           status=EpistemicStatus.ADJUDICATED)
        goal = self.add("Complete associative memory retrieval", kind=MemoryKind.GOAL,
                        status=EpistemicStatus.INFERRED)
        link = self.structure.add_link(
            project.id, MemoryRelationKind.WORKS_TOWARD, goal.id,
            origin=MemoryOrigin.INFERRED, epistemic_status=EpistemicStatus.INFERRED,
            source="agency review", importance=0.8,
        )
        episode = self.episodes.record(EpisodeDraft(
            "Project review", "A review session occurred",
            "conversation history", MemoryOrigin.TOLD,
            epistemic_status=EpistemicStatus.REPORTED,
            related_memory_ids=(project.id,),
        ))
        results = self.retriever.retrieve("Eru memory integration project")
        by_id = {item.result.record.id: item for item in results}
        self.assertIn(project.id, by_id)
        self.assertIn(goal.id, by_id)
        self.assertIn(episode.id, by_id)
        self.assertEqual(by_id[goal.id].association_source, "TYPED_MEMORY_LINK")
        self.assertEqual(by_id[goal.id].links[0].id, link.id)
        self.assertEqual(by_id[goal.id].links[0].origin, MemoryOrigin.INFERRED)
        self.assertEqual(by_id[goal.id].links[0].epistemic_status, EpistemicStatus.INFERRED)
        self.assertEqual(by_id[episode.id].association_source, "EPISODE_RELATED_MEMORY_ID")
        self.assertEqual(by_id[episode.id].result.record.epistemic_status, EpistemicStatus.REPORTED)
        self.assertEqual(by_id[goal.id].result.record.epistemic_status, EpistemicStatus.INFERRED)

    def test_episode_seed_follows_explicit_memory_reference(self):
        project = self.add("A durable project record", kind=MemoryKind.PROJECT)
        episode = self.episodes.record(EpisodeDraft(
            "Unique session title", "A session with a unique phrase",
            "observed session", MemoryOrigin.OBSERVED,
            related_memory_ids=(project.id,),
        ))
        results = self.retriever.retrieve("unique phrase")
        associated = next(item for item in results if item.result.record.id == project.id)
        self.assertEqual(associated.seed_record_id, episode.id)
        self.assertEqual(associated.association_source, "EPISODE_RELATED_MEMORY_ID")
        self.assertEqual(associated.result.record.origin, MemoryOrigin.TOLD)

    def test_retrieval_does_not_infer_links_from_lexical_similarity(self):
        first = self.add("Eru memory design retrieval")
        second = self.add("Eru memory design retrieval continuity")
        results = self.retriever.retrieve("Eru memory design retrieval")
        self.assertIn(first.id, {item.result.record.id for item in results})
        self.assertNotIn(second.id, {
            item.result.record.id for item in results
            if item.association_source == "TYPED_MEMORY_LINK"
        })

    def test_inactive_links_are_not_traversed(self):
        first = self.add("Project memory root")
        second = self.add("Linked durable goal")
        link = self.structure.add_link(
            first.id, MemoryRelationKind.RELATED_TO, second.id,
            origin=MemoryOrigin.TOLD, source="test",
        )
        self.structure.retract_link(link.id, note="Relationship no longer applies")
        results = self.retriever.retrieve("Project memory root")
        self.assertNotIn(second.id, {item.result.record.id for item in results})

    def test_zero_depth_returns_only_direct_query_matches(self):
        project = self.add("Memory root for depth boundary", kind=MemoryKind.PROJECT)
        goal = self.add("Associated but not directly queried goal", kind=MemoryKind.GOAL)
        self.structure.add_link(
            project.id, MemoryRelationKind.WORKS_TOWARD, goal.id,
            origin=MemoryOrigin.TOLD, source="test",
        )
        results = self.retriever.retrieve("Memory root for depth boundary", max_depth=0)
        self.assertEqual({item.result.record.id for item in results}, {project.id})

    def test_invalid_bounds_and_relation_are_rejected(self):
        self.add("Memory query seed")
        with self.assertRaises(ValueError):
            self.retriever.retrieve("Memory query seed", max_depth=-1)
        with self.assertRaises(ValueError):
            self.retriever.retrieve("Memory query seed", limit=0)


if __name__ == "__main__":
    unittest.main()
