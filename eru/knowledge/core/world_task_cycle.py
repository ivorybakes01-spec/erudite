"""Coordinate proposal generation, evaluation, and explicit task acceptance.

This is an intention-management layer only. It does not create beliefs,
select environment actions, invoke the planner, or execute investigations.
"""
from __future__ import annotations

from dataclasses import dataclass

from eru.knowledge.core.world_model import WorldModel
from eru.knowledge.core.world_task_evaluation import (
    WorldTaskEvaluationReport,
    WorldTaskEvaluator,
)
from eru.knowledge.core.world_task_generation import (
    WorldTask,
    WorldTaskGenerator,
    WorldTaskStatus,
)


@dataclass(frozen=True)
class WorldTaskCycleReport:
    """One bounded review of the current world's open investigation tasks."""

    environment_id: str
    newly_proposed: tuple[WorldTask, ...]
    evaluation: WorldTaskEvaluationReport

    @property
    def selected_task_id(self) -> str | None:
        """Return the highest-ranked proposal; this does not accept it."""
        return self.evaluation.selected_task_id


class WorldTaskCycle:
    """Join world-task generation and ranking behind an explicit decision gate.

    A caller reviews the report, then may explicitly accept a proposal. Task
    acceptance is not execution: a separate agent/planner must decide whether
    and how the investigation can safely be pursued.
    """

    def __init__(
        self,
        generator: WorldTaskGenerator | None = None,
        evaluator: WorldTaskEvaluator | None = None,
    ) -> None:
        self.generator = generator or WorldTaskGenerator()
        self.evaluator = evaluator or WorldTaskEvaluator()
        self._last_report: WorldTaskCycleReport | None = None

    def review(
        self,
        world: WorldModel,
        *,
        max_proposals: int = 20,
        max_ranked: int | None = None,
    ) -> WorldTaskCycleReport:
        """Generate newly visible opportunities and rank all proposed tasks."""
        if not isinstance(world, WorldModel):
            raise TypeError("world must be a WorldModel")
        newly_proposed = self.generator.generate(
            world, max_proposals=max_proposals
        )
        evaluation = self.evaluator.evaluate(
            self.generator.tasks(), max_tasks=max_ranked
        )
        report = WorldTaskCycleReport(
            environment_id=world.environment_id,
            newly_proposed=newly_proposed,
            evaluation=evaluation,
        )
        self._last_report = report
        return report

    def accept(self, task_id: str) -> WorldTask:
        """Explicitly accept a currently proposed task; never execute it."""
        if self._last_report is None:
            raise RuntimeError("review the world before accepting a task")
        if not any(item.task_id == task_id for item in self._last_report.evaluation.ranked):
            raise ValueError("task must appear in the latest ranked review")
        return self.generator.transition(task_id, WorldTaskStatus.ACCEPTED)

    @property
    def latest_report(self) -> WorldTaskCycleReport | None:
        """Return the latest review, if one has been performed."""
        return self._last_report

    def tasks(self) -> tuple[WorldTask, ...]:
        """Return the generator's current task ledger."""
        return self.generator.tasks()
