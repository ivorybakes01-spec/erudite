"""Explicit boundary for executing selected scientific experiments.

The learner receives proposals and visible results only. An adapter owns the
environment, validates whether a proposed state/action is legal and reachable,
executes it, and reports the visible pre-action state and outcome.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Mapping, Protocol, runtime_checkable

from eru.knowledge.core.scientific_learning import (
    ExperimentEvaluation,
    ExperimentProposal,
)
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle


class ActionAuthorizationError(PermissionError):
    """A required action guard was absent or explicitly refused execution."""


ActionGuard = Callable[[str, Mapping[str, str]], bool]


@dataclass(frozen=True)
class EnvironmentExperimentResult:
    """Visible result returned by an environment adapter."""

    environment_id: str
    state_before: Mapping[str, str]
    outcome: str
    source: str

    def __post_init__(self) -> None:
        if not self.environment_id.strip():
            raise ValueError("environment_id must not be empty")
        if not self.outcome.strip() or not self.source.strip():
            raise ValueError("outcome and source must not be empty")
        state = dict(self.state_before)
        if any(
            not isinstance(key, str)
            or not isinstance(value, str)
            or not key.strip()
            or not value.strip()
            for key, value in state.items()
        ):
            raise ValueError("visible state keys and values must be non-empty strings")
        object.__setattr__(self, "state_before", state)


@runtime_checkable
class ScientificEnvironmentAdapter(Protocol):
    """Environment-owned execution boundary for scientific experiments.

    Implementations MUST validate that the proposal's environment, starting
    state, and action are legal and reachable before changing the environment.
    They must not expose hidden state or transition rules to the learner.
    """

    @property
    def environment_id(self) -> str:
        """Stable identifier matching the learner's environment scope."""

    def execute_trial(
        self, state_before: dict[str, str], action: str
    ) -> EnvironmentExperimentResult:
        """Validate and execute one unpredicted bootstrap trial."""

    def execute_experiment(
        self, proposal: ExperimentProposal
    ) -> EnvironmentExperimentResult:
        """Validate and execute one proposal, then return visible evidence.

        The returned state_before must be the actual visible state immediately
        before execution, not merely the requested state copied from proposal.
        Implementations should reject an infeasible proposal before execution.
        """


class ScientificExperimentRunner:
    """Execute a selected proposal through an adapter and record its result.

    An action_guard is required at execution time and runs immediately before
    the adapter call. A missing, refusing, or invalid guard prevents execution.
    """

    def __init__(
        self,
        cycle: ScientificLearningCycle,
        adapter: ScientificEnvironmentAdapter,
        *,
        action_guard: ActionGuard | None = None,
    ) -> None:
        if not adapter.environment_id.strip():
            raise ValueError("adapter environment_id must not be empty")
        if action_guard is not None and not callable(action_guard):
            raise TypeError("action_guard must be callable or None")
        self.cycle = cycle
        self.adapter = adapter
        self.action_guard = action_guard

    def execute(
        self, proposal: ExperimentProposal
    ) -> ExperimentEvaluation:
        """Execute one known pending proposal and evaluate its predictions."""
        if proposal.environment_id != self.adapter.environment_id:
            raise ValueError("proposal belongs to a different environment")
        known = {
            item.id: item for item in self.cycle.learning.proposals()
        }.get(proposal.id)
        if known != proposal:
            raise ValueError("proposal is not registered in this learning cycle")
        if proposal.is_evaluated:
            raise ValueError("proposal has already been evaluated")

        if self.action_guard is None:
            raise ActionAuthorizationError("scientific experiment execution requires an action guard")
        authorized = self.action_guard(
            proposal.action, dict(proposal.state_before)
        )
        if not isinstance(authorized, bool):
            raise TypeError("action_guard must return a boolean")
        if not authorized:
            raise ActionAuthorizationError("agency action guard refused the experiment")
        result = self.adapter.execute_experiment(proposal)
        if not isinstance(result, EnvironmentExperimentResult):
            raise TypeError("adapter must return EnvironmentExperimentResult")
        if result.environment_id != proposal.environment_id:
            raise ValueError("adapter result belongs to a different environment")
        if dict(result.state_before) != dict(proposal.state_before):
            raise ValueError(
                "adapter executed from a state different from the proposed state"
            )

        return self.cycle.record_experiment_result(
            proposal.id,
            result.outcome,
            source=result.source,
            state_before=dict(result.state_before),
        )
