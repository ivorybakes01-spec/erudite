"""Evaluate quantity-pattern hypotheses on explicitly held-out observations.

Validation is observational replication, not causal testing. The caller must
supply validation observation IDs explicitly; discovery evidence attached to
the hypothesis is never eligible as validation evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from eru.knowledge.core.hypotheses import (
    HypothesisRegistry,
    HypothesisStatus,
)
from eru.knowledge.core.quantity_difference_reasoner import QuantityDifferenceReasoner
from eru.knowledge.core.quantity_pattern_discoverer import (
    QuantityChangeDirection,
    QuantityPatternDiscoverer,
    _event_feature_target_id,
)
from eru.knowledge.core.quantity_state import QuantityChangeObservation
from eru.knowledge.core.semantic_core import SemanticCore


class QuantityValidationStatus(str, Enum):
    MATCH = "MATCH"
    MISMATCH = "MISMATCH"
    AMBIGUOUS = "AMBIGUOUS"


@dataclass(frozen=True)
class QuantityValidationCase:
    """One independent validation occurrence and its observed outcome."""

    occurrence_evidence_id: str
    observation_ids: tuple[str, ...]
    expected_direction: QuantityChangeDirection
    observed_direction: QuantityChangeDirection | None
    status: QuantityValidationStatus


@dataclass(frozen=True)
class ExcludedValidationObservation:
    observation_id: str
    reason: str


@dataclass(frozen=True)
class QuantityPatternValidation:
    hypothesis_id: str
    expected_direction: QuantityChangeDirection
    discovery_evidence_ids: tuple[str, ...]
    cases: tuple[QuantityValidationCase, ...]
    excluded_observations: tuple[ExcludedValidationObservation, ...]

    @property
    def independent_validation_count(self) -> int:
        return len(self.cases)

    @property
    def match_count(self) -> int:
        return sum(case.status is QuantityValidationStatus.MATCH for case in self.cases)

    @property
    def mismatch_count(self) -> int:
        return sum(case.status is QuantityValidationStatus.MISMATCH for case in self.cases)

    @property
    def ambiguous_count(self) -> int:
        return sum(case.status is QuantityValidationStatus.AMBIGUOUS for case in self.cases)


class QuantityPatternValidator:
    """Test a discovered association against explicitly selected new examples.

    The preferred call supplies the occurrence-evidence IDs captured by the
    QuantityPatternGroup at discovery time. This freezes the discovery boundary
    even if a later discovery pass adds evidence to the same hypothesis.
    Without that snapshot, the validator conservatively treats all currently
    attached hypothesis evidence as discovery evidence. Repeated observation
    records sharing one validation occurrence ID count as one independent case.
    """

    def __init__(
        self, core: SemanticCore, hypotheses: HypothesisRegistry
    ) -> None:
        self.core = core
        self.hypotheses = hypotheses
        self._discoverer = QuantityPatternDiscoverer(core, hypotheses)
        self._difference_reasoner = QuantityDifferenceReasoner(core)

    def validate(
        self,
        hypothesis_id: str,
        validation_observation_ids: Iterable[str],
        *,
        discovery_evidence_ids: Iterable[str] | None = None,
    ) -> QuantityPatternValidation:
        hypothesis = self.hypotheses.get(hypothesis_id)
        if hypothesis.target_kind != "EVENT_QUANTITY_ASSOCIATION":
            raise ValueError("hypothesis is not an event/quantity association")
        if hypothesis.status in {
            HypothesisStatus.REJECTED,
            HypothesisStatus.SUPERSEDED,
        }:
            raise ValueError("rejected or superseded hypotheses cannot be validated")

        requested_ids = tuple(str(item) for item in validation_observation_ids)
        if len(requested_ids) != len(set(requested_ids)):
            raise ValueError("validation observation IDs must be unique")

        if discovery_evidence_ids is None:
            discovery_ids = tuple(sorted({item.evidence_id for item in hypothesis.evidence}))
        else:
            supplied_discovery_ids = tuple(str(item) for item in discovery_evidence_ids)
            if any(not item.strip() for item in supplied_discovery_ids):
                raise ValueError("discovery evidence IDs must not be empty")
            if len(supplied_discovery_ids) != len(set(supplied_discovery_ids)):
                raise ValueError("discovery evidence IDs must be unique")
            discovery_ids = tuple(sorted(supplied_discovery_ids))
        discovery_set = set(discovery_ids)
        support_ids = {
            item.evidence_id for item in hypothesis.evidence
            if item.stance == "SUPPORTS" and item.evidence_id in discovery_set
        }
        if len(support_ids) < 2:
            raise ValueError(
                "hypothesis requires at least two independent supporting discovery examples"
            )

        observations = self.core.quantity_change_observations()
        by_occurrence: dict[str, list[QuantityChangeObservation]] = {}
        for observation in observations:
            by_occurrence.setdefault(
                str(observation.occurrence_evidence_id), []
            ).append(observation)

        expected_directions: set[QuantityChangeDirection] = set()
        for evidence_id in support_ids:
            records = by_occurrence.get(evidence_id, [])
            if not records:
                raise ValueError(
                    f"supporting discovery evidence {evidence_id} has no quantity observation"
                )
            directions: set[QuantityChangeDirection] = set()
            for observation in records:
                if not self._matches_hypothesis(observation, hypothesis):
                    raise ValueError(
                        "supporting discovery evidence does not match the hypothesis signature"
                    )
                directions.add(self._direction(observation))
            if len(directions) != 1:
                raise ValueError(
                    "supporting discovery evidence has conflicting observed directions"
                )
            expected_directions.update(directions)

        if len(expected_directions) != 1:
            raise ValueError(
                "hypothesis support does not identify one unambiguous outcome direction"
            )
        expected = next(iter(expected_directions))

        excluded: list[ExcludedValidationObservation] = []
        validation_records: dict[
            str, list[tuple[QuantityChangeObservation, QuantityChangeDirection]]
        ] = {}
        observation_lookup = {str(item.id): item for item in observations}

        for observation_id in requested_ids:
            observation = observation_lookup.get(observation_id)
            if observation is None:
                raise ValueError(f"unknown quantity observation ID: {observation_id}")
            occurrence_id = str(observation.occurrence_evidence_id)
            if occurrence_id in discovery_set:
                excluded.append(ExcludedValidationObservation(
                    observation_id,
                    "validation evidence overlaps evidence already attached to the hypothesis",
                ))
                continue
            try:
                matches = self._matches_hypothesis(observation, hypothesis)
                if not matches:
                    excluded.append(ExcludedValidationObservation(
                        observation_id,
                        "observation does not match the hypothesis signature and scope",
                    ))
                    continue
                direction = self._direction(observation)
            except (KeyError, ValueError, ArithmeticError) as error:
                excluded.append(ExcludedValidationObservation(
                    observation_id, str(error)
                ))
                continue
            validation_records.setdefault(occurrence_id, []).append(
                (observation, direction)
            )

        cases: list[QuantityValidationCase] = []
        for occurrence_id, records in validation_records.items():
            directions = {direction for _, direction in records}
            observation_ids = tuple(str(item.id) for item, _ in records)
            if len(directions) != 1:
                cases.append(QuantityValidationCase(
                    occurrence_id,
                    observation_ids,
                    expected,
                    None,
                    QuantityValidationStatus.AMBIGUOUS,
                ))
                continue
            observed = next(iter(directions))
            cases.append(QuantityValidationCase(
                occurrence_id,
                observation_ids,
                expected,
                observed,
                (
                    QuantityValidationStatus.MATCH
                    if observed is expected
                    else QuantityValidationStatus.MISMATCH
                ),
            ))

        cases.sort(key=lambda item: item.occurrence_evidence_id)
        excluded.sort(key=lambda item: item.observation_id)
        return QuantityPatternValidation(
            hypothesis.id,
            expected,
            discovery_ids,
            tuple(cases),
            tuple(excluded),
        )

    def _matches_hypothesis(
        self,
        observation: QuantityChangeObservation,
        hypothesis: SemanticHypothesis,
    ) -> bool:
        _, signature, context = self._discoverer._group_key(observation)
        return (
            _event_feature_target_id(signature) == hypothesis.target_id
            and context == hypothesis.context
        )

    def _direction(
        self, observation: QuantityChangeObservation
    ) -> QuantityChangeDirection:
        difference = self._difference_reasoner.evaluate(observation).difference
        if difference > 0:
            return QuantityChangeDirection.INCREASE
        if difference < 0:
            return QuantityChangeDirection.DECREASE
        return QuantityChangeDirection.UNCHANGED

