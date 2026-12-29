import unittest

from eru.assessment.epbap03 import CASE_FUNCTIONS, run_case, run_all


class EPBAP03Tests(unittest.TestCase):
    def test_program_contains_seven_adversarial_and_scale_cases(self):
        self.assertEqual(
            tuple(CASE_FUNCTIONS),
            ("G1", "G2", "G3", "G4", "G5", "G6", "G7"),
        )

    def test_every_assessment_case_passes(self):
        for case_id in CASE_FUNCTIONS:
            with self.subTest(case=case_id):
                self.assertTrue(run_case(case_id).passed)

    def test_large_mixed_workload_uses_indexed_candidates(self):
        result = run_case("G7")
        observations = "\n".join(result.observations)
        self.assertTrue(result.passed)
        self.assertIn("Registered rules: 5000", observations)
        self.assertIn("Rules actually evaluated: 16", observations)
        self.assertIn("Pattern match attempts: 80", observations)

    def test_proof_chain_is_recoverable(self):
        result = run_case("G6")
        self.assertTrue(result.passed)
        self.assertIn("Final derivation points to intermediate: True", result.observations)

    def test_non_interactive_runner(self):
        results = run_all(interactive=False)
        self.assertEqual(len(results), 7)
        self.assertTrue(all(item.passed for item in results))

    def test_unknown_case_is_rejected(self):
        with self.assertRaises(KeyError):
            run_case("UNKNOWN")


if __name__ == "__main__":
    unittest.main()
