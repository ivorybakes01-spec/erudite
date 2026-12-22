"""Discover provisional associations between event features and quantity changes.

This module reports observed associations only. It does not infer causation,
assign arithmetic meanings to event labels, or promote hypotheses to facts.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum

from eru.knowledge.core.hypotheses import (
    HypothesisRegistry,
    HypothesisStatus,
    SemanticHypothesis,
)
from eru.knowledge.core.quantity_difference_reasoner import (
    QuantityDifferenceReasoner,
)
from eru.knowledge.core.quantity_state import QuantityChangeObservation
from eru.knowledge.core.semantic_core import SemanticCore


class QuantityChangeDirection(str, Enum):
    INCREASE = "INCREASE"
    DECREASE = "DECREASE"
    UNCHANGED = "UNCHANGED"


@dataclass(frozen=True)
class EventFeatureSignature:
    """Neutral event features used to group comparable observations."""

    action: str
    role_names: tuple[str, ...]
    participant_structure: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class QuantityPatternGroup:
    """Evidence-backed summary for one event-feature and scope grouping."""

    signature: EventFeatureSignature
    context: str
    observation_ids: tuple[str, ...]
    increase_count: int
    decrease_count: int
    unchanged_count: int
    independent_example_count: int
    increase_observation_ids: tuple[str, ...]
    decrease_observation_ids: tuple[str, ...]
    unchanged_observation_ids: tuple[str, ...]
    hypotheses: tuple[SemanticHypothesis, ...]
    conflicting_evidence_ids: tuple[str, ...] = ()

    @property
    def total_observation_count(self) -> int:
        return len(self.observation_ids)


@dataclass(frozen=True)
class ExcludedQuantityObservation:
    observation_id: str
    reason: str


@dataclass(frozen=True)
class QuantityPatternDiscovery:
    groups: tuple[QuantityPatternGroup, ...]
    excluded_observations: tuple[ExcludedQuantityObservation, ...]


@dataclass(frozen=True)
class _EvaluatedObservation:
    observation: QuantityChangeObservation
    direction: QuantityChangeDirection
    occurrence_evidence_id: str


class QuantityPatternDiscoverer:
    """Find repeated event/quantity associations without asserting causation.

    An independent example is keyed by its event-occurrence evidence ID.
    Repeated observation records that reuse that evidence count once. If one
    occurrence-evidence ID is associated with conflicting measured directions,
    it is excluded from independent support and reported as conflicting.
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
        self._difference_reasoner = QuantityDifferenceReasoner(core)

    def discover(self) -> QuantityPatternDiscovery:
        buckets: dict[tuple[object, ...], list[_EvaluatedObservation]] = {}
        signatures: dict[tuple[object, ...], EventFeatureSignature] = {}
        contexts: dict[tuple[object, ...], str] = {}
        excluded: list[ExcludedQuantityObservation] = []

        for observation in self.core.quantity_change_observations():
            try:
                evaluated = self._evaluate(observation)
                key, signature, context = self._group_key(observation)
            except (KeyError, ValueError, ArithmeticError) as error:
                excluded.append(
                    ExcludedQuantityObservation(observation.id, str(error))
                )
                continue
            buckets.setdefault(key, []).append(evaluated)
            signatures[key] = signature
            contexts[key] = context

        groups: list[QuantityPatternGroup] = []
        for key, records in buckets.items():
            groups.append(
                self._summarize_group(
                    signatures[key], contexts[key], records
                )
            )
        return QuantityPatternDiscovery(tuple(groups), tuple(excluded))

    def _evaluate(
        self, observation: QuantityChangeObservation
    ) -> _EvaluatedObservation:
        result = self._difference_reasoner.evaluate(observation)
        direction = (
            QuantityChangeDirection.INCREASE
            if result.difference > Decimal(0)
            else QuantityChangeDirection.DECREASE
            if result.difference < Decimal(0)
            else QuantityChangeDirection.UNCHANGED
        )
        return _EvaluatedObservation(
            observation, direction, str(observation.occurrence_evidence_id)
        )

    def _group_key(
        self, observation: QuantityChangeObservation
    ) -> tuple[tuple[object, ...], EventFeatureSignature, str]:
        event = self.core.get_event(observation.event_id)
        before = self.core.get_proposition(observation.before_proposition_id)
        after = self.core.get_proposition(observation.after_proposition_id)
        if event is None or before is None or after is None:
            raise ValueError("observation references a missing event or quantity proposition")

        normalized_roles = sorted(
            enumerate(event.roles),
            key=lambda item: (item[1].role.casefold(), item[0]),
        )
        other_referents: dict[str, str] = {}
        participant_structure: list[tuple[str, str]] = []
        for _, role in normalized_roles:
            referent = str(role.referent)
            is_owner = referent == str(observation.owner_id)
            is_item_kind = referent == str(observation.item_kind_id)
            if is_owner and is_item_kind:
                relationship = "OWNER_AND_ITEM_KIND"
            elif is_owner:
                relationship = "QUANTITY_OWNER"
            elif is_item_kind:
                relationship = "ITEM_KIND"
            else:
                if referent not in other_referents:
                    other_referents[referent] = f"OTHER_{len(other_referents)}"
                relationship = other_referents[referent]
            participant_structure.append(
                (role.role.casefold(), relationship)
            )

        signature = EventFeatureSignature(
            action=" ".join(event.action.casefold().split()),
            role_names=tuple(role_name for role_name, _ in participant_structure),
            participant_structure=tuple(participant_structure),
        )
        context = (
            f"before(scope={before.scope.value}, quantification={before.quantification.value}, "
            f"context={before.context!r}); "
            f"after(scope={after.scope.value}, quantification={after.quantification.value}, "
            f"context={after.context!r})"
        )
        key = (
            signature.action,
            signature.role_names,
            signature.participant_structure,
            before.scope,
            before.quantification,
            before.context,
            after.scope,
            after.quantification,
            after.context,
        )
        return key, signature, context

    def _summarize_group(
        self,
        signature: EventFeatureSignature,
        context: str,
        records: list[_EvaluatedObservation],
    ) -> QuantityPatternGroup:
        by_evidence: dict[str, set[QuantityChangeDirection]] = {}
        records_by_direction: dict[
            QuantityChangeDirection, list[_EvaluatedObservation]
        ] = {
            direction: [] for direction in QuantityChangeDirection
        }
        for record in records:
            by_evidence.setdefault(record.occurrence_evidence_id, set()).add(
                record.direction
            )
            records_by_direction[record.direction].append(record)

        conflicting_ids = tuple(
            sorted(
                evidence_id
                for evidence_id, directions in by_evidence.items()
                if len(directions) > 1
            )
        )
        independent_ids = {
            evidence_id: next(iter(directions))
            for evidence_id, directions in by_evidence.items()
            if len(directions) == 1
        }
        hypotheses: list[SemanticHypothesis] = []
        participant_text = ",".join(
            f"{role}:{relationship}"
            for role, relationship in signature.participant_structure
        )
        target_id = _event_feature_target_id(signature)

        for direction in QuantityChangeDirection:
            supporting_ids = {
                evidence_id
                for evidence_id, observed_direction in independent_ids.items()
                if observed_direction is direction
            }
            if len(supporting_ids) < self.minimum_examples:
                continue

            interpretation = (
                f"Events with action {signature.action!r}, role structure "
                f"{signature.role_names!r}, and participant relationships "
                f"{signature.participant_structure!r} were observed alongside a net "
                f"quantity {direction.value.lower()}."
            )
            existing = next(
                (
                    item for item in self.hypotheses.all()
                    if item.target_kind == "EVENT_QUANTITY_ASSOCIATION"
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
                "EVENT_QUANTITY_ASSOCIATION",
                target_id,
                interpretation,
                context=context,
            )

            for record in records:
                if independent_ids.get(record.occurrence_evidence_id) is not record.direction:
                    continue
                self.hypotheses.attach_evidence(
                    hypothesis.id,
                    record.occurrence_evidence_id,
                    supports=record.direction is direction,
                )
            hypotheses.append(self.hypotheses.get(hypothesis.id))

        return QuantityPatternGroup(
            signature=signature,
            context=context,
            observation_ids=tuple(record.observation.id for record in records),
            increase_count=len(records_by_direction[QuantityChangeDirection.INCREASE]),
            decrease_count=len(records_by_direction[QuantityChangeDirection.DECREASE]),
            unchanged_count=len(records_by_direction[QuantityChangeDirection.UNCHANGED]),
            independent_example_count=len(independent_ids),
            increase_observation_ids=tuple(
                record.observation.id
                for record in records_by_direction[QuantityChangeDirection.INCREASE]
            ),
            decrease_observation_ids=tuple(
                record.observation.id
                for record in records_by_direction[QuantityChangeDirection.DECREASE]
            ),
            unchanged_observation_ids=tuple(
                record.observation.id
                for record in records_by_direction[QuantityChangeDirection.UNCHANGED]
            ),
            hypotheses=tuple(hypotheses),
            conflicting_evidence_ids=conflicting_ids,
        )



def _event_feature_target_id(signature: EventFeatureSignature) -> str:
    participant_text = ",".join(
        f"{role}:{relationship}"
        for role, relationship in signature.participant_structure
    )
    return (
        f"action={signature.action};roles={','.join(signature.role_names)};"
        f"participants={participant_text}"
    )
