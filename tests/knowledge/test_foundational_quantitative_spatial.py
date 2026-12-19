from __future__ import annotations

import unittest
from decimal import Decimal

from eru.dev import CBitInput, DeveloperInterface
from eru.knowledge.core.semantic_core import EvidenceStance, SemanticCore


class QuantitativeReasoningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api = DeveloperInterface()

    def measurement(self, label: str, value: str, unit: str):
        proposition, evidence = self.api.assert_cbit(
            CBitInput(label, "HAS_MEASURE", f"{label}_VALUE"),
            source=f"measurement:{label}",
        )
        return self.api.record_quantity(
            proposition.id, str(evidence.id), value, unit
        )

    def test_comparison_arithmetic_and_ratio_convert_compatible_units(self) -> None:
        one = self.measurement("ONE", "1.5", "m")
        two = self.measurement("TWO", "200", "cm")

        comparison = self.api.compare_quantities(one, two)
        total = self.api.add_quantities(one, two)
        difference = self.api.subtract_quantities(two, one)
        ratio = self.api.ratio_quantities(two, one)

        self.assertEqual(comparison.relation.value, "LESS")
        self.assertEqual(comparison.right_value, Decimal("2.00"))
        self.assertEqual(total.value, Decimal("3.50"))
        self.assertEqual(total.unit, "M")
        self.assertEqual(difference.value, Decimal("50.0"))
        self.assertEqual(difference.unit, "CM")
        self.assertEqual(ratio.value, Decimal("1.333333333333333333333333333"))
        self.assertEqual(ratio.unit, "1")

    def test_incompatible_dimensions_and_zero_ratio_are_rejected(self) -> None:
        distance = self.measurement("DISTANCE", "2", "m")
        mass = self.measurement("MASS", "2", "kg")
        zero = self.measurement("ZERO", "0", "cm")

        with self.assertRaisesRegex(ValueError, "incompatible units"):
            self.api.compare_quantities(distance, mass)
        with self.assertRaisesRegex(ZeroDivisionError, "must not be zero"):
            self.api.ratio_quantities(distance, zero)

    def test_unknown_units_and_non_finite_measurements_are_rejected(self) -> None:
        proposition, evidence = self.api.assert_cbit(
            CBitInput("OBJECT", "HAS_SIZE", "VALUE"), source="size"
        )
        with self.assertRaisesRegex(ValueError, "unsupported unit"):
            self.api.record_quantity(proposition.id, str(evidence.id), "1", "furlong")
        with self.assertRaisesRegex(ValueError, "finite number"):
            self.api.record_quantity(proposition.id, str(evidence.id), "NaN", "m")

    def test_measurement_requires_supporting_evidence_for_same_proposition(self) -> None:
        first, evidence = self.api.assert_cbit(
            CBitInput("BOX", "HAS_SIZE", "HEIGHT_VALUE"), source="first"
        )
        other, _ = self.api.assert_cbit(
            CBitInput("BOX", "HAS_SIZE", "WIDTH_VALUE"), source="other"
        )
        with self.assertRaisesRegex(ValueError, "evidence for its proposition"):
            self.api.record_quantity(other.id, str(evidence.id), 10, "cm")

        self.api.workspace.reasoner.add_evidence(
            first.id, EvidenceStance.CHALLENGES, "review", 1.0
        )
        self.assertEqual(self.api.quantity_measurements(first.id), ())


class SpatialReasoningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api = DeveloperInterface()

    def position(self, name: str, coordinates: tuple[str, ...], unit: str):
        proposition, evidence = self.api.assert_cbit(
            CBitInput(name, "LOCATED_AT", f"{name}_POINT"),
            source=f"position:{name}",
        )
        self.api.record_position(
            proposition.id,
            str(evidence.id),
            frame="MAP_A",
            coordinates=coordinates,
            unit=unit,
        )
        return self.api.spatial_positions(proposition.id)[0]

    def test_point_comparison_reports_frame_relative_direction_distance_and_near(self) -> None:
        first = self.position("FIRST", ("0", "0"), "m")
        second = self.position("SECOND", ("300", "400"), "cm")
        threshold_proposition, threshold_evidence = self.api.assert_cbit(
            CBitInput("MAP", "HAS_NEAR_THRESHOLD", "THRESHOLD"),
            source="threshold",
        )
        threshold = self.api.record_quantity(
            threshold_proposition.id,
            str(threshold_evidence.id),
            "5",
            "m",
        )

        result = self.api.compare_positions(
            first, second, near_threshold=threshold
        )

        self.assertEqual(result.directions, ("POSITIVE_X", "POSITIVE_Y"))
        self.assertEqual(result.distance, Decimal("5"))
        self.assertEqual(result.unit, "M")
        self.assertTrue(result.near)

    def test_regions_support_point_containment_and_overlap(self) -> None:
        point = self.position("POINT", ("2", "2"), "m")
        region_prop, region_evidence = self.api.assert_cbit(
            CBitInput("ROOM", "HAS_REGION", "ROOM_BOUNDS"), source="region"
        )
        region = self.api.record_region(
            region_prop.id,
            str(region_evidence.id),
            frame="MAP_A",
            minimum=("0", "0"),
            maximum=("3", "3"),
            unit="m",
        )
        overlap_prop, overlap_evidence = self.api.assert_cbit(
            CBitInput("HALL", "HAS_REGION", "HALL_BOUNDS"), source="overlap"
        )
        overlap = self.api.record_region(
            overlap_prop.id,
            str(overlap_evidence.id),
            frame="MAP_A",
            minimum=("3", "2"),
            maximum=("4", "4"),
            unit="m",
        )

        self.assertTrue(self.api.point_within_region(point, region))
        self.assertTrue(self.api.regions_overlap(region, overlap))

    def test_spatial_comparison_requires_same_frame_and_dimension(self) -> None:
        first = self.position("FIRST", ("0", "0"), "m")
        proposition, evidence = self.api.assert_cbit(
            CBitInput("SECOND", "LOCATED_AT", "SECOND_POINT"), source="second"
        )
        second = self.api.record_position(
            proposition.id,
            str(evidence.id),
            frame="MAP_B",
            coordinates=("1", "1"),
            unit="m",
        )

        with self.assertRaisesRegex(ValueError, "same coordinate frame"):
            self.api.compare_positions(first, second)

    def test_invalid_spatial_geometry_and_threshold_are_rejected(self) -> None:
        proposition, evidence = self.api.assert_cbit(
            CBitInput("AREA", "HAS_REGION", "BOUNDS"), source="bounds"
        )
        with self.assertRaisesRegex(ValueError, "must not exceed"):
            self.api.record_region(
                proposition.id,
                str(evidence.id),
                frame="MAP_A",
                minimum=("2", "0"),
                maximum=("1", "1"),
                unit="m",
            )

        one = self.position("ONE", ("0", "0"), "m")
        two = self.position("TWO", ("1", "1"), "m")
        threshold_prop, threshold_evidence = self.api.assert_cbit(
            CBitInput("MAP", "HAS_THRESHOLD", "THRESHOLD"),
            source="threshold",
        )
        wrong_dimension = self.api.record_quantity(
            threshold_prop.id, str(threshold_evidence.id), "5", "kg"
        )
        with self.assertRaisesRegex(ValueError, "length"):
            self.api.compare_positions(one, two, near_threshold=wrong_dimension)

    def test_typed_records_round_trip_in_developer_snapshot(self) -> None:
        position = self.position("POINT", ("1.25", "2.5"), "m")
        proposition, evidence = self.api.assert_cbit(
            CBitInput("OBJECT", "HAS_WEIGHT", "WEIGHT_VALUE"), source="weight"
        )
        quantity = self.api.record_quantity(
            proposition.id, str(evidence.id), "2.75", "kg"
        )
        region_prop, region_evidence = self.api.assert_cbit(
            CBitInput("AREA", "HAS_REGION", "BOUNDS"), source="bounds"
        )
        region = self.api.record_region(
            region_prop.id,
            str(region_evidence.id),
            frame="MAP_A",
            minimum=("0", "0"),
            maximum=("5", "5"),
            unit="m",
        )

        restored = DeveloperInterface.restore(self.api.snapshot())

        self.assertEqual(restored.quantity_measurements(proposition.id), (quantity,))
        self.assertEqual(restored.spatial_positions(position.proposition_id), (position,))
        self.assertEqual(restored.spatial_regions(region_prop.id), (region,))

    def test_semantic_core_restores_legacy_snapshot_without_typed_records(self) -> None:
        snapshot = self.api.workspace.reasoner.core.to_dict()
        snapshot["format_version"] = 2
        snapshot.pop("quantity_measurements")
        snapshot.pop("spatial_positions")
        snapshot.pop("spatial_regions")

        restored = SemanticCore.from_dict(snapshot)

        self.assertEqual(restored.quantity_measurements(), ())
        self.assertEqual(restored.spatial_positions(), ())
        self.assertEqual(restored.spatial_regions(), ())


if __name__ == "__main__":
    unittest.main()
