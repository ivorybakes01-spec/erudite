"""Working-memory pressure experiment over a large synthetic cold corpus."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.retrieval.cold_hot_query import ColdHotProofQuery, SUPPORTED
from eru.runtime.discourse import InformationNeed
from eru.knowledge.stores.knowledge_store import PersistentKnowledgeStore, WorkingMemoryCache
from eru.language.parser import Triple


class WorkingMemoryPressureTests(unittest.TestCase):
    def test_large_corpus_does_not_fill_working_memory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with PersistentKnowledgeStore(Path(directory) / "knowledge.sqlite") as store:
                store.add_all([
                    Triple("DOG", "IS_A", "ANIMAL"),
                    Triple("ANIMAL", "CAN", "BREATHE"),
                    Triple("CAT", "CAN", "SEE"),
                    Triple("HORSE", "CAN", "RUN"),
                    Triple("DOG", "CAN", "BARK"),
                ])
                store.add_all(
                    Triple(f"ENTITY_{index}", "HAS_PROPERTY", "NOISE")
                    for index in range(99_995)
                )
                cache = WorkingMemoryCache()
                query = ColdHotProofQuery(store, cache)
                needs = [
                    InformationNeed("DOG", "CAN", "BREATHE"),
                    InformationNeed("CAT", "CAN", "SEE"),
                    InformationNeed("HORSE", "CAN", "RUN"),
                    InformationNeed("DOG", "CAN", "BARK"),
                ]

                results = [query.answer(need) for need in needs]

                self.assertEqual(store.count(), 100_000)
                self.assertTrue(all(result.state == SUPPORTED for result in results))
                total_cold_lookups = sum(
                    result.trace.cold_lookups for result in results
                )
                self.assertGreater(total_cold_lookups, 0)
                self.assertLess(total_cold_lookups, 20)
                self.assertLess(cache.cached_fact_count, 20)
                self.assertLess(len(cache), 10)
                self.assertEqual(
                    sum(result.trace.materialized_facts for result in results),
                    5,
                )

                repeated = query.answer(needs[0])
                self.assertEqual(repeated.trace.cold_lookups, 0)
                self.assertGreater(repeated.trace.cache_hits, 0)
                self.assertLess(cache.cached_fact_count, 20)


if __name__ == "__main__":
    unittest.main()
