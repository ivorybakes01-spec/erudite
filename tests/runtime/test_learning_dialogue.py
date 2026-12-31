from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.dev import DeveloperInterface
from eru.knowledge.core.learning import LearningCoordinator, LearningQuestion
from eru.knowledge.core.semantic_core import (
    Argument, EvidenceStance, Polarity, Quantification, Scope,
)
from eru.runtime.cbit_conversation import parse_cbit_tuple
from eru.runtime.learning_dialogue import LearningDialogueBridge


class LearningDialogueBridgeTests(unittest.TestCase):
    def setUp(self):
        self.interface = DeveloperInterface()
        self.core = self.interface.workspace.reasoner.core
        self.coordinator = LearningCoordinator(self.interface)
        self.directory = tempfile.TemporaryDirectory()
        self.database = Path(self.directory.name) / "learning-dialogue.sqlite"

    def tearDown(self):
        self.directory.cleanup()

    def _property(self, subject, predicate, polarity=Polarity.POSITIVE):
        proposition = self.core.create_proposition(
            predicate, (Argument("SUBJECT", subject.id),),
            polarity=polarity, scope=Scope.KIND,
            quantification=Quantification.GENERIC, context="materials-lab",
        )
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS,
            f"{subject.label}:{predicate}:{polarity.value}", 1.0,
        )
        return proposition, evidence

    def _question(self) -> LearningQuestion:
        for label in ("metal-a", "metal-b"):
            known = self.core.create_concept(label=label)
            self._property(known, "METALLIC")
            self._property(known, "CONDUCTIVE")
        unknown = self.core.create_concept(label="metal-unknown")
        self._property(unknown, "METALLIC")
        report = self.coordinator.review()
        return next(
            item for item in report.questions
            if item.subject_id == unknown.id
            and item.predicate == "conductive"
            and item.expected_polarity is Polarity.POSITIVE
        )

    def test_issue_emits_valid_cbit_reference_without_fabricating_property_triple(self):
        question = self._question()
        with LearningDialogueBridge(
            self.coordinator, self.database, session_id="s1"
        ) as bridge:
            issued = bridge.issue(question, event_id="ERU_QUESTION_1")
            parsed = parse_cbit_tuple(issued.envelope)
            self.assertEqual(parsed.subject, "ERU")
            self.assertEqual(parsed.predicate, "ASK")
            self.assertEqual(parsed.object, "USER")
            self.assertEqual(parsed.extra_role, "QUESTION")
            self.assertEqual(parsed.extra_value, issued.question_id)
            self.assertEqual(question.proposition_shape, "UNARY_PROPERTY_QUERY")
            self.assertEqual(len(bridge.open_questions()), 1)

    def test_question_survives_restart_with_all_semantic_metadata(self):
        question = self._question()
        with LearningDialogueBridge(
            self.coordinator, self.database, session_id="s1"
        ) as bridge:
            issued = bridge.issue(question, event_id="ERU_QUESTION_1")
        with LearningDialogueBridge(
            self.coordinator, self.database, session_id="s1"
        ) as resumed:
            restored = resumed.open_questions()[0]
            self.assertEqual(restored.question_id, issued.question_id)
            self.assertEqual(restored.question, question)
            self.assertEqual(restored.event_id, "ERU_QUESTION_1")

    def test_answer_links_exact_question_and_attaches_evidence(self):
        question = self._question()
        subject = self.core.get_concept(question.subject_id)
        proposition, evidence = self._property(subject, "CONDUCTIVE")
        with LearningDialogueBridge(
            self.coordinator, self.database, session_id="s1"
        ) as bridge:
            issued = bridge.issue(question, event_id="ERU_QUESTION_1")
            answer_envelope = (
                f"(USER ANSWER ERU FOURTH=ANSWERS:{issued.question_id})"
            )
            answer = bridge.handle_answer(
                answer_envelope,
                answer_event_id="COMMUNICATION_2",
                proposition_id=str(proposition.id),
            )
            self.assertEqual(answer.resolution.evidence_ids, (str(evidence.id),))
            self.assertEqual(bridge.open_questions(), ())
            self.assertEqual(
                bridge.answer_record(issued.question_id)["answer_event_id"],
                "COMMUNICATION_2",
            )

    def test_identical_answer_retry_is_idempotent(self):
        question = self._question()
        subject = self.core.get_concept(question.subject_id)
        proposition, evidence = self._property(subject, "CONDUCTIVE")
        with LearningDialogueBridge(
            self.coordinator, self.database, session_id="s1"
        ) as bridge:
            issued = bridge.issue(question, event_id="ERU_QUESTION_1")
            args = {
                "question_id": issued.question_id,
                "answer_event_id": "COMMUNICATION_2",
                "proposition_id": str(proposition.id),
            }
            first = bridge.answer(**args)
            second = bridge.answer(**args)
            self.assertEqual(first, second)
            self.assertEqual(first.resolution.evidence_ids, (str(evidence.id),))

    def test_explicit_negative_answer_is_a_counterexample_not_rejection(self):
        question = self._question()
        subject = self.core.get_concept(question.subject_id)
        proposition, evidence = self._property(
            subject, "CONDUCTIVE", polarity=Polarity.NEGATIVE
        )
        with LearningDialogueBridge(
            self.coordinator, self.database, session_id="s1"
        ) as bridge:
            issued = bridge.issue(question, event_id="ERU_QUESTION_1")
            answer = bridge.handle_answer(
                f"(USER ANSWER ERU FOURTH=ANSWERS:{issued.question_id})",
                answer_event_id="COMMUNICATION_2",
                proposition_id=str(proposition.id),
            )
            self.assertEqual(
                answer.resolution.disposition.value, "COUNTEREXAMPLE"
            )
            self.assertEqual(answer.resolution.evidence_ids, (str(evidence.id),))
            hypothesis = self.interface.workspace.hypotheses.get(
                question.hypothesis_id
            )
            self.assertEqual(hypothesis.status.value, "CHALLENGED")

    def test_sessions_do_not_share_outstanding_questions(self):
        question = self._question()
        with LearningDialogueBridge(
            self.coordinator, self.database, session_id="session-a"
        ) as first:
            first.issue(question, event_id="ERU_QUESTION_1")
        with LearningDialogueBridge(
            self.coordinator, self.database, session_id="session-b"
        ) as second:
            self.assertEqual(second.open_questions(), ())

    def test_wrong_or_malformed_question_reference_is_rejected(self):
        question = self._question()
        subject = self.core.get_concept(question.subject_id)
        proposition, _ = self._property(subject, "CONDUCTIVE")
        with LearningDialogueBridge(
            self.coordinator, self.database, session_id="s1"
        ) as bridge:
            issued = bridge.issue(question, event_id="ERU_QUESTION_1")
            with self.assertRaises(KeyError):
                bridge.handle_answer(
                    "(USER ANSWER ERU FOURTH=ANSWERS:LEARNING_QUESTION_"
                    + "0" * 64 + ")",
                    answer_event_id="COMMUNICATION_2",
                    proposition_id=str(proposition.id),
                )
            with self.assertRaises(ValueError):
                bridge.handle_answer(
                    f"(USER ANSWER ERU FOURTH=ANSWERS:{issued.question_id} "
                    "MODIFIER=PAST)",
                    answer_event_id="COMMUNICATION_2",
                    proposition_id=str(proposition.id),
                )
            self.assertEqual(len(bridge.open_questions()), 1)

    def test_issued_question_becomes_unanswerable_when_antecedent_evidence_is_retracted(self):
        question = self._question()
        subject = self.core.get_concept(question.subject_id)
        proposition, _ = self._property(subject, "CONDUCTIVE")
        antecedent_id = question.antecedent_evidence_ids[0]
        antecedent = next(
            item for item in self.core.evidences()
            if str(item.id) == antecedent_id
        )
        with LearningDialogueBridge(
            self.coordinator, self.database, session_id="s1"
        ) as bridge:
            issued = bridge.issue(question, event_id="ERU_QUESTION_1")
            self.core.retract_evidence(
                antecedent.id, actor="reviewer", reason="source withdrawn"
            )
            with self.assertRaises(ValueError):
                bridge.handle_answer(
                    f"(USER ANSWER ERU FOURTH=ANSWERS:{issued.question_id})",
                    answer_event_id="COMMUNICATION_2",
                    proposition_id=str(proposition.id),
                )
            self.assertEqual(len(bridge.open_questions()), 1)

    def test_answer_with_wrong_semantic_scope_is_rejected_without_closing_question(self):
        question = self._question()
        subject = self.core.get_concept(question.subject_id)
        wrong = self.core.create_proposition(
            "CONDUCTIVE", (Argument("SUBJECT", subject.id),),
            polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
            quantification=Quantification.GENERIC, context="materials-lab",
        )
        self.core.create_evidence(
            wrong.id, EvidenceStance.SUPPORTS, "sensor", 1.0
        )
        with LearningDialogueBridge(
            self.coordinator, self.database, session_id="s1"
        ) as bridge:
            issued = bridge.issue(question, event_id="ERU_QUESTION_1")
            with self.assertRaises(ValueError):
                bridge.handle_answer(
                    f"(USER ANSWER ERU FOURTH=ANSWERS:{issued.question_id})",
                    answer_event_id="COMMUNICATION_2",
                    proposition_id=str(wrong.id),
                )
            self.assertEqual(len(bridge.open_questions()), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
