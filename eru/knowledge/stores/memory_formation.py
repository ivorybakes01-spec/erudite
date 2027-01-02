"""Transparent review gate for deciding whether an experience merits retention.

The policy does not decide what is true and never writes to a memory store.
It evaluates explicit signals supplied by the caller and returns an inspectable
recommendation. A separate explicit action is required to consolidate anything.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from eru.knowledge.stores.memory_core import MemoryDraft, MemoryOrigin


class RetentionRecommendation(str, Enum):
    WORKING_ONLY = "WORKING_ONLY"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    PERSISTENT_CANDIDATE = "PERSISTENT_CANDIDATE"


@dataclass(frozen=True)
class MemoryFormationAssessment:
    recommendation: RetentionRecommendation
    reasons: tuple[str, ...]
    signals: tuple[tuple[str, str], ...]


class MemoryFormationPolicy:
    """Deterministic, inspectable salience gate; never auto-consolidates."""

    def __init__(
        self,
        *,
        persistent_rehearsals: int = 3,
        review_rehearsals: int = 2,
        review_importance: float = 0.65,
        persistent_future_relevance: float = 0.75,
        persistent_consequence: float = 0.8,
        persistent_uniqueness: float = 0.65,
        persistent_source_quality: float = 0.65,
    ) -> None:
        if persistent_rehearsals < 1 or review_rehearsals < 1:
            raise ValueError("rehearsal thresholds must be positive")
        if review_rehearsals > persistent_rehearsals:
            raise ValueError("review threshold cannot exceed persistent threshold")
        for name, value in (
            ("review_importance", review_importance),
            ("persistent_future_relevance", persistent_future_relevance),
            ("persistent_consequence", persistent_consequence),
            ("persistent_uniqueness", persistent_uniqueness),
            ("persistent_source_quality", persistent_source_quality),
        ):
            if not 0.0 <= float(value) <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")
        self.persistent_rehearsals = persistent_rehearsals
        self.review_rehearsals = review_rehearsals
        self.review_importance = float(review_importance)
        self.persistent_future_relevance = float(persistent_future_relevance)
        self.persistent_consequence = float(persistent_consequence)
        self.persistent_uniqueness = float(persistent_uniqueness)
        self.persistent_source_quality = float(persistent_source_quality)

    def assess(
        self,
        draft: MemoryDraft,
        *,
        rehearsals: int = 0,
        explicitly_keep: bool = False,
        future_relevance: float = 0.0,
        consequence: float = 0.0,
        uniqueness: float = 0.5,
        source_quality: float = 0.5,
    ) -> MemoryFormationAssessment:
        from eru.knowledge.stores.memory_core import LongTermMemoryStore
        LongTermMemoryStore._validate_draft(draft)
        if isinstance(rehearsals, bool) or not isinstance(rehearsals, int) or rehearsals < 0:
            raise ValueError("rehearsals must be a non-negative integer")
        if not isinstance(explicitly_keep, bool):
            raise TypeError("explicitly_keep must be a boolean")
        for name, value in (("future_relevance", future_relevance), ("consequence", consequence),
                            ("uniqueness", uniqueness), ("source_quality", source_quality)):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"{name} must be a numeric signal")
            if not 0.0 <= float(value) <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")

        signals = (
            ("importance", f"{draft.importance:.2f}"),
            ("rehearsals", str(rehearsals)),
            ("explicitly_keep", str(bool(explicitly_keep))),
            ("future_relevance", f"{float(future_relevance):.2f}"),
            ("consequence", f"{float(consequence):.2f}"),
            ("uniqueness", f"{float(uniqueness):.2f}"),
            ("source_quality", f"{float(source_quality):.2f}"),
            ("origin", draft.origin.value),
        )
        reasons: list[str] = []
        if explicitly_keep:
            reasons.append("An explicit keep instruction was supplied.")
            recommendation = RetentionRecommendation.PERSISTENT_CANDIDATE
        elif (
            rehearsals >= self.persistent_rehearsals
            and future_relevance >= self.persistent_future_relevance
            and uniqueness >= self.persistent_uniqueness
            and source_quality >= self.persistent_source_quality
            and draft.importance >= self.review_importance
        ):
            reasons.extend((
                "The experience was repeatedly rehearsed.",
                "The supplied future-relevance signal meets the persistent threshold.",
                "The experience is sufficiently unique and its source-quality signal meets threshold.",
                "The importance rating meets the persistent review threshold.",
            ))
            recommendation = RetentionRecommendation.PERSISTENT_CANDIDATE
        elif (
            consequence >= self.persistent_consequence
            and draft.importance >= self.review_importance
            and source_quality >= self.persistent_source_quality
            and uniqueness >= self.persistent_uniqueness
        ):
            reasons.extend((
                "The supplied consequence signal is high.",
                "The draft's importance meets the review threshold.",
                "The supplied source-quality and uniqueness signals meet persistent thresholds.",
            ))
            recommendation = RetentionRecommendation.PERSISTENT_CANDIDATE
        elif (
            rehearsals >= self.review_rehearsals
            or (draft.origin is MemoryOrigin.USER_CONFIRMED
                and draft.importance >= self.review_importance)
            or (future_relevance >= 0.5 and draft.importance >= self.review_importance)
            or (uniqueness >= 0.5 and source_quality >= 0.5
                and draft.importance >= self.review_importance)
        ):
            reasons.append("At least one retention signal warrants deliberate review.")
            recommendation = RetentionRecommendation.REVIEW_REQUIRED
        else:
            reasons.append(
                "No explicit keep instruction or sufficiently strong retention signal was supplied."
            )
            recommendation = RetentionRecommendation.WORKING_ONLY

        reasons.append(
            "This recommendation does not change epistemic status or establish truth."
        )
        reasons.append("No memory is written or consolidated by this assessment.")
        return MemoryFormationAssessment(recommendation, tuple(reasons), signals)
