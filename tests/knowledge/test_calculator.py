import unittest
from decimal import Decimal

from eru.knowledge.core.calculator import (
    Calculator,
    calculate,
    calculate_with_trace,
)


class CalculatorTests(unittest.TestCase):
    def test_basic_arithmetic(self):
        cases = {
            "3 + 4": "7",
            "9 - 12": "-3",
            "6 * 7": "42",
            "8 / 2": "4",
            "2 ** 5": "32",
            "-(3 + 4) * 2": "-14",
            "2 + 3 * 4": "14",
            "(2 + 3) * 4": "20",
        }
        for expression, expected in cases.items():
            with self.subTest(expression=expression):
                self.assertEqual(calculate(expression), Decimal(expected))

    def test_explicit_generic_variables(self):
        self.assertEqual(
            Calculator().evaluate("x + y", {
                "x": 3,
                "y": Decimal("4"),
            }),
            Decimal("7"),
        )

    def test_missing_variables_are_not_invented(self):
        with self.assertRaisesRegex(ValueError, "no value was provided"):
            calculate("x + y", {"x": 3})

    def test_multi_operation_trace_preserves_evaluation_order(self):
        trace = calculate_with_trace("(x + y) * z - w", {
            "x": 3,
            "y": 4,
            "z": 2,
            "w": 5,
        })
        self.assertEqual(trace.result, Decimal("9"))
        self.assertEqual(
            [(step.operator, step.result) for step in trace.steps],
            [("+", Decimal("7")), ("*", Decimal("14")), ("-", Decimal("9"))],
        )
        self.assertTrue(trace.verify())

    def test_trace_verification_detects_modified_step(self):
        trace = calculate_with_trace("3 + 4 * 2")
        first = trace.steps[0]
        altered = type(first)(first.operator, first.operands, Decimal("999"))
        corrupted = type(trace)(
            trace.expression,
            trace.variables,
            (altered, *trace.steps[1:]),
            trace.result,
        )
        self.assertFalse(corrupted.verify())

    def test_rejects_arbitrary_python(self):
        for expression in (
            "__import__('os').system('echo unsafe')",
            "2.real",
            "[1, 2][0]",
            "sum((1, 2))",
            "True + 1",
        ):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                calculate(expression)

    def test_rejects_division_by_zero_and_unsafe_powers(self):
        for expression in ("1 / 0", "2 ** 101", "2 ** 1.5"):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                calculate(expression)

    def test_rejects_invalid_numeric_inputs(self):
        for value in (True, float("inf"), "NaN"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                calculate("x + 1", {"x": value})


if __name__ == "__main__":
    unittest.main()
