"""Append-only, evidence-preserving reference-resolution ledger.

This module records candidate interpretations; it does not resolve language,
merge entities, or assert that a selected referent is objectively correct.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from uuid import uuid4


def _text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must not be empty")
    return value.strip()


def _optional_text(value: str | None, name: str) -> str | None:
    if value is not None and (not isinstance(value, str) or not value.strip()):
        raise ValueError(f"{name} must be non-empty when supplied")
    return None if value is None else value.strip()


def _unique(values: tuple[str, ...], name: str, *, allow_empty: bool = False) -> tuple[str, ...]:
    if not isinstance(values, tuple):
        raise TypeError(f"{name} must be a tuple")
    result = tuple(_text(value, name) for value in values)
    if not allow_empty and not result:
        raise ValueError(f"{name} must not be empty")
    if len(set(result)) != len(result):
        raise ValueError(f"{name} must be unique")
    return result


class CandidateOrigin(str, Enum):
    DISCOURSE_MENTION = "DISCOURSE_MENTION"
    PHYSICAL_SCENE = "PHYSICAL_SCENE"
    INTERACTIONAL_MEMORY = "INTERACTIONAL_MEMORY"
    PARTICIPANT_SUGGESTION = "PARTICIPANT_SUGGESTION"
    OTHER = "OTHER"


class EvidenceDirection(str, Enum):
    SUPPORTS = "SUPPORTS"
    WEAKENS = "WEAKENS"
    NONDISCRIMINATING = "NONDISCRIMINATING"


class EvidenceKind(str, Enum):
    DISCOURSE_RECENCY = "DISCOURSE_RECENCY"
    SYNTACTIC_COMPATIBILITY = "SYNTACTIC_COMPATIBILITY"
    SEMANTIC_COMPATIBILITY = "SEMANTIC_COMPATIBILITY"
    EVENT_ROLE_COMPATIBILITY = "EVENT_ROLE_COMPATIBILITY"
    PHYSICAL_SCENE = "PHYSICAL_SCENE"
    GESTURE_OR_GAZE = "GESTURE_OR_GAZE"
    INTERACTIONAL_HISTORY = "INTERACTIONAL_HISTORY"
    PARTICIPANT_REPORT = "PARTICIPANT_REPORT"
    EXPLICIT_CLARIFICATION = "EXPLICIT_CLARIFICATION"
    OTHER = "OTHER"


class EpistemicStatus(str, Enum):
    OBSERVED = "OBSERVED"
    REPORTED = "REPORTED"
    INFERRED = "INFERRED"
    ASSUMED = "ASSUMED"


class AssessmentStatus(str, Enum):
    UNRESOLVED = "UNRESOLVED"
    AMBIGUOUS = "AMBIGUOUS"
    PROVISIONAL = "PROVISIONAL"
    CLARIFICATION_REQUESTED = "CLARIFICATION_REQUESTED"
    CONFIRMED_BY_CONTEXT = "CONFIRMED_BY_CONTEXT"
    REJECTED_CANDIDATES = "REJECTED_CANDIDATES"


@dataclass(frozen=True)
class ReferenceEvent:
    id: str
    conversation_id: str
    context_id: str | None
    expression: str
    speaker_id: str
    addressee_ids: tuple[str, ...]
    anchor: str
    timestamp: str | None


@dataclass(frozen=True)
class Mention:
    id: str
    event_id: str
    content: str
    origin: CandidateOrigin
    anchor: str
    context_id: str | None


@dataclass(frozen=True)
class ReferentCandidate:
    id: str
    event_id: str
    mention_id: str | None
    origin: CandidateOrigin
    description: str


@dataclass(frozen=True)
class CandidateEvidence:
    id: str
    event_id: str
    candidate_id: str
    direction: EvidenceDirection
    kind: EvidenceKind
    epistemic_status: EpistemicStatus
    description: str
    source_anchor: str
    participant_id: str | None
    linked_evidence_id: str | None
    linked_proposition_id: str | None


@dataclass(frozen=True)
class ParticipantPerspective:
    id: str
    event_id: str
    participant_id: str
    candidate_id: str | None
    assessment: str
    source_anchor: str
    epistemic_status: EpistemicStatus


@dataclass(frozen=True)
class ReferenceAssessment:
    id: str
    event_id: str
    version: int
    status: AssessmentStatus
    candidate_ids: tuple[str, ...]
    selected_candidate_id: str | None
    rationale: str
    evidence_ids: tuple[str, ...]
    created_from_revision_id: str | None


@dataclass(frozen=True)
class AssessmentRevision:
    id: str
    event_id: str
    prior_assessment_id: str
    new_assessment_id: str
    trigger_evidence_ids: tuple[str, ...]
    reason: str


class ReferenceResolutionLedger:
    FORMAT = "eru.reference-resolution-ledger"
    VERSION = 1

    def __init__(self) -> None:
        self._events: dict[str, ReferenceEvent] = {}
        self._mentions: dict[str, Mention] = {}
        self._candidates: dict[str, ReferentCandidate] = {}
        self._evidence: dict[str, CandidateEvidence] = {}
        self._perspectives: dict[str, ParticipantPerspective] = {}
        self._assessments: dict[str, ReferenceAssessment] = {}
        self._revisions: dict[str, AssessmentRevision] = {}

    def record_event(self, conversation_id: str, expression: str, speaker_id: str,
                     *, anchor: str, context_id: str | None = None,
                     addressee_ids: tuple[str, ...] = (), timestamp: str | None = None) -> ReferenceEvent:
        record = ReferenceEvent(str(uuid4()), _text(conversation_id, "conversation ID"),
            _optional_text(context_id, "context ID"), _text(expression, "expression"),
            _text(speaker_id, "speaker ID"), _unique(addressee_ids, "addressee IDs", allow_empty=True),
            _text(anchor, "expression anchor"), _optional_text(timestamp, "timestamp"))
        self._events[record.id] = record
        return record

    def record_mention(self, event_id: str, content: str, origin: CandidateOrigin,
                       *, anchor: str, context_id: str | None = None) -> Mention:
        self._event(event_id)
        if not isinstance(origin, CandidateOrigin):
            raise TypeError("origin must be CandidateOrigin")
        record = Mention(str(uuid4()), event_id, _text(content, "mention content"),
                         origin, _text(anchor, "mention anchor"),
                         _optional_text(context_id, "context ID"))
        self._mentions[record.id] = record
        return record

    def record_candidate(self, event_id: str, description: str, origin: CandidateOrigin,
                         *, mention_id: str | None = None) -> ReferentCandidate:
        self._event(event_id)
        if not isinstance(origin, CandidateOrigin):
            raise TypeError("origin must be CandidateOrigin")
        if mention_id is not None:
            mention = self._mentions.get(_text(mention_id, "mention ID"))
            if mention is None or mention.event_id != event_id:
                raise ValueError("candidate mention must belong to the same reference event")
        record = ReferentCandidate(str(uuid4()), event_id, mention_id, origin,
                                   _text(description, "candidate description"))
        self._candidates[record.id] = record
        return record

    def record_evidence(self, event_id: str, candidate_id: str, direction: EvidenceDirection,
                        kind: EvidenceKind, epistemic_status: EpistemicStatus,
                        description: str, *, source_anchor: str,
                        participant_id: str | None = None,
                        linked_evidence_id: str | None = None,
                        linked_proposition_id: str | None = None) -> CandidateEvidence:
        self._event(event_id)
        candidate = self._candidates.get(_text(candidate_id, "candidate ID"))
        if candidate is None or candidate.event_id != event_id:
            raise ValueError("evidence candidate must belong to the same reference event")
        if not isinstance(direction, EvidenceDirection) or not isinstance(kind, EvidenceKind):
            raise TypeError("evidence direction and kind must use their enum types")
        if not isinstance(epistemic_status, EpistemicStatus):
            raise TypeError("epistemic status must use EpistemicStatus")
        record = CandidateEvidence(str(uuid4()), event_id, candidate_id, direction, kind,
            epistemic_status, _text(description, "evidence description"),
            _text(source_anchor, "evidence source anchor"),
            _optional_text(participant_id, "participant ID"),
            _optional_text(linked_evidence_id, "linked evidence ID"),
            _optional_text(linked_proposition_id, "linked proposition ID"))
        self._evidence[record.id] = record
        return record

    def record_perspective(self, event_id: str, participant_id: str, assessment: str,
                           *, source_anchor: str, epistemic_status: EpistemicStatus,
                           candidate_id: str | None = None) -> ParticipantPerspective:
        self._event(event_id)
        if candidate_id is not None:
            candidate = self._candidates.get(_text(candidate_id, "candidate ID"))
            if candidate is None or candidate.event_id != event_id:
                raise ValueError("perspective candidate must belong to the same event")
        if not isinstance(epistemic_status, EpistemicStatus):
            raise TypeError("epistemic status must use EpistemicStatus")
        record = ParticipantPerspective(str(uuid4()), event_id,
            _text(participant_id, "participant ID"), candidate_id,
            _text(assessment, "perspective assessment"),
            _text(source_anchor, "perspective source anchor"), epistemic_status)
        self._perspectives[record.id] = record
        return record

    def assess(self, event_id: str, status: AssessmentStatus, *,
               candidate_ids: tuple[str, ...] = (), selected_candidate_id: str | None = None,
               rationale: str, evidence_ids: tuple[str, ...] = (),
               created_from_revision_id: str | None = None) -> ReferenceAssessment:
        self._event(event_id)
        if not isinstance(status, AssessmentStatus):
            raise TypeError("status must be AssessmentStatus")
        candidates = _unique(candidate_ids, "candidate IDs", allow_empty=True)
        evidence = _unique(evidence_ids, "evidence IDs", allow_empty=True)
        for candidate_id in candidates:
            candidate = self._candidates.get(candidate_id)
            if candidate is None or candidate.event_id != event_id:
                raise ValueError("assessment candidate must belong to the same event")
        if selected_candidate_id is not None:
            if selected_candidate_id not in candidates:
                raise ValueError("selected candidate must be in assessment candidate IDs")
            if status not in (AssessmentStatus.PROVISIONAL, AssessmentStatus.CONFIRMED_BY_CONTEXT):
                raise ValueError("selected candidate requires a selecting assessment status")
            if not any(self._evidence[item].candidate_id == selected_candidate_id
                       and self._evidence[item].direction == EvidenceDirection.SUPPORTS
                       for item in evidence if item in self._evidence):
                raise ValueError("selected candidate requires linked supporting evidence")
        if status == AssessmentStatus.AMBIGUOUS and len(candidates) < 2:
            raise ValueError("ambiguous assessment requires at least two candidates")
        if status == AssessmentStatus.REJECTED_CANDIDATES and selected_candidate_id is not None:
            raise ValueError("rejected-candidates assessment cannot select a candidate")
        for evidence_id in evidence:
            item = self._evidence.get(evidence_id)
            if item is None or item.event_id != event_id:
                raise ValueError("assessment evidence must belong to the same reference event")
        if created_from_revision_id is not None:
            revision = self._revisions.get(created_from_revision_id)
            if revision is None or revision.event_id != event_id:
                raise ValueError("assessment revision link must belong to the same event")
        prior = [item for item in self._assessments.values() if item.event_id == event_id]
        record = ReferenceAssessment(str(uuid4()), event_id, len(prior) + 1, status,
            candidates, selected_candidate_id, _text(rationale, "assessment rationale"),
            evidence, created_from_revision_id)
        self._assessments[record.id] = record
        return record

    def revise(self, prior_assessment_id: str, status: AssessmentStatus, *,
               candidate_ids: tuple[str, ...] = (), selected_candidate_id: str | None = None,
               rationale: str, evidence_ids: tuple[str, ...],
               reason: str) -> tuple[ReferenceAssessment, AssessmentRevision]:
        prior = self._assessments.get(_text(prior_assessment_id, "prior assessment ID"))
        if prior is None:
            raise KeyError("unknown prior assessment")
        triggers = _unique(evidence_ids, "revision trigger evidence IDs")
        if any(item not in self._evidence or self._evidence[item].event_id != prior.event_id
               for item in triggers):
            raise ValueError("revision trigger evidence must belong to the same event")
        revision_id = str(uuid4())
        candidates = _unique(candidate_ids, "candidate IDs", allow_empty=True)
        for candidate_id in candidates:
            candidate = self._candidates.get(candidate_id)
            if candidate is None or candidate.event_id != prior.event_id:
                raise ValueError("assessment candidate must belong to the same reference event")
        if selected_candidate_id is not None:
            if selected_candidate_id not in candidates:
                raise ValueError("selected candidate must be in assessment candidate IDs")
            if status not in (AssessmentStatus.PROVISIONAL, AssessmentStatus.CONFIRMED_BY_CONTEXT):
                raise ValueError("selected candidate requires a selecting assessment status")
            if not any(self._evidence[item].candidate_id == selected_candidate_id
                       and self._evidence[item].direction == EvidenceDirection.SUPPORTS
                       for item in triggers):
                raise ValueError("selected candidate requires linked supporting evidence")
        if status == AssessmentStatus.AMBIGUOUS and len(candidates) < 2:
            raise ValueError("ambiguous assessment requires at least two candidates")
        new = ReferenceAssessment(str(uuid4()), prior.event_id, prior.version + 1,
            status, candidates, selected_candidate_id, _text(rationale, "assessment rationale"),
            triggers, revision_id)
        revision = AssessmentRevision(revision_id, prior.event_id, prior.id, new.id,
            triggers, _text(reason, "revision reason"))
        self._assessments[new.id] = new
        self._revisions[revision.id] = revision
        return new, revision

    def _event(self, event_id: str) -> ReferenceEvent:
        event = self._events.get(_text(event_id, "event ID"))
        if event is None:
            raise KeyError("unknown reference event")
        return event

    @property
    def events(self) -> tuple[ReferenceEvent, ...]:
        return tuple(self._events.values())

    @property
    def mentions(self) -> tuple[Mention, ...]:
        return tuple(self._mentions.values())

    @property
    def candidates(self) -> tuple[ReferentCandidate, ...]:
        return tuple(self._candidates.values())

    @property
    def evidence(self) -> tuple[CandidateEvidence, ...]:
        return tuple(self._evidence.values())

    @property
    def perspectives(self) -> tuple[ParticipantPerspective, ...]:
        return tuple(self._perspectives.values())

    @property
    def assessments(self) -> tuple[ReferenceAssessment, ...]:
        return tuple(self._assessments.values())

    @property
    def revisions(self) -> tuple[AssessmentRevision, ...]:
        return tuple(self._revisions.values())

    def validate(self) -> None:
        for item in self._mentions.values():
            if item.event_id not in self._events:
                raise ValueError("mention references unknown event")
        for item in self._candidates.values():
            if item.event_id not in self._events:
                raise ValueError("candidate references unknown event")
            if item.mention_id is not None and (
                item.mention_id not in self._mentions or self._mentions[item.mention_id].event_id != item.event_id
            ):
                raise ValueError("candidate references unknown or cross-event mention")
        for item in self._evidence.values():
            if item.event_id not in self._events or item.candidate_id not in self._candidates:
                raise ValueError("evidence references unknown event or candidate")
            if self._candidates[item.candidate_id].event_id != item.event_id:
                raise ValueError("evidence candidate/event mismatch")
        for item in self._perspectives.values():
            if item.event_id not in self._events:
                raise ValueError("perspective references unknown event")
            if item.candidate_id is not None and (
                item.candidate_id not in self._candidates or self._candidates[item.candidate_id].event_id != item.event_id
            ):
                raise ValueError("perspective references unknown or cross-event candidate")
        for item in self._assessments.values():
            if item.event_id not in self._events:
                raise ValueError("assessment references unknown event")
            if any(cid not in self._candidates or self._candidates[cid].event_id != item.event_id for cid in item.candidate_ids):
                raise ValueError("assessment references unknown or cross-event candidate")
            if any(eid not in self._evidence or self._evidence[eid].event_id != item.event_id for eid in item.evidence_ids):
                raise ValueError("assessment references unknown or cross-event evidence")
            if item.selected_candidate_id is not None:
                if item.selected_candidate_id not in item.candidate_ids:
                    raise ValueError("selected candidate is absent from assessment candidate set")
                if not any(self._evidence[eid].candidate_id == item.selected_candidate_id
                           and self._evidence[eid].direction == EvidenceDirection.SUPPORTS
                           for eid in item.evidence_ids):
                    raise ValueError("selected candidate has no linked supporting evidence")
        for item in self._revisions.values():
            prior, new = self._assessments.get(item.prior_assessment_id), self._assessments.get(item.new_assessment_id)
            if prior is None or new is None or prior.event_id != item.event_id or new.event_id != item.event_id:
                raise ValueError("revision references unknown or cross-event assessment")
            if new.created_from_revision_id != item.id:
                raise ValueError("revision and new assessment do not link reciprocally")
            if any(eid not in self._evidence or self._evidence[eid].event_id != item.event_id for eid in item.trigger_evidence_ids):
                raise ValueError("revision references unknown or cross-event evidence")

    def to_dict(self) -> dict[str, object]:
        self.validate()
        return {"format": self.FORMAT, "version": self.VERSION,
            **{name: [asdict(item) for item in getattr(self, name)] for name in
               ("events", "mentions", "candidates", "evidence", "perspectives", "assessments", "revisions")}}

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "ReferenceResolutionLedger":
        if not isinstance(payload, dict) or payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported reference-resolution snapshot")
        ledger = cls()
        schemas = {
            "events": (ReferenceEvent, {"addressee_ids": tuple}),
            "mentions": (Mention, {}),
            "candidates": (ReferentCandidate, {}),
            "evidence": (CandidateEvidence, {}),
            "perspectives": (ParticipantPerspective, {}),
            "assessments": (ReferenceAssessment, {"candidate_ids": tuple, "evidence_ids": tuple,
                "status": AssessmentStatus}),
            "revisions": (AssessmentRevision, {"trigger_evidence_ids": tuple}),
        }
        for name, (record_type, conversions) in schemas.items():
            records = payload.get(name)
            if not isinstance(records, list):
                raise TypeError(f"reference-resolution {name} must be a list")
            target = getattr(ledger, "_" + name)
            for raw in records:
                if not isinstance(raw, dict):
                    raise TypeError(f"reference-resolution {name} entries must be objects")
                values = dict(raw)
                for key, enum_type in (("origin", CandidateOrigin), ("direction", EvidenceDirection),
                    ("kind", EvidenceKind), ("epistemic_status", EpistemicStatus)):
                    if key in values:
                        values[key] = enum_type(values[key])
                for key, conversion in conversions.items():
                    if key in values:
                        values[key] = conversion(values[key])
                item = record_type(**values)
                if item.id in target:
                    raise ValueError("duplicate reference-resolution record ID")
                target[item.id] = item
        ledger.validate()
        return ledger
