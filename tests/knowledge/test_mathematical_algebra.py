import unittest
from decimal import Decimal
from fractions import Fraction

from eru.knowledge.core.mathematical_algebra import Polynomial, solve_polynomial_equation_with_rational_roots
from eru.knowledge.core.mathematical_expression import parse_equation, parse_expression


class PolynomialAlgebraTests(unittest.TestCase):
    def polynomial(self, source):
        return Polynomial.from_expression(parse_expression(source), "x")

    def test_expansion_multiplies_polynomials_exactly(self):
        result = self.polynomial("(x + 2) * (x - 3)")
        self.assertEqual(result.coefficients, (Fraction(-6), Fraction(-1), Fraction(1)))
        self.assertEqual(result.to_expression().evaluate({"x": 5}), Fraction(14))

    def test_like_terms_and_zero_coefficients_are_combined(self):
        result = self.polynomial("3*x^2 + 2*x - x^2 + 5*x - 7")
        self.assertEqual(result.coefficients, (Fraction(-7), Fraction(7), Fraction(2)))

    def test_exact_fractional_coefficients(self):
        result = self.polynomial("(x + 1/2) * (x - 1/3)")
        self.assertEqual(result.coefficients, (Fraction(-1, 6), Fraction(1, 6), Fraction(1)))

    def test_polynomial_derivative(self):
        result = self.polynomial("4*x^3 - 3*x^2 + 2*x - 9").derivative()
        self.assertEqual(result.coefficients, (Fraction(2), Fraction(-6), Fraction(12)))

    def test_polynomial_power_is_bounded_and_exact(self):
        result = self.polynomial("(x + 1)^3")
        self.assertEqual(result.coefficients, tuple(map(Fraction, (1, 3, 3, 1))))
        with self.assertRaisesRegex(ValueError, "0 to 16"):
            self.polynomial("x^17")

    def test_rational_root_factorization_keeps_multiplicity(self):
        result = self.polynomial("(x - 2)^2 * (x + 3)")
        factorization = result.factor_rational_roots()
        self.assertEqual(factorization.rational_roots, (Fraction(-3), Fraction(2), Fraction(2)))
        self.assertTrue(factorization.verify())
        self.assertEqual(factorization.residual.coefficients, (Fraction(1),))

    def test_irrational_residual_is_not_approximated(self):
        result = self.polynomial("x^2 - 2")
        factorization = result.factor_rational_roots()
        self.assertEqual(factorization.rational_roots, ())
        self.assertEqual(factorization.residual, result)
        self.assertTrue(factorization.verify())


    def test_cubic_with_all_rational_roots_is_solved_exactly(self):
        equation = parse_equation("x^3 - 6*x^2 + 11*x - 6 = 0")
        solution = solve_polynomial_equation_with_rational_roots(equation, "x")
        self.assertEqual(solution.values, (Decimal(1), Decimal(2), Decimal(3)))
        self.assertEqual(solution.method, "RATIONAL_ROOT_THEOREM")
        self.assertTrue(solution.verify())

    def test_cubic_with_irrational_residual_is_refused(self):
        equation = parse_equation("x^3 - 2 = 0")
        with self.assertRaisesRegex(ValueError, "unresolved"):
            solve_polynomial_equation_with_rational_roots(equation, "x")

    def test_polynomial_identity_is_not_misreported_as_a_solution(self):
        equation = parse_equation("x^2 + 2*x + 1 = (x + 1)^2")
        with self.assertRaisesRegex(ValueError, "infinitely many"):
            solve_polynomial_equation_with_rational_roots(equation, "x")

    def test_non_polynomial_and_unbound_inputs_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "functions"):
            self.polynomial("sqrt(x)")
        with self.assertRaisesRegex(ValueError, "unbound"):
            Polynomial.from_expression(parse_expression("x + y"), "x")

    def test_polynomials_with_different_variables_cannot_mix(self):
        x = Polynomial("x", (Fraction(1), Fraction(1)))
        y = Polynomial("y", (Fraction(1), Fraction(1)))
        with self.assertRaisesRegex(ValueError, "variables"):
            _ = x + y

    def test_coefficient_size_limit_is_enforced(self):
        with self.assertRaisesRegex(ValueError, "size limit"):
            Polynomial("x", (Fraction(1, 2**5000), Fraction(1)))

    def test_rational_roots_work_with_fractional_coefficients(self):
        result = self.polynomial("1/2*x^2 - 1/2*x - 1")
        factorization = result.factor_rational_roots()
        self.assertEqual(factorization.rational_roots, (Fraction(-1), Fraction(2)))
        self.assertTrue(factorization.verify())


if __name__ == "__main__":
    unittest.main()
