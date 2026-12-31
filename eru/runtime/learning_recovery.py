"""Crash-recoverable journal for learning dialogue answer processing.

The journal and LearningDialogueBridge share a SQLite database. Semantic
hypothesis updates remain in the existing registry. Registry evidence attachment
is idempotent, so replay after a crash between the registry update and dialogue
commit does not duplicate evidence.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from dataclasses import dataclass

from eru.runtime.learning_dialogue import (
    LearningDialogueAnswer,
    LearningDialogueBridge,
)


@dataclass(frozen=True)
class LearningAnswerIntent:
    question_id: str
    answer_event_id: str
    proposition_id: str
    state: str
    error: str | None = None


class RecoverableLearningDialogue:
    """Durably journal answer intent before applying its idempotent effects."""

    def __init__(self, bridge: LearningDialogueBridge, database_path: str | Path):
        if not isinstance(bridge, LearningDialogueBridge):
            raise TypeError("bridge must be a LearningDialogueBridge")
        self.bridge = bridge
        requested_path = Path(database_path).expanduser().resolve()
        bridge_path = Path(bridge._db.execute("PRAGMA database_list").fetchone()[2]).resolve()
        if requested_path != bridge_path:
            raise ValueError("recovery journal must share the bridge SQLite database")
        self._db = sqlite3.connect(str(requested_path), timeout=30)
        self._db.execute("PRAGMA busy_timeout = 30000")
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS learning_answer_intents (
                session_id TEXT NOT NULL,
                question_id TEXT NOT NULL,
                answer_event_id TEXT NOT NULL,
                proposition_id TEXT NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('PENDING','APPLIED')),
                error TEXT,
                PRIMARY KEY(session_id, question_id),
                UNIQUE(session_id, answer_event_id)
            )
        """)
        self._db.commit()

    def answer(
        self, *, question_id: str, answer_event_id: str, proposition_id: str
    ) -> LearningDialogueAnswer:
        values = (question_id, answer_event_id, proposition_id)
        if not all(isinstance(value, str) and value.strip() for value in values):
            raise ValueError("question, answer-event, and proposition IDs must be non-empty")
        session = self.bridge.session_id
        self._db.execute("BEGIN IMMEDIATE")
        try:
            row = self._db.execute(
                "SELECT answer_event_id, proposition_id, state FROM learning_answer_intents "
                "WHERE session_id=? AND question_id=?", (session, question_id)
            ).fetchone()
            if row is not None and row[:2] != (answer_event_id, proposition_id):
                raise ValueError("question already has a different durable answer intent")
            if row is None:
                self._db.execute(
                    "INSERT INTO learning_answer_intents "
                    "(session_id, question_id, answer_event_id, proposition_id, state) "
                    "VALUES (?, ?, ?, ?, 'PENDING')",
                    (session, question_id, answer_event_id, proposition_id),
                )
            self._db.commit()
        except Exception:
            self._db.rollback()
            raise

        # If interrupted after this call's registry side effect, retrying is safe:
        # HypothesisRegistry.attach_evidence is idempotent for the same evidence/stance.
        result = self.bridge.answer(
            question_id=question_id,
            answer_event_id=answer_event_id,
            proposition_id=proposition_id,
        )
        self._db.execute(
            "UPDATE learning_answer_intents SET state='APPLIED', error=NULL "
            "WHERE session_id=? AND question_id=?",
            (session, question_id),
        )
        self._db.commit()
        return result

    def handle_answer(
        self, envelope: str, *, answer_event_id: str, proposition_id: str
    ) -> LearningDialogueAnswer:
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

    def pending(self) -> tuple[LearningAnswerIntent, ...]:
        rows = self._db.execute(
            "SELECT question_id, answer_event_id, proposition_id, state, error "
            "FROM learning_answer_intents WHERE session_id=? AND state='PENDING' "
            "ORDER BY rowid", (self.bridge.session_id,)
        ).fetchall()
        return tuple(LearningAnswerIntent(*row) for row in rows)

    def recover_pending(self) -> tuple[LearningDialogueAnswer, ...]:
        """Replay durable intents; invalid/stale intents remain pending for review."""
        recovered = []
        for intent in self.pending():
            recovered.append(self.answer(
                question_id=intent.question_id,
                answer_event_id=intent.answer_event_id,
                proposition_id=intent.proposition_id,
            ))
        return tuple(recovered)

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> "RecoverableLearningDialogue":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
