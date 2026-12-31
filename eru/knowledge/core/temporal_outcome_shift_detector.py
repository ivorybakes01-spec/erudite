"""Detect and cautiously classify temporal outcome shifts.

The detector compares adjacent stable windows for the same exact visible state
and action, then uses one later confirmation window to distinguish a persistent
new outcome from a temporary return to the previous outcome. It does not infer
the cause or exact change point.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from eru.knowledge.core.scientific_learning import ScientificObservation


class TemporalShiftClassification(str, Enum):
    """What the first post-shift confirmation window indicates."""

    PERSISTENT = "PERSISTENT"
    TEMPORARY = "TEMPORARY"
    UNCONFIRMED = "UNCONFIRMED"


@dataclass(frozen=True)
class TemporalOutcomeShift:
    environment_id: str
    action: str
    state_before: tuple[tuple[str, str], ...]
    previous_outcome: str
    recent_outcome: str
    previous_observation_ids: tuple[str, ...]
    recent_observation_ids: tuple[str, ...]
    classification: TemporalShiftClassification
    confirmation_observation_ids: tuple[str, ...]


@dataclass(frozen=True)
class TemporalOutcomeShiftReport:
    environment_id: str
    action: str
    observations_considered: int
    window_size: int
    shifts: tuple[TemporalOutcomeShift, ...]

    @property
    def detected_count(self) -> int:
        return len(self.shifts)


class TemporalOutcomeShiftDetector:
    """Find adjacent stable windows with different outcomes.

    Observation order is the append order supplied by the learning ledger.
    Each state/action pair is analyzed independently, so unrelated trials do
    not contaminate its temporal sequence.
    """

    @staticmethod
    def analyze(
        observations: tuple[ScientificObservation, ...],
        *,
        environment_id: str,
        action: str,
        window_size: int = 2,
    ) -> TemporalOutcomeShiftReport:
        if not environment_id.strip() or not action.strip():
            raise ValueError("environment and action must not be empty")
        if isinstance(window_size, bool) or not isinstance(window_size, int) or window_size < 2:
            raise ValueError("window_size must be an integer of at least two")

        grouped: dict[tuple[tuple[str, str], ...], list[ScientificObservation]] = {}
        considered = tuple(
            item for item in observations
            if item.environment_id == environment_id and item.action == action
        )
        for item in considered:
            grouped.setdefault(item.state_before, []).append(item)

        shifts: list[TemporalOutcomeShift] = []
        for state, trials in sorted(grouped.items()):
            required = window_size * 2
            for end in range(required, len(trials) + 1, window_size):
                previous = trials[end - required:end - window_size]
                recent = trials[end - window_size:end]
                previous_outcomes = {item.outcome for item in previous}
                recent_outcomes = {item.outcome for item in recent}
                if len(previous_outcomes) != 1 or len(recent_outcomes) != 1:
                    continue
                previous_outcome = next(iter(previous_outcomes))
                recent_outcome = next(iter(recent_outcomes))
                if previous_outcome == recent_outcome:
                    continue

                confirmation = trials[end:end + window_size]
                confirmation_outcomes = {item.outcome for item in confirmation}
                confirmation_ids: tuple[str, ...] = (
                    tuple(item.id for item in confirmation)
                    if len(confirmation) == window_size else ()
                )
                classification = TemporalShiftClassification.UNCONFIRMED
                if len(confirmation) == window_size and len(confirmation_outcomes) == 1:
                    confirmation_outcome = next(iter(confirmation_outcomes))
                    if confirmation_outcome == recent_outcome:
                        classification = TemporalShiftClassification.PERSISTENT
                    elif confirmation_outcome == previous_outcome:
                        classification = TemporalShiftClassification.TEMPORARY

                shifts.append(TemporalOutcomeShift(
                    environment_id=environment_id,
                    action=action,
                    state_before=state,
                    previous_outcome=previous_outcome,
                    recent_outcome=recent_outcome,
                    previous_observation_ids=tuple(item.id for item in previous),
                    recent_observation_ids=tuple(item.id for item in recent),
                    classification=classification,
                    confirmation_observation_ids=confirmation_ids,
                ))

        shifts.sort(key=lambda item: (item.state_before, item.previous_outcome, item.recent_outcome))
        return TemporalOutcomeShiftReport(
            environment_id, action, len(considered), window_size, tuple(shifts)
        )
