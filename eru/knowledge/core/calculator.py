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


def calculate(
    expression: str,
    variables: Mapping[str, Decimal | int | float | str] | None = None,
) -> Decimal:
    """Calculate an arithmetic expression using explicitly supplied variables.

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
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp):
            left, right = visit(node.left), visit(node.right)
            with localcontext() as context:
                context.prec = 50
                if isinstance(node.op, ast.Add):
                    result = left + right
                elif isinstance(node.op, ast.Sub):
                    result = left - right
                elif isinstance(node.op, ast.Mult):
                    result = left * right
                elif isinstance(node.op, ast.Div):
                    result = left / right
                else:
                    if right != right.to_integral_value() or abs(right) > _MAX_POWER:
                        raise ValueError("powers must be integers from -100 to 100")
                    result = left ** int(right)
            if not result.is_finite() or abs(result.adjusted()) > _MAX_ABSOLUTE_EXPONENT:
                raise ValueError("calculation result is outside the supported range")
            return result
        raise ValueError(f"unsupported arithmetic syntax: {type(node).__name__}")

    try:
        with localcontext() as context:
            context.prec = 50
            return visit(tree)
    except (DecimalException, InvalidOperation, OverflowError, ZeroDivisionError) as error:
        raise ValueError("expression could not be evaluated") from error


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
