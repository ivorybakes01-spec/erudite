from __future__ import annotations

import unittest
from decimal import Decimal

from eru.knowledge.core.semantic_core import SemanticCore
from eru.knowledge.core.structured_data import (
    StructuredData,
    describe_structured_data,
    evaluate_equation,
    parse_point,
    point_distance_from_origin,
)
from eru.runtime.cbit_conversation import parse_cbit_tuple


class StructuredDataTests(unittest.TestCase):
    def test_equation_is_safely_evaluated_and_can_use_explicit_variables(self) -> None:
        value = parse_cbit_tuple(
            '(EQUATION_1 HAS_VALUE FORMULA DATA=EQUATION:"2 * 2 = 4")'
        )

        self.assertEqual(value.data, StructuredData("EQUATION", "2 * 2 = 4"))
        self.assertIn("4 equal 4", describe_structured_data(value.data))
        self.assertEqual(
            evaluate_equation("x + 2 = 5", {"x": 3}),
            evaluate_equation("3 + 2 = 5"),
        )

    def test_equations_reject_non_arithmetic_syntax(self) -> None:
        for expression in (
            "__import__('os').system('echo unsafe') = 0",
            "2 ** 1000 = 4",
            "1 / 0 = 0",
        ):
            with self.subTest(expression=expression):
                if "1 / 0" in expression:
                    with self.assertRaises(ValueError):
                        describe_structured_data(
                            StructuredData("EQUATION", expression)
                        )
                else:
                    with self.assertRaises(ValueError):
                        StructuredData("EQUATION", expression)

    def test_point_data_is_validated_and_distance_is_calculated(self) -> None:
        data = StructuredData(
            "POINT",
            '{"frame":"MAP","coordinates":[3,4],"unit":"m"}',
        )
        point = parse_point(data.value)

        self.assertEqual(point.frame, "MAP")
        self.assertEqual(point.coordinates, (Decimal("3"), Decimal("4")))
        self.assertEqual(point.unit, "M")
        self.assertEqual(point_distance_from_origin(point), Decimal("5"))
        self.assertIn("distance from origin is 5 M", describe_structured_data(data))

    def test_custom_json_type_is_stored_canonically_and_survives_snapshot(self) -> None:
        data = StructuredData("MATRIX", '{"values": [[1, 2], [3, 4]]}')
        core = SemanticCore()
        subject = core.create_concept(label="MATRIX_A")
        obj = core.create_concept(label="MATRIX_VALUE")
        cbit = core.create_cbit(
            subject.id,
            "HAS_DATA",
            obj.id,
            data=data,
        )

        restored = SemanticCore.from_dict(core.to_dict())
        restored_cbit = restored.get_cbit(cbit.id)

        self.assertIsNotNone(restored_cbit)
        self.assertEqual(restored_cbit.proposition.data, data)

    def test_point_payload_rejects_bad_dimensions_and_non_length_units(self) -> None:
        for raw in (
            '{"frame":"MAP","coordinates":[1],"unit":"M"}',
            '{"frame":"MAP","coordinates":[1,2],"unit":"KG"}',
            '{"frame":"MAP","coordinates":[true,2],"unit":"M"}',
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                StructuredData("POINT", raw)


if __name__ == "__main__":
    unittest.main()
