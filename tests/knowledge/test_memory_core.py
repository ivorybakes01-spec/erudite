from __future__ import annotations
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from eru.knowledge.stores.memory_core import (
    EpistemicStatus, LongTermMemoryStore, MemoryCore, MemoryDraft,
    MemoryKind, MemoryOrigin, WorkingMemory,
)


def draft(content="Eru is developing the memory architecture.", *,
          kind=MemoryKind.PROJECT, origin=MemoryOrigin.TOLD,
          status=EpistemicStatus.REPORTED, importance=0.8,
          tags=("eru", "memory")):
    return MemoryDraft(kind, content, origin, "user conversation",
                       status, importance, tags)


class LongTermMemoryTests(unittest.TestCase):
    def test_persistence_preserves_provenance_and_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.sqlite"
            with LongTermMemoryStore(path) as store:
                saved = store.add(draft())
            with LongTermMemoryStore(path) as store:
                loaded = store.get(saved.id)
        self.assertEqual(loaded.content, "Eru is developing the memory architecture.")
        self.assertEqual(loaded.kind, MemoryKind.PROJECT)
        self.assertEqual(loaded.origin, MemoryOrigin.TOLD)
        self.assertEqual(loaded.epistemic_status, EpistemicStatus.REPORTED)
        self.assertEqual(loaded.source, "user conversation")
        self.assertEqual(loaded.tags, ("eru", "memory"))

    def test_reported_memory_is_not_promoted_to_observed_truth(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                record = store.add(draft())
        self.assertEqual(record.origin, MemoryOrigin.TOLD)
        self.assertEqual(record.epistemic_status, EpistemicStatus.REPORTED)

    def test_duplicate_ids_do_not_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                store.add(draft("Original."), memory_id="stable")
                with self.assertRaisesRegex(ValueError, "already exists"):
                    store.add(draft("Replacement."), memory_id="stable")
                self.assertEqual(store.get("stable").content, "Original.")

    def test_search_returns_explainable_content_and_tag_matches(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                project = store.add(draft("Eru memory architecture project."))
                store.add(draft("The garden has several plants.",
                                kind=MemoryKind.EXPERIENCE, importance=1.0,
                                tags=("garden",)))
                results = store.search("Eru memory")
        self.assertEqual(results[0].record.id, project.id)
        self.assertEqual(results[0].matched_terms, ("eru", "memory"))
        self.assertEqual(len(results), 1)

    def test_search_filters_by_kind(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                store.add(draft("Eru memory project."))
                goal = store.add(draft("Build a persistent voice interface.",
                                       kind=MemoryKind.GOAL, tags=("voice",)))
                results = store.search("voice", kind=MemoryKind.GOAL)
        self.assertEqual([item.record.id for item in results], [goal.id])

    def test_revision_preserves_identity_origin_source_and_creation_time(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                original = store.add(draft())
                revised = store.revise(original.id, content="Eru is building layered memory.",
                                       importance=0.95, tags=("eru", "architecture"))
        self.assertEqual(revised.id, original.id)
        self.assertEqual(revised.origin, original.origin)
        self.assertEqual(revised.source, original.source)
        self.assertEqual(revised.created_at, original.created_at)
        self.assertEqual(revised.importance, 0.95)

    def test_archive_and_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                record = store.add(draft("Archive this memory."))
                store.archive(record.id)
                self.assertEqual(store.search("archive"), ())
                self.assertTrue(store.get(record.id).archived)
                self.assertFalse(store.restore(record.id).archived)
                self.assertEqual(len(store.search("archive")), 1)

    def test_invalid_importance_and_empty_source_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                with self.assertRaises(ValueError):
                    store.add(draft(importance=1.1))
                with self.assertRaises(ValueError):
                    store.add(MemoryDraft(MemoryKind.NOTE, "A note.",
                                          MemoryOrigin.TOLD, " "))

    def test_related_memory_ids_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                first = store.add(draft("A project memory."))
                second = store.add(MemoryDraft(
                    MemoryKind.EXPERIENCE, "A related project experience.",
                    MemoryOrigin.SELF_RECORDED, "Eru activity log",
                    EpistemicStatus.OBSERVED, 0.7, ("project",), (first.id,)))
        self.assertEqual(second.related_ids, (first.id,))


    def test_memory_evolution_history_preserves_prior_content(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                original = store.add(draft("The project uses a red prototype."))
                revised = store.revise(
                    original.id, content="The project uses a blue prototype.",
                    epistemic_status=EpistemicStatus.ADJUDICATED)
                store.archive(original.id)
                store.restore(original.id)
                events = store.events(original.id)
        self.assertEqual([event.event_type for event in events],
                         ["CREATED", "REVISED", "ARCHIVED", "RESTORED"])
        self.assertEqual(events[0].content_snapshot, "The project uses a red prototype.")
        self.assertEqual(events[0].epistemic_status, EpistemicStatus.REPORTED)
        self.assertEqual(events[1].content_snapshot, "The project uses a blue prototype.")
        self.assertEqual(events[1].epistemic_status, EpistemicStatus.ADJUDICATED)
        self.assertEqual(revised.content, events[1].content_snapshot)

    def test_interrupted_memory_event_write_rolls_back_record(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "memory.sqlite") as store:
                store._connection.execute("""
                    CREATE TRIGGER fail_memory_event BEFORE INSERT ON memory_events
                    BEGIN SELECT RAISE(ABORT, 'simulated interrupted audit write'); END
                """)
                with self.assertRaisesRegex(sqlite3.IntegrityError, "simulated interrupted audit write"):
                    store.add(draft("This record must not be half-commit."))
                self.assertEqual(store.count(), 0)
                self.assertEqual(store._connection.execute(
                    "SELECT COUNT(*) FROM memory_events"
                ).fetchone()[0], 0)

    def test_new_memory_has_one_creation_event(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                record = store.add(draft("A new note."))
                self.assertEqual(len(store.events(record.id)), 1)

    def test_contradictory_accounts_are_preserved_as_separate_memories(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                first = store.add(MemoryDraft(
                    MemoryKind.RELATIONSHIP, "Alex said the meeting was cancelled.",
                    MemoryOrigin.TOLD, "Alex", EpistemicStatus.REPORTED))
                second = store.add(MemoryDraft(
                    MemoryKind.RELATIONSHIP, "Morgan said the meeting was still planned.",
                    MemoryOrigin.TOLD, "Morgan", EpistemicStatus.REPORTED))
                self.assertEqual(store.count(), 2)
        self.assertNotEqual(first.id, second.id)
        self.assertEqual(first.epistemic_status, EpistemicStatus.REPORTED)
        self.assertEqual(second.epistemic_status, EpistemicStatus.REPORTED)

    def test_all_planned_memory_categories_are_valid_record_types(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                records = [
                    store.add(draft(f"Record for {kind.value}.", kind=kind))
                    for kind in MemoryKind
                ]
        self.assertEqual({item.kind for item in records}, set(MemoryKind))


class WorkingMemoryTests(unittest.TestCase):
    def test_capacity_evicts_least_recently_used_entry(self):
        memory = WorkingMemory(capacity=2)
        memory.put(draft("First."), memory_id="first")
        memory.put(draft("Second."), memory_id="second")
        memory.get("first")
        memory.put(draft("Third."), memory_id="third")
        self.assertEqual(memory.ids(), ("first", "third"))
        with self.assertRaises(KeyError):
            memory.get("second")

    def test_working_memory_does_not_persist_implicitly(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                memory = WorkingMemory()
                memory.put(draft("Temporary note."), memory_id="temporary")
                self.assertEqual(store.count(), 0)

    def test_consolidation_requires_rehearsal_threshold(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                memory = WorkingMemory()
                key = memory.put(draft("Important experience."), memory_id="experience")
                memory.rehearse(key)
                with self.assertRaisesRegex(ValueError, "threshold"):
                    memory.consolidate(key, store, minimum_rehearsals=2)
                memory.rehearse(key)
                record = memory.consolidate(key, store, minimum_rehearsals=2)
        self.assertEqual(record.id, key)
        self.assertEqual(record.content, "Important experience.")

    def test_consolidation_preserves_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                memory = WorkingMemory()
                key = memory.put(draft(), memory_id="reported")
                memory.rehearse(key)
                record = memory.consolidate(key, store, minimum_rehearsals=1)
        self.assertEqual(record.origin, MemoryOrigin.TOLD)
        self.assertEqual(record.epistemic_status, EpistemicStatus.REPORTED)

    def test_consolidation_keeps_working_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                memory = WorkingMemory()
                key = memory.put(draft(), memory_id="kept")
                memory.rehearse(key)
                memory.consolidate(key, store, minimum_rehearsals=1)
                self.assertIn(key, memory.ids())
                self.assertEqual(store.count(), 1)


class MemoryCoreTests(unittest.TestCase):
    def test_facade_keeps_working_and_long_term_separate(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "m.sqlite") as store:
                core = MemoryCore(store, working_capacity=3)
                key = core.remember_now(draft(), memory_id="project")
                self.assertEqual(store.count(), 0)
                self.assertEqual(core.recall("Eru memory")[0].record.id, key)
                core.working.rehearse(key)
                core.consolidate(key, minimum_rehearsals=1)
                self.assertEqual(store.count(), 1)
                self.assertEqual(
                    [item.record.id for item in core.recall("Eru memory")], [key]
                )


    def test_supersession_is_explicit_append_only_and_survives_reopen(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.sqlite"
            with LongTermMemoryStore(path) as store:
                old = store.add(draft("The project uses design alpha."), memory_id="old")
                new = store.add(draft(
                    "The project now uses design beta.",
                    origin=MemoryOrigin.USER_CONFIRMED,
                    status=EpistemicStatus.ADJUDICATED,
                ), memory_id="new")
                with self.assertRaises(PermissionError):
                    store.supersede("old", "new", adjudicator="user",
                                    source="review", note="correction", approved=False)
                decision = store.supersede(
                    "old", "new", adjudicator="user", source="direct confirmation",
                    note="The earlier design statement is outdated.", approved=True,
                )
                self.assertEqual(decision.prior_memory_id, "old")
                self.assertEqual(store.get("old").content, old.content)
                self.assertEqual(store.get("new").content, new.content)
                self.assertEqual(store.get("old").epistemic_status, EpistemicStatus.REPORTED)
                self.assertEqual(store.get("new").epistemic_status, EpistemicStatus.ADJUDICATED)
                self.assertEqual(
                    [event.event_type for event in store.events("old")], ["CREATED"]
                )
                self.assertEqual(store.supersession_for("old")[0], decision)
                with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                    store._connection.execute(
                        "UPDATE memory_supersessions SET note='rewritten' WHERE supersession_id=?",
                        (decision.supersession_id,),
                    )
                with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                    store._connection.execute(
                        "DELETE FROM memory_supersessions WHERE supersession_id=?",
                        (decision.supersession_id,),
                    )
                self.assertNotIn("old", {item.id for item in store.list()})
                self.assertIn("old", {item.id for item in store.list(include_superseded=True)})
                self.assertEqual(store.search("design alpha"), ())
                historical = store.search("design alpha", include_superseded=True)
                self.assertEqual([item.record.id for item in historical], ["old"])
            with LongTermMemoryStore(path) as reopened:
                self.assertEqual(reopened.supersession_for("new")[1].supersession_id,
                                 decision.supersession_id)
                self.assertEqual(reopened.get("old").content, "The project uses design alpha.")

    def test_concurrent_reciprocal_supersessions_cannot_create_cycle(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.sqlite"
            with LongTermMemoryStore(path) as setup:
                setup.add(draft("First version."), memory_id="first")
                setup.add(draft("Second version."), memory_id="second")
            barrier = threading.Barrier(2)
            outcomes = []

            def adjudicate(prior, successor):
                with LongTermMemoryStore(path) as store:
                    barrier.wait()
                    try:
                        store.supersede(
                            prior, successor, adjudicator="reviewer", source="race test",
                            note="Competing order", approved=True,
                        )
                        outcomes.append("accepted")
                    except ValueError:
                        outcomes.append("rejected")

            workers = [
                threading.Thread(target=adjudicate, args=("first", "second")),
                threading.Thread(target=adjudicate, args=("second", "first")),
            ]
            for worker in workers:
                worker.start()
            for worker in workers:
                worker.join(timeout=10)
            self.assertTrue(all(not worker.is_alive() for worker in workers))
            self.assertCountEqual(outcomes, ["accepted", "rejected"])
            with LongTermMemoryStore(path) as verify:
                first, second = verify.supersession_for("first")
                self.assertTrue(first is not None or second is not None)
                self.assertEqual(verify._connection.execute(
                    "SELECT COUNT(*) FROM memory_supersessions"
                ).fetchone()[0], 1)

    def test_supersession_requires_active_records(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "memory.sqlite") as store:
                old = store.add(draft("Old active record"), memory_id="old")
                new = store.add(draft("New active record"), memory_id="new")
                store.archive(old.id)
                with self.assertRaises(KeyError):
                    store.supersede(
                        old.id, new.id, adjudicator="user", source="test",
                        note="archived predecessor", approved=True,
                    )
                store.restore(old.id)
                store.archive(new.id)
                with self.assertRaises(KeyError):
                    store.supersede(
                        old.id, new.id, adjudicator="user", source="test",
                        note="archived successor", approved=True,
                    )
                self.assertEqual(store.supersession_for(old.id), (None, None))

    def test_supersession_rejects_cycles_kind_mismatch_and_duplicate_successors(self):
        with tempfile.TemporaryDirectory() as directory:
            with LongTermMemoryStore(Path(directory) / "memory.sqlite") as store:
                for key, kind in (("a", MemoryKind.NOTE), ("b", MemoryKind.NOTE),
                                  ("c", MemoryKind.NOTE), ("goal", MemoryKind.GOAL)):
                    store.add(draft(key, kind=kind), memory_id=key)
                store.supersede("a", "b", adjudicator="user", source="test",
                                note="newer", approved=True)
                with self.assertRaisesRegex(ValueError, "cycle"):
                    store.supersede("b", "a", adjudicator="user", source="test",
                                    note="cycle", approved=True)
                with self.assertRaisesRegex(ValueError, "matching memory kinds"):
                    store.supersede("b", "goal", adjudicator="user", source="test",
                                    note="wrong kind", approved=True)
                with self.assertRaisesRegex(ValueError, "already has"):
                    store.supersede("c", "b", adjudicator="user", source="test",
                                    note="duplicate successor", approved=True)


if __name__ == "__main__":
    unittest.main()
