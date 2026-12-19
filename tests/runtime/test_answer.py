"""Tests for answer-state and evidence-path aggregation."""

from __future__ import annotations

import unittest

from eru.runtime.answer import AnswerLayer, SUPPORTED
from eru.runtime.discourse import InformationNeed, WorkingContext
from eru.knowledge.graph.inference import DIRECT, INFERRED, UNKNOWN


class AnswerLayerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.context = WorkingContext()
        self.answers = AnswerLayer()

    def teach(self, passage: str) -> None:
        self.context.process(passage)

    def ask(self, subject: str, relation: str, obj: str):
        return self.answers.evaluate(
            self.context, InformationNeed(subject, relation, obj)
        )

    def test_direct_evidence_produces_supported(self) -> None:
        self.teach("The dog can bark.")
        answer = self.ask("DOG", "CAN", "BARK")

        self.assertEqual(answer.state, SUPPORTED)
        self.assertEqual(len(answer.conclusions), 1)
        self.assertEqual([item.kind for item in answer.evidence], [DIRECT])

    def test_one_hop_inference_produces_supported(self) -> None:
        self.teach("The dog will bark.")
        answer = self.ask("DOG", "CAN", "BARK")

        self.assertEqual(answer.state, SUPPORTED)
        self.assertEqual([item.kind for item in answer.evidence], [INFERRED])
        self.assertEqual(
            answer.evidence[0].provenance.inference_rule,
            "WILL implies CAN",
        )

    def test_two_premise_inference_produces_supported(self) -> None:
        self.teach("A dog is an animal. An animal can breathe.")
        answer = self.ask("DOG", "CAN", "BREATHE")

        self.assertEqual(answer.state, SUPPORTED)
        self.assertEqual(len(answer.evidence), 1)
        self.assertEqual(len(answer.evidence[0].provenance.premises), 2)

    def test_multiple_inference_paths_group_under_one_conclusion(self) -> None:
        self.teach(
            "A dog is an animal. A dog is a mammal. "
            "An animal can breathe. A mammal can breathe."
        )
        answer = self.ask("DOG", "CAN", "BREATHE")

        self.assertEqual(len(answer.conclusions), 1)
        self.assertEqual(len(answer.conclusions[0].inferred_evidence), 2)
        self.assertEqual(len(answer.evidence), 2)

    def test_direct_and_inferred_evidence_group_under_one_conclusion(self) -> None:
        self.teach(
            "A dog is an animal. An animal can breathe. "
            "A dog can breathe."
        )
        answer = self.ask("DOG", "CAN", "BREATHE")

        self.assertEqual(len(answer.conclusions), 1)
        self.assertEqual(
            {item.kind for item in answer.evidence},
            {DIRECT, INFERRED},
        )

    def test_different_conclusions_remain_separate(self) -> None:
        self.teach("The dog can bark. The dog can run.")
        answer_bark = self.ask("DOG", "CAN", "BARK")
        answer_run = self.ask("DOG", "CAN", "RUN")

        self.assertEqual(len(answer_bark.conclusions), 1)
        self.assertEqual(len(answer_run.conclusions), 1)
        self.assertNotEqual(
            answer_bark.conclusions[0].conclusion,
            answer_run.conclusions[0].conclusion,
        )

    def test_no_evidence_is_unknown_not_false(self) -> None:
        answer = self.ask("DOG", "NEEDS", "WATER")

        self.assertEqual(answer.state, UNKNOWN)
        self.assertFalse(answer.supported)
        self.assertEqual(answer.conclusions, [])
        self.assertNotEqual(answer.state, "FALSE")

    def test_non_satisfying_retrieved_facts_do_not_support_answer(self) -> None:
        self.teach("The dog is hungry. The cat can run.")
        answer = self.ask("DOG", "CAN", "BARK")

        self.assertEqual(answer.state, UNKNOWN)
        self.assertEqual(answer.evidence, [])

    def test_answer_aggregation_does_not_mutate_context(self) -> None:
        self.teach("The dog will bark.")
        before = list(self.context.facts)
        self.ask("DOG", "CAN", "BARK")

        self.assertEqual(self.context.facts, before)

    def test_query_is_preserved(self) -> None:
        query = InformationNeed("DOG", "CAN", "BARK")
        self.teach("The dog can bark.")
        answer = self.answers.evaluate(self.context, query)

        self.assertEqual(answer.query, query)
        self.assertIn("SUPPORTED", answer.explain())


if __name__ == "__main__":
    unittest.main()
