"""Adversarial tests for conservative inter-act communication reasoning."""
from __future__ import annotations

import unittest

from eru.runtime.communication import CommunicationEvent, EvidenceOrigin
from eru.runtime.conversation_state import ConversationStateModel
from eru.runtime.inter_act_reasoning import InterActReasoner


def event(event_id: str, predicate: str, *, actor: str = "USER",
          recipient: str = "ERU", related: str | None = None,
          content: str | None = None) -> CommunicationEvent:
    return CommunicationEvent(
        predicate, actor, recipient, content=content, event_id=event_id,
        related_event_id=related, origin=EvidenceOrigin.OBSERVED,
    )


class InterActReasonerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.reasoner = InterActReasoner()
        self.state = ConversationStateModel()

    def analyze(self, *events: CommunicationEvent):
        for item in events:
            self.state.apply(item)
        return self.reasoner.analyze(tuple(events), self.state.snapshot())

    def test_explicit_answer_link_becomes_answer_edge(self):
        report = self.analyze(
            event("ASK_1", "ASK", content="(DOG CAN_BARK NOTAPPLICABLEPARTCBIT)"),
            event("ANSWER_1", "ANSWER", actor="ERU", recipient="USER", related="ASK_1"),
        )
        self.assertEqual(report.edges[0].relation, "ANSWERS")
        self.assertEqual(report.edges[0].target_event_id, "ASK_1")
        self.assertNotIn("OPEN_QUESTION", tuple(x.code for x in report.findings))

    def test_unanswered_question_remains_visible(self):
        report = self.analyze(event("ASK_1", "ASK"))
        self.assertEqual(report.open_question_ids, ("ASK_1",))

    def test_unlinked_answer_does_not_close_question(self):
        report = self.analyze(
            event("ASK_1", "ASK"),
            event("ANSWER_1", "ANSWER", actor="ERU"),
        )
        self.assertEqual(report.open_question_ids, ("ASK_1",))
        self.assertEqual(report.edges, ())

    def test_answer_to_non_question_is_flagged_not_reinterpreted(self):
        report = self.analyze(
            event("GREET_1", "GREET"),
            event("ANSWER_1", "ANSWER", related="GREET_1"),
        )
        self.assertIn("INVALID_ANSWER_TARGET", tuple(x.code for x in report.findings))

    def test_answer_with_wrong_participants_is_flagged(self):
        report = self.analyze(
            event("ASK_1", "ASK", actor="USER"),
            event("ANSWER_1", "ANSWER", actor="ALICE", related="ASK_1"),
        )
        self.assertIn(
            "INVALID_ANSWER_PARTICIPANTS", tuple(x.code for x in report.findings)
        )

    def test_missing_explicit_link_target_is_reported(self):
        report = self.analyze(event("ANSWER_1", "ANSWER", related="ASK_MISSING"))
        self.assertIn("UNRESOLVED_EVENT_LINK", tuple(x.code for x in report.findings))

    def test_link_to_later_event_is_not_accepted(self):
        first = event("ANSWER_1", "ANSWER", related="ASK_1")
        second = event("ASK_1", "ASK")
        report = self.analyze(first, second)
        self.assertIn("NON_PRIOR_EVENT_LINK", tuple(x.code for x in report.findings))

    def test_disagreement_is_reported_as_position_not_world_truth(self):
        report = self.analyze(
            event("AGREE_1", "AGREE", content="(EARTH IS ROUND)"),
            event("DISAGREE_1", "DISAGREE", content="(EARTH IS ROUND)"),
        )
        finding = next(x for x in report.findings
                       if x.code == "DISPUTED_COMMUNICATIVE_POSITION")
        self.assertEqual(finding.event_ids, ("AGREE_1", "DISAGREE_1"))
        self.assertIn("not a determination", finding.explanation)

    def test_different_content_is_not_called_a_dispute(self):
        report = self.analyze(
            event("AGREE_1", "AGREE", content="(EARTH IS ROUND)"),
            event("DISAGREE_1", "DISAGREE", content="(MOON IS ROUND)"),
        )
        self.assertNotIn(
            "DISPUTED_COMMUNICATIVE_POSITION", tuple(x.code for x in report.findings)
        )

    def test_generated_response_is_not_assumed_delivered(self):
        generated = CommunicationEvent(
            "GENERATE_RESPONSE", "ERU", "USER", event_id="GEN_1",
            origin=EvidenceOrigin.GENERATED,
        )
        report = self.analyze(generated)
        self.assertIn("GENERATED_NOT_HANDED_OFF", tuple(x.code for x in report.findings))

    def test_transport_chain_distinguishes_handoff_delivery_and_receipt(self):
        generated = CommunicationEvent(
            "GENERATE_RESPONSE", "ERU", "USER", event_id="GEN_1",
            origin=EvidenceOrigin.GENERATED,
        )
        handoff = event("HANDOFF_1", "TRANSPORT_HANDOFF", actor="ERU", related="GEN_1")
        delivered = event("DELIVERY_1", "DELIVERY_CONFIRMED", actor="ERU", related="GEN_1")
        received = event("RECEIPT_1", "RECEIPT_CONFIRMED", actor="ERU", related="GEN_1")
        report = self.analyze(generated, handoff, delivered, received)
        codes = tuple(x.code for x in report.findings)
        self.assertNotIn("GENERATED_NOT_HANDED_OFF", codes)
        self.assertNotIn("DELIVERY_UNCONFIRMED", codes)
        self.assertNotIn("RECEIPT_UNCONFIRMED", codes)

    def test_failed_delivery_is_preserved_as_a_terminal_finding(self):
        generated = CommunicationEvent(
            "GENERATE_RESPONSE", "ERU", "USER", event_id="GEN_1",
            origin=EvidenceOrigin.GENERATED,
        )
        handoff = event("HANDOFF_1", "TRANSPORT_HANDOFF", actor="ERU", related="GEN_1")
        failed = event("FAILED_1", "DELIVERY_FAILED", actor="ERU", related="GEN_1")
        report = self.analyze(generated, handoff, failed)
        self.assertIn("DELIVERY_FAILED", tuple(x.code for x in report.findings))
        self.assertNotIn("RECEIPT_UNCONFIRMED", tuple(x.code for x in report.findings))

    def test_invalid_transport_order_is_not_accepted(self):
        generated = CommunicationEvent(
            "GENERATE_RESPONSE", "ERU", "USER", event_id="GEN_1",
            origin=EvidenceOrigin.GENERATED,
        )
        delivered_without_handoff = event(
            "DELIVERY_1", "DELIVERY_CONFIRMED", actor="ERU", related="GEN_1"
        )
        report = self.analyze(generated, delivered_without_handoff)
        self.assertIn(
            "INVALID_TRANSPORT_SEQUENCE", tuple(x.code for x in report.findings)
        )

    def test_pending_commitment_and_unresolved_reference_are_surfaced(self):
        self.state.apply(event("PROMISE_1", "PROMISE", content="(ERU COMPLETE TASK_1)"))
        self.state.apply(event("ASK_1", "ASK"))
        self.state.register_reference("REF_1", "(USER REFER_TO ERU)", ("ASK_1",))
        report = self.reasoner.analyze(
            (event("PROMISE_1", "PROMISE", content="(ERU COMPLETE TASK_1)"),
             event("ASK_1", "ASK")),
            self.state.snapshot(),
        )
        codes = tuple(item.code for item in report.findings)
        self.assertIn("PENDING_COMMITMENT", codes)
        self.assertIn("UNRESOLVED_REFERENCE", codes)

    def test_duplicate_event_ids_are_rejected(self):
        duplicate = event("E1", "GREET")
        with self.assertRaisesRegex(ValueError, "unique"):
            self.reasoner.analyze((duplicate, duplicate), self.state.snapshot())

    def test_trace_states_epistemic_boundary(self):
        report = self.analyze(event("ASK_1", "ASK"))
        self.assertIn("do not establish the truth", report.explain())


if __name__ == "__main__":
    unittest.main()
