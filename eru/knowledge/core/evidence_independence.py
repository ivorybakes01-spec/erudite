"""Read-only assessment of evidence independence from explicit provenance.

This module never changes evidence, evidence weights, propositions, or knowledge
status. Missing provenance remains UNKNOWN; heuristics are never promoted into
confirmed lineage.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from itertools import combinations

from eru.knowledge.core.semantic_core import (
    Evidence,
    EvidenceId,
    EvidenceOriginId,
    EvidenceSourceId,
    EvidenceStance,
    ProvenanceEntityType,
    ProvenanceRelation,
    ProvenanceRelationKind,
    PropositionId,
    SemanticCore,
)


class EvidenceIndependenceOutcome(str, Enum):
    KNOWN_DEPENDENT = "KNOWN_DEPENDENT"
    INDEPENDENCE_SUPPORTED = "INDEPENDENCE_SUPPORTED"
    UNKNOWN = "UNKNOWN"
    PROVENANCE_CONFLICT = "PROVENANCE_CONFLICT"


@dataclass(frozen=True)
class EvidencePairAssessment:
    """Explainable result for one pair of evidence records."""

    evidence_ids: tuple[EvidenceId, EvidenceId]
    outcome: EvidenceIndependenceOutcome
    reasons: tuple[str, ...]
    provenance_relation_ids: tuple[str, ...] = ()
    possible_duplicate: bool = False


@dataclass(frozen=True)
class EvidenceSetAssessment:
    """Pairwise results and conservative summary for one proposition's evidence."""

    proposition_id: PropositionId
    outcome: EvidenceIndependenceOutcome
    evidence_count: int
    pair_assessments: tuple[EvidencePairAssessment, ...]
    known_dependent_groups: tuple[tuple[EvidenceId, ...], ...]
    unknown_pair_count: int
    independence_supported_pair_count: int
    provenance_conflict_pair_count: int


@dataclass(frozen=True)
class EvidenceStanceProfile:
    """Raw evidence volume and provenance findings for one stance.

    raw_confidence_sum is submission volume, not an independence-adjusted
    confidence score. Source labels are reported separately from stable IDs.
    """

    stance: EvidenceStance
    evidence_count: int
    raw_confidence_sum: Decimal
    provenance_adjusted_weight: Decimal
    confidence_aggregation_complete: bool
    aggregation_explanation: str
    distinct_source_labels: tuple[str, ...]
    stable_source_ids: tuple[EvidenceSourceId, ...]
    underlying_origin_ids: tuple[EvidenceOriginId, ...]
    pair_assessments: tuple[EvidencePairAssessment, ...]
    known_dependent_groups: tuple[tuple[EvidenceId, ...], ...]
    unknown_pair_count: int
    independence_supported_pair_count: int
    provenance_conflict_pair_count: int
    possible_duplicate_pair_count: int


@dataclass(frozen=True)
class EvidenceSupportProfile:
    """Separate raw support/challenge volume from provenance conclusions."""

    proposition_id: PropositionId
    supporting: EvidenceStanceProfile
    challenging: EvidenceStanceProfile


