from __future__ import annotations

import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from eru.knowledge.stores.episodic_memory import (
    ActionAttribution, EpisodeDraft, EpisodeStepDraft, EpisodicMemoryStore,
)
from eru.knowledge.stores.memory_core import EpistemicStatus, MemoryOrigin


class EpisodicMemoryStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "memory.sqlite3"
        self.store = EpisodicMemoryStore(self.path)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def draft(self, **changes):
        values = dict(
            title="Prototype test session",
            summary="Eru ran a prototype test and recorded the observed result.",
            source="test harness",
            origin=MemoryOrigin.OBSERVED,
            epistemic_status=EpistemicStatus.OBSERVED,
            importance=0.8,
            tags=("prototype", "testing"),
            participants=("Eru", "operator"),
        )
        values.update(changes)
        return EpisodeDraft(**values)

    def test_record_persists_episode_and_ordered_steps(self):
        episode = self.store.record(self.draft(), (
            EpisodeStepDraft("operator", "started the test", attribution=ActionAttribution.EXTERNAL,
                             origin=MemoryOrigin.OBSERVED, epistemic_status=EpistemicStatus.OBSERVED),
            EpisodeStepDraft("Eru", "analysed the result", "analysis completed",
                             attribution=ActionAttribution.SELF,
                             origin=MemoryOrigin.SELF_RECORDED),
        ))
        steps = self.store.steps(episode.id)
        self.assertEqual([item.ordinal for item in steps], [0, 1])
        self.assertEqual([item.actor for item in steps], ["operator", "Eru"])
        self.assertEqual(steps[0].attribution, ActionAttribution.EXTERNAL)
        self.assertEqual(steps[1].attribution, ActionAttribution.SELF)

    def test_episode_survives_reopening_database(self):
        episode = self.store.record(self.draft())
        self.store.close()
        self.store = EpisodicMemoryStore(self.path)
        loaded = self.store.get(episode.id)
        self.assertEqual(loaded.summary, episode.summary)
        self.assertEqual(loaded.participants, ("Eru", "operator"))

    def test_search_is_explainable_and_returns_matched_terms(self):
        episode = self.store.record(self.draft())
        result = self.store.search("prototype result")[0]
        self.assertEqual(result.episode.id, episode.id)
        self.assertEqual(result.matched_terms, ("prototype", "result"))

    def test_search_does_not_guess_unmatched_episode(self):
        self.store.record(self.draft())
        self.assertEqual(self.store.search("volcano submarine"), ())

    def test_filter_by_participant_and_tag(self):
        self.store.record(self.draft())
        self.store.record(self.draft(title="Garden session", participants=("operator",),
                                     tags=("garden",)))
        self.assertEqual(len(self.store.list(participant="Eru")), 1)
        self.assertEqual(len(self.store.list(tag="garden")), 1)

    def test_reported_episode_is_not_promoted_to_observed(self):
        episode = self.store.record(self.draft(
            origin=MemoryOrigin.TOLD, epistemic_status=EpistemicStatus.REPORTED
        ))
        self.assertEqual(episode.origin, MemoryOrigin.TOLD)
        self.assertEqual(episode.epistemic_status, EpistemicStatus.REPORTED)

    def test_unknown_attribution_is_preserved(self):
        episode = self.store.record(self.draft(), (
            EpisodeStepDraft("unknown", "an event occurred"),
        ))
        self.assertEqual(self.store.steps(episode.id)[0].attribution,
                         ActionAttribution.UNKNOWN)

    def test_causal_attribution_is_not_automatically_added(self):
        episode = self.store.record(self.draft(), (
            EpisodeStepDraft("Eru", "observed a change"),
        ))
        step = self.store.steps(episode.id)[0]
        self.assertEqual(step.attribution, ActionAttribution.UNKNOWN)
        self.assertEqual(step.target, "")

    def test_step_order_is_stable_even_with_same_timestamp(self):
        episode = self.store.record(self.draft(), (
            EpisodeStepDraft("A", "first"),
            EpisodeStepDraft("B", "second"),
            EpisodeStepDraft("C", "third"),
        ))
        self.assertEqual([step.action for step in self.store.steps(episode.id)],
                         ["first", "second", "third"])

    def test_steps_keep_independent_provenance_and_epistemic_status(self):
        episode = self.store.record(self.draft(), (
            EpisodeStepDraft("operator", "reported a result", source="operator report",
                             origin=MemoryOrigin.TOLD,
                             epistemic_status=EpistemicStatus.REPORTED),
            EpisodeStepDraft("Eru", "recorded an observation", source="sensor adapter",
                             origin=MemoryOrigin.OBSERVED,
                             epistemic_status=EpistemicStatus.OBSERVED),
        ))
        steps = self.store.steps(episode.id)
        self.assertEqual(steps[0].source, "operator report")
        self.assertEqual(steps[0].epistemic_status, EpistemicStatus.REPORTED)
        self.assertEqual(steps[1].source, "sensor adapter")
        self.assertEqual(steps[1].epistemic_status, EpistemicStatus.OBSERVED)

    def test_timezone_required_for_explicit_timestamps(self):
        with self.assertRaisesRegex(ValueError, "timezone offset"):
            self.store.record(self.draft(started_at="2026-12-31T12:00:00"))

    def test_end_cannot_precede_start(self):
        with self.assertRaisesRegex(ValueError, "cannot precede"):
            self.store.record(self.draft(
                started_at="2026-12-31T12:00:00+00:00",
                ended_at="2026-12-31T11:00:00+00:00",
            ))

    def test_duplicate_episode_id_does_not_overwrite(self):
        self.store.record(self.draft(), episode_id="fixed")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.store.record(self.draft(title="replacement"), episode_id="fixed")
        self.assertEqual(self.store.get("fixed").title, "Prototype test session")

    def test_invalid_step_rejects_entire_episode(self):
        with self.assertRaisesRegex(ValueError, "step actor"):
            self.store.record(self.draft(), (EpisodeStepDraft("", "action"),))
        self.assertEqual(self.store.count(), 0)

    def test_episode_and_step_insert_are_atomic(self):
        with self.assertRaises(ValueError):
            self.store.record(self.draft(), (EpisodeStepDraft("", "invalid"),))
        self.assertEqual(self.store.count(), 0)

    def test_interrupted_step_insert_rolls_back_episode(self):
        self.store._connection.execute("""
            CREATE TRIGGER fail_episode_step BEFORE INSERT ON episodic_steps
            BEGIN SELECT RAISE(ABORT, 'simulated interrupted episode write'); END
        """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "simulated interrupted episode write"):
            self.store.record(self.draft(), (
                EpisodeStepDraft("Eru", "attempted step"),
            ))
        self.assertEqual(self.store.count(), 0)
        self.assertEqual(self.store._connection.execute(
            "SELECT COUNT(*) FROM episodic_steps"
        ).fetchone()[0], 0)

    def test_invalid_importance_rejected(self):
        with self.assertRaisesRegex(ValueError, "importance"):
            self.store.record(self.draft(importance=1.5))


if __name__ == "__main__":
    unittest.main()
