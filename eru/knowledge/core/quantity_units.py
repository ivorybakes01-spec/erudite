"""Small explicit unit registry shared by quantitative and spatial reasoning."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class UnitDefinition:
    dimension: str
    to_base: Decimal


_UNITS: dict[str, UnitDefinition] = {
    "1": UnitDefinition("dimensionless", Decimal("1")),
    "PERCENT": UnitDefinition("dimensionless", Decimal("0.01")),
    "ITEM": UnitDefinition("count", Decimal("1")),
    "ITEMS": UnitDefinition("count", Decimal("1")),
    "COUNT": UnitDefinition("count", Decimal("1")),
    "MM": UnitDefinition("length", Decimal("0.001")),
    "CM": UnitDefinition("length", Decimal("0.01")),
    "M": UnitDefinition("length", Decimal("1")),
    "KM": UnitDefinition("length", Decimal("1000")),
    "MG": UnitDefinition("mass", Decimal("0.000001")),
    "G": UnitDefinition("mass", Decimal("0.001")),
    "KG": UnitDefinition("mass", Decimal("1")),
    "S": UnitDefinition("time", Decimal("1")),
    "SEC": UnitDefinition("time", Decimal("1")),
    "MIN": UnitDefinition("time", Decimal("60")),
    "H": UnitDefinition("time", Decimal("3600")),
    "HR": UnitDefinition("time", Decimal("3600")),
    "ML": UnitDefinition("volume", Decimal("0.001")),
    "L": UnitDefinition("volume", Decimal("1")),
}


def unit_definition(unit: str) -> UnitDefinition:
    normalized = unit.strip().upper()
    try:
        return _UNITS[normalized]
    except KeyError as error:
        raise ValueError(f"unsupported unit: {unit!r}") from error


def convert_value(value: Decimal, source_unit: str, target_unit: str) -> Decimal:
    source = unit_definition(source_unit)
    target = unit_definition(target_unit)
    if source.dimension != target.dimension:
        raise ValueError(
            f"incompatible units: {source_unit!r} and {target_unit!r}"
        )
    return value * source.to_base / target.to_base
