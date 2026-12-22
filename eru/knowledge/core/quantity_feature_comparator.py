"""Compare individual event features against observed quantity outcomes.

The output is descriptive evidence, not a feature-importance score or causal rule.
It deliberately keeps each feature/value separate and reports conflicts rather
than merging observations into broader patterns.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum

from eru.knowledge.core.quantity_difference_reasoner import QuantityDifferenceReasoner
from eru.knowledge.core.quantity_state import QuantityChangeObservation
from eru.knowledge.core.semantic_core import SemanticCore


class _QuantityDirection(str, Enum):
    INCREASE = "INCREASE"
    DECREASE = "DECREASE"
    UNCHANGED = "UNCHANGED"


@dataclass(frozen=True)
class QuantityFeatureOutcome:
    """Observed outcome counts for one exact feature/value pair."""

    feature: str
    value: str
    observation_ids: tuple[str, ...]
    increase_count: int
    decrease_count: int
    unchanged_count: int
    independent_increase_count: int
    independent_decrease_count: int
    independent_unchanged_count: int
    independent_example_count: int
    conflicting_evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class ExcludedFeatureObservation:
    observation_id: str
    reason: str


@dataclass(frozen=True)
class QuantityFeatureComparisonResult:
    outcomes: tuple[QuantityFeatureOutcome, ...]
    excluded_observations: tuple[ExcludedFeatureObservation, ...]


@dataclass(frozen=True)
class _Record:
    observation: QuantityChangeObservation
    direction: _QuantityDirection
    occurrence_evidence_id: str


class QuantityFeatureComparator:
    """Summarize how individual recorded features co-occur with outcomes.

    Every feature dimension is analyzed independently. This is intentionally
    not a statistical feature-importance estimator: it does not control for
    confounders, infer causation, rank features, or create hypotheses.
    """

    def __init__(self, core: SemanticCore) -> None:
        self.core = core
        self._difference_reasoner = QuantityDifferenceReasoner(core)

    def compare(self) -> QuantityFeatureComparisonResult:
        buckets: dict[tuple[str, str], list[_Record]] = {}
        excluded: list[ExcludedFeatureObservation] = []

        for observation in self.core.quantity_change_observations():
            try:
                record = self._evaluate(observation)
                features = self._features(observation)
            except (KeyError, ValueError, ArithmeticError) as error:
                excluded.append(ExcludedFeatureObservation(observation.id, str(error)))
                continue
            for feature, value in features:
                buckets.setdefault((feature, value), []).append(record)

        outcomes = tuple(
            self._summarize(feature, value, records)
            for (feature, value), records in sorted(buckets.items())
        )
        return QuantityFeatureComparisonResult(outcomes, tuple(excluded))

    def _evaluate(self, observation: QuantityChangeObservation) -> _Record:
        result = self._difference_reasoner.evaluate(observation)
        direction = (
            _QuantityDirection.INCREASE
            if result.difference > Decimal(0)
            else _QuantityDirection.DECREASE
            if result.difference < Decimal(0)
            else _QuantityDirection.UNCHANGED
        )
        return _Record(
            observation,
            direction,
            str(observation.occurrence_evidence_id),
        )

    def _features(
        self, observation: QuantityChangeObservation
    ) -> tuple[tuple[str, str], ...]:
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
        features: list[tuple[str, str]] = [
            ("event.action", " ".join(event.action.casefold().split())),
            ("quantity.before.scope", before.scope.value),
            ("quantity.before.quantification", before.quantification.value),
            ("quantity.before.context", before.context or ""),
            ("quantity.after.scope", after.scope.value),
            ("quantity.after.quantification", after.quantification.value),
            ("quantity.after.context", after.context or ""),
        ]

        for _, role in normalized_roles:
            role_name = role.role.casefold()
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
            features.append((f"event.role_present:{role_name}", "TRUE"))
            features.append((f"event.participant:{role_name}", relationship))

        return tuple(sorted(set(features)))

    @staticmethod
    def _summarize(
        feature: str, value: str, records: list[_Record]
    ) -> QuantityFeatureOutcome:
        by_evidence: dict[str, set[_QuantityDirection]] = {}
        counts = {direction: 0 for direction in _QuantityDirection}
        for record in records:
            counts[record.direction] += 1
            by_evidence.setdefault(record.occurrence_evidence_id, set()).add(
                record.direction
            )

        conflicts = tuple(sorted(
            evidence_id
            for evidence_id, directions in by_evidence.items()
            if len(directions) > 1
        ))
        independent = {
            evidence_id: next(iter(directions))
            for evidence_id, directions in by_evidence.items()
            if len(directions) == 1
        }
        independent_counts = {
            direction: sum(value is direction for value in independent.values())
            for direction in _QuantityDirection
        }
        return QuantityFeatureOutcome(
            feature=feature,
            value=value,
            observation_ids=tuple(record.observation.id for record in records),
            increase_count=counts[_QuantityDirection.INCREASE],
            decrease_count=counts[_QuantityDirection.DECREASE],
            unchanged_count=counts[_QuantityDirection.UNCHANGED],
            independent_increase_count=independent_counts[_QuantityDirection.INCREASE],
            independent_decrease_count=independent_counts[_QuantityDirection.DECREASE],
            independent_unchanged_count=independent_counts[_QuantityDirection.UNCHANGED],
            independent_example_count=len(independent),
            conflicting_evidence_ids=conflicts,
        )
