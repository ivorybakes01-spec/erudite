"""Deterministic, inspectable bootstrap coverage for unfamiliar environments.

This policy is used before competing hypotheses exist. It does not claim to
maximize information gain: it schedules only caller-supplied visible states
and legal actions, with a bounded number of repetitions.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class InitialExplorationTrial:
    """One caller-authorized state/action pair in a bootstrap schedule."""

    index: int
    state_before: tuple[tuple[str, str], ...]
    action: str
    repetition: int

    def __post_init__(self) -> None:
        if self.index < 0 or self.repetition < 1 or not self.action.strip():
            raise ValueError("trial index, repetition, and action are invalid")
        keys = [key for key, _ in self.state_before]
        if len(keys) != len(set(keys)):
            raise ValueError("trial state keys must be unique")
        if any(not key.strip() or not value.strip() for key, value in self.state_before):
            raise ValueError("trial state keys and values must be non-empty strings")
        object.__setattr__(self, "state_before", tuple(sorted(self.state_before)))


class InitialExplorationPolicy:
    """Create a bounded coverage schedule before useful hypotheses exist.

    The schedule is deterministic and round-robin: each supplied
    state/action pair receives one trial per pass. States and actions are
    never invented. A caller must still validate feasibility and execute
    each trial through its environment adapter.

    This is a bootstrap policy, not an information-gain optimizer. It makes
    no claim that the supplied candidates are exhaustive or equally useful.
    """

    def plan(
        self,
        *,
        candidate_states: tuple[dict[str, str], ...],
        candidate_actions: tuple[str, ...],
        repetitions_per_pair: int = 2,
        max_trials: int | None = None,
    ) -> tuple[InitialExplorationTrial, ...]:
        if not candidate_states:
            raise ValueError("at least one candidate visible state is required")
        if not candidate_actions or any(
            not isinstance(action, str) or not action.strip()
            for action in candidate_actions
        ):
            raise ValueError("at least one non-empty candidate action is required")
        if (
            isinstance(repetitions_per_pair, bool)
            or not isinstance(repetitions_per_pair, int)
            or repetitions_per_pair < 1
        ):
            raise ValueError("repetitions_per_pair must be a positive integer")
        if max_trials is not None and (
            isinstance(max_trials, bool)
            or not isinstance(max_trials, int)
            or max_trials < 1
        ):
            raise ValueError("max_trials must be a positive integer when supplied")

        normalized_states = []
        seen_states = set()
        for state in candidate_states:
            if not isinstance(state, dict):
                raise TypeError("candidate states must be dictionaries")
            normalized = tuple(sorted(state.items()))
            keys = [key for key, _ in normalized]
            if len(keys) != len(set(keys)) or any(
                not isinstance(key, str)
                or not isinstance(value, str)
                or not key.strip()
                or not value.strip()
                for key, value in normalized
            ):
                raise ValueError("candidate state keys and values must be non-empty strings")
            if normalized not in seen_states:
                normalized_states.append(normalized)
                seen_states.add(normalized)

        actions = tuple(dict.fromkeys(candidate_actions))
        schedule = []
        for repetition in range(1, repetitions_per_pair + 1):
            for state in normalized_states:
                for action in actions:
                    schedule.append(InitialExplorationTrial(
                        index=len(schedule),
                        state_before=state,
                        action=action,
                        repetition=repetition,
                    ))
                    if max_trials is not None and len(schedule) >= max_trials:
                        return tuple(schedule)
        return tuple(schedule)
