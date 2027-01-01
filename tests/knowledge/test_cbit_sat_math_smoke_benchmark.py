"""Original SAT-style CBit mathematics smoke benchmark.

These are authored benchmark cases, not copied SAT questions. They test the
expression/equation engine only; they do not measure translation accuracy or
full SAT word-problem understanding.
"""
from __future__ import annotations

import json
import unittest
from decimal import Decimal

from eru.knowledge.core.cbit_math_expression import (
    CBitMathExpressionDeriver, EQUATION_DATA_KIND, EXPRESSION_DATA_KIND,
)
from eru.knowledge.core.semantic_core import EvidenceStance, SemanticCore
from eru.knowledge.core.structured_data import StructuredData


# kind, input payload, expected expression result OR equation roots
CASES = (
    ("EXPR", {"expression": "(3/4 + 1/2) * 8", "variables": {}}, "10"),
    ("EXPR", {"expression": "0.15 * 240", "variables": {}}, "36"),
    ("EXPR", {"expression": "0.8 * 85", "variables": {}}, "68"),
    ("EXPR", {"expression": "(4/5) * 35", "variables": {}}, "28"),
    ("EXPR", {"expression": "0.25 * 64", "variables": {}}, "16"),
    ("EXPR", {"expression": "80 * 1.15", "variables": {}}, "92"),
    ("EXPR", {"expression": "50 * 0.7", "variables": {}}, "35"),
    ("EXPR", {"expression": "48 * 5 / (5 + 3)", "variables": {}}, "30"),
    ("EXPR", {"expression": "(78 + 82 + 90 + 86) / 4", "variables": {}}, "84"),
    ("EXPR", {"expression": "2 * (14 + 9)", "variables": {}}, "46"),
    ("EXPR", {"expression": "13 * 8 / 2", "variables": {}}, "52"),
    ("EXPR", {"expression": "sqrt(5**2 + 12**2)", "variables": {}}, "13"),
    ("EXPR", {"expression": "(7 - 1) / (4 - 2)", "variables": {}}, "3"),
    ("EXPR", {"expression": "3*x - 5", "variables": {"x": "4"}}, "7"),
    ("EXPR", {"expression": "2**3 * 3**2", "variables": {}}, "72"),
    ("EXPR", {"expression": "7/8 - 1/4", "variables": {}}, "0.625"),
    ("EXPR", {"expression": "180 - 2*45", "variables": {}}, "90"),
    ("EXPR", {"expression": "2*pi*5", "variables": {}}, "31.41592653589793"),
    ("EQ", {"equation": "5*x - 7 = 18", "variable": "x"}, ("5",)),
    ("EQ", {"equation": "3*(x + 2) = 24", "variable": "x"}, ("6",)),
    ("EQ", {"equation": "x**2 - 7*x + 12 = 0", "variable": "x"}, ("3", "4")),
    ("EQ", {"equation": "x**2 = 49", "variable": "x"}, ("-7", "7")),
    ("EQ", {"equation": "x**3 - 6*x**2 + 11*x - 6 = 0", "variable": "x"}, ("1", "2", "3")),
)


class CBitSATMathSmokeBenchmarkTests(unittest.TestCase):
    def test_authored_sat_style_expression_and_equation_cases(self):
        passed = 0
        for index, (kind, payload, expected) in enumerate(CASES, start=1):
            with self.subTest(case=index, payload=payload):
                core = SemanticCore()
                subject = core.create_concept(label=f"SAT_PROBLEM_{index}")
                obj = core.create_concept(label=f"MATHEMATICAL_INPUT_{index}")
                data_kind = EXPRESSION_DATA_KIND if kind == "EXPR" else EQUATION_DATA_KIND
                cbit = core.create_cbit(
                    subject.id,
                    "MATHEMATICAL_EXPRESSION" if kind == "EXPR" else "MATHEMATICAL_EQUATION",
                    obj.id,
                    context="SAT_MATH_SMOKE_BENCHMARK",
                    data=StructuredData(data_kind, json.dumps(payload)),
                )
                core.create_evidence(cbit.id, EvidenceStance.SUPPORTS, "benchmark", 1.0)
                outcome = CBitMathExpressionDeriver(core).solve(cbit.id)
                self.assertTrue(outcome.verify(core))
                result = json.loads(outcome.payload)
                if kind == "EXPR":
                    actual = Decimal(result["result"])
                    target = Decimal(expected)
                    self.assertLessEqual(abs(actual - target), Decimal("1e-12"))
                else:
                    self.assertEqual(result["solutions"], list(expected))
                passed += 1
        self.assertEqual(passed, len(CASES))
        self.assertGreaterEqual(passed / len(CASES), 0.80)


if __name__ == "__main__":
    unittest.main()
