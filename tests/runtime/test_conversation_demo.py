"""End-to-end tests for the tiny conversational demo."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.runtime.conversation_demo import ConversationSession


class ConversationDemoTests(unittest.TestCase):
    def test_statements_and_questions_form_a_small_loop(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with ConversationSession(Path(directory) / "conversation.sqlite") as session:
                self.assertEqual(
                    session.handle("A dog is an animal."),
                    "Okay. A dog is an animal.",
                )
                self.assertEqual(
                    session.handle("Animals can breathe."),
                    "Okay. An animal can breathe.",
                )
                response = session.handle("Can a dog breathe?")
                self.assertEqual(
                    response,
                    "Yes. A dog can breathe because a dog is an animal, and an animal can breathe.",
                )
                self.assertEqual(session.handle("Can a dog fly?"), "I don't know.")

    def test_unhandled_question_is_not_treated_as_a_statement(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with ConversationSession(Path(directory) / "conversation.sqlite") as session:
                self.assertEqual(
                    session.handle("Why does a dog fly?"),
                    "I don't understand the question yet.",
                )


if __name__ == "__main__":
    unittest.main()
