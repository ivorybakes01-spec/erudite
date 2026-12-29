import unittest

from eru.assessment.epbap02 import CASE_FUNCTIONS, run_case, run_all


class EPBAP02Tests(unittest.TestCase):
    def test_program_contains_seven_learning_cases_and_one_scale_case(self):
        self.assertEqual(
            tuple(CASE_FUNCTIONS),
            ("L1", "L2", "L3", "L4", "L5", "L6", "L7", "P1"),
        )

    def test_every_assessment_case_passes(self):
        for case_id in CASE_FUNCTIONS:
            with self.subTest(case=case_id):
                self.assertTrue(run_case(case_id).passed)

    def test_scale_case_avoids_exhaustive_rule_evaluation(self):
        result = run_case("P1")
        observations = "\n".join(result.observations)
        self.assertTrue(result.passed)
        self.assertIn("Registered rules: 500", observations)
        self.assertIn("Rules actually evaluated: 2", observations)

    def test_interactive_runner_can_be_executed_non_interactively(self):
        results = run_all(interactive=False)
        self.assertEqual(len(results), 8)
        self.assertTrue(all(item.passed for item in results))

    def test_unknown_case_is_rejected(self):
        with self.assertRaises(KeyError):
            run_case("UNKNOWN")


if __name__ == "__main__":
    unittest.main()
