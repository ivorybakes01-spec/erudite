import unittest
from eru.assessment.epbap01 import BATTERIES, CASES, _case_result
from eru.runtime.cbit_conversation import parse_cbit_tuple

class EPBAP01DatasetTests(unittest.TestCase):
    def test_dataset_has_40_unique_cases(self):
        self.assertEqual(len(CASES), 40)
        self.assertEqual(len({case.case_id for case in CASES}), 40)
        self.assertEqual(len(BATTERIES), 8)
        for code, _ in BATTERIES:
            expected = 6 if code == "B1" else (4 if code == "B8" else 5)
            self.assertEqual(sum(case.battery == code for case in CASES), expected)

    def test_all_background_and_challenge_inputs_are_valid_manual_cbits(self):
        for case in CASES:
            for raw in (*case.background, *case.challenges):
                parsed = parse_cbit_tuple(raw)
                self.assertTrue(parsed.subject and parsed.predicate and parsed.object)

    def test_each_case_matches_its_explicit_oracle(self):
        for case in CASES:
            with self.subTest(case=case.case_id):
                observed, _statuses, _adequacy = _case_result(case)
                self.assertEqual(observed, case.expected)

    def test_unknown_query_is_not_false(self):
        case = next(item for item in CASES if item.case_id == "B1.04")
        observed, statuses, _ = _case_result(case)
        self.assertEqual(observed, "UNKNOWN")
        self.assertEqual(statuses, ())

    def test_challenging_evidence_is_preserved(self):
        case = next(item for item in CASES if item.case_id == "B1.02")
        observed, statuses, _ = _case_result(case)
        self.assertEqual(observed, "CONFLICTING")
        self.assertIn("CONFLICTING", statuses)

if __name__ == "__main__":
    unittest.main()
