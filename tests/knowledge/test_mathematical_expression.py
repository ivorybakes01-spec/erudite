import unittest
from decimal import Decimal, localcontext

from eru.knowledge.core.mathematical_expression import (
    MathExpression,
    MathNodeKind,
    parse_equation,
    parse_expression,
    solve_polynomial_equation,
)


class MathematicalExpressionTests(unittest.TestCase):
    def test_expression_is_preserved_symbolically(self):
        expression = parse_expression("sqrt(43)")
        self.assertIs(expression.kind, MathNodeKind.FUNCTION)
        self.assertEqual(expression.to_notation(), "sqrt(43)")
        with localcontext() as context:
            context.prec = 50
            expected = Decimal(43).sqrt()
        self.assertEqual(expression.evaluate(), expected)

    def test_equation_parser_accepts_whitespace_around_equals(self):
        equation = parse_equation("2*x + 4 = 10")
        self.assertEqual(equation.right.evaluate(), Decimal(10))

    def test_nested_expression_evaluation(self):
        expression = parse_expression("(3 + 5) * sqrt(4) - 2^3")
        self.assertEqual(expression.evaluate(), Decimal(8))

    def test_rational_expression_arithmetic_is_exact(self):
        expression = parse_expression("(7/8 + 5/12)*24 - 3^3")
        self.assertEqual(expression.evaluate(), Decimal(4))

    def test_pi_and_e_are_available_as_constants(self):
        self.assertTrue(parse_expression("pi").evaluate() > Decimal("3.14"))
        self.assertTrue(parse_expression("e").evaluate() > Decimal("2.71"))

    def test_variables_are_explicit(self):
        expression = parse_expression("x^2 + 2*x + 1")
        self.assertEqual(expression.evaluate({"x": 3}), Decimal(16))
        with self.assertRaisesRegex(ValueError, "no value"):
            expression.evaluate()

    def test_linear_equation_solution_is_verified(self):
        equation = parse_equation("2*x + 4 = 10")
        solution = solve_polynomial_equation(equation, "x")
        self.assertEqual(solution.values, (Decimal(3),))
        self.assertTrue(solution.verify())

    def test_quadratic_equation_returns_both_real_roots(self):
        equation = parse_equation("x^2 - 5*x + 6 = 0")
        solution = solve_polynomial_equation(equation, "x")
        self.assertEqual(solution.values, (Decimal(2), Decimal(3)))
        self.assertTrue(solution.verify())

    def test_repeated_quadratic_root_is_not_duplicated(self):
        solution = solve_polynomial_equation(parse_equation("x^2 - 2*x + 1 = 0"), "x")
        self.assertEqual(solution.values, (Decimal(1),))

    def test_non_real_quadratic_roots_are_reported(self):
        with self.assertRaisesRegex(ValueError, "no real solutions"):
            solve_polynomial_equation(parse_equation("x^2 + 1 = 0"), "x")

    def test_non_polynomial_equation_is_not_sent_to_polynomial_solver(self):
        with self.assertRaisesRegex(ValueError, "non-polynomial"):
            solve_polynomial_equation(parse_equation("sqrt(x) = 3"), "x")

    def test_domain_errors_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "non-negative"):
            parse_expression("sqrt(-1)").evaluate()
        with self.assertRaises(ZeroDivisionError):
            parse_expression("1/0").evaluate()

    def test_unsafe_python_syntax_is_rejected(self):
        for source in ("__import__('os')", "x.real", "[1, 2]", "sqrt(x, y)"):
            with self.subTest(source=source):
                with self.assertRaises(ValueError):
                    parse_expression(source)

    def test_functions_and_trigonometry(self):
        self.assertEqual(parse_expression("factorial(5)").evaluate(), Decimal(120))
        self.assertEqual(parse_expression("max(2, 7)").evaluate(), Decimal(7))
        self.assertEqual(parse_expression("sin(0)").evaluate(), Decimal(0))


    def test_linear_system_uses_gaussian_elimination_and_verifies(self):
        from eru.knowledge.core.mathematical_expression import solve_linear_system
        equations = (
            parse_equation("2*x + y = 11"),
            parse_equation("x - y = 1"),
        )
        solution = solve_linear_system(equations, ("x", "y"))
        self.assertEqual(solution.as_mapping(), {"x": Decimal(4), "y": Decimal(3)})
        self.assertTrue(solution.verify())

    def test_three_variable_fractional_solution_verifies(self):
        from eru.knowledge.core.mathematical_expression import solve_linear_system
        equations = (
            parse_equation("x + y + z = 12"),
            parse_equation("2*x - y + 3*z = 19"),
            parse_equation("-x + 4*y + z = 10"),
        )
        solution = solve_linear_system(equations, ("x", "y", "z"))
        self.assertEqual(
            solution.as_mapping(),
            {
                "x": Decimal("5.3636363636363636363636363636363636363636363636364"),
                "y": Decimal("2.9090909090909090909090909090909090909090909090909"),
                "z": Decimal("3.7272727272727272727272727272727272727272727272727"),
            },
        )
        self.assertTrue(solution.verify())

    def test_linear_system_refuses_non_linear_equations(self):
        from eru.knowledge.core.mathematical_expression import solve_linear_system
        equations = (
            parse_equation("x*y = 6"),
            parse_equation("x + y = 5"),
        )
        with self.assertRaisesRegex(ValueError, "nonlinear"):
            solve_linear_system(equations, ("x", "y"))

    def test_linear_system_refuses_singular_and_underdetermined_systems(self):
        from eru.knowledge.core.mathematical_expression import solve_linear_system
        singular = (
            parse_equation("x + y = 2"),
            parse_equation("2*x + 2*y = 4"),
        )
        with self.assertRaisesRegex(ValueError, "no unique solution"):
            solve_linear_system(singular, ("x", "y"))
        with self.assertRaisesRegex(ValueError, "one equation per variable"):
            solve_linear_system((parse_equation("x + y = 2"),), ("x", "y"))

    def test_linear_inequality_solves_and_reverses_negative_coefficient(self):
        from eru.knowledge.core.mathematical_expression import parse_inequality, solve_linear_inequality
        left, relation, right = parse_inequality("2*x + 4 <= 10")
        solution = solve_linear_inequality(left, relation, right, "x")
        self.assertEqual((solution.relation, solution.boundary), ("<=", Decimal(3)))
        self.assertTrue(solution.contains(3))
        self.assertFalse(solution.contains(4))
        left, relation, right = parse_inequality("-3*x + 6 < 0")
        solution = solve_linear_inequality(left, relation, right, "x")
        self.assertEqual((solution.relation, solution.boundary), (">", Decimal(2)))
        self.assertTrue(solution.contains(3))
        self.assertFalse(solution.contains(2))

    def test_linear_inequality_supports_fractional_boundary_and_strictness(self):
        from eru.knowledge.core.mathematical_expression import parse_inequality, solve_linear_inequality
        left, relation, right = parse_inequality("x/2 > 1/3")
        solution = solve_linear_inequality(left, relation, right, "x")
        with localcontext() as context:
            context.prec = 50
            expected = Decimal(2) / Decimal(3)
        self.assertLess(abs(solution.boundary - expected), Decimal("1e-48"))
        self.assertFalse(solution.contains(solution.boundary))
        self.assertTrue(solution.contains(1))

    def test_linear_inequality_refuses_nonlinear_and_constant_cases(self):
        from eru.knowledge.core.mathematical_expression import parse_inequality, solve_linear_inequality
        left, relation, right = parse_inequality("x*x < 4")
        with self.assertRaisesRegex(ValueError, "nonlinear"):
            solve_linear_inequality(left, relation, right, "x")
        left, relation, right = parse_inequality("2 + 3 < 9")
        with self.assertRaisesRegex(ValueError, "no variable boundary"):
            solve_linear_inequality(left, relation, right, "x")

    def test_inequality_parser_rejects_chained_comparisons(self):
        from eru.knowledge.core.mathematical_expression import parse_inequality
        with self.assertRaisesRegex(ValueError, "exactly one"):
            parse_inequality("1 < x < 5")


    def test_quadratic_inequality_finds_outside_and_inside_intervals(self):
        from eru.knowledge.core.mathematical_expression import parse_inequality, solve_quadratic_inequality
        left, relation, right = parse_inequality("x^2 - 5*x + 6 >= 0")
        outside = solve_quadratic_inequality(left, relation, right, "x")
        self.assertEqual(outside.solution_notation, "x <= 2 or x >= 3")
        self.assertTrue(outside.contains(1))
        self.assertTrue(outside.contains(2))
        self.assertFalse(outside.contains(Decimal("2.5")))
        self.assertTrue(outside.contains(3))
        left, relation, right = parse_inequality("x^2 - 5*x + 6 < 0")
        inside = solve_quadratic_inequality(left, relation, right, "x")
        self.assertEqual(inside.solution_notation, "2 < x < 3")
        self.assertTrue(inside.contains(Decimal("2.5")))
        self.assertFalse(inside.contains(2))

    def test_quadratic_inequality_handles_repeated_and_no_real_roots(self):
        from eru.knowledge.core.mathematical_expression import parse_inequality, solve_quadratic_inequality
        left, relation, right = parse_inequality("(x - 2)^2 <= 0")
        repeated = solve_quadratic_inequality(left, relation, right, "x")
        self.assertEqual(repeated.solution_notation, "x = 2")
        self.assertTrue(repeated.contains(2))
        self.assertFalse(repeated.contains(Decimal("2.1")))
        left, relation, right = parse_inequality("x^2 + 1 > 0")
        all_values = solve_quadratic_inequality(left, relation, right, "x")
        self.assertEqual(all_values.solution_notation, "ALL_REAL")
        self.assertTrue(all_values.contains(-100))
        left, relation, right = parse_inequality("x^2 + 1 < 0")
        no_values = solve_quadratic_inequality(left, relation, right, "x")
        self.assertEqual(no_values.solution_notation, "NO_REAL_VALUES")
        self.assertFalse(no_values.contains(0))

    def test_quadratic_inequality_refuses_non_quadratic_input(self):
        from eru.knowledge.core.mathematical_expression import parse_inequality, solve_quadratic_inequality
        left, relation, right = parse_inequality("2*x + 1 < 5")
        with self.assertRaisesRegex(ValueError, "degree-two"):
            solve_quadratic_inequality(left, relation, right, "x")
        left, relation, right = parse_inequality("x^3 < 5")
        with self.assertRaises(ValueError):
            solve_quadratic_inequality(left, relation, right, "x")


if __name__ == "__main__":
    unittest.main()
