"""Discover observational associations between two binary relations.

Patterns preserve each relation's named roles and explicitly record which role
bindings refer to the same entity. Concrete IDs are examples, not part of the
generalized pattern. Discovery never implies causation or truth promotion.
"""

from __future__ import annotations

from dataclasses import dataclass

from eru.knowledge.core.binary_to_unary_relationship_discoverer import (
    BinaryRelationObservation,
    BinaryRelationSignature,
    BinaryToUnaryRelationshipDiscoverer,
    ExcludedBinaryRelationProposition,
)
from eru.knowledge.core.hypotheses import (
    HypothesisRegistry,
    HypothesisStatus,
    SemanticHypothesis,
)
from eru.knowledge.core.semantic_core import ConceptId, SemanticCore


RelationBinding = tuple[tuple[str, ConceptId], ...]
SharedRoleMapping = tuple[tuple[str, str], ...]
PairedRelationBinding = tuple[RelationBinding, RelationBinding]


@dataclass(frozen=True)
class BinaryToBinaryPattern:
    relation_a: BinaryRelationSignature
    relation_b: BinaryRelationSignature
    shared_role_mapping: SharedRoleMapping
    supporting_bindings: tuple[PairedRelationBinding, ...]
    hypotheses: tuple[SemanticHypothesis, ...]
    discovery_bindings: tuple[PairedRelationBinding, ...] = ()
    discovery_evidence_ids: tuple[str, ...] = ()

    @property
    def independent_support_count(self) -> int:
        return len(self.supporting_bindings)


@dataclass(frozen=True)
class BinaryToBinaryDiscovery:
    relations: tuple[BinaryRelationObservation, ...]
    patterns: tuple[BinaryToBinaryPattern, ...]
    excluded_relations: tuple[ExcludedBinaryRelationProposition, ...]


