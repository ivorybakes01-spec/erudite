from __future__ import annotations

import json
import unittest
from decimal import Decimal

from eru.knowledge.core.cbit_math_expression import (
    CBitMathExpressionDeriver, EQUATION_DATA_KIND, EXPRESSION_DATA_KIND,
    RESULT_DATA_KIND, RESULT_PREDICATE, SYSTEM_DATA_KIND, INEQUALITY_DATA_KIND,\n    QUADRATIC_INEQUALITY_DATA_KIND,
)
from eru.knowledge.core.semantic_core import (
    EvidenceStance, KnowledgeStatus, PropositionAssessment, SemanticCore,
)
from eru.knowledge.core.structured_data import StructuredData


class CBitMathExpressionDeriverTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.problem = self.core.create_concept(label="MATH_PROBLEM")

    def source(self, predicate, kind, value):
        subject = self.core.create_concept(label=f"SUBJECT_{len(self.core.cbits())}")
        obj = self.core.create_concept(label=f"OBJECT_{len(self.core.cbits())}")
        cbit = self.core.create_cbit(
            subject.id, predicate, obj.id,
            context="SAT_PRACTICE",
            data=StructuredData(kind, json.dumps(value)),
        )
        self.core.create_evidence(cbit.id, EvidenceStance.SUPPORTS, "test", 1.0)
        return cbit

    def test_evaluates_fractional_arithmetic_expression(self):
        source = self.source(
            "MATHEMATICAL_EXPRESSION", EXPRESSION_DATA_KIND,
            {"expression": "(3/4 + 1/2) * 8", "variables": {}},
        )
        outcome = CBitMathExpressionDeriver(self.core).solve(source.id)
        payload = json.loads(outcome.payload)
        self.assertEqual(payload["kind"], "EXPRESSION")
        self.assertEqual(Decimal(payload["result"]), Decimal("10"))
        self.assertTrue(outcome.verify(self.core))
        self.assertEqual(self.core.status_for(outcome.result_cbit_id), KnowledgeStatus.PROVISIONAL)
        self.assertEqual(
            self.core.assessment_for(outcome.result_cbit_id),
            PropositionAssessment.INFERRED,
        )

    def test_evaluates_expression_with_explicit_variables(self):
        source = self.source(
            "MATHEMATICAL_EXPRESSION", EXPRESSION_DATA_KIND,
            {"expression": "2*x + y", "variables": {"x": "3", "y": "4"}},
        )
        outcome = CBitMathExpressionDeriver(self.core).solve(source.id)
        self.assertEqual(json.loads(outcome.payload)["result"], "10")
        self.assertTrue(outcome.verify(self.core))

    def test_solves_linear_and_quadratic_equations(self):
        cases = (
            ("2*x + 6 = 14", ["4"]),
            ("x**2 - 5*x + 6 = 0", ["2", "3"]),
        )
        for equation, expected in cases:
            with self.subTest(equation=equation):
                source = self.source(
                    "MATHEMATICAL_EQUATION", EQUATION_DATA_KIND,
                    {"equation": equation, "variable": "x"},
                )
                outcome = CBitMathExpressionDeriver(self.core).solve(source.id)
                self.assertEqual(json.loads(outcome.payload)["solutions"], expected)
                self.assertTrue(outcome.verify(self.core))

    def test_solves_higher_degree_equation_when_all_roots_are_rational(self):
        source = self.source(
            "MATHEMATICAL_EQUATION", EQUATION_DATA_KIND,
            {"equation": "x**3 - 6*x**2 + 11*x - 6 = 0", "variable": "x"},
        )
        outcome = CBitMathExpressionDeriver(self.core).solve(source.id)
        payload = json.loads(outcome.payload)
        self.assertEqual(payload["solutions"], ["1", "2", "3"])
        self.assertEqual(payload["method"], "RATIONAL_ROOT_THEOREM")
        self.assertTrue(outcome.verify(self.core))

    def test_refuses_unresolved_irrational_roots(self):
        source = self.source(
            "MATHEMATICAL_EQUATION", EQUATION_DATA_KIND,
            {"equation": "x**3 - 2 = 0", "variable": "x"},
        )
        with self.assertRaisesRegex(ValueError, "unresolved"):
            CBitMathExpressionDeriver(self.core).solve(source.id)

    def test_refuses_unsupported_data_shapes_and_unsafe_expression_syntax(self):
        malformed = self.source(
            "MATHEMATICAL_EXPRESSION", EXPRESSION_DATA_KIND,
            {"expression": "__import__('os').system('echo unsafe')", "variables": {}},
        )
        with self.assertRaises(ValueError):
            CBitMathExpressionDeriver(self.core).solve(malformed.id)
        extra = self.source(
            "MATHEMATICAL_EXPRESSION", EXPRESSION_DATA_KIND,
            {"expression": "2+2", "variables": {}, "answer": 4},
        )
        with self.assertRaisesRegex(ValueError, "exactly"):
            CBitMathExpressionDeriver(self.core).solve(extra.id)

    def test_requires_current_supporting_evidence(self):
        source = self.source(
            "MATHEMATICAL_EXPRESSION", EXPRESSION_DATA_KIND,
            {"expression": "2+2", "variables": {}},
        )
        evidence = self.core.active_evidence_for(source.id)[0]
        self.core.retract_evidence(evidence.id, actor="test", reason="withdrawn")
        with self.assertRaisesRegex(ValueError, "supported"):
            CBitMathExpressionDeriver(self.core).solve(source.id)

    def test_repeated_derivation_reuses_result(self):
        source = self.source(
            "MATHEMATICAL_EXPRESSION", EXPRESSION_DATA_KIND,
            {"expression": "6*7", "variables": {}},
        )
        deriver = CBitMathExpressionDeriver(self.core)
        first = deriver.solve(source.id)
        second = deriver.solve(source.id)
        self.assertEqual(first.result_cbit_id, second.result_cbit_id)
        self.assertEqual(first.derivation_id, second.derivation_id)
        self.assertEqual(len(self.core.derivations_for(first.result_cbit_id)), 1)
        self.assertTrue(first.verify(self.core))


    def test_solves_supported_cbit_linear_system(self):
        source = self.source(
            "MATHEMATICAL_SYSTEM", SYSTEM_DATA_KIND,
            {
                "equations": ["2*x + y = 11", "x - y = 1"],
                "variables": ["x", "y"],
            },
        )
        outcome = CBitMathExpressionDeriver(self.core).solve(source.id)
        payload = json.loads(outcome.payload)
        self.assertEqual(payload["kind"], "LINEAR_SYSTEM")
        self.assertEqual(payload["solutions"], {"x": "4", "y": "3"})
        self.assertTrue(outcome.verify(self.core))

    def test_cbit_linear_system_refuses_nonlinear_or_underdetermined_input(self):
        nonlinear = self.source(
            "MATHEMATICAL_SYSTEM", SYSTEM_DATA_KIND,
            {
                "equations": ["x*y = 6", "x + y = 5"],
                "variables": ["x", "y"],
            },
        )
        with self.assertRaisesRegex(ValueError, "nonlinear"):
            CBitMathExpressionDeriver(self.core).solve(nonlinear.id)
        underdetermined = self.source(
            "MATHEMATICAL_SYSTEM", SYSTEM_DATA_KIND,
            {"equations": ["x + y = 2"], "variables": ["x", "y"]},
        )
        with self.assertRaisesRegex(ValueError, "one equation per variable"):
            CBitMathExpressionDeriver(self.core).solve(underdetermined.id)

    def test_solves_supported_cbit_linear_inequality(self):
        source = self.source(
            "MATHEMATICAL_INEQUALITY", INEQUALITY_DATA_KIND,
            {"inequality": "-3*x + 6 < 0", "variable": "x"},
        )
        outcome = CBitMathExpressionDeriver(self.core).solve(source.id)
        payload = json.loads(outcome.payload)
        self.assertEqual(payload["kind"], "LINEAR_INEQUALITY")
        self.assertEqual(payload["solution_notation"], "x > 2")
        self.assertTrue(payload["verified"])
        self.assertTrue(outcome.verify(self.core))

    def test_cbit_linear_inequality_refuses_nonlinear_and_chained_input(self):
        nonlinear = self.source(
            "MATHEMATICAL_INEQUALITY", INEQUALITY_DATA_KIND,
            {"inequality": "x*x < 4", "variable": "x"},
        )
        with self.assertRaisesRegex(ValueError, "nonlinear"):
            CBitMathExpressionDeriver(self.core).solve(nonlinear.id)
        chained = self.source(
            "MATHEMATICAL_INEQUALITY", INEQUALITY_DATA_KIND,
            {"inequality": "1 < x < 5", "variable": "x"},
        )
        with self.assertRaisesRegex(ValueError, "exactly one"):
            CBitMathExpressionDeriver(self.core).solve(chained.id)


    def test_solves_supported_cbit_quadratic_inequality(self):
        source = self.source(
            "MATHEMATICAL_INEQUALITY", QUADRATIC_INEQUALITY_DATA_KIND,
            {"inequality": "x^2 - 5*x + 6 >= 0", "variable": "x"},
        )
        outcome = CBitMathExpressionDeriver(self.core).solve(source.id)
        payload = json.loads(outcome.payload)
        self.assertEqual(payload["kind"], "QUADRATIC_INEQUALITY")
        self.assertEqual(payload["solution_notation"], "x <= 2 or x >= 3")
        self.assertEqual(payload["roots"], ["2", "3"])
        self.assertTrue(payload["verified"])
        self.assertTrue(outcome.verify(self.core))

    def test_cbit_quadratic_inequality_refuses_unsupported_degree(self):
        source = self.source(
            "MATHEMATICAL_INEQUALITY", QUADRATIC_INEQUALITY_DATA_KIND,
            {"inequality": "x^3 < 5", "variable": "x"},
        )
        with self.assertRaises(ValueError):
            CBitMathExpressionDeriver(self.core).solve(source.id)


if __name__ == "__main__":
    unittest.main()
