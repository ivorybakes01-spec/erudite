from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.knowledge.stores.episodic_memory import (
    ActionAttribution, EpisodeDraft, EpisodeStepDraft, EpisodicMemoryStore,
)
from eru.knowledge.stores.memory_core import (
    EpistemicStatus, LongTermMemoryStore, MemoryCore, MemoryDraft,
    MemoryKind, MemoryOrigin,
)
from eru.knowledge.stores.memory_structure import MemoryRelationKind
from eru.runtime.memory_runtime import MemoryRetentionSignals, MemoryRuntime
from eru.dev import DeveloperInterface
from eru.runtime.integrated_runtime import EruditeRuntime


class MemoryRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "memory.sqlite3"
        self.store = LongTermMemoryStore(self.path)
        self.core = MemoryCore(self.store)
        self.episodes = EpisodicMemoryStore(self.path)
        self.runtime = MemoryRuntime(self.core, episodic=self.episodes)

    def tearDown(self):
        self.runtime.close()
        self.episodes.close()
        self.store.close()
        self.temp.cleanup()

    def draft(self, content="Eru observatory memory project", **changes):
        values = dict(
            kind=MemoryKind.EXPERIENCE,
            content=content,
            origin=MemoryOrigin.TOLD,
            source="conversation:user",
            epistemic_status=EpistemicStatus.REPORTED,
            importance=0.8,
            tags=("eru", "observatory"),
        )
        values.update(changes)
        return MemoryDraft(**values)

    def test_capture_assesses_retention_but_never_persists_automatically(self):
        captured = self.runtime.capture(
            self.draft(),
            signals=MemoryRetentionSignals(
                explicitly_keep=True, future_relevance=0.9
            ),
            memory_id="capture-1",
        )
        self.assertEqual(captured.memory_id, "capture-1")
        self.assertEqual(captured.assessment.recommendation.value, "PERSISTENT_CANDIDATE")
        self.assertFalse(captured.persisted)
        self.assertEqual(self.store.count(), 0)
        self.assertIn("capture-1", self.core.working.ids())

    def test_capture_rejects_an_id_already_used_by_long_term_memory(self):
        self.store.add(self.draft("Existing persistent record"), memory_id="occupied")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.runtime.capture(self.draft("Different temporary record"), memory_id="occupied")
        self.assertNotIn("occupied", self.core.working.ids())

    def test_review_validates_limits_even_for_working_memory(self):
        captured = self.runtime.capture(self.draft(), memory_id="review-limits")
        with self.assertRaisesRegex(ValueError, "association_limit"):
            self.runtime.review(captured.memory_id, association_limit=0)
        with self.assertRaisesRegex(ValueError, "revision_limit"):
            self.runtime.review(captured.memory_id, revision_limit=0)

    def test_memory_id_inputs_are_validated(self):
        with self.assertRaises(ValueError):
            self.runtime.rehearse("")
        with self.assertRaises(ValueError):
            self.runtime.decisions(" ")

    def test_typed_goal_metadata_identifies_a_persistent_candidate_without_promoting(self):
        captured = self.runtime.capture(
            self.draft(
                "Maintain the Erudite beta goal",
                kind=MemoryKind.GOAL,
                origin=MemoryOrigin.USER_CONFIRMED,
                epistemic_status=EpistemicStatus.ADJUDICATED,
                importance=0.95,
            ),
            memory_id="typed-goal",
        )
        self.assertEqual(
            captured.signal_basis, "TYPED_KIND_AND_EPISTEMIC_STATUS_HEURISTIC"
        )
        self.assertEqual(
            captured.assessment.recommendation.value, "PERSISTENT_CANDIDATE"
        )
        self.assertEqual(self.store.count(), 0)
        self.assertIn("typed-goal", self.core.working.ids())

    def test_inferred_note_is_not_automatically_classified_as_persistent(self):
        captured = self.runtime.capture(
            self.draft(
                "Possibly useful note",
                kind=MemoryKind.NOTE,
                origin=MemoryOrigin.INFERRED,
                epistemic_status=EpistemicStatus.INFERRED,
                importance=0.4,
            ),
            memory_id="inferred-note",
        )
        self.assertEqual(captured.assessment.recommendation.value, "WORKING_ONLY")
        self.assertFalse(captured.persisted)

    def test_invalid_retention_signals_do_not_mutate_working_memory(self):
        with self.assertRaises(ValueError):
            self.runtime.capture(
                self.draft(),
                signals=MemoryRetentionSignals(rehearsals=-1),
            )
        self.assertEqual(len(self.core.working), 0)

    def test_declined_promotion_preserves_working_memory_and_records_decision(self):
        captured = self.runtime.capture(self.draft(), memory_id="declined")
        result = self.runtime.promote(
            captured.memory_id, adjudicator="USER", rationale="Not durable enough",
            accepted=False,
        )
        self.assertIsNone(result)
        self.assertIn("declined", self.core.working.ids())
        self.assertEqual(self.store.count(), 0)
        self.assertEqual(self.runtime.decisions("declined")[0].status, "DECLINED")

    def test_accepted_promotion_preserves_epistemic_status_and_audits_adjudication(self):
        captured = self.runtime.capture(self.draft(), memory_id="promoted")
        record = self.runtime.promote(
            captured.memory_id, adjudicator="USER",
            rationale="Explicitly requested for long-term project continuity",
            accepted=True,
        )
        self.assertEqual(record.id, "promoted")
        self.assertEqual(record.origin, MemoryOrigin.TOLD)
        self.assertEqual(record.epistemic_status, EpistemicStatus.REPORTED)
        self.assertEqual(self.store.count(), 1)
        self.assertNotIn("promoted", self.core.working.ids())
        decision = self.runtime.decisions("promoted")[0]
        self.assertEqual(decision.status, "COMMITTED")
        self.assertEqual(decision.adjudicator, "USER")

    def test_promotion_requires_adjudicator_and_rationale(self):
        captured = self.runtime.capture(self.draft(), memory_id="needs-review")
        with self.assertRaises(ValueError):
            self.runtime.promote(
                captured.memory_id, adjudicator=" ", rationale="Keep it", accepted=True
            )
        with self.assertRaises(ValueError):
            self.runtime.promote(
                captured.memory_id, adjudicator="USER", rationale=" ", accepted=True
            )
        self.assertEqual(self.store.count(), 0)
        self.assertIn(captured.memory_id, self.core.working.ids())

    def test_duplicate_promotion_does_not_overwrite_existing_record(self):
        captured = self.runtime.capture(self.draft("Original"), memory_id="same-id")
        self.runtime.promote(
            captured.memory_id, adjudicator="USER", rationale="Keep original",
            accepted=True,
        )
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.store.add(self.draft("Replacement"), memory_id="same-id")
        self.assertEqual(self.store.get("same-id").content, "Original")

    def test_review_is_read_only_and_returns_association_and_revision_candidates(self):
        first = self.store.add(self.draft("Eru observatory memory project"))
        self.store.add(self.draft(
            "Eru observatory memory project continuity", importance=0.7
        ))
        before = self.store.events(first.id)
        report = self.runtime.review(first.id)
        self.assertTrue(report.associations)
        self.assertTrue(report.revisions)
        self.assertEqual(self.store.events(first.id), before)
        self.assertTrue(report.limitations)

    def test_revision_preserves_history_and_adjudication_provenance(self):
        record = self.store.add(self.draft("Project is active"))
        original_events = self.store.events(record.id)
        revised = self.runtime.revise(
            record.id, content="Project is paused",
            adjudicator="USER", rationale="Current status was explicitly corrected",
        )
        self.assertEqual(revised.content, "Project is paused")
        events = self.store.events(record.id)
        self.assertEqual(len(events), len(original_events) + 1)
        self.assertEqual(events[-1].event_type, "REVISED")
        decision = self.runtime.decisions(record.id)[0]
        self.assertEqual(decision.action, "REVISION")
        self.assertIn("explicitly corrected", decision.rationale)

    def test_typed_association_requires_explicit_adjudication(self):
        project = self.store.add(self.draft("Observatory project", kind=MemoryKind.PROJECT))
        goal = self.store.add(self.draft("Complete observatory project", kind=MemoryKind.GOAL))
        link = self.runtime.link(
            project.id, MemoryRelationKind.WORKS_TOWARD, goal.id,
            adjudicator="USER", rationale="This goal belongs to the project",
        )
        self.assertEqual(link.relation, MemoryRelationKind.WORKS_TOWARD)
        self.assertEqual(link.origin, MemoryOrigin.USER_CONFIRMED)
        self.assertEqual(link.epistemic_status, EpistemicStatus.ADJUDICATED)
        self.assertEqual(self.runtime.decisions(project.id)[0].status, "COMMITTED")

    def test_invalid_link_does_not_create_a_decision(self):
        record = self.store.add(self.draft())
        with self.assertRaises(ValueError):
            self.runtime.link(
                record.id, MemoryRelationKind.RELATED_TO, record.id,
                adjudicator="USER", rationale="Self-links are not allowed",
            )
        self.assertEqual(self.runtime.decisions(record.id), ())

    def test_retrieval_combines_working_long_term_and_episodic_sources(self):
        persistent = self.store.add(self.draft("Observatory project long term"))
        working = self.runtime.capture(
            self.draft("Observatory project temporary context"),
            memory_id="working-observatory",
        )
        self.runtime.record_episode(
            EpisodeDraft(
                title="Observatory test", summary="Observatory project test experience",
                source="simulator", origin=MemoryOrigin.OBSERVED,
                epistemic_status=EpistemicStatus.OBSERVED,
                participants=("ERU", "SIMULATOR"),
            ),
            (EpisodeStepDraft(
                actor="ERU", action="tested observatory project",
                attribution=ActionAttribution.SELF,
                origin=MemoryOrigin.SELF_RECORDED,
            ),),
        )
        results = self.runtime.retrieve("observatory project")
        source_types = {item.source_type for item in results}
        self.assertEqual(source_types, {"LONG_TERM", "WORKING", "EPISODIC"})
        self.assertIn(persistent.id, {item.record.id for item in results})
        self.assertIn(working.memory_id, {item.record.id for item in results})

    def test_retrieval_rejects_empty_query_and_invalid_limit(self):
        with self.assertRaises(ValueError):
            self.runtime.retrieve(" ")
        with self.assertRaises(ValueError):
            self.runtime.retrieve("observatory", limit=0)

    def test_experience_patterns_report_recurrence_without_causal_claim(self):
        for index in range(2):
            self.runtime.record_episode(
                EpisodeDraft(
                    title=f"Door check {index}",
                    summary="Eru checked the observatory door",
                    source="test environment",
                    origin=MemoryOrigin.OBSERVED,
                    epistemic_status=EpistemicStatus.OBSERVED,
                ),
                (EpisodeStepDraft(
                    actor="ERU", action="checked", target="observatory door",
                    result="open", origin=MemoryOrigin.SELF_RECORDED,
                    attribution=ActionAttribution.SELF,
                ),),
            )
        patterns = self.runtime.experience_patterns(minimum_episodes=2)
        self.assertEqual(len(patterns), 1)
        self.assertEqual(len(patterns[0].episode_ids), 2)
        self.assertIn("does not establish causation", patterns[0].reason)

    def test_experience_pattern_review_validates_minimum(self):
        with self.assertRaises(ValueError):
            self.runtime.experience_patterns(minimum_episodes=1)

    def test_integrated_runtime_exposes_memory_runtime_when_memory_is_configured(self):
        integrated = EruditeRuntime(
            DeveloperInterface(), self.path, session_id="memory-integration",
            memory_core=self.core,
        )
        try:
            self.assertIsNotNone(integrated.memory_runtime)
            captured = integrated.memory_runtime.capture(
                self.draft("Integrated observatory project"),
                memory_id="integrated-memory",
            )
            self.assertEqual(captured.memory_id, "integrated-memory")
            self.assertEqual(self.store.count(), 0)
        finally:
            integrated.close()

    def test_integrated_runtime_leaves_memory_runtime_disabled_without_memory_store(self):
        integrated = EruditeRuntime(
            DeveloperInterface(), self.path, session_id="no-memory",
        )
        try:
            self.assertIsNone(integrated.memory_runtime)
        finally:
            integrated.close()

    def test_runtime_close_is_idempotent_and_blocks_later_use(self):
        self.runtime.close()
        self.runtime.close()
        with self.assertRaisesRegex(RuntimeError, "closed"):
            self.runtime.retrieve("observatory")


if __name__ == "__main__":
    unittest.main()
