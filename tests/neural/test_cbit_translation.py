from __future__ import annotations

import unittest
from importlib.util import find_spec

if find_spec("torch") is None:
    raise unittest.SkipTest("optional neural tests require PyTorch; install requirements-neural.txt")

from eru.knowledge.core.semantic_core import CBitSize
from eru.neural.model import LoadedModel, TinyClassifier
from eru.neural.representation import EruRepresentation, RepresentationError
from eru.neural.sentence_to_eru import EnglishToEruTranslator
from eru.neural.translator_contract import parse_translator_output
from eru.neural.vocabulary import Vocabulary


class CBitTranslationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        sentences = (
            "Alice borrows the book.",
            "Alice borrows the book in the past.",
            "Alice paints the canvas blue.",
            "Alice paints the canvas blue in the past.",
            "Alice borrows the book from Carol in the past.",
        )
        vocabulary = Vocabulary.from_texts(sentences)
        loaded = LoadedModel(
            TinyClassifier(len(vocabulary.tokens), 1),
            vocabulary,
            ("unused-neural-label",),
        )
        cls.translator = EnglishToEruTranslator(loaded=loaded)

    def test_serialization_round_trip_preserves_all_cbit_sizes_and_roles(self) -> None:
        representations = (
            EruRepresentation.from_cbit_components(
                "ALICE", "BORROW", "BOOK_SPECIFIC"
            ),
            EruRepresentation.from_cbit_components(
                "ALICE", "BORROW", "BOOK_SPECIFIC", modifier="PAST"
            ),
            EruRepresentation.from_cbit_components(
                "ALICE",
                "PAINT",
                "CANVAS_SPECIFIC",
                fourth_component="BLUE",
                fourth_role="RESULT_COLOR",
            ),
            EruRepresentation.from_cbit_components(
                "ALICE",
                "PAINT",
                "CANVAS_SPECIFIC",
                fourth_component="BLUE",
                fourth_role="RESULT_COLOR",
                modifier="PAST",
            ),
        )
        self.assertEqual(
            tuple(item.cbit_size for item in representations),
            (
                CBitSize.TRIPLE,
                CBitSize.QUAD,
                CBitSize.QUAD,
                CBitSize.PENTA,
            ),
        )
        for representation in representations:
            with self.subTest(size=representation.cbit_size):
                self.assertEqual(
                    EruRepresentation.deserialize(representation.serialize()),
                    representation,
                )

    def test_unregistered_fourth_role_survives_wire_round_trip_as_ambiguous(self) -> None:
        representation = EruRepresentation.from_cbit_components(
            "ALICE",
            "UNREGISTERED",
            "BOOK_SPECIFIC",
            fourth_component="CAROL",
        )

        self.assertEqual(representation.cbit_size, CBitSize.QUAD)
        self.assertTrue(representation.fourth_role_ambiguous)
        restored = EruRepresentation.deserialize(representation.serialize())
        self.assertTrue(restored.fourth_role_ambiguous)
        self.assertEqual(restored.cbit_components()[-1].value, "CAROL")

    def test_translator_contract_accepts_role_typed_triple_quad_and_penta(self) -> None:
        output = parse_translator_output(
            "Alice painted the canvas blue in the past.",
            "ACT:\nASSERTION\n\nCBITS:\n"
            "(ALICE BORROW BOOK_SPECIFIC)\n"
            "(ALICE BORROW BOOK_SPECIFIC MODIFIER=PAST)\n"
            "(ALICE PAINT CANVAS_SPECIFIC FOURTH=RESULT_COLOR:BLUE)\n"
            "(ALICE PAINT CANVAS_SPECIFIC FOURTH=RESULT_COLOR:BLUE MODIFIER=PAST)\n"
            "(ALICE BORROW BOOK_SPECIFIC FOURTH=SOURCE:CAROL MODIFIER=PAST)",
        )

        self.assertTrue(output.accepted, output.issues)
        self.assertEqual(len(output.output.cbits), 5)
        self.assertEqual(
            tuple(item.to_representation().cbit_size for item in output.output.cbits),
            (
                CBitSize.TRIPLE,
                CBitSize.QUAD,
                CBitSize.QUAD,
                CBitSize.PENTA,
                CBitSize.PENTA,
            ),
        )
        self.assertEqual(
            output.output.cbits[-1].to_representation().cbit_components()[-2].role,
            "SOURCE",
        )

    def test_translator_contract_rejects_malformed_penta_and_bad_order(self) -> None:
        malformed = parse_translator_output(
            "Alice paints the canvas blue.",
            "ACT:\nASSERTION\n\nCBITS:\n"
            "(ALICE PAINT CANVAS_SPECIFIC FOURTH=RESULT_COLOR:BLUE MODIFIER=PAST "
            "EXTRA=VALUE)",
        )
        reversed_order = parse_translator_output(
            "Alice paints the canvas blue.",
            "ACT:\nASSERTION\n\nCBITS:\n"
            "(ALICE PAINT CANVAS_SPECIFIC MODIFIER=PAST "
            "FOURTH=RESULT_COLOR:BLUE)",
        )

        self.assertFalse(malformed.accepted)
        self.assertFalse(reversed_order.accepted)

    def test_translator_contract_enforces_canonical_optional_component_order(self) -> None:
        canonical = parse_translator_output(
            "Alice paints the canvas blue in the past.",
            "ACT:\nASSERTION\n\nCBITS:\n"
            "(ALICE PAINT CANVAS_SPECIFIC FOURTH=RESULT_COLOR:BLUE "
            "MODIFIER=PAST MODALITY=POSSIBLE)",
        )
        reversed_modifier = parse_translator_output(
            "Alice paints the canvas blue in the past.",
            "ACT:\nASSERTION\n\nCBITS:\n"
            "(ALICE PAINT CANVAS_SPECIFIC MODIFIER=PAST "
            "FOURTH=RESULT_COLOR:BLUE)",
        )
        reversed_modality = parse_translator_output(
            "Alice paints the canvas blue in the past.",
            "ACT:\nASSERTION\n\nCBITS:\n"
            "(ALICE PAINT CANVAS_SPECIFIC FOURTH=RESULT_COLOR:BLUE "
            "MODALITY=POSSIBLE MODIFIER=PAST)",
        )

        self.assertTrue(canonical.accepted, canonical.issues)
        self.assertFalse(reversed_modifier.accepted)
        self.assertFalse(reversed_modality.accepted)

    def test_english_translation_produces_each_shape_without_fragmenting_events(self) -> None:
        cases = (
            ("Alice borrows the book.", CBitSize.TRIPLE, ()),
            (
                "Alice borrows the book in the past.",
                CBitSize.QUAD,
                ("MODIFIER",),
            ),
            (
                "Alice paints the canvas blue.",
                CBitSize.QUAD,
                ("RESULT_COLOR",),
            ),
            (
                "Alice paints the canvas blue in the past.",
                CBitSize.PENTA,
                ("RESULT_COLOR", "MODIFIER"),
            ),
            (
                "Alice borrows the book from Carol in the past.",
                CBitSize.PENTA,
                ("SOURCE", "MODIFIER"),
            ),
        )
        for sentence, expected_size, expected_optional_roles in cases:
            with self.subTest(sentence=sentence):
                translated = self.translator.translate(sentence)
                self.assertTrue(translated.accepted, translated.failure)
                self.assertEqual(translated.method, "semantic_parser")
                self.assertEqual(translated.representation.cbit_size, expected_size)
                self.assertEqual(
                    tuple(
                        component.role
                        for component in translated.representation.cbit_components()[3:]
                    ),
                    expected_optional_roles,
                )
                self.assertEqual(
                    EruRepresentation.deserialize(
                        translated.representation.serialize()
                    ),
                    translated.representation,
                )

    def test_cbit_representation_rejects_more_than_five_components(self) -> None:
        with self.assertRaises(RepresentationError):
            EruRepresentation(
                "PAINT",
                (
                    # The fourth semantic component and modifier are the only
                    # legal additions to SUBJECT and OBJECT.
                    *(
                        EruRepresentation.from_cbit_components(
                            "ALICE",
                            "PAINT",
                            "CANVAS_SPECIFIC",
                            fourth_component="BLUE",
                            fourth_role="RESULT_COLOR",
                            modifier="PAST",
                        ).arguments
                    ),
                    # A second semantic component would exceed the CBit shape.
                    EruRepresentation.from_cbit_components(
                        "ALICE",
                        "PAINT",
                        "CANVAS_SPECIFIC",
                        fourth_component="RED",
                        fourth_role="ALT_RESULT",
                    ).arguments[2],
                ),
                "POSITIVE",
                "INDIVIDUAL",
                "NONE",
            ).cbit_components()


if __name__ == "__main__":
    unittest.main()
