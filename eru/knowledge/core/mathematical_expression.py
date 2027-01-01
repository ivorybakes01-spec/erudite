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
