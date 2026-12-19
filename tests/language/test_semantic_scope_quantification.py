"""Tests that clause composition preserves proposition scope and quantification."""

from __future__ import annotations

import unittest

from eru.language.parser import Triple
from eru.semantics.semantic import (
    Proposition,
    SemanticPolarity,
    SemanticQuantification,
    SemanticScope,
    SemanticStatus,
    parse_semantic,
    proposition_from_triple,
)


class SemanticScopeAndQuantificationTests(unittest.TestCase):
    examples = (
        (
            "Bob is a bee.",
            "IS_A",
            "BOB",
            "BEE",
            SemanticPolarity.POSITIVE,
            SemanticScope.INDIVIDUAL,
            SemanticQuantification.NONE,
        ),
        (
            "Bob is not a bee.",
            "IS_A",
            "BOB",
            "BEE",
            SemanticPolarity.NEGATIVE,
            SemanticScope.INDIVIDUAL,
            SemanticQuantification.NONE,
        ),
        (
            "Bob can fly.",
            "CAN",
            "BOB",
            "FLY",
            SemanticPolarity.POSITIVE,
            SemanticScope.INDIVIDUAL,
            SemanticQuantification.NONE,
        ),
        (
            "Bees can fly.",
            "CAN",
            "BEE",
            "FLY",
            SemanticPolarity.POSITIVE,
            SemanticScope.KIND,
            SemanticQuantification.GENERIC,
        ),
        (
            "Every bee is an animal.",
            "IS_A",
            "BEE",
            "ANIMAL",
            SemanticPolarity.POSITIVE,
            SemanticScope.KIND,
            SemanticQuantification.EVERY,
        ),
        (
            "Some bees are yellow.",
            "HAS_PROPERTY",
            "BEE",
            "YELLOW",
            SemanticPolarity.POSITIVE,
            SemanticScope.KIND,
            SemanticQuantification.SOME,
        ),
        (
            "No bees are yellow.",
            "HAS_PROPERTY",
            "BEE",
            "YELLOW",
            SemanticPolarity.POSITIVE,
            SemanticScope.KIND,
            SemanticQuantification.NO,
        ),
    )

    def test_seven_acceptance_sentences_keep_canonical_semantics(self) -> None:
        for (
            sentence,
            relation,
            subject,
            object_,
            polarity,
            scope,
            quantification,
        ) in self.examples:
            with self.subTest(sentence=sentence):
                result = parse_semantic(sentence)

                self.assertEqual(result.status, SemanticStatus.UNDERSTOOD)
                self.assertIsInstance(result.meaning, Proposition)
                proposition = result.meaning
                self.assertEqual(proposition.relation, relation)
                self.assertEqual(proposition.subject.name, subject)
                self.assertEqual(proposition.object.name, object_)
                self.assertEqual(proposition.polarity, polarity)
                self.assertEqual(proposition.scope, scope)
                self.assertEqual(proposition.quantification, quantification)

    def test_quantifiers_are_not_folded_into_subject_identity(self) -> None:
        for sentence in (
            "Every bee is an animal.",
            "Some bees are yellow.",
            "No bees are yellow.",
        ):
            with self.subTest(sentence=sentence):
                proposition = parse_semantic(sentence).meaning
                self.assertIsInstance(proposition, Proposition)
                self.assertEqual(proposition.subject.name, "BEE")

    def test_triple_only_proposition_keeps_scope_and_quantification_unresolved(self) -> None:
        proposition = proposition_from_triple(Triple("BEE", "CAN", "FLY"))
        self.assertEqual(proposition.polarity, SemanticPolarity.POSITIVE)
        self.assertEqual(proposition.scope, SemanticScope.UNRESOLVED)
        self.assertEqual(
            proposition.quantification,
            SemanticQuantification.UNRESOLVED,
        )


if __name__ == "__main__":
    unittest.main()
