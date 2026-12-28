"""Evidence-preserving reasoning bridge from live Minecraft samples to Eru planning.

Minecraft telemetry is stored as observation evidence in a snapshot-specific
context. A later sample gets a new context, so stale positions cannot silently
remain current during planning. Planning is proposal-only; execution is a
separate, explicitly invoked first-step operation.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Mapping, Sequence

from eru.knowledge.core.planning import (
    ActionSchema,
    PlanResult,
    PlanningPattern,
    plan_to_goal,
    plan_to_goals,
)
from eru.knowledge.core.semantic_core import EvidenceOrigin, EvidenceStance
from eru.knowledge.core.triple_reasoner import TripleReasoner
from eru.runtime.cbit_planning import parse_goal, parse_goals
from eru.runtime.minecraft_agent import (
    MinecraftActionBinding,
    MinecraftAgentRuntime,
    MinecraftPlanExecution,
    MinecraftPlanExecutor,
    MinecraftRawSnapshot,
)

_LABEL_PART = re.compile(r"[^A-Z0-9_]+")


def _label(value: object, prefix: str) -> str:
    """Make a stable, readable CBit label from an external telemetry value."""
    normalized = _LABEL_PART.sub("_", str(value).upper()).strip("_")
    if not normalized:
        normalized = "UNKNOWN"
    if normalized[0].isdigit():
        normalized = "N_" + normalized
    return f"{prefix}_{normalized}"[:120]


def _coordinate_label(position: Sequence[float]) -> str:
    if len(position) != 3 or any(not math.isfinite(float(value)) for value in position):
        raise ValueError("position must contain three finite coordinates")
    # Minecraft movement and block occupancy are planned on block coordinates.
    x, y, z = (math.floor(float(value)) for value in position)
    def axis(value: int) -> str:
        return f"P{value}" if value >= 0 else f"N{abs(value)}"
    return f"MC_POS_X{axis(x)}_Y{axis(y)}_Z{axis(z)}"


@dataclass(frozen=True)
class MinecraftObservation:
    """One immutable semantic view of a telemetry sample."""

    snapshot_id: str
    context: str
    observed_at_ms: int
    dimension: str
    biome: str | None
    player_position: tuple[float, float, float]
    block_count: int
    entity_count: int
    fact_strings: frozenset[str]


@dataclass(frozen=True)
class MinecraftPlanProposal:
    """A bounded Eru plan plus the exact observation context it used."""

    observation: MinecraftObservation
    result: PlanResult


@dataclass(frozen=True)
class MinecraftEffectAssessment:
    """A cautious comparison between expected effects and a later sample."""

    status: str
    expected_effects: tuple[str, ...]
    observed_effects: tuple[str, ...]
    snapshots_after_action: int


class MinecraftReasoningSession:
    """Connect telemetry, provenance-bearing Eru evidence, planning and input.

    The session never treats a sample as timeless world truth. Each sample is
    asserted only in its own context, with OBSERVATION provenance. Plans use
    only the latest sample's context unless the caller explicitly names one.
    """

    def __init__(
        self,
        *,
        runtime: MinecraftAgentRuntime | None = None,
        reasoner: TripleReasoner | None = None,
    ) -> None:
        self.runtime = runtime
        self.reasoner = reasoner or TripleReasoner()
        self.executor = MinecraftPlanExecutor(runtime) if runtime is not None else None
        self._sequence = 0
        self._latest: MinecraftObservation | None = None
        self._observations: list[MinecraftObservation] = []
        self._last_execution: tuple[MinecraftPlanExecution, int] | None = None

    @property
    def latest_observation(self) -> MinecraftObservation | None:
        return self._latest

    @property
    def observations(self) -> tuple[MinecraftObservation, ...]:
        return tuple(self._observations)

    def receive(self, payload: object) -> MinecraftObservation:
        """Receive through the existing archive/event bridge, then reason over it."""
        if self.runtime is None:
            raise RuntimeError("receive requires a MinecraftAgentRuntime")
        snapshot = self.runtime.receive(payload)
        return self.observe(snapshot)

    def observe(self, snapshot: MinecraftRawSnapshot) -> MinecraftObservation:
        """Add one telemetry sample as direct observation evidence."""
        if not isinstance(snapshot, MinecraftRawSnapshot):
            raise TypeError("snapshot must be a validated MinecraftRawSnapshot")
        self._sequence += 1
        player = snapshot.player
        dimension = snapshot.dimension or "UNKNOWN_DIMENSION"
        world = player.get("world_id", player.get("world", "UNKNOWN_WORLD"))
        context = (
            f"minecraft:{_label(world, 'WORLD').lower()}:"
            f"{_label(dimension, 'DIMENSION').lower()}:"
            f"sample:{self._sequence}:{snapshot.observed_at_ms}"
        )
        player_entity = self.reasoner.entity("MINECRAFT_PLAYER")
        facts: set[str] = set()

        def assert_fact(predicate: str, subject_label: str, object_label: str) -> None:
            subject = self.reasoner.entity(subject_label)
            obj = self.reasoner.entity(object_label)
            triple = self.reasoner.create_triple(
                subject, predicate, obj, context=context
            )
            self.reasoner.add_evidence(
                triple.id,
                EvidenceStance.SUPPORTS,
                f"minecraft-telemetry:{snapshot.observed_at_ms}:{self._sequence}",
                1.0,
                content=(
                    f"Direct Fabric telemetry sample {self._sequence}; "
                    f"snapshot time={snapshot.observed_at_ms}ms. "
                    "This records what the sensor reported, not timeless truth."
                ),
                origin=EvidenceOrigin.OBSERVATION,
            )
            facts.add(
                f"({predicate} SUBJECT={subject_label} OBJECT={object_label})"
            )

        position_label = _coordinate_label(snapshot.player_position)
        assert_fact("PLAYER_AT", "MINECRAFT_PLAYER", position_label)

        if snapshot.dimension:
            assert_fact(
                "PLAYER_IN_DIMENSION",
                "MINECRAFT_PLAYER",
                _label(snapshot.dimension, "DIMENSION"),
            )
        if snapshot.biome:
            assert_fact(
                "PLAYER_IN_BIOME",
                "MINECRAFT_PLAYER",
                _label(snapshot.biome, "BIOME"),
            )

        for numeric_field, predicate, prefix in (
            ("health", "PLAYER_HEALTH_VALUE", "HEALTH"),
            ("hunger", "PLAYER_HUNGER_VALUE", "HUNGER"),
            ("armor", "PLAYER_ARMOR_VALUE", "ARMOR"),
            ("xp_level", "PLAYER_XP_LEVEL", "XP_LEVEL"),
        ):
            value = player.get(numeric_field)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if math.isfinite(float(value)):
                    assert_fact(
                        predicate,
                        "MINECRAFT_PLAYER",
                        _label(str(value).replace(".", "_"), prefix),
                    )

        for block in snapshot.blocks:
            position = _coordinate_label(block["pos"])
            block_type = _label(block["id"], "BLOCK")
            assert_fact("BLOCK_AT", block_type, position)

        for entity in snapshot.entities:
            entity_position = _coordinate_label(entity["pos"])
            identity = entity.get("uuid", entity.get("id", "UNKNOWN_ENTITY"))
            entity_label = _label(identity, "ENTITY")
            assert_fact("ENTITY_AT", entity_label, entity_position)
            assert_fact(
                "ENTITY_TYPE",
                entity_label,
                _label(entity["id"], "ENTITY_TYPE"),
            )

        observation = MinecraftObservation(
            snapshot_id=f"minecraft-sample-{self._sequence}",
            context=context,
            observed_at_ms=snapshot.observed_at_ms,
            dimension=dimension,
            biome=snapshot.biome,
            player_position=snapshot.player_position,
            block_count=len(snapshot.blocks),
            entity_count=len(snapshot.entities),
            fact_strings=frozenset(facts),
        )
        self._latest = observation
        self._observations.append(observation)
        return observation

    def plan(
        self,
        goal: str,
        actions: tuple[ActionSchema, ...],
        *,
        max_depth: int = 8,
        max_states: int = 2_000,
        max_cost: float | None = None,
        max_plans: int = 3,
    ) -> MinecraftPlanProposal:
        """Plan toward one explicit CBit goal using only the selected sample."""
        observation = self._require_observation()
        pattern, requested_context = parse_goal(goal)
        context = requested_context or observation.context
        result = plan_to_goal(
            self.reasoner,
            actions,
            pattern,
            context=context,
            max_depth=max_depth,
            max_states=max_states,
            max_cost=max_cost,
            max_plans=max_plans,
        )
        return MinecraftPlanProposal(observation, result)

    def plan_all(
        self,
        goals: str,
        actions: tuple[ActionSchema, ...],
        *,
        max_depth: int = 8,
        max_states: int = 2_000,
        max_cost: float | None = None,
        max_plans: int = 3,
    ) -> MinecraftPlanProposal:
        """Plan for all AND-connected explicit goals in the current sample."""
        observation = self._require_observation()
        patterns, requested_context = parse_goals(goals)
        context = requested_context or observation.context
        result = plan_to_goals(
            self.reasoner,
            actions,
            patterns,
            context=context,
            max_depth=max_depth,
            max_states=max_states,
            max_cost=max_cost,
            max_plans=max_plans,
        )
        return MinecraftPlanProposal(observation, result)

    def execute_first(
        self,
        proposal: MinecraftPlanProposal,
        bindings: Mapping[str, MinecraftActionBinding],
        *,
        reason: str,
    ) -> MinecraftPlanExecution | None:
        """Execute one approved first step; never auto-chain the remaining plan."""
        if self.executor is None:
            raise RuntimeError("execution requires a MinecraftAgentRuntime")
        if proposal.observation != self._require_observation():
            raise ValueError("refusing to execute a plan from a stale observation")
        if not proposal.result.found:
            raise ValueError("Eru did not find a plan for this goal")
        execution = self.executor.execute_next(
            proposal.result, bindings, reason=reason
        )
        if execution is not None:
            self._last_execution = (execution, self._sequence)
        return execution

    def assess_last_execution(self) -> MinecraftEffectAssessment:
        """Compare expected planner effects with a fresh sample, without overclaiming."""
        if self._last_execution is None:
            raise RuntimeError("there is no recorded plan execution to assess")
        execution, sequence_at_action = self._last_execution
        later = self._sequence - sequence_at_action
        if later <= 0:
            return MinecraftEffectAssessment(
                "WAITING_FOR_NEW_OBSERVATION",
                execution.expected_effects,
                (),
                0,
            )
        current = self._require_observation()
        observed = tuple(
            effect
            for effect in execution.expected_effects
            if effect in current.fact_strings
        )
        if execution.expected_effects and len(observed) == len(execution.expected_effects):
            status = "EXPECTED_EFFECTS_OBSERVED"
        elif observed:
            status = "SOME_EXPECTED_EFFECTS_OBSERVED"
        else:
            status = "EXPECTED_EFFECTS_NOT_OBSERVED"
        return MinecraftEffectAssessment(
            status,
            execution.expected_effects,
            observed,
            later,
        )

    @staticmethod
    def explain(proposal: MinecraftPlanProposal) -> tuple[str, ...]:
        """Render a compact, inspectable explanation of a planner result."""
        result = proposal.result
        if not result.found:
            return (
                f"No plan found for {result.goal}.",
                f"Planner stop reason: {result.stop_reason or 'unspecified'}.",
                f"Explored states: {result.explored_states}.",
                "No keyboard input was sent.",
            )
        lines = [
            f"Goal: {result.goal}",
            f"Observation: {proposal.observation.snapshot_id}",
            f"Context: {proposal.observation.context}",
            f"Total cost: {result.total_cost}",
            f"Explored states: {result.explored_states}",
        ]
        for index, step in enumerate(result.steps, start=1):
            bindings = ", ".join(f"{key}={value}" for key, value in step.bindings)
            lines.append(
                f"{index}. {step.action}"
                + (f" [{bindings}]" if bindings else "")
                + f" -> {', '.join(step.effects)}"
            )
        if result.alternatives:
            lines.append(f"Alternative plans available: {len(result.alternatives)}")
        lines.append("This is a proposal; execution requires a separate explicit call.")
        return tuple(lines)

    def _require_observation(self) -> MinecraftObservation:
        if self._latest is None:
            raise RuntimeError("no Minecraft telemetry has been observed yet")
        return self._latest
