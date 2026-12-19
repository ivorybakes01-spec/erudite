"""Conservative point and axis-aligned region reasoning in named frames."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from eru.knowledge.core.quantity_units import convert_value, unit_definition
from eru.knowledge.core.semantic_core import QuantityMeasurement, SpatialPosition, SpatialRegion


@dataclass(frozen=True)
class SpatialComparison:
    frame: str
    directions: tuple[str, ...]
    distance: Decimal
    unit: str
    near: bool | None
    evidence: tuple[str, str]


def compare_positions(
    first: SpatialPosition,
    second: SpatialPosition,
    *,
    near_threshold: QuantityMeasurement | None = None,
) -> SpatialComparison:
    _require_compatible_frames(first.frame, first.coordinates, first.unit,
                               second.frame, second.coordinates, second.unit)
    deltas = tuple(
        convert_value(right, second.unit, first.unit) - left
        for left, right in zip(first.coordinates, second.coordinates, strict=True)
    )
    axis_names = ("X", "Y", "Z")
    directions = tuple(
        f"{'POSITIVE' if delta > 0 else 'NEGATIVE' if delta < 0 else 'SAME'}_"
        f"{axis_names[index]}"
        for index, delta in enumerate(deltas)
    )
    distance = sum(
        (delta * delta for delta in deltas),
        Decimal(0),
    ).sqrt()
    near: bool | None = None
    if near_threshold is not None:
        if unit_definition(near_threshold.unit).dimension != "length":
            raise ValueError("near threshold must use a length unit")
        threshold = convert_value(near_threshold.value, near_threshold.unit, first.unit)
        if threshold < 0:
            raise ValueError("near threshold must be non-negative")
        near = distance <= threshold
    return SpatialComparison(
        first.frame,
        directions,
        distance,
        first.unit,
        near,
        (str(first.evidence_id), str(second.evidence_id)),
    )


def point_within_region(point: SpatialPosition, region: SpatialRegion) -> bool:
    _require_compatible_frames(
        point.frame, point.coordinates, point.unit,
        region.frame, region.minimum, region.unit,
    )
    if len(region.minimum) != len(region.maximum):
        raise ValueError("spatial region bounds have inconsistent dimensions")
    coordinates = tuple(
        convert_value(value, point.unit, region.unit)
        for value in point.coordinates
    )
    return all(
        minimum <= coordinate <= maximum
        for coordinate, minimum, maximum
        in zip(coordinates, region.minimum, region.maximum, strict=True)
    )


def regions_overlap(first: SpatialRegion, second: SpatialRegion) -> bool:
    _require_compatible_frames(
        first.frame, first.minimum, first.unit,
        second.frame, second.minimum, second.unit,
    )
    second_minimum = tuple(
        convert_value(value, second.unit, first.unit) for value in second.minimum
    )
    second_maximum = tuple(
        convert_value(value, second.unit, first.unit) for value in second.maximum
    )
    return all(
        first.minimum[index] <= second_maximum[index]
        and second_minimum[index] <= first.maximum[index]
        for index in range(len(first.minimum))
    )


def _require_compatible_frames(
    first_frame: str,
    first_coordinates: tuple[Decimal, ...],
    first_unit: str,
    second_frame: str,
    second_coordinates: tuple[Decimal, ...],
    second_unit: str,
) -> None:
    if first_frame != second_frame:
        raise ValueError("spatial reasoning requires the same coordinate frame")
    if len(first_coordinates) != len(second_coordinates):
        raise ValueError("spatial reasoning requires matching dimensions")
    if unit_definition(first_unit).dimension != "length":
        raise ValueError("spatial coordinates must use length units")
    if unit_definition(second_unit).dimension != "length":
        raise ValueError("spatial coordinates must use length units")
