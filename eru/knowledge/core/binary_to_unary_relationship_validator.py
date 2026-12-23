"""Validate binary-to-unary associations on held-out role bindings.

Validation is observational replication. It does not change hypothesis status,
attach evidence to the hypothesis, or establish causation.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import Enum

from eru.knowledge.core.binary_to_unary_relationship_discoverer import (
    BinaryToUnaryPattern,
    BinaryToUnaryRelationshipDiscoverer,
)
from eru.knowledge.core.hypotheses import HypothesisRegistry, HypothesisStatus
from eru.knowledge.core.relationship_pattern_discoverer import (
    RelationshipPatternDiscoverer,
)
from eru.knowledge.core.semantic_core import ConceptId, Polarity, SemanticCore


class BinaryToUnaryValidationStatus(str, Enum):
    MATCH = "MATCH"
    MISMATCH = "MISMATCH"


@dataclass(frozen=True)
class BinaryToUnaryValidationCase:
    bindings: tuple[tuple[str, ConceptId], ...]
    endpoint_role: str
    expected_polarity: Polarity
    observed_polarity: Polarity
    status: BinaryToUnaryValidationStatus
    proposition_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class ExcludedBinaryToUnaryBinding:
    bindings: tuple[tuple[str, ConceptId], ...]
    reason: str


@dataclass(frozen=True)
class BinaryToUnaryValidation:
    hypothesis_id: str
    discovery_bindings: tuple[tuple[tuple[str, ConceptId], ...], ...]
    discovery_evidence_ids: tuple[str, ...]
    cases: tuple[BinaryToUnaryValidationCase, ...]
    excluded_bindings: tuple[ExcludedBinaryToUnaryBinding, ...]

    @property
    def independent_validation_count(self) -> int:
        return len(self.cases)

    @property
    def match_count(self) -> int:
        return sum(
            item.status is BinaryToUnaryValidationStatus.MATCH
            for item in self.cases
        )

    @property
    def mismatch_count(self) -> int:
        return sum(
            item.status is BinaryToUnaryValidationStatus.MISMATCH
            for item in self.cases
        )


class BinaryToUnaryRelationshipValidator:
    """Validate a pattern using explicitly selected, held-out entity bindings."""

    def __init__(
        self, core: SemanticCore, hypotheses: HypothesisRegistry
    ) -> None:
        self.core = core
        self.hypotheses = hypotheses
        self._discoverer = BinaryToUnaryRelationshipDiscoverer(core, hypotheses)
        self._property_discoverer = RelationshipPatternDiscoverer(core, hypotheses)

    def validate(
        self,
        pattern: BinaryToUnaryPattern,
        validation_bindings: Iterable[
            Mapping[str, ConceptId | str] | Iterable[tuple[str, ConceptId | str]]
        ],
    ) -> BinaryToUnaryValidation:
        if not isinstance(pattern, BinaryToUnaryPattern):
            raise TypeError("pattern must be a BinaryToUnaryPattern")
        if not pattern.hypotheses:
            raise ValueError("binary-to-unary pattern has no registered hypothesis")
        hypothesis = self.hypotheses.get(pattern.hypotheses[0].id)
        if hypothesis.target_kind != "BINARY_TO_UNARY_ASSOCIATION":
            raise ValueError("hypothesis is not a binary-to-unary association")
        if hypothesis.status in {
            HypothesisStatus.REJECTED,
            HypothesisStatus.SUPERSEDED,
        }:
            raise ValueError("rejected or superseded hypotheses cannot be validated")
        expected_target = self._discoverer._target_id(
            pattern.relation, pattern.property, pattern.endpoint_role
        )
        expected_context = self._discoverer._context(
            pattern.relation, pattern.property, pattern.endpoint_role
        )
        if (
            hypothesis.target_id != expected_target
            or hypothesis.context != expected_context
        ):
            raise ValueError("hypothesis does not match the supplied binary-to-unary pattern")
        if pattern.independent_support_count < 2:
            raise ValueError(
                "pattern requires at least two independent discovery bindings"
            )

        requested = tuple(self._normalize_binding(item) for item in validation_bindings)
        if len(requested) != len(set(requested)):
            raise ValueError("validation bindings must be unique")
        role_set = set(pattern.relation.roles)
        for binding in requested:
            if {role for role, _ in binding} != role_set:
                raise ValueError("each validation binding must contain exactly the relation's named roles")
            for _, concept_id in binding:
                if not self.core.has_concept(concept_id):
                    raise ValueError(f"unknown validation concept ID: {concept_id}")

        discovery_bindings = pattern.discovery_bindings
        discovery_binding_set = set(discovery_bindings)
        discovery_evidence_set = set(pattern.discovery_evidence_ids)

        relations, excluded_relations = self._discoverer._collect_relations()
        relation_lookup = {
            item.bindings: item for item in relations
            if item.signature == pattern.relation
        }
        properties, excluded_properties = self._property_discoverer._collect_observations()
        property_lookup = {}
        for item in properties:
            property_lookup.setdefault(item.subject_id, {})[item.signature] = item

        conflicting_relations = {
            item.bindings for item in excluded_relations
            if "opposing supported polarities" in item.reason
        }
        conflicting_properties = {
            (item.subject_id, item.signature)
            for item in excluded_properties
            if item.subject_id is not None
            and "opposing supported polarities" in item.reason
        }

        cases: list[BinaryToUnaryValidationCase] = []
        excluded: list[ExcludedBinaryToUnaryBinding] = []
        for binding in requested:
            if binding in discovery_binding_set:
                excluded.append(ExcludedBinaryToUnaryBinding(
                    binding, "binding was part of the frozen discovery population"
                ))
                continue
            relation = relation_lookup.get(binding)
            if relation is None:
                reason = (
                    "relation binding has conflicting supported polarities"
                    if binding in conflicting_relations
                    else "no explicitly supported positive relation observation"
                )
                excluded.append(ExcludedBinaryToUnaryBinding(binding, reason))
                continue

            endpoint_id = dict(binding)[pattern.endpoint_role]
            prop = property_lookup.get(endpoint_id, {}).get(pattern.property)
            if prop is None:
                reason = (
                    "endpoint property has conflicting supported polarities"
                    if (endpoint_id, pattern.property) in conflicting_properties
                    else "no explicitly supported endpoint property observation"
                )
                excluded.append(ExcludedBinaryToUnaryBinding(binding, reason))
                continue

            used_evidence = set(relation.evidence_ids) | set(prop.evidence_ids)
            if used_evidence & discovery_evidence_set:
                excluded.append(ExcludedBinaryToUnaryBinding(
                    binding, "validation evidence overlaps frozen discovery evidence"
                ))
                continue

            cases.append(BinaryToUnaryValidationCase(
                binding,
                pattern.endpoint_role,
                pattern.expected_polarity,
                prop.polarity,
                (
                    BinaryToUnaryValidationStatus.MATCH
                    if prop.polarity is pattern.expected_polarity
                    else BinaryToUnaryValidationStatus.MISMATCH
                ),
                tuple(sorted(
                    set(str(item) for item in relation.proposition_ids)
                    | set(str(item) for item in prop.proposition_ids)
                )),
                tuple(sorted(used_evidence)),
            ))

        cases.sort(key=lambda item: self._binding_key(item.bindings))
        excluded.sort(key=lambda item: self._binding_key(item.bindings))
        return BinaryToUnaryValidation(
            hypothesis.id,
            tuple(sorted(discovery_binding_set, key=self._binding_key)),
            tuple(sorted(discovery_evidence_set)),
            tuple(cases),
            tuple(excluded),
        )

    @staticmethod
    def _normalize_binding(
        value: Mapping[str, ConceptId | str] | Iterable[tuple[str, ConceptId | str]],
    ) -> tuple[tuple[str, ConceptId], ...]:
        pairs = value.items() if isinstance(value, Mapping) else value
        normalized = tuple(sorted(
            ((str(role), ConceptId(str(concept_id))) for role, concept_id in pairs),
            key=lambda item: item[0],
        ))
        roles = [role for role, _ in normalized]
        if any(not role.strip() for role in roles):
            raise ValueError("validation binding roles must not be empty")
        if len(roles) != len(set(roles)):
            raise ValueError("validation binding roles must be unique")
        return normalized

    @staticmethod
    def _binding_key(binding):
        return tuple((role, str(concept_id)) for role, concept_id in binding)
