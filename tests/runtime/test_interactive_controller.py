from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
import re
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from eru.dev.interface import CBitInput, DeveloperInterface
from eru.knowledge.core.semantic_core import EvidenceStance, Polarity
from eru.runtime.interactive import (
    handle_reasoning_task,
    handle_resume_task,
    handle_resume_task_by_objective,
    handle_task_history,
    handle_task_list,
    main,
)


class InteractiveControllerTests(unittest.TestCase):
    def test_saved_objective_can_reopen_a_unique_task_without_its_id(self) -> None:
        interface = DeveloperInterface()
        goal = interface.workspace.reasoner.create_triple(
            interface.workspace.reasoner.entity("DEVICE"),
            "IS_A",
            interface.workspace.reasoner.entity("APPLIANCE"),
            context="resume-objective",
        )
        objective = "Assess whether this device is an appliance."
        first = interface.run_reasoning_task(
            objective, (str(goal.id),), "resume-objective"
        )

        resumed = interface.resume_reasoning_task_by_objective(
            "  ASSESS WHETHER THIS DEVICE IS AN APPLIANCE.  "
        )

        self.assertEqual(resumed.task_id, first.task_id)
        self.assertEqual(len(interface.reasoning_task(first.task_id)["runs"]), 2)
        self.assertEqual(
            interface.reasoning_tasks_matching_objective(objective),
            (first.task_id,),
        )

    def test_objective_reopening_rejects_missing_or_ambiguous_matches(self) -> None:
        interface = DeveloperInterface()
        before = interface.snapshot()
        with self.assertRaisesRegex(KeyError, "no saved reasoning task"):
            interface.resume_reasoning_task_by_objective("No task has this objective.")
        self.assertEqual(interface.snapshot(), before)

        task_text = "Check whether this device can move."
        task_ids = []
        for label, context in (("DEVICE_A", "context-a"), ("DEVICE_B", "context-b")):
            goal = interface.workspace.reasoner.create_triple(
                interface.workspace.reasoner.entity(label),
                "CAN_MOVE",
                interface.workspace.reasoner.entity("TRUE"),
                context=context,
            )
            report = interface.run_reasoning_task(
                task_text, (str(goal.id),), context
            )
            task_ids.append(report.task_id)
        saved = interface.snapshot()

        with self.assertRaisesRegex(ValueError, "multiple saved tasks match") as error:
            interface.resume_reasoning_task_by_objective(task_text)

        self.assertTrue(all(task_id in str(error.exception) for task_id in task_ids))
        self.assertEqual(interface.snapshot(), saved)

    def test_shell_resumes_task_by_exact_saved_objective_text(self) -> None:
        interface = DeveloperInterface()
        goal = interface.workspace.reasoner.create_triple(
            interface.workspace.reasoner.entity("DEVICE"),
            "IS_A",
            interface.workspace.reasoner.entity("APPLIANCE"),
        )
        output = StringIO()
        objective = "Assess whether the device is an appliance."
        with redirect_stdout(output):
            handle_reasoning_task(interface, f"{goal.id} || {objective}")
            handle_resume_task_by_objective(interface, objective.upper())

        task_id = interface.reasoning_tasks()[0][0]
        self.assertIn(f"Resumed reasoning task: {task_id}", output.getvalue())
        self.assertEqual(len(interface.reasoning_task(task_id)["runs"]), 2)

    def test_shell_autosaves_and_restores_reasoning_tasks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            workspace_path = Path(directory) / "workspace.json"
            output = StringIO()
            with patch.dict(os.environ, {"ERU_CBIT_WORKSPACE": str(workspace_path)}), \
                    patch("eru.runtime.interactive._NATIVE_DATASET", workspace_path / "missing.gz"), \
                    patch("builtins.input", side_effect=["reasonq Is a dog an animal?", "quit"]), \
                    redirect_stdout(output):
                main(["--legacy-language"])

            self.assertTrue(workspace_path.is_file())
            restored = DeveloperInterface.load(str(workspace_path))
            tasks = restored.reasoning_tasks()
            self.assertEqual(len(tasks), 1)
            task_id = tasks[0][0]
            self.assertEqual(len(restored.reasoning_task(task_id)["runs"]), 1)

            output = StringIO()
            with patch.dict(os.environ, {"ERU_CBIT_WORKSPACE": str(workspace_path)}), \
                    patch("eru.runtime.interactive._NATIVE_DATASET", workspace_path / "missing.gz"), \
                    patch("builtins.input", side_effect=["resumeq Is a dog an animal?", "tasklist", "quit"]), \
                    redirect_stdout(output):
                main(["--legacy-language"])
            self.assertIn(task_id, output.getvalue())
            restored_again = DeveloperInterface.load(str(workspace_path))
            self.assertEqual(
                len(restored_again.reasoning_task(task_id)["runs"]),
                2,
            )

    def test_shell_defaults_to_cbit_only_and_routes_cbit_messages(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            workspace_path = Path(directory) / "workspace.json"
            output = StringIO()
            with patch.dict(os.environ, {"ERU_CBIT_WORKSPACE": str(workspace_path)}), \\
                    patch("eru.runtime.interactive._NATIVE_DATASET", workspace_path / "missing.gz"), \\
                    patch(
                        "builtins.input",
                        side_effect=[
                            "teach A dog is an animal.",
                            "message QUESTION: ASK (DOG CAN FLY)",
                            "help",
                            "quit",
                        ],
                    ), redirect_stdout(output):
                main([])

            transcript = output.getvalue()
            self.assertIn("CBit-only interactive runtime.", transcript)
            self.assertIn("legacy English interface", transcript)
            self.assertIn("ANSWER: STATUS: UNKNOWN", transcript)
            self.assertIn("CBit-only interactive commands", transcript)
            self.assertNotIn("  teach <sentence>", transcript)
            self.assertTrue(workspace_path.is_file())

    def test_open_ended_question_uses_query_pattern_and_resumes(self) -> None:
        interface = DeveloperInterface()
        fact, _ = interface.assert_cbit(
            CBitInput("DOG", "IS_A", "ANIMAL"),
            source="test:dog-animal",
        )
        evidence_count = len(interface.workspace.reasoner.core.evidences())

        report = interface.run_reasoning_question("What is a dog?")

        self.assertEqual(report.status.value, "COMPLETE")
        self.assertEqual(report.goals, ())
        self.assertEqual(len(report.query_results), 1)
        self.assertTrue(report.query_results[0].resolved)
        self.assertEqual(
            tuple(item.proposition_id for item in report.query_results[0].matches),
            (str(fact.id),),
        )
        self.assertEqual(len(interface.workspace.reasoner.core.evidences()), evidence_count)

        restored = DeveloperInterface.restore(interface.snapshot())
        resumed = restored.resume_reasoning_task(report.task_id)
        self.assertEqual(resumed.query_results, report.query_results)
        self.assertEqual(len(restored.reasoning_task(report.task_id)["runs"]), 2)

    def test_open_query_returns_conflicting_supported_claims_as_unresolved(self) -> None:
        interface = DeveloperInterface()
        positive, _ = interface.assert_cbit(
            CBitInput("DOG", "IS_A", "ANIMAL"), source="source:yes"
        )
        negative = interface.workspace.reasoner.core.create_proposition(
            positive.proposition.predicate,
            positive.proposition.arguments,
            polarity=Polarity.NEGATIVE,
            scope=positive.proposition.scope,
            quantification=positive.proposition.quantification,
            context=positive.proposition.context,
        )
        interface.add_evidence(
            negative.id, EvidenceStance.SUPPORTS, "source:no", 1.0
        )

        report = interface.run_reasoning_question("What is a dog?")

        self.assertEqual(report.status.value, "UNRESOLVED")
        self.assertEqual(len(report.query_results), 1)
        self.assertFalse(report.query_results[0].resolved)
        self.assertEqual(len(report.query_results[0].matches), 2)

    def test_relation_questions_use_bounded_open_slot_queries(self) -> None:
        interface = DeveloperInterface()
        known, _ = interface.assert_cbit(
            CBitInput("DOG", "LIVES_IN", "HOME"), source="test:dog-home"
        )

        report = interface.run_reasoning_question("Where does a dog live?")

        self.assertEqual(report.status.value, "COMPLETE")
        self.assertEqual(report.goals, ())
        self.assertEqual(len(report.query_results), 1)
        self.assertEqual(
            tuple(match.proposition_id for match in report.query_results[0].matches),
            (str(known.proposition.id),),
        )
        profile = report.query_results[0].matches[0].source_profiles[0]
        self.assertEqual(profile.source, "test:dog-home")
        self.assertEqual(profile.confidence_values, (1.0,))
        self.assertTrue(report.query_results[0].matches[0].explanation)
        restored = DeveloperInterface.restore(interface.snapshot())
        resumed = restored.resume_reasoning_task(report.task_id)
        self.assertEqual(resumed.query_results, report.query_results)

    def test_open_relation_question_does_not_pick_between_conflicting_matches(self) -> None:
        interface = DeveloperInterface()
        yes, _ = interface.assert_cbit(
            CBitInput("DOG", "PRODUCES", "MILK"), source="test:yes"
        )
        no = interface.workspace.reasoner.core.create_proposition(
            yes.proposition.predicate,
            yes.proposition.arguments,
            polarity=Polarity.NEGATIVE,
            scope=yes.proposition.scope,
            quantification=yes.proposition.quantification,
            context=yes.proposition.context,
        )
        interface.add_evidence(no.id, EvidenceStance.SUPPORTS, "test:no", 1.0)

        report = interface.run_reasoning_question("What does a dog produce?")

        self.assertEqual(report.status.value, "UNRESOLVED")
        self.assertFalse(report.query_results[0].resolved)
        self.assertEqual(len(report.query_results[0].matches), 2)

    def test_supported_question_becomes_a_query_without_adding_evidence(self) -> None:
        interface = DeveloperInterface()
        before_evidence = len(interface.workspace.reasoner.core.evidences())

        report = interface.run_reasoning_question("Is a dog an animal?")

        self.assertEqual(report.objective, "Is a dog an animal?")
        self.assertEqual(len(report.goals), 1)
        goal = interface.workspace.reasoner.core.get_proposition(report.goals[0].proposition_id)
        self.assertIsNotNone(goal)
        self.assertEqual(goal.predicate, "IS_A")
        self.assertEqual(report.goals[0].assessment.value, "UNKNOWN")
        self.assertEqual(len(interface.workspace.reasoner.core.evidences()), before_evidence)
        self.assertEqual(len(interface.reasoning_task(report.task_id)["runs"]), 1)

    def test_unsupported_question_is_rejected_without_creating_a_goal(self) -> None:
        interface = DeveloperInterface()
        before = interface.snapshot()

        with self.assertRaisesRegex(ValueError, "yes/no.*What/Where"):
            interface.run_reasoning_question("Does a dog breathe?")

        self.assertEqual(interface.snapshot(), before)

    def test_shell_helpers_run_list_inspect_and_resume_saved_task(self) -> None:
        interface = DeveloperInterface()
        goal = interface.workspace.reasoner.create_triple(
            interface.workspace.reasoner.entity("DEVICE"),
            "IS_A",
            interface.workspace.reasoner.entity("APPLIANCE"),
        )
        output = StringIO()
        with redirect_stdout(output):
            handle_reasoning_task(
                interface,
                f"{goal.id} || Assess whether the device is an appliance.",
            )
        match = re.search(r"Reasoning task: (\S+)", output.getvalue())
        self.assertIsNotNone(match)
        task_id = match.group(1)

        restored = DeveloperInterface.restore(interface.snapshot())
        output = StringIO()
        with redirect_stdout(output):
            handle_task_list(restored)
            handle_task_history(restored, task_id)
            handle_resume_task(restored, task_id)

        transcript = output.getvalue()
        self.assertIn(task_id, transcript)
        self.assertIn("Assess whether the device is an appliance.", transcript)
        self.assertIn("Run 1:", transcript)
        self.assertIn("Resumed reasoning task", transcript)
        self.assertEqual(len(restored.reasoning_task(task_id)["runs"]), 2)


if __name__ == "__main__":
    unittest.main()
