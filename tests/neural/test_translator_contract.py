from __future__ import annotations

import unittest

from eru.neural.translator_contract import (
    TranslatorCBit,
    parse_translator_output,
    serialize_five_slot_cbit,
)


class TranslatorContractTests(unittest.TestCase):
    def test_valid_translation_is_typed_and_preserves_raw_output(self) -> None:
        raw = "ACT:\nASSERTION\n\nGRAPH:\n(DOG)-[:CAN]->(SWIM)\n\nREIFIED:\n"
        validation = parse_translator_output("Can a dog swim?", raw)

        self.assertTrue(validation.accepted)
        self.assertEqual(validation.output.act, "ASSERTION")
        self.assertEqual(len(validation.output.edges), 1)
        edge = validation.output.edges[0]
        self.assertEqual((edge.subject, edge.predicate, edge.object), ("DOG", "CAN", "SWIM"))
        self.assertEqual(validation.output.source, "Can a dog swim?")
        self.assertEqual(validation.output.raw, raw.strip())

    def test_malformed_translation_is_rejected_without_partial_output(self) -> None:
        validation = parse_translator_output(
            "A bee flies.",
            "ACT:\nASSERTION\n\nGRAPH:\n(BEE)-FLIES->(FLY)",
        )

        self.assertFalse(validation.accepted)
        self.assertIsNone(validation.output)
        self.assertTrue(any("malformed graph edge" in issue for issue in validation.issues))

    def test_cbit_modality_is_parsed_independently(self) -> None:
        raw = (
            "ACT:\nASSERTION\n\nCBITS:\n"
            "(ZOR MOVE NOTAPPLICABLEPARTCBIT MODIFIER=PAST MODALITY=CAPABILITY)"
        )
        validation = parse_translator_output("Zor could move.", raw)

        self.assertTrue(validation.accepted, validation.issues)
        cbit = validation.output.cbits[0]
        self.assertEqual(cbit.modifier, "PAST")
        self.assertEqual(cbit.modality, "CAPABILITY")
        representation = cbit.to_representation()
        self.assertIn(
            ("MODALITY", "CAPABILITY"),
            {(item.role, item.referent) for item in representation.arguments},
        )

    def test_named_slots_round_trip_modality(self) -> None:
        cbit = TranslatorCBit("ZOR", "MOVE", "NOTAPPLICABLEPARTCBIT", modifier="PAST", modality="CAPABILITY")
        serialized = serialize_five_slot_cbit(cbit)
        validation = parse_translator_output("Zor could move.", "ACT:\nASSERTION\n\nCBITS:\n" + serialized)

        self.assertTrue(validation.accepted, validation.issues)
        self.assertEqual(validation.output.cbits[0].modality, "CAPABILITY")

    def test_missing_graph_is_rejected(self) -> None:
        validation = parse_translator_output("Why?", "ACT:\nQUESTION")

        self.assertFalse(validation.accepted)
        self.assertTrue(any("missing GRAPH" in issue for issue in validation.issues))
