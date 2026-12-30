"""Adversarial tests for evidence-linked conversational state."""
from __future__ import annotations

import unittest

from eru.runtime.communication import CommunicationEvent, EvidenceOrigin
from eru.runtime.conversation_state import (
    CommitmentStatus, ConversationStateModel, QuestionStatus, ReferenceStatus,
)


def event(event_id: str, predicate: str, *, actor: str = "USER",
          content: str | None = None, related: str | None = None) -> CommunicationEvent:
    return CommunicationEvent(
        predicate=predicate, actor=actor, recipient="ERU", content=content,
        event_id=event_id, related_event_id=related,
        origin=EvidenceOrigin.OBSERVED,
    )


class ConversationStateModelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.state = ConversationStateModel()

    def test_question_stays_open_until_answer_links_to_it(self) -> None:
        self.state.apply(event("ASK_1", "ASK", content="(DOG CAN_BARK NOTAPPLICABLEPARTCBIT)"))
        self.assertEqual(len(self.state.snapshot().unanswered_questions), 1)
        self.state.apply(event("ANSWER_1", "ANSWER", actor="ERU", related="ASK_1"))
        question = self.state.snapshot().questions[0]
        self.assertEqual(question.status, QuestionStatus.ANSWERED)
        self.assertEqual(question.answer_event_id, "ANSWER_1")

    def test_unlinked_answer_does_not_close_any_question(self) -> None:
        self.state.apply(event("ASK_1", "ASK", content="(QUESTION_1 ABOUT DOG)"))
        self.state.apply(event("ANSWER_1", "ANSWER", actor="ERU"))
        self.assertEqual(len(self.state.snapshot().unanswered_questions), 1)

    def test_answer_cannot_close_unrelated_question(self) -> None:
        self.state.apply(event("ASK_1", "ASK", content="(QUESTION_1 ABOUT DOG)"))
        self.state.apply(event("ASK_2", "ASK", content="(QUESTION_2 ABOUT CAT)"))
        self.state.apply(event("ANSWER_1", "ANSWER", actor="ERU", related="ASK_2"))
        self.assertEqual(
            tuple(q.question_id for q in self.state.snapshot().unanswered_questions),
            ("ASK_1",),
        )

    def test_topic_changes_are_explicit_and_previous_topic_is_inactive(self) -> None:
        self.state.apply(event("TOPIC_1", "CHANGE_TOPIC", content="(PROJECT IS MINECRAFT)"))
        self.state.apply(event("TOPIC_2", "CHANGE_TOPIC", content="(PROJECT IS ROBOTICS)"))
        snapshot = self.state.snapshot()
        self.assertEqual(snapshot.active_topic.declared_content, "(PROJECT IS ROBOTICS)")
        self.assertEqual(tuple(t.active for t in snapshot.topics), (False, True))

    def test_no_topic_is_invented_from_ordinary_content(self) -> None:
        self.state.apply(event("ASK_1", "ASK", content="(USER ASK ABOUT MINECRAFT)"))
        self.assertIsNone(self.state.snapshot().active_topic)

    def test_correction_and_disagreement_are_distinct_position_events(self) -> None:
        self.state.apply(event("CORRECT_1", "CORRECT", content="(DOG HAS_PROPERTY FUR)"))
        self.state.apply(event("DISAGREE_1", "DISAGREE", content="(DOG CAN_FLY NOTAPPLICABLEPARTCBIT)"))
        positions = self.state.snapshot().positions
        self.assertEqual(tuple(p.kind for p in positions), ("CORRECT", "DISAGREE"))

    def test_promise_is_pending_until_explicit_evidence_outcome(self) -> None:
        self.state.apply(event("PROMISE_1", "PROMISE", content="(TASK_1 DELIVER REPORT_1)"))
        self.assertEqual(len(self.state.snapshot().pending_commitments), 1)
        with self.assertRaisesRegex(ValueError, "known evidence event"):
            self.state.record_commitment_outcome(
                "PROMISE_1", CommitmentStatus.FULFILLED, "MISSING"
            )
        self.state.apply(event("EVIDENCE_1", "REPORT", content="(REPORT_1 HAS_STATUS DELIVERED)"))
        result = self.state.record_commitment_outcome(
            "PROMISE_1", CommitmentStatus.FULFILLED, "EVIDENCE_1"
        )
        self.assertEqual(result.status, CommitmentStatus.FULFILLED)
        self.assertEqual(result.outcome_event_id, "EVIDENCE_1")

    def test_commitment_cannot_use_its_own_event_as_fulfilment_evidence(self) -> None:
        self.state.apply(event("PROMISE_1", "PROMISE", content="(TASK_1 DELIVER REPORT_1)"))
        with self.assertRaisesRegex(ValueError, "separate later evidence"):
            self.state.record_commitment_outcome(
                "PROMISE_1", CommitmentStatus.FULFILLED, "PROMISE_1"
            )

    def test_commitment_terminal_outcome_cannot_be_rewritten(self) -> None:
        self.state.apply(event("OFFER_1", "OFFER", content="(ERU PROVIDE HELP)"))
        self.state.apply(event("EVIDENCE_1", "REPORT", content="(OFFER_1 HAS_STATUS WITHDRAWN)"))
        self.state.record_commitment_outcome(
            "OFFER_1", CommitmentStatus.WITHDRAWN, "EVIDENCE_1"
        )
        with self.assertRaisesRegex(ValueError, "terminal outcome"):
            self.state.record_commitment_outcome(
                "OFFER_1", CommitmentStatus.FULFILLED, "EVIDENCE_1"
            )

    def test_single_candidate_reference_is_not_auto_resolved(self) -> None:
        self.state.apply(event("E1", "ASK", content="(ITEM_1 IS FIRST)"))
        record = self.state.register_reference("R1", "(USER REFER_TO ERU)", ("E1",))
        self.assertEqual(record.status, ReferenceStatus.UNRESOLVED)
        self.assertIsNone(record.resolved_event_id)
        resolved = self.state.resolve_reference("R1", "E1")
        self.assertEqual(resolved.status, ReferenceStatus.RESOLVED)

    def test_multiple_reference_candidates_remain_ambiguous(self) -> None:
        self.state.apply(event("E1", "ASK", content="(ITEM_1 IS FIRST)"))
        self.state.apply(event("E2", "ASK", content="(ITEM_2 IS SECOND)"))
        record = self.state.register_reference("R1", "(USER REFER_TO ERU)", ("E1", "E2"))
        self.assertEqual(record.status, ReferenceStatus.AMBIGUOUS)
        with self.assertRaisesRegex(ValueError, "select an existing candidate"):
            self.state.resolve_reference("R1", "E3")

    def test_unknown_reference_candidate_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "known events"):
            self.state.register_reference("R1", "(USER REFER_TO ERU)", ("MISSING",))

    def test_reapplying_same_event_is_idempotent_but_collision_is_rejected(self) -> None:
        first = event("E1", "ASK", content="(QUESTION_1 ABOUT DOG)")
        self.state.apply(first)
        self.state.apply(first)
        self.assertEqual(len(self.state.snapshot().questions), 1)
        with self.assertRaisesRegex(ValueError, "collision"):
            self.state.apply(event("E1", "ASK", content="(QUESTION_2 ABOUT CAT)"))


if __name__ == "__main__":
    unittest.main()
