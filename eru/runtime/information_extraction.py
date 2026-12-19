"""
information_extraction.py
-------------------------
Passage-level knowledge filtering above the temporary discourse context.

This module deliberately does not write to MemoryStore or KnowledgeGraph.
It classifies what a passage produced, so promotion policy can be tested
before permanent storage is involved.
"""

from __future__ import annotations

from dataclasses import dataclass

from eru.runtime.discourse import ContextualMeaning, WorkingContext
from eru.language.parser import Triple


EXTRACTABLE_DIRECT = "EXTRACTABLE_DIRECT"
EXTRACTABLE_CONTEXTUAL = "EXTRACTABLE_CONTEXTUAL"
UNRESOLVED = "UNRESOLVED"
DISCOURSE_ONLY = "DISCOURSE_ONLY"
UNSUPPORTED = "UNSUPPORTED"


@dataclass
class ExtractionCandidate:
    sentence_index: int
    sentence: str
    triple: Triple | None
    disposition: str
    reason: str

    @property
    def extractable(self) -> bool:
        return self.disposition in {
            EXTRACTABLE_DIRECT,
            EXTRACTABLE_CONTEXTUAL,
        }

    def explain(self) -> str:
        meaning = str(self.triple) if self.triple else "(none)"
        return (
            f"Sentence {self.sentence_index}: {self.disposition}\n"
            f"  Meaning: {meaning}\n"
            f"  Reason: {self.reason}"
        )


@dataclass
class ExtractionResult:
    candidates: list[ExtractionCandidate]
    context: WorkingContext

    @property
    def extractable(self) -> list[ExtractionCandidate]:
        return [candidate for candidate in self.candidates if candidate.extractable]

    def explain(self) -> str:
        return "\n\n".join(candidate.explain() for candidate in self.candidates)


class PassageExtractor:
    """Interpret a passage, then filter results without persisting them."""

    def extract(self, passage: str) -> ExtractionResult:
        context = WorkingContext()
        meanings = context.process(passage)
        candidates = [self._classify(meaning) for meaning in meanings]
        return ExtractionResult(candidates=candidates, context=context)

    @staticmethod
    def _classify(meaning: ContextualMeaning) -> ExtractionCandidate:
        if meaning.references and any(
            reference.status != "RESOLVED" for reference in meaning.references
        ):
            return ExtractionCandidate(
                meaning.sentence_index, meaning.sentence, None, UNRESOLVED,
                "reference resolution was ambiguous or unknown; no fact promotion",
            )
        if meaning.triple is not None:
            if meaning.references:
                return ExtractionCandidate(
                    meaning.sentence_index, meaning.sentence, meaning.triple,
                    EXTRACTABLE_CONTEXTUAL,
                    "structured meaning uses a resolved contextual reference",
                )
            return ExtractionCandidate(
                meaning.sentence_index, meaning.sentence, meaning.triple,
                EXTRACTABLE_DIRECT,
                "structured meaning has no unresolved reference",
            )
        if meaning.discourse_relation is not None:
            return ExtractionCandidate(
                meaning.sentence_index, meaning.sentence, None, DISCOURSE_ONLY,
                "discourse structure is temporary context, not a world fact",
            )
        return ExtractionCandidate(
            meaning.sentence_index, meaning.sentence, None, UNSUPPORTED,
            "current sentence understanding produced no promotable meaning",
        )
