"""End-to-end persistent-store, cache, and proof evaluation tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.retrieval.cold_hot_query import ColdHotProofQuery, SUPPORTED
from eru.runtime.discourse import InformationNeed
from eru.knowledge.stores.knowledge_store import PersistentKnowledgeStore, WorkingMemoryCache
from eru.language.parser import Triple


class ColdHotQueryTests(unittest.TestCase):
    def test_repeated_queries_and_writes_preserve_proof_semantics(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with PersistentKnowledgeStore(Path(directory) / "knowledge.sqlite") as store:
                store.add_all([
                    Triple("DOG", "IS_A", "ANIMAL"),
                    Triple("ANIMAL", "CAN", "BREATHE"),
                ])
                query = ColdHotProofQuery(store, WorkingMemoryCache())
                need = InformationNeed("DOG", "CAN", "BREATHE")

                first = query.answer(need)
                second = query.answer(need)
                self.assertEqual(first.state, SUPPORTED)
                self.assertEqual(len(first.proofs), 1)
                self.assertEqual(second.proofs, first.proofs)
                self.assertGreater(first.trace.cold_lookups, 0)
                self.assertEqual(second.trace.cold_lookups, 0)
                self.assertGreater(second.trace.cache_hits, 0)

                store.add(Triple("CAT", "CAN", "SLEEP"))
                third = query.answer(need)
                self.assertEqual(third.proofs, first.proofs)
                self.assertEqual(third.trace.cold_lookups, 0)

                store.add(Triple("DOG", "CAN", "BREATHE"))
                fourth = query.answer(need)
                self.assertEqual(fourth.state, SUPPORTED)
                self.assertEqual(len(fourth.proofs), 2)
                self.assertGreater(fourth.trace.cold_lookups, 0)
                self.assertEqual(fourth.trace.materialized_facts, 3)

    def test_unknown_query_has_trace_without_false_answer(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with PersistentKnowledgeStore(Path(directory) / "knowledge.sqlite") as store:
                store.add(Triple("DOG", "IS_A", "ANIMAL"))
                result = ColdHotProofQuery(store).answer(
                    InformationNeed("DOG", "CAN", "BREATHE")
                )

                self.assertEqual(result.state, "UNKNOWN")
                self.assertEqual(result.proofs, ())
                self.assertGreaterEqual(result.trace.cold_lookups, 1)


if __name__ == "__main__":
    unittest.main()
