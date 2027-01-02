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

    def test_revision_review_classifies_conflict_and_update_signals_cautiously(self):
        first = self.add("The server is online on port 8080")
        second = self.add("The server is not online on port 8081")
        review = self.intelligence.review_revisions(first.id, minimum_similarity=0.3)[0]
        self.assertEqual(review.second_memory_id, second.id)
        self.assertEqual(review.review_kind, "POSSIBLE_CONTRADICTION")
        self.assertIn("POSSIBLE_POLARITY_DIFFERENCE", review.signals)
        self.assertIn("POSSIBLE_VALUE_DIFFERENCE", review.signals)
        self.assertIsNone(review.proposed_supersession)
        self.assertEqual(review.first_evidence.record_id, first.id)
        self.assertEqual(review.first_evidence.origin, MemoryOrigin.TOLD.value)
        self.assertEqual(review.first_evidence.epistemic_status, EpistemicStatus.REPORTED.value)
        self.assertEqual(review.first_evidence.source, "test source")
        self.assertEqual(review.second_evidence.record_id, second.id)

        third = self.add("The gateway service currently runs on port 8080")
        fourth = self.add("The gateway service previously ran on port 8081")
        update = self.intelligence.review_revisions(third.id, minimum_similarity=0.3)[0]
        self.assertEqual(update.second_memory_id, fourth.id)
        self.assertEqual(update.review_kind, "POSSIBLE_UPDATE")
        self.assertEqual(update.proposed_supersession, (fourth.id, third.id))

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
        with self.assertRaises(ValueError):
            self.intelligence.review_revisions(first.id, minimum_similarity=True)
        with self.assertRaises(ValueError):
            self.intelligence.review_revisions(first.id, limit=True)


    def test_entity_resolution_uses_explicit_labels_and_preserves_evidence(self):
        first = self.add("Project note", tags=("Eru Core",))
        second = self.add("Another note", tags=("eru core",))
        proposal = self.intelligence.propose_entity_resolution()[0]
        self.assertEqual(proposal.normalized_label, "eru core")
        self.assertEqual({item.record_id for item in proposal.evidence}, {first.id, second.id})
        self.assertIn("adjudication", proposal.reason)

    def test_entity_resolution_does_not_merge_or_modify_records(self):
        first = self.add("First", tags=("Alex",))
        second = self.add("Second", tags=("alex",))
        before = self.memory.events(first.id)
        self.intelligence.propose_entity_resolution()
        self.assertEqual(self.memory.events(first.id), before)
        self.assertEqual(self.memory.get(second.id).content, "Second")

    def test_episode_participants_can_support_entity_candidate(self):
        self.add("User note", tags=("Ruqi",))
        self.episodes.record(EpisodeDraft(
            "Meeting", "A meeting was recorded", "test", MemoryOrigin.TOLD,
            participants=("ruqi",),
        ))
        proposals = self.intelligence.propose_entity_resolution()
        self.assertEqual(proposals[0].normalized_label, "ruqi")
        self.assertEqual({item.source_type for item in proposals[0].evidence},
                         {"LONG_TERM", "EPISODIC"})

    def test_experience_patterns_require_recurrence_across_episodes(self):
        for index in range(2):
            self.episodes.record(
                EpisodeDraft(f"Trial {index}", "Repeated action", "test", MemoryOrigin.OBSERVED),
                (EpisodeStepDraft(
                    "Eru", "inspect", "found clue", "board",
                    origin=MemoryOrigin.OBSERVED,
                    epistemic_status=EpistemicStatus.OBSERVED,
                    attribution=ActionAttribution.SELF,
                ),),
            )
        patterns = self.intelligence.experience_patterns()
        self.assertEqual(len(patterns), 1)
        self.assertEqual(len(patterns[0].episode_ids), 2)
        self.assertIn(("SELF", 2), patterns[0].attribution_counts)
        self.assertIn("does not establish causation", patterns[0].reason)

    def test_experience_patterns_do_not_report_single_episode(self):
        self.episodes.record(
            EpisodeDraft("One", "Single action", "test", MemoryOrigin.TOLD),
            (EpisodeStepDraft("Eru", "inspect", target="board"),),
        )
        self.assertEqual(self.intelligence.experience_patterns(), ())

    def test_goal_aware_retrieval_ranks_goal_relevant_records(self):
        goal = self.add("Build Eru memory intelligence", kind=MemoryKind.GOAL)
        relevant = self.add("Eru memory intelligence improves retrieval")
        unrelated = self.add("Garden plants need sunlight")
        results = self.intelligence.retrieve_for_goal(goal.id, "retrieval")
        self.assertEqual(results[0].result.record.id, relevant.id)
        self.assertIn("memory", results[0].goal_overlap)
        self.assertNotEqual(results[0].result.record.id, unrelated.id)

    def test_goal_retrieval_requires_goal_record(self):
        note = self.add("Just a note")
        with self.assertRaises(ValueError):
            self.intelligence.retrieve_for_goal(note.id, "note")

    def test_significance_assessment_is_explainable_and_read_only(self):
        goal = self.add("Complete the project", kind=MemoryKind.GOAL,
                        status=EpistemicStatus.ADJUDICATED)
        before = self.memory.events(goal.id)
        assessment = self.intelligence.assess_significance(goal.id)
        self.assertGreater(assessment.score, 0.0)
        self.assertTrue(any("GOAL" in reason for reason in assessment.reasons))
        self.assertTrue(assessment.limitations)
        self.assertEqual(self.memory.events(goal.id), before)

    def test_revision_review_reports_polarity_signal_without_claiming_conflict(self):
        first = self.add("The workshop is open")
        self.add("The workshop is not open")
        reviews = self.intelligence.review_revisions(first.id, minimum_similarity=0.5)
        self.assertIn("POSSIBLE_POLARITY_DIFFERENCE", reviews[0].signals)
        self.assertEqual(reviews[0].review_kind, "POSSIBLE_CONTRADICTION")
        self.assertIn("adjudication required", reviews[0].reason)

    def test_revision_review_reports_temporal_signal(self):
        first = self.add("The project is currently active")
        self.add("The project was formerly active")
        reviews = self.intelligence.review_revisions(first.id, minimum_similarity=0.3)
        self.assertIn("POSSIBLE_TEMPORAL_DIFFERENCE", reviews[0].signals)
        self.assertEqual(reviews[0].review_kind, "POSSIBLE_VALUE_CONFLICT")

    def test_temporal_synonyms_do_not_create_false_update_signal(self):
        first = self.add("The service currently runs on port 8080")
        self.add("The service now runs on port 8080")
        reviews = self.intelligence.review_revisions(first.id, minimum_similarity=0.5)
        self.assertEqual(len(reviews), 1)
        self.assertNotIn("POSSIBLE_TEMPORAL_DIFFERENCE", reviews[0].signals)
        self.assertEqual(reviews[0].review_kind, "RELATED_OR_UNCLEAR")
        self.assertIsNone(reviews[0].proposed_supersession)

    def test_revision_review_detects_possible_numeric_value_change(self):
        first = self.add("The machine operates at 40 units")
        self.add("The machine operates at 60 units")
        reviews = self.intelligence.review_revisions(first.id, minimum_similarity=0.5)
        self.assertTrue(reviews)
        self.assertIn("POSSIBLE_VALUE_DIFFERENCE", reviews[0].signals)
        self.assertEqual(reviews[0].review_kind, "POSSIBLE_VALUE_CONFLICT")


if __name__ == "__main__":
    unittest.main()
