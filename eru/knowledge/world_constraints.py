"""Evidence-linked quantitative and spatial constraint reasoning.

This module computes only from explicit typed records. It does not create
propositions, infer missing coordinates, convert coordinate frames, or promote
calculated results into canonical knowledge.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext
from enum import Enum

from eru.knowledge.core.quantity_units import convert_value, unit_definition
from eru.knowledge.core.semantic_core_models import (
    EvidenceId,
    PropositionId,
    QuantityMeasurement,
    SpatialPosition,
    SpatialRegion,
)


class QuantityRelation(str, Enum):
    LESS_THAN = "LESS_THAN"
    EQUAL = "EQUAL"
    GREATER_THAN = "GREATER_THAN"


class SpatialRelation(str, Enum):
    INSIDE = "INSIDE"
    OUTSIDE = "OUTSIDE"
    BOUNDARY = "BOUNDARY"
    OVERLAPS = "OVERLAPS"
    DISJOINT = "DISJOINT"


@dataclass(frozen=True)
class QuantityComparison:
    left_proposition_id: PropositionId
    left_evidence_id: EvidenceId
    right_proposition_id: PropositionId
    right_evidence_id: EvidenceId
    left_value: Decimal
    right_value_in_left_unit: Decimal
    unit: str
    relation: QuantityRelation
    rule: str = "UNIT_NORMALIZED_NUMERIC_COMPARISON"

    @property
    def premises(self) -> tuple[tuple[PropositionId, EvidenceId], ...]:
        return (
            (self.left_proposition_id, self.left_evidence_id),
            (self.right_proposition_id, self.right_evidence_id),
        )


@dataclass(frozen=True)
class DistanceAssessment:
    first_proposition_id: PropositionId
    first_evidence_id: EvidenceId
    second_proposition_id: PropositionId
    second_evidence_id: EvidenceId
    distance: Decimal
    unit: str
    frame: str
    rule: str = "EUCLIDEAN_DISTANCE_SAME_FRAME"

    @property
    def premises(self) -> tuple[tuple[PropositionId, EvidenceId], ...]:
        return (
            (self.first_proposition_id, self.first_evidence_id),
            (self.second_proposition_id, self.second_evidence_id),
        )


@dataclass(frozen=True)
class SpatialAssessment:
    position_proposition_id: PropositionId
    position_evidence_id: EvidenceId
    region_proposition_id: PropositionId
    region_evidence_id: EvidenceId
    relation: SpatialRelation
    frame: str
    rule: str = "AXIS_ALIGNED_REGION_POINT_TEST"

    @property
    def premises(self) -> tuple[tuple[PropositionId, EvidenceId], ...]:
        return (
            (self.position_proposition_id, self.position_evidence_id),
            (self.region_proposition_id, self.region_evidence_id),
        )


@dataclass(frozen=True)
class RegionOverlapAssessment:
    first_proposition_id: PropositionId
    first_evidence_id: EvidenceId
    second_proposition_id: PropositionId
    second_evidence_id: EvidenceId
    relation: SpatialRelation
    frame: str
    rule: str = "AXIS_ALIGNED_REGION_INTERSECTION"

    @property
    def premises(self) -> tuple[tuple[PropositionId, EvidenceId], ...]:
        return (
            (self.first_proposition_id, self.first_evidence_id),
            (self.second_proposition_id, self.second_evidence_id),
        )


def compare_quantities(
    left: QuantityMeasurement,
    right: QuantityMeasurement,
) -> QuantityComparison:
    """Compare compatible typed quantities after converting right to left units."""
    left_definition = unit_definition(left.unit)
    right_definition = unit_definition(right.unit)
    if left_definition.dimension != right_definition.dimension:
        raise ValueError(
            f"incompatible quantity dimensions: {left.unit!r} and {right.unit!r}"
        )
    converted = convert_value(right.value, right.unit, left.unit)
    relation = (
        QuantityRelation.LESS_THAN if left.value < converted
        else QuantityRelation.GREATER_THAN if left.value > converted
        else QuantityRelation.EQUAL
    )
    return QuantityComparison(
        left.proposition_id, left.evidence_id,
        right.proposition_id, right.evidence_id,
        left.value, converted, left.unit, relation,
    )


def _validate_spatial_pair(
    first_frame: str,
    first_coordinates: tuple[Decimal, ...],
    first_unit: str,
    second_frame: str,
    second_coordinates: tuple[Decimal, ...],
    second_unit: str,
) -> tuple[Decimal, ...]:
    if first_frame != second_frame:
        raise ValueError(
            f"incompatible coordinate frames: {first_frame!r} and {second_frame!r}"
        )
    if len(first_coordinates) != len(second_coordinates):
        raise ValueError("spatial dimensionality does not match")
    first_definition = unit_definition(first_unit)
    second_definition = unit_definition(second_unit)
    if first_definition.dimension != "length" or second_definition.dimension != "length":
        raise ValueError("spatial coordinates require length units")
    return tuple(
        convert_value(value, second_unit, first_unit)
        for value in second_coordinates
    )


def distance_between(
    first: SpatialPosition,
    second: SpatialPosition,
) -> DistanceAssessment:
    """Compute Euclidean distance only within one named coordinate frame."""
    second_coordinates = _validate_spatial_pair(
        first.frame, first.coordinates, first.unit,
        second.frame, second.coordinates, second.unit,
    )
    with localcontext() as context:
        context.prec = 50
        squared = sum(
            ((a - b) * (a - b) for a, b in zip(
                first.coordinates, second_coordinates, strict=True
            )),
            Decimal(0),
        )
        distance = squared.sqrt()
    return DistanceAssessment(
        first.proposition_id, first.evidence_id,
        second.proposition_id, second.evidence_id,
        distance, first.unit, first.frame,
    )


def point_in_region(
    point: SpatialPosition,
    region: SpatialRegion,
) -> SpatialAssessment:
    """Classify a point against an evidence-backed axis-aligned region.

    Boundary is distinct from strict interior. A point outside any one axis
    is OUTSIDE; coordinate-frame conversion is deliberately unsupported.
    """
    coordinates = _validate_spatial_pair(
        point.frame, point.coordinates, point.unit,
        region.frame, region.minimum, region.unit,
    )
    maximum = tuple(
        convert_value(value, region.unit, point.unit)
        for value in region.maximum
    )
    minimum = tuple(
        convert_value(value, region.unit, point.unit)
        for value in region.minimum
    )
    if any(value < low or value > high for value, low, high in zip(
        point.coordinates, minimum, maximum, strict=True
    )):
        relation = SpatialRelation.OUTSIDE
    elif any(value == low or value == high for value, low, high in zip(
        point.coordinates, minimum, maximum, strict=True
    )):
        relation = SpatialRelation.BOUNDARY
    else:
        relation = SpatialRelation.INSIDE
    return SpatialAssessment(
        point.proposition_id, point.evidence_id,
        region.proposition_id, region.evidence_id,
        relation, point.frame,
    )


def compare_regions(
    first: SpatialRegion,
    second: SpatialRegion,
) -> RegionOverlapAssessment:
    """Detect intersection of axis-aligned regions in a shared frame."""
    second_minimum = _validate_spatial_pair(
        first.frame, first.minimum, first.unit,
        second.frame, second.minimum, second.unit,
    )
    second_maximum = tuple(
        convert_value(value, second.unit, first.unit)
        for value in second.maximum
    )
    overlaps = all(
        first_low <= second_high and second_low <= first_high
        for first_low, first_high, second_low, second_high in zip(
            first.minimum, first.maximum, second_minimum, second_maximum,
            strict=True,
        )
    )
    return RegionOverlapAssessment(
        first.proposition_id, first.evidence_id,
        second.proposition_id, second.evidence_id,
        SpatialRelation.OVERLAPS if overlaps else SpatialRelation.DISJOINT,
        first.frame,
    )
