"""Focused end-to-end tests for deterministic proof-driven responses."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.retrieval.cold_hot_query import ColdHotProofQuery
from eru.runtime.discourse import InformationNeed
from eru.knowledge.stores.knowledge_store import PersistentKnowledgeStore
from eru.language.parser import Triple
from eru.runtime.response import ResponseKind, ResponseLayer


class ResponseLayerTests(unittest.TestCase):
    def make_layer(self, facts: tuple[Triple, ...] = ()) -> tuple[ResponseLayer, PersistentKnowledgeStore]:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        store = PersistentKnowledgeStore(Path(directory.name) / "knowledge.sqlite")
        store.add_all(facts)
        return ResponseLayer(ColdHotProofQuery(store)), store

    def test_supported_direct_query_produces_answer(self) -> None:
        layer, _ = self.make_layer((Triple("DOG", "CAN", "BARK"),))

        decision = layer.decide("Can a dog bark?")

        self.assertEqual(decision.kind, ResponseKind.ANSWER)
        self.assertEqual(decision.proof_pattern, "DIRECT")
        self.assertIn("dog can bark", layer.respond("Can a dog bark?").lower())

    def test_supported_inference_and_inheritance_produce_answers(self) -> None:
        layer, _ = self.make_layer((
            Triple("DOG", "WILL", "BARK"),
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
        ))

        implication = layer.decide("Can a dog bark?")
        inheritance = layer.decide("Can a dog breathe?")

        self.assertEqual(implication.proof_pattern, "IMPLICATION")
        self.assertEqual(inheritance.proof_pattern, "IS_A_INHERITANCE")
        self.assertEqual(implication.kind, ResponseKind.ANSWER)
        self.assertEqual(inheritance.kind, ResponseKind.ANSWER)

    def test_unknown_query_is_not_negative(self) -> None:
        layer, _ = self.make_layer((Triple("DOG", "IS_A", "ANIMAL"),))

        decision = layer.decide("Can a dog fly?")

        self.assertEqual(decision.kind, ResponseKind.UNKNOWN)
        self.assertEqual(layer.respond("Can a dog fly?"), "I don't know.")

    def test_direct_negative_query_produces_no(self) -> None:
        layer, _ = self.make_layer()

        decision = layer.teach("A dog cannot fly.")

        self.assertEqual(decision.kind, ResponseKind.ACKNOWLEDGE)
        answer = layer.decide("Can a dog fly?")
        self.assertEqual(answer.kind, ResponseKind.CONTRADICTED)
        self.assertEqual(layer.respond("Can a dog fly?"), "No. A dog cannot fly.")

    def test_negative_fact_does_not_create_positive_fact(self) -> None:
        layer, _ = self.make_layer()

        layer.teach("A dog cannot fly.")

        self.assertEqual(
            layer.proof_query.answer(
                InformationNeed("DOG", "CAN", "FLY")
            ).proofs,
            (),
        )

    def test_unsupported_question_is_distinct(self) -> None:
        layer, _ = self.make_layer()

        decision = layer.decide("Why does the dog fly?")

        self.assertEqual(decision.kind, ResponseKind.DONT_UNDERSTAND)
        self.assertEqual(
            layer.respond("Why does the dog fly?"),
            "I don't understand the question yet.",
        )

    def test_inference_explanation_uses_actual_premises(self) -> None:
        layer, _ = self.make_layer((
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
        ))

        decision = layer.decide("Can a dog breathe?")
        response = layer.respond("Can a dog breathe?")

        self.assertEqual(
            decision.explanation,
            (
                Triple("DOG", "IS_A", "ANIMAL"),
                Triple("ANIMAL", "CAN", "BREATHE"),
            ),
        )
        self.assertIn("dog is an animal", response.lower())
        self.assertIn("because a dog is an animal, and an animal can breathe", response.lower())
        self.assertNotIn("dog can fly", response.lower())

    def test_response_does_not_mutate_knowledge(self) -> None:
        layer, store = self.make_layer((
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
        ))
        before = store.count()

        layer.respond("Can a dog breathe?")

        self.assertEqual(store.count(), before)

    def test_repeated_response_does_not_add_facts(self) -> None:
        layer, store = self.make_layer((
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
        ))
        before = store.count()

        first = layer.respond("Can a dog breathe?")
        second = layer.respond("Can a dog breathe?")

        self.assertEqual(first, second)
        self.assertEqual(store.count(), before)

    def test_direct_and_inferred_answers_are_distinguishable(self) -> None:
        direct, _ = self.make_layer((Triple("DOG", "CAN", "BREATHE"),))
        inferred, _ = self.make_layer((
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
        ))

        self.assertEqual(direct.decide("Can a dog breathe?").proof_pattern, "DIRECT")
        self.assertEqual(
            inferred.decide("Can a dog breathe?").proof_pattern,
            "IS_A_INHERITANCE",
        )

    def test_statement_path_acknowledges_and_stores(self) -> None:
        layer, store = self.make_layer()

        decision = layer.teach("A dog is an animal.")

        self.assertEqual(decision.kind, ResponseKind.ACKNOWLEDGE)
        self.assertEqual(layer.acknowledge("A dog is an animal."), "Okay. A dog is an animal.")
        self.assertEqual(store.count(), 1)

    def test_end_to_end_demonstration(self) -> None:
        layer, _ = self.make_layer((
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
        ))

        response = layer.respond("Can a dog breathe?")

        self.assertIn("Yes.", response)
        self.assertIn("dog can breathe", response.lower())
        self.assertIn("dog is an animal", response.lower())
        self.assertIn("animal can breathe", response.lower())

    def test_is_question_uses_the_same_query_boundary(self) -> None:
        layer, _ = self.make_layer((Triple("DOG", "IS_A", "ANIMAL"),))

        decision = layer.decide("Is a dog an animal?")

        self.assertEqual(decision.kind, ResponseKind.ANSWER)
        self.assertIn("dog is an animal", layer.respond("Is a dog an animal?").lower())


if __name__ == "__main__":
    unittest.main()
