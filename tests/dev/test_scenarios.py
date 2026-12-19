from __future__ import annotations

import unittest
from decimal import Decimal

from eru.dev.scenarios import list_scenarios, run_scenario


class GuidedScenarioTests(unittest.TestCase):
    def test_scenarios_show_inputs_and_results(self) -> None:
        scenarios = list_scenarios()
        self.assertEqual(len(scenarios), 7)
        for item in scenarios:
            with self.subTest(scenario=item["id"]):
                result = run_scenario(item["id"])
                self.assertIn("inputs", result)
                self.assertIn("actions", result)
                self.assertIn("results", result)
                self.assertIn("takeaway", result)
                self.assertTrue(result["name"])
                self.assertTrue(result["purpose"])
                self.assertGreater(len(result["actions"]), 0)
                self.assertGreater(len(result["takeaway"]), 40)

    def test_unfamiliar_predicate_is_preserved_without_assertion(self) -> None:
        result = run_scenario("unknown-predicate")
        self.assertEqual(result["inputs"]["cbit"]["predicate"], "GLORP")
        self.assertEqual(result["results"]["stored_predicate"], "GLORP")
        self.assertIn("PREDICATE:GLORP", result["results"]["unknown_parts"])
        self.assertEqual(result["results"]["evidence_count"], 0)

    def test_transitivity_requires_an_explicit_rule(self) -> None:
        without_rule = run_scenario("no-implicit-rule")
        with_rule = run_scenario("category-transitivity")
        self.assertEqual(without_rule["results"]["inference_count"], 0)
        self.assertEqual(with_rule["results"]["inference_count"], 1)
        self.assertTrue(with_rule["results"]["converged"])
        self.assertTrue(with_rule["results"]["inferences"][0]["explanation"].steps)

    def test_unknown_scenario_has_a_clear_error(self) -> None:
        with self.assertRaisesRegex(KeyError, "unknown guided scenario"):
            run_scenario("missing")

    def test_definition_is_applied_to_a_new_individual_with_a_two_premise_proof(self) -> None:
        result = run_scenario("apply-definition")
        self.assertEqual(result["results"]["definition_cbit_sizes"], ["QUAD", "QUAD"])
        self.assertEqual(result["results"]["inference_count"], 1)
        conclusion = result["results"]["inferences"][0]
        self.assertEqual(conclusion["assessment"].value, "INFERRED")
        self.assertEqual(
            sum("evidence=1" in step for step in conclusion["explanation"].steps), 2
        )

    def test_conditional_exception_scenario_applies_only_to_eligible_person(self) -> None:
        result = run_scenario("conditional-exception")
        self.assertTrue(result["results"]["converged"])
        self.assertEqual(result["results"]["inference_count"], 1)
        conclusion = result["results"]["inferences"][0]
        self.assertEqual(conclusion["assessment"].value, "INFERRED")
        self.assertGreaterEqual(len(conclusion["explanation"].steps), 6)
        self.assertEqual(
            sum("event-record:KIVA" in step for step in conclusion["explanation"].steps),
            2,
        )
        self.assertEqual(conclusion["subject_label"], "KIVA")
        self.assertEqual(result["inputs"]["rule"]["exception_count"], 1)

    def test_quantity_scenario_converts_units_before_comparing(self) -> None:
        result = run_scenario("quantity-unit-comparison")
        self.assertEqual(result["results"]["relation"], "EQUAL")
        self.assertEqual(Decimal(result["results"]["left_value"]), Decimal("1"))
        self.assertEqual(
            Decimal(result["results"]["right_value_in_left_unit"]), Decimal("1")
        )
        self.assertEqual(result["results"]["comparison_unit"], "KG")
        self.assertIn("convert", result["takeaway"].lower())

    def test_communication_scenario_links_facts_and_redacts_deception(self) -> None:
        result = run_scenario("honest-communication-plan")
        values = result["results"]
        self.assertEqual(values["factual_status"], "PLANNED")
        self.assertTrue(values["factual_draft_retained"])
        self.assertEqual(len(values["factual_sources"]), 1)
        self.assertEqual(values["deceptive_status"], "BLOCKED")
        self.assertFalse(values["deceptive_draft_retained"])
        self.assertEqual(values["deceptive_sources_retained"], [])


if __name__ == "__main__":
    unittest.main()
