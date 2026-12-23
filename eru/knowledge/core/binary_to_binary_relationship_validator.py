"""Validate binary-to-binary co-occurrence on held-out entity bindings."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import Enum

from eru.knowledge.core.binary_to_binary_relationship_discoverer import (
    BinaryToBinaryPattern,
    BinaryToBinaryRelationshipDiscoverer,
    PairedRelationBinding,
    RelationBinding,
)
from eru.knowledge.core.hypotheses import HypothesisRegistry, HypothesisStatus
from eru.knowledge.core.semantic_core import ConceptId, SemanticCore


class BinaryToBinaryValidationStatus(str, Enum):
    MATCH = "MATCH"


@dataclass(frozen=True)
class BinaryToBinaryValidationCase:
    bindings: PairedRelationBinding
    status: BinaryToBinaryValidationStatus
    proposition_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class ExcludedBinaryToBinaryBinding:
    bindings: PairedRelationBinding
    reason: str


@dataclass(frozen=True)
class BinaryToBinaryValidation:
    hypothesis_id: str
    discovery_bindings: tuple[PairedRelationBinding, ...]
    discovery_evidence_ids: tuple[str, ...]
    cases: tuple[BinaryToBinaryValidationCase, ...]
    excluded_bindings: tuple[ExcludedBinaryToBinaryBinding, ...]

    @property
    def independent_validation_count(self) -> int:
        return len(self.cases)

    @property
    def match_count(self) -> int:
        return len(self.cases)


class BinaryToBinaryRelationshipValidator:
    """Check whether both explicitly supported relations recur on new bindings.

    This is positive replication only. A missing relation is excluded as
    unknown; this validator does not infer a mismatch from absence.
    """

    def __init__(
        self, core: SemanticCore, hypotheses: HypothesisRegistry
    ) -> None:
        self.core = core
        self.hypotheses = hypotheses
        self._discoverer = BinaryToBinaryRelationshipDiscoverer(core, hypotheses)

    def validate(
        self,
        pattern: BinaryToBinaryPattern,
        validation_bindings: Iterable[
            tuple[
                Mapping[str, ConceptId | str] | Iterable[tuple[str, ConceptId | str]],
                Mapping[str, ConceptId | str] | Iterable[tuple[str, ConceptId | str]],
            ]
        ],
    ) -> BinaryToBinaryValidation:
        if not isinstance(pattern, BinaryToBinaryPattern):
            raise TypeError("pattern must be a BinaryToBinaryPattern")
        if not pattern.hypotheses:
            raise ValueError("binary-to-binary pattern has no registered hypothesis")
        hypothesis = self.hypotheses.get(pattern.hypotheses[0].id)
        if hypothesis.target_kind != "BINARY_TO_BINARY_ASSOCIATION":
            raise ValueError("hypothesis is not a binary-to-binary association")
        if hypothesis.status in {
            HypothesisStatus.REJECTED,
            HypothesisStatus.SUPERSEDED,
        }:
            raise ValueError("rejected or superseded hypotheses cannot be validated")
        expected_target = self._discoverer._target_id(
            pattern.relation_a, pattern.relation_b, pattern.shared_role_mapping
        )
        expected_context = self._discoverer._context(
            pattern.relation_a, pattern.relation_b, pattern.shared_role_mapping
        )
        expected_interpretation = self._discoverer._interpretation(
            pattern.relation_a, pattern.relation_b, pattern.shared_role_mapping
        )
        if (
            hypothesis.target_id != expected_target
            or hypothesis.context != expected_context
            or hypothesis.interpretation != expected_interpretation
        ):
            raise ValueError("hypothesis does not match the supplied pattern")
        if pattern.independent_support_count < 2:
            raise ValueError(
                "pattern requires at least two independent discovery bindings"
            )

        requested = tuple(
            (
                self._normalize_binding(first),
                self._normalize_binding(second),
            )
            for first, second in validation_bindings
        )
        if len(requested) != len(set(requested)):
            raise ValueError("validation binding pairs must be unique")
        if len({item[0] for item in requested}) != len(requested):
            raise ValueError("a first-relation binding cannot be reused across validation examples")
        if len({item[1] for item in requested}) != len(requested):
            raise ValueError("a second-relation binding cannot be reused across validation examples")

        for first, second in requested:
            self._validate_roles(first, pattern.relation_a.roles)
            self._validate_roles(second, pattern.relation_b.roles)
            for _, concept_id in (*first, *second):
                if not self.core.has_concept(concept_id):
                    raise ValueError(f"unknown validation concept ID: {concept_id}")
            if not self._mapping_matches(
                first, second, pattern.shared_role_mapping
            ):
                raise ValueError(
                    "validation bindings do not share the pattern's named entity roles"
                )

        discovery_set = set(pattern.discovery_bindings)
        discovery_evidence = set(pattern.discovery_evidence_ids)
        relations, _ = self._discoverer._relation_collector._collect_relations()
        lookup = {
            (item.signature, item.bindings): item for item in relations
        }

        cases: list[BinaryToBinaryValidationCase] = []
        excluded: list[ExcludedBinaryToBinaryBinding] = []
        for pair in requested:
            if pair in discovery_set:
                excluded.append(ExcludedBinaryToBinaryBinding(
                    pair, "binding pair was part of the frozen discovery population"
                ))
                continue
            first = lookup.get((pattern.relation_a, pair[0]))
            second = lookup.get((pattern.relation_b, pair[1]))
            if first is None or second is None:
                missing = []
                if first is None:
                    missing.append(pattern.relation_a.predicate)
                if second is None:
                    missing.append(pattern.relation_b.predicate)
                excluded.append(ExcludedBinaryToBinaryBinding(
                    pair,
                    "no explicitly supported observation for relation(s): "
                    + ", ".join(missing),
                ))
                continue
            evidence_ids = set(first.evidence_ids) | set(second.evidence_ids)
            if evidence_ids & discovery_evidence:
                excluded.append(ExcludedBinaryToBinaryBinding(
                    pair, "validation evidence overlaps frozen discovery evidence"
                ))
                continue
            proposition_ids = tuple(sorted(
                {str(item) for item in first.proposition_ids}
                | {str(item) for item in second.proposition_ids}
            ))
            cases.append(BinaryToBinaryValidationCase(
                pair,
                BinaryToBinaryValidationStatus.MATCH,
                proposition_ids,
                tuple(sorted(evidence_ids)),
            ))

        cases.sort(key=lambda item: self._pair_key(item.bindings))
        excluded.sort(key=lambda item: self._pair_key(item.bindings))
        return BinaryToBinaryValidation(
            hypothesis.id,
            tuple(sorted(discovery_set, key=self._pair_key)),
            tuple(sorted(discovery_evidence)),
            tuple(cases),
            tuple(excluded),
        )

    @staticmethod
    def _normalize_binding(
        value: Mapping[str, ConceptId | str] | Iterable[tuple[str, ConceptId | str]],
    ) -> RelationBinding:
        pairs = value.items() if isinstance(value, Mapping) else value
        normalized = tuple(sorted(
            ((str(role), ConceptId(str(concept_id))) for role, concept_id in pairs),
            key=lambda item: item[0],
        ))
        roles = [role for role, _ in normalized]
        if any(not role.strip() for role in roles):
            raise ValueError("binding roles must not be empty")
        if len(roles) != len(set(roles)):
            raise ValueError("binding roles must be unique")
        return normalized

    @staticmethod
    def _validate_roles(binding: RelationBinding, expected_roles: tuple[str, ...]):
        if tuple(role for role, _ in binding) != tuple(sorted(expected_roles)):
            raise ValueError("binding must contain exactly the relation's named roles")

    @staticmethod
    def _mapping_matches(first, second, mapping):
        first_values, second_values = dict(first), dict(second)
        return all(
            first_values[role_a] == second_values[role_b]
            for role_a, role_b in mapping
        )

    @staticmethod
    def _binding_key(binding):
        return tuple((role, str(entity)) for role, entity in binding)

    @classmethod
    def _pair_key(cls, pair: PairedRelationBinding):
        return cls._binding_key(pair[0]), cls._binding_key(pair[1])
