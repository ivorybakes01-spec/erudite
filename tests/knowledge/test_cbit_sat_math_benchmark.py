from __future__ import annotations

import contextlib
import io
import unittest

from tools.cbit_sat_math_benchmark import run


class CBitSatMathBenchmarkTests(unittest.TestCase):
    def test_trace_mode_prints_each_case_cbit_reasoning(self):
        report = io.StringIO()
        with contextlib.redirect_stdout(report):
            status = run(trace=True)
        output = report.getvalue()
        self.assertEqual(status, 0, output)
        self.assertIn("CASE E01", output)
        self.assertIn("CASE M01", output)
        self.assertIn("MATHEMATICAL_RELATION", output)
        self.assertIn("CALCULATION:", output)
        self.assertIn("REPLAY VERIFICATION: PASS", output)
        self.assertIn("CASE R01", output)
        self.assertIn("DISPOSITION: REFUSED", output)

    def test_original_cbit_math_benchmark(self):
        report = io.StringIO()
        with contextlib.redirect_stdout(report):
            status = run()
        self.assertEqual(status, 0, report.getvalue())
        self.assertIn("All benchmark cases passed.", report.getvalue())
        self.assertIn("Supported-case accuracy:", report.getvalue())
        self.assertIn("Expected-refusal accuracy:", report.getvalue())


if __name__ == "__main__":
    unittest.main()
