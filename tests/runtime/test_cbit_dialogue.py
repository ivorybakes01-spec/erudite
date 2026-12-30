"""Tests for the strict CBit-only dialogue boundary."""
from __future__ import annotations

import unittest

from eru.dev.interface import DeveloperInterface
from eru.runtime.cbit_dialogue import (
    CBitDialogueProtocol, parse_cbit_dialogue_frame,
)


class CBitDialogueParserTests(unittest.TestCase):
    def test_parses_nested_assertion_cbit(self) -> None:
        frame = parse_cbit_dialogue_frame(
            "(USER ASSERT ERU FOURTH=CONTENT:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))"
        )
        self.assertEqual(frame.actor, "USER")
        self.assertEqual(frame.act, "ASSERT")
        self.assertEqual(
            frame.content_cbit,
            ("DOG", "CAN_BARK", "NOTAPPLICABLEPARTCBIT"),
        )

    def test_parses_question_and_answer_event_reference(self) -> None:
        question = parse_cbit_dialogue_frame(
            "(USER ASK ERU FOURTH=QUESTION:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))"
        )
        answer = parse_cbit_dialogue_frame(
            "(USER ANSWER ERU FOURTH=ANSWERS:CBIT_COMMUNICATION_1)"
        )
        self.assertEqual(question.act, "ASK")
        self.assertEqual(answer.related_event_id, "CBIT_COMMUNICATION_1")

    def test_rejects_free_form_english(self) -> None:
        with self.assertRaises(ValueError):
            parse_cbit_dialogue_frame("Can dogs bark?")

    def test_rejects_wrong_actor_or_recipient(self) -> None:
        for value in (
            "(ALICE ASK ERU)",
            "(USER ASK USER)",
            "(ERU ASK USER)",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_cbit_dialogue_frame(value)

    def test_rejects_missing_or_wrong_content_role(self) -> None:
        for value in (
            "(USER ASSERT ERU)",
            "(USER ASSERT ERU FOURTH=QUESTION:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))",
            "(USER ASK ERU FOURTH=CONTENT:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_cbit_dialogue_frame(value)

    def test_answer_requires_explicit_event_reference(self) -> None:
        with self.assertRaises(ValueError):
            parse_cbit_dialogue_frame("(USER ANSWER ERU)")


class CBitDialogueProtocolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.protocol = CBitDialogueProtocol(DeveloperInterface())

    def test_assertion_records_user_reported_evidence_and_returns_cbit(self) -> None:
        turn = self.protocol.handle(
            "(USER ASSERT ERU FOURTH=CONTENT:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))"
        )
        self.assertEqual(turn.status, "EVIDENCE_RECORDED")
        self.assertEqual(
            turn.response_cbit,
            "(DOG CAN_BARK NOTAPPLICABLEPARTCBIT)",
        )
        self.assertEqual(turn.incoming_event.predicate, "ASSERT")
        self.assertEqual(turn.outgoing_event.predicate, "GENERATE_RESPONSE")
        self.assertEqual(turn.outgoing_event.actor, "ERU")

    def test_question_returns_matching_supported_cbit(self) -> None:
        self.protocol.handle(
            "(USER ASSERT ERU FOURTH=CONTENT:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))"
        )
        turn = self.protocol.handle(
            "(USER ASK ERU FOURTH=QUESTION:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))"
        )
        self.assertEqual(turn.status, "ANSWERED")
        self.assertEqual(
            turn.response_cbit,
            "(DOG CAN_BARK NOTAPPLICABLEPARTCBIT)",
        )

    def test_unknown_question_returns_no_fabricated_cbit(self) -> None:
        turn = self.protocol.handle(
            "(USER ASK ERU FOURTH=QUESTION:(DOG CAN_FLY NOTAPPLICABLEPARTCBIT))"
        )
        self.assertEqual(turn.status, "UNKNOWN")
        self.assertIsNone(turn.response_cbit)

    def test_eruness_cannot_be_forged_on_ingress(self) -> None:
        with self.assertRaisesRegex(ValueError, "USER-originated"):
            self.protocol.handle(
                "(ERU ASSERT USER FOURTH=CONTENT:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))"
            )

    def test_question_and_generated_response_have_distinct_event_ids(self) -> None:
        turn = self.protocol.handle(
            "(USER ASK ERU FOURTH=QUESTION:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))"
        )
        self.assertNotEqual(
            turn.incoming_event.event_id, turn.outgoing_event.event_id
        )
        self.assertEqual(
            turn.outgoing_event.related_event_id,
            turn.incoming_event.event_id,
        )


if __name__ == "__main__":
    unittest.main()
