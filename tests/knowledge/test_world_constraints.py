import unittest
from decimal import Decimal

from eru.knowledge.core.semantic_core_models import (
    EvidenceId, PropositionId, QuantityMeasurement, SpatialPosition, SpatialRegion,
)
from eru.knowledge.world_constraints import (
    QuantityRelation, SpatialRelation, compare_quantities, compare_regions,
    distance_between, point_in_region,
)


P1, P2, P3 = PropositionId("p1"), PropositionId("p2"), PropositionId("p3")
E1, E2, E3 = EvidenceId("e1"), EvidenceId("e2"), EvidenceId("e3")


class QuantityConstraintTests(unittest.TestCase):
    def test_compatible_units_are_converted_before_comparison(self):
        left = QuantityMeasurement(P1, E1, Decimal("2"), "M")
        right = QuantityMeasurement(P2, E2, Decimal("150"), "CM")
        result = compare_quantities(left, right)
        self.assertEqual(result.right_value_in_left_unit, Decimal("1.50"))
        self.assertEqual(result.relation, QuantityRelation.GREATER_THAN)
        self.assertEqual(result.premises, ((P1, E1), (P2, E2)))

    def test_equivalent_units_compare_equal(self):
        left = QuantityMeasurement(P1, E1, Decimal("1"), "KG")
        right = QuantityMeasurement(P2, E2, Decimal("1000"), "G")
        self.assertEqual(compare_quantities(left, right).relation, QuantityRelation.EQUAL)

    def test_incompatible_dimensions_are_rejected(self):
        left = QuantityMeasurement(P1, E1, Decimal("1"), "M")
        right = QuantityMeasurement(P2, E2, Decimal("1"), "S")
        with self.assertRaises(ValueError):
            compare_quantities(left, right)

    def test_unknown_units_are_rejected(self):
        left = QuantityMeasurement(P1, E1, Decimal("1"), "FURLONG")
        right = QuantityMeasurement(P2, E2, Decimal("1"), "M")
        with self.assertRaises(ValueError):
            compare_quantities(left, right)


class SpatialConstraintTests(unittest.TestCase):
    def pos(self, x, y, z=None, *, frame="WORLD", unit="M", p=P1, e=E1):
        coordinates = (x, y) if z is None else (x, y, z)
        return SpatialPosition(
            p, e, frame, tuple(map(Decimal, map(str, coordinates))), unit
        )

    def region(self, low, high, *, frame="WORLD", unit="M", p=P2, e=E2):
        return SpatialRegion(
            p, e, frame,
            tuple(map(Decimal, map(str, low))),
            tuple(map(Decimal, map(str, high))),
            unit,
        )

    def test_distance_uses_unit_conversion(self):
        first = self.pos(0, 0, 0)
        second = self.pos(300, 400, 0, unit="CM", p=P2, e=E2)
        result = distance_between(first, second)
        self.assertEqual(result.distance, Decimal("5"))
        self.assertEqual(result.unit, "M")
        self.assertEqual(result.frame, "WORLD")
        self.assertEqual(result.premises, ((P1, E1), (P2, E2)))

    def test_distance_rejects_different_coordinate_frames(self):
        with self.assertRaises(ValueError):
            distance_between(self.pos(0, 0), self.pos(1, 1, frame="LOCAL"))

    def test_distance_rejects_different_dimensions(self):
        with self.assertRaises(ValueError):
            distance_between(self.pos(0, 0), self.pos(1, 1, 1, p=P2, e=E2))

    def test_point_inside_outside_and_boundary(self):
        box = self.region((0, 0, 0), (10, 10, 10))
        self.assertEqual(point_in_region(self.pos(5, 5, 5), box).relation, SpatialRelation.INSIDE)
        self.assertEqual(point_in_region(self.pos(11, 5, 5), box).relation, SpatialRelation.OUTSIDE)
        self.assertEqual(point_in_region(self.pos(0, 5, 5), box).relation, SpatialRelation.BOUNDARY)

    def test_point_region_converts_compatible_units(self):
        box = self.region((0, 0, 0), (1000, 1000, 1000), unit="CM")
        result = point_in_region(self.pos(5, 5, 5), box)
        self.assertEqual(result.relation, SpatialRelation.INSIDE)

    def test_point_region_rejects_different_frames(self):
        box = self.region((0, 0, 0), (10, 10, 10), frame="ROOM_A")
        with self.assertRaises(ValueError):
            point_in_region(self.pos(1, 1, 1, frame="ROOM_B"), box)

    def test_point_region_rejects_different_dimensions(self):
        box = self.region((0, 0), (10, 10))
        with self.assertRaises(ValueError):
            point_in_region(self.pos(1, 1, 1), box)

    def test_region_comparison_rejects_different_dimensions(self):
        first = self.region((0, 0), (2, 2))
        other = self.region((0, 0, 0), (2, 2, 2), p=P3, e=E3)
        with self.assertRaises(ValueError):
            compare_regions(first, other)

    def test_region_overlap_includes_shared_boundary(self):
        first = self.region((0, 0, 0), (2, 2, 2))
        touching = self.region((2, 0, 0), (4, 2, 2), p=P3, e=E3)
        self.assertEqual(compare_regions(first, touching).relation, SpatialRelation.OVERLAPS)

    def test_disjoint_regions_are_distinguished(self):
        first = self.region((0, 0, 0), (2, 2, 2))
        other = self.region((3, 0, 0), (4, 2, 2), p=P3, e=E3)
        self.assertEqual(compare_regions(first, other).relation, SpatialRelation.DISJOINT)

    def test_region_comparison_rejects_incompatible_frames(self):
        first = self.region((0, 0, 0), (2, 2, 2))
        other = self.region((0, 0, 0), (2, 2, 2), frame="LOCAL", p=P3, e=E3)
        with self.assertRaises(ValueError):
            compare_regions(first, other)


if __name__ == "__main__":
    unittest.main()
