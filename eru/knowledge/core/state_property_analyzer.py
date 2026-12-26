"""Analyze which recorded state properties distinguish observed outcomes.

The analyzer reports sample-level associations only. It does not infer that a
property causes an outcome or that the pattern will hold in unseen states.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from eru.knowledge.core.scientific_learning import ScientificLearningSystem


class StatePropertyStatus(str, Enum):
    DISCRIMINATING = "DISCRIMINATING"
    PARTIALLY_DISCRIMINATING = "PARTIALLY_DISCRIMINATING"
    NOT_DISCRIMINATING = "NOT_DISCRIMINATING"
    INSUFFICIENT_VARIATION = "INSUFFICIENT_VARIATION"


@dataclass(frozen=True)
class StatePropertyProfile:
    value: str | None
    outcomes: tuple[str, ...]
    trial_count: int

    def __post_init__(self) -> None:
        if self.trial_count < 1 or not self.outcomes:
            raise ValueError("a state-property profile requires observed trials and outcomes")
        if tuple(sorted(set(self.outcomes))) != self.outcomes:
            raise ValueError("profile outcomes must be unique and sorted")


@dataclass(frozen=True)
class StatePropertyAssessment:
    environment_id: str
    action: str
    property_name: str
    status: StatePropertyStatus
    profiles: tuple[StatePropertyProfile, ...]
    explanation: str

    @property
    def values_observed(self) -> tuple[str | None, ...]:
        return tuple(profile.value for profile in self.profiles)


class StatePropertyAnalyzer:
    """Compare outcome sets across values of each observed state property."""

    def __init__(self, learning: ScientificLearningSystem) -> None:
        self.learning = learning

    def analyze(
        self, *, environment_id: str, action: str
    ) -> tuple[StatePropertyAssessment, ...]:
        observations = tuple(
            item for item in self.learning.observations()
            if item.environment_id == environment_id and item.action == action
        )
        property_names = sorted({
            key for item in observations for key, _ in item.state_before
        })
        assessments = []
        for property_name in property_names:
            grouped: dict[str | None, list[str]] = {}
            for item in observations:
                state = dict(item.state_before)
                # None explicitly means the property was not recorded.
                value = state.get(property_name)
                grouped.setdefault(value, []).append(item.outcome)

            profiles = tuple(
                StatePropertyProfile(
                    value,
                    tuple(sorted(set(outcomes))),
                    len(outcomes),
                )
                for value, outcomes in sorted(
                    grouped.items(), key=lambda pair: (pair[0] is None, pair[0] or "")
                )
            )
            status = self._classify(profiles)
            assessments.append(StatePropertyAssessment(
                environment_id,
                action,
                property_name,
                status,
                profiles,
                self._explanation(property_name, status, profiles),
            ))
        return tuple(assessments)

    @staticmethod
    def _classify(
        profiles: tuple[StatePropertyProfile, ...]
    ) -> StatePropertyStatus:
        if len(profiles) < 2:
            return StatePropertyStatus.INSUFFICIENT_VARIATION
        outcome_sets = [set(profile.outcomes) for profile in profiles]
        disjoint_pairs = 0
        overlapping_pairs = 0
        for index, left in enumerate(outcome_sets):
            for right in outcome_sets[index + 1:]:
                if left.isdisjoint(right):
                    disjoint_pairs += 1
                else:
                    overlapping_pairs += 1
        if disjoint_pairs and not overlapping_pairs:
            return StatePropertyStatus.DISCRIMINATING
        if disjoint_pairs:
            return StatePropertyStatus.PARTIALLY_DISCRIMINATING
        return StatePropertyStatus.NOT_DISCRIMINATING

    @staticmethod
    def _explanation(
        property_name: str,
        status: StatePropertyStatus,
        profiles: tuple[StatePropertyProfile, ...],
    ) -> str:
        descriptions = []
        for profile in profiles:
            value = "<not recorded>" if profile.value is None else repr(profile.value)
            descriptions.append(
                f"{value}: outcomes={list(profile.outcomes)!r}, trials={profile.trial_count}"
            )
        detail = "; ".join(descriptions)
        if status is StatePropertyStatus.DISCRIMINATING:
            conclusion = "observed outcome sets are disjoint across every recorded value"
        elif status is StatePropertyStatus.PARTIALLY_DISCRIMINATING:
            conclusion = "some recorded values have disjoint outcomes, while others overlap"
        elif status is StatePropertyStatus.NOT_DISCRIMINATING:
            conclusion = "recorded values do not separate the observed outcome sets"
        else:
            conclusion = "fewer than two distinct recorded values are available"
        return (
            f"Property {property_name!r}: {conclusion}. This is an observational "
            f"pattern, not evidence of causation or a guarantee about unseen states. {detail}"
        )
