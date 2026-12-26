"""Rank proposed world investigations without executing or accepting them."""

from __future__ import annotations

from dataclasses import dataclass

from eru.knowledge.core.operation_selection import OperationProposal
from eru.knowledge.core.world_task_generation import WorldTask, WorldTaskKind, WorldTaskStatus


@dataclass(frozen=True)
class WorldTaskEvaluation:
    task_id: str
    proposal: OperationProposal
    rank: int

    @property
    def utility(self) -> float:
        return self.proposal.utility


@dataclass(frozen=True)
class WorldTaskEvaluationReport:
    tasks_considered: int
    eligible_count: int
    ranked: tuple[WorldTaskEvaluation, ...]

    @property
    def selected_task_id(self) -> str | None:
        return self.ranked[0].task_id if self.ranked else None


# These are explicit policy defaults, not learned probabilities or claims about
# the world. The values express the relative usefulness and uncertainty of
# each generic investigation type. Step budget and provenance affect cost.
_TASK_PROFILES: dict[WorldTaskKind, tuple[float, float, float, float, str]] = {
    WorldTaskKind.IDENTIFY_ENTITY: (
        0.45, 0.75, 0.05, 0.15,
        "Resolving an unnamed entity can make later observations interpretable.",
    ),
    WorldTaskKind.CLASSIFY_ENTITY: (
        0.55, 0.80, 0.10, 0.25,
        "A supported type classification would organize the entity without assuming its properties.",
    ),
    WorldTaskKind.INVESTIGATE_CHANGE: (
        0.70, 0.90, 0.30, 0.45,
        "Comparing the recorded states may clarify a change; its cause must remain unresolved unless evidence supports one.",
    ),
    WorldTaskKind.OBSERVE_PROPERTY: (
        0.60, 0.80, 0.10, 0.25,
        "Measuring an unobserved property may reduce uncertainty without transferring the reference entity's value.",
    ),
}


class WorldTaskEvaluator:
    """Rank proposed investigations using the same utility model as reasoning operations.

    Evaluation is read-only: it does not change task status, create beliefs,
    choose actions, or invoke the planner. Scores are transparent policy
    estimates, not probabilities or guarantees of learning.
    """

    def evaluate(
        self,
        tasks: tuple[WorldTask, ...],
        *,
        max_tasks: int | None = None,
    ) -> WorldTaskEvaluationReport:
        if not isinstance(tasks, tuple) or any(
            not isinstance(task, WorldTask) for task in tasks
        ):
            raise TypeError("tasks must be a tuple of WorldTask records")
        if len({task.id for task in tasks}) != len(tasks):
            raise ValueError("world task IDs must be unique")
        if max_tasks is not None and (
            isinstance(max_tasks, bool) or not isinstance(max_tasks, int) or max_tasks < 1
        ):
            raise ValueError("max_tasks must be a positive integer")

        eligible = tuple(
            task for task in tasks if task.status is WorldTaskStatus.PROPOSED
        )
        evaluations: list[tuple[WorldTask, OperationProposal]] = []
        for task in eligible:
            progress, relevance, risk, base_cost, reason = _TASK_PROFILES[task.kind]
            # Longer budgets and more evidence references require more work;
            # both are bounded so cost cannot dominate the ranking unchecked.
            cost = min(
                1.0,
                base_cost + 0.05 * (task.step_budget - 1)
                + 0.025 * (len(task.evidence_observation_ids) - 1),
            )
            rationale = (
                f"{reason} Evidence observations: "
                f"{len(task.evidence_observation_ids)}; required output: "
                f"{', '.join(task.required_output) or 'unspecified'}."
            )
            proposal = OperationProposal(
                name=f"world-task:{task.id}",
                rationale=rationale,
                expected_progress=progress,
                relevance=relevance,
                risk=risk,
                cost=cost,
            )
            evaluations.append((task, proposal))

        evaluations.sort(
            key=lambda item: (
                -item[1].utility,
                -item[1].relevance,
                -item[1].expected_progress,
                item[1].cost,
                item[0].id,
            )
        )
        if max_tasks is not None:
            evaluations = evaluations[:max_tasks]
        ranked = tuple(
            WorldTaskEvaluation(task.id, proposal, index)
            for index, (task, proposal) in enumerate(evaluations, start=1)
        )
        return WorldTaskEvaluationReport(
            tasks_considered=len(tasks),
            eligible_count=len(eligible),
            ranked=ranked,
        )
