"""Inspectable bias and evidence-coverage review.

Findings are review prompts grounded in supplied metadata. They are not proof
that a source or conclusion is biased, and this module does not infer protected
attributes or classify people.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class BiasFindingKind(str, Enum):
    MISSING_PROVENANCE = "MISSING_PROVENANCE"
    SOURCE_CONCENTRATION = "SOURCE_CONCENTRATION"
    COVERAGE_GAP = "COVERAGE_GAP"
    COMPETING_PERSPECTIVES_NOT_RECORDED = "COMPETING_PERSPECTIVES_NOT_RECORDED"
    ASSUMPTION_REQUIRES_REVIEW = "ASSUMPTION_REQUIRES_REVIEW"


@dataclass(frozen=True)
class BiasSource:
    id: str
    origin: str
    independence_group: str
    perspective: str | None = None
    population_scope: tuple[str, ...] = ()
    geography: str | None = None
    time_period: str | None = None
    method: str | None = None

    def __post_init__(self) -> None:
        for name in ("id", "origin", "independence_group"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty text")
        for name in ("perspective", "geography", "time_period", "method"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{name} must be non-empty text or None")
        if not isinstance(self.population_scope, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in self.population_scope
        ):
            raise ValueError("population_scope must contain non-empty text entries")


@dataclass(frozen=True)
class BiasAuditRequest:
    claim_ids: tuple[str, ...]
    sources: tuple[BiasSource, ...]
    target_populations: tuple[str, ...] = ()
    represented_populations: tuple[str, ...] = ()
    known_assumptions: tuple[str, ...] = ()
    competing_perspectives_considered: bool = False

    def __post_init__(self) -> None:
        for name in (
            "claim_ids", "target_populations", "represented_populations",
            "known_assumptions",
        ):
            values = tuple(getattr(self, name))
            if any(not isinstance(value, str) or not value.strip() for value in values):
                raise ValueError(f"{name} must contain non-empty strings")
            if len(values) != len(set(values)):
                raise ValueError(f"{name} must not contain duplicates")
            object.__setattr__(self, name, values)
        source_ids = [source.id for source in self.sources]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("source IDs must be unique")
        object.__setattr__(self, "sources", tuple(self.sources))


@dataclass(frozen=True)
class BiasFinding:
    kind: BiasFindingKind
    description: str
    basis: str
    affected_claim_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class BiasAuditReport:
    findings: tuple[BiasFinding, ...]
    source_count: int
    independent_source_groups: tuple[str, ...]
    represented_populations: tuple[str, ...]
    unrepresented_target_populations: tuple[str, ...]
    limitations: tuple[str, ...]

    @property
    def requires_review(self) -> bool:
        return bool(self.findings)


class BiasAuditor:
    """Identify metadata-visible review gaps without claiming bias is proven."""

    def audit(self, request: BiasAuditRequest) -> BiasAuditReport:
        findings: list[BiasFinding] = []
        groups = tuple(sorted({source.independence_group for source in request.sources}))
        if not request.sources:
            findings.append(BiasFinding(
                BiasFindingKind.MISSING_PROVENANCE,
                "No sources were supplied, so provenance cannot be inspected.",
                "The audit request contains zero source records.",
                request.claim_ids,
            ))
        elif len(groups) == 1:
            findings.append(BiasFinding(
                BiasFindingKind.SOURCE_CONCENTRATION,
                "All supplied sources belong to one declared independence group.",
                "Source independence_group metadata; this is a concentration warning, "
                "not proof that the sources agree or are biased.",
                request.claim_ids,
            ))

        missing = tuple(sorted(
            set(request.target_populations) - set(request.represented_populations)
        ))
        for population in missing:
            findings.append(BiasFinding(
                BiasFindingKind.COVERAGE_GAP,
                f"The target population {population!r} is not represented in the supplied coverage metadata.",
                "Difference between target_populations and represented_populations.",
                request.claim_ids,
            ))

        if request.sources and not request.competing_perspectives_considered:
            findings.append(BiasFinding(
                BiasFindingKind.COMPETING_PERSPECTIVES_NOT_RECORDED,
                "The request does not record whether competing perspectives were considered.",
                "competing_perspectives_considered=False; absence of a record is not proof "
                "that no alternative perspective exists.",
                request.claim_ids,
            ))

        for assumption in request.known_assumptions:
            findings.append(BiasFinding(
                BiasFindingKind.ASSUMPTION_REQUIRES_REVIEW,
                f"Documented assumption requires inspection: {assumption}",
                "The assumption was explicitly supplied by the caller; its validity is not judged here.",
                request.claim_ids,
            ))

        limitations = (
            "This audit only sees metadata supplied in the request.",
            "A missing coverage label does not prove that a population was excluded.",
            "A source concentration warning does not establish that a conclusion is false.",
            "The audit does not infer demographic attributes or determine a person's beliefs.",
        )
        return BiasAuditReport(
            tuple(findings), len(request.sources), groups,
            tuple(sorted(set(request.represented_populations))), missing, limitations,
        )
