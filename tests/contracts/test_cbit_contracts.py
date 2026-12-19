from __future__ import annotations

import unittest

from eru.contracts.cbit import CBitInput, PropositionRecord
from eru.dev import CBitInput as DeveloperCBitInput
from eru.dev.interface import (
    CBitInput as InterfaceCBitInput,
    PropositionRecord as InterfacePropositionRecord,
)


class CBitContractTests(unittest.TestCase):
    def test_developer_api_reexports_shared_cbit_input(self) -> None:
        self.assertIs(DeveloperCBitInput, CBitInput)

    def test_legacy_interface_imports_remain_compatible(self) -> None:
        self.assertIs(InterfaceCBitInput, CBitInput)
        self.assertIs(InterfacePropositionRecord, PropositionRecord)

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

    def test_non_string_required_component_is_rejected_cleanly(self) -> None:
        with self.assertRaisesRegex(TypeError, "subject must be a string"):
            CBitInput(None, "CHASE", "CAT")  # type: ignore[arg-type]

    def test_non_string_optional_component_is_rejected_cleanly(self) -> None:
        with self.assertRaisesRegex(TypeError, "context must be a string or None"):
            CBitInput("DOG", "CHASE", "CAT", context=42)  # type: ignore[arg-type]

    def test_extra_role_and_value_must_be_paired(self) -> None:
        with self.assertRaises(ValueError):
            CBitInput("DOG", "CHASE", "CAT", extra_role="LOCATION")

    def test_extra_proposition_requires_three_nonempty_strings(self) -> None:
        with self.assertRaises(TypeError):
            CBitInput(
                "DOG", "CHASE", "CAT",
                extra_role="DETAIL",
                extra_proposition=("CAT", "IS_A", None),  # type: ignore[arg-type]
            )


if __name__ == "__main__":
    unittest.main()
