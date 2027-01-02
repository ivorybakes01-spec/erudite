from __future__ import annotations

import unittest
from io import StringIO

from tools.human_knowledge_benchmark import run


class HumanKnowledgeQueryBenchmarkTests(unittest.TestCase):
    def test_cbit_retrieval_scope_unknowns_and_refusals(self):
        output = StringIO()
        self.assertEqual(run(stream=output), 0, msg=output.getvalue())
        self.assertIn("66 cases", output.getvalue())
        self.assertIn("66/66 (100.0%)", output.getvalue())
        self.assertIn("All benchmark cases passed.", output.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
