"""Focused tests for explicit semantic negation and persistence."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.knowledge.stores.knowledge_store import PersistentKnowledgeStore
from eru.language.parser import Triple
from eru.retrieval.cold_hot_query import ColdHotProofQuery, CONTRADICTED
from eru.runtime.discourse import InformationNeed
from eru.semantics.semantic import Negation, SemanticStatus, parse_semantic, semantic_to_dict
from eru.semantics.semantic_extraction import EXTRACTABLE_NEGATION, SemanticExtractor


class SemanticNegationTests(unittest.TestCase):
    def test_negation_is_compositional_and_serializable(self) -> None:
        result = parse_semantic("A dog cannot fly.")

        self.assertIsInstance(result.meaning, Negation)
        self.assertEqual(result.status, SemanticStatus.UNDERSTOOD)
        self.assertEqual(
            semantic_to_dict(result)["meaning"]["content"]["relation"],
            "CAN",
        )

        extraction = SemanticExtractor().extract(result)[0]
        self.assertEqual(extraction.triple, Triple("DOG", "CAN", "FLY"))
        self.assertEqual(extraction.disposition, EXTRACTABLE_NEGATION)
        self.assertTrue(extraction.negative)

    def test_unrecognized_multiword_do_negation_is_not_forced_into_a_triple(self) -> None:
        result = parse_semantic("John does not own the car.")

        self.assertNotIsInstance(result.meaning, Negation)
        self.assertNotEqual(result.status, SemanticStatus.UNDERSTOOD)

    def test_negative_facts_persist_across_reopen(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "knowledge.sqlite"
            with PersistentKnowledgeStore(path) as store:
                store.add_negative(Triple("DOG", "CAN", "FLY"))
                self.assertEqual(store.negative_count(), 1)
            with PersistentKnowledgeStore(path) as reopened:
                self.assertEqual(
                    reopened.lookup_negative("DOG", "CAN", "FLY"),
                    (Triple("DOG", "CAN", "FLY"),),
                )

    def test_supported_positive_and_negative_facts_are_distinct(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with PersistentKnowledgeStore(Path(directory) / "knowledge.sqlite") as store:
                store.add(Triple("DOG", "CAN", "BARK"))
                store.add_negative(Triple("DOG", "CAN", "FLY"))
                self.assertEqual(store.lookup("DOG", "CAN", "BARK"), (
                    Triple("DOG", "CAN", "BARK"),
                ))
                self.assertEqual(store.lookup("DOG", "CAN", "FLY"), ())
                self.assertEqual(store.lookup_negative("DOG", "CAN", "FLY"), (
                    Triple("DOG", "CAN", "FLY"),
                ))

    def test_negative_knowledge_is_not_reversed_by_inheritance(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with PersistentKnowledgeStore(Path(directory) / "knowledge.sqlite") as store:
                store.add(Triple("DOG", "IS_A", "MAMMAL"))
                store.add_negative(Triple("MAMMAL", "CAN", "FLY"))
                answer = ColdHotProofQuery(store).answer(
                    InformationNeed("DOG", "CAN", "FLY")
                )
                self.assertNotEqual(answer.state, CONTRADICTED)


if __name__ == "__main__":
    unittest.main()
