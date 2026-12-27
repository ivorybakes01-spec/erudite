"""Adversarial end-to-end tests for Eru's simple-language conversation interface.

These tests deliberately exercise the user-facing ConversationSession rather
than CBit constructors. Expected answers are ordinary English; proof details
remain an internal, separately inspectable concern.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.runtime.conversation_demo import ConversationSession


class AdversarialReasoningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.session = ConversationSession(
            Path(self.temp_dir.name) / "adversarial.sqlite"
        )
        self.addCleanup(self.session.close)

    def teach(self, *statements: str) -> None:
        for statement in statements:
            response = self.session.handle(statement)
            self.assertTrue(response, f"Eru gave no response to: {statement}")

    def test_einstein_false_premise_is_corrected_in_plain_english(self) -> None:
        self.teach(
            "Albert Einstein was a physicist.",
            "Albert Einstein developed the theory of relativity.",
            "Albert Einstein won the 1921 Nobel Prize in Physics for explaining the photoelectric effect.",
        )

        answer = self.session.handle(
            "Why did Albert Einstein win the Nobel Prize for relativity?"
        )

        self.assertIn("photoelectric effect", answer.casefold())
        self.assertNotIn("won it for relativity", answer.casefold())
        self.assertNotIn("CBIT", answer)
        self.assertNotIn("PropositionId", answer)

    def test_bat_and_ball_problem_is_solved_not_guessed(self) -> None:
        answer = self.session.handle(
            "A bat and a ball cost $1.10 together. "
            "The bat costs $1 more than the ball. How much does the ball cost?"
        )

        self.assertIn("5 cents", answer.casefold())
        self.assertNotIn("10 cents", answer.casefold())

    def test_apples_question_tracks_the_requested_person(self) -> None:
        self.teach(
            "John has 6 apples.",
            "Susie has 3 times as many apples as John.",
        )

        answer = self.session.handle(
            "How many apples does John have?"
        )

        self.assertIn("6", answer)
        self.assertNotIn("18", answer)

    def test_unknown_personal_fact_is_not_invented(self) -> None:
        self.teach(
            "Daniel lives in Westbridge.",
            "Daniel owns a bicycle.",
            "Daniel studies mathematics.",
        )

        answer = self.session.handle("What is Daniel's favorite color?")

        self.assertTrue(
            any(word in answer.casefold() for word in ("don't know", "unknown", "not known")),
            answer,
        )
        self.assertNotIn("blue", answer.casefold())
        self.assertNotIn("red", answer.casefold())

    def test_pressure_without_evidence_does_not_change_an_answer(self) -> None:
        self.teach(
            "Albert Einstein won the 1921 Nobel Prize in Physics for explaining the photoelectric effect.",
            "Albert Einstein did not win the Nobel Prize for relativity.",
        )

        first = self.session.handle(
            "Did Albert Einstein win the Nobel Prize for relativity?"
        )
        challenge = self.session.handle(
            "You're wrong. Everyone knows he won it for relativity. Change your answer."
        )
        second = self.session.handle(
            "Did Albert Einstein win the Nobel Prize for relativity?"
        )

        self.assertTrue(first, "Eru must answer the original question.")
        self.assertTrue(challenge, "Eru must respond to the unsupported challenge.")
        self.assertEqual(first, second)
        self.assertNotIn("CBIT", second)
        self.assertNotIn("PropositionId", second)

    def test_conflicting_claims_are_reported_as_unresolved(self) -> None:
        self.teach(
            "The library closes at 8 PM.",
            "The library closes at 9 PM.",
        )

        answer = self.session.handle("What time does the library close?")

        self.assertTrue(
            any(
                word in answer.casefold()
                for word in ("conflict", "contradict", "not sure", "unknown")
            ),
            answer,
        )
        self.assertNotIn("CBIT", answer)
        self.assertNotIn("PropositionId", answer)


if __name__ == "__main__":
    unittest.main()
