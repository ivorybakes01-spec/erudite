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

        self.assertEqual(turn.status, "UNSUPPORTED_ACT")
        self.assertEqual(turn.outgoing.act, MessageAct.CLARIFICATION)
        self.assertIn("did not", turn.reasoning)


    def test_multi_turn_cbit_dialogue_retains_shared_reasoning_workspace(self) -> None:
        dialogue = (
            ("ASSERTION: (DOG CAN BARK)", "EVIDENCE_RECORDED", "(DOG CAN BARK)"),
            ("QUESTION: ASK (DOG CAN BARK)", "ANSWERED", "(DOG CAN BARK)"),
            ("QUESTION: ASK (DOG CAN FLY)", "UNKNOWN", None),
            ("ASSERTION: (DOG CAN FLY)", "EVIDENCE_RECORDED", "(DOG CAN FLY)"),
            ("QUESTION: ASK (DOG CAN FLY)", "ANSWERED", "(DOG CAN FLY)"),
            ("QUESTION: ASK (DOG CAN BARK)", "ANSWERED", "(DOG CAN BARK)"),
        )

        turns = []
        for message, expected_status, expected_cbit in dialogue:
            turn = self.loop.handle(message)
            turns.append(turn)
            self.assertEqual(turn.status, expected_status, msg=message)
            self.assertEqual(turn.cbit_output, expected_cbit, msg=message)
            self.assertIsNotNone(turn.reasoning_cycle)

        self.assertEqual(len(turns), 6)
        self.assertEqual(turns[1].status, "ANSWERED")
        self.assertEqual(turns[2].status, "UNKNOWN")
        self.assertEqual(turns[4].status, "ANSWERED")
        self.assertEqual(turns[5].status, "ANSWERED")


if __name__ == "__main__":
    unittest.main()
