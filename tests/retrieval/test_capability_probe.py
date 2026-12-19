"""Tests for the read-only capability measurement harness."""

from __future__ import annotations

import unittest

from eru.tools.capability_probe import (
    CapabilityProbe,
    FailureCategory,
    HELD_OUT_INPUTS,
    ProbeStage,
)
from eru.language.parser import Triple


class CapabilityProbeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.probe = CapabilityProbe((
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
        ))

    def test_supported_question_reaches_knowledge(self) -> None:
        record = self.probe.inspect("Can a dog breathe?")

        self.assertEqual(record.stage, ProbeStage.KNOWLEDGE)
        self.assertEqual(record.category, FailureCategory.WORKS)
        self.assertEqual(record.knowledge_status, "SUPPORTED")
        self.assertEqual(record.information_need.obj, "BREATHE")
        self.assertFalse(record.wrote_knowledge)

    def test_unknown_question_reaches_knowledge_without_becoming_negative(self) -> None:
        record = self.probe.inspect("Can a dog teleport?")

        self.assertEqual(record.stage, ProbeStage.KNOWLEDGE)
        self.assertEqual(record.category, FailureCategory.KNOWLEDGE_UNKNOWN)
        self.assertEqual(record.knowledge_status, "UNKNOWN")
        self.assertFalse(record.wrote_knowledge)

    def test_incomplete_and_ambiguous_inputs_stop_at_language(self) -> None:
        incomplete = self.probe.inspect("The blue one.")
        ambiguous = self.probe.inspect("I saw her duck.")

        self.assertEqual(incomplete.category, FailureCategory.INCOMPLETE)
        self.assertEqual(incomplete.stage, ProbeStage.LANGUAGE)
        self.assertEqual(ambiguous.category, FailureCategory.AMBIGUOUS)
        self.assertEqual(ambiguous.stage, ProbeStage.LANGUAGE)

    def test_unsupported_nested_statement_is_not_extracted_or_queried(self) -> None:
        record = self.probe.inspect("John said that the dog cannot fly.")

        self.assertEqual(record.stage, ProbeStage.LANGUAGE)
        self.assertEqual(record.category, FailureCategory.LANGUAGE_UNSUPPORTED)
        self.assertIsNone(record.knowledge_status)
        self.assertFalse(record.wrote_knowledge)

    def test_supported_statement_reaches_extraction_only(self) -> None:
        record = self.probe.inspect("A dog is an animal.")

        self.assertEqual(record.stage, ProbeStage.EXTRACTION)
        self.assertEqual(record.category, FailureCategory.WORKS)
        self.assertEqual(record.extraction_disposition, "EXTRACTABLE_ASSERTION")
        self.assertIsNone(record.knowledge_status)
        self.assertFalse(record.wrote_knowledge)

    def test_probe_does_not_mutate_its_fixture(self) -> None:
        before = self.probe.inspect_all((
            "Can a dog breathe?",
            "Can a dog teleport?",
        ))

        self.probe.inspect_all((
            "A dog is an animal.",
            "John said that the dog cannot fly.",
        ))

        after = self.probe.inspect_all(("Can a dog breathe?",))
        self.assertEqual(after[0].knowledge_status, before[0].knowledge_status)
        self.assertEqual(after[0].category, before[0].category)

    def test_measurements_keep_understanding_boundaries_separate(self) -> None:
        records = self.probe.inspect_all((
            "A dog is an animal.",
            "The blue one.",
            "I saw her duck.",
            "John said that the dog cannot fly.",
            "Can a dog teleport?",
        ))
        measurements = self.probe.measure(records)

        self.assertEqual(measurements.total, 5)
        self.assertEqual(measurements.form_classified, 5)
        self.assertEqual(measurements.structurally_classified, 2)
        self.assertEqual(measurements.fallback_classified, 3)
        self.assertEqual(measurements.semantic_structured, 4)
        self.assertEqual(measurements.semantically_understood, 2)
        self.assertEqual(measurements.extractable, 1)
        self.assertEqual(measurements.ambiguous, 1)
        self.assertEqual(measurements.unsupported, 1)
        self.assertEqual(measurements.percentages()["extractable"], 20.0)

    def test_held_out_corpus_reports_generalization_without_mutating_classifier(self) -> None:
        texts = tuple(text for family in HELD_OUT_INPUTS.values() for text in family)
        records = self.probe.inspect_all(texts)
        measurements = self.probe.measure(records)

        self.assertEqual(measurements.total, 16)
        self.assertEqual(measurements.structurally_classified, 11)
        self.assertEqual(measurements.fallback_classified, 5)
        self.assertEqual(measurements.semantically_understood, 12)
        self.assertEqual(measurements.extractable, 0)


if __name__ == "__main__":
    unittest.main()
