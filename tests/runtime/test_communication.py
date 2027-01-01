"""Tests for predicate-specific communication events."""
import unittest
from eru.runtime.communication import ACTION_SPECS, CommunicationEvent, ContentRequirement, EvidenceOrigin
from eru.runtime.cbit_conversation import parse_cbit_tuple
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

    def test_two_component_action_phrase_is_preserved_as_content(self):
        event = CommunicationEvent.from_message(
            ConversationMessage(MessageAct.REQUEST, "(OPEN DOOR)", "JOHN")
        )
        self.assertEqual(event.fourth_value, "CBIT_OPEN_DOOR")

    def test_open_slot_query_is_preserved_without_strict_cbit_parse(self):
        event = CommunicationEvent.from_message(
            ConversationMessage(
                MessageAct.QUESTION, "(EINSTEIN RECEIVED_NOBEL_FOR ?)", "JOHN"
            )
        )
        self.assertEqual(
            event.fourth_value,
            "CBIT_EINSTEIN_RECEIVED_NOBEL_FOR_QUESTION_MARK",
        )

    def test_short_parenthesized_topic_is_preserved_as_content(self):
        event = CommunicationEvent.from_message(
            ConversationMessage(MessageAct.QUESTION, "(OBSERVATORY PROJECT)", "JOHN")
        )
        self.assertEqual(event.fourth_value, "CBIT_OBSERVATORY_PROJECT")

    def test_observation_origin_is_separate_from_content(self):
        event = CommunicationEvent.from_message(
            ConversationMessage(MessageAct.GREETING, ""), origin=EvidenceOrigin.OBSERVED)
        self.assertEqual(event.origin, EvidenceOrigin.OBSERVED)

    def test_observed_action_occurrence_is_established_but_content_is_not(self):
        event = CommunicationEvent.from_message(
            ConversationMessage(MessageAct.ASSERTION, "(DOG CAN BARK)", "USER"),
            origin=EvidenceOrigin.OBSERVED,
        )
        self.assertTrue(event.occurrence_established)
        explanation = event.explain()
        self.assertIn("OCCURRENCE: ESTABLISHED", explanation)
        self.assertIn("action itself occurred", explanation)
        self.assertIn("does not establish the truth", explanation)

    def test_generated_action_is_established_as_generated_not_delivered(self):
        event = CommunicationEvent.generated_response(
            ConversationMessage(MessageAct.GREETING, "Hello.", "ERU"),
            recipient="USER",
            event_id="ERU_GENERATION_1",
        )
        self.assertTrue(event.occurrence_established)
        self.assertEqual(event.to_cbit(), "(ERU GENERATE_RESPONSE USER FOURTH=INTENDED_ACT:GREET)")
        self.assertIn("ESTABLISHED AS GENERATED", event.explain())
        self.assertIn("delivery or receipt is not established", event.explain())

    def test_reported_action_occurrence_is_not_treated_as_observed(self):
        event = CommunicationEvent.from_message(
            ConversationMessage(MessageAct.GREETING, "", "JOHN"),
            origin=EvidenceOrigin.REPORTED,
        )
        self.assertFalse(event.occurrence_established)
        self.assertIn("may be mistaken or false", event.explain())

    def test_every_message_act_has_a_schema(self):
        self.assertEqual(set(ACTION_SPECS), set(MessageAct))
        self.assertTrue(all(spec.predicate for spec in ACTION_SPECS.values()))

    def test_message_envelope_rejects_empty_required_content(self):
        # ConversationMessage validates required content before the event
        # factory receives it; this is the correct layer for this failure.
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            ConversationMessage(MessageAct.QUESTION, "")


    def test_nested_cbit_content_is_preserved_as_a_structured_fourth_component(self):
        message = ConversationMessage(
            MessageAct.QUESTION, "ASK (DOG CAN BARK)", "JOHN"
        )
        event = CommunicationEvent.from_message(message, recipient="ERU")
        self.assertEqual(
            event.to_cbit(),
            "(JOHN ASK ERU FOURTH=QUESTION:(DOG CAN BARK))",
        )
        parsed = parse_cbit_tuple(event.to_cbit())
        self.assertEqual(parsed.extra_role, "QUESTION")
        self.assertEqual(parsed.extra_proposition, ("DOG", "CAN", "BARK"))

    def test_assertion_nested_cbit_is_not_flattened_into_a_token(self):
        event = CommunicationEvent.from_message(
            ConversationMessage(MessageAct.ASSERTION, "(DOG CAN BARK)", "JOHN"),
            recipient="ERU",
        )
        self.assertEqual(event.fourth_value, "(DOG CAN BARK)")
        self.assertEqual(
            event.to_cbit(),
            "(JOHN ASSERT ERU FOURTH=CONTENT:(DOG CAN BARK))",
        )

    def test_non_cbit_content_remains_an_explicit_token_reference(self):
        event = CommunicationEvent.from_message(
            ConversationMessage(MessageAct.GREETING, "GOOD MORNING", "JOHN"),
            recipient="ERU",
        )
        self.assertEqual(event.content, "GOOD MORNING")
        self.assertIsNone(event.fourth_role)

    def test_greeting_content_is_optional(self):
        self.assertIs(ACTION_SPECS[MessageAct.GREETING].content, ContentRequirement.OPTIONAL)

    def test_fourth_role_and_value_must_be_paired(self):
        with self.assertRaisesRegex(ValueError, "both be present"):
            CommunicationEvent("GREET", "JOHN", "MARIA", fourth_role="TOPIC")

if __name__ == "__main__":
    unittest.main()
