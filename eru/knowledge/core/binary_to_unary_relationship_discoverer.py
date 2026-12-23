"""Discover associations from a binary relation to a unary property.

The relation's named argument roles define the entity bindings. A unary
property is associated with one explicitly named endpoint role; concrete
entity IDs are examples, never part of the generalized pattern. Discovery is
observational, evidence-backed, and provisional.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import permutations

from eru.knowledge.core.hypotheses import (
    HypothesisRegistry,
    HypothesisStatus,
    SemanticHypothesis,
)
from eru.knowledge.core.relationship_pattern_discoverer import (
    PropertyObservation,
    PropertySignature,
)
from eru.knowledge.core.semantic_core import (
    ConceptId,
    EvidenceStance,
    Polarity,
    PropositionAssessment,
    PropositionId,
    Quantification,
    Scope,
    SemanticCore,
)


@dataclass(frozen=True)
class BinaryRelationSignature:
    predicate: str
    roles: tuple[str, ...]
    scope: Scope
    quantification: Quantification
    context: str | None


@dataclass(frozen=True)
class BinaryRelationObservation:
    signature: BinaryRelationSignature
    bindings: tuple[tuple[str, ConceptId], ...]
    proposition_ids: tuple[PropositionId, ...]
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class ExcludedBinaryRelationProposition:
    proposition_id: PropositionId
    reason: str
    bindings: tuple[tuple[str, ConceptId], ...] = ()


@dataclass(frozen=True)
class ExcludedEndpointPropertyProposition:
    proposition_id: PropositionId
    reason: str
    subject_id: ConceptId | None = None
    signature: PropertySignature | None = None


@dataclass(frozen=True)
class BinaryToUnaryPattern:
    relation: BinaryRelationSignature
    property: PropertySignature
    endpoint_role: str
    expected_polarity: Polarity
    supporting_bindings: tuple[tuple[tuple[str, ConceptId], ...], ...]
    challenging_bindings: tuple[tuple[tuple[str, ConceptId], ...], ...]
    ambiguous_bindings: tuple[tuple[tuple[str, ConceptId], ...], ...]
    hypotheses: tuple[SemanticHypothesis, ...]
    discovery_bindings: tuple[tuple[tuple[str, ConceptId], ...], ...] = ()
    discovery_evidence_ids: tuple[str, ...] = ()

    @property
    def independent_support_count(self) -> int:
        return len(self.supporting_bindings)

    @property
    def independent_challenge_count(self) -> int:
        return len(self.challenging_bindings)


@dataclass(frozen=True)
class BinaryToUnaryDiscovery:
    relations: tuple[BinaryRelationObservation, ...]
    properties: tuple[PropertyObservation, ...]
    patterns: tuple[BinaryToUnaryPattern, ...]
    excluded_relations: tuple[ExcludedBinaryRelationProposition, ...]
    excluded_properties: tuple[ExcludedEndpointPropertyProposition, ...]


class BinaryToUnaryRelationshipDiscoverer:
    """Discover R(x, y) -> P(x) or R(x, y) -> P(y) observational patterns.

    A distinct ordered role binding is one independent example. Repeated
    propositions or evidence records for the same binding never inflate counts.
    Missing endpoint properties are unknown, not negative observations.
    """

    def __init__(
        self,
        core: SemanticCore,
        hypotheses: HypothesisRegistry,
        *,
        minimum_examples: int = 2,
    ) -> None:
        if (
            isinstance(minimum_examples, bool)
            or not isinstance(minimum_examples, int)
            or minimum_examples < 2
        ):
            raise ValueError("minimum_examples must be an integer of at least 2")
        self.core = core
        self.hypotheses = hypotheses
        self.minimum_examples = minimum_examples

    def discover(self) -> BinaryToUnaryDiscovery:
        relations, excluded_relations = self._collect_relations()
        properties, excluded_properties = self._collect_properties()
        property_by_subject: dict[
            ConceptId, dict[PropertySignature, PropertyObservation]
        ] = {}
        for item in properties:
            property_by_subject.setdefault(item.subject_id, {})[item.signature] = item

        patterns: list[BinaryToUnaryPattern] = []
        signatures = sorted(
            {item.signature for item in relations},
            key=self._relation_key,
        )
        property_signatures = sorted(
            {item.signature for item in properties},
            key=self._property_key,
        )

        for relation_signature in signatures:
            relation_samples = [
                item for item in relations if item.signature == relation_signature
            ]
            for endpoint_role in relation_signature.roles:
                for property_signature in property_signatures:
                    if not self._same_scope(relation_signature, property_signature):
                        continue
                    samples: list[
                        tuple[
                            tuple[tuple[str, ConceptId], ...],
                            PropertyObservation,
                        ]
                    ] = []
                    ambiguous: list[tuple[tuple[str, ConceptId], ...]] = []
                    for relation in relation_samples:
                        endpoint_id = dict(relation.bindings)[endpoint_role]
                        observation = property_by_subject.get(
                            endpoint_id, {}
                        ).get(property_signature)
                        if observation is not None:
                            samples.append((relation.bindings, observation))
                        elif (endpoint_id, property_signature) in {
                            (item.subject_id, item.signature)
                            for item in excluded_properties
                            if "opposing supported polarities" in item.reason
                        }:
                            ambiguous.append(relation.bindings)

                    if not samples:
                        continue
                    for expected in (Polarity.POSITIVE, Polarity.NEGATIVE):
                        supporting = tuple(sorted(
                            (
                                binding for binding, item in samples
                                if item.polarity is expected
                            ),
                            key=self._binding_key,
                        ))
                        challenging = tuple(sorted(
                            (
                                binding for binding, item in samples
                                if item.polarity is not expected
                            ),
                            key=self._binding_key,
                        ))
                        if len(supporting) < self.minimum_examples:
                            continue

                        target_id = self._target_id(
                            relation_signature, property_signature, endpoint_role
                        )
                        context = self._context(
                            relation_signature, property_signature, endpoint_role
                        )
                        interpretation = (
                            f"For explicitly observed {relation_signature.predicate!r} "
                            f"relations, the entity in role {endpoint_role!r} was "
                            f"observed to have property {property_signature.predicate!r} "
                            f"as {expected.value.lower()}."
                        )
                        existing = next(
                            (
                                item for item in self.hypotheses.all()
                                if item.target_kind == "BINARY_TO_UNARY_ASSOCIATION"
                                and item.target_id == target_id
                                and item.context == context
                                and item.interpretation == interpretation
                                and item.status not in {
                                    HypothesisStatus.REJECTED,
                                    HypothesisStatus.SUPERSEDED,
                                }
                            ),
                            None,
                        )
                        hypothesis = existing or self.hypotheses.propose(
                            "BINARY_TO_UNARY_ASSOCIATION",
                            target_id,
                            interpretation,
                            context=context,
                        )
                        sample_by_binding = {
                            binding: item for binding, item in samples
                        }
                        for binding in (*supporting, *challenging):
                            relation_observation = next(
                                item for item in relation_samples
                                if item.bindings == binding
                            )
                            for evidence_id in relation_observation.evidence_ids:
                                self.hypotheses.attach_evidence(
                                    hypothesis.id, evidence_id, supports=True
                                )
                            for evidence_id in sample_by_binding[binding].evidence_ids:
                                self.hypotheses.attach_evidence(
                                    hypothesis.id,
                                    evidence_id,
                                    supports=binding in supporting,
                                )

                        discovery_bindings = tuple(sorted(
                            (item.bindings for item in relation_samples),
                            key=self._binding_key,
                        ))
                        discovery_evidence = {
                            evidence_id
                            for relation in relation_samples
                            for evidence_id in relation.evidence_ids
                        }
                        endpoint_ids = {
                            dict(item.bindings)[endpoint_role]
                            for item in relation_samples
                        }
                        discovery_evidence.update(
                            evidence_id
                            for subject_id in endpoint_ids
                            for observation in (property_by_subject.get(subject_id, {}).get(property_signature),)
                            if observation is not None
                            for evidence_id in observation.evidence_ids
                        )
                        patterns.append(BinaryToUnaryPattern(
                            relation_signature,
                            property_signature,
                            endpoint_role,
                            expected,
                            supporting,
                            challenging,
                            tuple(sorted(set(ambiguous), key=self._binding_key)),
                            (self.hypotheses.get(hypothesis.id),),
                            discovery_bindings,
                            tuple(sorted(discovery_evidence)),
                        ))

        patterns.sort(key=lambda item: (
            self._relation_key(item.relation),
            item.endpoint_role,
            self._property_key(item.property),
            item.expected_polarity.value,
        ))
        return BinaryToUnaryDiscovery(
            relations,
            properties,
            tuple(patterns),
            excluded_relations,
            excluded_properties,
        )

    def _collect_relations(self):
        grouped: dict[
            tuple[BinaryRelationSignature, tuple[tuple[str, ConceptId], ...]],
            tuple[list[PropositionId], set[str]],
        ] = {}
        excluded: list[ExcludedBinaryRelationProposition] = []
        polarities: dict[
            tuple[BinaryRelationSignature, tuple[tuple[str, ConceptId], ...]],
            set[Polarity],
        ] = {}
        for proposition in self.core.propositions():
            if len(proposition.arguments) != 2:
                continue
            roles = tuple(argument.role for argument in proposition.arguments)
            if len(set(roles)) != 2:
                excluded.append(ExcludedBinaryRelationProposition(
                    proposition.id, "binary relation has duplicate argument roles"
                ))
                continue
            if any(not self.core.has_concept(ConceptId(str(arg.referent)))
                   for arg in proposition.arguments):
                excluded.append(ExcludedBinaryRelationProposition(
                    proposition.id, "binary relation endpoint is not a concept"
                ))
                continue
            signature = BinaryRelationSignature(
                " ".join(proposition.predicate.casefold().split()),
                tuple(sorted(roles)),
                proposition.scope,
                proposition.quantification,
                proposition.context,
            )
            bindings = tuple(sorted(
                (
                    (argument.role, ConceptId(str(argument.referent)))
                    for argument in proposition.arguments
                ),
                key=lambda item: item[0],
            ))
            key = (signature, bindings)
            evidence = self.core.evidence_for(proposition.id)
            supporting = tuple(
                item for item in evidence
                if item.stance is EvidenceStance.SUPPORTS
            )
            challenging = tuple(
                item for item in evidence
                if item.stance is EvidenceStance.CHALLENGES
            )
            if proposition.polarity not in (Polarity.POSITIVE, Polarity.NEGATIVE):
                excluded.append(ExcludedBinaryRelationProposition(
                    proposition.id, "relation polarity is unresolved", bindings
                ))
                continue
            if not supporting:
                excluded.append(ExcludedBinaryRelationProposition(
                    proposition.id, "no direct supporting evidence", bindings
                ))
                continue
            if challenging or self.core.assessment_for(proposition.id) is not PropositionAssessment.SUPPORTED:
                excluded.append(ExcludedBinaryRelationProposition(
                    proposition.id, "relation is challenged or not supported", bindings
                ))
                continue
            polarities.setdefault(key, set()).add(proposition.polarity)
            if proposition.polarity is Polarity.NEGATIVE:
                excluded.append(ExcludedBinaryRelationProposition(
                    proposition.id, "relation is explicitly negative", bindings
                ))
                continue
            proposition_ids, evidence_ids = grouped.setdefault(key, ([], set()))
            proposition_ids.append(proposition.id)
            evidence_ids.update(str(item.id) for item in supporting)

        conflicted = {
            key for key, values in polarities.items() if len(values) > 1
        }
        for key in conflicted:
            for proposition in self.core.propositions():
                if len(proposition.arguments) != 2:
                    continue
                roles = tuple(argument.role for argument in proposition.arguments)
                if len(set(roles)) != 2:
                    continue
                signature = BinaryRelationSignature(
                    " ".join(proposition.predicate.casefold().split()),
                    tuple(sorted(roles)),
                    proposition.scope,
                    proposition.quantification,
                    proposition.context,
                )
                bindings = tuple(sorted(
                    (
                        (argument.role, ConceptId(str(argument.referent)))
                        for argument in proposition.arguments
                    ),
                    key=lambda item: item[0],
                ))
                if (signature, bindings) == key:
                    excluded.append(ExcludedBinaryRelationProposition(
                        proposition.id,
                        "opposing supported polarities exist for this relation binding",
                        bindings,
                    ))
        observations = tuple(
            BinaryRelationObservation(
                signature, bindings,
                tuple(sorted(ids, key=str)),
                tuple(sorted(evidence)),
            )
            for (signature, bindings), (ids, evidence) in grouped.items()
            if (signature, bindings) not in conflicted
        )
        observations = tuple(sorted(
            observations,
            key=lambda item: (self._relation_key(item.signature), self._binding_key(item.bindings)),
        ))
        return observations, tuple(excluded)

    def _collect_properties(self):
        from eru.knowledge.core.relationship_pattern_discoverer import (
            RelationshipPatternDiscoverer,
        )
        discoverer = RelationshipPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=self.minimum_examples
        )
        observations, excluded = discoverer._collect_observations()
        from eru.knowledge.core.relationship_pattern_discoverer import (
            ExcludedPropertyProposition,
        )
        return observations, tuple(
            ExcludedEndpointPropertyProposition(
                item.proposition_id, item.reason, item.subject_id, item.signature
            )
            for item in excluded
        )

    @staticmethod
    def _same_scope(
        relation: BinaryRelationSignature, prop: PropertySignature
    ) -> bool:
        return (
            relation.scope is prop.scope
            and relation.quantification is prop.quantification
            and relation.context == prop.context
        )

    @staticmethod
    def _relation_key(item: BinaryRelationSignature):
        return (
            item.predicate, item.roles, item.scope.value,
            item.quantification.value, item.context or "",
        )

    @staticmethod
    def _property_key(item: PropertySignature):
        return (
            item.predicate, item.scope.value,
            item.quantification.value, item.context or "",
        )

    @staticmethod
    def _binding_key(binding):
        return tuple((role, str(entity)) for role, entity in binding)

    @classmethod
    def _target_id(cls, relation, prop, endpoint_role):
        return repr((cls._relation_key(relation), cls._property_key(prop), endpoint_role))

    @classmethod
    def _context(cls, relation, prop, endpoint_role):
        return (
            f"relation_scope={relation.scope.value}; "
            f"relation_quantification={relation.quantification.value}; "
            f"property_scope={prop.scope.value}; "
            f"property_quantification={prop.quantification.value}; "
            f"context={relation.context!r}; endpoint_role={endpoint_role!r}"
        )
