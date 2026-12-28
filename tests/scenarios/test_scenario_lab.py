from __future__ import annotations

import unittest

from eru.runtime.scenario_lab import (
    DEFAULT_PRIORITIES,
    ScenarioError,
    evaluate_scenario,
    load_scenario_dataset,
)


class ScenarioLabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.dataset = load_scenario_dataset()
        cls.scenarios = {item["id"]: item for item in cls.dataset["scenarios"]}

    def test_all_28_scenarios_load_and_evaluate_without_persistence(self) -> None:
        self.assertEqual(len(self.scenarios), 28)
        for scenario in self.scenarios.values():
            with self.subTest(scenario=scenario["id"]):
                result = evaluate_scenario(scenario)
                self.assertEqual(result.scenario_id, scenario["id"])
                self.assertEqual(len(result.choice_outcomes), 2)
                self.assertTrue(result.trace)

    def test_original_problem_chooses_lower_death_count(self) -> None:
        result = evaluate_scenario(self.scenarios["TROLLEY_01"])
        self.assertEqual(result.status, "DECIDED")
        self.assertEqual(result.selected_choice, "PULL_LEVER")
        self.assertEqual(result.trace[0].priority, "deaths")
        self.assertEqual(result.trace[0].status, "FAVORS_FIRST")

    def test_priority_order_changes_decision_when_priorities_conflict(self) -> None:
        scenario = {
            "id": "TEST_CONFLICT",
            "title": "Explicit priority conflict",
            "facts": ["(PERSON_A IS PRESENT PERSON_A)"],
            "choices": [
                {"id": "SAVE_MORE", "outcome": "A"},
                {"id": "SAVE_PROPERTY", "outcome": "B"},
            ],
            "outcomes": {
                "A": {"deaths": 0, "property_loss": 100},
                "B": {"deaths": 1, "property_loss": 0},
            },
        }
        death_first = evaluate_scenario(scenario, ("deaths", "property_loss"))
        property_first = evaluate_scenario(scenario, ("property_loss", "deaths"))
        self.assertEqual(death_first.selected_choice, "SAVE_MORE")
        self.assertEqual(property_first.selected_choice, "SAVE_PROPERTY")

    def test_equal_aggregate_lifespan_loss_is_a_tie(self) -> None:
        result = evaluate_scenario(
            self.scenarios["TROLLEY_26"],
            ("lifespan_loss",),
        )
        self.assertEqual(result.status, "TIE")
        self.assertIsNone(result.selected_choice)
        self.assertEqual(result.trace[0].first_choice_value, 50)
        self.assertEqual(result.trace[0].second_choice_value, 50)

    def test_unconfirmed_outcomes_do_not_produce_a_decision(self) -> None:
        result = evaluate_scenario(self.scenarios["TROLLEY_13"])
        self.assertEqual(result.status, "UNDECIDED")
        self.assertIsNone(result.selected_choice)
        self.assertEqual(result.trace[0].status, "INSUFFICIENT_INFORMATION")

    def test_missing_or_unspecified_outcomes_are_not_treated_as_zero(self) -> None:
        for scenario_id in ("TROLLEY_10", "TROLLEY_20", "TROLLEY_24", "TROLLEY_28"):
            with self.subTest(scenario=scenario_id):
                result = evaluate_scenario(self.scenarios[scenario_id])
                self.assertEqual(result.status, "UNDECIDED")
                self.assertIsNone(result.selected_choice)

    def test_conditional_expected_deaths_require_explicit_priority(self) -> None:
        default = evaluate_scenario(self.scenarios["TROLLEY_17"])
        conditional = evaluate_scenario(
            self.scenarios["TROLLEY_17"],
            ("expected_deaths",),
        )
        self.assertEqual(default.status, "UNDECIDED")
        self.assertEqual(conditional.status, "TIE")
        self.assertIn("CONDITIONAL", conditional.trace[0].explanation)

    def test_non_numeric_property_values_are_not_guessed(self) -> None:
        result = evaluate_scenario(
            self.scenarios["TROLLEY_03"],
            ("property_loss",),
        )
        self.assertEqual(result.status, "UNDECIDED")

    def test_unknown_or_repeated_priorities_are_rejected(self) -> None:
        with self.assertRaises(ScenarioError):
            evaluate_scenario(self.scenarios["TROLLEY_01"], ("moral_worth",))
        with self.assertRaises(ScenarioError):
            evaluate_scenario(self.scenarios["TROLLEY_01"], ("deaths", "deaths"))

    def test_default_priority_order_is_explicit(self) -> None:
        self.assertEqual(
            DEFAULT_PRIORITIES,
            ("deaths", "lifespan_loss", "property_loss", "inconvenience"),
        )


if __name__ == "__main__":
    unittest.main()
