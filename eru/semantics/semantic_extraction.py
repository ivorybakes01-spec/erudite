"""
semantic_extraction.py
-----------------------
Explicit boundary between semantic containment and knowledge assertion.

Nested content is inspectable but is not promoted by default. Callers must
explicitly request nested extraction.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from eru.language.parser import Triple
from eru.semantics.semantic import (
    Entity,
    Event,
    Negation,
    Proposition,
    SemanticPolarity,
    SemanticResult,
    SemanticStatus,
)


REPRESENTATION_ONLY = "REPRESENTATION_ONLY"
EXTRACTABLE_ASSERTION = "EXTRACTABLE_ASSERTION"
EXTRACTABLE_INFERENCE = "EXTRACTABLE_INFERENCE"
EXTRACTABLE_NEGATION = "EXTRACTABLE_NEGATION"
NOT_EXTRACTABLE = "NOT_EXTRACTABLE"


@dataclass(frozen=True)
class SemanticExtraction:
    meaning: Any
    triple: Triple | None
    disposition: str
    path: tuple[str, ...] = ()
    source: str = "direct"
    assertion_status: SemanticStatus | None = None
    speaker: Entity | None = None
    negative: bool = False


class SemanticExtractor:
    """Select semantic structures for explicit knowledge promotion."""

    def extract(
        self,
        meaning: Any | SemanticResult,
        *,
        include_nested: bool = False,
        allow_inferred: bool = False,
    ) -> tuple[SemanticExtraction, ...]:
        wrapper_status: SemanticStatus | None = None
        if isinstance(meaning, SemanticResult):
            wrapper_status = meaning.status
            meaning = meaning.meaning
        results = [
            self._classify(
                meaning,
                (),
                allow_inferred=allow_inferred,
                wrapper_status=wrapper_status,
            )
        ]
        if include_nested:
            results.extend(
                self._nested(
                    meaning,
                    (),
                    allow_inferred=allow_inferred,
                )
            )
        return tuple(result for result in results if result.triple is not None)

    def _nested(
        self,
        meaning: Any,
        path: tuple[str, ...],
        *,
        allow_inferred: bool,
        speaker: Entity | None = None,
    ) -> list[SemanticExtraction]:
        if isinstance(meaning, Negation):
            return [
                self._classify(
                    meaning.content,
                    path + ("content",),
                    allow_inferred=allow_inferred,
                    source="embedded",
                    speaker=speaker,
                    negative=True,
                )
            ]
        if isinstance(meaning, Event) and meaning.content is not None:
            content_path = path + ("content",)
            result = [
                self._classify(
                    meaning.content,
                    content_path,
                    allow_inferred=allow_inferred,
                    source="embedded",
                    speaker=meaning.actor,
                )
            ]
            result.extend(
                self._nested(
                    meaning.content,
                    content_path,
                    allow_inferred=allow_inferred,
                    speaker=meaning.actor,
                )
            )
            return result
        if isinstance(meaning, Proposition):
            result: list[SemanticExtraction] = []
            if isinstance(meaning.object, Proposition):
                result.append(
                    self._classify(
                        meaning.object,
                        path + ("object",),
                        allow_inferred=allow_inferred,
                        source="embedded",
                        speaker=speaker,
                    )
                )
                result.extend(
                    self._nested(
                        meaning.object,
                        path + ("object",),
                        allow_inferred=allow_inferred,
                        speaker=speaker,
                    )
                )
            if isinstance(meaning.subject, Proposition):
                result.append(
                    self._classify(
                        meaning.subject,
                        path + ("subject",),
                        allow_inferred=allow_inferred,
                        source="embedded",
                        speaker=speaker,
                    )
                )
                result.extend(
                    self._nested(
                        meaning.subject,
                        path + ("subject",),
                        allow_inferred=allow_inferred,
                        speaker=speaker,
                    )
                )
            return result
        return []

    @staticmethod
    def _classify(
        meaning: Any,
        path: tuple[str, ...],
        *,
        allow_inferred: bool = False,
        wrapper_status: SemanticStatus | None = None,
        source: str = "direct",
        speaker: Entity | None = None,
        negative: bool = False,
    ) -> SemanticExtraction:
        if isinstance(meaning, Negation):
            return SemanticExtractor._classify(
                meaning.content,
                path,
                allow_inferred=allow_inferred,
                wrapper_status=wrapper_status,
                source=source,
                speaker=speaker,
                negative=True,
            )
        if isinstance(meaning, Proposition):
            negative = negative or meaning.polarity is SemanticPolarity.NEGATIVE
            status = meaning.status
            blocked_wrapper_statuses = {
                SemanticStatus.UNKNOWN,
                SemanticStatus.AMBIGUOUS,
                SemanticStatus.INCOMPLETE,
            }
            if wrapper_status in blocked_wrapper_statuses:
                return SemanticExtraction(
                    meaning, None, NOT_EXTRACTABLE, path, source, status, speaker, negative
                )
            if status == SemanticStatus.ASSERTED:
                triple = SemanticExtractor._lower_simple_proposition(meaning)
                if triple is not None:
                    return SemanticExtraction(
                        meaning,
                        triple,
                        EXTRACTABLE_NEGATION if negative else EXTRACTABLE_ASSERTION,
                        path,
                        source,
                        status,
                        speaker,
                        negative,
                    )
            if status == SemanticStatus.INFERRED and allow_inferred:
                triple = SemanticExtractor._lower_simple_proposition(meaning)
                if triple is not None:
                    return SemanticExtraction(
                        meaning,
                        triple,
                        EXTRACTABLE_INFERENCE,
                        path,
                        source,
                        status,
                        speaker,
                        negative,
                    )
            return SemanticExtraction(
                meaning, None, NOT_EXTRACTABLE, path, source, status, speaker, negative
            )
        return SemanticExtraction(
            meaning, None, NOT_EXTRACTABLE, path, source, None, speaker, negative
        )

    @staticmethod
    def _lower_simple_proposition(proposition: Proposition) -> Triple | None:
        subject = proposition.subject
        obj = proposition.object
        if not isinstance(subject, (Entity, str)):
            return None
        if not isinstance(obj, (Entity, str)):
            return None
        subject_name = subject.name if isinstance(subject, Entity) else subject
        object_name = obj.name if isinstance(obj, Entity) else obj
        if not proposition.relation or not subject_name or not object_name:
            return None
        additional: list[tuple[str, str]] = []
        for role, value in proposition.additional_arguments:
            if not isinstance(value, (Entity, str)):
                return None
            name = value.name if isinstance(value, Entity) else value
            if not name:
                return None
            additional.append((role, name))
        fourth = next(
            ((role, value) for role, value in additional if role != "MODIFIER"),
            (None, None),
        )
        modifier = next(
            (value for role, value in additional if role == "MODIFIER"),
            None,
        )
        return Triple(
            subject_name,
            proposition.relation,
            object_name,
            fourth[1],
            fourth[0],
            modifier,
        )
