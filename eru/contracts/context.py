"""Shared query and contextual-fact contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from eru.language.parser import Triple


@dataclass(frozen=True)
class InformationNeed:
    """A structured retrieval request with optional unknown slots."""

    subject: str | None = None
    relation: str | None = None
    obj: str | None = None
    fourth_component: str | None = None
    fourth_role: str | None = None
    modifier: str | None = None

    def as_triple(self) -> Triple | None:
        if self.subject is None or self.relation is None or self.obj is None:
            return None
        return Triple(
            self.subject,
            self.relation,
            self.obj,
            self.fourth_component,
            self.fourth_role if self.fourth_component is not None else None,
            self.modifier,
        )

    def explain(self) -> str:
        base = (
            f"subject={self.subject or '?'} "
            f"relation={self.relation or '?'} "
            f"object={self.obj or '?'}"
        )
        if not any(
            value is not None
            for value in (self.fourth_component, self.fourth_role, self.modifier)
        ):
            return base
        return (
            f"{base} fourth={self.fourth_role or '?'}:"
            f"{self.fourth_component or '?'} modifier={self.modifier or '?'}"
        )


@dataclass
class ContextFact:
    triple: Triple
    sentence: str
    sentence_index: int


@dataclass
class RelevanceEvidence:
    fact: ContextFact
    score: float
    reasons: list[str]

    def explain(self) -> str:
        return f"{self.fact.triple} [{self.score:.2f}] - " + "; ".join(self.reasons)


class ContextView(Protocol):
    """Operations retrieval and bounded inference require from a context."""

    facts: list[ContextFact]

    def retrieve_for_query(
        self,
        query: InformationNeed,
        limit: int | None = None,
    ) -> list[RelevanceEvidence]: ...
