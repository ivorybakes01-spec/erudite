"""Reference recognition tests.

The examples use indie games as test data. The recognizer itself is generic
and has no game-specific rules or dependencies.

Run:
    python -m unittest tests.knowledge.test_reference_recognition -v
"""

import unittest

from eru.knowledge.core.reference_recognition import (
    ReferenceCatalog,
    ReferenceEntry,
    ReferenceRecognizer,
)


def indie_game_catalog():
    catalog = ReferenceCatalog()
    catalog.add(ReferenceEntry(
        reference_id="undertale.frisk",
        canonical_name="Frisk",
        aliases=("Frisk", "the human child"),
        cues=("fell underground", "the underground", "monster society"),
        category="character",
    ))
    catalog.add(ReferenceEntry(
        reference_id="undertale.sans",
        canonical_name="Sans",
        aliases=("Sans", "the lazy skeleton"),
        cues=("skeleton comedian", "blue eye glow", "judges the human"),
        category="character",
    ))
    catalog.add(ReferenceEntry(
        reference_id="deltarune.kris",
        canonical_name="Kris",
        aliases=("Kris",),
        cues=("the human in hometown", "dark world", "their soul"),
        category="character",
    ))
    catalog.add(ReferenceEntry(
        reference_id="hollow_knight.the_knight",
        canonical_name="The Knight",
        aliases=("the knight", "the little ghost"),
        cues=("hallownest", "the kingdom below", "vessel"),
        category="character",
    ))
    catalog.add(ReferenceEntry(
        reference_id="hollow_knight.hornet",
        canonical_name="Hornet",
        aliases=("Hornet", "the protector"),
        cues=("needle and thread", "daughter of herrah", "silksong"),
        category="character",
    ))
    # Deliberate collision: the generic phrase alone must not force a match.
    catalog.add(ReferenceEntry(
        reference_id="other_game.the_knight",
        canonical_name="A different game's Knight",
        aliases=("the knight",),
        cues=("castle of ash", "silver banner"),
        category="character",
    ))
    return catalog


class ReferenceRecognitionTests(unittest.TestCase):
    def setUp(self):
        self.catalog = indie_game_catalog()
        self.recognizer = ReferenceRecognizer(self.catalog)

    def test_recognizes_direct_character_name(self):
        result = self.recognizer.recognize("I think Sans is hilarious.")
        self.assertEqual(result.status, "RECOGNIZED")
        self.assertEqual(result.best_match.reference_id, "undertale.sans")
        self.assertEqual(result.best_match.matched_aliases, ("Sans",))

    def test_recognizes_alias_without_game_name(self):
        result = self.recognizer.recognize("The little ghost is wandering again.")
        self.assertEqual(result.status, "RECOGNIZED")
        self.assertEqual(result.best_match.reference_id, "hollow_knight.the_knight")

    def test_recognizes_reference_from_multiple_descriptive_cues(self):
        result = self.recognizer.recognize(
            "The needle and thread belong to the daughter of Herrah."
        )
        self.assertEqual(result.status, "RECOGNIZED")
        self.assertEqual(result.best_match.reference_id, "hollow_knight.hornet")
        self.assertEqual(
            set(result.best_match.matched_cues),
            {"needle and thread", "daughter of herrah"},
        )

    def test_context_resolves_a_shared_alias(self):
        result = self.recognizer.recognize(
            "The Knight travels through Hallownest, the kingdom below."
        )
        self.assertEqual(result.status, "RECOGNIZED")
        self.assertEqual(result.best_match.reference_id, "hollow_knight.the_knight")
        self.assertIn("the knight", result.best_match.matched_aliases)

    def test_shared_generic_alias_without_context_is_ambiguous(self):
        result = self.recognizer.recognize("I saw the knight.")
        self.assertEqual(result.status, "AMBIGUOUS")
        self.assertEqual(
            {item.reference_id for item in result.candidates},
            {"hollow_knight.the_knight", "other_game.the_knight"},
        )
        self.assertIsNone(result.best_match)

    def test_one_generic_descriptive_cue_is_not_enough(self):
        result = self.recognizer.recognize("Someone mentioned a vessel.")
        self.assertEqual(result.status, "UNKNOWN")

    def test_unknown_reference_is_not_invented(self):
        result = self.recognizer.recognize(
            "The clockmaker from the moonlit orchard waved."
        )
        self.assertEqual(result.status, "UNKNOWN")
        self.assertEqual(result.candidates, ())

    def test_recognition_does_not_add_or_promote_knowledge(self):
        before = self.catalog.entries()
        result = self.recognizer.recognize("Sans is a skeleton comedian.")
        after = self.catalog.entries()
        self.assertTrue(result.recognized)
        self.assertEqual(before, after)

    def test_catalog_rejects_silent_identity_redefinition(self):
        original = ReferenceEntry(
            "example.entity", "Original", aliases=("example",)
        )
        self.catalog.add(original)
        replacement = ReferenceEntry(
            "example.entity", "Different", aliases=("different",)
        )
        with self.assertRaisesRegex(ValueError, "different entry"):
            self.catalog.add(replacement)
        self.assertEqual(self.catalog.get("example.entity"), original)

    def test_recognizer_is_not_tied_to_game_domains(self):
        catalog = ReferenceCatalog()
        catalog.add(ReferenceEntry(
            "astronomy.saturn",
            "Saturn",
            aliases=("Saturn", "the ringed planet"),
            cues=("sixth planet", "solar system"),
            category="astronomical object",
        ))
        result = ReferenceRecognizer(catalog).recognize(
            "The ringed planet is the sixth planet in the solar system."
        )
        self.assertTrue(result.recognized)
        self.assertEqual(result.best_match.reference_id, "astronomy.saturn")


if __name__ == "__main__":
    unittest.main()
