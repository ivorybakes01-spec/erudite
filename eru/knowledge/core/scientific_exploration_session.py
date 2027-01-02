"""Bounded end-to-end scientific exploration orchestration."""
from __future__ import annotations

from dataclasses import dataclass

from eru.knowledge.core.initial_exploration_policy import InitialExplorationPolicy
from eru.knowledge.core.scientific_environment import (
    ActionAuthorizationError,
    ActionGuard,
    EnvironmentExperimentResult,
    ScientificEnvironmentAdapter,
    ScientificExperimentRunner,
)
from eru.knowledge.core.scientific_learning_cycle import (
    ScientificCycleReport,
    ScientificLearningCycle,
)
from eru.knowledge.core.scientific_learning import ExperimentEvaluation


@dataclass(frozen=True)
class ScientificExplorationReport:
    """Auditable summary of one bounded exploration run."""

    environment_id: str
    initial_trials: int
    discriminating_experiments: int
    observations_recorded: int
    cycle_reports: tuple[ScientificCycleReport, ...]
    experiment_evaluations: tuple[ExperimentEvaluation, ...]
    stop_reason: str

    @property
    def trials_executed(self) -> int:
        return self.initial_trials + self.discriminating_experiments


class ScientificExplorationSession:
    """Coordinate bootstrap observations and subsequent model-disagreement tests.

    All candidate states/actions are caller supplied. Initial trials use the
    adapter's observation-only execution method; later trials use registered
    explicit-prediction proposals and the standard experiment runner.
    The session is bounded by max_trials and stops when no discriminating
    proposal is available. It never promotes a hypothesis to truth.
    """

    def __init__(
        self,
        cycle: ScientificLearningCycle,
        adapter: ScientificEnvironmentAdapter,
        *,
        initial_policy: InitialExplorationPolicy | None = None,
        action_guard: ActionGuard | None = None,
    ) -> None:
        if not adapter.environment_id.strip():
            raise ValueError("adapter environment_id must not be empty")
        if not callable(getattr(adapter, "execute_trial", None)):
            raise TypeError("adapter must implement execute_trial for initial observations")
        self.cycle = cycle
        self.adapter = adapter
        self.initial_policy = initial_policy or InitialExplorationPolicy()
        if action_guard is not None and not callable(action_guard):
            raise TypeError("action_guard must be callable or None")
        self.action_guard = action_guard
        self.runner = ScientificExperimentRunner(
            cycle, adapter, action_guard=action_guard
        )

    def run(
        self,
        *,
        candidate_states: tuple[dict[str, str], ...],
        candidate_actions: tuple[str, ...],
        max_trials: int,
        repetitions_per_pair: int = 2,
        initial_trial_budget: int | None = None,
    ) -> ScientificExplorationReport:
        if isinstance(max_trials, bool) or not isinstance(max_trials, int) or max_trials < 1:
            raise ValueError("max_trials must be a positive integer")
        if initial_trial_budget is None:
            initial_trial_budget = min(
                max_trials,
                len(candidate_states) * len(candidate_actions) * repetitions_per_pair,
            )
        if (
            isinstance(initial_trial_budget, bool)
            or not isinstance(initial_trial_budget, int)
            or initial_trial_budget < 1
            or initial_trial_budget > max_trials
        ):
            raise ValueError("initial_trial_budget must be between one and max_trials")

        schedule = self.initial_policy.plan(
            candidate_states=candidate_states,
            candidate_actions=candidate_actions,
            repetitions_per_pair=repetitions_per_pair,
            max_trials=initial_trial_budget,
        )
        cycle_reports: list[ScientificCycleReport] = []
        evaluations: list[ExperimentEvaluation] = []
        # process_observation may already select a proposal as soon as the
        # bootstrap evidence becomes discriminating. Preserve that handoff;
        # otherwise a second selector call would see it as pending and skip it.
        queued_proposals = []
        initial_count = 0
        experiment_count = 0
        stop_reason = "TRIAL_BUDGET_REACHED"
        guard_abstained = False

        for trial in schedule:
            requested_state = dict(trial.state_before)
            if not self._authorize_action(trial.action, requested_state):
                stop_reason = "ACTION_GUARD_ABSTAINED"
                guard_abstained = True
                break
            result = self.adapter.execute_trial(requested_state, trial.action)
            self._validate_result(result, requested_state)
            cycle_report = self.cycle.process_observation(
                environment_id=self.adapter.environment_id,
                state_before=dict(result.state_before),
                action=trial.action,
                outcome=result.outcome,
                source=result.source,
                candidate_states=candidate_states,
                candidate_actions=candidate_actions,
                max_experiments=1,
            )
            cycle_reports.append(cycle_report)
            queued_proposals.extend(
                item.proposal for item in cycle_report.experiment_selection.selected
            )
            initial_count += 1

        while initial_count + experiment_count < max_trials and not guard_abstained:
            selected = None
            while queued_proposals and selected is None:
                candidate = queued_proposals.pop(0)
                if not candidate.is_evaluated:
                    selected = candidate
            if selected is None:
                for action in dict.fromkeys(candidate_actions):
                    report = self.cycle.selector.select(
                        environment_id=self.adapter.environment_id,
                        candidate_states=candidate_states,
                        actions=(action,),
                        max_experiments=1,
                    )
                    if report.selected:
                        selected = report.selected[0].proposal
                        break
            if selected is None:
                stop_reason = "NO_DISCRIMINATING_EXPERIMENT_AVAILABLE"
                break
            try:
                evaluations.append(self.runner.execute(selected))
            except ActionAuthorizationError:
                stop_reason = "ACTION_GUARD_ABSTAINED"
                break
            experiment_count += 1

        return ScientificExplorationReport(
            environment_id=self.adapter.environment_id,
            initial_trials=initial_count,
            discriminating_experiments=experiment_count,
            observations_recorded=initial_count + experiment_count,
            cycle_reports=tuple(cycle_reports),
            experiment_evaluations=tuple(evaluations),
            stop_reason=stop_reason,
        )

    def _authorize_action(
        self, action: str, state_before: dict[str, str]
    ) -> bool:
        """Fail closed before bootstrap trial execution."""
        if self.action_guard is None:
            return False
        authorized = self.action_guard(action, dict(state_before))
        if not isinstance(authorized, bool):
            raise TypeError("action_guard must return a boolean")
        return authorized

    def _validate_result(
        self,
        result: EnvironmentExperimentResult,
        requested_state: dict[str, str],
    ) -> None:
        if not isinstance(result, EnvironmentExperimentResult):
            raise TypeError("adapter must return EnvironmentExperimentResult")
        if result.environment_id != self.adapter.environment_id:
            raise ValueError("adapter result belongs to a different environment")
        if dict(result.state_before) != requested_state:
            raise ValueError("adapter executed from a state different from the requested state")
