"""Read-only structural and source-quality audit for Human Knowledge CBits.

Source reliability is assessed at publication identity level, independently of
concepts and claims. Unknown reliability stays explicitly unassessed; license
permission and publisher identity are not treated as evidence of truth.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from enum import Enum
import json
import sqlite3
from threading import RLock
from typing import Iterable
from uuid import uuid4

from eru.knowledge.core.human_knowledge import (
    HumanKnowledgeEntry,
    HumanKnowledgeSource,
    human_knowledge_sources,
    human_knowledge_v1,
    validate_human_knowledge,
)


class SourceReliabilityStatus(str, Enum):
    UNASSESSED = "UNASSESSED"
    REVIEWED = "REVIEWED"
    DISPUTED = "DISPUTED"


class SourceReliabilityLevel(str, Enum):
    NOT_ASSESSED = "NOT_ASSESSED"
    HIGH_CONFIDENCE_FOR_SCOPE = "HIGH_CONFIDENCE_FOR_SCOPE"
    MODERATE_CONFIDENCE_FOR_SCOPE = "MODERATE_CONFIDENCE_FOR_SCOPE"
    LIMITED_SCOPE = "LIMITED_SCOPE"
    DISPUTED = "DISPUTED"


@dataclass(frozen=True)
class SourceReliabilityAssessment:
    """A publication-level review record, never a property of a concept."""

    publisher: str
    publication: str
    source_ids: tuple[str, ...]
    status: SourceReliabilityStatus = SourceReliabilityStatus.UNASSESSED
    level: SourceReliabilityLevel = SourceReliabilityLevel.NOT_ASSESSED
    scope: tuple[str, ...] = ()
    basis: str = (
        "No independent content-reliability review has been recorded. "
        "License permission and publisher identity are tracked separately."
    )
    reviewed_by: str | None = None
    reviewed_on: str | None = None
    review_evidence_source_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if (
            not isinstance(self.publisher, str) or not self.publisher.strip()
            or not isinstance(self.publication, str) or not self.publication.strip()
        ):
            raise ValueError("source assessment needs a publisher and publication")
        if not isinstance(self.source_ids, tuple) or not self.source_ids:
            raise ValueError("source assessment needs exact source page IDs")
        if not all(isinstance(item, str) and item.strip() for item in self.source_ids):
            raise ValueError("source assessment page IDs must be non-empty text")
        if len(set(self.source_ids)) != len(self.source_ids):
            raise ValueError("source assessment page IDs must be unique")
        if not isinstance(self.status, SourceReliabilityStatus):
            raise TypeError("status must be a SourceReliabilityStatus")
        if not isinstance(self.level, SourceReliabilityLevel):
            raise TypeError("level must be a SourceReliabilityLevel")
        if not isinstance(self.scope, tuple) or not all(
            isinstance(item, str) and item.strip() for item in self.scope
        ):
            raise ValueError("assessment scope must be a tuple of non-empty labels")
        if not isinstance(self.basis, str) or not self.basis.strip():
            raise ValueError("assessment basis must be non-empty text")
        if not isinstance(self.review_evidence_source_ids, tuple):
            raise TypeError("review evidence source IDs must be a tuple")
        if not all(
            isinstance(item, str) and item.strip()
            for item in self.review_evidence_source_ids
        ):
            raise ValueError("review evidence source IDs must be non-empty text")
        if len(set(self.review_evidence_source_ids)) != len(self.review_evidence_source_ids):
            raise ValueError("review evidence source IDs must be unique")
        if self.status is SourceReliabilityStatus.UNASSESSED:
            if self.level is not SourceReliabilityLevel.NOT_ASSESSED:
                raise ValueError("unassessed source cannot have a reliability level")
            if self.scope or self.reviewed_by or self.reviewed_on or self.review_evidence_source_ids:
                raise ValueError("unassessed source cannot carry review metadata")
        else:
            if self.level is SourceReliabilityLevel.NOT_ASSESSED:
                raise ValueError("reviewed source needs an explicit scoped reliability level")
            if not self.scope:
                raise ValueError("reviewed source needs an explicit scope")
            if not isinstance(self.reviewed_by, str) or not self.reviewed_by.strip():
                raise ValueError("reviewed source needs a reviewer")
            if not isinstance(self.reviewed_on, str) or not self.reviewed_on.strip():
                raise ValueError("reviewed source needs a review date")
            try:
                date.fromisoformat(self.reviewed_on)
            except ValueError as error:
                raise ValueError("review date must be ISO YYYY-MM-DD") from error
            if self.status is SourceReliabilityStatus.DISPUTED:
                if self.level is not SourceReliabilityLevel.DISPUTED:
                    raise ValueError("disputed source must use DISPUTED reliability level")
            elif self.level is SourceReliabilityLevel.DISPUTED:
                raise ValueError("reviewed source cannot use DISPUTED level")
            if not self.review_evidence_source_ids:
                raise ValueError("reviewed source needs evidence references")
            if not set(self.review_evidence_source_ids).issubset(self.source_ids):
                raise ValueError("review evidence must reference pages in this publication")


@dataclass(frozen=True)
class HumanKnowledgeAuditFinding:
    code: str
    severity: str
    entry_ids: tuple[str, ...]
    context: str
    relation: str
    description: str


@dataclass(frozen=True)
class HumanKnowledgeAuditReport:
    entry_count: int
    source_page_count: int
    publication_count: int
    assessed_publication_count: int
    unassessed_publications: tuple[str, ...]
    findings: tuple[HumanKnowledgeAuditFinding, ...]
    catalog_errors: tuple[str, ...]

    @property
    def structurally_clean(self) -> bool:
        return not self.findings and not self.catalog_errors


# These relations are treated as directed and acyclic for this audit only.
# Predicates remain open vocabulary; all other relations are left untouched.
ACYCLIC_RELATIONS = frozenset({
    "BEFORE",
    "IS_A",
    "PART_OF",
    "IS_PART_OF",
    "CONTAINS",
})


def source_reliability_assessments(
    sources: Iterable[HumanKnowledgeSource] | None = None,
) -> tuple[SourceReliabilityAssessment, ...]:
    """Create one explicit UNASSESSED record per publication identity."""
    selected = tuple(human_knowledge_sources() if sources is None else sources)
    if not all(isinstance(item, HumanKnowledgeSource) for item in selected):
        raise TypeError("source reliability requires valid HumanKnowledgeSource records")
    grouped: dict[tuple[str, str], list[str]] = {}
    display: dict[tuple[str, str], tuple[str, str]] = {}
    for source in selected:
        key = (source.publisher.casefold(), source.publication.casefold())
        grouped.setdefault(key, []).append(source.id)
        display[key] = (source.publisher, source.publication)
    return tuple(
        SourceReliabilityAssessment(
            publisher=display[key][0],
            publication=display[key][1],
            source_ids=tuple(sorted(ids)),
        )
        for key, ids in sorted(grouped.items())
    )


def _strongly_connected_components(
    graph: dict[str, set[str]],
) -> tuple[tuple[str, ...], ...]:
    index = 0
    stack: list[str] = []
    on_stack: set[str] = set()
    indices: dict[str, int] = {}
    lowlinks: dict[str, int] = {}
    components: list[tuple[str, ...]] = []

    def visit(node: str) -> None:
        nonlocal index
        indices[node] = index
        lowlinks[node] = index
        index += 1
        stack.append(node)
        on_stack.add(node)

        for neighbour in sorted(graph.get(node, set())):
            if neighbour not in indices:
                visit(neighbour)
                lowlinks[node] = min(lowlinks[node], lowlinks[neighbour])
            elif neighbour in on_stack:
                lowlinks[node] = min(lowlinks[node], indices[neighbour])

        if lowlinks[node] == indices[node]:
            component: list[str] = []
            while True:
                member = stack.pop()
                on_stack.remove(member)
                component.append(member)
                if member == node:
                    break
            components.append(tuple(sorted(component)))

    for node in sorted(graph):
        if node not in indices:
            visit(node)
    return tuple(components)


def audit_human_knowledge(
    entries: Iterable[HumanKnowledgeEntry] | None = None,
    sources: Iterable[HumanKnowledgeSource] | None = None,
    assessments: Iterable[SourceReliabilityAssessment] | None = None,
) -> HumanKnowledgeAuditReport:
    """Return review findings without changing claims, evidence, or source data."""
    selected_entries = tuple(human_knowledge_v1() if entries is None else entries)
    selected_sources = tuple(human_knowledge_sources() if sources is None else sources)
    catalog_errors = list(validate_human_knowledge(selected_entries, selected_sources))
    valid_entries = tuple(item for item in selected_entries if isinstance(item, HumanKnowledgeEntry))
    valid_sources = tuple(item for item in selected_sources if isinstance(item, HumanKnowledgeSource))
    selected_assessments = tuple(
        source_reliability_assessments(valid_sources)
        if assessments is None else assessments
    )
    source_by_id = {item.id: item for item in valid_sources}
    publication_sources: dict[tuple[str, str], set[str]] = {}
    for item in valid_sources:
        key = (item.publisher.casefold(), item.publication.casefold())
        publication_sources.setdefault(key, set()).add(item.id)
    publication_keys = set(publication_sources)
    assessment_by_key: dict[tuple[str, str], SourceReliabilityAssessment] = {}
    assessment_errors: list[str] = []
    for assessment in selected_assessments:
        if not isinstance(assessment, SourceReliabilityAssessment):
            assessment_errors.append("all source reliability records must be SourceReliabilityAssessment")
            continue
        key = (assessment.publisher.casefold(), assessment.publication.casefold())
        if key in assessment_by_key:
            assessment_errors.append(
                f"duplicate source reliability assessment: {assessment.publisher} / {assessment.publication}"
            )
            continue
        assessment_by_key[key] = assessment
        if key not in publication_keys:
            assessment_errors.append(
                f"orphan source reliability assessment: {assessment.publisher} / {assessment.publication}"
            )
        assessment_page_ids = set(assessment.source_ids)
        expected_page_ids = publication_sources.get(key, set())
        if assessment_page_ids != expected_page_ids:
            assessment_errors.append(
                f"source assessment page set does not match publication pages: "
                f"{assessment.publisher} / {assessment.publication}"
            )
        for source_id in assessment.source_ids:
            source = source_by_id.get(source_id)
            if source is None:
                assessment_errors.append(f"assessment references unknown source page: {source_id}")
            elif (
                source.publisher.casefold(), source.publication.casefold()
            ) != key:
                assessment_errors.append(
                    f"assessment page belongs to another publication: {source_id}"
                )
    for key in sorted(publication_keys - set(assessment_by_key)):
        assessment_errors.append(
            f"missing source reliability assessment: {key[0]} / {key[1]}"
        )

    findings: list[HumanKnowledgeAuditFinding] = []
    relation_graphs: dict[tuple[str, str], dict[str, set[str]]] = {}
    relation_edges: dict[
        tuple[str, str, str, str], list[str]
    ] = {}
    for entry in valid_entries:
        subject = entry.cbit.subject.strip()
        predicate = entry.cbit.predicate.strip().upper()
        object_ = entry.cbit.object.strip()
        context = entry.cbit.context or ""
        if subject.casefold() == object_.casefold():
            findings.append(HumanKnowledgeAuditFinding(
                code="SELF_REFERENCE",
                severity="REVIEW",
                entry_ids=(entry.id,),
                context=context,
                relation=predicate,
                description=(
                    f"{subject} is related to itself through {predicate}; "
                    "this may be valid, but requires explicit review."
                ),
            ))
        if predicate in ACYCLIC_RELATIONS and subject.casefold() != object_.casefold():
            graph_subject = subject.casefold()
            graph_object = object_.casefold()
            graph_key = (context, predicate)
            graph = relation_graphs.setdefault(graph_key, {})
            graph.setdefault(graph_subject, set()).add(graph_object)
            graph.setdefault(graph_object, set())
            edge_key = (context, predicate, graph_subject, graph_object)
            relation_edges.setdefault(edge_key, []).append(entry.id)

    for (context, predicate), graph in sorted(relation_graphs.items()):
        for component in _strongly_connected_components(graph):
            is_self_loop = len(component) == 1 and component[0] in graph.get(component[0], set())
            if len(component) == 1 and not is_self_loop:
                continue
            component_set = set(component)
            entry_ids = sorted({
                entry_id
                for (edge_context, edge_predicate, subject, object_), ids in relation_edges.items()
                if edge_context == context
                and edge_predicate == predicate
                and subject in component_set
                and object_ in component_set
                for entry_id in ids
            })
            findings.append(HumanKnowledgeAuditFinding(
                code="DIRECTED_RELATION_CYCLE",
                severity="REVIEW",
                entry_ids=tuple(entry_ids),
                context=context,
                relation=predicate,
                description=(
                    f"{predicate} contains a directed cycle among "
                    f"{', '.join(component)} within the same context."
                ),
            ))

    assessed = {
        key for key, item in assessment_by_key.items()
        if item.status is not SourceReliabilityStatus.UNASSESSED
    }
    unassessed = tuple(sorted(
        f"{assessment.publisher} / {assessment.publication}"
        for assessment in selected_assessments
        if assessment.status is SourceReliabilityStatus.UNASSESSED
    ))
    return HumanKnowledgeAuditReport(
        entry_count=len(valid_entries),
        source_page_count=len(valid_sources),
        publication_count=len(publication_keys),
        assessed_publication_count=len(assessed),
        unassessed_publications=unassessed,
        findings=tuple(findings),
        catalog_errors=tuple(catalog_errors) + tuple(assessment_errors),
    )


class HumanKnowledgeSourceReliabilityLedger:
    """Append-only SQLite ledger, independent of proposition/concept records."""

    def __init__(
        self,
        database_path: str,
        *,
        sources: Iterable[HumanKnowledgeSource] | None = None,
    ) -> None:
        self._sources = tuple(human_knowledge_sources() if sources is None else sources)
        if not all(isinstance(item, HumanKnowledgeSource) for item in self._sources):
            raise TypeError("reliability ledger requires valid HumanKnowledgeSource records")
        self._publication_pages: dict[tuple[str, str], tuple[str, ...]] = {}
        display: dict[tuple[str, str], tuple[str, str]] = {}
        grouped: dict[tuple[str, str], list[str]] = {}
        for source in self._sources:
            key = (source.publisher.casefold(), source.publication.casefold())
            grouped.setdefault(key, []).append(source.id)
            display[key] = (source.publisher, source.publication)
        self._publication_pages = {
            key: tuple(sorted(ids)) for key, ids in grouped.items()
        }
        self._publication_display = display
        self._connection = sqlite3.connect(
            str(database_path), timeout=30.0, check_same_thread=False
        )
        self._connection.row_factory = sqlite3.Row
        self._lock = RLock()
        self._closed = False
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS human_knowledge_source_reliability (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                assessment_id TEXT NOT NULL UNIQUE,
                publisher TEXT NOT NULL,
                publication TEXT NOT NULL,
                source_ids_json TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('REVIEWED', 'DISPUTED')),
                level TEXT NOT NULL,
                scope_json TEXT NOT NULL,
                basis TEXT NOT NULL,
                reviewed_by TEXT NOT NULL,
                reviewed_on TEXT NOT NULL,
                review_evidence_source_ids_json TEXT NOT NULL,
                recorded_at TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_human_knowledge_source_reliability_identity
            ON human_knowledge_source_reliability(publisher, publication, sequence)
            """
        )
        self._connection.commit()

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("source reliability ledger is closed")

    def record_assessment(self, assessment: SourceReliabilityAssessment) -> str:
        """Append a reviewed/disputed assessment; existing history is never overwritten."""
        self._ensure_open()
        if not isinstance(assessment, SourceReliabilityAssessment):
            raise TypeError("assessment must be a SourceReliabilityAssessment")
        if assessment.status is SourceReliabilityStatus.UNASSESSED:
            raise ValueError("UNASSESSED is implicit and must not be written as a review")
        key = (assessment.publisher.casefold(), assessment.publication.casefold())
        expected_pages = self._publication_pages.get(key)
        if expected_pages is None:
            raise ValueError("assessment publication is not in the source catalog")
        if tuple(sorted(assessment.source_ids)) != expected_pages:
            raise ValueError("assessment must enumerate every exact page for its publication")
        assessment_id = uuid4().hex
        recorded_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        with self._lock:
            self._ensure_open()
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                self._connection.execute(
                    """
                    INSERT INTO human_knowledge_source_reliability (
                        assessment_id, publisher, publication, source_ids_json,
                        status, level, scope_json, basis, reviewed_by, reviewed_on,
                        review_evidence_source_ids_json, recorded_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        assessment_id,
                        assessment.publisher,
                        assessment.publication,
                        json.dumps(assessment.source_ids),
                        assessment.status.value,
                        assessment.level.value,
                        json.dumps(assessment.scope),
                        assessment.basis,
                        assessment.reviewed_by,
                        assessment.reviewed_on,
                        json.dumps(assessment.review_evidence_source_ids),
                        recorded_at,
                    ),
                )
                self._connection.commit()
            except Exception:
                self._connection.rollback()
                raise
        return assessment_id

    @staticmethod
    def _from_row(row: sqlite3.Row) -> SourceReliabilityAssessment:
        return SourceReliabilityAssessment(
            publisher=str(row["publisher"]),
            publication=str(row["publication"]),
            source_ids=tuple(json.loads(row["source_ids_json"])),
            status=SourceReliabilityStatus(str(row["status"])),
            level=SourceReliabilityLevel(str(row["level"])),
            scope=tuple(json.loads(row["scope_json"])),
            basis=str(row["basis"]),
            reviewed_by=str(row["reviewed_by"]),
            reviewed_on=str(row["reviewed_on"]),
            review_evidence_source_ids=tuple(
                json.loads(row["review_evidence_source_ids_json"])
            ),
        )

    def assessments(self) -> tuple[SourceReliabilityAssessment, ...]:
        """Return the latest review per publication, defaulting to UNASSESSED."""
        self._ensure_open()
        with self._lock:
            rows = self._connection.execute(
                """
                SELECT * FROM human_knowledge_source_reliability
                ORDER BY sequence ASC
                """
            ).fetchall()
        latest: dict[tuple[str, str], sqlite3.Row] = {}
        for row in rows:
            key = (str(row["publisher"]).casefold(), str(row["publication"]).casefold())
            latest[key] = row
        result: list[SourceReliabilityAssessment] = []
        for key in sorted(self._publication_pages):
            row = latest.get(key)
            if row is not None:
                result.append(self._from_row(row))
                continue
            publisher, publication = self._publication_display[key]
            result.append(SourceReliabilityAssessment(
                publisher=publisher,
                publication=publication,
                source_ids=self._publication_pages[key],
            ))
        return tuple(result)

    def history(
        self, publisher: str, publication: str
    ) -> tuple[SourceReliabilityAssessment, ...]:
        self._ensure_open()
        with self._lock:
            rows = self._connection.execute(
                """
                SELECT * FROM human_knowledge_source_reliability
                WHERE lower(publisher) = lower(?) AND lower(publication) = lower(?)
                ORDER BY sequence ASC
                """,
                (publisher, publication),
            ).fetchall()
        return tuple(self._from_row(row) for row in rows)

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._connection.close()
            self._closed = True

    def __enter__(self) -> "HumanKnowledgeSourceReliabilityLedger":
        self._ensure_open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
