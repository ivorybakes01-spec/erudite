"""Tests for Eru's first deterministic natural-language realization layer."""
import unittest

from eru.runtime.language_realization import (
    EruLanguageRealizer,
    PredicateLexeme,
)


class EruLanguageRealizerTests(unittest.TestCase):
    def setUp(self):
        self.realizer = EruLanguageRealizer()

    def test_known_relation_is_rendered_as_natural_english(self):
        result = self.realizer.realize_relation(
            "PENICILLIN", "DISCOVERED_BY", "ALEXANDER_FLEMING"
        )
        self.assertEqual(
            result.text,
            "Penicillin was discovered by alexander fleming.",
        )
        self.assertTrue(result.lexicalized)

    def test_multiword_labels_are_preserved_as_words(self):
        result = self.realizer.realize_relation(
            "ANCIENT_ATHENS", "LOCATED_IN", "GREECE"
        )
        self.assertEqual(result.text, "Ancient athens is located in greece.")

    def test_plural_subject_uses_plural_verb(self):
        result = self.realizer.realize_relation(
            "ATHENIAN_CITIZENS", "PARTICIPATED_IN", "PELOPONNESIAN_WAR",
            plural_subject=True,
        )
        self.assertEqual(
            result.text,
            "Athenian citizens participated in Peloponnesian war.",
        )

    def test_unknown_predicate_is_not_given_a_guessed_synonym(self):
        result = self.realizer.realize_relation(
            "ENTITY_A", "HAS_UNMAPPED_RELATION", "ENTITY_B"
        )
        self.assertIn("the relation “has unmapped relation”", result.text)
        self.assertFalse(result.lexicalized)

    def test_custom_lexicon_is_supported(self):
        realizer = EruLanguageRealizer({
            "OBSERVES": PredicateLexeme("observes", "observe")
        })
        result = realizer.realize_relation("ERU", "OBSERVES", "THE_WORLD")
        self.assertEqual(result.text, "Eru observes the world.")
        self.assertTrue(result.lexicalized)

    def test_empty_labels_are_rejected(self):
        with self.assertRaises(ValueError):
            self.realizer.realize_relation(" ", "LOCATED_IN", "EARTH")

    def test_invalid_lexicon_is_rejected(self):
        with self.assertRaises(TypeError):
            EruLanguageRealizer({"LOCATED_IN": "is in"})


if __name__ == "__main__":
    unittest.main()
