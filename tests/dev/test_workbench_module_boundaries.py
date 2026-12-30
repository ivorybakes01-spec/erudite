import unittest

from eru.dev import ui
from eru.dev import workbench_page
from eru.dev import workbench_serialization


class WorkbenchModuleBoundaryTests(unittest.TestCase):
    def test_ui_reexports_static_page_from_page_module(self):
        self.assertIs(ui._PAGE, workbench_page.PAGE)
        self.assertIn("Erudite | Knowledge and reasoning workspace", ui._PAGE)

    def test_ui_reexports_serialization_helpers_from_single_owner(self):
        for name in (
            "_type_name",
            "_json_template",
            "_decode_tool_value",
            "_json_value",
        ):
            with self.subTest(helper=name):
                self.assertIs(
                    getattr(ui, name),
                    getattr(workbench_serialization, name),
                )

    def test_ui_retains_endpoint_and_tool_registries(self):
        self.assertIn("/api/scenarios/run", ui._READ_ONLY_POST_ENDPOINTS)
        self.assertIn("observe", ui._TOOL_METHODS)
        self.assertIn("run_reasoning_task", ui._TOOL_METHODS)

    def test_serialization_helpers_preserve_basic_json_behavior(self):
        self.assertEqual(workbench_serialization._json_value({"a": (1, 2)}), {"a": [1, 2]})
        self.assertEqual(workbench_serialization._decode_tool_value("7", str), "7")
        self.assertEqual(workbench_serialization._json_template(int), 0)


if __name__ == "__main__":
    unittest.main()
