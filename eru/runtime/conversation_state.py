"""Evidence-linked conversational state derived from communication events.

This model tracks dialogue state, not world truth. It never infers topic identity,
reference resolution, promise fulfilment, or proposition truth from wording alone.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from eru.runtime.communication import CommunicationEvent
from eru.runtime.cbit_conversation import parse_cbit_tuple


class QuestionStatus(str, Enum):
    OPEN = "OPEN"
    ANSWERED = "ANSWERED"


class CommitmentStatus(str, Enum):
    PENDING = "PENDING"
    FULFILLED = "FULFILLED"
    WITHDRAWN = "WITHDRAWN"


class ReferenceStatus(str, Enum):
    UNRESOLVED = "UNRESOLVED"
    AMBIGUOUS = "AMBIGUOUS"
    RESOLVED = "RESOLVED"


@dataclass(frozen=True)
class TopicRecord:
    topic_id: str
    source_event_id: str
    declared_content: str
    active: bool = True


@dataclass(frozen=True)
class QuestionRecord:
    question_id: str
    source_event_id: str
    asker: str
    content: str | None
    status: QuestionStatus = QuestionStatus.OPEN
    answer_event_id: str | None = None


@dataclass(frozen=True)
class PositionRecord:
    event_id: str
    kind: str
    actor: str
    content: str | None
    related_event_id: str | None


@dataclass(frozen=True)
class CommitmentRecord:
    commitment_id: str
    source_event_id: str
    actor: str
    kind: str
    content: str | None
    status: CommitmentStatus = CommitmentStatus.PENDING
    outcome_event_id: str | None = None


@dataclass(frozen=True)
class ReferenceRecord:
    reference_id: str
    reference_cbit: str
    candidate_event_ids: tuple[str, ...]
    status: ReferenceStatus
    resolved_event_id: str | None = None
    selected_by_event_id: str | None = None


@dataclass(frozen=True)
class ConversationStateSnapshot:
    topics: tuple[TopicRecord, ...]
    questions: tuple[QuestionRecord, ...]
    positions: tuple[PositionRecord, ...]
    commitments: tuple[CommitmentRecord, ...]
    references: tuple[ReferenceRecord, ...]
    applied_event_ids: tuple[str, ...]

    @property
    def active_topic(self) -> TopicRecord | None:
        return next((topic for topic in reversed(self.topics) if topic.active), None)

    @property
    def unanswered_questions(self) -> tuple[QuestionRecord, ...]:
        return tuple(q for q in self.questions if q.status is QuestionStatus.OPEN)

    @property
    def pending_commitments(self) -> tuple[CommitmentRecord, ...]:
        return tuple(c for c in self.commitments if c.status is CommitmentStatus.PENDING)


class ConversationStateModel:
    """Deterministic event reducer with explicit resolution operations."""

    def __init__(self) -> None:
        self._topics: list[TopicRecord] = []
        self._questions: list[QuestionRecord] = []
        self._positions: list[PositionRecord] = []
        self._commitments: list[CommitmentRecord] = []
        self._references: list[ReferenceRecord] = []
        self._applied: list[str] = []
        self._events: dict[str, CommunicationEvent] = {}

    @property
    def unanswered_questions(self) -> tuple[QuestionRecord, ...]:
        """Expose open questions directly while retaining snapshot support."""
        return self.snapshot().unanswered_questions

    @property
    def active_topic(self) -> TopicRecord | None:
        return self.snapshot().active_topic

    @property
    def pending_commitments(self) -> tuple[CommitmentRecord, ...]:
        return self.snapshot().pending_commitments

    def apply(self, event: CommunicationEvent) -> ConversationStateSnapshot:
        if not isinstance(event, CommunicationEvent):
            raise TypeError("event must be a CommunicationEvent")
        if not event.event_id:
            raise ValueError("conversation state requires an event ID")
        if event.event_id in self._events:
            if self._events[event.event_id] != event:
                raise ValueError("event ID collision with different event content")
            return self.snapshot()
        self._events[event.event_id] = event
        self._applied.append(event.event_id)

        if event.predicate == "REGISTER_REFERENCE":
            if event.fourth_role != "REFERENCE" or not event.content:
                raise ValueError("REGISTER_REFERENCE requires REFERENCE CBit content")
            reference_id, relation, _ = _reference_payload(event.content, "REFERS_TO")
            if relation != "REFERS_TO":
                raise ValueError("invalid reference registration payload")
            if any(item.reference_id == reference_id for item in self._references):
                raise ValueError("reference_id already exists")
            self._references.append(ReferenceRecord(
                reference_id, event.content, (), ReferenceStatus.UNRESOLVED
            ))
        elif event.predicate == "ADD_REFERENCE_CANDIDATE":
            if event.fourth_role != "CANDIDATE" or not event.content:
                raise ValueError("ADD_REFERENCE_CANDIDATE requires CANDIDATE CBit content")
            reference_id, relation, candidate_id = _reference_payload(
                event.content, "CANDIDATE"
            )
            if relation != "CANDIDATE":
                raise ValueError("invalid candidate payload")
            if candidate_id not in self._events or candidate_id == event.event_id:
                raise ValueError("reference candidate must identify a prior known event")
            if self._applied.index(candidate_id) >= self._applied.index(event.event_id):
                raise ValueError("reference candidate must precede candidate event")
            index = next((i for i, item in enumerate(self._references)
                          if item.reference_id == reference_id), None)
            if index is None:
                raise ValueError("candidate added before reference registration")
            current = self._references[index]
            if current.status is ReferenceStatus.RESOLVED:
                raise ValueError("cannot add candidates to a resolved reference")
            if candidate_id in current.candidate_event_ids:
                raise ValueError("duplicate reference candidate")
            candidates = current.candidate_event_ids + (candidate_id,)
            status = ReferenceStatus.AMBIGUOUS if len(candidates) > 1 else ReferenceStatus.UNRESOLVED
            self._references[index] = ReferenceRecord(
                current.reference_id, current.reference_cbit, candidates, status
            )
        elif event.predicate == "SELECT_REFERENCE":
            if event.fourth_role != "SELECTION" or not event.content:
                raise ValueError("SELECT_REFERENCE requires SELECTION CBit content")
            reference_id, relation, selected_id = _reference_payload(
                event.content, "SELECTS"
            )
            if relation != "SELECTS":
                raise ValueError("invalid selection payload")
            index = next((i for i, item in enumerate(self._references)
                          if item.reference_id == reference_id), None)
            if index is None:
                raise ValueError("selection for unknown reference")
            current = self._references[index]
            if current.status is ReferenceStatus.RESOLVED:
                raise ValueError("reference is already resolved")
            if selected_id not in current.candidate_event_ids:
                raise ValueError("selection must choose an existing candidate")
            self._references[index] = ReferenceRecord(
                current.reference_id, current.reference_cbit,
                current.candidate_event_ids, ReferenceStatus.RESOLVED,
                selected_id, event.event_id,
            )
        elif event.predicate == "CHANGE_TOPIC":
            for index, topic in enumerate(self._topics):
                if topic.active:
                    self._topics[index] = TopicRecord(
                        topic.topic_id, topic.source_event_id,
                        topic.declared_content, False,
                    )
            if event.content:
                self._topics.append(TopicRecord(
                    f"TOPIC_{len(self._topics) + 1}", event.event_id,
                    event.content, True,
                ))
        elif event.predicate == "ASK":
            self._questions.append(QuestionRecord(
                event.event_id, event.event_id, event.actor, event.content,
            ))
        elif event.predicate == "ANSWER":
            target = event.related_event_id
            if target is not None:
                for index, question in enumerate(self._questions):
                    if question.source_event_id == target and question.status is QuestionStatus.OPEN:
                        self._questions[index] = QuestionRecord(
                            question.question_id, question.source_event_id,
                            question.asker, question.content, QuestionStatus.ANSWERED,
                            event.event_id,
                        )
                        break
        elif event.predicate in {"CORRECT", "DISAGREE", "AGREE", "RETRACT"}:
            self._positions.append(PositionRecord(
                event.event_id, event.predicate, event.actor,
                event.content, event.related_event_id,
            ))
        elif event.predicate in {"PROMISE", "OFFER"}:
            self._commitments.append(CommitmentRecord(
                event.event_id, event.event_id, event.actor,
                event.predicate, event.content,
            ))
        return self.snapshot()

    def register_reference(
        self, reference_id: str, reference_cbit: str,
        candidate_event_ids: tuple[str, ...] = ()
    ) -> ReferenceRecord:
        if not isinstance(reference_id, str) or not reference_id.strip():
            raise ValueError("reference_id must be a non-empty string")
        if not isinstance(reference_cbit, str) or not reference_cbit.strip():
            raise ValueError("reference_cbit must be a non-empty CBit string")
        parsed = parse_cbit_tuple(reference_cbit)
        if (
            parsed.extra_role is not None or parsed.modifier is not None
            or parsed.data is not None or parsed.frequency is not None
            or parsed.prevalence is not None
        ):
            raise ValueError("reference identity must be one simple CBit triple")
        if any(item.reference_id == reference_id for item in self._references):
            raise ValueError("reference_id already exists")
        candidates = tuple(dict.fromkeys(candidate_event_ids))
        if any(candidate not in self._events for candidate in candidates):
            raise ValueError("reference candidates must identify known events")
        status = (
            ReferenceStatus.AMBIGUOUS if len(candidates) > 1
            else ReferenceStatus.UNRESOLVED
        )
        record = ReferenceRecord(reference_id, reference_cbit, candidates, status)
        self._references.append(record)
        return record

    def resolve_reference(self, reference_id: str, event_id: str) -> ReferenceRecord:
        for index, item in enumerate(self._references):
            if item.reference_id == reference_id:
                if event_id not in item.candidate_event_ids:
                    raise ValueError("resolution must select an existing candidate")
                updated = ReferenceRecord(
                    item.reference_id, item.reference_cbit, item.candidate_event_ids,
                    ReferenceStatus.RESOLVED, event_id,
                )
                self._references[index] = updated
                return updated
        raise KeyError(reference_id)

    def record_commitment_outcome(
        self, commitment_id: str, outcome: CommitmentStatus, evidence_event_id: str
    ) -> CommitmentRecord:
        if not isinstance(outcome, CommitmentStatus) or outcome is CommitmentStatus.PENDING:
            raise ValueError("outcome must be FULFILLED or WITHDRAWN")
        if evidence_event_id not in self._events:
            raise ValueError("outcome requires a known evidence event")
        for index, item in enumerate(self._commitments):
            if item.commitment_id == commitment_id:
                if item.status is not CommitmentStatus.PENDING:
                    raise ValueError("commitment already has a terminal outcome")
                if evidence_event_id == item.source_event_id:
                    raise ValueError("commitment outcome needs separate later evidence")
                if self._applied.index(evidence_event_id) <= self._applied.index(item.source_event_id):
                    raise ValueError("commitment outcome evidence must follow the commitment")
                updated = CommitmentRecord(
                    item.commitment_id, item.source_event_id, item.actor,
                    item.kind, item.content, outcome, evidence_event_id,
                )
                self._commitments[index] = updated
                return updated
        raise KeyError(commitment_id)

    def snapshot(self) -> ConversationStateSnapshot:
        return ConversationStateSnapshot(
            tuple(self._topics), tuple(self._questions), tuple(self._positions),
            tuple(self._commitments), tuple(self._references), tuple(self._applied),
        )


def _reference_payload(content: str, expected_relation: str) -> tuple[str, str, str]:
    parsed = parse_cbit_tuple(content)
    if (
        parsed.extra_role is not None or parsed.modifier is not None
        or parsed.data is not None or parsed.frequency is not None
        or parsed.prevalence is not None
    ):
        raise ValueError("reference operation payload must be one simple CBit triple")
    if parsed.predicate != expected_relation:
        raise ValueError(f"reference operation requires {expected_relation}")
    return parsed.subject, parsed.predicate, parsed.object
