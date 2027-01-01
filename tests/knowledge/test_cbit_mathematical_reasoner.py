from __future__ import annotations

import json
import unittest
from decimal import Decimal

from eru.knowledge.core.cbit_mathematical_reasoner import CBitMathematicalReasoner
from eru.knowledge.core.semantic_core import EvidenceStance, SemanticCore
from eru.knowledge.core.structured_data import StructuredData
from eru.runtime.cbit_conversation import parse_cbit_tuple


class CBitMathematicalReasonerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.core = SemanticCore()
        self.problem = self.core.create_concept(label="PROBLEM_1")
        self.total_of_parts = self.core.create_concept(label="TOTAL_OF_PARTS")
        self.apples = self.core.create_concept(label="APPLES")
        self.relationship_cbit = self.core.create_cbit(
            self.problem.id, "MATHEMATICAL_RELATION", self.total_of_parts.id
        )
        self._assert_cbit(self.relationship_cbit)

    def _assert_cbit(self, cbit, stance=EvidenceStance.SUPPORTS):
        return self.core.create_evidence(
            cbit.id, stance, "test:cbit-mathematics", 1.0
        )

    def _operand(self, label, role, value, unit="ITEMS"):
        identity = self.core.create_concept(label=label)
        cbit = self.core.create_cbit(
            self.problem.id,
            "HAS_MATH_OPERAND",
            identity.id,
            fourth_component=self.apples.id,
            fourth_role=role,
            data=StructuredData(
                "QUANTITY", json.dumps({"value": str(value), "unit": unit})
            ),
        )
        self._assert_cbit(cbit)
        return cbit

    def test_documented_cbit_quantity_form_parses_without_flattening_roles(self):
        parsed = parse_cbit_tuple(
            '(PROBLEM_1 HAS_MATH_OPERAND PART_1 FOURTH=PART:APPLES '
            'DATA=QUANTITY:{"value":"3","unit":"ITEMS"})'
        )
        self.assertEqual(parsed.extra_role, "PART")
        self.assertEqual(parsed.extra_value, "APPLES")
        self.assertEqual(parsed.data.kind, "QUANTITY")
        self.assertEqual(json.loads(parsed.data.value), {
            "value": "3", "unit": "ITEMS",
        })

    def test_cbit_parts_are_interpreted_and_added(self):
        first = self._operand("PART_1", "PART", 3)
        second = self._operand("PART_2", "PART", 4)

        result = CBitMathematicalReasoner(self.core).solve(
            self.relationship_cbit.id
        )

        self.assertEqual(result.result.operation, "ADDITION")
        self.assertEqual(result.result.result, Decimal("7"))
        self.assertEqual(set(result.operand_ids), {first.id, second.id})
        self.assertTrue(result.verify(self.core))

    def test_net_change_uses_named_before_after_roles_not_storage_order(self):
        self.core = SemanticCore()
        self.problem = self.core.create_concept(label="PROBLEM_2")
        relation = self.core.create_concept(label="NET_CHANGE")
        self.apples = self.core.create_concept(label="APPLES")
        relation_cbit = self.core.create_cbit(
            self.problem.id, "MATHEMATICAL_RELATION", relation.id
        )
        self._assert_cbit(relation_cbit)
        after = self._operand("AFTER_ITEM", "AFTER", 9)
        before = self._operand("BEFORE_ITEM", "BEFORE", 4)

        result = CBitMathematicalReasoner(self.core).solve(relation_cbit.id)

        self.assertEqual(result.result.result, Decimal("5"))
        self.assertEqual(result.result.operand_roles, ("BEFORE", "AFTER"))
        self.assertTrue(result.verify(self.core))

    def test_equal_groups_uses_groups_and_each_roles(self):
        self.core = SemanticCore()
        self.problem = self.core.create_concept(label="PROBLEM_3")
        relation = self.core.create_concept(label="EQUAL_GROUPS")
        self.apples = self.core.create_concept(label="APPLES")
        rel = self.core.create_cbit(self.problem.id, "MATHEMATICAL_RELATION", relation.id)
        self._assert_cbit(rel)
        self._operand("EACH_GROUP", "EACH", 6)
        self._operand("GROUP_COUNT", "GROUPS", 4)

        result = CBitMathematicalReasoner(self.core).solve(rel.id)

        self.assertEqual(result.result.result, Decimal("24"))
        self.assertEqual(result.result.operand_roles, ("GROUPS", "EACH"))

    def test_equal_sharing_uses_total_and_groups_roles(self):
        self.core = SemanticCore()
        self.problem = self.core.create_concept(label="PROBLEM_6")
        relation = self.core.create_concept(label="EQUAL_SHARING")
        self.apples = self.core.create_concept(label="APPLES")
        relation_cbit = self.core.create_cbit(
            self.problem.id, "MATHEMATICAL_RELATION", relation.id
        )
        self._assert_cbit(relation_cbit)
        self._operand("GROUP_COUNT", "GROUPS", 4)
        self._operand("TOTAL_AMOUNT", "TOTAL", 20)

        result = CBitMathematicalReasoner(self.core).solve(relation_cbit.id)

        self.assertEqual(result.result.operation, "DIVISION")
        self.assertEqual(result.result.result, Decimal("5"))
        self.assertEqual(result.result.operand_roles, ("TOTAL", "GROUPS"))
        self.assertTrue(result.verify(self.core))

    def test_missing_relationship_evidence_is_refused(self):
        self.core = SemanticCore()
        self.problem = self.core.create_concept(label="PROBLEM_4")
        relation = self.core.create_concept(label="TOTAL_OF_PARTS")
        relationship_cbit = self.core.create_cbit(
            self.problem.id, "MATHEMATICAL_RELATION", relation.id
        )

        with self.assertRaisesRegex(ValueError, "relationship CBit must currently be supported"):
            CBitMathematicalReasoner(self.core).solve(relationship_cbit.id)

    def test_operand_without_quantity_data_is_refused(self):
        self._operand("PART_1", "PART", 3)
        identity = self.core.create_concept(label="PART_2")
        invalid = self.core.create_cbit(
            self.problem.id, "HAS_MATH_OPERAND", identity.id,
            fourth_component=self.apples.id, fourth_role="PART",
        )
        self._assert_cbit(invalid)

        with self.assertRaisesRegex(ValueError, "DATA=QUANTITY"):
            CBitMathematicalReasoner(self.core).solve(self.relationship_cbit.id)

    def test_operands_from_another_context_are_not_mixed_into_problem(self):
        identity = self.core.create_concept(label="OTHER_CONTEXT_PART")
        other_context_operand = self.core.create_cbit(
            self.problem.id,
            "HAS_MATH_OPERAND",
            identity.id,
            fourth_component=self.apples.id,
            fourth_role="PART",
            data=StructuredData(
                "QUANTITY", json.dumps({"value": "99", "unit": "ITEMS"})
            ),
            context="OTHER_CONTEXT",
        )
        self._assert_cbit(other_context_operand)

        with self.assertRaisesRegex(ValueError, "no HAS_MATH_OPERAND CBits"):
            CBitMathematicalReasoner(self.core).solve(self.relationship_cbit.id)

    def test_unsupported_rational_relation_is_not_guessed(self):
        self.core = SemanticCore()
        self.problem = self.core.create_concept(label="PROBLEM_5")
        relation = self.core.create_concept(label="SOMETHING_WITH_NUMBERS")
        cbit = self.core.create_cbit(
            self.problem.id, "MATHEMATICAL_RELATION", relation.id
        )
        self._assert_cbit(cbit)

        with self.assertRaisesRegex(ValueError, "unsupported mathematical relationship"):
            CBitMathematicalReasoner(self.core).solve(cbit.id)


    def _fresh_problem(self, relationship_label):
        self.core = SemanticCore()
        self.problem = self.core.create_concept(label="EXTRA_MATH_PROBLEM")
        self.apples = self.core.create_concept(label="MEASURED_THING")
        relation = self.core.create_concept(label=relationship_label)
        cbit = self.core.create_cbit(
            self.problem.id, "MATHEMATICAL_RELATION", relation.id
        )
        self._assert_cbit(cbit)
        return cbit

    def test_percent_of_uses_base_and_rate_roles(self):
        relation = self._fresh_problem("PERCENT_OF")
        self._operand("BASE_AMOUNT", "BASE", 200, "ITEMS")
        self._operand("PERCENT_RATE", "RATE", 15, "PERCENT")
        result = CBitMathematicalReasoner(self.core).solve(relation.id)
        self.assertEqual(result.result.result, Decimal("30.0"))
        self.assertEqual(result.result.result_unit, "ITEMS")
        self.assertTrue(result.verify(self.core))

    def test_percent_change_uses_before_and_after_roles(self):
        relation = self._fresh_problem("PERCENT_CHANGE")
        self._operand("AFTER_AMOUNT", "AFTER", 100, "ITEMS")
        self._operand("BEFORE_AMOUNT", "BEFORE", 80, "ITEMS")
        result = CBitMathematicalReasoner(self.core).solve(relation.id)
        self.assertEqual(result.result.result, Decimal("25.00"))
        self.assertEqual(result.result.result_unit, "PERCENT")
        self.assertTrue(result.verify(self.core))

    def test_rate_requires_time_and_calculates_quantity_per_time(self):
        relation = self._fresh_problem("RATE")
        self._operand("DURATION", "TIME", 3, "H")
        self._operand("DISTANCE", "QUANTITY", 150, "KM")
        result = CBitMathematicalReasoner(self.core).solve(relation.id)
        self.assertEqual(result.result.result, Decimal("50"))
        self.assertEqual(result.result.result_unit, "(KM/H)")
        self.assertTrue(result.verify(self.core))


if __name__ == "__main__":
    unittest.main()