class BinaryToBinaryRelationshipDiscoverer:
    """Discover R1(...) and R2(...) co-occurring over shared entity bindings.

    A pattern may share one or both entity bindings. Each independent example
    is a distinct pair of complete role bindings. Repeated propositions or
    evidence for the same pair do not increase the sample count.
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
        self._relation_collector = BinaryToUnaryRelationshipDiscoverer(
            core, hypotheses, minimum_examples=minimum_examples
        )

    def discover(self) -> BinaryToBinaryDiscovery:
        relations, excluded = self._relation_collector._collect_relations()
        grouped: dict[
            tuple[BinaryRelationSignature, BinaryRelationSignature, SharedRoleMapping],
            dict[PairedRelationBinding, set[str]],
        ] = {}
        for index, left in enumerate(relations):
            for right in relations[index + 1:]:
                if left.signature.predicate == right.signature.predicate:
                    continue
                if not self._comparable(left.signature, right.signature):
                    continue
                if self._signature_key(left.signature) <= self._signature_key(right.signature):
                    relation_a, relation_b = left.signature, right.signature
                    binding_a, binding_b = left.bindings, right.bindings
                    evidence_a, evidence_b = left.evidence_ids, right.evidence_ids
                else:
                    relation_a, relation_b = right.signature, left.signature
                    binding_a, binding_b = right.bindings, left.bindings
                    evidence_a, evidence_b = right.evidence_ids, left.evidence_ids

                shared = tuple(sorted(
                    (
                        (role_a, role_b)
                        for role_a, entity_a in binding_a
                        for role_b, entity_b in binding_b
                        if entity_a == entity_b
                    )
                ))
                if not shared:
                    continue
                key = (relation_a, relation_b, shared)
                pair = (binding_a, binding_b)
                grouped.setdefault(key, {}).setdefault(pair, set()).update(
                    (*evidence_a, *evidence_b)
                )

        patterns: list[BinaryToBinaryPattern] = []
        for (relation_a, relation_b, mapping), examples in grouped.items():
            ordered_discovery_examples = tuple(sorted(examples, key=self._pair_key))
            ordered_examples = self._independent_examples(examples, mapping)
            if len(ordered_examples) < self.minimum_examples:
                continue
            target_id = self._target_id(relation_a, relation_b, mapping)
            context = self._context(relation_a, relation_b, mapping)
            interpretation = self._interpretation(relation_a, relation_b, mapping)
            hypothesis = next(
                (
                    item for item in self.hypotheses.all()
                    if item.target_kind == "BINARY_TO_BINARY_ASSOCIATION"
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
            hypothesis = hypothesis or self.hypotheses.propose(
                "BINARY_TO_BINARY_ASSOCIATION",
                target_id,
                interpretation,
                context=context,
            )
            for pair in ordered_examples:
                for evidence_id in examples[pair]:
                    self.hypotheses.attach_evidence(
                        hypothesis.id, evidence_id, supports=True
                    )
            patterns.append(BinaryToBinaryPattern(
                relation_a,
                relation_b,
                mapping,
                ordered_examples,
                (self.hypotheses.get(hypothesis.id),),
                ordered_discovery_examples,
                tuple(sorted({
                    evidence_id
                    for evidence_ids in examples.values()
                    for evidence_id in evidence_ids
                })),
            ))

        patterns.sort(key=lambda item: (
            self._signature_key(item.relation_a),
            self._signature_key(item.relation_b),
            item.shared_role_mapping,
        ))
        return BinaryToBinaryDiscovery(
            relations, tuple(patterns), excluded
        )


    @classmethod
    def _independent_examples(cls, examples, shared_role_mapping):
        """Return independent pairs with unique shared-entity bindings.

        Each shared entity binding is one sample. A relation observation may
        support at most one sample on either side, and multiple pairings that
        reuse the same shared entity cannot inflate the sample count.
        """
        one_pair_per_shared_binding = {}
        for pair in sorted(examples, key=cls._pair_key):
            first_binding, second_binding = pair
            first_values = dict(first_binding)
            second_values = dict(second_binding)
            shared_key = tuple(
                (
                    role_a,
                    str(first_values[role_a]),
                    role_b,
                    str(second_values[role_b]),
                )
                for role_a, role_b in shared_role_mapping
            )
            one_pair_per_shared_binding.setdefault(shared_key, pair)

        adjacency = {}
        for first_binding, second_binding in one_pair_per_shared_binding.values():
            adjacency.setdefault(first_binding, set()).add(second_binding)

        matched_right = {}

        def assign(first_binding, visited):
            for second_binding in sorted(
                adjacency[first_binding], key=cls._binding_key
            ):
                if second_binding in visited:
                    continue
                visited.add(second_binding)
                previous = matched_right.get(second_binding)
                if previous is None or assign(previous, visited):
                    matched_right[second_binding] = first_binding
                    return True
            return False

        for first_binding in sorted(adjacency, key=cls._binding_key):
            assign(first_binding, set())

        result = tuple(
            (first_binding, second_binding)
            for second_binding, first_binding in matched_right.items()
        )
        return tuple(sorted(result, key=cls._pair_key))

    @staticmethod
    def _comparable(
        first: BinaryRelationSignature,
        second: BinaryRelationSignature,
    ) -> bool:
        return (
            first.scope is second.scope
            and first.quantification is second.quantification
            and first.context == second.context
        )

    @staticmethod
    def _signature_key(signature: BinaryRelationSignature):
        return (
            signature.predicate,
            signature.roles,
            signature.scope.value,
            signature.quantification.value,
            signature.context or "",
        )

    @staticmethod
    def _binding_key(binding: RelationBinding):
        return tuple((role, str(entity)) for role, entity in binding)

    @classmethod
    def _pair_key(cls, pair: PairedRelationBinding):
        return cls._binding_key(pair[0]), cls._binding_key(pair[1])

    @classmethod
    def _target_id(cls, first, second, mapping):
        return repr((
            cls._signature_key(first),
            cls._signature_key(second),
            mapping,
        ))

    @staticmethod
    def _context(first, second, mapping):
        return (
            f"scope={first.scope.value}; "
            f"quantification={first.quantification.value}; "
            f"context={first.context!r}; shared_roles={mapping!r}"
        )

    @staticmethod
    def _interpretation(first, second, mapping):
        return (
            f"Explicitly supported {first.predicate!r} and "
            f"{second.predicate!r} relations were observed together, "
            f"sharing entity bindings {mapping!r}."
        )
