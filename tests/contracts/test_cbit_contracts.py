from __future__ import annotations

import unittest

from eru.contracts.cbit import CBitInput, PropositionRecord
from eru.dev import CBitInput as DeveloperCBitInput


class CBitContractTests(unittest.TestCase):
    def test_developer_api_reexports_shared_cbit_input(self) -> None:
        self.assertIs(DeveloperCBitInput, CBitInput)

    def test_valid_cbit_input_preserves_optional_fields(self) -> None:
        value = CBitInput(
            "DOG",
            "CHASE",
            "CAT",
            extra_role="LOCATION",
            extra_value="PARK",
            modifier="PAST",
            context="example",
        )
        self.assertEqual(value.subject, "DOG")
        self.assertEqual(value.extra_role, "LOCATION")
        self.assertEqual(value.modifier, "PAST")

    def test_empty_required_component_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            CBitInput("DOG", "CHASE", " ")

    def test_extra_role_and_value_must_be_paired(self) -> None:
        with self.assertRaises(ValueError):
            CBitInput("DOG", "CHASE", "CAT", extra_role="LOCATION")


if __name__ == "__main__":
    unittest.main()
