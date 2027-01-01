import unittest

from eru.knowledge.core.mathematical_reasoner import (
    MathematicalDisposition,
    MathematicalProblem,
    MathematicalReasoner,
    MathematicalRelationship,
    QuantityOperand,
)
from eru.knowledge.core.semantic_core import (
    Argument, EvidenceStance, Polarity, Quantification, Scope, SemanticCore,
)


class MathematicalReasonerTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.owner = self.core.create_concept(label="John")
        self.apples = self.core.create_concept(label="apples")

    def operand(self, value, unit="ITEMS", role="VALUE"):
        proposition = self.core.create_proposition(
            "HAS_QUANTITY",
            (Argument("SUBJECT", self.owner.id), Argument("OBJECT", self.apples.id)),
            polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, "user", 1.0
        )
        self.core.record_quantity_measurement(proposition.id, evidence.id, value, unit)
        return QuantityOperand(proposition.id, evidence.id, role)

    def test_total_of_parts_selects_addition_and_verifies(self):
        a, b = self.operand(3, role="PART"), self.operand(4, role="PART")
        result = MathematicalReasoner(self.core).solve(
            MathematicalProblem(MathematicalRelationship.TOTAL_OF_PARTS, (a, b))
        )
        self.assertEqual(str(result.result), "7")
        self.assertEqual(result.operation, "ADDITION")
        self.assertTrue(result.verify(self.core))

    def test_net_change_preserves_operand_order(self):
        before = self.operand(3, role="BEFORE")
        after = self.operand(7, role="AFTER")
        result = MathematicalReasoner(self.core).solve(
            MathematicalProblem(MathematicalRelationship.NET_CHANGE, (before, after))
        )
        self.assertEqual(str(result.result), "4")
        self.assertEqual(result.trace.expression, "after - before")

    def test_total_converts_compatible_units(self):
        a, b = self.operand(1, "KG"), self.operand(500, "G")
        result = MathematicalReasoner(self.core).solve(
            MathematicalProblem(MathematicalRelationship.TOTAL_OF_PARTS, (a, b))
        )
        self.assertEqual(str(result.result), "1.5")
        self.assertEqual(result.result_unit, "KG")

    def test_incompatible_dimensions_are_rejected(self):
        a, b = self.operand(1, "KG"), self.operand(2, "M")
        with self.assertRaisesRegex(ValueError, "same dimension"):
            MathematicalReasoner(self.core).solve(
                MathematicalProblem(MathematicalRelationship.TOTAL_OF_PARTS, (a, b))
            )

    def test_multiplication_and_division_are_distinct_relationships(self):
        a, b = self.operand(3, role="GROUPS"), self.operand(4, role="EACH")
        reasoner = MathematicalReasoner(self.core)
        product = reasoner.solve(MathematicalProblem(
            MathematicalRelationship.EQUAL_GROUPS, (a, b)
        ))
        quotient = reasoner.solve(MathematicalProblem(
            MathematicalRelationship.EQUAL_SHARING, (b, a)
        ))
        self.assertEqual(str(product.result), "12")
        self.assertEqual(str(quotient.result), str(Decimal("1.3333333333333333333333333333333333333333333333333")))

    def test_ambiguous_relationship_does_not_guess(self):
        a, b = self.operand(3), self.operand(4)
        review = MathematicalReasoner(self.core).review(
            MathematicalProblem(None, (a, b))
        )
        self.assertIs(review.disposition, MathematicalDisposition.AMBIGUOUS_RELATIONSHIP)
        self.assertIsNone(review.result)

    def test_division_by_zero_is_refused(self):
        total, groups = self.operand(12), self.operand(0)
        with self.assertRaisesRegex(ValueError, "zero"):
            MathematicalReasoner(self.core).solve(
                MathematicalProblem(MathematicalRelationship.EQUAL_SHARING, (total, groups))
            )

    def test_challenged_operand_invalidates_result(self):
        a, b = self.operand(3), self.operand(4)
        result = MathematicalReasoner(self.core).solve(
            MathematicalProblem(MathematicalRelationship.TOTAL_OF_PARTS, (a, b))
        )
        self.core.create_evidence(a.proposition_id, EvidenceStance.CHALLENGES, "contrary", 1.0)
        self.assertFalse(result.verify(self.core))


if __name__ == "__main__":
    unittest.main()
