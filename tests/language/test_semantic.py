"""Tests for semantic representation, lowering, and deterministic generation."""

from __future__ import annotations

import unittest

from eru.runtime.generation import generate
from eru.language.parser import Triple
from eru.semantics.semantic import (
    AmbiguousInterpretation,
    Command,
    Entity,
    Event,
    Proposition,
    SemanticStatus,
    classify_input_form,
    parse_semantic,
    proposition_from_triple,
    proposition_to_triple,
    semantic_to_dict,
)


class SemanticTests(unittest.TestCase):
    def test_complete_proposition_lowers_to_existing_triple(self) -> None:
        result = parse_semantic("The dog is an animal.")
        self.assertEqual(result.status, SemanticStatus.UNDERSTOOD)
        self.assertEqual(
            proposition_to_triple(result.meaning),
            Triple("DOG", "IS_A", "ANIMAL"),
        )

    def test_command_does_not_become_a_fact(self) -> None:
        result = parse_semantic("Run.")
        self.assertIsInstance(result.meaning, Command)
        self.assertIsNone(proposition_to_triple(result.meaning))

    def test_fragments_and_references_remain_incomplete(self) -> None:
        result = parse_semantic("The blue one.")
        self.assertEqual(result.status, SemanticStatus.INCOMPLETE)
        self.assertIsNone(proposition_to_triple(result.meaning))
        self.assertIn("unresolved_referent", result.unresolved)

    def test_ambiguous_interpretation_is_preserved(self) -> None:
        result = parse_semantic("I saw her duck.")
        self.assertEqual(result.status, SemanticStatus.AMBIGUOUS)
        self.assertIsInstance(result.meaning, AmbiguousInterpretation)
        self.assertIsNone(proposition_to_triple(result.meaning))

    def test_nested_structures_are_inspectable_and_serializable(self) -> None:
        nested = Proposition(
            Entity("I"),
            "KNOWS",
            Proposition(Entity("YOU"), "KNOWS", Entity("I")),
        )
        serialized = semantic_to_dict(nested)
        self.assertEqual(serialized["subject"]["name"], "I")
        self.assertEqual(serialized["object"]["relation"], "KNOWS")

    def test_embedded_proposition_is_not_lowered_as_an_asserted_fact(self) -> None:
        embedded = Proposition(
            Entity("MACHINE"),
            "IS_A",
            Entity("BROKEN"),
        )
        telling = Event(
            "TELL",
            Entity("JOHN"),
            (("target", Entity("SARAH")),),
            content=embedded,
        )

        self.assertIsNone(proposition_to_triple(telling))
        self.assertEqual(
            semantic_to_dict(telling)["content"]["subject"]["name"],
            "MACHINE",
        )

    def test_nested_knowledge_propositions_preserve_each_level(self) -> None:
        nested = Proposition(
            Entity("I"),
            "KNOW",
            Proposition(
                Entity("YOU"),
                "KNOW",
                Proposition(Entity("I"), "KNOW", Entity("TRUTH")),
            ),
        )

        self.assertIsNone(proposition_to_triple(nested))
        self.assertEqual(
            nested.object.object.object.name,
            "TRUTH",
        )

    def test_triple_round_trip_through_semantics_and_generation(self) -> None:
        proposition = proposition_from_triple(
            Triple("DOG", "CAN", "BREATHE")
        )
        self.assertEqual(generate(proposition).text, "The dog can breathe.")


class NonSentenceInputTests(unittest.TestCase):
    def test_literal_and_response_forms_are_understood_as_fragments(self) -> None:
        for text in ["Yep.", "Nope.", "Maybe.", "42", "WHAT?", "Tomorrow.", "Bro."]:
            with self.subTest(text=text):
                result = parse_semantic(text)
                self.assertEqual(result.status, SemanticStatus.UNDERSTOOD)
                self.assertIsNotNone(result.meaning)
                self.assertIsNone(proposition_to_triple(result.meaning))

    def test_incomplete_clause_is_explicitly_marked_incomplete(self) -> None:
        result = parse_semantic("Because the door was open...")
        self.assertEqual(result.status, SemanticStatus.INCOMPLETE)
        self.assertIn("missing_main_clause", result.unresolved)

    def test_temporal_and_reference_fragments_are_preserved(self) -> None:
        temporal = parse_semantic("Tomorrow.")
        reference = parse_semantic("That one.")
        self.assertEqual(temporal.status, SemanticStatus.UNDERSTOOD)
        self.assertEqual(reference.status, SemanticStatus.UNDERSTOOD)
        self.assertEqual(classify_input_form("Next Tuesday.").kind, "TEMPORAL_REFERENCE")
        self.assertEqual(classify_input_form("In five minutes.").kind, "TEMPORAL_REFERENCE")
        self.assertEqual(classify_input_form("The other one.").kind, "REFERENCE")
        self.assertEqual(classify_input_form("Yeah, I guess.").kind, "RESPONSE")

    def test_reference_structure_is_preserved_without_resolution(self) -> None:
        result = parse_semantic("The other one.")
        self.assertEqual(result.status, SemanticStatus.UNDERSTOOD)
        self.assertEqual(type(result.meaning).__name__, "Reference")
        self.assertIn("unresolved_referent", result.unresolved)

    def test_symbolic_expression_is_structurally_classified(self) -> None:
        form = classify_input_form("x + 2")
        self.assertEqual(form.kind, "SYMBOLIC")
        self.assertIn("symbolic_expression", form.notes)
        self.assertEqual(form.classification, "STRUCTURALLY_CLASSIFIED")

    def test_fallback_classification_is_distinct_from_structure(self) -> None:
        form = classify_input_form("Some unfamiliar phrase")
        self.assertEqual(form.kind, "FRAGMENT")
        self.assertEqual(form.classification, "FALLBACK_CLASSIFIED")


class WeirdSentenceTests(unittest.TestCase):
    sentences = [
        "Dark.",
        "The dog, yesterday, maybe.",
        "Run.",
        "And then nothing.",
        "The blue one.",
        "John told Sarah that she was wrong.",
        "Flying planes can be dangerous.",
        "The dog chased the cat that bit the mouse.",
        "Sarah gave him it.",
        "Because the door.",
        "I saw her duck.",
        "The room was empty, except it wasn't.",
        "He said the machine was broken, but it wasn't.",
        "The thing that John said Mary bought yesterday broke.",
        "If only.",
        "The faster, the better.",
        "Great. Just great.",
        "The moon smiled at me.",
        "Colorless green ideas sleep furiously.",
        "I know that you don't know that I know.",
    ]

    def test_weird_sentences_preserve_a_result_without_inventing_facts(self) -> None:
        for sentence in self.sentences:
            with self.subTest(sentence=sentence):
                result = parse_semantic(sentence)
                self.assertIsNotNone(result.meaning)
                self.assertIsNone(proposition_to_triple(result.meaning))
