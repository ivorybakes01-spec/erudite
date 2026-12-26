"""Choose bounded investigations and formulate requests for new observations.

This policy can autonomously accept sufficiently useful proposed tasks, but
acceptance only creates a structured observation request. It never reads the
environment, selects an action, calls a planner, or executes anything.
"""
from __future__ import annotations

from dataclasses import dataclass

from eru.knowledge.core.world_task_cycle import WorldTaskCycle, WorldTaskCycleReport
from eru.knowledge.core.world_task_generation import (
    WorldTask,
    WorldTaskKind,
    WorldTaskStatus,
)


@dataclass(frozen=True)
class WorldObservationRequest:
    """A precise information request for an external observer or user."""

    task_id: str
    environment_id: str
    target_kind: str
    target_id: str
    question: str
    required_output: tuple[str, ...]
    evidence_observation_ids: tuple[str, ...]


@dataclass(frozen=True)
class WorldTaskDecision:
    """One transparent accept/defer decision."""

    task_id: str
    utility: float
    accepted: bool
    reason: str
    request: WorldObservationRequest | None = None


@dataclass(frozen=True)
class WorldTaskPursuitReport:
    """Bounded decisions made from one task-cycle review."""

    decisions: tuple[WorldTaskDecision, ...]

    @property
    def accepted_task_ids(self) -> tuple[str, ...]:
        return tuple(item.task_id for item in self.decisions if item.accepted)

    @property
    def observation_requests(self) -> tuple[WorldObservationRequest, ...]:
        return tuple(
            item.request for item in self.decisions
            if item.request is not None
        )


def observation_request_for(task: WorldTask) -> WorldObservationRequest:
    """Translate an accepted task into a question, not an environment action."""
    if task.status is not WorldTaskStatus.ACCEPTED:
        raise ValueError("an observation request requires an accepted task")

    if task.kind is WorldTaskKind.IDENTIFY_ENTITY:
        target_kind = "ENTITY"
        target_id = task.target_entity_id
        question = "What identifiable information is visible about this entity?"
    elif task.kind is WorldTaskKind.CLASSIFY_ENTITY:
        target_kind = "ENTITY_TYPE"
        target_id = task.target_entity_id
        question = "What type, if any, is supported by the visible evidence?"
    elif task.kind is WorldTaskKind.INVESTIGATE_CHANGE:
        target_kind = "STATE_KEY"
        target_id = task.state_key
        question = (
            f"What is currently observable for {task.state_key!r}, and what "
            "evidence, if any, explains the recorded change? Do not assume a cause."
        )
    elif task.kind is WorldTaskKind.OBSERVE_PROPERTY:
        target_kind = "ENTITY_PROPERTY"
        target_id = task.target_entity_id
        question = (
            f"What value, if any, is directly observable for property "
            f"{task.property_name!r} on this entity?"
        )
    else:  # Defensive against future task kinds lacking an observation mapping.
        raise ValueError(f"no observation-request mapping for task kind {task.kind!r}")

    if not target_id:
        raise ValueError("task is missing the target needed for its observation request")
    return WorldObservationRequest(
        task_id=task.id,
        environment_id=task.environment_id,
        target_kind=target_kind,
        target_id=target_id,
        question=question,
        required_output=task.required_output,
        evidence_observation_ids=task.evidence_observation_ids,
    )


class WorldTaskPursuitPolicy:
    """Accept the highest-ranked proposals above a transparent utility floor.

    The utility threshold is a policy setting, not a probability. Each accepted
    task becomes an observation request for an external observer. The policy
    deliberately has no environment or action-execution interface.
    """

    def __init__(
        self,
        *,
        minimum_utility: float = 0.0,
        max_acceptances: int = 1,
    ) -> None:
        if isinstance(minimum_utility, bool) or not isinstance(minimum_utility, (int, float)):
            raise TypeError("minimum_utility must be numeric")
        if not -1.0 <= minimum_utility <= 1.0:
            raise ValueError("minimum_utility must be between -1 and 1")
        if (
            isinstance(max_acceptances, bool)
            or not isinstance(max_acceptances, int)
            or max_acceptances < 1
        ):
            raise ValueError("max_acceptances must be a positive integer")
        self.minimum_utility = float(minimum_utility)
        self.max_acceptances = max_acceptances

    def decide(
        self,
        report: WorldTaskCycleReport,
        cycle: WorldTaskCycle,
    ) -> WorldTaskPursuitReport:
        """Accept at most the configured number of top proposals; defer others."""
        if not isinstance(report, WorldTaskCycleReport):
            raise TypeError("report must be a WorldTaskCycleReport")
        if not isinstance(cycle, WorldTaskCycle):
            raise TypeError("cycle must be a WorldTaskCycle")

        if cycle.latest_report is not report:
            raise ValueError("pursuit decisions require the cycle's latest review report")

        ledger = {task.id: task for task in cycle.tasks()}
        decisions: list[WorldTaskDecision] = []
        accepted_count = 0
        for ranked in report.evaluation.ranked:
            task = ledger.get(ranked.task_id)
            if task is None or task.status is not WorldTaskStatus.PROPOSED:
                continue
            if ranked.utility < self.minimum_utility:
                decisions.append(WorldTaskDecision(
                    task.id, ranked.utility, False,
                    "UTILITY_BELOW_MINIMUM",
                ))
                continue
            if accepted_count >= self.max_acceptances:
                decisions.append(WorldTaskDecision(
                    task.id, ranked.utility, False,
                    "ACCEPTANCE_BUDGET_REACHED",
                ))
                continue
            accepted = cycle.accept(task.id)
            request = observation_request_for(accepted)
            decisions.append(WorldTaskDecision(
                task.id, ranked.utility, True,
                "ACCEPTED_FOR_OBSERVATION",
                request,
            ))
            accepted_count += 1
        return WorldTaskPursuitReport(tuple(decisions))
