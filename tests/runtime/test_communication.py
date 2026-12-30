"""Tests for predicate-specific communication events."""
import unittest
from eru.runtime.communication import ACTION_SPECS, CommunicationEvent, ContentRequirement, EvidenceOrigin
from eru.runtime.message import ConversationMessage, MessageAct

class CommunicationEventTests(unittest.TestCase):
    def test_greeting_is_action_without_content_or_fourth(self):
        event = CommunicationEvent.from_message(ConversationMessage(MessageAct.GREETING, ""))
        self.assertEqual(event.to_cbit(), "(USER GREET ERU)")
        self.assertIsNone(event.content)
        self.assertIsNone(event.fourth_role)

    def test_fourth_roles_are_predicate_specific(self):
        cases = {
            MessageAct.ASSERTION: "CONTENT",
            MessageAct.QUESTION: "QUESTION",
            MessageAct.REQUEST: "REQUESTED_ACTION",
            MessageAct.DISAGREEMENT: "POSITION",
            MessageAct.CLARIFICATION: "CLARIFIES",
            MessageAct.REPORT: "REPORTED_CONTENT",
            MessageAct.PROMISE: "PROMISED_ACTION",
            MessageAct.COMMAND: "COMMANDED_ACTION",
            MessageAct.CORRECT: "CORRECTION",
        }
        for act, role in cases.items():
            with self.subTest(act=act):
                event = CommunicationEvent.from_message(
                    ConversationMessage(act, "(DOG CAN BARK)", "JOHN"), recipient="MARIA")
                self.assertEqual(event.fourth_role, role)
                self.assertIn(f"FOURTH={role}:", event.to_cbit())

    def test_answer_links_to_question_when_reference_is_supplied(self):
        event = CommunicationEvent.from_message(
            ConversationMessage(MessageAct.ANSWER, "(DOG CAN BARK)", "MARIA"),
            recipient="JOHN", related_event_id="EVENT_17")
        self.assertEqual(event.to_cbit(), "(MARIA ANSWER JOHN FOURTH=ANSWERS:EVENT_17)")

    def test_answer_does_not_invent_question_reference(self):
        event = CommunicationEvent.from_message(
            ConversationMessage(MessageAct.ANSWER, "(DOG CAN BARK)", "MARIA"))
        self.assertIsNone(event.fourth_role)

    def test_request_does_not_mean_requested_action_happened(self):
        event = CommunicationEvent.from_message(
            ConversationMessage(MessageAct.REQUEST, "(OPEN DOOR)", "JOHN"))
        self.assertEqual(event.fourth_role, "REQUESTED_ACTION")
        self.assertIn("does not establish", event.explain())

    def test_observation_origin_is_separate_from_content(self):
        event = CommunicationEvent.from_message(
            ConversationMessage(MessageAct.GREETING, ""), origin=EvidenceOrigin.OBSERVED)
        self.assertEqual(event.origin, EvidenceOrigin.OBSERVED)

    def test_every_message_act_has_a_schema(self):
        self.assertEqual(set(ACTION_SPECS), set(MessageAct))
        self.assertTrue(all(spec.predicate for spec in ACTION_SPECS.values()))

    def test_message_envelope_rejects_empty_required_content(self):
        # ConversationMessage validates required content before the event
        # factory receives it; this is the correct layer for this failure.
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            ConversationMessage(MessageAct.QUESTION, "")

    def test_greeting_content_is_optional(self):
        self.assertIs(ACTION_SPECS[MessageAct.GREETING].content, ContentRequirement.OPTIONAL)

    def test_fourth_role_and_value_must_be_paired(self):
        with self.assertRaisesRegex(ValueError, "both be present"):
            CommunicationEvent("GREET", "JOHN", "MARIA", fourth_role="TOPIC")

if __name__ == "__main__":
    unittest.main()
