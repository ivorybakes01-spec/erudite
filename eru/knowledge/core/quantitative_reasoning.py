"""Evidence-linked arithmetic and comparison for explicit measurements."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum

from eru.knowledge.core.quantity_units import convert_value, unit_definition
from eru.knowledge.core.semantic_core import QuantityMeasurement


class QuantityRelation(str, Enum):
    LESS = "LESS"
    EQUAL = "EQUAL"
    GREATER = "GREATER"


@dataclass(frozen=True)
class QuantityComparison:
    relation: QuantityRelation
    left_value: Decimal
    right_value: Decimal
    unit: str
    dimension: str
    evidence: tuple[str, str]


@dataclass(frozen=True)
class QuantityResult:
    value: Decimal
    unit: str
    dimension: str


def compare_quantities(
    left: QuantityMeasurement,
    right: QuantityMeasurement,
) -> QuantityComparison:
    left_unit = unit_definition(left.unit)
    right_value = convert_value(right.value, right.unit, left.unit)
    relation = (
        QuantityRelation.LESS
        if left.value < right_value
        else QuantityRelation.GREATER
        if left.value > right_value
        else QuantityRelation.EQUAL
    )
    return QuantityComparison(
        relation,
        left.value,
        right_value,
        left.unit,
        left_unit.dimension,
        (str(left.evidence_id), str(right.evidence_id)),
    )


def add_quantities(
    left: QuantityMeasurement,
    right: QuantityMeasurement,
) -> QuantityResult:
    _require_compatible(left, right)
    return QuantityResult(
        left.value + convert_value(right.value, right.unit, left.unit),
        left.unit,
        unit_definition(left.unit).dimension,
    )


def subtract_quantities(
    left: QuantityMeasurement,
    right: QuantityMeasurement,
) -> QuantityResult:
    _require_compatible(left, right)
    return QuantityResult(
        left.value - convert_value(right.value, right.unit, left.unit),
        left.unit,
        unit_definition(left.unit).dimension,
    )


def ratio_quantities(
    numerator: QuantityMeasurement,
    denominator: QuantityMeasurement,
) -> QuantityResult:
    _require_compatible(numerator, denominator)
    denominator_value = convert_value(
        denominator.value, denominator.unit, numerator.unit
    )
    if denominator_value == 0:
        raise ZeroDivisionError("quantity ratio denominator must not be zero")
    return QuantityResult(
        numerator.value / denominator_value,
        "1",
        "dimensionless",
    )


def _require_compatible(
    left: QuantityMeasurement,
    right: QuantityMeasurement,
) -> None:
    if unit_definition(left.unit).dimension != unit_definition(right.unit).dimension:
        raise ValueError(
            f"incompatible units: {left.unit!r} and {right.unit!r}"
        )