class EvidenceIndependenceAssessor:
    """Assess provenance without mutating the supplied SemanticCore."""

    def __init__(self, core: SemanticCore) -> None:
        if not isinstance(core, SemanticCore):
            raise TypeError("core must be a SemanticCore")
        self._core = core

    def assess_pair(
        self, first: Evidence, second: Evidence
    ) -> EvidencePairAssessment:
        if first.id == second.id:
            raise ValueError("independence assessment requires two distinct evidence records")
        if first.proposition_id != second.proposition_id:
            raise ValueError("evidence records must concern the same proposition")
        registered = {
            item.id: item
            for item in self._core.evidence_for(first.proposition_id)
        }
        if registered.get(first.id) != first or registered.get(second.id) != second:
            raise ValueError("both evidence records must be registered in this SemanticCore")

        relations = self._core.provenance_relations()
        dependent_ids, dependent_reasons = self._dependency_path(first, second, relations)
        independent_ids, independent_reasons = self._independence_assertions(
            first, second, relations
        )
        possible_ids, possible_reasons = self._possible_duplicate_assertions(
            first, second, relations
        )

        has_dependence = bool(dependent_reasons)
        if has_dependence and independent_ids:
            outcome = EvidenceIndependenceOutcome.PROVENANCE_CONFLICT
            reasons = (
                "Recorded provenance supports both dependence and independence.",
                *dependent_reasons,
                *independent_reasons,
            )
        elif has_dependence:
            outcome = EvidenceIndependenceOutcome.KNOWN_DEPENDENT
            reasons = tuple(dependent_reasons)
        elif independent_ids:
            outcome = EvidenceIndependenceOutcome.INDEPENDENCE_SUPPORTED
            reasons = tuple(independent_reasons)
        else:
            outcome = EvidenceIndependenceOutcome.UNKNOWN
            reasons = (
                "No explicit provenance establishes shared origin, derivation, or independence.",
            )

        if possible_ids:
            reasons = (*reasons, *possible_reasons)

        relation_ids = tuple(
            dict.fromkeys((*dependent_ids, *independent_ids, *possible_ids))
        )
        return EvidencePairAssessment(
            (first.id, second.id),
            outcome,
            tuple(reasons),
            relation_ids,
            bool(possible_ids),
        )

    def assess_proposition(
        self, proposition_id: PropositionId
    ) -> EvidenceSetAssessment:
        records = self._core.active_evidence_for(proposition_id)
        pairs = tuple(
            self.assess_pair(first, second)
            for first, second in combinations(records, 2)
        )
        outcomes = {item.outcome for item in pairs}
        if EvidenceIndependenceOutcome.PROVENANCE_CONFLICT in outcomes:
            overall = EvidenceIndependenceOutcome.PROVENANCE_CONFLICT
        elif pairs and outcomes == {EvidenceIndependenceOutcome.KNOWN_DEPENDENT}:
            overall = EvidenceIndependenceOutcome.KNOWN_DEPENDENT
        elif pairs and outcomes == {EvidenceIndependenceOutcome.INDEPENDENCE_SUPPORTED}:
            overall = EvidenceIndependenceOutcome.INDEPENDENCE_SUPPORTED
        else:
            overall = EvidenceIndependenceOutcome.UNKNOWN

        parent: dict[EvidenceId, EvidenceId] = {item.id: item.id for item in records}

        def find(item_id: EvidenceId) -> EvidenceId:
            while parent[item_id] != item_id:
                parent[item_id] = parent[parent[item_id]]
                item_id = parent[item_id]
            return item_id

        for pair in pairs:
            if pair.outcome is EvidenceIndependenceOutcome.KNOWN_DEPENDENT:
                left, right = pair.evidence_ids
                left_root, right_root = find(left), find(right)
                if left_root != right_root:
                    parent[right_root] = left_root

        groups: dict[EvidenceId, list[EvidenceId]] = {}
        for item in records:
            groups.setdefault(find(item.id), []).append(item.id)
        dependent_groups = tuple(
            tuple(group)
            for group in groups.values()
            if len(group) > 1
        )

        return EvidenceSetAssessment(
            proposition_id=proposition_id,
            outcome=overall,
            evidence_count=len(records),
            pair_assessments=pairs,
            known_dependent_groups=dependent_groups,
            unknown_pair_count=sum(
                item.outcome is EvidenceIndependenceOutcome.UNKNOWN for item in pairs
            ),
            independence_supported_pair_count=sum(
                item.outcome is EvidenceIndependenceOutcome.INDEPENDENCE_SUPPORTED
                for item in pairs
            ),
            provenance_conflict_pair_count=sum(
                item.outcome is EvidenceIndependenceOutcome.PROVENANCE_CONFLICT
                for item in pairs
            ),
        )


    def assess_support_profile(
        self, proposition_id: PropositionId
    ) -> EvidenceSupportProfile:
        """Summarize raw evidence volume separately for support and challenge.

        This is deliberately descriptive: it does not convert unknown
        provenance into independence, dependence, or a truth decision.
        """
        records = self._core.active_evidence_for(proposition_id)

        def build_stance_profile(stance: EvidenceStance) -> EvidenceStanceProfile:
            selected = tuple(item for item in records if item.stance is stance)
            pairs = tuple(
                self.assess_pair(first, second)
                for first, second in combinations(selected, 2)
            )

            parent: dict[EvidenceId, EvidenceId] = {
                item.id: item.id for item in selected
            }

            def find(item_id: EvidenceId) -> EvidenceId:
                while parent[item_id] != item_id:
                    parent[item_id] = parent[parent[item_id]]
                    item_id = parent[item_id]
                return item_id

            for pair in pairs:
                if pair.outcome is EvidenceIndependenceOutcome.KNOWN_DEPENDENT:
                    left, right = pair.evidence_ids
                    left_root, right_root = find(left), find(right)
                    if left_root != right_root:
                        parent[right_root] = left_root

            groups: dict[EvidenceId, list[EvidenceId]] = {}
            for item in selected:
                groups.setdefault(find(item.id), []).append(item.id)

            pairwise_resolved = all(
                pair.outcome in {
                    EvidenceIndependenceOutcome.KNOWN_DEPENDENT,
                    EvidenceIndependenceOutcome.INDEPENDENCE_SUPPORTED,
                }
                and not pair.possible_duplicate
                for pair in pairs
            )
            confidence_by_id = {
                item.id: Decimal(str(item.confidence)) for item in selected
            }
            if pairwise_resolved:
                # A dependence-connected group contributes only its strongest
                # record. Distinct groups add only because every cross-pair has
                # explicit independence support (otherwise pairwise_resolved
                # would be false).
                adjusted_weight = sum(
                    (
                        max(confidence_by_id[item_id] for item_id in group)
                        for group in groups.values()
                    ),
                    Decimal(0),
                )
                aggregation_explanation = (
                    "All evidence pairs have resolved provenance. Each known-dependent "
                    "group contributes its strongest record; explicitly independent "
                    "groups may contribute additively."
                )
            else:
                # Unknown, conflicting, or possible-duplicate relationships
                # block additive corroboration. Keep only the strongest single
                # record as a conservative lower bound, while preserving raw
                # submission volume separately.
                adjusted_weight = max(confidence_by_id.values(), default=Decimal(0))
                aggregation_explanation = (
                    "At least one evidence pair has unknown, conflicting, or possible-duplicate "
                    "provenance. Additive corroboration is withheld; only the strongest "
                    "single record contributes to this conservative weight."
                )

            return EvidenceStanceProfile(
                stance=stance,
                evidence_count=len(selected),
                raw_confidence_sum=sum(
                    (Decimal(str(item.confidence)) for item in selected),
                    Decimal(0),
                ),
                provenance_adjusted_weight=adjusted_weight,
                confidence_aggregation_complete=pairwise_resolved,
                aggregation_explanation=aggregation_explanation,
                distinct_source_labels=tuple(
                    dict.fromkeys(item.source for item in selected)
                ),
                stable_source_ids=tuple(
                    dict.fromkeys(
                        item.source_id
                        for item in selected
                        if item.source_id is not None
                    )
                ),
                underlying_origin_ids=tuple(
                    dict.fromkeys(
                        item.underlying_origin_id
                        for item in selected
                        if item.underlying_origin_id is not None
                    )
                ),
                pair_assessments=pairs,
                known_dependent_groups=tuple(
                    tuple(group)
                    for group in groups.values()
                    if len(group) > 1
                ),
                unknown_pair_count=sum(
                    item.outcome is EvidenceIndependenceOutcome.UNKNOWN
                    for item in pairs
                ),
                independence_supported_pair_count=sum(
                    item.outcome is EvidenceIndependenceOutcome.INDEPENDENCE_SUPPORTED
                    for item in pairs
                ),
                provenance_conflict_pair_count=sum(
                    item.outcome is EvidenceIndependenceOutcome.PROVENANCE_CONFLICT
                    for item in pairs
                ),
                possible_duplicate_pair_count=sum(
                    item.possible_duplicate for item in pairs
                ),
            )

        return EvidenceSupportProfile(
            proposition_id=proposition_id,
            supporting=build_stance_profile(EvidenceStance.SUPPORTS),
            challenging=build_stance_profile(EvidenceStance.CHALLENGES),
        )

    @staticmethod
    def _record_entities(
        evidence: Evidence,
    ) -> set[tuple[ProvenanceEntityType, str]]:
        entities = {(ProvenanceEntityType.EVIDENCE, str(evidence.id))}
        if evidence.underlying_origin_id is not None:
            entities.add(
                (ProvenanceEntityType.ORIGIN, str(evidence.underlying_origin_id))
            )
        return entities

    @classmethod
    def _dependency_path(
        cls,
        first: Evidence,
        second: Evidence,
        relations: tuple[ProvenanceRelation, ...],
    ) -> tuple[tuple[str, ...], tuple[str, ...]]:
        first_entities = cls._record_entities(first)
        second_entities = cls._record_entities(second)
        graph: dict[tuple[ProvenanceEntityType, str], list[tuple[tuple[ProvenanceEntityType, str], str]]] = {}
        used: dict[str, ProvenanceRelation] = {}
        for relation in relations:
            if relation.relation not in {
                ProvenanceRelationKind.SAME_ORIGIN,
                ProvenanceRelationKind.DERIVED_FROM,
            }:
                continue
            left = (relation.subject_type, relation.subject_id)
            right = (relation.object_type, relation.object_id)
            # Dependence is symmetric for the pair assessment even though
            # DERIVED_FROM itself retains a direction in the stored record.
            graph.setdefault(left, []).append((right, str(relation.id)))
            graph.setdefault(right, []).append((left, str(relation.id)))
            used[str(relation.id)] = relation

        queue = [(node, ()) for node in first_entities]
        visited = set(first_entities)
        while queue:
            node, path = queue.pop(0)
            if node in second_entities:
                reasons = tuple(
                    f"{used[relation_id].relation.value}: {used[relation_id].basis}"
                    for relation_id in path
                )
                if not reasons:
                    reasons = ("Both records reference the same underlying origin ID.",)
                return path, reasons
            for neighbor, relation_id in graph.get(node, ()):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, (*path, relation_id)))
        return (), ()

    @classmethod
    def _independence_assertions(
        cls,
        first: Evidence,
        second: Evidence,
        relations: tuple[ProvenanceRelation, ...],
    ) -> tuple[tuple[str, ...], tuple[str, ...]]:
        first_entities = cls._record_entities(first)
        second_entities = cls._record_entities(second)
        ids: list[str] = []
        reasons: list[str] = []
        for relation in relations:
            if relation.relation is not ProvenanceRelationKind.INDEPENDENCE_SUPPORTED:
                continue
            left = (relation.subject_type, relation.subject_id)
            right = (relation.object_type, relation.object_id)
            if (left in first_entities and right in second_entities) or (
                right in first_entities and left in second_entities
            ):
                ids.append(str(relation.id))
                reasons.append(
                    f"INDEPENDENCE_SUPPORTED: {relation.basis} (recorded by {relation.recorded_by})."
                )
        return tuple(ids), tuple(reasons)

    @classmethod
    def _possible_duplicate_assertions(
        cls,
        first: Evidence,
        second: Evidence,
        relations: tuple[ProvenanceRelation, ...],
    ) -> tuple[tuple[str, ...], tuple[str, ...]]:
        first_entities = cls._record_entities(first)
        second_entities = cls._record_entities(second)
        ids: list[str] = []
        reasons: list[str] = []
        for relation in relations:
            if relation.relation is not ProvenanceRelationKind.POSSIBLE_DUPLICATE:
                continue
            left = (relation.subject_type, relation.subject_id)
            right = (relation.object_type, relation.object_id)
            if (left in first_entities and right in second_entities) or (
                right in first_entities and left in second_entities
            ):
                ids.append(str(relation.id))
                reasons.append(
                    f"POSSIBLE_DUPLICATE only: {relation.basis} (recorded by {relation.recorded_by}); this does not establish dependence."
                )
        return tuple(ids), tuple(reasons)
