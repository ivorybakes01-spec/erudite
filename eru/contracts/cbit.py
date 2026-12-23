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
        required_text = {
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.object,
        }
        for name, value in required_text.items():
            if not isinstance(value, str):
                raise TypeError(f"{name} must be a string")
            if not value.strip():
                raise ValueError(f"{name} must not be empty")

        optional_text = {
            "extra_role": self.extra_role,
            "extra_value": self.extra_value,
            "modifier": self.modifier,
            "context": self.context,
        }
        for name, value in optional_text.items():
            if value is not None and not isinstance(value, str):
                raise TypeError(f"{name} must be a string or None")

        if self.extra_proposition is None:
            if (self.extra_role is None) != (self.extra_value is None):
                raise ValueError("extra_role and extra_value must be provided together")
        else:
            if not isinstance(self.extra_proposition, tuple):
                raise TypeError("extra_proposition must be a tuple of three strings")
            if (
                self.extra_role is None
                or self.extra_value is not None
                or len(self.extra_proposition) != 3
            ):
                raise ValueError(
                    "a proposition fourth component needs a role and cannot be nested"
                )
            if any(not isinstance(item, str) for item in self.extra_proposition):
                raise TypeError("extra_proposition components must be strings")
            if any(not item.strip() for item in self.extra_proposition):
                raise ValueError("extra_proposition components must not be empty")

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
