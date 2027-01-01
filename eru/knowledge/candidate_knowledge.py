"""Read-only retrieval over validated, unadjudicated candidate knowledge.

Candidate records are available to reasoning as inspectable possibilities, not
as established world facts. This module never writes to SemanticCore and never
changes candidate lifecycle or truth status.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from eru.knowledge.candidate_corpus_validator import (
    CandidateCorpusValidationError,
    validate_candidate_pair,
)
from eru.knowledge.candidate_envelope import CandidateEnvelope
from eru.knowledge.graph.relations import (
    RELATIONS,
    implied_relations,
    is_inheritable,
    relation_metadata,
)


_ACTIVE_STATUSES = frozenset({"DRAFT", "CANDIDATE"})
_REVIEW_STATUS = "NEEDS_REVIEW"


@dataclass(frozen=True)
class CandidateKnowledgeRecord:
    candidate_id: str
    batch_id: str
    cbit: str
    subject: str
    predicate: str
    object: str
    lifecycle_status: str
    scope: str
    quantification: str
    polarity: str
    semantic_status: str
    context: str | None
    modality: str | None
    qualifiers: Mapping[str, Any]
    source_metadata: Mapping[str, Any]
    provenance_ids: tuple[str, ...]

    @property
    def epistemic_status(self) -> str:
        return "NOT_ADJUDICATED"

    @property
    def source_ids(self) -> tuple[str, ...]:
        value = self.source_metadata.get("source_id")
        return (value,) if isinstance(value, str) and value else ()


@dataclass(frozen=True)
class CandidateInference:
    """A derived possibility whose candidate premises remain explicit."""

    subject: str
    predicate: str
    object: str
    scope: str
    quantification: str
    context: str | None
    premise_candidate_ids: tuple[str, ...]
    provenance_ids: tuple[str, ...]
    rule: str
    epistemic_status: str = "INFERRED_NOT_ADJUDICATED"


class CandidateKnowledgeIndex:
    """Read-only index of candidate propositions for exact retrieval."""

    def __init__(self, records: tuple[CandidateKnowledgeRecord, ...]) -> None:
        ids = [record.candidate_id for record in records]
        if len(ids) != len(set(ids)):
            raise ValueError("candidate knowledge index contains duplicate candidate IDs")
        self._records = records
        self._by_id = {record.candidate_id: record for record in records}

    @property
    def records(self) -> tuple[CandidateKnowledgeRecord, ...]:
        return self._records

    @classmethod
    def from_directory(cls, candidate_root: str | Path) -> "CandidateKnowledgeIndex":
        """Load and core-validate every batch under knowledge/candidates."""
        root = Path(candidate_root)
        if not root.is_dir():
            raise FileNotFoundError(f"candidate knowledge directory not found: {root}")

        records: list[CandidateKnowledgeRecord] = []
        for batch_dir in sorted(path for path in root.iterdir() if path.is_dir()):
            candidate_path = batch_dir / "candidates.jsonl"
            envelope_path = batch_dir / "candidate_envelopes.jsonl"
            if not candidate_path.exists() and not envelope_path.exists():
                continue
            if not candidate_path.is_file() or not envelope_path.is_file():
                raise CandidateCorpusValidationError(
                    f"{batch_dir.name}: candidate and envelope files must both exist"
                )
            candidates = _read_jsonl(candidate_path)
            envelopes = _read_jsonl(envelope_path)
            if len(candidates) != len(envelopes):
                raise CandidateCorpusValidationError(
                    f"{batch_dir.name}: candidate/envelope counts differ"
                )
            envelope_by_id: dict[str, dict[str, Any]] = {}
            for envelope in envelopes:
                candidate_id = envelope.get("candidate_id")
                if not isinstance(candidate_id, str) or candidate_id in envelope_by_id:
                    raise CandidateCorpusValidationError(
                        f"{batch_dir.name}: missing or duplicate envelope candidate_id"
                    )
                envelope_by_id[candidate_id] = envelope

            candidate_ids: set[str] = set()
            for candidate in candidates:
                candidate_id = candidate.get("candidate_id")
                if not isinstance(candidate_id, str) or candidate_id in candidate_ids:
                    raise CandidateCorpusValidationError(
                        f"{batch_dir.name}: missing or duplicate candidate_id"
                    )
                candidate_ids.add(candidate_id)
                envelope_record = envelope_by_id.get(candidate_id)
                if envelope_record is None:
                    raise CandidateCorpusValidationError(
                        f"{candidate_id}: matching envelope is missing"
                    )
                subject, predicate, obj = validate_candidate_pair(candidate, envelope_record)
                envelope = CandidateEnvelope.from_dict(envelope_record)
                provenance_ids = candidate.get("provenance_ids", [])
                if not isinstance(provenance_ids, list) or not all(
                    isinstance(item, str) and item for item in provenance_ids
                ):
                    raise CandidateCorpusValidationError(
                        f"{candidate_id}: provenance_ids must be a list of non-empty strings"
                    )
                records.append(
                    CandidateKnowledgeRecord(
                        candidate_id=candidate_id,
                        batch_id=str(candidate.get("batch_id") or batch_dir.name),
                        cbit=envelope.cbit,
                        subject=subject,
                        predicate=predicate,
                        object=obj,
                        lifecycle_status=str(candidate.get("status")),
                        scope=envelope.scope.value,
                        quantification=envelope.quantification.value,
                        polarity=envelope.polarity.value,
                        semantic_status=envelope.semantic_status.value,
                        context=envelope.context,
                        modality=envelope.modality,
                        qualifiers=dict(envelope.qualifiers or {}),
                        source_metadata=dict(envelope.source_metadata or {}),
                        provenance_ids=tuple(provenance_ids),
                    )
                )
            if candidate_ids != set(envelope_by_id):
                raise CandidateCorpusValidationError(
                    f"{batch_dir.name}: unmatched candidate envelope IDs"
                )
        return cls(tuple(records))

    def get(self, candidate_id: str) -> CandidateKnowledgeRecord | None:
        return self._by_id.get(candidate_id)

    def query(
        self,
        *,
        subject: str | None = None,
        predicate: str | None = None,
        object: str | None = None,
        include_needs_review: bool = False,
    ) -> tuple[CandidateKnowledgeRecord, ...]:
        """Return exact structural matches without treating them as true."""
        allowed = _ACTIVE_STATUSES | ({_REVIEW_STATUS} if include_needs_review else set())
        normalized = {
            "subject": _normalize(subject),
            "predicate": _normalize(predicate),
            "object": _normalize(object),
        }
        return tuple(
            record
            for record in self._records
            if record.lifecycle_status in allowed
            and all(
                expected is None
                or (
                    getattr(record, field).casefold() == expected.casefold()
                    if field == "predicate"
                    else getattr(record, field) == expected
                )
                for field, expected in normalized.items()
            )
        )

    def infer_inheritable(
        self,
        *,
        subject: str,
        predicate: str,
        object: str,
        include_needs_review: bool = False,
    ) -> tuple[CandidateInference, ...]:
        """Apply only registered IS_A inheritance, without asserting conclusions.

        The two premises must have identical polarity, scope, quantification,
        context, and modality. Unknown/open predicates are never assigned
        inheritance behavior merely because they appear in the corpus.
        """
        normalized_subject = _normalize(subject)
        normalized_predicate = _normalize(predicate)
        normalized_object = _normalize(object)
        assert normalized_subject is not None
        assert normalized_predicate is not None
        assert normalized_object is not None
        if not is_inheritable(normalized_predicate):
            return ()

        memberships = self.query(
            subject=normalized_subject,
            predicate="IS_A",
            include_needs_review=include_needs_review,
        )
        results: list[CandidateInference] = []
        seen: set[tuple[str, str]] = set()
        for membership in memberships:
            properties = self.query(
                subject=membership.object,
                predicate=normalized_predicate,
                object=normalized_object,
                include_needs_review=include_needs_review,
            )
            for property_record in properties:
                if (
                    membership.polarity != property_record.polarity
                    or membership.polarity != "POSITIVE"
                    or membership.semantic_status != property_record.semantic_status
                    or membership.semantic_status != "ASSERTED"
                    or membership.scope != property_record.scope
                    or membership.quantification != property_record.quantification
                    or membership.context != property_record.context
                    or membership.modality != property_record.modality
                ):
                    continue
                pair = (membership.candidate_id, property_record.candidate_id)
                if pair in seen:
                    continue
                seen.add(pair)
                results.append(
                    CandidateInference(
                        subject=normalized_subject,
                        predicate=normalized_predicate,
                        object=normalized_object,
                        scope=membership.scope,
                        quantification=membership.quantification,
                        context=membership.context,
                        premise_candidate_ids=pair,
                        provenance_ids=(
                            membership.provenance_ids + property_record.provenance_ids
                        ),
                        rule="IS_A inheritance for registered inheritable predicate",
                    )
                )
        return tuple(results)

    def infer_transitive(
        self,
        *,
        subject: str,
        predicate: str,
        object: str,
        include_needs_review: bool = False,
    ) -> tuple[CandidateInference, ...]:
        """Apply an explicitly registered transitive predicate to two premises."""
        normalized_subject = _normalize(subject)
        normalized_predicate = _normalize(predicate)
        normalized_object = _normalize(object)
        assert normalized_subject is not None
        assert normalized_predicate is not None
        assert normalized_object is not None
        metadata = relation_metadata(normalized_predicate)
        if metadata is None or not metadata.transitive:
            return ()
        first_premises = self.query(
            subject=normalized_subject,
            predicate=normalized_predicate,
            include_needs_review=include_needs_review,
        )
        results: list[CandidateInference] = []
        for first in first_premises:
            second_premises = self.query(
                subject=first.object,
                predicate=normalized_predicate,
                object=normalized_object,
                include_needs_review=include_needs_review,
            )
            for second in second_premises:
                if not _compatible_candidate_frames(first, second):
                    continue
                results.append(
                    CandidateInference(
                        subject=normalized_subject,
                        predicate=normalized_predicate,
                        object=normalized_object,
                        scope=first.scope,
                        quantification=first.quantification,
                        context=first.context,
                        premise_candidate_ids=(first.candidate_id, second.candidate_id),
                        provenance_ids=first.provenance_ids + second.provenance_ids,
                        rule=f"{normalized_predicate} transitivity",
                    )
                )
        return tuple(results)

    def infer_registered_implications(
        self,
        *,
        subject: str,
        predicate: str,
        object: str,
        include_needs_review: bool = False,
    ) -> tuple[CandidateInference, ...]:
        """Apply only implication directions explicitly registered for predicates."""
        normalized_subject = _normalize(subject)
        normalized_predicate = _normalize(predicate)
        normalized_object = _normalize(object)
        assert normalized_subject is not None
        assert normalized_predicate is not None
        assert normalized_object is not None
        results: list[CandidateInference] = []
        for source_predicate in RELATIONS:
            if normalized_predicate not in implied_relations(source_predicate):
                continue
            for premise in self.query(
                subject=normalized_subject,
                predicate=source_predicate,
                object=normalized_object,
                include_needs_review=include_needs_review,
            ):
                if premise.polarity != "POSITIVE" or premise.semantic_status != "ASSERTED":
                    continue
                results.append(
                    CandidateInference(
                        subject=normalized_subject,
                        predicate=normalized_predicate,
                        object=normalized_object,
                        scope=premise.scope,
                        quantification=premise.quantification,
                        context=premise.context,
                        premise_candidate_ids=(premise.candidate_id,),
                        provenance_ids=premise.provenance_ids,
                        rule=f"{source_predicate} implies {normalized_predicate}",
                    )
                )
        return tuple(results)

    def explain(self, candidate_id: str) -> str:
        record = self._by_id.get(candidate_id)
        if record is None:
            return f"UNKNOWN: no candidate record {candidate_id!r}"
        lines = [
            f"CANDIDATE KNOWLEDGE: {record.cbit}",
            f"Lifecycle: {record.lifecycle_status}",
            f"Epistemic status: {record.epistemic_status}",
            f"Scope: {record.scope}; quantification: {record.quantification}",
            f"Context: {record.context or 'unspecified'}",
            f"Batch: {record.batch_id}",
            "Provenance IDs: " + (
                ", ".join(record.provenance_ids) if record.provenance_ids else "none recorded"
            ),
        ]
        if record.source_ids:
            lines.append("Source IDs: " + ", ".join(record.source_ids))
        source_url = record.source_metadata.get("source_url")
        if isinstance(source_url, str) and source_url:
            lines.append("Source URL: " + source_url)
        lines.append("This candidate is not an adjudicated or established world fact.")
        return "\n".join(lines)

    def summary(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for record in self._records:
            counts[record.lifecycle_status] = counts.get(record.lifecycle_status, 0) + 1
        return counts


def _compatible_candidate_frames(
    first: CandidateKnowledgeRecord,
    second: CandidateKnowledgeRecord,
) -> bool:
    return (
        first.polarity == second.polarity == "POSITIVE"
        and first.semantic_status == second.semantic_status == "ASSERTED"
        and first.scope == second.scope
        and first.quantification == second.quantification
        and first.context == second.context
        and first.modality == second.modality
    )


def _normalize(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = " ".join(value.strip().upper().split())
    if not normalized:
        raise ValueError("query fields must not be empty strings")
    return normalized


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise CandidateCorpusValidationError(
                f"{path}:{line_number}: invalid JSON: {exc}"
            ) from exc
        if not isinstance(value, dict):
            raise CandidateCorpusValidationError(
                f"{path}:{line_number}: record must be a JSON object"
            )
        records.append(value)
    return records
