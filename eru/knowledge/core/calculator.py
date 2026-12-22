"""Safe, general-purpose arithmetic evaluation for Eru."""

from __future__ import annotations

import ast
import math
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, DecimalException, InvalidOperation, localcontext

_MAX_AST_NODES = 256
_MAX_POWER = 100
_MAX_ABSOLUTE_EXPONENT = 1_000


@dataclass(frozen=True)
class CalculationStep:
    """One independently checkable arithmetic operation."""

    operator: str
    operands: tuple[Decimal, ...]
    result: Decimal


@dataclass(frozen=True)
class CalculationTrace:
    """An arithmetic result together with its ordered operation trace."""

    expression: str
    variables: tuple[tuple[str, Decimal], ...]
    steps: tuple[CalculationStep, ...]
    result: Decimal

    def verify(self) -> bool:
        """Replay every recorded operation and check the final result."""
        for step in self.steps:
            try:
                expected = _apply_operator(step.operator, step.operands)
            except ValueError:
                return False
            if expected != step.result:
                return False
        return True


@dataclass(frozen=True)
class Calculation:
    """A reproducible arithmetic result with its original expression."""

    expression: str
    value: Decimal


class Calculator:
    """Evaluate arithmetic expressions without executing arbitrary Python."""

    def evaluate(
        self,
        expression: str,
        variables: Mapping[str, Decimal | int | float | str] | None = None,
    ) -> Decimal:
        return calculate(expression, variables)

    def evaluate_with_trace(
        self,
        expression: str,
        variables: Mapping[str, Decimal | int | float | str] | None = None,
    ) -> CalculationTrace:
        return calculate_with_trace(expression, variables)


def calculate(
    expression: str,
    variables: Mapping[str, Decimal | int | float | str] | None = None,
) -> Decimal:
    """Calculate arithmetic using explicitly supplied variables."""
    return calculate_with_trace(expression, variables).result


def calculate_with_trace(
    expression: str,
    variables: Mapping[str, Decimal | int | float | str] | None = None,
) -> CalculationTrace:
    """Evaluate arithmetic and retain each operation in evaluation order.

    Supported syntax: numeric literals, named variables, parentheses, unary
    signs, addition, subtraction, multiplication, division, and integer powers.
    Names must be supplied explicitly; calls, attributes, indexing, and all
    other Python syntax are rejected.
    """
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("expression must not be empty")
    if len(expression) > 16_384:
        raise ValueError("expression is too long")

    values: dict[str, Decimal] = {}
    for name, value in (variables or {}).items():
        if not isinstance(name, str) or not name.isidentifier():
            raise ValueError("variable names must be valid identifiers")
        values[name] = _decimal(value, f"variable {name}")

    try:
        tree = ast.parse(expression, mode="eval")
    except (SyntaxError, RecursionError) as error:
        raise ValueError("expression contains invalid arithmetic syntax") from error

    nodes = list(ast.walk(tree))
    if len(nodes) > _MAX_AST_NODES:
        raise ValueError("expression is too complex")
    allowed_binary = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)
    allowed_unary = (ast.UAdd, ast.USub)
    for node in nodes:
        if isinstance(node, (ast.Expression, ast.Load, *allowed_binary, *allowed_unary)):
            continue
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise ValueError("expressions may contain only numeric constants")
            if isinstance(node.value, float) and not math.isfinite(node.value):
                raise ValueError("numeric constants must be finite")
            continue
        if isinstance(node, ast.Name):
            continue
        if isinstance(node, ast.BinOp) and isinstance(node.op, allowed_binary):
            continue
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, allowed_unary):
            continue
        raise ValueError(f"unsupported arithmetic syntax: {type(node).__name__}")

    steps: list[CalculationStep] = []

    def visit(node: ast.AST) -> Decimal:
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant):
            return _decimal(node.value, "constant")
        if isinstance(node, ast.Name):
            try:
                return values[node.id]
            except KeyError as error:
                raise ValueError(f"no value was provided for {node.id}") from error
        if isinstance(node, ast.UnaryOp):
            value = visit(node.operand)
            operator = "+" if isinstance(node.op, ast.UAdd) else "-"
            result = _apply_operator(operator, (value,))
            steps.append(CalculationStep(operator, (value,), result))
            return result
        if isinstance(node, ast.BinOp):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add):
                operator = "+"
            elif isinstance(node.op, ast.Sub):
                operator = "-"
            elif isinstance(node.op, ast.Mult):
                operator = "*"
            elif isinstance(node.op, ast.Div):
                operator = "/"
            else:
                operator = "**"
            result = _apply_operator(operator, (left, right))
            steps.append(CalculationStep(operator, (left, right), result))
            return result
        raise ValueError(f"unsupported arithmetic syntax: {type(node).__name__}")

    try:
        with localcontext() as context:
            context.prec = 50
            result = visit(tree)
    except (DecimalException, InvalidOperation, OverflowError, ZeroDivisionError) as error:
        raise ValueError("expression could not be evaluated") from error

    trace = CalculationTrace(
        expression,
        tuple(sorted(values.items())),
        tuple(steps),
        result,
    )
    if not trace.verify():
        raise ArithmeticError("calculation trace failed internal verification")
    return trace


def _apply_operator(operator: str, operands: tuple[Decimal, ...]) -> Decimal:
    with localcontext() as context:
        context.prec = 50
        if operator == "+" and len(operands) == 1:
            result = operands[0]
        elif operator == "-" and len(operands) == 1:
            result = -operands[0]
        elif len(operands) == 2:
            left, right = operands
            if operator == "+":
                result = left + right
            elif operator == "-":
                result = left - right
            elif operator == "*":
                result = left * right
            elif operator == "/":
                result = left / right
            elif operator == "**":
                if right != right.to_integral_value() or abs(right) > _MAX_POWER:
                    raise ValueError("powers must be integers from -100 to 100")
                result = left ** int(right)
            else:
                raise ValueError("unsupported arithmetic operator")
        else:
            raise ValueError("invalid arithmetic operation")
    if not result.is_finite() or abs(result.adjusted()) > _MAX_ABSOLUTE_EXPONENT:
        raise ValueError("calculation result is outside the supported range")
    return result


def _decimal(value: object, label: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise ValueError(f"{label} must be a finite number")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"{label} must be a finite number") from error
    if not result.is_finite() or abs(result.adjusted()) > _MAX_ABSOLUTE_EXPONENT:
        raise ValueError(f"{label} must be a finite, reasonably sized number")
    return result
