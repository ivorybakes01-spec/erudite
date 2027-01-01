"""Exact rational polynomial algebra for Eru's mathematical expression trees.

This module performs bounded symbolic polynomial operations. It never uses
floating-point arithmetic for coefficients and never silently approximates
irrational roots.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
from math import gcd, isqrt, lcm
from typing import Iterable

from .mathematical_expression import EquationSolution, MathEquation, MathExpression, MathNodeKind


_MAX_DEGREE = 32
_MAX_BITS = 4096
_MAX_POWER = 16
_MAX_ROOT_CANDIDATES = 4096


def _fraction(value: Fraction | Decimal | int | str) -> Fraction:
    if isinstance(value, bool):
        raise ValueError("boolean is not a polynomial coefficient")
    if isinstance(value, Fraction):
        result = value
    elif isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("coefficient must be finite")
        result = Fraction(value)
    elif isinstance(value, (int, str)):
        try:
            result = Fraction(value)
        except (ValueError, ZeroDivisionError) as error:
            raise ValueError("invalid rational coefficient") from error
    else:
        raise ValueError("coefficient must be rational")
    if result.numerator.bit_length() > _MAX_BITS or result.denominator.bit_length() > _MAX_BITS:
        raise ValueError("coefficient exceeds the supported size limit")
    return result


@dataclass(frozen=True)
class Polynomial:
    """A univariate polynomial with exact rational coefficients, low degree first."""
    variable: str
    coefficients: tuple[Fraction, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.variable, str) or not self.variable.isidentifier():
            raise ValueError("polynomial variable must be a valid identifier")
        values = tuple(_fraction(x) for x in self.coefficients)
        if not values:
            values = (Fraction(0),)
        while len(values) > 1 and values[-1] == 0:
            values = values[:-1]
        if len(values) - 1 > _MAX_DEGREE:
            raise ValueError("polynomial degree exceeds the supported limit")
        object.__setattr__(self, "coefficients", values)

    @property
    def degree(self) -> int:
        return -1 if self.is_zero else len(self.coefficients) - 1

    @property
    def is_zero(self) -> bool:
        return len(self.coefficients) == 1 and self.coefficients[0] == 0

    @classmethod
    def from_expression(cls, expression: MathExpression, variable: str) -> "Polynomial":
        if not isinstance(expression, MathExpression):
            raise TypeError("expression must be a MathExpression")
        if not variable.isidentifier():
            raise ValueError("variable must be a valid identifier")
        return cls(variable, tuple(_to_coefficients(expression, variable)))

    def _same_variable(self, other: "Polynomial") -> None:
        if not isinstance(other, Polynomial) or other.variable != self.variable:
            raise ValueError("polynomial variables must match")

    def __add__(self, other: "Polynomial") -> "Polynomial":
        self._same_variable(other)
        size = max(len(self.coefficients), len(other.coefficients))
        return Polynomial(self.variable, tuple(
            (self.coefficients[i] if i < len(self.coefficients) else 0)
            + (other.coefficients[i] if i < len(other.coefficients) else 0)
            for i in range(size)
        ))

    def __neg__(self) -> "Polynomial":
        return Polynomial(self.variable, tuple(-x for x in self.coefficients))

    def __sub__(self, other: "Polynomial") -> "Polynomial":
        return self + (-other)

    def __mul__(self, other: "Polynomial") -> "Polynomial":
        self._same_variable(other)
        if self.degree + other.degree > _MAX_DEGREE:
            raise ValueError("polynomial product exceeds the degree limit")
        result = [Fraction(0)] * (len(self.coefficients) + len(other.coefficients) - 1)
        for i, left in enumerate(self.coefficients):
            for j, right in enumerate(other.coefficients):
                result[i + j] += left * right
        return Polynomial(self.variable, tuple(result))

    def scale(self, factor: Fraction | Decimal | int | str) -> "Polynomial":
        scalar = _fraction(factor)
        return Polynomial(self.variable, tuple(x * scalar for x in self.coefficients))

    def power(self, exponent: int) -> "Polynomial":
        if isinstance(exponent, bool) or not isinstance(exponent, int) or not 0 <= exponent <= _MAX_POWER:
            raise ValueError("polynomial exponent must be an integer from 0 to 16")
        if self.degree * exponent > _MAX_DEGREE:
            raise ValueError("polynomial power exceeds the degree limit")
        result = Polynomial(self.variable, (Fraction(1),))
        base = self
        n = exponent
        while n:
            if n & 1:
                result = result * base
            n >>= 1
            if n:
                base = base * base
        return result

    def derivative(self) -> "Polynomial":
        if self.degree <= 0:
            return Polynomial(self.variable, (Fraction(0),))
        return Polynomial(self.variable, tuple(
            self.coefficients[i] * i for i in range(1, len(self.coefficients))
        ))

    def evaluate(self, value: Fraction | Decimal | int | str) -> Fraction:
        x = _fraction(value)
        total = Fraction(0)
        for coefficient in reversed(self.coefficients):
            total = total * x + coefficient
        return total

    def to_expression(self) -> MathExpression:
        terms: list[MathExpression] = []
        x = MathExpression.variable(self.variable)
        for power, coefficient in enumerate(self.coefficients):
            if coefficient == 0:
                continue
            coefficient_expr = _fraction_expression(coefficient)
            if power == 0:
                term = coefficient_expr
            else:
                variable_term = x if power == 1 else MathExpression(
                    MathNodeKind.POWER, "**", (x, MathExpression.number(power))
                )
                term = variable_term if coefficient == 1 else MathExpression(
                    MathNodeKind.MULTIPLY, "*", (coefficient_expr, variable_term)
                )
            terms.append(term)
        if not terms:
            return MathExpression.number(0)
        result = terms[0]
        for term in terms[1:]:
            result = MathExpression(MathNodeKind.ADD, "+", (result, term))
        return result

    def factor_rational_roots(self) -> "RationalFactorization":
        """Extract all rational roots, preserving multiplicity; leave residual exact."""
        remaining = self
        roots: list[Fraction] = []
        if remaining.degree <= 0:
            return RationalFactorization(self, (), remaining)
        while remaining.degree > 0:
            candidates = _rational_root_candidates(remaining)
            found = next((root for root in candidates if remaining.evaluate(root) == 0), None)
            if found is None:
                break
            roots.append(found)
            remaining = _divide_linear_factor(remaining, found)
        return RationalFactorization(self, tuple(sorted(roots)), remaining)


@dataclass(frozen=True)
class RationalFactorization:
    original: Polynomial
    rational_roots: tuple[Fraction, ...]
    residual: Polynomial

    def verify(self) -> bool:
        reconstructed = self.residual
        x_minus_roots = []
        for root in self.rational_roots:
            x_minus_roots.append(Polynomial(self.original.variable, (-root, Fraction(1))))
        for factor in x_minus_roots:
            reconstructed = reconstructed * factor
        return reconstructed == self.original


def _fraction_expression(value: Fraction) -> MathExpression:
    if value.denominator == 1:
        return MathExpression.number(value.numerator)
    return MathExpression(
        MathNodeKind.DIVIDE,
        "/",
        (MathExpression.number(value.numerator), MathExpression.number(value.denominator)),
    )


def _to_coefficients(expression: MathExpression, variable: str) -> list[Fraction]:
    zero = Fraction(0)
    if expression.kind is MathNodeKind.NUMBER:
        return [_fraction(expression.value)]
    if expression.kind is MathNodeKind.VARIABLE:
        if expression.value != variable:
            raise ValueError(f"unbound polynomial variable: {expression.value}")
        return [zero, Fraction(1)]
    if expression.kind is MathNodeKind.NEGATE:
        return [-x for x in _to_coefficients(expression.operands[0], variable)]
    if expression.kind is MathNodeKind.FUNCTION or expression.kind is MathNodeKind.CONSTANT:
        raise ValueError("functions and irrational constants are not rational polynomials")
    left, right = (_to_coefficients(item, variable) for item in expression.operands)
    if expression.kind in (MathNodeKind.ADD, MathNodeKind.SUBTRACT):
        size = max(len(left), len(right))
        sign = 1 if expression.kind is MathNodeKind.ADD else -1
        return [
            (left[i] if i < len(left) else zero) + sign * (right[i] if i < len(right) else zero)
            for i in range(size)
        ]
    if expression.kind is MathNodeKind.MULTIPLY:
        result = [zero] * (len(left) + len(right) - 1)
        for i, a in enumerate(left):
            for j, b in enumerate(right):
                result[i + j] += a * b
        return result
    if expression.kind is MathNodeKind.DIVIDE:
        if len(right) != 1 or right[0] == 0:
            raise ValueError("polynomial division requires a non-zero rational constant denominator")
        return [item / right[0] for item in left]
    if expression.kind is MathNodeKind.POWER:
        if len(right) != 1 or right[0].denominator != 1 or not 0 <= right[0] <= _MAX_POWER:
            raise ValueError("polynomial powers must be integers from 0 to 16")
        result = [Fraction(1)]
        for _ in range(int(right[0])):
            result = _multiply_coefficients(result, left)
        return result
    raise ValueError("unsupported polynomial expression")


def _multiply_coefficients(left: list[Fraction], right: list[Fraction]) -> list[Fraction]:
    if len(left) + len(right) - 2 > _MAX_DEGREE:
        raise ValueError("polynomial product exceeds the degree limit")
    result = [Fraction(0)] * (len(left) + len(right) - 1)
    for i, a in enumerate(left):
        for j, b in enumerate(right):
            result[i + j] += a * b
    return result


def _positive_divisors(value: int) -> list[int]:
    value = abs(value)
    if value == 0:
        return [0]
    limit = isqrt(value)
    if limit > _MAX_ROOT_CANDIDATES:
        raise ValueError("rational-root search exceeds its candidate limit")
    small, large = [], []
    for candidate in range(1, limit + 1):
        if value % candidate == 0:
            small.append(candidate)
            if candidate * candidate != value:
                large.append(value // candidate)
        if len(small) + len(large) > _MAX_ROOT_CANDIDATES:
            raise ValueError("rational-root search exceeds its candidate limit")
    return small + large[::-1]


def _rational_root_candidates(polynomial: Polynomial) -> tuple[Fraction, ...]:
    if polynomial.coefficients[0] == 0:
        return (Fraction(0),)
    # Clear every denominator first. The rational-root theorem applies to
    # integer coefficients, not directly to isolated Fraction numerators.
    common_denominator = lcm(*(item.denominator for item in polynomial.coefficients))
    integer_coefficients = [
        item.numerator * (common_denominator // item.denominator)
        for item in polynomial.coefficients
    ]
    common_factor = 0
    for item in integer_coefficients:
        common_factor = gcd(common_factor, abs(item))
    if common_factor:
        integer_coefficients = [item // common_factor for item in integer_coefficients]
    numerators = _positive_divisors(integer_coefficients[0])
    denominators = _positive_divisors(integer_coefficients[-1])
    candidates = set()
    for p in numerators:
        for q in denominators:
            if q:
                candidates.add(Fraction(p, q))
                candidates.add(Fraction(-p, q))
                if len(candidates) > _MAX_ROOT_CANDIDATES:
                    raise ValueError("rational-root search exceeds its candidate limit")
    return tuple(sorted(candidates, key=lambda value: (abs(value), value)))


def _divide_linear_factor(polynomial: Polynomial, root: Fraction) -> Polynomial:
    coefficients = polynomial.coefficients
    quotient = [Fraction(0)] * (len(coefficients) - 1)
    quotient[-1] = coefficients[-1]
    for index in range(len(quotient) - 2, -1, -1):
        quotient[index] = coefficients[index + 1] + root * quotient[index + 1]
    remainder = coefficients[0] + root * quotient[0]
    if remainder != 0:
        raise ArithmeticError("attempted division by a non-factor")
    return Polynomial(polynomial.variable, tuple(quotient))



def solve_polynomial_equation_with_rational_roots(
    equation: MathEquation, variable: str
) -> EquationSolution:
    """Solve a univariate polynomial when every root is rational.

    Unlike the linear/quadratic formula solver, this supports higher degrees
    when rational-root extraction completely factors the equation. It refuses
    an unresolved residual instead of approximating or inventing roots.
    """
    if not isinstance(equation, MathEquation):
        raise TypeError("equation must be a MathEquation")
    if not isinstance(variable, str) or not variable.isidentifier():
        raise ValueError("variable must be a valid identifier")
    left = Polynomial.from_expression(equation.left, variable)
    right = Polynomial.from_expression(equation.right, variable)
    difference = left - right
    if difference.is_zero:
        raise ValueError("equation is an identity with infinitely many solutions")
    factorization = difference.factor_rational_roots()
    if factorization.residual.degree > 0:
        raise ValueError("equation has unresolved non-rational or unsupported roots")
    if not factorization.rational_roots:
        raise ValueError("equation has no rational solutions")
    with localcontext() as context:
        context.prec = 50
        values = tuple(
            Decimal(root.numerator) / Decimal(root.denominator)
            for root in sorted(set(factorization.rational_roots))
        )
    solution = EquationSolution(variable, values, equation, "RATIONAL_ROOT_THEOREM")
    if not solution.verify():
        raise ArithmeticError("rational polynomial solution failed substitution verification")
    return solution
