"""Synthetic cold-store and working-memory boundary tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.knowledge.stores.knowledge_store import PersistentKnowledgeStore, WorkingMemoryCache
from eru.language.parser import Triple


class KnowledgeStoreTests(unittest.TestCase):
    def test_facts_survive_store_reopen(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "knowledge.sqlite"
            with PersistentKnowledgeStore(path) as store:
                store.add(Triple("DOG", "IS_A", "ANIMAL"))
            with PersistentKnowledgeStore(path) as reopened:
                self.assertEqual(
                    reopened.lookup("DOG", "IS_A", "ANIMAL"),
                    (Triple("DOG", "IS_A", "ANIMAL"),),
                )

    def test_duplicate_facts_have_one_persistent_identity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with PersistentKnowledgeStore(Path(directory) / "knowledge.sqlite") as store:
                store.add_all([
                    Triple("DOG", "CAN", "BREATHE"),
                    Triple("DOG", "CAN", "BREATHE"),
                ])
                self.assertEqual(store.count(), 1)

    def test_lookup_materializes_only_matching_rows(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with PersistentKnowledgeStore(Path(directory) / "knowledge.sqlite") as store:
                store.add_all([
                    Triple("DOG", "IS_A", "ANIMAL"),
                    Triple("CAT", "IS_A", "ANIMAL"),
                    Triple("ANIMAL", "CAN", "BREATHE"),
                ])
                self.assertEqual(
                    store.lookup("DOG", "IS_A", None),
                    (Triple("DOG", "IS_A", "ANIMAL"),),
                )

    def test_cache_hit_avoids_repeated_cold_lookup(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with PersistentKnowledgeStore(Path(directory) / "knowledge.sqlite") as store:
                store.add(Triple("ANIMAL", "CAN", "BREATHE"))
                cache = WorkingMemoryCache()
                first = cache.lookup(store, "ANIMAL", "CAN", "BREATHE")
                second = cache.lookup(store, "ANIMAL", "CAN", "BREATHE")
                self.assertEqual(first, second)
                self.assertEqual(store.cold_lookup_count, 1)
                self.assertEqual(cache.cache_hits, 1)
                self.assertEqual(cache.cache_misses, 1)

    def test_clearing_cache_does_not_change_persistent_knowledge(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with PersistentKnowledgeStore(Path(directory) / "knowledge.sqlite") as store:
                fact = Triple("DOG", "IS_A", "ANIMAL")
                store.add(fact)
                cache = WorkingMemoryCache()
                cache.lookup(store, "DOG", "IS_A", "ANIMAL")
                cache.clear()
                self.assertEqual(len(cache), 0)
                self.assertEqual(store.count(), 1)
                self.assertEqual(store.lookup("DOG", "IS_A", "ANIMAL"), (fact,))

    def test_matching_write_invalidates_cached_query(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with PersistentKnowledgeStore(Path(directory) / "knowledge.sqlite") as store:
                cache = WorkingMemoryCache()
                cache.lookup(store, "DOG", "CAN", None)
                store.add(Triple("DOG", "CAN", "RUN"))

                self.assertEqual(
                    cache.lookup(store, "DOG", "CAN", None),
                    (Triple("DOG", "CAN", "RUN"),),
                )
                self.assertEqual(store.cold_lookup_count, 2)

    def test_unrelated_write_preserves_cached_query(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with PersistentKnowledgeStore(Path(directory) / "knowledge.sqlite") as store:
                fact = Triple("DOG", "CAN", "RUN")
                store.add(fact)
                cache = WorkingMemoryCache()
                cache.lookup(store, "DOG", "CAN", None)
                store.add(Triple("CAT", "CAN", "SLEEP"))

                self.assertEqual(cache.lookup(store, "DOG", "CAN", None), (fact,))
                self.assertEqual(store.cold_lookup_count, 1)
                self.assertEqual(cache.cache_hits, 1)

    def test_reopened_store_invalidates_previous_cache_identity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "knowledge.sqlite"
            cache = WorkingMemoryCache()
            with PersistentKnowledgeStore(path) as store:
                store.add(Triple("DOG", "CAN", "RUN"))
                cache.lookup(store, "DOG", "CAN", None)
            with PersistentKnowledgeStore(path) as reopened:
                cache.lookup(reopened, "DOG", "CAN", None)
                self.assertEqual(reopened.cold_lookup_count, 1)
                self.assertEqual(cache.cache_misses, 2)


if __name__ == "__main__":
    unittest.main()
