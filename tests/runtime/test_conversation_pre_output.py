"""Conversation-loop integration tests for universal pre-output review."""
import unittest

from eru.dev.interface import DeveloperInterface
from eru.runtime.conversation_loop import ConversationLoop


class ConversationPreOutputIntegrationTests(unittest.TestCase):
    def test_every_handled_message_gets_a_pre_output_review(self):
        loop = ConversationLoop(DeveloperInterface())
        messages = (
            "GREETING: HELLO",
            "THANKS: THANK YOU",
            "GOODBYE: BYE",
            "ASSERTION: not-a-valid-cbit",
            "QUESTION: not-a-valid-question",
            "REQUEST: DO SOMETHING UNSUPPORTED",
            "DISAGREEMENT: I disagree",
        )
        for message in messages:
            with self.subTest(message=message):
                turn = loop.handle(message)
                self.assertIsNotNone(turn.pre_output_deliberation)
                self.assertIn("PRE-OUTPUT DELIBERATION", turn.reasoning)
                self.assertIn("1. CONTENT", turn.reasoning)
                self.assertIn("2. COMMUNICATION", turn.reasoning)
                self.assertIn("3. CONTEXT", turn.reasoning)
                self.assertEqual(
                    turn.pre_output_deliberation.content.upstream_status,
                    turn.status,
                )

    def test_configured_style_changes_presentation_review_only(self):
        direct = ConversationLoop(
            DeveloperInterface(), style_id="dry_analytical"
        ).handle("REQUEST: DO SOMETHING UNSUPPORTED")
        role = ConversationLoop(
            DeveloperInterface(), style_id="fictional_detective"
        ).handle("REQUEST: DO SOMETHING UNSUPPORTED")

        self.assertEqual(direct.english, role.english)
        self.assertEqual(
            direct.pre_output_deliberation.content,
            role.pre_output_deliberation.content,
        )
        self.assertEqual(
            role.pre_output_deliberation.communication.style_id,
            "fictional_detective",
        )


if __name__ == "__main__":
    unittest.main()
