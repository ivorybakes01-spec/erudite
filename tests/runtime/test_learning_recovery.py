from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.dev import DeveloperInterface
from eru.knowledge.core.learning import LearningCoordinator
from eru.knowledge.core.semantic_core import Argument, EvidenceStance, Polarity, Quantification, Scope
from eru.runtime.learning_dialogue import LearningDialogueBridge
from eru.runtime.learning_recovery import RecoverableLearningDialogue


class RecoverableLearningDialogueTests(unittest.TestCase):
    def setUp(self):
        self.interface = DeveloperInterface()
        self.core = self.interface.workspace.reasoner.core
        self.coordinator = LearningCoordinator(self.interface)
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "learning.sqlite"
        for label in ("metal-a", "metal-b"):
            concept = self.core.create_concept(label=label)
            self._property(concept, "METALLIC")
            self._property(concept, "CONDUCTIVE")
        self.subject = self.core.create_concept(label="metal-unknown")
        self._property(self.subject, "METALLIC")
        report = self.coordinator.review()
        self.question = next(
            q for q in report.questions
            if q.subject_id == self.subject.id and q.predicate == "conductive"
            and q.expected_polarity is Polarity.POSITIVE
        )
        self.answer_prop, self.answer_evidence = self._property(self.subject, "CONDUCTIVE")

    def tearDown(self):
        self.temp.cleanup()

    def _property(self, subject, predicate):
        proposition = self.core.create_proposition(
            predicate, (Argument("SUBJECT", subject.id),),
            polarity=Polarity.POSITIVE, scope=Scope.KIND,
            quantification=Quantification.GENERIC, context="materials-lab",
        )
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, f"{subject.label}:{predicate}", 1.0
        )
        return proposition, evidence

    def _open(self):
        bridge = LearningDialogueBridge(
            self.coordinator, self.path, session_id="s1"
        )
        issued = bridge.issue(self.question, event_id="ASK_1")
        recovery = RecoverableLearningDialogue(bridge, self.path)
        return bridge, recovery, issued

    def test_answer_intent_is_persisted_and_applied(self):
        bridge, recovery, issued = self._open()
        try:
            result = recovery.handle_answer(
                f"(USER ANSWER ERU FOURTH=ANSWERS:{issued.question_id})",
                answer_event_id="ANSWER_1",
                proposition_id=str(self.answer_prop.id),
            )
            self.assertEqual(result.resolution.evidence_ids, (str(self.answer_evidence.id),))
            self.assertEqual(recovery.pending(), ())
            row = recovery._db.execute(
                "SELECT state FROM learning_answer_intents WHERE question_id=?",
                (issued.question_id,),
            ).fetchone()
            self.assertEqual(row[0], "APPLIED")
        finally:
            recovery.close()
            bridge.close()

    def test_pending_intent_recovers_after_restart(self):
        bridge, recovery, issued = self._open()
        recovery._db.execute(
            "INSERT INTO learning_answer_intents "
            "(session_id, question_id, answer_event_id, proposition_id, state) "
            "VALUES (?, ?, ?, ?, 'PENDING')",
            ("s1", issued.question_id, "ANSWER_1", str(self.answer_prop.id)),
        )
        recovery._db.commit()
        recovery.close()
        bridge.close()

        bridge = LearningDialogueBridge(self.coordinator, self.path, session_id="s1")
        recovery = RecoverableLearningDialogue(bridge, self.path)
        try:
            results = recovery.recover_pending()
            self.assertEqual(len(results), 1)
            self.assertEqual(recovery.pending(), ())
            self.assertEqual(
                recovery._db.execute(
                    "SELECT state FROM learning_answer_intents WHERE question_id=?",
                    (issued.question_id,),
                ).fetchone()[0],
                "APPLIED",
            )
        finally:
            recovery.close()
            bridge.close()

    def test_replay_is_idempotent_and_does_not_duplicate_hypothesis_evidence(self):
        bridge, recovery, issued = self._open()
        try:
            first = recovery.answer(
                question_id=issued.question_id, answer_event_id="ANSWER_1",
                proposition_id=str(self.answer_prop.id),
            )
            second = recovery.recover_pending()
            hypothesis = self.interface.workspace.hypotheses.get(self.question.hypothesis_id)
            linked = [item for item in hypothesis.evidence if item.evidence_id == str(self.answer_evidence.id)]
            self.assertEqual(first.resolution.evidence_ids, (str(self.answer_evidence.id),))
            self.assertEqual(second, ())
            self.assertEqual(len(linked), 1)
        finally:
            recovery.close()
            bridge.close()

    def test_different_answer_cannot_replace_durable_intent(self):
        bridge, recovery, issued = self._open()
        try:
            recovery.answer(
                question_id=issued.question_id, answer_event_id="ANSWER_1",
                proposition_id=str(self.answer_prop.id),
            )
            with self.assertRaises(ValueError):
                recovery.answer(
                    question_id=issued.question_id, answer_event_id="ANSWER_2",
                    proposition_id=str(self.answer_prop.id),
                )
        finally:
            recovery.close()
            bridge.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
