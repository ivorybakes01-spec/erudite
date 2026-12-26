"""Auditable teacher guidance kept separate from Eru's own conclusions.

Teacher input can redirect attention, pose questions, introduce candidate
concepts, or explain a correction. It never directly changes belief or truth
state. Eru records its own review separately, with provenance and evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from uuid import uuid4


class GuidanceKind(str, Enum):
    REDIRECT = "REDIRECT"
    QUESTION = "QUESTION"
    TEACH = "TEACH"
    CORRECT = "CORRECT"


class GuidanceReviewStatus(str, Enum):
    UNREVIEWED = "UNREVIEWED"
    INVESTIGATING = "INVESTIGATING"
    SUPPORTED_AS_HYPOTHESIS = "SUPPORTED_AS_HYPOTHESIS"
    CHALLENGED = "CHALLENGED"
    NOT_RELEVANT = "NOT_RELEVANT"
    NEEDS_MORE_EVIDENCE = "NEEDS_MORE_EVIDENCE"


@dataclass(frozen=True)
class TeacherGuidance:
    id: str
    environment_id: str
    kind: GuidanceKind
    content: str
    source: str
    teacher_id: str
    scope: str | None = None
    context: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class GuidanceReview:
    id: str
    guidance_id: str
    status: GuidanceReviewStatus
    rationale: str
    evidence_ids: tuple[str, ...]
    hypothesis_ids: tuple[str, ...]
    reviewer: str


class TeachingInterface:
    """Append-only exchange between a teacher and an independent learner.

    Reviews describe Eru's current treatment of guidance; they do not adjudicate
    truth. In particular, SUPPORTED_AS_HYPOTHESIS is not confirmation.
    """

    FORMAT = "eru.teaching-interface"
    VERSION = 1

    def __init__(self) -> None:
        self._guidance: dict[str, TeacherGuidance] = {}
        self._reviews: list[GuidanceReview] = []

    def submit(
        self,
        environment_id: str,
        kind: GuidanceKind | str,
        content: str,
        *,
        source: str = "human_teacher",
        teacher_id: str = "human",
        scope: str | None = None,
        context: dict[str, str] | None = None,
    ) -> TeacherGuidance:
        if not environment_id.strip() or not content.strip():
            raise ValueError("environment and guidance content must not be empty")
        if not source.strip() or not teacher_id.strip():
            raise ValueError("guidance source and teacher identity must not be empty")
        try:
            normalized_kind = GuidanceKind(kind)
        except ValueError as exc:
            raise ValueError("unsupported teacher guidance kind") from exc
        normalized_context = tuple(sorted((context or {}).items()))
        if any(not key.strip() or not value.strip() for key, value in normalized_context):
            raise ValueError("guidance context keys and values must not be empty")
        item = TeacherGuidance(
            str(uuid4()), environment_id, normalized_kind, content, source,
            teacher_id, scope, normalized_context,
        )
        self._guidance[item.id] = item
        return item

    def record_review(
        self,
        guidance_id: str,
        status: GuidanceReviewStatus | str,
        rationale: str,
        *,
        evidence_ids: tuple[str, ...] = (),
        hypothesis_ids: tuple[str, ...] = (),
        reviewer: str = "eru",
    ) -> GuidanceReview:
        if guidance_id not in self._guidance:
            raise KeyError(guidance_id)
        if not rationale.strip() or not reviewer.strip():
            raise ValueError("review rationale and reviewer must not be empty")
        try:
            normalized_status = GuidanceReviewStatus(status)
        except ValueError as exc:
            raise ValueError("unsupported guidance review status") from exc
        if any(not item.strip() for item in (*evidence_ids, *hypothesis_ids)):
            raise ValueError("evidence and hypothesis references must not be empty")
        review = GuidanceReview(
            str(uuid4()), guidance_id, normalized_status, rationale,
            tuple(evidence_ids), tuple(hypothesis_ids), reviewer,
        )
        self._reviews.append(review)
        return review

    def guidance(self, guidance_id: str) -> TeacherGuidance:
        return self._guidance[guidance_id]

    def all_guidance(self, *, environment_id: str | None = None) -> tuple[TeacherGuidance, ...]:
        items = tuple(self._guidance.values())
        if environment_id is not None:
            items = tuple(item for item in items if item.environment_id == environment_id)
        return items

    def reviews(self, guidance_id: str | None = None) -> tuple[GuidanceReview, ...]:
        items = tuple(self._reviews)
        if guidance_id is not None:
            items = tuple(item for item in items if item.guidance_id == guidance_id)
        return items

    def latest_review(self, guidance_id: str) -> GuidanceReview | None:
        return next(
            (item for item in reversed(self._reviews)
             if item.guidance_id == guidance_id),
            None,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "guidance": [
                {
                    "id": item.id, "environment_id": item.environment_id,
                    "kind": item.kind.value, "content": item.content,
                    "source": item.source, "teacher_id": item.teacher_id,
                    "scope": item.scope, "context": [list(pair) for pair in item.context],
                }
                for item in self._guidance.values()
            ],
            "reviews": [
                {
                    "id": item.id, "guidance_id": item.guidance_id,
                    "status": item.status.value, "rationale": item.rationale,
                    "evidence_ids": list(item.evidence_ids),
                    "hypothesis_ids": list(item.hypothesis_ids),
                    "reviewer": item.reviewer,
                }
                for item in self._reviews
            ],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "TeachingInterface":
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported teaching-interface snapshot")
        raw_guidance, raw_reviews = payload.get("guidance"), payload.get("reviews")
        if not isinstance(raw_guidance, list) or not isinstance(raw_reviews, list):
            raise TypeError("teaching-interface snapshot sections must be lists")
        result = cls()
        for raw in raw_guidance:
            if not isinstance(raw, dict):
                raise TypeError("guidance entries must be objects")
            item = TeacherGuidance(
                str(raw["id"]), str(raw["environment_id"]),
                GuidanceKind(str(raw["kind"])), str(raw["content"]),
                str(raw["source"]), str(raw["teacher_id"]),
                None if raw.get("scope") is None else str(raw["scope"]),
                tuple((str(pair[0]), str(pair[1])) for pair in raw.get("context", [])),
            )
            if item.id in result._guidance:
                raise ValueError("duplicate guidance ID")
            result._guidance[item.id] = item
        for raw in raw_reviews:
            if not isinstance(raw, dict):
                raise TypeError("guidance reviews must be objects")
            item = GuidanceReview(
                str(raw["id"]), str(raw["guidance_id"]),
                GuidanceReviewStatus(str(raw["status"])),
                str(raw["rationale"]),
                tuple(str(value) for value in raw.get("evidence_ids", [])),
                tuple(str(value) for value in raw.get("hypothesis_ids", [])),
                str(raw["reviewer"]),
            )
            if item.guidance_id not in result._guidance:
                raise ValueError("guidance review references missing guidance")
            if any(existing.id == item.id for existing in result._reviews):
                raise ValueError("duplicate guidance review ID")
            result._reviews.append(item)
        return result
