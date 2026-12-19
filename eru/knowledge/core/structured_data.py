"""Typed, non-linguistic CBIT payloads and conservative evaluation."""

from __future__ import annotations

import ast
import json
import math
import re
from dataclasses import dataclass
from decimal import Decimal, DecimalException, InvalidOperation, localcontext
from typing import Mapping

from eru.knowledge.core.quantity_units import unit_definition


_KIND = re.compile(r"^[A-Z][A-Z0-9_]*$")
_MAX_PAYLOAD_LENGTH = 16_384
_MAX_AST_NODES = 128
_MAX_POWER = 100


@dataclass(frozen=True)
class StructuredData:
    """A typed literal attached to a CBIT without changing its three core slots."""

    kind: str
    value: str

    def __post_init__(self) -> None:
        normalized_kind = self.kind.strip().upper()
        if not _KIND.fullmatch(normalized_kind):
            raise ValueError("structured data type must be an uppercase identifier")
        if not self.value or len(self.value) > _MAX_PAYLOAD_LENGTH:
            raise ValueError("structured data must contain 1 to 16384 characters")

        normalized_value = self.value
        if normalized_kind == "NUMBER":
            normalized_value = _normalize_number(self.value)
        elif normalized_kind == "EQUATION":
            _validate_equation(self.value)
        elif normalized_kind == "POINT":
            normalized_value = _normalize_point(self.value)
        else:
            normalized_value = _normalize_json(self.value)

        object.__setattr__(self, "kind", normalized_kind)
        object.__setattr__(self, "value", normalized_value)


@dataclass(frozen=True)
class EquationEvaluation:
    left: Decimal
    right: Decimal
    equal: bool


@dataclass(frozen=True)
class PointData:
    frame: str
    coordinates: tuple[Decimal, ...]
    unit: str


def parse_structured_data(kind: str, value: str) -> StructuredData:
    """Validate a CBIT data annotation from its text representation."""
    return StructuredData(kind, value)


def evaluate_equation(
    expression: str,
    variables: Mapping[str, Decimal | int | float | str] | None = None,
) -> EquationEvaluation:
    """Evaluate one equality using arithmetic-only syntax and explicit variables."""
    if expression.count("=") != 1:
        raise ValueError("an equation must contain exactly one equals sign")
    left_text, right_text = (part.strip() for part in expression.split("=", 1))
    if not left_text or not right_text:
        raise ValueError("both sides of an equation must have a value")
    values = {
        name: _to_decimal(value, f"variable {name}")
        for name, value in (variables or {}).items()
    }
    left = _evaluate_expression(left_text, values)
    right = _evaluate_expression(right_text, values)
    return EquationEvaluation(left, right, left == right)


