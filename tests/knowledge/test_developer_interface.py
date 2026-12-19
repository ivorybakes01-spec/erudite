from __future__ import annotations

import unittest

from eru.dev import CBitInput, DeveloperInterface
from eru.knowledge.core.inference_rules import category_transitivity_rule
from eru.knowledge.core.semantic_core import PropositionAssessment


class DeveloperInterfaceTests(unittest.TestCase):
    def test_structural_observation_and_assertion_are_separate_calls(self) -> None:
        api = DeveloperInterface()
        observation = api.observe(
            CBitInput(
                "ALICE", "GLORP", "BOOK_SPECIFIC",
                extra_role="PARTNER", extra_value="CAROL", modifier="PAST",
            ),
            markers=("PAST",),
        )
        self.assertEqual(observation.understanding.predicate, "GLORP")
        self.assertEqual(api.inspect(observation.cbit.id).assessment, PropositionAssessment.UNKNOWN)

        cbit, evidence = api.assert_cbit(
            CBitInput("ALICE", "BORROW", "BOOK_SPECIFIC"),
            source="fixture:borrow-1",
            confidence=0.8,
        )
        record = api.inspect(cbit.id)
        self.assertEqual(record.evidence, (evidence,))
        self.assertEqual(record.assessment, PropositionAssessment.SUPPORTED)

    def test_registered_general_rule_and_versioned_snapshot_round_trip(self) -> None:
        api = DeveloperInterface()
        api.assert_text("Every Vorp is a Naru.")
        api.assert_text("Every Naru is a Keld.")
        rule = category_transitivity_rule(predicate="IS_A")
        api.register_rule(rule)

        result = api.infer()
        self.assertTrue(result.converged)
        conclusion = result.inferences[0].conclusion
        explanation = api.explain(conclusion.id)
        self.assertTrue(explanation.steps)

        restored = DeveloperInterface.restore(api.snapshot())
        self.assertEqual(restored.rules(), (rule,))
        self.assertEqual(restored.inspect(conclusion.id).assessment, PropositionAssessment.INFERRED)

    def test_conflicting_rule_registration_requires_explicit_replacement(self) -> None:
        api = DeveloperInterface()
        api.register_rule(category_transitivity_rule(predicate="IS_A"))
        with self.assertRaises(ValueError):
            api.register_rule(category_transitivity_rule(predicate="BE"))

    def test_hypothesis_comparison_reports_alternatives_without_adjudicating(self) -> None:
        api = DeveloperInterface()
        first = api.hypothesize("PREDICATE", "GLORP", "may involve transfer")
        second = api.hypothesize("PREDICATE", "GLORP", "may involve exchange")
        comparison = api.compare_hypotheses(first.id, second.id)

        self.assertEqual(comparison.relation.value, "ALTERNATIVE")
        self.assertEqual(first.status.value, "CANDIDATE")
        self.assertEqual(second.status.value, "CANDIDATE")


if __name__ == "__main__":
    unittest.main()
