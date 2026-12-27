"""Validate general property associations against held-out concepts.

Validation is observational replication. It does not establish causation,
change hypothesis status, or attach validation evidence to the hypothesis.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from eru.knowledge.core.hypotheses import HypothesisRegistry, HypothesisStatus
from eru.knowledge.core.relationship_pattern_discoverer import (
    PropertyObservation,
    RelationshipPattern,
    RelationshipPatternDiscoverer,
)
from eru.knowledge.core.semantic_core import ConceptId, Polarity, SemanticCore


class RelationshipValidationStatus(str, Enum):
    MATCH = "MATCH"
    MISMATCH = "MISMATCH"


@dataclass(frozen=True)
class RelationshipValidationCase:
    """One held-out concept with an explicit observed consequent polarity."""

    subject_id: ConceptId
    expected_polarity: Polarity
    observed_polarity: Polarity
    status: RelationshipValidationStatus
    proposition_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class ExcludedRelationshipValidationSubject:
    subject_id: ConceptId
    reason: str


@dataclass(frozen=True)
class RelationshipPatternValidation:
    hypothesis_id: str
    discovery_subject_ids: tuple[ConceptId, ...]
    discovery_evidence_ids: tuple[str, ...]
    cases: tuple[RelationshipValidationCase, ...]
    excluded_subjects: tuple[ExcludedRelationshipValidationSubject, ...]

    @property
    def independent_validation_count(self) -> int:
        return len(self.cases)

    @property
    def match_count(self) -> int:
        return sum(
            item.status is RelationshipValidationStatus.MATCH
            for item in self.cases
        )

    @property
    def mismatch_count(self) -> int:
        return sum(
            item.status is RelationshipValidationStatus.MISMATCH
            for item in self.cases
        )


class RelationshipPatternValidator:
    """Test a discovered unary-property association on new concept identities.

    The discovery result carries frozen subject/evidence snapshots. Supplying
    later discovery output or re-running discovery cannot silently enlarge that
    boundary. Every validation concept must be explicitly selected by the caller.
    """

    def __init__(
        self, core: SemanticCore, hypotheses: HypothesisRegistry
    ) -> None:
        self.core = core
        self.hypotheses = hypotheses
        self._discoverer = RelationshipPatternDiscoverer(core, hypotheses)

    def search_counterexamples(
        self,
        pattern: RelationshipPattern,
    ) -> RelationshipPatternValidation:
        """Audit every currently known non-discovery concept for counterexamples.

        This searches only explicit, evidence-backed observations already stored
        in the semantic core. Missing properties remain excluded as unknown.
        The returned report includes both matches and mismatches; callers should
        inspect mismatch_count and excluded_subjects rather than treating an
        absence of counterexamples as proof of universality.
        """
        if not isinstance(pattern, RelationshipPattern):
            raise TypeError("pattern must be a RelationshipPattern")
        discovery_subjects = set(pattern.discovery_subject_ids)
        validation_subject_ids = tuple(
            concept.id
            for concept in self.core.concepts()
            if concept.id not in discovery_subjects
        )
        return self.validate(pattern, validation_subject_ids)

    def validate(
        self,
        pattern: RelationshipPattern,
        validation_subject_ids: Iterable[ConceptId | str],
        *,
        discovery_subject_ids: Iterable[ConceptId | str] | None = None,
        discovery_evidence_ids: Iterable[str] | None = None,
    ) -> RelationshipPatternValidation:
        if not isinstance(pattern, RelationshipPattern):
            raise TypeError("pattern must be a RelationshipPattern")
        if not pattern.hypotheses:
            raise ValueError("relationship pattern has no registered hypothesis")
        hypothesis_id = pattern.hypotheses[0].id
        hypothesis = self.hypotheses.get(hypothesis_id)
        if hypothesis.target_kind != "PROPERTY_ASSOCIATION":
            raise ValueError("hypothesis is not a property association")
        if hypothesis.status in {
            HypothesisStatus.REJECTED,
            HypothesisStatus.SUPERSEDED,
        }:
            raise ValueError("rejected or superseded hypotheses cannot be validated")
        expected_target = self._discoverer._target_id(
            pattern.antecedent, pattern.consequent
        )
        expected_context = self._discoverer._context(pattern.antecedent)
        if (
            hypothesis.target_id != expected_target
            or hypothesis.context != expected_context
        ):
            raise ValueError("hypothesis does not match the supplied relationship pattern")
        if pattern.independent_support_count < 2:
            raise ValueError(
                "relationship pattern requires at least two independent discovery examples"
            )

        requested = tuple(ConceptId(str(item)) for item in validation_subject_ids)
        if any(not str(item).strip() for item in requested):
            raise ValueError("validation subject IDs must not be empty")
        if len(requested) != len(set(requested)):
            raise ValueError("validation subject IDs must be unique")

        frozen_subjects = (
            pattern.discovery_subject_ids
            if discovery_subject_ids is None
            else tuple(ConceptId(str(item)) for item in discovery_subject_ids)
        )
        frozen_evidence = (
            pattern.discovery_evidence_ids
            if discovery_evidence_ids is None
            else tuple(str(item) for item in discovery_evidence_ids)
        )
        if len(frozen_subjects) != len(set(frozen_subjects)):
            raise ValueError("discovery subject IDs must be unique")
        if any(not str(item).strip() for item in frozen_evidence):
            raise ValueError("discovery evidence IDs must not be empty")
        if len(frozen_evidence) != len(set(frozen_evidence)):
            raise ValueError("discovery evidence IDs must be unique")
        discovery_subject_set = set(frozen_subjects)
        discovery_evidence_set = set(frozen_evidence)
        if not set(pattern.discovery_subject_ids).issubset(discovery_subject_set):
            raise ValueError("discovery subject overrides cannot remove frozen discovery subjects")
        if not set(pattern.discovery_evidence_ids).issubset(discovery_evidence_set):
            raise ValueError("discovery evidence overrides cannot remove frozen discovery evidence")

        observations, excluded_propositions = self._discoverer._collect_observations()
        by_subject: dict[ConceptId, dict[object, PropertyObservation]] = {}
        for observation in observations:
            by_subject.setdefault(observation.subject_id, {})[
                observation.signature
            ] = observation

        ambiguous_signatures = {
            (item.subject_id, item.signature)
            for item in excluded_propositions
            if item.subject_id is not None
            and "opposing supported polarities" in item.reason
        }

        cases: list[RelationshipValidationCase] = []
        excluded: list[ExcludedRelationshipValidationSubject] = []
        for subject_id in requested:
            if not self.core.has_concept(subject_id):
                raise ValueError(f"unknown validation subject ID: {subject_id}")
            if subject_id in discovery_subject_set:
                excluded.append(ExcludedRelationshipValidationSubject(
                    subject_id, "subject was part of the frozen discovery population"
                ))
                continue

            properties = by_subject.get(subject_id, {})
            antecedent = properties.get(pattern.antecedent)
            consequent = properties.get(pattern.consequent)
            if antecedent is None:
                reason = (
                    "antecedent has conflicting supported polarities"
                    if (subject_id, pattern.antecedent) in ambiguous_signatures
                    else "no explicitly supported positive antecedent observation"
                )
                excluded.append(ExcludedRelationshipValidationSubject(subject_id, reason))
                continue
            if antecedent.polarity is not Polarity.POSITIVE:
                excluded.append(ExcludedRelationshipValidationSubject(
                    subject_id, "antecedent is not explicitly positive"
                ))
                continue
            if consequent is None:
                reason = (
                    "consequent has conflicting supported polarities"
                    if (subject_id, pattern.consequent) in ambiguous_signatures
                    else "no explicitly supported consequent observation"
                )
                excluded.append(ExcludedRelationshipValidationSubject(subject_id, reason))
                continue

            used_evidence = set(antecedent.evidence_ids) | set(consequent.evidence_ids)
            if used_evidence & discovery_evidence_set:
                excluded.append(ExcludedRelationshipValidationSubject(
                    subject_id, "validation evidence overlaps the frozen discovery evidence"
                ))
                continue

            observed = consequent.polarity
            cases.append(RelationshipValidationCase(
                subject_id,
                pattern.expected_polarity,
                observed,
                (
                    RelationshipValidationStatus.MATCH
                    if observed is pattern.expected_polarity
                    else RelationshipValidationStatus.MISMATCH
                ),
                tuple(sorted(
                    set(antecedent.proposition_ids) | set(consequent.proposition_ids)
                )),
                tuple(sorted(used_evidence)),
            ))

        cases.sort(key=lambda item: str(item.subject_id))
        excluded.sort(key=lambda item: str(item.subject_id))
        return RelationshipPatternValidation(
            hypothesis.id,
            tuple(sorted(discovery_subject_set, key=str)),
            tuple(sorted(discovery_evidence_set)),
            tuple(cases),
            tuple(excluded),
        )
