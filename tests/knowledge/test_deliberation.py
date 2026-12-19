from __future__ import annotations

import unittest

from eru.dev.interface import CBitInput, DeveloperInterface
from eru.knowledge.core.deliberation import deliberate_on_query
from eru.runtime.cbit_conversation import CBitQueryPattern


class DeliberationTests(unittest.TestCase):
    def test_two_premise_search_reports_when_its_pair_budget_truncates(self) -> None:
        interface = DeveloperInterface()
        for subject in ("ALPHA", "BETA"):
            for predicate, value in (
                ("HAS_KEY", "BRASS_KEY"),
                ("KNOWS_CODE", "ENTRY_CODE"),
                ("IS_IN", "VAULT"),
            ):
                interface.assert_cbit(
                    CBitInput(subject, predicate, value, context="test"),
                    source="test-example",
                )
            interface.assert_cbit(
                CBitInput(subject, "CAN_OPEN", "VAULT", context="test"),
                source="test-example",
            )

        report = deliberate_on_query(
            interface,
            CBitQueryPattern("ALPHA", "CAN_OPEN", None, "test"),
            max_premise_pairs_per_conclusion=1,
            max_candidates=100,
            max_results=100,
        )

        self.assertTrue(report.truncated)
        self.assertTrue(any(" AND " in item.rule_text for item in report.candidates))

        bounded_report = deliberate_on_query(
            interface,
            CBitQueryPattern("ALPHA", "CAN_OPEN", None, "test"),
            max_generated_candidates=1,
        )
        self.assertTrue(bounded_report.truncated)

        with self.assertRaisesRegex(ValueError, "limits must be positive"):
            deliberate_on_query(
                interface,
                CBitQueryPattern("ALPHA", "CAN_OPEN", None, "test"),
                max_premise_pairs_per_conclusion=0,
            )
        with self.assertRaisesRegex(ValueError, "limits must be positive"):
            deliberate_on_query(
                interface,
                CBitQueryPattern("ALPHA", "CAN_OPEN", None, "test"),
                max_generated_candidates=0,
            )


if __name__ == "__main__":
    unittest.main()
