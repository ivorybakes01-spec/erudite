"""Feed live, visible environment snapshots into the world-task cycle.

The session observes only the adapter's public observation surface. It never
requests hidden state, chooses actions, executes actions, or converts omitted
fields into negative facts. Call observe_environment again after the external
environment changes to reconsider investigation opportunities.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Protocol

from eru.knowledge.core.world_model import WorldChange, WorldModel, WorldObservation
from eru.knowledge.core.world_context import WorldContextEngine, WorldContextSnapshot
from eru.knowledge.core.world_task_cycle import WorldTaskCycle, WorldTaskCycleReport


class ObservableEnvironment(Protocol):
    """Minimal public observation contract required by this session."""

    environment_id: str

    def observe(self) -> Mapping[str, str]:
        """Return the currently visible state as string key/value pairs."""


@dataclass(frozen=True)
class WorldTaskObservationReport:
    """One live snapshot and the resulting bounded task review."""

    observation: WorldObservation
    changes: tuple[WorldChange, ...]
    cycle: WorldTaskCycleReport
    context: WorldContextSnapshot | None = None


class WorldTaskObservationSession:
    """Connect repeated environment observations to task generation/ranking.

    This is deliberately passive. The caller or a separate policy controls
    when observations happen and which environment actions, if any, occur.
    """

    def __init__(
        self,
        world: WorldModel,
        cycle: WorldTaskCycle | None = None,
        context: WorldContextEngine | None = None,
    ) -> None:
        if not isinstance(world, WorldModel):
            raise TypeError("world must be a WorldModel")
        if context is not None and context.world is not world:
            raise ValueError("context engine must reference the same world model")
        self.world = world
        self.cycle = cycle or WorldTaskCycle()
        self.context = context

    def record(
        self,
        values: Mapping[str, str],
        *,
        source: str,
        observed_at: str | None = None,
        max_proposals: int = 20,
        max_ranked: int | None = None,
    ) -> WorldTaskObservationReport:
        """Record one supplied visible snapshot, then regenerate and rerank."""
        observation, changes = self.world.observe(
            values, source=source, observed_at=observed_at
        )
        review = self.cycle.review(
            self.world,
            max_proposals=max_proposals,
            max_ranked=max_ranked,
        )
        context_view = self.context.build() if self.context is not None else None
        return WorldTaskObservationReport(observation, changes, review, context_view)

    def observe_environment(
        self,
        environment: ObservableEnvironment,
        *,
        source: str | None = None,
        observed_at: str | None = None,
        max_proposals: int = 20,
        max_ranked: int | None = None,
    ) -> WorldTaskObservationReport:
        """Read one adapter snapshot without accessing or executing actions."""
        environment_id = getattr(environment, "environment_id", None)
        if environment_id != self.world.environment_id:
            raise ValueError("environment ID does not match this world model")
        observe = getattr(environment, "observe", None)
        if not callable(observe):
            raise TypeError("environment must provide a callable observe() method")
        values = observe()
        if not isinstance(values, Mapping):
            raise TypeError("environment.observe() must return a mapping")
        observation_source = source or type(environment).__name__
        return self.record(
            values,
            source=observation_source,
            observed_at=observed_at,
            max_proposals=max_proposals,
            max_ranked=max_ranked,
        )
