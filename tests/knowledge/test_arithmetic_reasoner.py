import unittest

from eru.knowledge.core.arithmetic_reasoner import (
    ArithmeticInput,
    ArithmeticReasoner,
)
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
    SemanticCore,
)


class ArithmeticReasonerTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.owner = self.core.create_concept(label="Owner")
        self.item = self.core.create_concept(label="Measured thing")

    def measured_input(self, value, unit="ITEMS", predicate="HAS_QUANTITY"):
        proposition = self.core.create_proposition(
            predicate,
            (
                Argument("SUBJECT", self.owner.id),
                Argument("OBJECT", self.item.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context=f"measurement-{value}",
        )
        evidence = self.core.create_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            "test observation",
            1.0,
        )
        self.core.record_quantity_measurement(
            proposition.id,
            evidence.id,
            value,
            unit,
        )
        return ArithmeticInput(
            f"x{value}",
            proposition.id,
            evidence.id,
        )

    def test_calculates_from_evidence_backed_measurements(self):
        first = self.measured_input(3)
        second = self.measured_input(4)
        result = ArithmeticReasoner(self.core).evaluate(
            "x3 + x4",
            {"x3": first, "x4": second},
        )
        self.assertEqual(str(result.value), "7")
        self.assertTrue(result.verify(self.core))
        self.assertEqual(len(result.trace.steps), 1)

    def test_rejects_unsupported_evidence(self):
        item = self.measured_input(3)
        self.core.create_evidence(
            item.proposition_id,
            EvidenceStance.CHALLENGES,
            "conflicting observation",
            1.0,
        )
        with self.assertRaisesRegex(ValueError, "unconflicted and supported"):
            ArithmeticReasoner(self.core).evaluate("x3 + 1", {"x3": item})

    def test_rejects_missing_measurement(self):
        proposition = self.core.create_proposition(
            "HAS_QUANTITY",
            (
                Argument("SUBJECT", self.owner.id),
                Argument("OBJECT", self.item.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        evidence = self.core.create_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            "test observation",
            1.0,
        )
        item = ArithmeticInput("x", proposition.id, evidence.id)
        with self.assertRaisesRegex(ValueError, "no matching quantity measurement"):
            ArithmeticReasoner(self.core).evaluate("x + 1", {"x": item})

    def test_rejects_mismatched_input_name(self):
        item = self.measured_input(3)
        with self.assertRaisesRegex(ValueError, "mapping key"):
            ArithmeticReasoner(self.core).evaluate("x3 + 1", {"wrong": item})

    def test_result_retains_verifiable_source_measurement(self):
        item = self.measured_input(3)
        result = ArithmeticReasoner(self.core).evaluate("x3 + 1", {"x3": item})
        self.assertTrue(result.verify(self.core))
        self.assertEqual(result.value, 4)


if __name__ == "__main__":
    unittest.main()
