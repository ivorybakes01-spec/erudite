"""Learned-capability tests kept separate from package-structure tests."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from importlib.util import find_spec

if find_spec("torch") is None:
    raise unittest.SkipTest("optional neural tests require PyTorch; install requirements-neural.txt")

import torch

from eru.neural.dataset import FRAME_BY_KEY, examples_for
from eru.neural.eru_to_sentence import EruToEnglishTranslator
from eru.neural.model import LoadedModel, TinyClassifier
from eru.neural.sentence_to_eru import EnglishToEruTranslator
from eru.neural.test import parse_eru_input, run_english, run_eru, run_roundtrip
from eru.neural.training import E2E_CHECKPOINT, E2S_CHECKPOINT, train_both, train_classifier
from eru.neural.unknown_evaluation import evaluate_unknown_words
from eru.neural.vocabulary import Vocabulary


class TrainingTests(unittest.TestCase):
    def test_tiny_training_run_reduces_loss(self) -> None:
        result = train_classifier(
            ["bob can fly.", "alice can swim.", "bob is a bee.", "alice is a person."],
            [0, 1, 2, 3],
            ["bob can fly.", "alice can swim.", "bob is a bee.", "alice is a person."],
            [0, 1, 2, 3],
            ("fly", "swim", "bee", "person"),
            epochs=60,
        )
        self.assertLess(result.train_losses[-1], result.train_losses[0])

    @classmethod
    def setUpClass(cls) -> None:
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.english_model, cls.eru_model = train_both(
            epochs=140,
            checkpoint_dir=cls.temp_dir.name,
        )
        cls.english_to_eru = EnglishToEruTranslator(
            Path(cls.temp_dir.name) / E2E_CHECKPOINT.name,
        )
        cls.eru_to_english = EruToEnglishTranslator(
            Path(cls.temp_dir.name) / E2S_CHECKPOINT.name,
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temp_dir.cleanup()

    def test_english_to_eru_learns_multiple_examples(self) -> None:
        for text, frame_key in (
            ("Bob can fly.", "bob_can_fly"),
            ("No bees are yellow.", "no_bees_yellow"),
            ("Every bee is an animal.", "every_bee_animal"),
        ):
            with self.subTest(text=text):
                result = self.english_to_eru.translate(text)
                self.assertTrue(result.accepted, result.failure)
                self.assertEqual(result.frame_key, frame_key)
                self.assertEqual(
                    result.representation,
                    FRAME_BY_KEY[frame_key].representation,
                )

    def test_held_out_paraphrases_can_generalize_without_sentence_overlap(self) -> None:
        train_texts = {example.english.lower() for example in examples_for("train")}
        rows = (
            ("Bob is capable of flying.", "bob_can_fly"),
            ("Bob happens to be one bee.", "bob_is_bee"),
            ("Bob is not capable of flying.", "bob_cannot_fly"),
            ("Every bee is an animal too.", "every_bee_animal"),
            ("Some bees are animals too.", "some_bees_animal"),
        )
        for text, frame_key in rows:
            self.assertNotIn(text.lower(), train_texts)
            result = self.english_to_eru.translate(text)
            self.assertTrue(result.accepted, result.failure)
            self.assertEqual(result.representation, FRAME_BY_KEY[frame_key].representation)

    def test_negative_and_quantifier_paraphrases_remain_distinct(self) -> None:
        positive = self.english_to_eru.translate("Bob can fly.")
        negative = self.english_to_eru.translate("Bob cannot fly.")
        every = self.english_to_eru.translate("Every bee is an animal too.")
        some = self.english_to_eru.translate("Some bees are animals too.")
        self.assertTrue(positive.accepted, positive.failure)
        self.assertTrue(negative.accepted, negative.failure)
        self.assertTrue(every.accepted, every.failure)
        self.assertTrue(some.accepted, some.failure)
        self.assertNotEqual(positive.representation, negative.representation)
        self.assertNotEqual(every.representation, some.representation)

    def test_manual_tester_functions_work_without_terminal_input(self) -> None:
        english = run_english("Bob is able to fly.", self.english_to_eru)
        self.assertTrue(english.accepted, english.text)
        self.assertIn("TOP TRAINED FRAME CANDIDATES", english.text)
        self.assertEqual(
            parse_eru_input("CAN[POSITIVE,INDIVIDUAL,NONE](BOB,FLY)"),
            FRAME_BY_KEY["bob_can_fly"].representation,
        )
        ambiguous = run_eru("CAN(BOB,FLY)", self.eru_to_english)
        self.assertFalse(ambiguous.accepted)
        generated = run_eru(
            "CAN[POSITIVE,INDIVIDUAL,NONE](BOB,FLY)",
            self.eru_to_english,
        )
        self.assertTrue(generated.accepted, generated.text)
        roundtrip = run_roundtrip(
            "Bob can fly.",
            self.english_to_eru,
            self.eru_to_english,
        )
        self.assertTrue(roundtrip.accepted, roundtrip.text)
        self.assertIn("MEANING PRESERVED: YES", roundtrip.text)

    def test_eru_to_english_learns_multiple_frames(self) -> None:
        for frame_key in ("bob_can_fly", "some_bees_yellow", "alice_is_person"):
            with self.subTest(frame_key=frame_key):
                sentence, confidence, failure = self.eru_to_english.translate(
                    FRAME_BY_KEY[frame_key].representation
                )
                self.assertIsNone(failure)
                self.assertGreater(confidence, 0.55)
                self.assertEqual(
                    sentence,
                    FRAME_BY_KEY[frame_key].canonical_english,
                )

    def test_malformed_unknown_and_out_of_scope_predictions_are_rejected(self) -> None:
        unknown = self.english_to_eru.translate("Unlistedperson can teleport.")
        self.assertTrue(unknown.accepted, unknown.failure)
        self.assertEqual(unknown.resolution_status, "PARTIALLY_RESOLVED")
        self.assertEqual(set(unknown.unknown_tokens), {"unlistedperson", "teleport"})
        assert unknown.representation is not None
        unresolved = {
            argument.surface_form
            for argument in unknown.representation.arguments
            if argument.lexical_status == "UNRESOLVED"
        }
        self.assertEqual(unresolved, {"unlistedperson", "teleport"})

        strange = self.english_to_eru.translate("The purple computer dances.")
        self.assertFalse(strange.accepted)
        self.assertIn("unsupported or incomplete structure", strange.failure or "")

        malformed = self.eru_to_english.translate('{"predicate":"CAN"}')
        self.assertIsNotNone(malformed[2])

        unsupported = self.eru_to_english.translate(
            FRAME_BY_KEY["speaker_named_bob"].representation.__class__(
                "CAN",
                FRAME_BY_KEY["bob_can_fly"].representation.arguments,
                "UNRESOLVED",
                "INDIVIDUAL",
                "NONE",
            )
        )
        self.assertIsNotNone(unsupported[2])

    def test_unknown_words_preserve_structure_without_lexical_guesses(self) -> None:
        expected = (
            ("Bob can glorb.", "CAN", "INDIVIDUAL", "NONE", {"glorb"}),
            ("Zorvax can fly.", "CAN", "INDIVIDUAL", "NONE", {"zorvax"}),
            ("Every glorb is an animal.", "IS_A", "KIND", "EVERY", {"glorb"}),
            ("Some glorb can fly.", "CAN", "KIND", "SOME", {"glorb"}),
            (
                "Zorvax can glorb the flarn.",
                "CAN",
                "INDIVIDUAL",
                "NONE",
                {"zorvax", "glorb", "flarn"},
            ),
        )
        for text, predicate, scope, quantification, unknown_words in expected:
            with self.subTest(text=text):
                result = self.english_to_eru.translate(text)
                self.assertTrue(result.accepted, result.failure)
                self.assertEqual(result.resolution_status, "PARTIALLY_RESOLVED")
                self.assertIsNotNone(result.representation)
                assert result.representation is not None
                self.assertEqual(result.representation.predicate, predicate)
                self.assertEqual(result.representation.scope, scope)
                self.assertEqual(result.representation.quantification, quantification)
                unresolved = {
                    token
                    for argument in result.representation.arguments
                    if argument.lexical_status == "UNRESOLVED"
                    for token in argument.surface_form.lower().split()
                }
                self.assertTrue(unknown_words <= unresolved)
                self.assertGreaterEqual(result.confidence, 0.55)

    def test_unknown_word_evaluation_measures_rejection_and_guessing(self) -> None:
        metrics = evaluate_unknown_words(self.english_to_eru)
        self.assertEqual(len(metrics.results), 15)
        self.assertEqual(metrics.structural_accuracy, 1.0)
        self.assertEqual(metrics.surface_preservation_rate, 1.0)
        self.assertEqual(metrics.false_semantic_guess_count, 0)
        self.assertGreater(metrics.rejection_rate, 0.0)
        self.assertGreater(metrics.partial_resolution_rate, 0.0)
        for result in metrics.results:
            if result.case.expected_structure is None:
                self.assertFalse(result.accepted, result.case.sentence)

    def test_weak_unknown_word_structure_is_still_rejected(self) -> None:
        vocabulary = Vocabulary.from_texts(["Bob can fly."])
        model = TinyClassifier(len(vocabulary.tokens), len(FRAME_BY_KEY))
        with torch.no_grad():
            for parameter in model.parameters():
                parameter.zero_()
        loaded = LoadedModel(model, vocabulary, tuple(FRAME_BY_KEY))
        result = EnglishToEruTranslator(loaded=loaded).translate("Bob can glorb.")
        self.assertFalse(result.accepted)
        self.assertEqual(result.unknown_tokens, ("glorb",))
        self.assertIn("uncertain neural structural prediction", result.failure or "")
        self.assertLess(result.confidence, 0.55)

    def test_manual_tester_explains_partial_unknown_resolution(self) -> None:
        result = run_english("Bob can glorb.", self.english_to_eru)
        self.assertTrue(result.accepted)
        self.assertIn("RECOGNIZED WORDS:", result.text)
        self.assertIn("UNKNOWN WORDS: glorb", result.text)
        self.assertIn("STATUS: PARTIALLY RESOLVED", result.text)
        self.assertIn("UNRESOLVED: 'glorb'", result.text)

    def test_unknown_lexical_items_do_not_collapse_polarity(self) -> None:
        positive = self.english_to_eru.translate("Bob is a glorb.")
        negative = self.english_to_eru.translate("Bob is not a glorb.")
        self.assertTrue(positive.accepted, positive.failure)
        self.assertTrue(negative.accepted, negative.failure)
        assert positive.representation is not None
        assert negative.representation is not None
        self.assertEqual(positive.representation.polarity, "POSITIVE")
        self.assertEqual(negative.representation.polarity, "NEGATIVE")
        self.assertNotEqual(positive.representation, negative.representation)

    def test_low_confidence_neural_output_is_rejected_with_candidates(self) -> None:
        vocabulary = Vocabulary.from_texts(["Bob can fly."])
        model = TinyClassifier(len(vocabulary.tokens), len(FRAME_BY_KEY))
        with torch.no_grad():
            for parameter in model.parameters():
                parameter.zero_()
        loaded = LoadedModel(model, vocabulary, tuple(FRAME_BY_KEY))
        result = EnglishToEruTranslator(loaded=loaded).translate("Bob can fly.")
        self.assertFalse(result.accepted)
        self.assertIn("uncertain neural prediction", result.failure or "")
        self.assertEqual(len(result.candidates), 3)
        self.assertIsNotNone(result.predicted_representation)

    def test_round_trip_matches_existing_semantic_parser_for_supported_sentence(self) -> None:
        source = "Bob can fly."
        forward = self.english_to_eru.translate(source)
        self.assertTrue(forward.accepted, forward.failure)
        assert forward.representation is not None
        generated, _, failure = self.eru_to_english.translate(forward.representation)
        self.assertIsNone(failure)
        self.assertIsNotNone(generated)
        reparsed = forward.representation.from_semantic_text(generated or "")
        self.assertEqual(reparsed, forward.representation)


if __name__ == "__main__":
    unittest.main()
