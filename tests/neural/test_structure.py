"""Structural tests for the optional neural language boundary."""

from __future__ import annotations

import json
import unittest
from importlib.util import find_spec

if find_spec("torch") is None:
    raise unittest.SkipTest("optional neural tests require PyTorch; install requirements-neural.txt")

from eru.neural.dataset import EXAMPLES, FRAMES, examples_for
from eru.neural.model import TinyClassifier, count_parameters
from eru.neural.representation import (
    ArgumentValue,
    EruRepresentation,
    RepresentationError,
)
from eru.neural.vocabulary import Vocabulary, tokenize


class VocabularyTests(unittest.TestCase):
    def test_tokenization_normalizes_words_and_keeps_punctuation(self) -> None:
        self.assertEqual(tokenize("Bob can fly!"), ("bob", "can", "fly", "!"))

    def test_vocabulary_encoding_uses_unknown_id_for_unseen_words(self) -> None:
        vocabulary = Vocabulary.from_texts(["Bob can fly."])
        self.assertEqual(vocabulary.encode("Bob can swim.")[2], 0)
        self.assertEqual(vocabulary.unknown_tokens("Bob can swim."), ("swim",))


class RepresentationTests(unittest.TestCase):
    def test_serialization_round_trip_preserves_semantic_core_fields(self) -> None:
        original = FRAMES[3].representation
        self.assertEqual(
            EruRepresentation.deserialize(original.serialize()),
            original,
        )
        self.assertIn('"predicate": "CAN"', original.serialize())
        self.assertIn("ACTION: FLY", original.format())

    def test_unresolved_referent_round_trip_preserves_lexical_identity(self) -> None:
        original = EruRepresentation(
            "CAN",
            (
                ArgumentValue("SUBJECT", "ZORVAX", "UNRESOLVED", "Zorvax"),
                ArgumentValue("ACTION", "GLORB", "UNRESOLVED", "glorb"),
            ),
            "POSITIVE",
            "INDIVIDUAL",
            "NONE",
        )
        decoded = EruRepresentation.deserialize(original.serialize())
        self.assertEqual(decoded, original)
        self.assertIn("surface_form", original.serialize())
        self.assertIn("UNRESOLVED: 'glorb'", original.format())

    def test_semantic_parser_adapter_preserves_only_out_of_vocabulary_slots(self) -> None:
        representation = EruRepresentation.from_semantic_text(
            "Zorvax can glorb.",
            unresolved_tokens=("zorvax", "glorb"),
        )
        by_role = {argument.role: argument for argument in representation.arguments}
        self.assertEqual(by_role["SUBJECT"].surface_form, "zorvax")
        self.assertEqual(by_role["ACTION"].surface_form, "glorb")
        self.assertTrue(
            all(
                argument.lexical_status == "UNRESOLVED"
                for argument in representation.arguments
            )
        )

    def test_malformed_or_incomplete_representations_are_rejected(self) -> None:
        with self.assertRaises(RepresentationError):
            EruRepresentation.deserialize("not-json")
        malformed = FRAMES[3].representation.to_dict()
        malformed["polarity"] = "MAYBE"
        with self.assertRaises(RepresentationError):
            EruRepresentation.deserialize(json.dumps(malformed))
        with self.assertRaises(RepresentationError):
            ArgumentValue("SUBJECT", "")
        with self.assertRaises(RepresentationError):
            ArgumentValue("SUBJECT", "GLORB", "UNRESOLVED")

    def test_semantic_core_compatible_roles_and_scope_are_retained(self) -> None:
        generic = next(frame for frame in FRAMES if frame.key == "bee_can_fly").representation
        self.assertEqual(
            [(argument.role, argument.referent) for argument in generic.arguments],
            [("ACTION", "FLY"), ("SUBJECT", "BEE")],
        )
        self.assertEqual(generic.scope, "KIND")
        self.assertEqual(generic.quantification, "GENERIC")


class DatasetAndModelTests(unittest.TestCase):
    def test_dataset_splits_are_disjoint_and_have_expected_sizes(self) -> None:
        train = examples_for("train")
        validation = examples_for("validation")
        test = examples_for("test")
        self.assertEqual((len(train), len(validation), len(test)), (48, 12, 24))
        self.assertEqual(len(EXAMPLES), 84)
        texts = [{example.english for example in split} for split in
                 (train, validation, test)]
        self.assertFalse(texts[0] & texts[1])
        self.assertFalse(texts[0] & texts[2])
        self.assertFalse(texts[1] & texts[2])
        training_vocabulary = Vocabulary.from_texts(
            tuple(example.english for example in train)
        )
        self.assertTrue(
            all(
                not training_vocabulary.unknown_tokens(example.english)
                for example in (*validation, *test)
            )
        )
        frame_keys = {example.frame_key for example in EXAMPLES}
        self.assertEqual(len(frame_keys), len(FRAMES))
        for frame_key in frame_keys:
            self.assertEqual(
                tuple(
                    sum(
                        example.frame_key == frame_key and example.split == split
                        for example in EXAMPLES
                    )
                    for split in ("train", "validation", "test")
                ),
                (4, 1, 2),
            )

    def test_frame_labels_preserve_polarity_and_quantification(self) -> None:
        self.assertNotEqual(
            next(frame for frame in FRAMES if frame.key == "bob_is_bee").representation,
            next(frame for frame in FRAMES if frame.key == "bob_not_bee").representation,
        )
        self.assertNotEqual(
            next(frame for frame in FRAMES if frame.key == "bob_can_fly").representation,
            next(frame for frame in FRAMES if frame.key == "bob_cannot_fly").representation,
        )
        every = next(frame for frame in FRAMES if frame.key == "every_bee_animal")
        some = next(frame for frame in FRAMES if frame.key == "some_bees_animal")
        self.assertEqual(every.representation.quantification, "EVERY")
        self.assertEqual(some.representation.quantification, "SOME")
        self.assertNotEqual(every.representation, some.representation)

    def test_model_is_small_and_constructs_with_the_expected_outputs(self) -> None:
        model = TinyClassifier(vocabulary_size=12, class_count=len(FRAMES))
        self.assertEqual(model.output.out_features, len(FRAMES))
        self.assertGreater(count_parameters(model), 0)
        self.assertLess(count_parameters(model), 2_000)


if __name__ == "__main__":
    unittest.main()
