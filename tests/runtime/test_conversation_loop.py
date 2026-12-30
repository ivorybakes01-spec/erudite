"""End-to-end tests for the first explicit CBIT conversation loop."""

from __future__ import annotations

import unittest

from eru.dev.interface import DeveloperInterface
from eru.runtime.cbit_conversation import parse_cbit_tuple
from eru.runtime.conversation_loop import ConversationLoop
from eru.runtime.message import ConversationMessage, MessageAct


class ConversationLoopTests(unittest.TestCase):
    def setUp(self) -> None:
        self.interface = DeveloperInterface()
        self.loop = ConversationLoop(self.interface)

    def test_cbit_only_ingress_is_available_on_conversation_loop(self) -> None:
        turn = self.loop.handle_cbit(
            "(USER ASSERT ERU FOURTH=CONTENT:(DOG CAN_BARK NOTAPPLICABLEPARTCBIT))"
        )

        self.assertEqual(turn.status, "EVIDENCE_RECORDED")
        self.assertEqual(turn.status_cbit, "(ERU DIALOGUE_STATUS EVIDENCE_RECORDED)")
        self.assertEqual(turn.response_cbit, "(DOG CAN_BARK NOTAPPLICABLEPARTCBIT)")
        self.assertEqual(
            turn.response_envelope,
            "(ERU GENERATE_RESPONSE USER FOURTH=RESPONDS_TO:COMMUNICATION_1)",
        )
        self.assertEqual(
            tuple(event.event_id for event in self.loop.communication_history),
            ("COMMUNICATION_1", "ERU_GENERATION_1"),
        )

    def test_loop_can_ask_user_using_only_cbit(self) -> None:
        event, envelope = self.loop.ask_user_cbit("(PROJECT HAS_VERSION V1)")
        self.assertEqual(event.predicate, "ASK")
        self.assertEqual(envelope, "(ERU ASK USER FOURTH=QUESTION:(PROJECT HAS_VERSION V1))")
        self.assertEqual(
            self.loop.conversation_state.unanswered_questions[0].source_event_id,
            event.event_id,
        )

    def test_cbit_only_ingress_rejects_english_without_translation(self) -> None:
        with self.assertRaises(ValueError):
            self.loop.handle_cbit("Please tell me whether dogs can bark.")

    def test_greeting_produces_structured_and_english_reply(self) -> None:
        turn = self.loop.handle("GREETING: HELLO")

        self.assertEqual(turn.outgoing.act, MessageAct.GREETING)
        self.assertEqual(turn.outgoing.content, "(ERU ACKNOWLEDGE_GREETING USER)")
        self.assertEqual(turn.cbit_output, "(ERU ACKNOWLEDGE_GREETING USER)")
        self.assertEqual(turn.english, "Hello.")
        self.assertEqual(turn.status, "COMMUNICATIVE_DECISION")
        self.assertIsNotNone(turn.communicative_decision)
        self.assertIn("highest total", turn.reasoning.lower())
        self.assertIn("reciprocates the interaction opening", turn.reasoning.lower())


    def test_greeting_decision_compares_alternatives_and_records_intent_candidates(self) -> None:
        turn = self.loop.handle("GREETING: HELLO")

        decision = turn.communicative_decision
        self.assertIsNotNone(decision)
        assert decision is not None
        self.assertGreaterEqual(len(decision.evaluations), 4)
        self.assertEqual(
            decision.selected.candidate.label if decision.selected else None,
            "ACKNOWLEDGE_INITIATION",
        )
        scores = {item.candidate.label: item.score for item in decision.evaluations}
        self.assertGreater(scores["ACKNOWLEDGE_INITIATION"], scores["IGNORE"])
        self.assertGreater(scores["ACKNOWLEDGE_INITIATION"], scores["CHANGE_TOPIC"])
        self.assertEqual(len(self.interface.workspace.social.intents), 1)
        self.assertEqual(
            self.interface.workspace.social.intents[0].candidate_intents,
            tuple(item.label for item in decision.intent_candidates),
        )

    def test_greeting_trace_discloses_that_its_criteria_are_hand_authored(self) -> None:
        turn = self.loop.handle("GREETING: HELLO")

        self.assertIn("hand-authored symbolic knowledge", turn.reasoning)
        self.assertIn("not calibrated probabilities", turn.reasoning)
        self.assertIn("none was promoted to established truth", turn.reasoning)

    def test_turn_exposes_action_cbit_without_promoting_it_to_world_knowledge(self) -> None:
        turn = self.loop.handle("GREETING:")
        self.assertIsNotNone(turn.communication_event)
        assert turn.communication_event is not None
        self.assertEqual(turn.communication_event.to_cbit(), "(USER GREET ERU)")
        self.assertEqual(turn.communication_event.origin.value, "OBSERVED")
        self.assertTrue(turn.communication_event.occurrence_established)
        self.assertIn("OCCURRENCE: ESTABLISHED", turn.reasoning)
        self.assertIn("does not establish the truth", turn.reasoning)
        self.assertEqual(self.interface.workspace.reasoner.core.cbits(), ())

    def test_history_records_incoming_and_generated_outgoing_actions(self) -> None:
        turn = self.loop.handle("GREETING: HELLO")

        self.assertEqual(turn.communication_event.origin.value, "OBSERVED")
        self.assertEqual(turn.outgoing_generation_event.origin.value, "GENERATED")
        self.assertTrue(turn.outgoing_generation_event.occurrence_established)
        self.assertEqual(turn.outgoing_generation_event.to_cbit(), "(ERU GENERATE_RESPONSE USER FOURTH=INTENDED_ACT:GREET)")
        self.assertIn("delivery or receipt is not established", turn.outgoing_generation_event.explain())
        self.assertEqual(
            tuple(event.event_id for event in self.loop.communication_history),
            ("COMMUNICATION_1", "ERU_GENERATION_1"),
        )
        self.assertEqual(
            tuple(event.predicate for event in self.loop.communication_history),
            ("GREET", "GENERATE_RESPONSE"),
        )

    def test_generated_answer_links_to_observed_question_without_claiming_delivery(self) -> None:
        self.interface.assert_cbit(
            parse_cbit_tuple("(DOG CAN BARK)"),
            source="test:user-report",
            confidence=1.0,
        )
        turn = self.loop.handle("QUESTION: ASK (DOG CAN BARK)")

        self.assertEqual(turn.response_to_event_id, turn.communication_event.event_id)
        self.assertEqual(turn.outgoing_generation_event.predicate, "GENERATE_RESPONSE")
        self.assertEqual(turn.outgoing_generation_event.fourth_role, "INTENDED_ACT")
        self.assertEqual(turn.outgoing_generation_event.fourth_value, "ANSWER")
        self.assertEqual(turn.outgoing_generation_event.related_event_id, turn.communication_event.event_id)
        self.assertEqual(turn.outgoing_generation_event.origin.value, "GENERATED")
        self.assertIn("delivery or receipt is not established", turn.outgoing_generation_event.explain())
        self.assertEqual(len(self.loop.communication_history), 2)

    def test_communication_event_ids_and_reply_links_are_explicit(self) -> None:
        question = self.loop.handle("QUESTION: ASK (DOG CAN BARK)")
        self.assertEqual(question.communication_event.event_id, "COMMUNICATION_1")
        answer = self.loop.handle(
            "ANSWER: (DOG CAN BARK)",
            reply_to_event_id=question.communication_event.event_id,
        )
        self.assertEqual(answer.communication_event.event_id, "COMMUNICATION_2")
        self.assertEqual(answer.communication_event.fourth_role, "ANSWERS")
        self.assertEqual(
            answer.communication_event.fourth_value,
            question.communication_event.event_id,
        )

    def test_communication_history_rejects_unknown_or_non_question_reply_targets(self) -> None:
        with self.assertRaisesRegex(ValueError, "does not identify an event"):
            self.loop.handle("ANSWER: (DOG CAN BARK)", reply_to_event_id="MISSING")
        greeting = self.loop.handle("GREETING: HELLO")
        with self.assertRaisesRegex(ValueError, "prior ASK"):
            self.loop.handle(
                "ANSWER: (DOG CAN BARK)",
                reply_to_event_id=greeting.communication_event.event_id,
            )

    def test_conversation_state_keeps_generated_answer_distinct_from_answer_occurrence(self) -> None:
        question = self.loop.handle("QUESTION: ASK (DOG CAN BARK)")
        self.assertEqual(len(question.conversation_state.unanswered_questions), 1)
        self.assertEqual(question.conversation_state.questions[0].status.value, "OPEN")

        answer = self.loop.handle(
            "ANSWER: (DOG CAN BARK)",
            reply_to_event_id=question.communication_event.event_id,
        )
        self.assertEqual(answer.conversation_state.questions[0].status.value, "ANSWERED")
        self.assertEqual(answer.conversation_state.questions[0].answer_event_id,
                         answer.communication_event.event_id)

    def test_non_assertive_action_is_recorded_without_adding_world_facts(self) -> None:
        turn = self.loop.handle("JOKE: (DOG CAN BARK)")
        self.assertEqual(turn.status, "COMMUNICATIVE_ACT_RECORDED")
        self.assertEqual(turn.communication_event.predicate, "JOKE")
        self.assertEqual(self.interface.workspace.reasoner.core.cbits(), ())

    def test_inform_records_reported_content_and_keeps_action_distinct(self) -> None:
        turn = self.loop.handle("INFORM: (DOG CAN BARK)")
        self.assertEqual(turn.status, "EVIDENCE_RECORDED")
        self.assertIsNotNone(turn.communication_event)
        assert turn.communication_event is not None
        self.assertEqual(turn.communication_event.predicate, "INFORM")
        self.assertEqual(turn.communication_event.fourth_role, "CONTENT")

    def test_thanks_and_goodbye_are_not_treated_as_assertions(self) -> None:
        thanks = self.loop.handle("THANKS: THANK_YOU")
        goodbye = self.loop.handle("GOODBYE: GOODBYE")

        self.assertEqual(thanks.outgoing.act, MessageAct.ACKNOWLEDGMENT)
        self.assertEqual(thanks.english, "You're welcome.")
        self.assertEqual(goodbye.outgoing.act, MessageAct.GOODBYE)
        self.assertEqual(goodbye.english, "Goodbye.")
        self.assertEqual(self.interface.workspace.reasoner.core.cbits(), ())

    def test_assertion_records_evidence_without_establishing_truth(self) -> None:
        turn = self.loop.handle("ASSERTION: (DOG CAN BARK)")

        self.assertEqual(turn.status, "EVIDENCE_RECORDED")
        self.assertEqual(turn.outgoing.act, MessageAct.ACKNOWLEDGMENT)
        self.assertEqual(turn.cbit_output, "(DOG CAN BARK)")
        self.assertIn("not automatically promoted", turn.english)
        cbits = self.interface.workspace.reasoner.core.cbits()
        self.assertEqual(len(cbits), 1)
        record = self.interface.inspect(cbits[0].proposition.id)
        self.assertEqual(record.assessment.value, "SUPPORTED")

    def test_question_uses_cbit_reasoning_and_returns_both_forms(self) -> None:
        self.interface.assert_cbit(
            parse_cbit_tuple("(DOG CAN BARK)"),
            source="test:user-report",
            confidence=1.0,
        )

        turn = self.loop.handle("QUESTION: ASK (DOG CAN BARK)")

        self.assertEqual(turn.status, "ANSWERED")
        self.assertEqual(turn.outgoing.act, MessageAct.ANSWER)
        self.assertEqual(turn.response_to_event_id, turn.communication_event.event_id)
        self.assertEqual(turn.cbit_output, "(DOG CAN BARK)")
        self.assertIn("dog", turn.english.lower())
        self.assertIn("STATUS: ANSWERED", turn.outgoing.content)

    def test_unknown_question_is_not_reported_as_false(self) -> None:
        turn = self.loop.handle("QUESTION: ASK (DOG CAN FLY)")

        self.assertEqual(turn.status, "UNKNOWN")
        self.assertIsNone(turn.cbit_output)
        self.assertIn("don't know", turn.english.lower())
        self.assertIn("CBIT: NONE", turn.outgoing.content)

    def test_question_act_does_not_depend_on_question_mark(self) -> None:
        self.interface.assert_cbit(
            parse_cbit_tuple("(DOG CAN BARK)"),
            source="test:user-report",
            confidence=1.0,
        )

        turn = self.loop.handle(
            ConversationMessage(
                act=MessageAct.QUESTION,
                content="ASK (DOG CAN BARK)",
            )
        )

        self.assertEqual(turn.status, "ANSWERED")

    def test_every_conversation_turn_is_routed_through_unified_cycle(self) -> None:
        turn = self.loop.handle("THANKS: THANK_YOU")

        self.assertIsNotNone(turn.reasoning_cycle)
        assert turn.reasoning_cycle is not None
        self.assertEqual(
            turn.reasoning_cycle.stages[-1].name,
            "communication_review",
        )
        self.assertIn("REASONING CYCLE", turn.reasoning)
        self.assertEqual(
            turn.reasoning_cycle.pre_output.disposition.value,
            turn.pre_output_deliberation.disposition.value,
        )

    def test_unsupported_act_is_not_reinterpreted(self) -> None:
        turn = self.loop.handle("REQUEST: EXPLAIN (DOG CAN FLY)")

        self.assertEqual(turn.status, "COMMUNICATIVE_ACT_RECORDED")
        self.assertEqual(turn.outgoing.act, MessageAct.ACKNOWLEDGMENT)
        self.assertIn("did not", turn.reasoning)
        self.assertIsNotNone(turn.communication_event)


if __name__ == "__main__":
    unittest.main()
