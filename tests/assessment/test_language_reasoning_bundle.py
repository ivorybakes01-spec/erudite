"""Regression tests for the combined reasoning/language assessment bundle."""
import unittest

from eru.assessment.language_reasoning_bundle import (
    run_bundle, run_language_matrix, run_reasoning_cases, run_scale_case,
)


class LanguageReasoningBundleTests(unittest.TestCase):
    def test_all_reasoning_cases_preserve_epistemic_status_in_language(self):
        results = run_reasoning_cases(show=False)
        self.assertEqual(len(results), 5)
        self.assertTrue(all(item.passed for item in results), results)

    def test_every_registered_predicate_has_singular_and_plural_rendering(self):
        results = run_language_matrix(show=False)
        self.assertGreaterEqual(len(results), 30)
        self.assertTrue(all(item.passed for item in results), results)

    def test_five_thousand_rule_scale_benchmark(self):
        results = run_scale_case(show=False)
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].passed, results[0].detail)

    def test_complete_bundle_passes(self):
        results = run_bundle(show=False)
        self.assertGreaterEqual(len(results), 40)
        self.assertTrue(all(item.passed for item in results), results)


if __name__ == "__main__":
    unittest.main()
