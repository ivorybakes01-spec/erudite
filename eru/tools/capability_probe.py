"""Read-only capability measurements for the current language pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Iterable

from eru.contracts.context import InformationNeed
from eru.retrieval.indexed_candidates import IndexedCandidatePlanner
from eru.retrieval.knowledge_index import KnowledgeIndex
from eru.language.parser import Triple
from eru.retrieval.proof_evaluator import ProofEvaluator
from eru.retrieval.proof_retrieval import ProofPlanner
from eru.runtime.query_extraction import extract_information_need
from eru.semantics.semantic import (
    Question,
    SemanticResult,
    SemanticStatus,
    InputForm,
    classify_input_form,
    parse_semantic,
)
from eru.semantics.semantic_extraction import SemanticExtractor


class ProbeStage(str, Enum):
    LANGUAGE = "LANGUAGE"
    SEMANTIC = "SEMANTIC"
    EXTRACTION = "EXTRACTION"
    QUERY = "QUERY"
    KNOWLEDGE = "KNOWLEDGE"


class FailureCategory(str, Enum):
    WORKS = "WORKS"
    LANGUAGE_UNSUPPORTED = "LANGUAGE_UNSUPPORTED"
    AMBIGUOUS = "AMBIGUOUS"
    INCOMPLETE = "INCOMPLETE"
    SEMANTIC_EXTRACTION_BLOCKED = "SEMANTIC_EXTRACTION_BLOCKED"
    KNOWLEDGE_UNKNOWN = "KNOWLEDGE_UNKNOWN"
    NOT_QUERIED = "NOT_QUERIED"


@dataclass(frozen=True)
class ProbeRecord:
    text: str
    language_status: SemanticStatus
    semantic_type: str
    extraction_disposition: str | None
    knowledge_status: str | None
    stage: ProbeStage
    category: FailureCategory
    notes: str
    meaning: Any
    information_need: InformationNeed | None = None
    wrote_knowledge: bool = False
    unresolved: tuple[str, ...] = ()
    input_form: InputForm | None = None


@dataclass(frozen=True)
class CapabilityMeasurements:
    total: int
    structurally_classified: int
    fallback_classified: int
    semantic_structured: int
    semantically_understood: int
    unresolved_preserved: int
    extractable: int
    ambiguous: int
    unsupported: int

    @property
    def form_classified(self) -> int:
        """Compatibility total; structural and fallback counts remain separate."""
        return self.structurally_classified + self.fallback_classified

    def percentages(self) -> dict[str, float]:
        fields = (
            "structurally_classified", "fallback_classified",
            "semantic_structured", "semantically_understood",
            "unresolved_preserved",
            "extractable", "ambiguous", "unsupported",
        )
        if not self.total:
            return {field: 0.0 for field in fields}
        return {
            field: getattr(self, field) / self.total * 100
            for field in fields
        }


class _ReadOnlyIndex:
    def __init__(self, facts: Iterable[Triple]) -> None:
        self._index = KnowledgeIndex(facts)

    def lookup_with_stats(
        self,
        subject: str | None = None,
        relation: str | None = None,
        obj: str | None = None,
    ) -> tuple[tuple[Triple, ...], int]:
        return self._index.lookup_with_stats(subject, relation, obj)


class CapabilityProbe:
    """Observe parsing, extraction, and bounded knowledge queries."""

    def __init__(self, fixture: Iterable[Triple] = ()) -> None:
        self._facts = tuple(dict.fromkeys(fixture))
        self._index = _ReadOnlyIndex(self._facts)
        self._extractor = SemanticExtractor()
        self._proof_planner = ProofPlanner()
        self._candidate_planner = IndexedCandidatePlanner()
        self._evaluator = ProofEvaluator()

    def inspect(self, text: str) -> ProbeRecord:
        result = parse_semantic(text)
        input_form = classify_input_form(text)
        semantic_type = type(result.meaning).__name__
        if result.status != SemanticStatus.UNDERSTOOD:
            category = {
                SemanticStatus.AMBIGUOUS: FailureCategory.AMBIGUOUS,
                SemanticStatus.INCOMPLETE: FailureCategory.INCOMPLETE,
            }.get(result.status, FailureCategory.LANGUAGE_UNSUPPORTED)
            return ProbeRecord(
                text, result.status, semantic_type, None, None,
                ProbeStage.LANGUAGE, category,
                "Language did not produce a complete understood meaning.",
                result.meaning,
                input_form=input_form,
                unresolved=result.unresolved,
            )

        need = extract_information_need(result)
        if isinstance(result.meaning, Question):
            if need is None:
                return ProbeRecord(
                    text, result.status, semantic_type, None, None,
                    ProbeStage.QUERY, FailureCategory.LANGUAGE_UNSUPPORTED,
                    "Question meaning exists, but the query bridge cannot form an InformationNeed.",
                    result.meaning,
                    input_form=input_form,
                    unresolved=result.unresolved,
                )
            return self._query_record(text, result, need, input_form)

        extracted = self._extractor.extract(result)
        if not extracted:
            return ProbeRecord(
                text, result.status, semantic_type, None, None,
                ProbeStage.EXTRACTION,
                FailureCategory.SEMANTIC_EXTRACTION_BLOCKED,
                "Meaning was understood but did not cross the extraction boundary.",
                result.meaning,
                input_form=input_form,
                unresolved=result.unresolved,
            )
        extraction = extracted[0]
        return ProbeRecord(
            text, result.status, semantic_type, extraction.disposition, None,
            ProbeStage.EXTRACTION, FailureCategory.WORKS,
            "Meaning was understood and extraction produced a candidate without writing it.",
            result.meaning,
            input_form=input_form,
            unresolved=result.unresolved,
        )

    def _query_record(
        self,
        text: str,
        result: SemanticResult,
        need: InformationNeed,
        input_form: InputForm,
    ) -> ProbeRecord:
        plan = self._proof_planner.plan(need)
        candidates: set[Triple] = set()
        for requirement in plan.requirements:
            retrieval = self._candidate_planner.retrieve(
                requirement,
                self._index,
            )
            candidates.update(retrieval.candidates)
        proofs = self._evaluator.evaluate_all(
            plan.requirements,
            tuple(candidates),
        )
        knowledge_status = "SUPPORTED" if proofs else "UNKNOWN"
        category = (
            FailureCategory.WORKS
            if proofs
            else FailureCategory.KNOWLEDGE_UNKNOWN
        )
        notes = (
            "InformationNeed reached proof evaluation and a proof was found."
            if proofs
            else "InformationNeed reached proof evaluation, but no proof was found."
        )
        return ProbeRecord(
            text,
            result.status,
            type(result.meaning).__name__,
            None,
            knowledge_status,
            ProbeStage.KNOWLEDGE,
            category,
            notes,
            result.meaning,
            need,
            input_form=input_form,
            unresolved=result.unresolved,
        )

    def inspect_all(self, texts: Iterable[str]) -> tuple[ProbeRecord, ...]:
        return tuple(self.inspect(text) for text in texts)

    @staticmethod
    def measure(records: Iterable[ProbeRecord]) -> CapabilityMeasurements:
        records = tuple(records)
        unresolved_markers = {
            "unresolved_referent",
            "missing_actor",
            "missing_clause",
            "missing_main_clause",
            "unsupported_structure",
        }
        return CapabilityMeasurements(
            total=len(records),
            structurally_classified=sum(
                record.input_form is not None
                and record.input_form.classification == "STRUCTURALLY_CLASSIFIED"
                for record in records
            ),
            fallback_classified=sum(
                record.input_form is not None
                and record.input_form.classification == "FALLBACK_CLASSIFIED"
                for record in records
            ),
            semantic_structured=sum(
                record.language_status != SemanticStatus.UNKNOWN
                for record in records
            ),
            semantically_understood=sum(
                record.language_status in {
                    SemanticStatus.UNDERSTOOD,
                    SemanticStatus.ASSERTED,
                    SemanticStatus.INFERRED,
                }
                for record in records
            ),
            unresolved_preserved=sum(
                bool(unresolved_markers.intersection(record.unresolved))
                for record in records
            ),
            extractable=sum(
                record.extraction_disposition in {
                    "EXTRACTABLE_ASSERTION",
                    "EXTRACTABLE_INFERENCE",
                    "EXTRACTABLE_NEGATION",
                }
                for record in records
            ),
            ambiguous=sum(record.category == FailureCategory.AMBIGUOUS for record in records),
            unsupported=sum(
                record.category == FailureCategory.LANGUAGE_UNSUPPORTED
                for record in records
            ),
        )


DEFAULT_FIXTURE = (
    Triple("DOG", "IS_A", "ANIMAL"),
    Triple("ANIMAL", "CAN", "BREATHE"),
)

DEFAULT_INPUTS = (
    "A dog is an animal.",
    "Can a dog breathe?",
    "Can a dog teleport?",
    "The blue one.",
    "I saw her duck.",
    "John said that the dog cannot fly.",
    "Because the dog was hungry...",
    "Absolutely.",
    "Yeah, I guess.",
    "Not really.",
    "Next Tuesday.",
    "In five minutes.",
    "After lunch.",
    "That one.",
    "The other one.",
    "Over there.",
    "Wow.",
    "Huh?",
    "3.14",
    "x + 2",
)

HELD_OUT_INPUTS = {
    "responses": (
        "Certainly.",
        "I suppose so.",
        "I don't think so.",
        "I guess.",
        "Of course.",
    ),
    "temporal": (
        "Next Friday.",
        "In ten minutes.",
        "Before dinner.",
        "After the meeting.",
    ),
    "references": (
        "The green one.",
        "That thing.",
        "This one.",
        "The smaller one.",
    ),
    "symbolic": (
        "x - 7",
        "a = 3",
        "12.5",
    ),
}


def format_report(records: Iterable[ProbeRecord]) -> str:
    lines: list[str] = []
    for record in records:
        lines.append(
            f"{record.text!r}: "
            f"stage={record.stage.value}, "
            f"language={record.language_status.value}, "
            f"semantic={record.semantic_type}, "
            f"form={record.input_form.kind if record.input_form else '-'}, "
            f"knowledge={record.knowledge_status or '-'}, "
            f"category={record.category.value}; "
            f"{record.notes}"
        )
    return "\n".join(lines)


def format_measurements(measurements: CapabilityMeasurements) -> str:
    """Format separate boundary measurements without hiding fallback results."""
    return "\n".join(
        f"{name}={getattr(measurements, name)} "
        f"({measurements.percentages()[name]:.1f}%)"
        for name in (
            "structurally_classified",
            "fallback_classified",
            "semantic_structured",
            "semantically_understood",
            "unresolved_preserved",
            "extractable",
            "ambiguous",
            "unsupported",
        )
    )


if __name__ == "__main__":
    print(format_report(CapabilityProbe(DEFAULT_FIXTURE).inspect_all(DEFAULT_INPUTS)))
