"""Tests for the curated conversational pragmatics foundation."""
import unittest

from eru.runtime.conversational_pragmatics import (
    EXPRESSIONS,
    ConversationalPragmatics,
    Resolution,
    inventory_summary,
)


class ConversationalPragmaticsTests(unittest.TestCase):
    def setUp(self):
        self.engine = ConversationalPragmatics()

    def test_greeting_slang_and_idiom_are_recognized(self):
        for phrase, function in (
            ("yo", "GREETING"),
            ("look what the cat dragged in", "PLAYFUL_RECOGNITION"),
            ("spill the beans", "REQUEST_DISCLOSURE"),
            ("my bad", "ADMIT_FAULT"),
        ):
            with self.subTest(phrase=phrase):
                result = self.engine.interpret(phrase)
                self.assertEqual(result.resolution, Resolution.RESOLVED)
                self.assertEqual(result.candidates[0].function, function)

    def test_ambiguous_short_expressions_are_not_guessed(self):
        for phrase in ("how?", "what?", "huh", "oh", "wsg"):
            with self.subTest(phrase=phrase):
                result = self.engine.interpret(phrase)
                self.assertEqual(result.resolution, Resolution.AMBIGUOUS)
                self.assertGreater(len(result.candidates), 1)

    def test_explicit_context_can_resolve_a_reading(self):
        result = self.engine.interpret("how?", context_tags=("explanation_question",))
        self.assertEqual(result.resolution, Resolution.RESOLVED)
        self.assertEqual(result.candidates[0].function, "REQUEST_EXPLANATION")

        greeting = self.engine.interpret(
            "how you doing", context_tags=("conversation_opening",)
        )
        self.assertEqual(greeting.resolution, Resolution.RESOLVED)
        self.assertEqual(greeting.candidates[0].function, "SOCIAL_GREETING")

        wsg = self.engine.interpret("wsg", context_tags=("conversation_opening",))
        self.assertEqual(wsg.resolution, Resolution.RESOLVED)
        self.assertEqual(wsg.candidates[0].function, "INFORMAL_GREETING")

    def test_unmatched_context_does_not_force_a_guess(self):
        result = self.engine.interpret("nah", context_tags=("weather_discussion",))
        self.assertEqual(result.resolution, Resolution.AMBIGUOUS)
        self.assertEqual(len(result.candidates), 3)

    def test_unknown_expression_is_preserved_as_unknown(self):
        result = self.engine.interpret("zibble wobble")
        self.assertEqual(result.resolution, Resolution.UNKNOWN)
        self.assertEqual(result.normalized_text, "zibble wobble")
        self.assertEqual(result.candidates, ())

    def test_catalogue_cbit_candidates_are_triple_shaped(self):
        for entry in EXPRESSIONS:
            for meaning in entry.meanings:
                with self.subTest(entry=entry.expression_id, function=meaning.function):
                    self.assertTrue(meaning.cbit.startswith("("))
                    self.assertTrue(meaning.cbit.endswith(")"))
                    self.assertGreaterEqual(len(meaning.cbit[1:-1].split()), 3)

    def test_multi_expression_greeting_is_segmented_without_losing_unknown_name(self):
        result = self.engine.interpret_utterance(
            "yo wsg eru how you doing",
            context_tags=("conversation_opening",),
            known_vocatives=("Eru",),
        )
        self.assertEqual(
            [segment.text for segment in result.segments],
            ["yo", "wsg", "eru", "how you doing"],
        )
        self.assertEqual(result.segments[0].interpretation.candidates[0].function, "GREETING")
        self.assertEqual(
            result.segments[1].interpretation.candidates[0].function,
            "INFORMAL_GREETING",
        )
        self.assertEqual(result.segments[2].interpretation.resolution, Resolution.RESOLVED)
        self.assertEqual(result.segments[2].interpretation.candidates[0].function, "VOCATIVE_ADDRESS")
        self.assertEqual(result.segments[3].interpretation.candidates[0].function, "SOCIAL_GREETING")
        self.assertTrue(result.fully_resolved)

    def test_compound_idiom_is_matched_as_longest_expression(self):
        result = self.engine.interpret_utterance(
            "well well well, look what the cat dragged in"
        )
        self.assertEqual(len(result.segments), 2)
        self.assertEqual(
            result.segments[0].interpretation.candidates[0].function,
            "PLAYFUL_RECOGNITION",
        )
        self.assertEqual(
            result.segments[1].interpretation.candidates[0].function,
            "PLAYFUL_RECOGNITION",
        )

    def test_normalized_duplicate_variants_do_not_duplicate_readings(self):
        how = self.engine.interpret("how?")
        self.assertEqual(how.resolution, Resolution.AMBIGUOUS)
        self.assertEqual(len(how.candidates), 3)

        contextual_how = self.engine.interpret(
            "how?", context_tags=("explanation_question",)
        )
        self.assertEqual(contextual_how.resolution, Resolution.RESOLVED)
        self.assertEqual(
            contextual_how.candidates[0].function, "REQUEST_EXPLANATION"
        )

        idiom = self.engine.interpret("look what the cat dragged in")
        self.assertEqual(idiom.resolution, Resolution.RESOLVED)
        self.assertEqual(len(idiom.candidates), 1)

    def test_inventory_has_broad_surface_coverage(self):
        summary = inventory_summary()
        self.assertGreaterEqual(len(EXPRESSIONS), 66)
        self.assertGreaterEqual(sum(summary.values()), 120)
        self.assertTrue(
            {"greeting", "slang", "reaction", "idiom", "conversation_control", "politeness"}
            .issubset(summary)
        )

    def test_terminal_lab_demonstrations_pass(self):
        from eru.assessment.conversational_pragmatics_lab import run_lab

        self.assertTrue(all(run_lab(show=False)))

    def test_slang_does_not_automatically_assign_tone(self):
        result = self.engine.interpret("idk")
        self.assertEqual(result.candidates[0].tone, "UNSPECIFIED")

    def test_variants_are_case_and_punctuation_tolerant(self):
        result = self.engine.interpret("YO!!!")
        self.assertEqual(result.resolution, Resolution.RESOLVED)
        self.assertEqual(result.candidates[0].function, "GREETING")


if __name__ == "__main__":
    unittest.main()
