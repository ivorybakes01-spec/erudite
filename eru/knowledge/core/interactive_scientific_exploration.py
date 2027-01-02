"""Sequential, observation-only exploration for stateful environments.

Unlike ScientificExplorationSession, this driver never resets or replays a
starting state. It observes the live environment, chooses one currently legal
action, executes it, and then observes the resulting live state.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Mapping, Protocol, runtime_checkable

from eru.knowledge.core.scientific_environment import ActionGuard, EnvironmentExperimentResult
from eru.knowledge.core.scientific_learning import ExperimentEvaluation
from eru.knowledge.core.autonomous_experiment_selector import ExperimentSelectionReport
from eru.knowledge.core.scientific_learning_cycle import ScientificCycleReport, ScientificLearningCycle
from eru.knowledge.core.world_context import WorldContextEngine, WorldContextSnapshot


@runtime_checkable
class InteractiveScientificEnvironmentAdapter(Protocol):
    """Minimal interface to a live environment; hidden state stays adapter-side."""

    @property
    def environment_id(self) -> str:
        """Stable environment scope."""

    @property
    def is_terminal(self) -> bool:
        """Whether the live episode has ended."""

    def observe(self) -> Mapping[str, str]:
        """Return only the currently visible, learner-authorized state."""

    def available_actions(self) -> tuple[str, ...]:
        """Return the actions currently legal in the live state."""

    def execute_action(self, action: str) -> EnvironmentExperimentResult:
        """Execute one currently legal action and return its visible transition."""


ActionPolicy = Callable[[Mapping[str, str], tuple[str, ...]], str | None]


@dataclass(frozen=True)
class InteractiveScientificExplorationReport:
    """Auditable summary of one sequential exploration episode."""

    environment_id: str
    bootstrap_actions: int
    discriminating_experiments: int
    observations_recorded: int
    cycle_reports: tuple[ScientificCycleReport, ...]
    experiment_evaluations: tuple[ExperimentEvaluation, ...]
    final_observation: tuple[tuple[str, str], ...]
    stop_reason: str
    context: WorldContextSnapshot | None = None

    @property
    def actions_executed(self) -> int:
        return self.bootstrap_actions + self.discriminating_experiments


class InteractiveScientificExplorationSession:
    """Explore a stateful environment through a mandatory agency action gate.

    A discriminating proposal is executed only if its exact visible starting
    state and action are still current/legal. The mandatory action_guard is
    called with the exact current action and visible state immediately before
    every environment mutation. A false result stops the session without
    executing. Guard exceptions and invalid return values fail closed.
    """

    def __init__(
        self,
        cycle: ScientificLearningCycle,
        adapter: InteractiveScientificEnvironmentAdapter,
        *,
        action_guard: ActionGuard,
        action_policy: ActionPolicy | None = None,
        use_discriminating_experiments: bool = True,
        context: WorldContextEngine | None = None,
    ) -> None:
        if not adapter.environment_id.strip():
            raise ValueError("adapter environment_id must not be empty")
        for name in ("observe", "available_actions", "execute_action"):
            if not callable(getattr(adapter, name, None)):
                raise TypeError(f"adapter must implement {name}")
        if not callable(action_guard):
            raise TypeError("action_guard must be callable")
        self.cycle = cycle
        self.adapter = adapter
        self.action_policy = action_policy or self._first_legal_action
        self.use_discriminating_experiments = use_discriminating_experiments
        self.action_guard = action_guard
        if context is not None and context.world.environment_id != adapter.environment_id:
            raise ValueError("context environment does not match the live adapter")
        self.context = context

    def run(self, *, max_actions: int) -> InteractiveScientificExplorationReport:
        if isinstance(max_actions, bool) or not isinstance(max_actions, int) or max_actions < 1:
            raise ValueError("max_actions must be a positive integer")

        bootstrap_count = 0
        experiment_count = 0
        cycle_reports: list[ScientificCycleReport] = []
        evaluations: list[ExperimentEvaluation] = []
        stop_reason = "ACTION_BUDGET_REACHED"
        final_observation: dict[str, str] = {}

        while bootstrap_count + experiment_count < max_actions:
            state = self._visible_state(self.adapter.observe())
            final_observation = state
            context_observation_id = self._ensure_context_observation(state)
            if self.adapter.is_terminal:
                stop_reason = "ENVIRONMENT_TERMINAL"
                break

            actions = tuple(self.adapter.available_actions())
            if not actions:
                stop_reason = "NO_LEGAL_ACTIONS"
                break
            if any(not isinstance(action, str) or not action.strip() for action in actions):
                raise ValueError("adapter returned an invalid legal action")

            selection = (
                self.cycle.selector.select(
                    environment_id=self.adapter.environment_id,
                    candidate_states=(dict(state),),
                    actions=actions,
                    max_experiments=1,
                )
                if self.use_discriminating_experiments
                else ExperimentSelectionReport(
                    self.adapter.environment_id, 0, 0, ()
                )
            )
            proposal = selection.selected[0].proposal if selection.selected else None

            if proposal is not None:
                if dict(proposal.state_before) != state or proposal.action not in actions:
                    raise ValueError("selector proposed an action outside the current live state")
                if not self._authorize_action(proposal.action, state):
                    stop_reason = "ACTION_GUARD_ABSTAINED"
                    break
                if not self._revalidate_authorized_action(proposal.action, state):
                    stop_reason = "LIVE_STATE_CHANGED_AFTER_AUTHORIZATION"
                    break
                context_action = self._record_context_action(proposal.action, context_observation_id)
                result = self._execute_and_validate(state, proposal.action)
                self._complete_context_action(context_action)
                evaluations.append(self.cycle.record_experiment_result(
                    proposal.id,
                    result.outcome,
                    source=result.source,
                    state_before=dict(result.state_before),
                ))
                experiment_count += 1
            else:
                action = self._choose_policy_action(state, actions)
                if action is None:
                    stop_reason = "ACTION_POLICY_ABSTAINED"
                    break
                if action not in actions:
                    raise ValueError("action_policy must choose one of the currently legal actions or abstain with None")
                if not self._authorize_action(action, state):
                    stop_reason = "ACTION_GUARD_ABSTAINED"
                    break
                if not self._revalidate_authorized_action(action, state):
                    stop_reason = "LIVE_STATE_CHANGED_AFTER_AUTHORIZATION"
                    break
                context_action = self._record_context_action(action, context_observation_id)
                result = self._execute_and_validate(state, action)
                self._complete_context_action(context_action)
                observation = self.cycle.learning.record_observation(
                    self.adapter.environment_id,
                    dict(result.state_before),
                    action,
                    result.outcome,
                    source=result.source,
                )
                discovery = self.cycle.generator.generate(
                    environment_id=self.adapter.environment_id,
                    action=action,
                )
                # No proposal is executed on this turn. The next loop selects
                # against the newly observed live state.
                cycle_reports.append(ScientificCycleReport(
                    observation, discovery, selection
                ))
                bootstrap_count += 1

        final_observation = self._visible_state(self.adapter.observe())
        if self.adapter.is_terminal:
            stop_reason = "ENVIRONMENT_TERMINAL"

        return InteractiveScientificExplorationReport(
            environment_id=self.adapter.environment_id,
            bootstrap_actions=bootstrap_count,
            discriminating_experiments=experiment_count,
            observations_recorded=bootstrap_count + experiment_count,
            cycle_reports=tuple(cycle_reports),
            experiment_evaluations=tuple(evaluations),
            final_observation=tuple(sorted(final_observation.items())),
            stop_reason=stop_reason,
            context=self.context.build() if self.context is not None else None,
        )

    def _authorize_action(self, action: str, state: Mapping[str, str]) -> bool:
        """Run the mandatory agency gate immediately before execution."""
        result = self.action_guard(action, dict(state))
        if not isinstance(result, bool):
            raise TypeError("action_guard must return a boolean")
        return result

    def _revalidate_authorized_action(
        self, action: str, authorized_state: Mapping[str, str]
    ) -> bool:
        """Reject a state/action change that occurred while authorization ran.

        The adapter must still validate atomically inside execute_action(); this
        second observation closes the orchestration-level authorization gap.
        """
        if self.adapter.is_terminal:
            return False
        current_state = self._visible_state(self.adapter.observe())
        if current_state != dict(authorized_state):
            return False
        current_actions = tuple(self.adapter.available_actions())
        if any(
            not isinstance(item, str) or not item.strip()
            for item in current_actions
        ):
            raise ValueError("adapter returned an invalid legal action")
        return action in current_actions

    def _choose_policy_action(
        self, state: Mapping[str, str], actions: tuple[str, ...]
    ) -> str | None:
        contextual = getattr(self.action_policy, "choose_with_context", None)
        if self.context is not None and callable(contextual):
            return contextual(dict(state), actions, self.context.build())
        return self.action_policy(dict(state), actions)

    def _ensure_context_observation(self, state: Mapping[str, str]) -> str | None:
        if self.context is None:
            return None
        observations = self.context.world.observations()
        normalized = tuple(sorted(dict(state).items()))
        if observations and observations[-1].values == normalized:
            return observations[-1].id
        observation, _ = self.context.world.observe(
            state, source=f"{self.adapter.environment_id}:visible-state"
        )
        return observation.id

    def _record_context_action(self, action: str, before_observation_id: str | None) -> str | None:
        if self.context is None or before_observation_id is None:
            return None
        return self.context.record_action(
            action, before_observation_id=before_observation_id
        ).id

    def _complete_context_action(self, action_id: str | None) -> None:
        if self.context is None or action_id is None:
            return
        visible_after = self._visible_state(self.adapter.observe())
        observation, _ = self.context.world.observe(
            visible_after, source=f"{self.adapter.environment_id}:visible-state"
        )
        self.context.complete_action(action_id, observation.id)

    def _execute_and_validate(
        self, expected_state: dict[str, str], action: str
    ) -> EnvironmentExperimentResult:
        result = self.adapter.execute_action(action)
        if not isinstance(result, EnvironmentExperimentResult):
            raise TypeError("adapter must return EnvironmentExperimentResult")
        if result.environment_id != self.adapter.environment_id:
            raise ValueError("adapter result belongs to a different environment")
        actual_before = dict(result.state_before)
        # Adapters may add grounded transition context (for example, the
        # target object's identity and player-relative position). The live
        # observation must still match exactly on every field it exposed.
        if any(actual_before.get(key) != value for key, value in expected_state.items()):
            raise ValueError("adapter executed from a state different from the current observation")
        return result

    @staticmethod
    def _visible_state(state: Mapping[str, str]) -> dict[str, str]:
        visible = dict(state)
        if any(
            not isinstance(key, str) or not isinstance(value, str)
            or not key.strip() or not value.strip()
            for key, value in visible.items()
        ):
            raise ValueError("visible state keys and values must be non-empty strings")
        return visible

    @staticmethod
    def _first_legal_action(
        state: Mapping[str, str], actions: tuple[str, ...]
    ) -> str:
        return actions[0]
