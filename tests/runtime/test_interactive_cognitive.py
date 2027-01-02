from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from eru.dev import DeveloperInterface
from eru.runtime.integrated_runtime import EruditeRuntime
from eru.runtime.interactive import (
    handle_cbit_message, handle_cbit_reference, handle_cbit_request,
)


class InteractiveCognitiveCommandTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.runtime = EruditeRuntime(
            DeveloperInterface(),
            Path(self.directory.name) / "interactive.sqlite",
            session_id="interactive-command-test",
        )

    def tearDown(self):
        self.runtime.close()
        self.directory.cleanup()

    def test_request_command_uses_cbit_and_prints_answer_trace(self):
        self.runtime.agency.add_objective(
            "interactive-objective",
            "Check the CBit command path",
            priority=10,
            source="test",
        )
        output = io.StringIO()
        with redirect_stdout(output):
            result = handle_cbit_request(
                self.runtime, "(ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)"
            )
        self.assertIsNotNone(result)
        self.assertEqual(
            result.cognitive_result.operation, "agency_query"
        )
        self.assertIn("ANSWER: STATUS: OK", output.getvalue())
        self.assertIn("Pre-output review:", output.getvalue())
        self.assertIn("universal_pre_output_review", output.getvalue())

    def test_message_command_routes_cbit_question_through_conversation_loop(self):
        output = io.StringIO()
        with redirect_stdout(output):
            result = handle_cbit_message(
                self.runtime, "QUESTION: ASK (DOG CAN FLY)"
            )
        self.assertIsNotNone(result.conversation_turn)
        self.assertIn("ANSWER: STATUS: UNKNOWN", output.getvalue())
        self.assertIn("English readback:", output.getvalue())
        self.assertIn("Pre-output review:", output.getvalue())

    def test_message_command_records_explicit_cbit_assertion_as_user_evidence(self):
        output = io.StringIO()
        with redirect_stdout(output):
            result = handle_cbit_message(
                self.runtime, "ASSERTION: (ALICE READ BOOK)"
            )
        self.assertIsNotNone(result.conversation_turn)
        matching = tuple(
            item for item in self.runtime.interface.workspace.reasoner.core.cbits()
            if item.predicate == "READ"
        )
        self.assertEqual(len(matching), 1)
        evidence = self.runtime.interface.workspace.reasoner.core.evidence_for(
            matching[0].proposition.id
        )
        self.assertTrue(evidence)
        self.assertIn("ACKNOWLEDGMENT", output.getvalue())

    def test_request_command_refuses_unknown_cbit_operations(self):
        output = io.StringIO()
        with redirect_stdout(output):
            result = handle_cbit_request(
                self.runtime, "(ERU REQUEST_UNKNOWN_OPERATION ALL)"
            )
        self.assertEqual(result.cognitive_result.status, "UNKNOWN_OPERATION")
        self.assertIn("STATUS: UNKNOWN_OPERATION", output.getvalue())

    def test_reference_helpers_emit_reversible_cbit_labels(self):
        output = io.StringIO()
        with redirect_stdout(output):
            handle_cbit_reference(self.runtime, "GOAL", "proposition-id")
            handle_cbit_reference(self.runtime, "TASK", "task-id")
        lines = [line.strip() for line in output.getvalue().splitlines()]
        self.assertEqual(
            lines[0],
            self.runtime.cognitive.reasoning_goal_reference("proposition-id"),
        )
        self.assertEqual(
            lines[1],
            self.runtime.cognitive.reasoning_task_reference("task-id"),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
