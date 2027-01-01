"""General mathematical expression representation and safe evaluation.

Expressions remain symbolic until a numeric environment is supplied. The
representation is an immutable tree, not executable Python. The parser accepts
a deliberately bounded mathematical notation and rejects arbitrary code.
"""
from __future__ import annotations

import ast
import math
from dataclasses import dataclass
from decimal import Decimal, DecimalException, InvalidOperation, localcontext
from enum import Enum
from fractions import Fraction
from typing import Mapping


class MathNodeKind(str, Enum):
    NUMBER = "NUMBER"
    CONSTANT = "CONSTANT"
    VARIABLE = "VARIABLE"
    ADD = "ADD"
    SUBTRACT = "SUBTRACT"
    MULTIPLY = "MULTIPLY"
    DIVIDE = "DIVIDE"
    POWER = "POWER"
    NEGATE = "NEGATE"
    FUNCTION = "FUNCTION"


@dataclass(frozen=True)
class MathExpression:
    kind: MathNodeKind
    value: str
    operands: tuple[MathExpression, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.kind, MathNodeKind):
            raise TypeError("kind must be a MathNodeKind")
        if not self.value:
            raise ValueError("expression value must not be empty")
        if not isinstance(self.operands, tuple):
            object.__setattr__(self, "operands", tuple(self.operands))
        arity = {
            MathNodeKind.NUMBER: 0, MathNodeKind.VARIABLE: 0,
            MathNodeKind.NEGATE: 1,
            MathNodeKind.ADD: 2, MathNodeKind.SUBTRACT: 2,
            MathNodeKind.MULTIPLY: 2, MathNodeKind.DIVIDE: 2,
            MathNodeKind.POWER: 2,
        }
        if self.kind in arity and len(self.operands) != arity[self.kind]:
            raise ValueError(f"{self.kind.value} requires {arity[self.kind]} operands")
        if self.kind is MathNodeKind.FUNCTION and len(self.operands) not in (1, 2):
            raise ValueError("mathematical functions require one or two operands")
        if self.kind is MathNodeKind.NUMBER:
            _decimal(self.value)
        if self.kind is MathNodeKind.CONSTANT and self.value not in {"pi", "e"}:
            raise ValueError("unsupported mathematical constant")
        if self.kind is MathNodeKind.VARIABLE and not self.value.isidentifier():
            raise ValueError("variable must be a valid identifier")

    @classmethod
    def number(cls, value: Decimal | int | str) -> MathExpression:
        return cls(MathNodeKind.NUMBER, str(value))

    @classmethod
    def variable(cls, name: str) -> MathExpression:
        return cls(MathNodeKind.VARIABLE, name)

    def evaluate(self, variables: Mapping[str, Decimal | int | str] | None = None) -> Decimal:
        values = {name: _decimal(value) for name, value in (variables or {}).items()}
        exact = _evaluate_rational(self, values)
        if exact is not None:
            with localcontext() as context:
                context.prec = 50
                result = Decimal(exact.numerator) / Decimal(exact.denominator)
            if not result.is_finite() or (result != 0 and abs(result.adjusted()) > 1000):
                raise ValueError("mathematical result is outside the supported numeric range")
            return result
        return _evaluate(self, values)

    def to_notation(self) -> str:
        if self.kind in (MathNodeKind.NUMBER, MathNodeKind.CONSTANT, MathNodeKind.VARIABLE):
            return self.value
        if self.kind is MathNodeKind.FUNCTION:
            return f"{self.value}(" + ", ".join(x.to_notation() for x in self.operands) + ")"
        if self.kind is MathNodeKind.NEGATE:
            return f"-({self.operands[0].to_notation()})"
        symbols = {
            MathNodeKind.ADD: "+", MathNodeKind.SUBTRACT: "-",
            MathNodeKind.MULTIPLY: "*", MathNodeKind.DIVIDE: "/",
            MathNodeKind.POWER: "**",
        }
        return f"({self.operands[0].to_notation()} {symbols[self.kind]} {self.operands[1].to_notation()})"


@dataclass(frozen=True)
class MathEquation:
    left: MathExpression
    right: MathExpression

    def __post_init__(self) -> None:
        if not isinstance(self.left, MathExpression) or not isinstance(self.right, MathExpression):
            raise TypeError("equation sides must be MathExpression records")

    def to_notation(self) -> str:
        return f"{self.left.to_notation()} = {self.right.to_notation()}"


