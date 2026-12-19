"""Shared CBit application payload and proposition-view contracts."""

from __future__ import annotations

from dataclasses import dataclass

from eru.knowledge.core.semantic_core import (
    Evidence,
    FrequencyQualifier,
    KnowledgeStatus,
    PrevalenceQualifier,
    Proposition,
    PropositionAssessment,
    StructuredData,
)


@dataclass(frozen=True)
class CBitInput:
    """A simple, language-neutral CBit payload for application code."""

    subject: str
    predicate: str
    object: str
    extra_role: str | None = None
    extra_value: str | None = None
    modifier: str | None = None
    context: str | None = None
    extra_proposition: tuple[str, str, str] | None = None
    data: StructuredData | None = None
    frequency: FrequencyQualifier | None = None
    prevalence: PrevalenceQualifier | None = None

    def __post_init__(self) -> None:
        if not self.subject.strip() or not self.predicate.strip() or not self.object.strip():
            raise ValueError("subject, predicate, and object must not be empty")
        if self.extra_proposition is None:
            if (self.extra_role is None) != (self.extra_value is None):
                raise ValueError("extra_role and extra_value must be provided together")
        elif (
            self.extra_role is None
            or self.extra_value is not None
            or len(self.extra_proposition) != 3
            or any(not item.strip() for item in self.extra_proposition)
        ):
            raise ValueError(
                "a proposition fourth component needs a role and cannot be nested"
            )
        if self.data is not None and not isinstance(self.data, StructuredData):
            raise TypeError("data must be StructuredData")
        if self.frequency is not None and not isinstance(
            self.frequency, FrequencyQualifier
        ):
            raise TypeError("frequency must be a FrequencyQualifier")
        if self.prevalence is not None and not isinstance(
            self.prevalence, PrevalenceQualifier
        ):
            raise TypeError("prevalence must be a PrevalenceQualifier")


@dataclass(frozen=True)
class PropositionRecord:
    proposition: Proposition
    assessment: PropositionAssessment
    knowledge_status: KnowledgeStatus
    evidence: tuple[Evidence, ...]
