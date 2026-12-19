from __future__ import annotations

import unittest
from types import SimpleNamespace

from eru.adapters.reasoning_question import task_from_english_question


class FakeReasoner:
    def __init__(self) -> None:
        self.created: list[tuple[str, str, str, str | None]] = []

    def entity(self, label: str) -> str:
        return label

    def create_triple(
        self,
        subject: str,
        predicate: str,
        obj: str,
        *,
        context: str | None = None,
    ) -> SimpleNamespace:
        self.created.append((subject, predicate, obj, context))
        return SimpleNamespace(id="goal-1")


class FakeInterface:
    def __init__(self) -> None:
        self.workspace = SimpleNamespace(reasoner=FakeReasoner())


class ReasoningQuestionAdapterTests(unittest.TestCase):
    def test_open_lookup_does_not_require_reasoner_mutation(self) -> None:
        interface = FakeInterface()
        task = task_from_english_question(interface, "What is a dog?")

        self.assertEqual(task.query_patterns[0].subject, "DOG")
        self.assertEqual(interface.workspace.reasoner.created, [])

    def test_yes_no_question_uses_only_the_narrow_reasoner_surface(self) -> None:
        interface = FakeInterface()
        task = task_from_english_question(
            interface,
            "Is a dog an animal?",
            context="test-context",
        )

        self.assertEqual(task.goal_proposition_ids, ("goal-1",))
        self.assertEqual(
            interface.workspace.reasoner.created,
            [("DOG", "IS_A", "ANIMAL", "test-context")],
        )


if __name__ == "__main__":
    unittest.main()
