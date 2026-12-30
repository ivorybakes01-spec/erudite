"""Integration tests for inter-act reasoning in the live conversation loop."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.dev.interface import DeveloperInterface
from eru.runtime.communication_ledger import CommunicationLedger
from eru.runtime.conversation_loop import ConversationLoop
from eru.runtime.message import ConversationMessage, MessageAct


class InterActConversationIntegrationTests(unittest.TestCase):
    def test_each_turn_exposes_inter_act_analysis(self):
        loop = ConversationLoop(DeveloperInterface())
        turn = loop.handle("GREETING: HELLO")

        self.assertIsNotNone(turn.inter_act_analysis)
        self.assertEqual(turn.inter_act_analysis.event_count, 2)
        self.assertIn("INTER-ACT COMMUNICATION ANALYSIS", turn.reasoning)
        self.assertIn(
            "GENERATED_NOT_HANDED_OFF",
            tuple(item.code for item in turn.inter_act_analysis.findings),
        )

    def test_cbit_question_updates_live_analysis(self):
        loop = ConversationLoop(DeveloperInterface())
        event, envelope = loop.ask_user_cbit("(PROJECT HAS_VERSION V1)")

        self.assertIn(event.event_id, loop.last_inter_act_analysis.open_question_ids)
        self.assertEqual(
            envelope,
            "(ERU ASK USER FOURTH=QUESTION:(PROJECT HAS_VERSION V1))",
        )

    def test_explicit_answer_closes_question_in_turn_analysis(self):
        loop = ConversationLoop(DeveloperInterface())
        question, _ = loop.ask_user_cbit("(PROJECT HAS_VERSION V1)")
        turn = loop.handle(
            ConversationMessage(MessageAct.ANSWER, "(PROJECT HAS_VERSION V1)", "USER"),
            reply_to_event_id=question.event_id,
        )

        self.assertIsNotNone(turn.inter_act_analysis)
        self.assertNotIn(question.event_id, turn.inter_act_analysis.open_question_ids)
        self.assertTrue(any(
            edge.relation == "ANSWERS" and edge.target_event_id == question.event_id
            for edge in turn.inter_act_analysis.edges
        ))

    def test_transport_updates_analysis_without_conflating_generation_and_delivery(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = CommunicationLedger(Path(directory) / "communication.sqlite3")
            loop = ConversationLoop(
                DeveloperInterface(),
                communication_ledger=ledger,
                communication_session_id="session-a",
            )
            turn = loop.handle("GREETING: HELLO")
            generated_id = turn.outgoing_generation_event.event_id

            loop.record_transport_status(
                generated_id, "TRANSPORT_HANDOFF", transport="LOCAL_UI"
            )
            self.assertIn(
                "DELIVERY_UNCONFIRMED",
                tuple(item.code for item in loop.last_inter_act_analysis.findings),
            )
            loop.record_transport_status(
                generated_id, "DELIVERY_CONFIRMED", transport="LOCAL_UI"
            )
            self.assertIn(
                "RECEIPT_UNCONFIRMED",
                tuple(item.code for item in loop.last_inter_act_analysis.findings),
            )
            loop.record_transport_status(
                generated_id, "RECEIPT_CONFIRMED", transport="LOCAL_UI"
            )
            codes = tuple(item.code for item in loop.last_inter_act_analysis.findings)
            self.assertNotIn("GENERATED_NOT_HANDED_OFF", codes)
            self.assertNotIn("DELIVERY_UNCONFIRMED", codes)
            self.assertNotIn("RECEIPT_UNCONFIRMED", codes)
            self.assertTrue(ledger.verify())
            ledger.close()

    def test_resumed_ledger_rebuilds_inter_act_state(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "communication.sqlite3"
            ledger = CommunicationLedger(path)
            first = ConversationLoop(
                DeveloperInterface(),
                communication_ledger=ledger,
                communication_session_id="session-a",
            )
            question, _ = first.ask_user_cbit("(PROJECT HAS_VERSION V1)")
            ledger.close()

            reopened = CommunicationLedger(path)
            resumed = ConversationLoop(
                DeveloperInterface(),
                communication_ledger=reopened,
                communication_session_id="session-a",
            )
            self.assertIn(
                question.event_id,
                resumed.last_inter_act_analysis.open_question_ids,
            )
            self.assertTrue(reopened.verify())
            reopened.close()


if __name__ == "__main__":
    unittest.main()
