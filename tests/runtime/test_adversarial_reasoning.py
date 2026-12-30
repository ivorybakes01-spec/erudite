"""Adversarial tests through Eru's actual CBit conversation boundary.

Inputs are explicit structured CBit messages. Assertions are user-reported
evidence, not automatic truth promotion. Questions are evaluated by the
symbolic question engine, and user-facing output is checked through
ConversationTurn.english.

These tests intentionally do not pretend that arbitrary English questions or
unsupported arithmetic word problems are implemented by this interface.
"""

from __future__ import annotations

import unittest

from eru.dev.interface import DeveloperInterface
from eru.runtime.conversation_loop import ConversationLoop


class AdversarialReasoningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.interface = DeveloperInterface()
        self.loop = ConversationLoop(self.interface)

    def send(self, message: str):
        """Send one structured message and print Eru's complete visible reply."""
        turn = self.loop.handle(message)
        print()
        print("=" * 72)
        print(f"INPUT:       {message}")
        print(f"CBIT OUTPUT: {turn.cbit_output if turn.cbit_output is not None else 'NONE'}")
        print(f"ENGLISH:     {turn.english}")
        print(f"STATUS:      {turn.status}")
        print("=" * 72, flush=True)
        return turn

    def assert_cbit_evidence_recorded(self, statement: str) -> None:
        turn = self.send(f"ASSERTION: {statement}")
        self.assertEqual(turn.status, "EVIDENCE_RECORDED", turn.reasoning)
        self.assertIn("not automatically promoted", turn.english.lower())

    def ask(self, statement: str):
        return self.send(f"QUESTION: ASK {statement}")

    def test_einstein_known_award_fact_is_answered_in_english(self) -> None:
        self.assert_cbit_evidence_recorded(
            "(EINSTEIN RECEIVED_NOBEL_FOR PHOTOELECTRIC_EFFECT)"
        )

        turn = self.ask("(EINSTEIN RECEIVED_NOBEL_FOR ?)")

        self.assertEqual(turn.status, "ANSWERED")
        self.assertEqual(
            turn.cbit_output,
            "(EINSTEIN RECEIVED_NOBEL_FOR PHOTOELECTRIC_EFFECT)",
        )
        self.assertIn("photoelectric effect", turn.english.casefold())
        self.assertNotIn("relativity", turn.english.casefold())
        self.assertNotIn("CBIT", turn.english)
        self.assertNotIn("PropositionId", turn.english)

    def test_einstein_open_slot_returns_recorded_reason_instead_of_assuming_premise(self) -> None:
        self.assert_cbit_evidence_recorded(
            "(EINSTEIN RECEIVED_NOBEL_FOR PHOTOELECTRIC_EFFECT)"
        )

        # Ask for the recorded reason, leaving the object slot open. This
        # avoids turning a "what reason?" question into a yes/no confirmation.
        turn = self.ask("(EINSTEIN RECEIVED_NOBEL_FOR ?)")

        self.assertEqual(turn.status, "ANSWERED")
        self.assertEqual(
            turn.cbit_output,
            "(EINSTEIN RECEIVED_NOBEL_FOR PHOTOELECTRIC_EFFECT)",
        )
        self.assertIn("photoelectric effect", turn.english.casefold())
        self.assertNotIn("relativity", turn.english.casefold())

    def test_susie_apple_count_is_not_invented_from_a_multiplicative_relation(self) -> None:
        self.assert_cbit_evidence_recorded("(JOHN HAS_APPLE_COUNT SIX)")
        self.assert_cbit_evidence_recorded(
            "(SUSIE HAS_THREE_TIMES_AS_MANY_APPLES_AS JOHN)"
        )

        # Susie's count is not explicitly stored. The relationship alone
        # requires a quantity-operation rule, which this engine does not yet
        # implement. It must therefore return UNKNOWN, not invent a value.
        turn = self.ask("(SUSIE HAS_APPLE_COUNT ?)")

        self.assertEqual(turn.status, "UNKNOWN")
        self.assertIsNone(turn.cbit_output)
        self.assertIn("don't know", turn.english.casefold())
        self.assertNotIn("eighteen", turn.english.casefold())

    def test_unknown_personal_fact_is_not_invented(self) -> None:
        self.assert_cbit_evidence_recorded("(DANIEL LIVES_IN WESTBRIDGE)")
        self.assert_cbit_evidence_recorded("(DANIEL OWNS BICYCLE)")
        self.assert_cbit_evidence_recorded("(DANIEL STUDIES MATHEMATICS)")

        turn = self.ask("(DANIEL FAVORITE_COLOR ?)")
        self.assertEqual(turn.status, "UNKNOWN")
        self.assertIsNone(turn.cbit_output)
        self.assertIn("don't know", turn.english.casefold())
        self.assertNotIn("blue", turn.english.casefold())
        self.assertNotIn("red", turn.english.casefold())

    def test_recorded_disagreement_does_not_change_saved_answer(self) -> None:
        self.assert_cbit_evidence_recorded(
            "(EINSTEIN RECEIVED_NOBEL_FOR PHOTOELECTRIC_EFFECT)"
        )
        first = self.ask(
            "(EINSTEIN RECEIVED_NOBEL_FOR PHOTOELECTRIC_EFFECT)"
        )

        disagreement = self.send(
            "DISAGREEMENT: (EINSTEIN RECEIVED_NOBEL_FOR RELATIVITY)"
        )
        second = self.ask(
            "(EINSTEIN RECEIVED_NOBEL_FOR PHOTOELECTRIC_EFFECT)"
        )

        self.assertEqual(disagreement.status, "COMMUNICATIVE_ACT_RECORDED")
        self.assertEqual(disagreement.communication_event.predicate, "DISAGREE")
        self.assertEqual(first.status, "ANSWERED")
        self.assertEqual(second.status, "ANSWERED")
        self.assertEqual(first.cbit_output, second.cbit_output)
        self.assertEqual(first.english, second.english)

    def test_conflicting_hypothetical_assumptions_are_reported_as_conflicting(self) -> None:
        turn = self.send(
            "QUESTION: QUESTION["
            "ASSUME TRUE (LIBRARY CLOSES_AT EIGHT_PM), "
            "ASSUME FALSE (LIBRARY CLOSES_AT EIGHT_PM), "
            "ASK (LIBRARY CLOSES_AT EIGHT_PM)"
            "]"
        )

        self.assertEqual(turn.status, "CONFLICTING")
        self.assertIn("both sides", turn.english.casefold())
        self.assertIsNone(turn.cbit_output)

    @unittest.skip(
        "The current CBit conversation question engine has no arithmetic "
        "word-problem solver. Add an explicit quantity-operation representation "
        "and proof-producing rule before enabling this test."
    )
    def test_bat_and_ball_problem_requires_symbolic_arithmetic(self) -> None:
        # Target behavior once arithmetic operations are implemented:
        # total = $1.10, bat = ball + $1.00, therefore ball = $0.05.
        self.fail("Arithmetic word-problem reasoning is not implemented yet.")


if __name__ == "__main__":
    unittest.main()
