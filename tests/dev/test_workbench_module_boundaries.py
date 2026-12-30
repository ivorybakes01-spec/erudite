import unittest
from unittest.mock import patch

from eru.dev import ui
from eru.dev import workbench_page
from eru.dev import workbench_http
from eru.dev import workbench_knowledge
from eru.dev import workbench_api
from eru.dev import workbench_dialogue
from eru.dev import workbench_tools
from eru.dev import workbench_state
from eru.dev import workbench_lifecycle
from eru.dev.interface import DeveloperInterface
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

    def test_ui_reexports_http_transport_from_single_owner(self):
        self.assertIs(ui.make_handler, workbench_http.make_handler)
        self.assertIs(ui.serve, workbench_http.serve)
        self.assertIs(ui.main, workbench_http.main)
        self.assertIs(
            ui._is_read_only_reasoning_command,
            workbench_http._is_read_only_reasoning_command,
        )
        self.assertIs(
            ui._READ_ONLY_POST_ENDPOINTS,
            workbench_http._READ_ONLY_POST_ENDPOINTS,
        )
        self.assertTrue(
            workbench_http._is_read_only_reasoning_command(
                "/api/cbit/talk", {"cbit": "TRACE (DOG IS_A ANIMAL)"}
            )
        )

    def test_knowledge_service_resolves_current_interface_after_restore_or_reset(self):
        current = [DeveloperInterface()]
        service = workbench_knowledge.WorkbenchKnowledgeService(
            lambda: current[0],
            lexical_database="lexical.sqlite3",
            native_dataset="native.json.gz",
            conceptnet_database="conceptnet.sqlite3",
        )
        self.assertIs(service.interface, current[0])
        replacement = DeveloperInterface()
        current[0] = replacement
        self.assertIs(service.interface, replacement)
        self.assertIs(ui.WorkbenchKnowledgeService, workbench_knowledge.WorkbenchKnowledgeService)

    def test_cbit_dialogue_methods_delegate_to_single_service(self):
        workbench = ui.DeveloperWorkbench()
        self.assertIsInstance(
            workbench.dialogue, workbench_dialogue.CBitDialogueService
        )
        self.assertIs(workbench.dialogue.interface, workbench.interface)
        record = workbench.interface.assert_cbit(
            ui.CBitInput("DOG", "IS_A", "ANIMAL"),
            source="test:dialogue-boundary",
        )
        expected = {"message": "delegated"}
        with patch.object(
            workbench.dialogue,
            "_cbit_dialogue_result",
            return_value=expected,
        ) as renderer:
            self.assertEqual(workbench._cbit_dialogue_result(record), expected)
        renderer.assert_called_once_with(
            record, include_explanation=False, interface=None
        )
        with patch.object(
            workbench.dialogue,
            "_handle_cbit_command",
            return_value=expected,
        ) as command:
            self.assertEqual(workbench._handle_cbit_command("HELP"), expected)
        command.assert_called_once_with("HELP")
        self.assertTrue(callable(workbench.dialogue._dialogue_inference))
        self.assertTrue(callable(workbench.dialogue._dialogue_referents))

    def test_counterfactual_parser_is_owned_by_dialogue_service(self):
        self.assertIs(
            ui._split_counterfactual_replacement,
            workbench_dialogue._split_counterfactual_replacement,
        )
        self.assertEqual(
            workbench_dialogue._split_counterfactual_replacement(
                '(BIRD HAS_PROPERTY HOLLOW_BONES) INSTEAD OF '
                '(BIRD HAS_PROPERTY WINGS)'
            ),
            (
                '(BIRD HAS_PROPERTY HOLLOW_BONES)',
                '(BIRD HAS_PROPERTY WINGS)',
            ),
        )

    def test_tool_catalog_and_invocation_are_owned_by_tool_service(self):
        workbench = ui.DeveloperWorkbench()
        self.assertIsInstance(workbench.tools, workbench_tools.WorkbenchToolService)
        self.assertIs(ui._TOOL_METHODS, workbench_tools._TOOL_METHODS)
        names = {item["name"] for item in workbench.tool_catalog()}
        self.assertIn("observe", names)
        with patch.object(
            workbench.tools, "tool_catalog", return_value=[{"name": "delegated"}]
        ) as catalog:
            self.assertEqual(workbench.tool_catalog(), [{"name": "delegated"}])
        catalog.assert_called_once_with()
        with patch.object(
            workbench.tools, "invoke_tool", return_value={"ok": True}
        ) as invoke:
            payload = {"operation": "observe", "arguments": {}}
            self.assertEqual(workbench.invoke_tool(payload), {"ok": True})
        invoke.assert_called_once_with(payload)

    def test_state_and_snapshot_are_owned_by_state_service(self):
        workbench = ui.DeveloperWorkbench()
        self.assertIsInstance(
            workbench.state_service, workbench_state.WorkbenchStateService
        )
        self.assertFalse(hasattr(workbench.state_service, "workbench"))
        self.assertIs(workbench.state_service._interface_provider(), workbench.interface)
        self.assertIs(workbench.state_service._lock, workbench.lock)
        self.assertEqual(workbench.state_service._workspace_path_provider(), workbench.workspace_path)
        actual_state = workbench.state()
        self.assertEqual(actual_state["propositions"], [])
        self.assertFalse(actual_state["persistence"]["enabled"])
        self.assertIsInstance(workbench.snapshot(), dict)
        with patch.object(
            workbench.state_service, "state", return_value={"state": "delegated"}
        ) as state:
            self.assertEqual(workbench.state(), {"state": "delegated"})
        state.assert_called_once_with()
        with patch.object(
            workbench.state_service, "snapshot", return_value={"snapshot": True}
        ) as snapshot:
            self.assertEqual(workbench.snapshot(), {"snapshot": True})
        snapshot.assert_called_once_with()

    def test_workspace_lifecycle_service_owns_creation_persistence_and_replacement(self):
        workbench = ui.DeveloperWorkbench()
        self.assertIsInstance(
            workbench.lifecycle, workbench_lifecycle.WorkbenchLifecycleService
        )
        self.assertIsInstance(workbench.lifecycle.workbench, workbench_lifecycle.LifecycleHost)
        initial = workbench.interface
        with patch.object(
            workbench.lifecycle, "new_interface", return_value=initial
        ) as create:
            self.assertIs(workbench._new_interface(), initial)
        create.assert_called_once_with()

        with patch.object(
            workbench.lifecycle, "persist"
        ) as persist:
            workbench.persist()
        persist.assert_called_once_with()

        snapshot = workbench.snapshot()
        restored = workbench.restore(snapshot)
        self.assertIs(workbench.interface, restored)
        self.assertIsNotNone(workbench.interface._checkpoint_callback)
        replacement = workbench.reset()
        self.assertIs(workbench.interface, replacement)
        self.assertIsNotNone(workbench.interface._checkpoint_callback)

    def test_workbench_handle_delegates_to_single_api_dispatcher(self):
        workbench = ui.DeveloperWorkbench()
        expected = (200, {"delegated": True})
        with patch(
            "eru.dev.ui.handle_workbench_request",
            return_value=expected,
        ) as dispatcher:
            self.assertEqual(workbench.handle("/api/example", {"x": 1}), expected)
        dispatcher.assert_called_once_with(workbench, "/api/example", {"x": 1})
        self.assertTrue(callable(workbench_api.handle_workbench_request))


if __name__ == "__main__":
    unittest.main()
