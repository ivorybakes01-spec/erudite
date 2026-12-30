from __future__ import annotations

import unittest

from eru.knowledge.core import reasoning_controller as facade
from eru.knowledge.core import reasoning_operations as operations
from eru.knowledge.core import reasoning_rule_revision as revisions
from eru.knowledge.core import reasoning_support as support


class ReasoningServiceBoundaryTests(unittest.TestCase):
    def test_controller_reexports_operation_types(self) -> None:
        for name in (
            "EvidenceContrastOperation",
            "RegisteredRuleInferenceOperation",
            "RuleDiscoveryOperation",
            "AbductiveExplanationOperation",
            "GoalPlanningOperation",
            "QueryPatternLookupOperation",
        ):
            with self.subTest(name=name):
                self.assertIs(getattr(facade, name), getattr(operations, name))

    def test_controller_reexports_rule_revision_helpers(self) -> None:
        for name in (
            "_validate_feedback_rules",
            "_test_held_out_predictions",
            "_compare_related_rule_predictions",
            "_test_generated_rule_examples",
        ):
            with self.subTest(name=name):
                self.assertIs(getattr(facade, name), getattr(revisions, name))

    def test_shared_support_helpers_have_one_owner(self) -> None:
        for name in (
            "_referent_label",
            "_rules_scoped_to",
            "_render_proposition",
            "_are_opposite_claims",
        ):
            with self.subTest(name=name):
                self.assertIs(getattr(facade, name), getattr(support, name))

    def test_controller_keeps_its_orchestration_identity(self) -> None:
        self.assertEqual(facade.ReasoningController.__module__, "eru.knowledge.core.reasoning_controller")


if __name__ == "__main__":
    unittest.main()
