"""Measurement tests for one-hop relation implication."""

from __future__ import annotations

import unittest

from eru.runtime.discourse import InformationNeed, WorkingContext
from eru.knowledge.graph.inference import DIRECT, INFERRED, UNKNOWN, OneHopInference


class OneHopInferenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.context = WorkingContext()
        self.reasoner = OneHopInference()

    def teach(self, passage: str) -> None:
        self.context.process(passage)

    def test_direct_fact_satisfies_query(self) -> None:
        self.teach("The dog can bark.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BARK")
        )

        self.assertEqual(result.status, DIRECT)
        self.assertEqual(len(result.direct_answers), 1)
        self.assertFalse(result.inferred_answers)

    def test_one_implication_produces_query(self) -> None:
        self.teach("The dog will bark.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BARK")
        )

        self.assertEqual(result.status, INFERRED)
        self.assertEqual(len(result.inferred_answers), 1)
        self.assertEqual(result.inferred_answers[0].conclusion.relation, "CAN")

    def test_source_relation_that_does_not_imply_query_is_rejected(self) -> None:
        self.teach("The dog can bark.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "WILL", "BARK")
        )

        self.assertEqual(result.status, UNKNOWN)
        self.assertFalse(result.inferred_answers)

    def test_wrong_subject_does_not_infer(self) -> None:
        self.teach("The cat will bark.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BARK")
        )

        self.assertEqual(result.status, UNKNOWN)

    def test_wrong_object_does_not_infer(self) -> None:
        self.teach("The dog will run.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BARK")
        )

        self.assertEqual(result.status, UNKNOWN)

    def test_no_source_fact_remains_unknown(self) -> None:
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BARK")
        )

        self.assertEqual(result.status, UNKNOWN)
        self.assertIn("Status: UNKNOWN", result.explain())

    def test_direct_and_inferred_answers_are_both_preserved(self) -> None:
        self.teach("The dog will bark. The dog can bark.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BARK")
        )

        self.assertEqual(result.status, DIRECT)
        self.assertEqual(len(result.direct_answers), 1)
        self.assertEqual(len(result.inferred_answers), 1)

    def test_inferred_answer_preserves_complete_provenance(self) -> None:
        self.teach("The dog will bark.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BARK")
        )
        answer = result.inferred_answers[0]

        self.assertIsNotNone(answer.provenance)
        assert answer.provenance is not None
        self.assertEqual(
            (answer.provenance.source_fact.subject,
             answer.provenance.source_fact.relation,
             answer.provenance.source_fact.obj),
            ("DOG", "WILL", "BARK"),
        )
        self.assertEqual(answer.provenance.inference_rule, "WILL implies CAN")
        self.assertEqual(answer.provenance.conclusion, answer.conclusion)
        self.assertIn("WILL implies CAN", answer.explain())

    def test_direct_and_inferred_paths_keep_distinct_provenance(self) -> None:
        self.teach("The dog will bark. The dog can bark.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BARK")
        )

        direct, inferred = result.answers
        self.assertEqual(direct.conclusion, inferred.conclusion)
        self.assertEqual(direct.status, DIRECT)
        self.assertIsNotNone(direct.direct_evidence)
        self.assertIsNone(direct.provenance)
        self.assertIsNone(inferred.direct_evidence)
        self.assertIsNotNone(inferred.provenance)
        assert inferred.provenance is not None
        self.assertEqual(inferred.provenance.inference_rule, "WILL implies CAN")

    def test_repeated_direct_observations_remain_separate_context_evidence(self) -> None:
        self.teach("The dog can bark. The dog can bark.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BARK")
        )

        self.assertEqual(len(self.context.facts), 2)
        self.assertEqual(len(result.direct_answers), 2)
        self.assertTrue(all(answer.status == DIRECT for answer in result.answers))

    def test_distinct_conclusions_with_same_subject_remain_separate(self) -> None:
        self.teach("The dog can bark. The dog can run.")
        bark = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BARK")
        )
        run = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "RUN")
        )

        self.assertEqual([answer.conclusion.obj for answer in bark.answers], ["BARK"])
        self.assertEqual([answer.conclusion.obj for answer in run.answers], ["RUN"])
        self.assertNotEqual(bark.answers[0].conclusion, run.answers[0].conclusion)

    def test_inference_does_not_mutate_context(self) -> None:
        self.teach("The dog will bark.")
        before = list(self.context.facts)
        self.reasoner.evaluate(self.context, InformationNeed("DOG", "CAN", "BARK"))

        self.assertEqual(self.context.facts, before)

    def test_penta_event_requires_its_component_roles_for_direct_matching(self) -> None:
        self.teach("Alice borrows the book from Carol in the past.")

        triple_query = self.reasoner.evaluate(
            self.context, InformationNeed("ALICE", "BORROW", "BOOK")
        )
        cbit_query = self.reasoner.evaluate(
            self.context,
            InformationNeed(
                "ALICE",
                "BORROW",
                "BOOK",
                fourth_component="CAROL",
                fourth_role="SOURCE",
                modifier="PAST",
            ),
        )

        self.assertEqual(triple_query.status, UNKNOWN)
        self.assertEqual(cbit_query.status, DIRECT)
        self.assertEqual(cbit_query.direct_answers[0].conclusion.size, "PENTA")

    def test_absence_is_unknown_not_false(self) -> None:
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BARK")
        )

        self.assertEqual(result.status, UNKNOWN)
        self.assertNotEqual(result.status, "FALSE")

    def test_is_a_inheritance_combines_two_premises(self) -> None:
        self.teach("A dog is an animal. An animal can breathe.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BREATHE")
        )

        self.assertEqual(result.status, INFERRED)
        self.assertEqual(len(result.inferred_answers), 1)

    def test_missing_second_inheritance_premise_is_unknown(self) -> None:
        self.teach("A dog is an animal.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BREATHE")
        )

        self.assertEqual(result.status, UNKNOWN)

    def test_missing_first_inheritance_premise_is_unknown(self) -> None:
        self.teach("An animal can breathe.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BREATHE")
        )

        self.assertEqual(result.status, UNKNOWN)

    def test_nonmatching_intermediate_concept_blocks_inheritance(self) -> None:
        self.teach("A dog is an animal. A plant can breathe.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BREATHE")
        )

        self.assertEqual(result.status, UNKNOWN)

    def test_inheritance_subject_and_object_mismatches_block_inference(self) -> None:
        self.teach("A cat is an animal. An animal can breathe.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BREATHE")
        )
        self.assertEqual(result.status, UNKNOWN)

        self.context.reset()
        self.teach("A dog is an animal. An animal can run.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BREATHE")
        )
        self.assertEqual(result.status, UNKNOWN)

    def test_direct_and_inherited_answers_coexist(self) -> None:
        self.teach(
            "A dog is an animal. An animal can breathe. "
            "A dog can breathe."
        )
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BREATHE")
        )

        self.assertEqual(len(result.direct_answers), 1)
        self.assertEqual(len(result.inferred_answers), 1)

    def test_multiple_intermediates_produce_separate_explanations(self) -> None:
        self.teach(
            "A dog is an animal. A dog is a mammal. "
            "An animal can breathe. A mammal can breathe."
        )
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BREATHE")
        )

        self.assertEqual(len(result.inferred_answers), 2)
        intermediate_sets = {
            tuple(p.obj for p in answer.provenance.premises[:1])
            for answer in result.inferred_answers
            if answer.provenance is not None
            and answer.provenance.inference_rule == "IS_A inheritance"
        }
        self.assertEqual(intermediate_sets, {("ANIMAL",), ("MAMMAL",)})
        self.assertEqual(
            {
                tuple((p.subject, p.relation, p.obj)
                      for p in answer.provenance.premises)
                for answer in result.inferred_answers
                if answer.provenance is not None
            },
            {
                (("DOG", "IS_A", "ANIMAL"), ("ANIMAL", "CAN", "BREATHE")),
                (("DOG", "IS_A", "MAMMAL"), ("MAMMAL", "CAN", "BREATHE")),
            },
        )

    def test_inheritance_provenance_contains_both_premises_and_rule(self) -> None:
        self.teach("A dog is an animal. An animal can breathe.")
        result = self.reasoner.evaluate(
            self.context, InformationNeed("DOG", "CAN", "BREATHE")
        )
        answer = result.inferred_answers[0]
        assert answer.provenance is not None

        self.assertEqual(len(answer.provenance.premises), 2)
        self.assertEqual(
            [(p.subject, p.relation, p.obj)
             for p in answer.provenance.premises],
            [("DOG", "IS_A", "ANIMAL"), ("ANIMAL", "CAN", "BREATHE")],
        )
        self.assertEqual(answer.provenance.inference_rule, "IS_A inheritance")
        self.assertIn("IS_A inheritance", answer.explain())


if __name__ == "__main__":
    unittest.main()
