"""Tests for reusable, non-learning constituent observations."""

from __future__ import annotations

import unittest

from eru.language.categories import CategoryLearner, ADJECTIVE
from eru.semantics.semantic import (
    CompositionalAnalysis,
    EntityComposition,
    Proposition,
    SemanticCoordination,
    SemanticStatus,
    SubordinateMeaning,
)
from eru.semantics.semantic_composer import SemanticComposer
from eru.semantics.semantic_extraction import SemanticExtractor
from eru.language.structure import analyze_constituents


def labels(node) -> list[str]:
    result = [node.role]
    for child in node.children:
        result.extend(labels(child))
    return result


class ConstituentAnalysisTests(unittest.TestCase):
    def setUp(self) -> None:
        self.composer = SemanticComposer()

    def test_noun_phrase_keeps_competing_modifier_and_compound_roles(self) -> None:
        result = self.composer.compose_text("the very red car")

        self.assertEqual(result.status, SemanticStatus.AMBIGUOUS)
        self.assertIsInstance(result.meaning, CompositionalAnalysis)
        self.assertEqual(len(result.meaning.readings), 2)
        first, second = (labels(reading.structure) for reading in result.meaning.readings)
        self.assertIn("PRE_HEAD_MODIFIER_SEQUENCE_CANDIDATE", first)
        self.assertIn("PRE_HEAD_NOMINAL_SEQUENCE_CANDIDATE", second)
        self.assertIn("very", [node.text for node in result.meaning.readings[0].structure.children[1].children])
        self.assertTrue(all(reading.evidence for reading in result.meaning.readings))

    def test_unmarked_nominal_sequence_preserves_role_uncertainty(self) -> None:
        result = self.composer.compose_text("red car")

        self.assertEqual(result.status, SemanticStatus.AMBIGUOUS)
        self.assertEqual(len(result.meaning.readings), 2)
        self.assertIn("open_class_roles_unresolved", result.unresolved)

    def test_isolated_open_class_word_is_preserved_with_unknown_category(self) -> None:
        result = self.composer.compose_text("car")

        self.assertEqual(result.status, SemanticStatus.UNKNOWN)
        self.assertEqual(
            result.meaning.readings[0].structure.role,
            "LEXICAL_ITEM",
        )
        self.assertIn("lexical_category_unknown", result.unresolved)

    def test_incomplete_determiner_phrase_retains_missing_head_candidate(self) -> None:
        result = self.composer.compose_text("the red")

        self.assertEqual(result.status, SemanticStatus.INCOMPLETE)
        tree_labels = labels(result.meaning.readings[0].structure)
        self.assertIn("DETERMINER", tree_labels)
        self.assertIn("HEAD_OR_MODIFIER_CANDIDATE", tree_labels)
        self.assertIn("MISSING_HEAD_IF_MODIFIER", tree_labels)

    def test_copular_clause_separates_subject_and_predicate(self) -> None:
        result = self.composer.compose_text("the car is red")

        self.assertEqual(result.status, SemanticStatus.UNDERSTOOD)
        tree_labels = labels(result.meaning.readings[0].structure)
        self.assertIn("SUBJECT", tree_labels)
        self.assertIn("COPULA", tree_labels)
        self.assertIn("PREDICATE", tree_labels)
        self.assertIsNone(result.meaning.readings[0].structure.text)

    def test_possessive_and_prepositional_relations_are_compositional(self) -> None:
        possessive = self.composer.compose_text("John's car")
        of_phrase = self.composer.compose_text("the car of John")

        self.assertIn(
            "POSSESSOR",
            labels(possessive.meaning.readings[0].structure),
        )
        self.assertIn(
            "POSSESSED",
            labels(possessive.meaning.readings[0].structure),
        )
        of_labels = labels(of_phrase.meaning.readings[0].structure)
        self.assertIn("PREPOSITIONAL_PHRASE", of_labels)
        self.assertIn("PREPOSITION", of_labels)

    def test_coordination_and_relative_subordination_are_retained(self) -> None:
        coordinated = self.composer.compose_text("the dog and cat")
        relative = self.composer.compose_text("the car that I bought")

        self.assertIn("COORDINATION", labels(coordinated.meaning.readings[0].structure))
        self.assertEqual(relative.status, SemanticStatus.INCOMPLETE)
        relative_labels = labels(relative.meaning.readings[0].structure)
        self.assertIn("RELATIVE_CLAUSE", relative_labels)
        self.assertIn("UNRESOLVED_GAP", relative_labels)

    def test_subordinate_clauses_keep_their_missing_main_clause(self) -> None:
        for text in ("because it was raining", "if the door is open"):
            with self.subTest(text=text):
                result = self.composer.compose_text(text)
                tree_labels = labels(result.meaning.readings[0].structure)
                self.assertEqual(result.status, SemanticStatus.INCOMPLETE)
                self.assertIn("SUBORDINATE_CLAUSE", tree_labels)
                self.assertIn("CLAUSE", tree_labels)
                self.assertIn("missing_main_clause", result.unresolved)

    def test_verb_adverb_and_participial_attachment_are_not_forced(self) -> None:
        verb_phrase = self.composer.compose_text("running quickly")
        participial = self.composer.compose_text("the dog running quickly")

        vp_labels = labels(verb_phrase.meaning.readings[0].structure)
        self.assertIn("VERB_CANDIDATE", vp_labels)
        self.assertIn("ADVERB_CANDIDATE", vp_labels)
        self.assertEqual(participial.status, SemanticStatus.AMBIGUOUS)
        self.assertEqual(len(participial.meaning.readings), 2)
        self.assertIn("participial_attachment", participial.unresolved)

    def test_learned_category_evidence_is_read_without_learning(self) -> None:
        categories = CategoryLearner()
        categories.observe("red", ADJECTIVE, "The red ball.")
        categories.observe("red", ADJECTIVE, "A red car.")
        before = categories.all_learned_words()

        analysis = analyze_constituents("the red", categories)

        self.assertEqual(categories.all_learned_words(), before)
        self.assertIn("MISSING_HEAD", labels(analysis.readings[0].structure))
        self.assertTrue(any("category evidence" in line for line in analysis.trace))

    def test_structural_analysis_does_not_create_extractable_facts(self) -> None:
        result = self.composer.compose_text("the car is red")

        self.assertEqual(SemanticExtractor().extract(result), ())

    def test_noun_phrase_composes_head_determiner_and_unknown_properties(self) -> None:
        for text, head in (("the red car", "CAR"), ("red car", "CAR")):
            with self.subTest(text=text):
                result = self.composer.compose_text(text)
                self.assertIsInstance(result.meaning, CompositionalAnalysis)
                for reading in result.meaning.readings:
                    meanings = reading.meaning
                    candidates = (
                        (meanings.head,)
                        if isinstance(meanings, EntityComposition)
                        else ()
                    )
                    self.assertTrue(candidates)
                    self.assertEqual(candidates[0].name, head)
                    self.assertEqual(candidates[0].lexical_status, SemanticStatus.UNKNOWN)

    def test_single_lexical_item_is_retained_as_an_unresolved_entity(self) -> None:
        result = self.composer.compose_text("car")

        self.assertEqual(result.status, SemanticStatus.UNKNOWN)
        entity = result.meaning.readings[0].meaning
        self.assertEqual(entity.name, "CAR")
        self.assertEqual(entity.lexical_status, SemanticStatus.UNKNOWN)

    def test_nested_modifiers_remain_nested_and_machine_readable(self) -> None:
        result = self.composer.compose_text("the very red car")
        modifier = result.meaning.readings[0].meaning.modifiers[0]

        self.assertEqual(modifier.value.name, "VERY")
        self.assertEqual(modifier.target.value.name, "RED")
        self.assertEqual(modifier.target.target.name, "CAR")

    def test_copular_property_composes_as_nonasserted_proposition(self) -> None:
        result = self.composer.compose_text("the car is red")

        self.assertIsInstance(result.meaning.readings[0].meaning, Proposition)
        proposition = result.meaning.readings[0].meaning
        self.assertEqual(proposition.subject.head.name, "CAR")
        self.assertEqual(proposition.relation, "HAS_PROPERTY")
        self.assertEqual(proposition.object.name, "RED")
        self.assertEqual(proposition.status, SemanticStatus.UNDERSTOOD)
        self.assertEqual(SemanticExtractor().extract(result), ())

    def test_possessive_and_of_phrases_preserve_distinct_links(self) -> None:
        possessive = self.composer.compose_text("John's car")
        of_phrase = self.composer.compose_text("the car of John")
        possessive_meaning = possessive.meaning.readings[0].meaning
        of_meaning = of_phrase.meaning.readings[0].meaning

        self.assertEqual(possessive_meaning.head.name, "CAR")
        self.assertEqual(possessive_meaning.relations[0].relation, "POSSESSOR")
        self.assertEqual(possessive_meaning.relations[0].target.name, "JOHN")
        self.assertEqual(of_meaning.relations[0].relation, "PREPOSITION_OF")
        self.assertEqual(of_meaning.relations[0].status, "UNRESOLVED")
        self.assertEqual(SemanticExtractor().extract(possessive), ())
        self.assertEqual(SemanticExtractor().extract(of_phrase), ())

    def test_near_phrase_composes_a_nested_spatial_relation(self) -> None:
        result = self.composer.compose_text("the dog near the house")
        meaning = result.meaning.readings[0].meaning

        self.assertEqual(meaning.head.name, "DOG")
        self.assertEqual(meaning.relations[0].relation, "NEAR")
        self.assertEqual(meaning.relations[0].target.head.name, "HOUSE")

    def test_unknown_lexemes_do_not_destroy_compositional_structure(self) -> None:
        phrase = self.composer.compose_text("the blue zorp")
        clause = self.composer.compose_text("the zorp is shiny")

        self.assertEqual(phrase.status, SemanticStatus.AMBIGUOUS)
        for reading in phrase.meaning.readings:
            self.assertEqual(reading.meaning.head.name, "ZORP")
            self.assertEqual(reading.meaning.head.lexical_status, SemanticStatus.UNKNOWN)
        proposition = clause.meaning.readings[0].meaning
        self.assertIsInstance(proposition, Proposition)
        self.assertEqual(proposition.subject.head.name, "ZORP")
        self.assertEqual(proposition.subject.head.lexical_status, SemanticStatus.UNKNOWN)
        self.assertEqual(proposition.object.name, "SHINY")

    def test_coordination_and_subordination_compose_recursively(self) -> None:
        coordinated = self.composer.compose_text("the dog and cat")
        subordinate = self.composer.compose_text("because it was raining")

        self.assertIsInstance(coordinated.meaning.readings[0].meaning, SemanticCoordination)
        coordination = coordinated.meaning.readings[0].meaning
        self.assertEqual(tuple(item.head.name for item in coordination.conjuncts), ("DOG", "CAT"))
        self.assertIsInstance(subordinate.meaning.readings[0].meaning, SubordinateMeaning)
        self.assertIsInstance(subordinate.meaning.readings[0].meaning.clause, Proposition)

    def test_ambiguous_structure_keeps_separate_semantic_readings_and_evidence(self) -> None:
        result = self.composer.compose_text("the red car")

        self.assertEqual(result.status, SemanticStatus.AMBIGUOUS)
        readings = result.meaning.readings
        self.assertEqual(len(readings), 2)
        self.assertNotEqual(readings[0].meaning, readings[1].meaning)
        self.assertTrue(all(reading.evidence and reading.support > 0 for reading in readings))


if __name__ == "__main__":
    unittest.main()