def equation_variables(expression: str) -> tuple[str, ...]:
    """Return distinct symbolic names in an equation, in source order."""
    if expression.count("=") != 1:
        raise ValueError("an equation must contain exactly one equals sign")
    names: list[str] = []
    for side in expression.split("=", 1):
        tree = _parse_math_tree(side.strip())
        _validate_math_tree(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id not in names:
                names.append(node.id)
    return tuple(names)


def parse_point(value: str) -> PointData:
    """Read an explicit POINT payload with a frame, coordinates, and unit."""
    try:
        raw = json.loads(value)
    except (json.JSONDecodeError, RecursionError) as error:
        raise ValueError("POINT data must be valid JSON") from error
    if not isinstance(raw, dict):
        raise ValueError("POINT data must be a JSON object")
    frame = raw.get("frame")
    unit = raw.get("unit")
    coordinates = raw.get("coordinates")
    if not isinstance(frame, str) or not frame.strip():
        raise ValueError("POINT data needs a non-empty frame")
    if not isinstance(unit, str) or not unit.strip():
        raise ValueError("POINT data needs a unit")
    if not isinstance(coordinates, list) or len(coordinates) not in (2, 3):
        raise ValueError("POINT coordinates must contain two or three numbers")
    parsed = tuple(
        _to_decimal(number, "coordinate") for number in coordinates
    )
    definition = unit_definition(unit)
    if definition.dimension not in {"length", "dimensionless"}:
        raise ValueError("POINT units must be a length unit or dimensionless")
    return PointData(frame.strip(), parsed, unit.strip().upper())


def point_distance_from_origin(point: PointData) -> Decimal:
    """Calculate Euclidean distance from the origin in the point's unit."""
    squared = sum((coordinate * coordinate for coordinate in point.coordinates), Decimal(0))
    return squared.sqrt()


def describe_structured_data(data: StructuredData) -> str:
    """Return a short deterministic explanation suitable for the chat UI."""
    if data.kind == "NUMBER":
        return f"Stored numeric value: {data.value}."
    if data.kind == "EQUATION":
        variables = equation_variables(data.value)
        if variables:
            return (
                f"Stored equation: {data.value}. It needs values for "
                f"{', '.join(variables)} before it can be checked."
            )
        result = evaluate_equation(data.value)
        verdict = "equal" if result.equal else "not equal"
        return (
            f"Equation check: {result.left} {verdict} {result.right} "
            f"({data.value})."
        )
    if data.kind == "POINT":
        point = parse_point(data.value)
        distance = point_distance_from_origin(point)
        return (
            f"Stored {len(point.coordinates)}D point in frame {point.frame}: "
            f"({', '.join(map(str, point.coordinates))}) {point.unit}; "
            f"distance from origin is {distance} {point.unit}."
        )
    return f"Stored {data.kind} data: {data.value}."


def _normalize_number(value: str) -> str:
    number = _to_decimal(value, "number")
    return _decimal_text(number)


def _normalize_point(value: str) -> str:
    point = parse_point(value)
    return json.dumps(
        {
            "frame": point.frame,
            "coordinates": [_decimal_text(item) for item in point.coordinates],
            "unit": point.unit,
        },
        separators=(",", ":"),
        ensure_ascii=True,
    )


def _normalize_json(value: str) -> str:
    try:
        parsed = json.loads(
            value,
            parse_constant=lambda constant: (_ for _ in ()).throw(
                ValueError(f"{constant} is not valid finite JSON")
            ),
        )
    except (json.JSONDecodeError, TypeError, RecursionError) as error:
        raise ValueError("structured data must be valid JSON") from error
    try:
        encoded = json.dumps(
            parsed,
            ensure_ascii=True,
            allow_nan=False,
            separators=(",", ":"),
        )
    except (TypeError, ValueError, RecursionError) as error:
        raise ValueError("structured data must contain only JSON values") from error
    if len(encoded) > _MAX_PAYLOAD_LENGTH:
        raise ValueError("structured data JSON exceeds 16384 characters")
    return encoded


def _validate_equation(value: str) -> None:
    if value.count("=") != 1:
        raise ValueError("an equation must contain exactly one equals sign")
    names: set[str] = set()
    for side in value.split("=", 1):
        if not side.strip():
            raise ValueError("both sides of an equation must have a value")
        tree = _parse_math_tree(side.strip())
        _validate_math_tree(tree)
        names.update(node.id for node in ast.walk(tree) if isinstance(node, ast.Name))
    if not names:
        evaluate_equation(value)


def _parse_math_tree(expression: str) -> ast.Expression:
    try:
        tree = ast.parse(expression, mode="eval")
    except (SyntaxError, RecursionError) as error:
        raise ValueError("equation contains invalid arithmetic syntax") from error
    return tree


def _validate_math_tree(tree: ast.Expression) -> None:
    allowed_operators = (
        ast.Add,
        ast.Sub,
        ast.Mult,
        ast.Div,
        ast.Pow,
        ast.UAdd,
        ast.USub,
    )
    nodes = list(ast.walk(tree))
    if len(nodes) > _MAX_AST_NODES:
        raise ValueError("equation is too complex")
    for node in nodes:
        if isinstance(node, ast.Expression | ast.Load):
            continue
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise ValueError("equations may contain only numeric constants")
            if isinstance(node.value, float) and not math.isfinite(node.value):
                raise ValueError("equation constants must be finite")
            continue
        if isinstance(node, ast.Name):
            continue
        if isinstance(node, ast.BinOp) and isinstance(node.op, allowed_operators[:5]):
            continue
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, allowed_operators[5:]):
            continue
        if isinstance(node, allowed_operators):
            continue
        raise ValueError(f"unsupported equation syntax: {type(node).__name__}")


def _evaluate_expression(expression: str, variables: Mapping[str, Decimal]) -> Decimal:
    tree = _parse_math_tree(expression)
    _validate_math_tree(tree)

    def evaluate(node: ast.AST) -> Decimal:
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant):
            return _to_decimal(node.value, "constant")
        if isinstance(node, ast.Name):
            try:
                return variables[node.id]
            except KeyError as error:
                raise ValueError(f"no value was provided for {node.id}") from error
        if isinstance(node, ast.UnaryOp):
            value = evaluate(node.operand)
            if isinstance(node.op, ast.UAdd):
                return value
            if isinstance(node.op, ast.USub):
                return -value
        if isinstance(node, ast.BinOp):
            left = evaluate(node.left)
            right = evaluate(node.right)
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
                elif isinstance(node.op, ast.Pow):
                    if right != right.to_integral_value() or abs(right) > _MAX_POWER:
                        raise ValueError("equation powers must be integers from -100 to 100")
                    result = left ** int(right)
                else:
                    raise ValueError("unsupported arithmetic operator")
            if not result.is_finite():
                raise ValueError("equation result must be finite")
            return result
        raise ValueError(f"unsupported equation syntax: {type(node).__name__}")

    try:
        with localcontext() as context:
            context.prec = 50
            return evaluate(tree)
    except (DecimalException, InvalidOperation, OverflowError, ZeroDivisionError) as error:
        raise ValueError("equation could not be evaluated") from error


def _to_decimal(value: object, label: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise ValueError(f"{label} must be a finite number")
    try:
        normalized = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"{label} must be a finite number") from error
    if not normalized.is_finite() or abs(normalized.adjusted()) > 1_000:
        raise ValueError(f"{label} must be a finite, reasonably sized number")
    return normalized


def _decimal_text(value: Decimal) -> str:
    return format(value, "f") if value == value.to_integral_value() else str(value.normalize())
