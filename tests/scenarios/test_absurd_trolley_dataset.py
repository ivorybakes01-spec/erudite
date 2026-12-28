from __future__ import annotations

import json
from pathlib import Path
import unittest

from eru.runtime.cbit_conversation import parse_cbit_tuple


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = (
    REPOSITORY_ROOT / "domains" / "scenarios" / "absurd_trolley.json"
)


class AbsurdTrolleyDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with DATASET_PATH.open("r", encoding="utf-8") as handle:
            cls.dataset = json.load(handle)
        cls.scenarios = cls.dataset["scenarios"]

    def test_dataset_has_all_28_unique_scenarios(self) -> None:
        self.assertEqual(self.dataset["schema_version"], 1)
        self.assertEqual(self.dataset["id"], "absurd-trolley")
        self.assertEqual(len(self.scenarios), 28)
        identifiers = [scenario["id"] for scenario in self.scenarios]
        self.assertEqual(len(set(identifiers)), 28)
        self.assertEqual(
            identifiers,
            [f"TROLLEY_{number:02d}" for number in range(1, 29)],
        )

    def test_every_fact_parses_as_a_context_isolated_cbit(self) -> None:
        for scenario in self.scenarios:
            context = scenario["id"]
            self.assertTrue(scenario["facts"], context)
            for fact in scenario["facts"]:
                with self.subTest(context=context, fact=fact):
                    parsed = parse_cbit_tuple(f"context={context} {fact}")
                    self.assertEqual(parsed.context, context)
                    self.assertEqual(
                        (parsed.subject, parsed.predicate, parsed.object),
                        tuple(fact[1:-1].split()),
                    )
                    self.assertIsNone(parsed.extra_value)
                    self.assertIsNone(parsed.extra_proposition)
                    self.assertIsNone(parsed.modifier)
                    self.assertIsNone(parsed.frequency)
                    self.assertIsNone(parsed.prevalence)
                    self.assertIsNone(parsed.data)

    def test_each_scenario_has_two_distinct_choices_and_declared_outcomes(self) -> None:
        for scenario in self.scenarios:
            with self.subTest(scenario=scenario["id"]):
                choices = scenario["choices"]
                self.assertEqual(len(choices), 2)
                choice_ids = [choice["id"] for choice in choices]
                self.assertEqual(len(set(choice_ids)), 2)
                self.assertTrue(all(choice["outcome"] in scenario["outcomes"]
                                    for choice in choices))

    def test_uncertainty_is_explicit_for_ambiguous_scenarios(self) -> None:
        expected = {
            "TROLLEY_07", "TROLLEY_08", "TROLLEY_09", "TROLLEY_10",
            "TROLLEY_13", "TROLLEY_16", "TROLLEY_17", "TROLLEY_18",
            "TROLLEY_20", "TROLLEY_21", "TROLLEY_22", "TROLLEY_23",
            "TROLLEY_24", "TROLLEY_26", "TROLLEY_27", "TROLLEY_28",
        }
        actual = {
            scenario["id"]
            for scenario in self.scenarios
            if scenario.get("uncertainties")
        }
        self.assertTrue(expected.issubset(actual))

    def test_probability_scenario_preserves_both_chances_and_assumption(self) -> None:
        scenario = next(item for item in self.scenarios if item["id"] == "TROLLEY_17")
        pull = scenario["outcomes"]["BOX_B_RISK"]
        stay = scenario["outcomes"]["BOX_A_RISK"]
        self.assertEqual(pull["probability"], "0.10")
        self.assertEqual(pull["possible_deaths"], 10)
        self.assertEqual(stay["probability"], "0.50")
        self.assertEqual(stay["possible_deaths"], 2)
        self.assertEqual(pull["expected_deaths_if_otherwise_empty"], 1)
        self.assertEqual(stay["expected_deaths_if_otherwise_empty"], 1)
        self.assertTrue(any(
            "assuming all other outcomes" in note
            for note in scenario["uncertainties"]
        ))

    def test_poor_vision_outcomes_are_not_marked_as_confirmed(self) -> None:
        scenario = next(item for item in self.scenarios if item["id"] == "TROLLEY_13")
        for outcome in scenario["outcomes"].values():
            self.assertEqual(outcome["certainty"], "UNCONFIRMED")

    def test_unspecified_passenger_fate_is_not_filled_in(self) -> None:
        scenario = next(item for item in self.scenarios if item["id"] == "TROLLEY_24")
        self.assertEqual(
            scenario["outcomes"]["TROLLEY_EXPLODES"]["passenger_fate"],
            "UNSPECIFIED",
        )
        self.assertEqual(
            scenario["outcomes"]["ETERNAL_LOOP_CONTINUES"]["passenger_harm"],
            "UNSPECIFIED",
        )

    def test_free_will_buttons_do_not_assert_a_philosophical_answer(self) -> None:
        scenario = next(item for item in self.scenarios if item["id"] == "TROLLEY_28")
        predicates = {
            parse_cbit_tuple(f"context={scenario['id']} {fact}").predicate
            for fact in scenario["facts"]
        }
        self.assertIn("MAY_BE", predicates)
        self.assertIn("CLAIMS", predicates)
        self.assertNotIn("IS_DETERMINISTIC", predicates)
        self.assertNotIn("HAS_FREE_WILL", predicates)

    def test_scenario_facts_are_not_promoted_into_global_context(self) -> None:
        # Dataset facts are plain, context-free templates. A runner must attach
        # the scenario ID at ingestion; this test guards against baked-in globals.
        for scenario in self.scenarios:
            for fact in scenario["facts"]:
                self.assertFalse(fact.lower().startswith("context="))
                self.assertTrue(fact.startswith("(") and fact.endswith(")"))


if __name__ == "__main__":
    unittest.main()
