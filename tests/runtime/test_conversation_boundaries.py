"""Boundary matrix for the current conversational loop."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.runtime.conversation_demo import ConversationSession


class ConversationBoundaryTests(unittest.TestCase):
    def test_positive_negative_and_unknown_queries(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with ConversationSession(Path(directory) / "knowledge.sqlite") as session:
                session.handle("A dog is a mammal.")
                session.handle("A mammal can breathe.")
                session.handle("A dog cannot fly.")

                self.assertIn("Yes.", session.handle("Can a dog breathe?"))
                self.assertEqual(
                    session.handle("Can a dog fly?"),
                    "No. A dog cannot fly.",
                )
                self.assertEqual(
                    session.handle("Can a dog teleport?"),
                    "I don't know.",
                )

    def test_supported_negative_surface_form_is_stored(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with ConversationSession(Path(directory) / "knowledge.sqlite") as session:
                self.assertEqual(
                    session.handle("A dog won't bark."),
                    "Okay. A dog will not bark.",
                )

    def test_unsupported_language_stays_separate_from_unknown_knowledge(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with ConversationSession(Path(directory) / "knowledge.sqlite") as session:
                self.assertEqual(
                    session.handle("I saw her duck."),
                    "I don't understand the question yet.",
                )
                self.assertEqual(
                    session.handle("Because the dog."),
                    "I don't understand the question yet.",
                )
                self.assertEqual(
                    session.handle("John said that the dog cannot fly."),
                    "I don't understand the question yet.",
                )

    def test_question_forms_outside_current_bridge_are_not_guessed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with ConversationSession(Path(directory) / "knowledge.sqlite") as session:
                self.assertEqual(
                    session.handle("Will a dog bark?"),
                    "I don't understand the question yet.",
                )
                self.assertEqual(
                    session.handle("Does a dog eat cats?"),
                    "I don't understand the question yet.",
                )


if __name__ == "__main__":
    unittest.main()
