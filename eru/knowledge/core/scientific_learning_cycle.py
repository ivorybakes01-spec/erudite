"""Coordinate observation, candidate discovery, experiment selection, and review.

This layer orchestrates the existing scientific-learning components. It does
not access hidden environment state or execute actions: an environment adapter
supplies observations and feasible candidate states/actions, then executes a
selected proposal and returns the observed result for recording.
"""
from __future__ import annotations

from dataclasses import dataclass

from eru.knowledge.core.autonomous_experiment_selector import (
    AutonomousExperimentSelector,
    ExperimentSelectionReport,
)
from eru.knowledge.core.observation_hypothesis_generator import (
    ObservationHypothesisGenerationReport,
    ObservationHypothesisGenerator,
)
from eru.knowledge.core.scientific_learning import (
    ExperimentEvaluation,
    ScientificLearningSystem,
    ScientificObservation,
)


@dataclass(frozen=True)
class ScientificCycleReport:
    observation: ScientificObservation
    hypothesis_discovery: ObservationHypothesisGenerationReport
    experiment_selection: ExperimentSelectionReport


class ScientificLearningCycle:
    """Run one observe-discover-select cycle and accept externally executed results.

    Call :meth:`process_observation` whenever an environment adapter provides
    a visible transition. The first observations need not have predictions;
    they are retained as raw experimental records. Once enough observations
    exist, the cycle generates candidate explanations and selects a
    discriminating experiment from caller-supplied feasible states/actions.

    The selected proposal is a handoff, not an instruction to execute blindly.
    The environment adapter remains responsible for legality, safety, and
    actually performing the action. Its result is returned through
    :meth:`record_experiment_result`.
    """

    def __init__(
        self,
        learning: ScientificLearningSystem | None = None,
        *,
        minimum_support: int = 2,
        max_condition_count: int = 2,
    ) -> None:
        self.learning = learning or ScientificLearningSystem()
        self.generator = ObservationHypothesisGenerator(
            self.learning,
            minimum_support=minimum_support,
            max_condition_count=max_condition_count,
        )
        self.selector = AutonomousExperimentSelector(
            self.learning,
            max_condition_count=max_condition_count,
        )

    def process_observation(
        self,
        *,
        environment_id: str,
        state_before: dict[str, str],
        action: str,
        outcome: str,
        source: str,
        candidate_states: tuple[dict[str, str], ...],
        candidate_actions: tuple[str, ...],
        max_experiments: int | None = 1,
    ) -> ScientificCycleReport:
        """Record a visible trial, discover patterns, and select next tests."""
        # Validate selector inputs before mutating the append-only ledger.
        if not environment_id.strip() or not action.strip() or not source.strip():
            raise ValueError("environment, action, and source must not be empty")
        if not candidate_actions or any(not item.strip() for item in candidate_actions):
            raise ValueError("at least one non-empty candidate action is required")
        if max_experiments is not None and max_experiments < 1:
            raise ValueError("max_experiments must be at least one")
        observation = self.learning.record_observation(
            environment_id,
            state_before,
            action,
            outcome,
            source=source,
        )
        discovery = self.generator.generate(
            environment_id=environment_id,
            action=action,
        )
        selection = self.selector.select(
            environment_id=environment_id,
            candidate_states=candidate_states,
            actions=candidate_actions,
            max_experiments=max_experiments,
        )
        return ScientificCycleReport(observation, discovery, selection)

    def record_experiment_result(
        self,
        proposal_id: str,
        observed_outcome: str,
        *,
        source: str,
        state_before: dict[str, str] | None = None,
    ) -> ExperimentEvaluation:
        """Record the result returned by the environment adapter."""
        return self.learning.record_result(
            proposal_id,
            observed_outcome,
            source=source,
            state_before=state_before,
        )
