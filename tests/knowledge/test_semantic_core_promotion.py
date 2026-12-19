"""Integration tests for language interpretation promotion into SemanticCore."""

from __future__ import annotations

import unittest

from eru.semantics.semantic import (
    SemanticQuantification,
    SemanticScope,
    SemanticStatus,
    parse_semantic,
)
from eru.knowledge.core.semantic_core import (
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
    SemanticCore,
)
from eru.adapters.semantic_core_adapter import SemanticCorePromoter


class SemanticCorePromotionTests(unittest.TestCase):
    examples = (
        (
            "Bob is a bee.",
            "IS_A",
            "BOB",
            "BEE",
            Polarity.POSITIVE,
            Scope.INDIVIDUAL,
            Quantification.NONE,
            {"INSTANCE": "BOB", "KIND": "BEE"},
        ),
        (
            "Bob is not a bee.",
            "IS_A",
            "BOB",
            "BEE",
            Polarity.NEGATIVE,
            Scope.INDIVIDUAL,
            Quantification.NONE,
            {"INSTANCE": "BOB", "KIND": "BEE"},
        ),
        (
            "Bob can fly.",
            "CAN",
            "BOB",
            "FLY",
            Polarity.POSITIVE,
            Scope.INDIVIDUAL,
            Quantification.NONE,
            {"SUBJECT": "BOB", "ACTION": "FLY"},
        ),
        (
            "Bees can fly.",
            "CAN",
            "BEE",
            "FLY",
            Polarity.POSITIVE,
            Scope.KIND,
            Quantification.GENERIC,
            {"SUBJECT": "BEE", "ACTION": "FLY"},
        ),
        (
            "Every bee is an animal.",
            "IS_A",
            "BEE",
            "ANIMAL",
            Polarity.POSITIVE,
            Scope.KIND,
            Quantification.EVERY,
            {"SUBJECT": "BEE", "OBJECT": "ANIMAL"},
        ),
        (
            "Some bees are yellow.",
            "HAS_PROPERTY",
            "BEE",
            "YELLOW",
            Polarity.POSITIVE,
            Scope.KIND,
            Quantification.SOME,
            {"SUBJECT": "BEE", "PROPERTY": "YELLOW"},
        ),
        (
            "No bees are yellow.",
            "HAS_PROPERTY",
            "BEE",
            "YELLOW",
            Polarity.POSITIVE,
            Scope.KIND,
            Quantification.NO,
            {"SUBJECT": "BEE", "PROPERTY": "YELLOW"},
        ),
    )

    def setUp(self) -> None:
        self.core = SemanticCore()
        self.promoter = SemanticCorePromoter(self.core)

    def test_all_seven_interpretations_promote_into_core_state(self) -> None:
        results = []
        for example in self.examples:
            text = example[0]
            with self.subTest(text=text):
                result = self.promoter.promote_text(text)
                self.assertTrue(result.promoted, result.failure)
                self.assertIsNotNone(result.proposition)
                self.assertIsNotNone(result.evidence)
                results.append(result)

                proposition = result.proposition
                predicate, subject, object_, polarity, scope, quantification, roles = example[1:]
                self.assertEqual(proposition.predicate, predicate)
                self.assertEqual(proposition.polarity, polarity)
                self.assertEqual(proposition.scope, scope)
                self.assertEqual(proposition.quantification, quantification)
                self.assertEqual(
                    {
                        argument.role: self.core.get_concept(argument.referent).label
                        for argument in proposition.arguments
                    },
                    roles,
                )
                self.assertEqual(
                    {concept.concept.label for concept in result.concepts},
                    {subject, object_},
                )

                evidence = result.evidence
                self.assertEqual(evidence.proposition_id, proposition.id)
                self.assertEqual(evidence.source, "user_input")
                self.assertEqual(evidence.content, text)
                self.assertEqual(evidence.stance, EvidenceStance.SUPPORTS)
                self.assertIn(evidence, self.core.evidence_for(proposition.id))

        self.assertEqual(len(self.core.propositions()), len(self.examples))
        self.assertEqual(
            {concept.label for concept in self.core.concepts()},
            {"BOB", "BEE", "FLY", "ANIMAL", "YELLOW"},
        )
        bob_ids = {
            concept.concept.id
            for result in results
            for concept in result.concepts
            if concept.concept.label == "BOB"
        }
        bee_ids = {
            concept.concept.id
            for result in results
            for concept in result.concepts
            if concept.concept.label == "BEE"
        }
        self.assertEqual(len(bob_ids), 1)
        self.assertEqual(len(bee_ids), 1)

    def test_negative_proposition_uses_polarity_not_a_new_predicate(self) -> None:
        positive = self.promoter.promote_text("Bob is a bee.").proposition
        negative = self.promoter.promote_text("Bob is not a bee.").proposition

        self.assertEqual(positive.predicate, "IS_A")
        self.assertEqual(negative.predicate, "IS_A")
        self.assertEqual(positive.polarity, Polarity.POSITIVE)
        self.assertEqual(negative.polarity, Polarity.NEGATIVE)
        self.assertEqual(
            [(item.predicate, item.polarity) for item in self.core.propositions()],
            [("IS_A", Polarity.POSITIVE), ("IS_A", Polarity.NEGATIVE)],
        )

    def test_repromotion_reuses_concepts_and_proposition_but_records_input(self) -> None:
        first = self.promoter.promote_text("Bob is a bee.")
        second = self.promoter.promote_text("Bob is a bee.")

        self.assertEqual(first.proposition.id, second.proposition.id)
        self.assertTrue(first.proposition_created)
        self.assertFalse(second.proposition_created)
        self.assertEqual(
            {item.concept.id for item in second.concepts},
            {item.concept.id for item in first.concepts},
        )
        self.assertTrue(all(not item.created for item in second.concepts))
        self.assertEqual(len(self.core.concepts()), 2)
        self.assertEqual(len(self.core.propositions()), 1)
        self.assertEqual(len(self.core.evidence_for(first.proposition.id)), 2)

    def test_unresolved_interpretation_does_not_create_core_objects(self) -> None:
        result = self.promoter.promote_text("The blue one.")

        self.assertFalse(result.promoted)
        self.assertIsNotNone(result.failure)
        self.assertIsNone(result.proposition)
        self.assertIsNone(result.evidence)
        self.assertEqual(result.concepts, ())
        self.assertEqual(self.core.concepts(), ())
        self.assertEqual(self.core.propositions(), ())

    def test_unresolved_proposition_fields_are_not_promoted(self) -> None:
        interpretation = parse_semantic("Bob can fly.")
        meaning = interpretation.meaning
        unresolved = type(meaning)(
            meaning.subject,
            meaning.relation,
            meaning.object,
            meaning.status,
            meaning.polarity,
            SemanticScope.UNRESOLVED,
            SemanticQuantification.NONE,
        )
        result = self.promoter.promote(
            type(interpretation)(SemanticStatus.UNDERSTOOD, unresolved),
            source_text="Bob can fly.",
        )

        self.assertFalse(result.promoted)
        self.assertIn("scope is unresolved", result.failure)
        self.assertEqual(self.core.concepts(), ())
        self.assertEqual(self.core.propositions(), ())


if __name__ == "__main__":
    unittest.main()
