"""Tests for conservative comparison of composed semantic readings."""

from __future__ import annotations

import unittest
from dataclasses import dataclass

from eru.language.morphology import MorphologyLearner
from eru.language.parser import Triple
from eru.language.sal import SAL
from eru.semantics.semantic import (
    Entity,
    SemanticResult,
    SemanticStatus,
)
from eru.semantics.semantic_composer import SemanticComposer
from eru.semantics.semantic_comparison import (
    ComparisonClassification,
    CorrespondenceLevel,
    EquivalenceLevel,
    SemanticComparator,
    SimilarityLevel,
    StructuralComparison,
)
from eru.semantics.semantic_extraction import SemanticExtractor


@dataclass
class AlignmentFixture:
    span_a: tuple[str, ...]
    span_b: tuple[str, ...]
    supporting: int = 1
    contradicting: int = 0
    linked_relation: str | None = None


class SemanticComparisonTests(unittest.TestCase):
    def setUp(self) -> None:
        self.composer = SemanticComposer()
        self.comparator = SemanticComparator()

    def compare_text(self, left: str, right: str):
        return self.comparator.compare(
            self.composer.compose_text(left),
            self.composer.compose_text(right),
        )

    def test_parser_normalization_establishes_same_compositional_proposition(self) -> None:
        result = self.compare_text("The dog is an animal.", "A dog is an animal.")

        self.assertEqual(result.classification, ComparisonClassification.EQUIVALENT)
        self.assertEqual(result.equivalence, EquivalenceLevel.ESTABLISHED)
        self.assertEqual(result.structural, StructuralComparison.UNKNOWN)
        self.assertIn("all normalized readings match", " ".join(result.evidence))
        self.assertEqual(result.contradiction, "UNKNOWN")

    def test_sal_learned_modal_alias_is_possible_not_unconditionally_equivalent(self) -> None:
        sal = SAL()
        alignments = sal.learn_equivalence("Dogs can bark.", "Dogs are able to bark.")
        result = self.comparator.compare(
            self.composer.compose_text("Dogs can bark."),
            self.composer.compose_text("Dogs are able to bark."),
            alignments=alignments,
        )

        self.assertEqual(result.relation_correspondence, CorrespondenceLevel.POSSIBLE)
        self.assertEqual(result.equivalence, EquivalenceLevel.PROVISIONAL)
        self.assertEqual(result.classification, ComparisonClassification.PROVISIONAL)

    def test_modifier_change_is_structurally_and_semantically_similar_not_equivalent(self) -> None:
        result = self.compare_text("red car", "blue car")

        self.assertEqual(result.structural, StructuralComparison.IDENTICAL)
        self.assertEqual(result.semantic_similarity, SimilarityLevel.HIGH)
        self.assertEqual(result.classification, ComparisonClassification.SIMILAR)
        self.assertEqual(result.equivalence, EquivalenceLevel.UNKNOWN)
        self.assertEqual(len(result.matches), 4)

    def test_property_propositions_remain_comparable_without_being_equal(self) -> None:
        result = self.compare_text("the car is red", "the car is blue")

        self.assertEqual(result.structural, StructuralComparison.IDENTICAL)
        self.assertEqual(result.semantic_similarity, SimilarityLevel.HIGH)
        self.assertEqual(result.classification, ComparisonClassification.SIMILAR)
        self.assertEqual(result.equivalence, EquivalenceLevel.UNKNOWN)

    def test_possessor_and_of_phrase_are_possible_not_established_correspondence(self) -> None:
        result = self.compare_text("John's car", "the car of John")

        self.assertEqual(result.relation_correspondence, CorrespondenceLevel.POSSIBLE)
        self.assertEqual(result.classification, ComparisonClassification.SIMILAR)
        self.assertEqual(result.equivalence, EquivalenceLevel.UNKNOWN)
        self.assertTrue(any("OF is not defined as possession" in line for line in result.evidence))

    def test_distinct_explicit_relations_are_not_collapsed(self) -> None:
        result = self.compare_text("the dog near the house", "the dog of the house")

        self.assertEqual(result.relation_correspondence, CorrespondenceLevel.DIFFERENT)
        self.assertEqual(result.semantic_similarity, SimilarityLevel.LOW)
        self.assertEqual(result.classification, ComparisonClassification.DIFFERENT)
        self.assertEqual(result.contradiction, "UNKNOWN")

    def test_relation_closeness_is_not_treated_as_equivalence(self) -> None:
        left = self.composer.compose_triple(Triple("DOG", "CAN", "RUN"))
        right = self.composer.compose_triple(Triple("DOG", "WILL", "RUN"))

        result = self.comparator.compare(left, right)

        self.assertEqual(result.relation_correspondence, CorrespondenceLevel.POSSIBLE)
        self.assertEqual(result.equivalence, EquivalenceLevel.UNKNOWN)
        self.assertTrue(any("not implication or equivalence" in line for line in result.evidence))

    def test_unfamiliar_vocabulary_is_kept_as_comparable_structure(self) -> None:
        result = self.compare_text("the blue zorp", "the green zorp")

        self.assertEqual(result.structural, StructuralComparison.IDENTICAL)
        self.assertEqual(result.semantic_similarity, SimilarityLevel.HIGH)
        self.assertEqual(result.equivalence, EquivalenceLevel.UNKNOWN)
        self.assertTrue(result.normalized_left)
        self.assertTrue(any("ZORP" in symbols for symbols in map(_symbol_string, result.normalized_left)))

    def test_ambiguous_readings_are_all_retained(self) -> None:
        left = self.composer.compose_text("red car")
        right = self.composer.compose_text("blue car")

        result = self.comparator.compare(left, right)

        self.assertEqual(len(result.normalized_left), 2)
        self.assertEqual(len(result.normalized_right), 2)
        self.assertEqual(len(result.matches), 4)
        self.assertEqual(result.equivalence, EquivalenceLevel.UNKNOWN)

    def test_incomplete_input_cannot_be_reported_equivalent(self) -> None:
        result = self.compare_text("because it was raining", "because it was raining")

        self.assertEqual(result.left_status, SemanticStatus.INCOMPLETE.value)
        self.assertEqual(result.equivalence, EquivalenceLevel.UNKNOWN)
        self.assertNotEqual(result.classification, ComparisonClassification.EQUIVALENT)

    def test_observed_morphology_is_provisional_evidence_only(self) -> None:
        morphology = MorphologyLearner()
        morphology.observe_pair("run", "running")
        left = SemanticResult(SemanticStatus.UNDERSTOOD, Entity("RUN"))
        right = SemanticResult(SemanticStatus.UNDERSTOOD, Entity("RUNNING"))

        result = self.comparator.compare(left, right, morphology=morphology)

        self.assertEqual(result.equivalence, EquivalenceLevel.PROVISIONAL)
        self.assertEqual(result.classification, ComparisonClassification.PROVISIONAL)

    def test_sal_alignment_is_reported_as_provisional_evidence(self) -> None:
        left = SemanticResult(SemanticStatus.UNDERSTOOD, Entity("CANINE"))
        right = SemanticResult(SemanticStatus.UNDERSTOOD, Entity("DOG"))

        result = self.comparator.compare(
            left,
            right,
            alignments=(AlignmentFixture(("canine",), ("dog",)),),
        )

        self.assertEqual(result.equivalence, EquivalenceLevel.PROVISIONAL)
        self.assertTrue(any("SAL contains" in line for line in result.evidence))

    def test_comparison_does_not_turn_composition_into_facts(self) -> None:
        left = self.composer.compose_text("the red car")
        right = self.composer.compose_text("the blue car")

        self.comparator.compare(left, right)

        extractor = SemanticExtractor()
        self.assertEqual(extractor.extract(left), ())
        self.assertEqual(extractor.extract(right), ())


def _symbol_string(node) -> str:
    parts = [node.symbol or ""]
    for _, child in node.children:
        parts.append(_symbol_string(child))
    return " ".join(parts)


if __name__ == "__main__":
    unittest.main()