@dataclass(frozen=True)
class EquationSolution:
    variable: str
    values: tuple[Decimal, ...]
    equation: MathEquation
    method: str

    def verify(self, tolerance: Decimal = Decimal("1e-40")) -> bool:
        for value in self.values:
            try:
                left = self.equation.left.evaluate({self.variable: value})
                right = self.equation.right.evaluate({self.variable: value})
            except (ValueError, ArithmeticError):
                return False
            if abs(left - right) > tolerance:
                return False
        return True


_FUNCTION_ARITY = {
    "sqrt": 1, "abs": 1, "sin": 1, "cos": 1, "tan": 1,
    "asin": 1, "acos": 1, "atan": 1, "ln": 1, "exp": 1,
    "floor": 1, "ceil": 1, "factorial": 1, "log": 2,
    "min": 2, "max": 2,
}
_MAX_NODES = 512
_MAX_POWER = 100


def parse_expression(source: str) -> MathExpression:
    """Parse a mathematical expression; function calls are allowlisted."""
    if not isinstance(source, str) or not source.strip() or len(source) > 16384:
        raise ValueError("expression must be non-empty and at most 16384 characters")
    try:
        tree = ast.parse(source.strip().replace("^", "**"), mode="eval")
    except (SyntaxError, RecursionError) as error:
        raise ValueError("invalid mathematical expression") from error
    if len(list(ast.walk(tree))) > _MAX_NODES:
        raise ValueError("mathematical expression is too complex")

    def convert(node: ast.AST) -> MathExpression:
        if isinstance(node, ast.Expression):
            return convert(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return MathExpression.number(str(node.value))
        if isinstance(node, ast.Name):
            constants = {
                "pi": "pi",
                "e": "e",
            }
            if node.id.lower() in constants:
                return MathExpression(MathNodeKind.CONSTANT, constants[node.id.lower()])
            return MathExpression.variable(node.id)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            child = convert(node.operand)
            return child if isinstance(node.op, ast.UAdd) else MathExpression(MathNodeKind.NEGATE, "-", (child,))
        if isinstance(node, ast.BinOp):
            kinds = {
                ast.Add: MathNodeKind.ADD, ast.Sub: MathNodeKind.SUBTRACT,
                ast.Mult: MathNodeKind.MULTIPLY, ast.Div: MathNodeKind.DIVIDE,
                ast.Pow: MathNodeKind.POWER,
            }
            kind = kinds.get(type(node.op))
            if kind is None:
                raise ValueError("unsupported mathematical operator")
            return MathExpression(kind, kind.value, (convert(node.left), convert(node.right)))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            name = node.func.id.lower()
            if name not in _FUNCTION_ARITY or len(node.args) != _FUNCTION_ARITY[name] or node.keywords:
                raise ValueError("unsupported function or incorrect function arity")
            return MathExpression(MathNodeKind.FUNCTION, name, tuple(convert(x) for x in node.args))
        raise ValueError(f"unsupported mathematical syntax: {type(node).__name__}")

    return convert(tree)


def parse_equation(source: str) -> MathEquation:
    if not isinstance(source, str) or source.count("=") != 1:
        raise ValueError("equation must contain exactly one equals sign")
    left, right = source.split("=", 1)
    return MathEquation(parse_expression(left), parse_expression(right))


def solve_polynomial_equation(equation: MathEquation, variable: str) -> EquationSolution:
    """Solve a real linear or quadratic equation in one variable."""
    if not variable.isidentifier():
        raise ValueError("variable must be a valid identifier")
    with localcontext() as ctx:
        ctx.prec = 50
        left = _polynomial(equation.left, variable)
        right = _polynomial(equation.right, variable)
    with localcontext() as ctx:
        ctx.prec = 50
        coefficients = [
            (left[i] if i < len(left) else Decimal(0)) -
            (right[i] if i < len(right) else Decimal(0))
            for i in range(max(len(left), len(right)))
        ]
    while len(coefficients) > 1 and coefficients[-1] == 0:
        coefficients.pop()
    if len(coefficients) == 1:
        raise ValueError("equation has no unique finite solution set")
    if len(coefficients) > 3:
        raise ValueError("only linear and quadratic polynomial equations are supported")
    with localcontext() as ctx:
        ctx.prec = 50
        if len(coefficients) == 2:
            roots = (-coefficients[0] / coefficients[1],)
            method = "LINEAR"
        else:
            c, b, a = coefficients
            discriminant = b * b - Decimal(4) * a * c
            if discriminant < 0:
                raise ValueError("equation has no real solutions")
            root = discriminant.sqrt()
            roots = tuple(sorted({(-b - root) / (Decimal(2) * a), (-b + root) / (Decimal(2) * a)}))
            method = "QUADRATIC_FORMULA"
    solution = EquationSolution(variable, roots, equation, method)
    if not solution.verify():
        raise ArithmeticError("equation solution failed substitution verification")
    return solution


def _polynomial(expression: MathExpression, variable: str) -> list[Decimal]:
    zero = Decimal(0)
    if expression.kind is MathNodeKind.NUMBER:
        return [_decimal(expression.value)]
    if expression.kind is MathNodeKind.VARIABLE:
        if expression.value == variable:
            return [zero, Decimal(1)]
        raise ValueError(f"unbound variable: {expression.value}")
    if expression.kind is MathNodeKind.NEGATE:
        return [-x for x in _polynomial(expression.operands[0], variable)]
    if expression.kind is MathNodeKind.FUNCTION:
        raise ValueError("non-polynomial functions cannot be solved by the polynomial solver")
    a, b = (_polynomial(x, variable) for x in expression.operands)
    if expression.kind in (MathNodeKind.ADD, MathNodeKind.SUBTRACT):
        sign = Decimal(1) if expression.kind is MathNodeKind.ADD else Decimal(-1)
        return [(a[i] if i < len(a) else zero) + sign * (b[i] if i < len(b) else zero) for i in range(max(len(a), len(b)))]
    if expression.kind is MathNodeKind.MULTIPLY:
        result = [zero] * (len(a) + len(b) - 1)
        for i, x in enumerate(a):
            for j, y in enumerate(b):
                result[i + j] += x * y
        return result
    if expression.kind is MathNodeKind.DIVIDE:
        if len(b) != 1 or b[0] == 0:
            raise ValueError("polynomial division requires a non-zero constant denominator")
        return [x / b[0] for x in a]
    if expression.kind is MathNodeKind.POWER:
        if len(b) != 1 or b[0] != b[0].to_integral_value() or not 0 <= b[0] <= 2:
            raise ValueError("polynomial powers must be constants from 0 to 2")
        result = [Decimal(1)]
        for _ in range(int(b[0])):
            result = _polynomial_multiply(result, a)
        return result
    raise ValueError("unsupported polynomial expression")


def _polynomial_multiply(a: list[Decimal], b: list[Decimal]) -> list[Decimal]:
    result = [Decimal(0)] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            result[i + j] += x * y
    return result


def _evaluate_rational(
    expression: MathExpression,
    variables: Mapping[str, Decimal],
) -> Fraction | None:
    """Evaluate a purely rational expression exactly before Decimal fallback."""
    if expression.kind is MathNodeKind.NUMBER:
        return Fraction(_decimal(expression.value))
    if expression.kind is MathNodeKind.VARIABLE:
        if expression.value not in variables:
            raise ValueError(f"no value was supplied for {expression.value}")
        return Fraction(variables[expression.value])
    if expression.kind is MathNodeKind.NEGATE:
        value = _evaluate_rational(expression.operands[0], variables)
        return None if value is None else -value
    if expression.kind in {MathNodeKind.CONSTANT, MathNodeKind.FUNCTION}:
        return None

    left = _evaluate_rational(expression.operands[0], variables)
    right = _evaluate_rational(expression.operands[1], variables)
    if left is None or right is None:
        return None
    if expression.kind is MathNodeKind.ADD:
        return left + right
    if expression.kind is MathNodeKind.SUBTRACT:
        return left - right
    if expression.kind is MathNodeKind.MULTIPLY:
        return left * right
    if expression.kind is MathNodeKind.DIVIDE:
        if right == 0:
            raise ZeroDivisionError("division by zero")
        return left / right
    if expression.kind is MathNodeKind.POWER:
        if right.denominator != 1 or abs(right.numerator) > _MAX_POWER:
            return None
        if left == 0 and right.numerator < 0:
            raise ZeroDivisionError("zero cannot be raised to a negative power")
        return left ** right.numerator
    return None


def _evaluate(expression: MathExpression, variables: Mapping[str, Decimal]) -> Decimal:
    if expression.kind is MathNodeKind.NUMBER:
        return _decimal(expression.value)
    if expression.kind is MathNodeKind.CONSTANT:
        return Decimal("3.1415926535897932384626433832795028841971693993751") if expression.value == "pi" else Decimal("2.7182818284590452353602874713526624977572470937000")
    if expression.kind is MathNodeKind.VARIABLE:
        if expression.value not in variables:
            raise ValueError(f"no value was supplied for {expression.value}")
        return variables[expression.value]
    if expression.kind is MathNodeKind.NEGATE:
        return -_evaluate(expression.operands[0], variables)
    values = tuple(_evaluate(x, variables) for x in expression.operands)
    with localcontext() as ctx:
        ctx.prec = 50
        if expression.kind is MathNodeKind.ADD: result = values[0] + values[1]
        elif expression.kind is MathNodeKind.SUBTRACT: result = values[0] - values[1]
        elif expression.kind is MathNodeKind.MULTIPLY: result = values[0] * values[1]
        elif expression.kind is MathNodeKind.DIVIDE: result = values[0] / values[1]
        elif expression.kind is MathNodeKind.POWER:
            if values[1] != values[1].to_integral_value() or abs(values[1]) > _MAX_POWER:
                raise ValueError("numeric evaluation currently requires integer powers from -100 to 100")
            result = values[0] ** int(values[1])
        elif expression.kind is MathNodeKind.FUNCTION:
            result = _evaluate_function(expression.value, values)
        else: raise ValueError("unsupported expression node")
    if not result.is_finite() or abs(result.adjusted()) > 1000:
        raise ValueError("mathematical result is outside the supported numeric range")
    return result


def _evaluate_function(name: str, values: tuple[Decimal, ...]) -> Decimal:
    x = values[0]
    if name == "sqrt":
        if x < 0: raise ValueError("square root requires a non-negative value")
        return x.sqrt()
    if name == "abs": return abs(x)
    if name == "floor": return Decimal(math.floor(x))
    if name == "ceil": return Decimal(math.ceil(x))
    if name == "factorial":
        if x != x.to_integral_value() or x < 0 or x > 1000:
            raise ValueError("factorial requires an integer from 0 to 1000")
        return Decimal(math.factorial(int(x)))
    if name == "min": return min(values)
    if name == "max": return max(values)
    if name == "ln":
        if x <= 0: raise ValueError("natural logarithm requires a positive value")
        return Decimal(str(math.log(float(x))))
    if name == "log":
        base = values[1]
        if x <= 0 or base <= 0 or base == 1: raise ValueError("logarithm requires positive input and a positive base other than one")
        return Decimal(str(math.log(float(x), float(base))))
    if name == "exp": return Decimal(str(math.exp(float(x))))
    if name in {"sin", "cos", "tan"}:
        fn = {"sin": math.sin, "cos": math.cos, "tan": math.tan}[name]
        return Decimal(str(fn(float(x))))
    if name in {"asin", "acos", "atan"}:
        if name in {"asin", "acos"} and not -1 <= x <= 1:
            raise ValueError("inverse trigonometric input must be between -1 and 1")
        fn = {"asin": math.asin, "acos": math.acos, "atan": math.atan}[name]
        return Decimal(str(fn(float(x))))
    raise ValueError("unsupported mathematical function")



@dataclass(frozen=True)
class QuadraticInequalitySolution:
    """Verified solution set for a one-variable quadratic inequality."""

    variable: str
    relation: str
    coefficients: tuple[Decimal, Decimal, Decimal]
    roots: tuple[Decimal, ...]
    solution_notation: str
    method: str = "QUADRATIC_SIGN_ANALYSIS"

    def contains(self, value: Decimal | int | str) -> bool:
        candidate = _decimal(value)
        a, b, c = self.coefficients
        result = a * candidate * candidate + b * candidate + c
        return {
            "<": result < 0, "<=": result <= 0,
            ">": result > 0, ">=": result >= 0,
        }[self.relation]


def solve_quadratic_inequality(
    left: MathExpression,
    relation: str,
    right: MathExpression,
    variable: str,
) -> QuadraticInequalitySolution:
    """Solve a quadratic inequality using its real roots and sign pattern.

    The result is checked by evaluating representative points from every
    interval and every included boundary. Non-quadratic inputs are refused.
    """
    if relation not in {"<", "<=", ">", ">="}:
        raise ValueError("unsupported inequality relation")
    if not isinstance(variable, str) or not variable.isidentifier():
        raise ValueError("inequality variable must be a valid identifier")

    with localcontext() as context:
        context.prec = 50
        lhs = _polynomial(left, variable)
        rhs = _polynomial(right, variable)
        size = max(len(lhs), len(rhs))
        coefficients = [
            (lhs[i] if i < len(lhs) else Decimal(0))
            - (rhs[i] if i < len(rhs) else Decimal(0))
            for i in range(size)
        ]
        while len(coefficients) > 1 and coefficients[-1] == 0:
            coefficients.pop()
        if len(coefficients) != 3:
            raise ValueError("quadratic inequality requires a degree-two polynomial")
        c, b, a = coefficients
        discriminant = b * b - Decimal(4) * a * c
        roots = () if discriminant < 0 else tuple(sorted({
            (-b - discriminant.sqrt()) / (Decimal(2) * a),
            (-b + discriminant.sqrt()) / (Decimal(2) * a),
        }))
        inclusive = relation in {"<=", ">="}
        positive_region = relation in {">", ">="}
        if not roots:
            all_values = (a > 0) == positive_region
            notation = "ALL_REAL" if all_values else "NO_REAL_VALUES"
        elif len(roots) == 1:
            root = _canonical_math_decimal(roots[0])
            outside = (a > 0) == positive_region
            if outside:
                notation = "ALL_REAL" if inclusive else f"{variable} != {root}"
            else:
                notation = f"{variable} = {root}" if inclusive else "NO_REAL_VALUES"
        else:
            low, high = map(_canonical_math_decimal, roots)
            outside = (a > 0) == positive_region
            if outside:
                left_op = "<=" if inclusive else "<"
                right_op = ">=" if inclusive else ">"
                notation = f"{variable} {left_op} {low} or {variable} {right_op} {high}"
            else:
                left_op = "<=" if inclusive else "<"
                right_op = "<=" if inclusive else "<"
                notation = f"{low} {left_op} {variable} {right_op} {high}"

    solution = QuadraticInequalitySolution(
        variable, relation, (a, b, c), roots, notation,
    )
    # Validate the sign classification at roots and representative points.
    probes = [Decimal(0), Decimal(1), Decimal(-1)]
    if roots:
        probes.extend(roots)
        if len(roots) == 2:
            probes.extend(((roots[0] + roots[1]) / 2, roots[0] - 1, roots[1] + 1))
        else:
            probes.extend((roots[0] - 1, roots[0] + 1))
    for probe in probes:
        a_value = a * probe * probe + b * probe + c
        expected = {
            "<": a_value < 0, "<=": a_value <= 0,
            ">": a_value > 0, ">=": a_value >= 0,
        }[relation]
        if solution.contains(probe) != expected:
            raise ArithmeticError("quadratic inequality failed sign verification")
    return solution


def _canonical_math_decimal(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in {"-0", ""} else text


def _decimal(value: Decimal | int | str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (Decimal, int, str)):
        raise ValueError("value must be a decimal, integer, or numeric string")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError("value must be a finite number") from error
    if not result.is_finite():
        raise ValueError("value must be finite")
    return result


@dataclass(frozen=True)
class LinearSystemSolution:
    """Unique solution to a square system of linear equations."""

    variables: tuple[str, ...]
    values: tuple[Decimal, ...]
    equations: tuple[MathEquation, ...]
    method: str = "GAUSSIAN_ELIMINATION"

    def as_mapping(self) -> dict[str, Decimal]:
        return dict(zip(self.variables, self.values, strict=True))

    def verify(self, tolerance: Decimal = Decimal("1e-40")) -> bool:
        mapping = self.as_mapping()
        try:
            with localcontext() as context:
                context.prec = 50
                return all(
                    abs(equation.left.evaluate(mapping) - equation.right.evaluate(mapping))
                    <= tolerance
                    for equation in self.equations
                )
        except (ValueError, ArithmeticError, ZeroDivisionError):
            return False


def solve_linear_system(
    equations: tuple[MathEquation, ...] | list[MathEquation],
    variables: tuple[str, ...] | list[str],
) -> LinearSystemSolution:
    """Solve a bounded square affine system with exact rational elimination.

    Decimal inputs are finite decimal rationals, so Fraction arithmetic avoids
    precision loss during pivoting. The final values are rounded once to the
    public 50-significant-digit Decimal representation. Nonlinear,
    underdetermined, inconsistent, and non-square systems are refused.
    """
    equations = tuple(equations)
    variables = tuple(variables)
    if not variables or len(set(variables)) != len(variables):
        raise ValueError("system variables must be non-empty and unique")
    if len(equations) != len(variables):
        raise ValueError("a unique linear system requires one equation per variable")
    if any(not name.isidentifier() for name in variables):
        raise ValueError("system variable names must be valid identifiers")
    if any(not isinstance(item, MathEquation) for item in equations):
        raise TypeError("system equations must be MathEquation records")
    if len(variables) > 32:
        raise ValueError("linear system exceeds the 32-variable limit")

    def bounded(value: Fraction) -> Fraction:
        # Bound exact-arithmetic growth so adversarially large coefficients
        # cannot cause unbounded big-integer work in the elimination phase.
        if value.numerator.bit_length() > 4096 or value.denominator.bit_length() > 4096:
            raise ValueError("linear-system rational coefficient exceeds the 4096-bit limit")
        return value

    def affine(expression: MathExpression) -> tuple[dict[str, Fraction], Fraction]:
        if expression.kind is MathNodeKind.NUMBER:
            return {}, bounded(Fraction(_decimal(expression.value)))
        if expression.kind is MathNodeKind.VARIABLE:
            if expression.value not in variables:
                raise ValueError(f"unbound system variable: {expression.value}")
            return {expression.value: Fraction(1)}, Fraction(0)
        if expression.kind is MathNodeKind.NEGATE:
            coefficients, constant = affine(expression.operands[0])
            return {key: bounded(-value) for key, value in coefficients.items()}, bounded(-constant)
        if expression.kind is MathNodeKind.FUNCTION:
            raise ValueError("linear systems cannot contain mathematical functions")
        left, right = (affine(item) for item in expression.operands)
        if expression.kind in (MathNodeKind.ADD, MathNodeKind.SUBTRACT):
            sign = Fraction(1) if expression.kind is MathNodeKind.ADD else Fraction(-1)
            result = dict(left[0])
            for key, value in right[0].items():
                result[key] = bounded(result.get(key, Fraction(0)) + sign * value)
            return result, bounded(left[1] + sign * right[1])
        if expression.kind is MathNodeKind.MULTIPLY:
            if left[0] and right[0]:
                raise ValueError("nonlinear multiplication is not supported in linear systems")
            if left[0]:
                factor, coefficients, constant = right[1], left[0], left[1]
            elif right[0]:
                factor, coefficients, constant = left[1], right[0], right[1]
            else:
                return {}, bounded(left[1] * right[1])
            return {key: bounded(value * factor) for key, value in coefficients.items()}, bounded(constant * factor)
        if expression.kind is MathNodeKind.DIVIDE:
            if right[0] or right[1] == 0:
                raise ValueError("linear-system division requires a non-zero constant denominator")
            return {key: bounded(value / right[1]) for key, value in left[0].items()}, bounded(left[1] / right[1])
        raise ValueError("powers and other nonlinear operations are not supported in linear systems")

    matrix: list[list[Fraction]] = []
    for equation in equations:
        left_coefficients, left_constant = affine(equation.left)
        right_coefficients, right_constant = affine(equation.right)
        matrix.append([
            bounded(left_coefficients.get(name, Fraction(0)) - right_coefficients.get(name, Fraction(0)))
            for name in variables
        ] + [bounded(right_constant - left_constant)])

    size = len(variables)
    for column in range(size):
        pivot = next((row for row in range(column, size) if matrix[row][column] != 0), None)
        if pivot is None:
            raise ValueError("linear system has no unique solution")
        matrix[column], matrix[pivot] = matrix[pivot], matrix[column]
        divisor = matrix[column][column]
        matrix[column] = [bounded(item / divisor) for item in matrix[column]]
        for row in range(size):
            if row == column:
                continue
            factor = matrix[row][column]
            if factor:
                matrix[row] = [
                    bounded(current - factor * pivot_value)
                    for current, pivot_value in zip(matrix[row], matrix[column], strict=True)
                ]

    with localcontext() as context:
        context.prec = 50
        values = tuple(
            Decimal(matrix[index][-1].numerator) / Decimal(matrix[index][-1].denominator)
            for index in range(size)
        )

    solution = LinearSystemSolution(variables, values, equations)
    if not solution.verify():
        raise ArithmeticError("linear-system solution failed substitution verification")
    return solution


@dataclass(frozen=True)
class LinearInequalitySolution:
    """A one-variable linear inequality reduced to a boundary and relation."""

    variable: str
    relation: str
    boundary: Decimal
    method: str = "LINEAR_ISOLATION"

    def contains(self, value: Decimal | int | str) -> bool:
        candidate = _decimal(value)
        if self.relation == "<":
            return candidate < self.boundary
        if self.relation == "<=":
            return candidate <= self.boundary
        if self.relation == ">":
            return candidate > self.boundary
        if self.relation == ">=":
            return candidate >= self.boundary
        raise ValueError("unsupported inequality relation")


def parse_inequality(source: str) -> tuple[MathExpression, str, MathExpression]:
    """Parse one inequality without accepting chained comparisons."""
    import re

    if not isinstance(source, str) or len(source) > 16384:
        raise ValueError("inequality must be text of at most 16384 characters")
    matches = list(re.finditer(r"<=|>=|<|>", source))
    if len(matches) != 1:
        raise ValueError("inequality must contain exactly one comparison operator")
    match = matches[0]
    left, right = source[:match.start()], source[match.end():]
    if not left.strip() or not right.strip():
        raise ValueError("inequality requires expressions on both sides")
    return parse_expression(left), match.group(), parse_expression(right)


def solve_linear_inequality(
    left: MathExpression,
    relation: str,
    right: MathExpression,
    variable: str,
) -> LinearInequalitySolution:
    """Solve a one-variable affine inequality, reversing its sign if needed."""
    if relation not in {"<", "<=", ">", ">="}:
        raise ValueError("unsupported inequality relation")
    if not variable.isidentifier():
        raise ValueError("inequality variable must be a valid identifier")

    def affine(expression: MathExpression) -> tuple[Decimal, Decimal]:
        if expression.kind is MathNodeKind.NUMBER:
            return Decimal(0), _decimal(expression.value)
        if expression.kind is MathNodeKind.VARIABLE:
            if expression.value != variable:
                raise ValueError(f"unbound inequality variable: {expression.value}")
            return Decimal(1), Decimal(0)
        if expression.kind is MathNodeKind.NEGATE:
            coefficient, constant = affine(expression.operands[0])
            return -coefficient, -constant
        if expression.kind is MathNodeKind.FUNCTION:
            raise ValueError("linear inequalities cannot contain functions")
        a, b = (affine(item) for item in expression.operands)
        if expression.kind in (MathNodeKind.ADD, MathNodeKind.SUBTRACT):
            sign = Decimal(1) if expression.kind is MathNodeKind.ADD else Decimal(-1)
            return a[0] + sign * b[0], a[1] + sign * b[1]
        if expression.kind is MathNodeKind.MULTIPLY:
            if a[0] and b[0]:
                raise ValueError("nonlinear multiplication is not supported in linear inequalities")
            if a[0]:
                return a[0] * b[1], a[1] * b[1]
            if b[0]:
                return b[0] * a[1], b[1] * a[1]
            return Decimal(0), a[1] * b[1]
        if expression.kind is MathNodeKind.DIVIDE:
            if b[0] or b[1] == 0:
                raise ValueError("inequality division requires a non-zero constant denominator")
            return a[0] / b[1], a[1] / b[1]
        raise ValueError("powers and nonlinear operations are not supported in linear inequalities")

    with localcontext() as context:
        context.prec = 50
        left_coefficient, left_constant = affine(left)
        right_coefficient, right_constant = affine(right)
        coefficient = left_coefficient - right_coefficient
        constant = left_constant - right_constant
        if coefficient == 0:
            raise ValueError("inequality has no variable boundary; all-or-no solutions require separate handling")
        boundary = -constant / coefficient
        if coefficient < 0:
            relation = {"<": ">", "<=": ">=", ">": "<", ">=": "<="}[relation]
    return LinearInequalitySolution(variable, relation, boundary)
