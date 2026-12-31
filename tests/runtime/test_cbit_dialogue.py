"""Tests for the strict CBit-only dialogue boundary."""
from __future__ import annotations

import tempfile
import unittest

from eru.dev.interface import DeveloperInterface
from eru.runtime.cbit_dialogue import (
    CBitDialogueProtocol, parse_cbit_dialogue_frame,
)
from eru.runtime.communication_ledger import CommunicationLedger


class CBitDialogueParserTests(unittest.TestCase):
    def test_parses_nested_assertion_and_question(self) -> None:
        assertion = parse_cbit_dialogue_frame(
            "(USER ASSERT ERU FOURTH=CONTENT:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))"
        )
        question = parse_cbit_dialogue_frame(
            "(USER ASK ERU FOURTH=QUESTION:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))"
        )
        self.assertEqual(assertion.content_cbit, ("DOG", "CAN_BARK", "NOTAPPLICABLEPARTCBIT"))
        self.assertEqual(question.act, "ASK")

    def test_parses_explicit_answer_reference(self) -> None:
        frame = parse_cbit_dialogue_frame(
            "(USER ANSWER ERU FOURTH=ANSWERS:COMMUNICATION_1)"
        )
        self.assertEqual(frame.related_event_id, "COMMUNICATION_1")

    def test_rejects_free_form_english(self) -> None:
        with self.assertRaises(ValueError):
            parse_cbit_dialogue_frame("Can dogs bark?")

    def test_rejects_invalid_endpoints_and_wrong_roles(self) -> None:
        values = (
            "(ALICE ASK ERU)",
            "(USER ASK USER)",
            "(ERU ASK USER)",
            "(USER ASSERT ERU)",
            "(USER ASSERT ERU FOURTH=QUESTION:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))",
            "(USER ANSWER ERU)",
        )
        for value in values:
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_cbit_dialogue_frame(value)


class CBitDialogueProtocolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.protocol = CBitDialogueProtocol(DeveloperInterface())

    def test_assertion_records_evidence_and_returns_only_cbit(self) -> None:
        turn = self.protocol.handle(
            "(USER ASSERT ERU FOURTH=CONTENT:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))"
        )
        self.assertEqual(turn.status, "EVIDENCE_RECORDED")
        self.assertEqual(turn.response_cbit, "(DOG CAN_BARK NOTAPPLICABLEPARTCBIT)")
        self.assertEqual(
            turn.response_envelope,
            "(ERU GENERATE_RESPONSE USER FOURTH=RESPONDS_TO:COMMUNICATION_1)",
        )
        self.assertEqual(turn.outgoing_event.predicate, "GENERATE_RESPONSE")

    def test_supported_question_returns_supported_cbit(self) -> None:
        self.protocol.handle(
            "(USER ASSERT ERU FOURTH=CONTENT:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))"
        )
        turn = self.protocol.handle(
            "(USER ASK ERU FOURTH=QUESTION:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))"
        )
        self.assertEqual(turn.status, "ANSWERED")
        self.assertEqual(turn.response_cbit, "(DOG CAN_BARK NOTAPPLICABLEPARTCBIT)")
        self.assertEqual(
            turn.response_envelope,
            "(ERU GENERATE_RESPONSE USER FOURTH=RESPONDS_TO:COMMUNICATION_2)",
        )

    def test_explicit_topic_change_uses_nested_cbit(self) -> None:
        turn = self.protocol.handle(
            "(USER CHANGE_TOPIC ERU FOURTH=NEW_TOPIC:(PROJECT IS ERUDITE))"
        )
        self.assertEqual(turn.state.active_topic.declared_content, "(PROJECT IS ERUDITE)")

    def test_user_can_answer_an_explicit_eru_cbit_question(self) -> None:
        question_event, envelope = self.protocol.ask_user(
            "(PROJECT HAS_VERSION V1)"
        )
        self.assertEqual(
            envelope,
            "(ERU ASK USER FOURTH=QUESTION:(PROJECT HAS_VERSION V1))",
        )
        self.assertEqual(len(self.protocol.state.snapshot().unanswered_questions), 1)

        answer = self.protocol.handle(
            f"(USER ANSWER ERU FOURTH=ANSWERS:{question_event.event_id})"
        )
        self.assertEqual(answer.status, "ANSWER_REFERENCE_RECORDED")
        self.assertEqual(self.protocol.state.snapshot().unanswered_questions, ())
        self.assertEqual(
            self.protocol.state.snapshot().questions[0].answer_event_id,
            answer.incoming_event.event_id,
        )

    def test_reference_lifecycle_requires_explicit_selection(self) -> None:
        self.protocol.handle("(USER GREET ERU)")
        registered = self.protocol.handle(
            "(USER REGISTER_REFERENCE ERU FOURTH=REFERENCE:(R1 REFERS_TO OBJECT))"
        )
        self.assertEqual(registered.status, "REFERENCE_REGISTERED")
        self.assertEqual(registered.state.references[0].status.value, "UNRESOLVED")

        self.protocol.handle(
            "(USER ADD_REFERENCE_CANDIDATE ERU FOURTH=CANDIDATE:(R1 CANDIDATE COMMUNICATION_1))"
        )
        self.assertEqual(
            self.protocol.state.snapshot().references[0].status.value, "UNRESOLVED"
        )
        self.protocol.handle("(USER THANK ERU)")
        ambiguous = self.protocol.handle(
            "(USER ADD_REFERENCE_CANDIDATE ERU FOURTH=CANDIDATE:(R1 CANDIDATE COMMUNICATION_4))"
        )
        reference = ambiguous.state.references[0]
        self.assertEqual(reference.status.value, "AMBIGUOUS")
        self.assertIsNone(reference.resolved_event_id)
        self.assertTrue(any(
            event.predicate == "ASK" and event.related_event_id == "COMMUNICATION_5"
            for event in self.protocol._events.values()
        ))

        resolved = self.protocol.handle(
            "(USER SELECT_REFERENCE ERU FOURTH=SELECTION:(R1 SELECTS COMMUNICATION_4))"
        )
        reference = resolved.state.references[0]
        self.assertEqual(reference.status.value, "RESOLVED")
        self.assertEqual(reference.resolved_event_id, "COMMUNICATION_4")
        self.assertEqual(reference.selected_by_event_id, "COMMUNICATION_6")

    def test_reference_operations_reject_invalid_order_and_candidates(self) -> None:
        self.protocol.handle("(USER GREET ERU)")
        with self.assertRaisesRegex(ValueError, "candidate added before"):
            self.protocol.handle(
                "(USER ADD_REFERENCE_CANDIDATE ERU FOURTH=CANDIDATE:(R1 CANDIDATE COMMUNICATION_1))"
            )
        self.assertEqual(
            self.protocol.state.snapshot().applied_event_ids,
            ("COMMUNICATION_1", "ERU_GENERATION_1"),
        )

        self.protocol.handle("(USER GREET ERU)")
        self.protocol.handle(
            "(USER REGISTER_REFERENCE ERU FOURTH=REFERENCE:(R1 REFERS_TO OBJECT))"
        )
        with self.assertRaisesRegex(ValueError, "prior known event"):
            self.protocol.handle(
                "(USER ADD_REFERENCE_CANDIDATE ERU FOURTH=CANDIDATE:(R1 CANDIDATE COMMUNICATION_999))"
            )
        self.assertEqual(len(self.protocol.state.snapshot().references), 1)

    def test_reference_resolution_replays_from_ledger(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            ledger = CommunicationLedger(f"{directory}/references.sqlite")
            first = CBitDialogueProtocol(
                DeveloperInterface(), ledger=ledger, session_id="reference-session"
            )
            first.handle("(USER GREET ERU)")
            first.handle(
                "(USER REGISTER_REFERENCE ERU FOURTH=REFERENCE:(R1 REFERS_TO OBJECT))"
            )
            first.handle(
                "(USER ADD_REFERENCE_CANDIDATE ERU FOURTH=CANDIDATE:(R1 CANDIDATE COMMUNICATION_1))"
            )
            first.handle(
                "(USER SELECT_REFERENCE ERU FOURTH=SELECTION:(R1 SELECTS COMMUNICATION_1))"
            )
            resumed = CBitDialogueProtocol(
                DeveloperInterface(), ledger=ledger, session_id="reference-session"
            )
            reference = resumed.state.snapshot().references[0]
            self.assertEqual(reference.status.value, "RESOLVED")
            self.assertEqual(reference.resolved_event_id, "COMMUNICATION_1")
            self.assertIsNotNone(reference.selected_by_event_id)
            self.assertTrue(ledger.verify())
            ledger.close()

    def test_reference_selection_cannot_change_after_resolution(self) -> None:
        self.protocol.handle("(USER GREET ERU)")
        self.protocol.handle(
            "(USER REGISTER_REFERENCE ERU FOURTH=REFERENCE:(R1 REFERS_TO OBJECT))"
        )
        self.protocol.handle(
            "(USER ADD_REFERENCE_CANDIDATE ERU FOURTH=CANDIDATE:(R1 CANDIDATE COMMUNICATION_1))"
        )
        self.protocol.handle(
            "(USER SELECT_REFERENCE ERU FOURTH=SELECTION:(R1 SELECTS COMMUNICATION_1))"
        )
        with self.assertRaisesRegex(ValueError, "already resolved"):
            self.protocol.handle(
                "(USER SELECT_REFERENCE ERU FOURTH=SELECTION:(R1 SELECTS COMMUNICATION_1))"
            )

    def test_unknown_question_does_not_fabricate_a_proposition(self) -> None:
        turn = self.protocol.handle(
            "(USER ASK ERU FOURTH=QUESTION:(DOG CAN_FLY NOTAPPLICABLEPARTCBIT))"
        )
        self.assertEqual(turn.status, "UNKNOWN")
        self.assertEqual(turn.status_cbit, "(ERU DIALOGUE_STATUS UNKNOWN)")
        self.assertIsNone(turn.response_cbit)

    def test_answer_reference_is_validated_before_event_is_recorded(self) -> None:
        with self.assertRaisesRegex(ValueError, "prior ERU ASK"):
            self.protocol.handle(
                "(USER ANSWER ERU FOURTH=ANSWERS:COMMUNICATION_999)"
            )
        self.assertEqual(self.protocol.state.snapshot().applied_event_ids, ())

    def test_non_cbit_reference_identity_is_rejected(self) -> None:
        from eru.runtime.conversation_state import ConversationStateModel
        state = ConversationStateModel()
        with self.assertRaises(ValueError):
            state.register_reference("R1", "that")

    def test_eruness_cannot_be_forged_on_ingress(self) -> None:
        with self.assertRaisesRegex(ValueError, "USER-originated"):
            self.protocol.handle(
                "(ERU ASSERT USER FOURTH=CONTENT:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))"
            )

    def test_ledger_resume_continues_communication_numbering(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            ledger = CommunicationLedger(f"{directory}/communication.sqlite")
            first = CBitDialogueProtocol(
                DeveloperInterface(), ledger=ledger, session_id="cbit-session"
            )
            first.handle("(USER GREET ERU)")
            resumed = CBitDialogueProtocol(
                DeveloperInterface(), ledger=ledger, session_id="cbit-session"
            )
            turn = resumed.handle("(USER THANK ERU)")
            self.assertEqual(turn.incoming_event.event_id, "COMMUNICATION_2")
            self.assertEqual(turn.outgoing_event.event_id, "ERU_GENERATION_2")
            self.assertTrue(ledger.verify())
            ledger.close()


if __name__ == "__main__":
    unittest.main()
