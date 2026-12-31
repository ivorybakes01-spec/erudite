"""Durable CBit dialogue binding for evidence-backed learning questions.

The communication event carries a question reference, not a fabricated triple.
The answer's semantic content remains a canonical unary SemanticCore
proposition, referenced by ID by the trusted ingress adapter.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from eru.knowledge.core.learning import (
    LearningAnswerDisposition,
    LearningAnswerResolution,
    LearningCoordinator,
    LearningQuestion,
)
from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.semantic_core import ConceptId, Polarity, Quantification, Scope


@dataclass(frozen=True)
class LearningDialogueQuestion:
    question_id: str
    question: LearningQuestion
    event_id: str
    envelope: str


@dataclass(frozen=True)
class LearningDialogueAnswer:
    question_id: str
    answer_event_id: str
    proposition_id: str
    resolution: LearningAnswerResolution


class LearningDialogueBridge:
    """Persist exact learning-question identity and resolve linked CBit answers.

    This bridge deliberately does not turn unary properties into triples.
    A CBit ANSWER envelope links to the question event; a trusted ingress
    adapter separately supplies the ID of the canonical unary proposition
    whose direct evidence has already been recorded.
    """

    def __init__(
        self,
        coordinator: LearningCoordinator,
        database_path: str | Path,
        *,
        session_id: str,
    ) -> None:
        if not isinstance(coordinator, LearningCoordinator):
            raise TypeError("coordinator must be a LearningCoordinator")
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("session_id must be non-empty")
        self.coordinator = coordinator
        self.session_id = session_id.strip()
        self._db = sqlite3.connect(str(database_path))
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS learning_dialogue_questions (
                session_id TEXT NOT NULL,
                question_id TEXT NOT NULL,
                question_json TEXT NOT NULL,
                event_id TEXT NOT NULL,
                answered_by TEXT,
                proposition_id TEXT,
                resolution_json TEXT,
                PRIMARY KEY (session_id, question_id),
                UNIQUE (session_id, event_id)
            )
        """)
        self._db.commit()

    @staticmethod
    def question_id(question: LearningQuestion) -> str:
        if not isinstance(question, LearningQuestion):
            raise TypeError("question must be a LearningQuestion")
        # Length-prefixing avoids delimiter collisions in context or IDs.
        canonical = LearningDialogueBridge._encode(question).encode("utf-8")
        digest = hashlib.sha256(canonical).hexdigest().upper()
        # CBit labels permit uppercase letters, digits, and underscores only.
        return f"LEARNING_QUESTION_{digest}"

    @staticmethod
    def _encode(question: LearningQuestion) -> str:
        return json.dumps({
            "subject_id": str(question.subject_id),
            "predicate": question.predicate,
            "scope": question.scope.value,
            "quantification": question.quantification.value,
            "context": question.context,
            "expected_polarity": question.expected_polarity.value,
            "hypothesis_id": question.hypothesis_id,
            "antecedent_evidence_ids": list(question.antecedent_evidence_ids),
            "reason": question.reason,
            "existing_proposition_ids": list(question.existing_proposition_ids),
        }, sort_keys=True, separators=(",", ":"))

    @staticmethod
    def _decode(raw: str) -> LearningQuestion:
        value = json.loads(raw)
        return LearningQuestion(
            subject_id=ConceptId(value["subject_id"]),
            predicate=value["predicate"],
            scope=Scope(value["scope"]),
            quantification=Quantification(value["quantification"]),
            context=value["context"],
            expected_polarity=Polarity(value["expected_polarity"]),
            hypothesis_id=value["hypothesis_id"],
            antecedent_evidence_ids=tuple(value["antecedent_evidence_ids"]),
            reason=value["reason"],
            existing_proposition_ids=tuple(value["existing_proposition_ids"]),
        )

    def issue(self, question: LearningQuestion, *, event_id: str) -> LearningDialogueQuestion:
        """Persist and return an explicit CBit ASK reference envelope."""
        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("event_id must be non-empty")
        self.coordinator.validate_question(question)
        question_id = self.question_id(question)
        raw = self._encode(question)
        existing = self._db.execute(
            "SELECT question_json, event_id FROM learning_dialogue_questions "
            "WHERE session_id=? AND question_id=?",
            (self.session_id, question_id),
        ).fetchone()
        if existing is not None:
            if existing[0] != raw or existing[1] != event_id:
                raise ValueError("question identity is already bound to another event")
        else:
            self._db.execute(
                "INSERT INTO learning_dialogue_questions "
                "(session_id, question_id, question_json, event_id) VALUES (?, ?, ?, ?)",
                (self.session_id, question_id, raw, event_id),
            )
            self._db.commit()
        envelope = f"(ERU ASK USER FOURTH=QUESTION:{question_id})"
        return LearningDialogueQuestion(question_id, question, event_id, envelope)

    def handle_answer(
        self,
        envelope: str,
        *,
        answer_event_id: str,
        proposition_id: str,
    ) -> LearningDialogueAnswer:
        """Validate a strict USER ANSWER envelope and resolve its bound proposition."""
        if not isinstance(envelope, str):
            raise TypeError("answer envelope must be text")
        match = re.fullmatch(
            r"\(USER ANSWER ERU FOURTH=ANSWERS:(LEARNING_QUESTION_[A-F0-9]{64})\)",
            envelope.strip(),
        )
        if match is None:
            raise ValueError("answer must reference one issued learning question")
        return self.answer(
            question_id=match.group(1),
            answer_event_id=answer_event_id,
            proposition_id=proposition_id,
        )

    def answer(
        self,
        *,
        question_id: str,
        answer_event_id: str,
        proposition_id: str,
    ) -> LearningDialogueAnswer:
        """Resolve a validated CBit ANSWER reference against its canonical unary proposition."""
        if not all(isinstance(item, str) and item.strip() for item in (
            question_id, answer_event_id, proposition_id
        )):
            raise ValueError("question, answer-event, and proposition IDs must be non-empty")
        row = self._db.execute(
            "SELECT question_json, answered_by, proposition_id, resolution_json "
            "FROM learning_dialogue_questions WHERE session_id=? AND question_id=?",
            (self.session_id, question_id),
        ).fetchone()
        if row is None:
            raise KeyError(f"unknown learning question: {question_id}")
        if row[1] is not None:
            if row[1] != answer_event_id or row[2] != proposition_id:
                raise ValueError("learning question already has a different answer")
            # Return the exact prior resolution; never attach evidence twice.
            return LearningDialogueAnswer(
                question_id, answer_event_id, proposition_id,
                self._decode_resolution(row[3]),
            )
        question = self._decode(row[0])
        if self.question_id(question) != question_id:
            raise ValueError("stored learning question failed its identity-integrity check")
        resolution = self.coordinator.resolve_question(question, proposition_id)
        encoded = json.dumps({
            "question_id": resolution.question_id,
            "hypothesis_id": resolution.hypothesis_id,
            "proposition_id": resolution.proposition_id,
            "evidence_ids": list(resolution.evidence_ids),
            "expected_polarity": resolution.expected_polarity.value,
            "observed_polarity": resolution.observed_polarity.value,
            "disposition": resolution.disposition.value,
            "previous_hypothesis_status": resolution.previous_hypothesis_status.value,
            "current_hypothesis_status": resolution.current_hypothesis_status.value,
            "explanation": resolution.explanation,
        }, sort_keys=True, separators=(",", ":"))
        self._db.execute(
            "UPDATE learning_dialogue_questions SET answered_by=?, proposition_id=?, "
            "resolution_json=? WHERE session_id=? AND question_id=? AND answered_by IS NULL",
            (answer_event_id, proposition_id, encoded, self.session_id, question_id),
        )
        self._db.commit()
        return LearningDialogueAnswer(question_id, answer_event_id, proposition_id, resolution)

    @staticmethod
    def _decode_resolution(raw: str) -> LearningAnswerResolution:
        value = json.loads(raw)
        return LearningAnswerResolution(
            question_id=value["question_id"],
            hypothesis_id=value["hypothesis_id"],
            proposition_id=value["proposition_id"],
            evidence_ids=tuple(value["evidence_ids"]),
            expected_polarity=Polarity(value["expected_polarity"]),
            observed_polarity=Polarity(value["observed_polarity"]),
            disposition=LearningAnswerDisposition(value["disposition"]),
            previous_hypothesis_status=HypothesisStatus(
                value["previous_hypothesis_status"]
            ),
            current_hypothesis_status=HypothesisStatus(
                value["current_hypothesis_status"]
            ),
            explanation=value["explanation"],
        )

    def open_questions(self) -> tuple[LearningDialogueQuestion, ...]:
        rows = self._db.execute(
            "SELECT question_id, question_json, event_id FROM learning_dialogue_questions "
            "WHERE session_id=? AND answered_by IS NULL ORDER BY rowid",
            (self.session_id,),
        ).fetchall()
        return tuple(
            LearningDialogueQuestion(
                question_id, self._decode(raw), event_id,
                f"(ERU ASK USER FOURTH=QUESTION:{question_id})",
            )
            for question_id, raw, event_id in rows
        )

    def answer_record(self, question_id: str) -> dict[str, object]:
        row = self._db.execute(
            "SELECT answered_by, proposition_id, resolution_json "
            "FROM learning_dialogue_questions WHERE session_id=? AND question_id=?",
            (self.session_id, question_id),
        ).fetchone()
        if row is None:
            raise KeyError(f"unknown learning question: {question_id}")
        if row[0] is None:
            raise ValueError("learning question is still open")
        return {
            "answer_event_id": row[0],
            "proposition_id": row[1],
            "resolution": json.loads(row[2]),
        }

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> "LearningDialogueBridge":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
