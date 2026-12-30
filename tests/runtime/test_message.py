"""Tests for explicit conversational message envelopes."""

from __future__ import annotations

import unittest

from eru.runtime.message import (
    ConversationMessage,
    MessageAct,
    format_message,
    parse_message,
)


class ConversationMessageTests(unittest.TestCase):
    def test_compact_question_does_not_need_question_mark(self) -> None:
        message = parse_message("QUESTION: (DOG CAN FLY)")

        self.assertEqual(message.act, MessageAct.QUESTION)
        self.assertEqual(message.content, "(DOG CAN FLY)")
        self.assertEqual(message.speaker, "USER")

    def test_punctuation_does_not_override_explicit_act(self) -> None:
        message = parse_message("ASSERTION: (DOG IS_A ANIMAL)?")

        self.assertEqual(message.act, MessageAct.ASSERTION)
        self.assertEqual(message.content, "(DOG IS_A ANIMAL)?")

    def test_greeting_can_have_non_propositional_content(self) -> None:
        message = parse_message("GREETING: HELLO")

        self.assertEqual(message.act, MessageAct.GREETING)
        self.assertEqual(message.content, "HELLO")

    def test_request_can_contain_a_question_as_its_content(self) -> None:
        message = parse_message("REQUEST: EXPLAIN (DOG CAN FLY)")

        self.assertEqual(message.act, MessageAct.REQUEST)
        self.assertEqual(message.content, "EXPLAIN (DOG CAN FLY)")

    def test_expanded_envelope_preserves_multiline_content_and_speaker(self) -> None:
        message = parse_message(
            "MESSAGE:\n"
            "SPEAKER: Eru\n"
            "ACT: ANSWER\n"
            "CONTENT:\n"
            "Yes.\n"
            "(DOG CAN BREATHE)"
        )

        self.assertEqual(message.speaker, "ERU")
        self.assertEqual(message.act, MessageAct.ANSWER)
        self.assertEqual(message.content, "Yes.\n(DOG CAN BREATHE)")

    def test_expanded_envelope_round_trips(self) -> None:
        original = ConversationMessage(
            act=MessageAct.DISAGREEMENT,
            content="(DOG CAN FLY)",
            speaker="USER",
        )

        restored = parse_message(format_message(original, expanded=True))

        self.assertEqual(restored, original)

    def test_missing_explicit_act_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "explicit act"):
            parse_message("(DOG CAN FLY)?")

    def test_content_free_greeting_is_valid(self) -> None:
        message = parse_message("GREETING:")
        self.assertEqual(message.act, MessageAct.GREETING)
        self.assertEqual(message.content, "")

    def test_required_question_content_is_rejected_when_empty(self) -> None:
        with self.assertRaisesRegex(ValueError, "QUESTION message content"):
            parse_message("QUESTION:")

    def test_unknown_act_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unsupported message act"):
            parse_message("VIBRATE: HELLO")

    def test_expanded_content_before_act_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "ACT must appear before CONTENT"):
            parse_message("MESSAGE:\nCONTENT:\nHello\nACT: GREETING")


if __name__ == "__main__":
    unittest.main()
