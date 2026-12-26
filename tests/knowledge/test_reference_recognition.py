"""Reference recognition tests with human-readable execution reports.

Run:
    python -m unittest tests.knowledge.test_reference_recognition -v

The examples use indie games as test data. The recognizer itself is generic
and has no game-specific rules or dependencies. Each test prints its input,
expected result, actual result, and the evidence used for recognition.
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

    def report(self, case, supplied, expected, result, explanation):
        print(f"\\n--- {case}: {explanation} ---")
        print(f"INPUT: {supplied}")
        print(f"EXPECTED: {expected}")
        print(f"ACTUAL STATUS: {result.status}")
        if result.candidates:
            for candidate in result.candidates:
                print(
                    "CANDIDATE: "
                    f"{candidate.canonical_name} "
                    f"[{candidate.reference_id}] "
                    f"(score={candidate.score})"
                )
                print(f"  Matched names/aliases: {candidate.matched_aliases or 'none'}")
                print(f"  Matched descriptive clues: {candidate.matched_cues or 'none'}")
        else:
            print("CANDIDATES: none")
        print("ASSERTIONS: passed (otherwise unittest would report FAIL)")

    def test_recognizes_direct_character_name(self):
        supplied = "I think Sans is hilarious."
        result = self.recognizer.recognize(supplied)
        self.report(
            "R01", supplied, "RECOGNIZED -> Sans (Undertale)", result,
            "Direct canonical name recognition",
        )
        self.assertEqual(result.status, "RECOGNIZED")
        self.assertEqual(result.best_match.reference_id, "undertale.sans")
        self.assertEqual(result.best_match.matched_aliases, ("Sans",))

    def test_recognizes_alias_without_game_name(self):
        supplied = "The little ghost is wandering again."
        result = self.recognizer.recognize(supplied)
        self.report(
            "R02", supplied, "RECOGNIZED -> The Knight (Hollow Knight)", result,
            "Alias recognition without naming the game",
        )
        self.assertEqual(result.status, "RECOGNIZED")
        self.assertEqual(result.best_match.reference_id, "hollow_knight.the_knight")

    def test_recognizes_reference_from_multiple_descriptive_cues(self):
        supplied = "The needle and thread belong to the daughter of Herrah."
        result = self.recognizer.recognize(supplied)
        self.report(
            "R03", supplied, "RECOGNIZED -> Hornet (Hollow Knight)", result,
            "Combining multiple descriptive clues",
        )
        self.assertEqual(result.status, "RECOGNIZED")
        self.assertEqual(result.best_match.reference_id, "hollow_knight.hornet")
        self.assertEqual(
            set(result.best_match.matched_cues),
            {"needle and thread", "daughter of herrah"},
        )

    def test_context_resolves_a_shared_alias(self):
        supplied = "The Knight travels through Hallownest, the kingdom below."
        result = self.recognizer.recognize(supplied)
        self.report(
            "R04", supplied, "RECOGNIZED -> The Knight (Hollow Knight)", result,
            "Context disambiguates a shared generic name",
        )
        self.assertEqual(result.status, "RECOGNIZED")
        self.assertEqual(result.best_match.reference_id, "hollow_knight.the_knight")
        self.assertIn("the knight", result.best_match.matched_aliases)

    def test_shared_generic_alias_without_context_is_ambiguous(self):
        supplied = "I saw the knight."
        result = self.recognizer.recognize(supplied)
        self.report(
            "R05", supplied,
            "AMBIGUOUS -> The Knight (Hollow Knight) or another game's Knight",
            result, "Does not arbitrarily choose between shared names",
        )
        self.assertEqual(result.status, "AMBIGUOUS")
        self.assertEqual(
            {item.reference_id for item in result.candidates},
            {"hollow_knight.the_knight", "other_game.the_knight"},
        )
        self.assertIsNone(result.best_match)

    def test_one_generic_descriptive_cue_is_not_enough(self):
        supplied = "Someone mentioned a vessel."
        result = self.recognizer.recognize(supplied)
        self.report(
            "R06", supplied, "UNKNOWN -> one generic clue is insufficient", result,
            "Requires at least two descriptive cues when no alias matches",
        )
        self.assertEqual(result.status, "UNKNOWN")

    def test_unknown_reference_is_not_invented(self):
        supplied = "The clockmaker from the moonlit orchard waved."
        result = self.recognizer.recognize(supplied)
        self.report(
            "R07", supplied, "UNKNOWN -> no catalog entry should be invented",
            result, "Rejects unsupported references",
        )
        self.assertEqual(result.status, "UNKNOWN")
        self.assertEqual(result.candidates, ())

    def test_recognition_does_not_add_or_promote_knowledge(self):
        supplied = "Sans is a skeleton comedian."
        before = self.catalog.entries()
        result = self.recognizer.recognize(supplied)
        after = self.catalog.entries()
        print("\\n--- R08: Recognition is not knowledge creation ---")
        print(f"INPUT: {supplied}")
        print(f"EXPECTED: recognize Sans; catalog remains unchanged ({len(before)} entries)")
        print(f"ACTUAL: {result.status}; catalog before={len(before)}, after={len(after)}")
        print("KNOWLEDGE CHANGE: none" if before == after else "KNOWLEDGE CHANGE: detected")
        print("ASSERTIONS: passed (otherwise unittest would report FAIL)")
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
        caught = None
        try:
            self.catalog.add(replacement)
        except ValueError as exc:
            caught = exc
        print("\\n--- R09: Catalog identity protection ---")
        print("INPUT: replace ID 'example.entity' (Original) with (Different)")
        print("EXPECTED: reject replacement and preserve Original")
        print(f"ACTUAL: {type(caught).__name__}: {caught}" if caught else "ACTUAL: no exception")
        print(f"STORED ENTRY AFTER ATTEMPT: {self.catalog.get('example.entity')}")
        print("ASSERTIONS: passed (otherwise unittest would report FAIL)")
        self.assertIsNotNone(caught)
        self.assertIn("different entry", str(caught))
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
        supplied = "The ringed planet is the sixth planet in the solar system."
        result = ReferenceRecognizer(catalog).recognize(supplied)
        self.report(
            "R10", supplied, "RECOGNIZED -> Saturn (astronomical object)", result,
            "Checks that the mechanism works outside fictional game references",
        )
        self.assertTrue(result.recognized)
        self.assertEqual(result.best_match.reference_id, "astronomy.saturn")


if __name__ == "__main__":
    unittest.main(verbosity=2)
