"""Evidence-preserving reasoning bridge from live Minecraft samples to Eru planning.

Minecraft telemetry is stored as observation evidence in a snapshot-specific
context. A later sample gets a new context, so stale positions cannot silently
remain current during planning. Planning is proposal-only; execution is a
separate, explicitly invoked first-step operation.
"""
from __future__ import annotations

import argparse
import math
import queue
import re
import threading
import time
from uuid import uuid4
from dataclasses import dataclass
from typing import Mapping, Sequence
from functools import wraps

from eru.knowledge.core.planning import (
    ActionSchema,
    PlanResult,
    PlanningPattern,
    plan_to_goal,
    plan_to_goals,
)
from eru.knowledge.core.semantic_core import EvidenceOrigin, EvidenceStance
from eru.knowledge.core.triple_reasoner import TripleReasoner
from eru.knowledge.core.triple_rules import TripleRuleEngine
from eru.domains import DomainPackage
from eru.runtime.cbit_planning import parse_action_schema, parse_goal, parse_goals
from eru.runtime.minecraft_navigation import (
    MinecraftNavigationProfile,
    MinecraftRoute,
    find_local_route,
    keys_for_world_step,
)
from eru.runtime.minecraft_agent import (
    MinecraftActionBinding,
    MinecraftAgentRuntime,
    MinecraftKeyboardController,
    MinecraftPlanExecution,
    MinecraftPlanExecutor,
    MinecraftRawSnapshot,
    MinecraftSnapshotPoller,
    MinecraftSnapshotServer,
)

_LABEL_PART = re.compile(r"[^A-Z0-9_]+")


def _synchronized(method):
    """Serialize telemetry callbacks against interactive planning/execution."""
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapped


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
class MinecraftNavigationStep:
    """One camera-relative, bounded movement proposal from a fresh route."""

    observation: MinecraftObservation
    route: MinecraftRoute
    keys: tuple[str, ...]
    hold_seconds: float


@dataclass(frozen=True)
class MinecraftForceMove:
    """One unverified, explicitly approved camera-relative movement input."""

    observation: MinecraftObservation
    direction: str
    keys: tuple[str, ...]
    hold_seconds: float
    delay_seconds: float = 0.0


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
        domain_package: DomainPackage | None = None,
        navigation_profile: MinecraftNavigationProfile | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self.runtime = runtime
        self.reasoner = reasoner or TripleReasoner()
        self.domain_package = domain_package
        self.navigation_profile = navigation_profile
        self._latest_snapshot: MinecraftRawSnapshot | None = None
        self._latest_received_monotonic: float | None = None
        self._telemetry_receipt_sequence = 0
        self._last_execution_receipt_sequence = 0
        self.executor = MinecraftPlanExecutor(runtime) if runtime is not None else None
        self._sequence = 0
        self._latest: MinecraftObservation | None = None
        self._observations: list[MinecraftObservation] = []
        self._last_execution: tuple[MinecraftPlanExecution, int] | None = None

    @property
    @_synchronized
    def latest_observation(self) -> MinecraftObservation | None:
        return self._latest

    @property
    @_synchronized
    def observations(self) -> tuple[MinecraftObservation, ...]:
        return tuple(self._observations)

    @_synchronized
    def receive(self, payload: object) -> MinecraftObservation:
        """Receive through the archive bridge and avoid double-ingesting callbacks."""
        if self.runtime is None:
            raise RuntimeError("receive requires a MinecraftAgentRuntime")
        sequence_before = self._sequence
        snapshot = self.runtime.receive(payload)
        if self._sequence > sequence_before and self._latest is not None:
            return self._latest
        return self.observe(snapshot)

    @_synchronized
    def note_telemetry_received(self) -> None:
        """Record arrival time independently of slower semantic processing."""
        self._latest_received_monotonic = time.monotonic()
        self._telemetry_receipt_sequence += 1

    @_synchronized
    def observe(
        self,
        snapshot: MinecraftRawSnapshot,
        *,
        update_telemetry_time: bool = True,
    ) -> MinecraftObservation:
        """Add one telemetry sample as direct observation evidence.

        The CLI's background reasoning worker passes update_telemetry_time=False:
        the reception callback has already recorded the actual arrival time, and
        delayed processing must not make an old sample appear fresh.
        """
        if not isinstance(snapshot, MinecraftRawSnapshot):
            raise TypeError("snapshot must be a validated MinecraftRawSnapshot")
        self._sequence += 1
        self._latest_snapshot = snapshot
        if update_telemetry_time:
            self._latest_received_monotonic = time.monotonic()
            self._telemetry_receipt_sequence += 1
        player = snapshot.player
        dimension = snapshot.dimension or "UNKNOWN_DIMENSION"
        world = player.get("world_id", player.get("world", "UNKNOWN_WORLD"))
        context = (
            f"minecraft:{_label(world, 'WORLD').lower()}:"
            f"{_label(dimension, 'DIMENSION').lower()}:"
            f"sample:{self._sequence}:{snapshot.observed_at_ms}"
        )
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
            facts.add(f"({subject_label} {predicate} {object_label})")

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

        for numeric_field, aliases, predicate, prefix in (
            ("health", (), "PLAYER_HEALTH_VALUE", "HEALTH"),
            ("hunger", ("food",), "PLAYER_HUNGER_VALUE", "HUNGER"),
            ("armor", (), "PLAYER_ARMOR_VALUE", "ARMOR"),
            ("xp_level", ("xpLevel",), "PLAYER_XP_LEVEL", "XP_LEVEL"),
        ):
            value = player.get(numeric_field)
            if value is None:
                value = next((player.get(alias) for alias in aliases if player.get(alias) is not None), None)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if math.isfinite(float(value)):
                    assert_fact(
                        predicate,
                        "MINECRAFT_PLAYER",
                        _label(str(value).replace(".", "_"), prefix),
                    )

        # Inventory and status are copied from the telemetry sample as
        # observation evidence. Malformed entries are skipped, never guessed.
        inventory = player.get("inventory")
        if isinstance(inventory, list):
            for item in inventory:
                if not isinstance(item, dict):
                    continue
                item_id = item.get("id")
                count = item.get("count")
                slot = item.get("slot")
                if (
                    not isinstance(item_id, str)
                    or not item_id
                    or isinstance(count, bool)
                    or not isinstance(count, int)
                    or count < 0
                    or isinstance(slot, bool)
                    or not isinstance(slot, int)
                    or slot < 0
                ):
                    continue
                stack = _label(f"{slot}_{item_id}", "ITEM_STACK")
                assert_fact(
                    "PLAYER_HAS_ITEM_STACK", "MINECRAFT_PLAYER", stack
                )
                assert_fact(
                    "ITEM_STACK_TYPE", stack, _label(item_id, "ITEM")
                )
                assert_fact(
                    "ITEM_STACK_COUNT", stack, _label(str(count), "COUNT")
                )
                assert_fact(
                    "ITEM_STACK_IN_SLOT", stack, _label(str(slot), "SLOT")
                )

        selected_slot = player.get("selectedSlot")
        if (
            isinstance(selected_slot, int)
            and not isinstance(selected_slot, bool)
            and 0 <= selected_slot <= 8
        ):
            assert_fact(
                "PLAYER_SELECTED_HOTBAR_SLOT",
                "MINECRAFT_PLAYER",
                _label(str(selected_slot), "SLOT"),
            )

        effects = player.get("effects")
        if isinstance(effects, list):
            for effect in effects:
                effect_id = (
                    effect.get("id") if isinstance(effect, dict)
                    else effect if isinstance(effect, str) else None
                )
                if isinstance(effect_id, str) and effect_id:
                    assert_fact(
                        "PLAYER_HAS_STATUS_EFFECT",
                        "MINECRAFT_PLAYER",
                        _label(effect_id, "EFFECT"),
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

        if self.domain_package is not None and self.domain_package.rules:
            # Pin every premise/conclusion to this sample. Apply incrementally
            # so older sample derivations remain inspectable and are not rebuilt.
            engine = TripleRuleEngine(self.reasoner)
            scoped_rules = self.domain_package.rules_for_context(context)
            remaining = 5_000
            for _ in range(min(32, len(scoped_rules) + 1)):
                made_progress = False
                for rule in scoped_rules:
                    if remaining <= 0:
                        break
                    inferred = engine.apply(rule, max_new=remaining)
                    remaining -= len(inferred)
                    made_progress = made_progress or bool(inferred)
                if remaining <= 0 or not made_progress:
                    break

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

    @_synchronized
    def navigate(self, destination: tuple[int, int, int]) -> MinecraftRoute:
        """Preview a route using only the latest sample and explicit domain profile."""
        self._require_observation()
        if self._latest_snapshot is None:
            raise RuntimeError("no raw Minecraft snapshot is available")
        if self.navigation_profile is None:
            raise RuntimeError("no Minecraft navigation profile is loaded")
        return find_local_route(
            self._latest_snapshot, destination, self.navigation_profile
        )

    @_synchronized
    def propose_navigation_step(
        self,
        destination: tuple[int, int, int],
        *,
        hold_seconds: float = 0.12,
    ) -> MinecraftNavigationStep:
        """Propose exactly one short movement from the latest confirmed route."""
        observation = self._require_observation()
        if self._last_execution is not None and self._sequence <= self._last_execution[1]:
            raise RuntimeError(
                "waiting for a fresh Minecraft telemetry sample after the previous action"
            )
        if self._latest_snapshot is None:
            raise RuntimeError("no raw Minecraft snapshot is available")
        if self.navigation_profile is None:
            raise RuntimeError("no Minecraft navigation profile is loaded")
        if (
            isinstance(hold_seconds, bool)
            or not isinstance(hold_seconds, (int, float))
            or not math.isfinite(float(hold_seconds))
            or not 0 < float(hold_seconds) <= 0.25
        ):
            raise ValueError("navigation hold must be greater than 0 and at most 0.25 seconds")
        route = find_local_route(
            self._latest_snapshot, destination, self.navigation_profile
        )
        if route.status != "ROUTE_FOUND" or len(route.path) < 2:
            raise ValueError(
                f"cannot propose movement: route status is {route.status} ({route.explanation})"
            )
        yaw = self._latest_snapshot.player.get("yaw")
        keys = keys_for_world_step(yaw, route.path[0], route.path[1])
        return MinecraftNavigationStep(
            observation, route, keys, float(hold_seconds)
        )

    @_synchronized
    def execute_navigation_step(
        self,
        proposal: MinecraftNavigationStep,
        *,
        reason: str,
    ) -> MinecraftPlanExecution:
        """Execute one approved hop, then require a new observation to continue."""
        if self.runtime is None:
            raise RuntimeError("navigation execution requires a MinecraftAgentRuntime")
        keyboard = getattr(self.runtime, "keyboard", None)
        if keyboard is None or not getattr(keyboard, "enabled", False):
            raise RuntimeError("navigation keyboard control is disabled; restart with --enable-actions")
        if not isinstance(proposal, MinecraftNavigationStep):
            raise TypeError("proposal must be a MinecraftNavigationStep")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("navigation execution needs an explicit reason")
        if (
            isinstance(proposal.hold_seconds, bool)
            or not isinstance(proposal.hold_seconds, (int, float))
            or not math.isfinite(float(proposal.hold_seconds))
            or not 0 < float(proposal.hold_seconds) <= 0.25
        ):
            raise ValueError("navigation execution hold must be greater than 0 and at most 0.25 seconds")
        if proposal.observation != self._require_observation():
            raise ValueError("refusing to execute navigation from a stale observation")
        if self._latest_snapshot is None or self.navigation_profile is None:
            raise RuntimeError("navigation snapshot or profile is unavailable")
        refreshed = find_local_route(
            self._latest_snapshot,
            proposal.route.destination,
            self.navigation_profile,
        )
        if (
            refreshed.status != "ROUTE_FOUND"
            or refreshed.snapshot_time_ms != proposal.route.snapshot_time_ms
            or refreshed.path[:2] != proposal.route.path[:2]
        ):
            raise ValueError("navigation route changed; generate a fresh step proposal")
        current_yaw = self._latest_snapshot.player.get("yaw")
        current_keys = keys_for_world_step(
            current_yaw, refreshed.path[0], refreshed.path[1]
        )
        if current_keys != proposal.keys:
            raise ValueError("camera orientation changed; generate a fresh step proposal")
        action_id = f"eru-minecraft-nav-{uuid4()}"
        expected_position = _coordinate_label(
            (float(refreshed.path[1][0]), float(refreshed.path[1][1]), float(refreshed.path[1][2]))
        )
        expected = (f"(MINECRAFT_PLAYER PLAYER_AT {expected_position})",)
        try:
            status = self.runtime.execute_action(
                action_id,
                proposal.keys,
                proposal.hold_seconds,
                reason=reason.strip() + " | one observation-grounded navigation hop",
                expected_effects=expected,
            )
        except Exception:
            # Even a failed input attempt may have partially affected the game.
            # Require a new sample before any retry rather than reusing stale state.
            failed = MinecraftPlanExecution(
                action_id, "NAVIGATION_STEP", "FAILED", expected
            )
            self._last_execution = (failed, self._sequence)
            self._last_execution_receipt_sequence = self._telemetry_receipt_sequence
            raise
        execution = MinecraftPlanExecution(
            action_id, "NAVIGATION_STEP", status, expected
        )
        self._last_execution = (execution, self._sequence)
        self._last_execution_receipt_sequence = self._telemetry_receipt_sequence
        return execution

    @_synchronized
    def propose_force_move(
        self,
        direction: str,
        *,
        hold_seconds: float = 0.15,
        delay_seconds: float = 0.0,
    ) -> MinecraftForceMove:
        """Prepare one short movement input without claiming terrain is safe."""
        observation = self._require_observation()
        if (
            self._last_execution is not None
            and self._telemetry_receipt_sequence <= self._last_execution_receipt_sequence
        ):
            raise RuntimeError(
                "waiting for a fresh Minecraft telemetry sample after the previous action"
            )
        normalized = direction.casefold().strip() if isinstance(direction, str) else ""
        key_by_direction = {
            "forward": ("w",), "backward": ("s",),
            "left": ("a",), "right": ("d",), "jump": ("space",),
        }
        if normalized not in key_by_direction:
            raise ValueError("direction must be forward, backward, left, right, or jump")
        if (
            isinstance(hold_seconds, bool)
            or not isinstance(hold_seconds, (int, float))
            or not math.isfinite(float(hold_seconds))
            or float(hold_seconds) <= 0
        ):
            raise ValueError("force-move hold must be a finite number greater than 0")
        if (
            isinstance(delay_seconds, bool)
            or not isinstance(delay_seconds, (int, float))
            or not math.isfinite(float(delay_seconds))
            or float(delay_seconds) < 0
        ):
            raise ValueError("force-move delay must be a finite number greater than or equal to 0")
        return MinecraftForceMove(
            observation, normalized, key_by_direction[normalized],
            float(hold_seconds), float(delay_seconds)
        )

    @_synchronized
    def execute_force_move(
        self,
        proposal: MinecraftForceMove,
        *,
        reason: str,
    ) -> MinecraftPlanExecution:
        """Send one unverified movement input; a fresh sample is required afterward."""
        if self.runtime is None:
            raise RuntimeError("force move requires a MinecraftAgentRuntime")
        keyboard = getattr(self.runtime, "keyboard", None)
        if keyboard is None or not getattr(keyboard, "enabled", False):
            raise RuntimeError("force move is disabled; restart with --enable-actions")
        if not isinstance(proposal, MinecraftForceMove):
            raise TypeError("proposal must be a MinecraftForceMove")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("force move needs an explicit reason")
        # Force movement is direction-based, not route-based: a newer live
        # sample arriving while the user confirms must not invalidate approval.
        # Still require that the proposal originated in this session and that
        # the latest telemetry callback is genuinely recent.
        if not any(
            item.snapshot_id == proposal.observation.snapshot_id
            for item in self._observations
        ):
            raise ValueError("refusing force move from an unknown observation")
        if (
            self._latest_received_monotonic is None
            or time.monotonic() - self._latest_received_monotonic > 2.0
        ):
            raise ValueError(
                "refusing force move because Minecraft telemetry is stale; "
                "wait for a fresh [Eru observed] sample"
            )
        if (
            self._last_execution is not None
            and self._telemetry_receipt_sequence <= self._last_execution_receipt_sequence
        ):
            raise RuntimeError(
                "waiting for a fresh Minecraft telemetry sample after the previous action"
            )
        allowed_keys = {
            "forward": ("w",), "backward": ("s",),
            "left": ("a",), "right": ("d",), "jump": ("space",),
        }
        if proposal.direction not in allowed_keys or proposal.keys != allowed_keys[proposal.direction]:
            raise ValueError("force-move proposal has an invalid direction/key mapping")
        if (
            isinstance(proposal.hold_seconds, bool)
            or not isinstance(proposal.hold_seconds, (int, float))
            or not math.isfinite(float(proposal.hold_seconds))
            or float(proposal.hold_seconds) <= 0
        ):
            raise ValueError("force-move execution hold must be finite and greater than 0")
        if (
            isinstance(proposal.delay_seconds, bool)
            or not isinstance(proposal.delay_seconds, (int, float))
            or not math.isfinite(float(proposal.delay_seconds))
            or float(proposal.delay_seconds) < 0
        ):
            raise ValueError("force-move execution delay must be finite and non-negative")
        expected: tuple[str, ...] = ()
        action_id = f"eru-minecraft-force-{uuid4()}"
        try:
            status = self.runtime.execute_action(
                action_id,
                proposal.keys,
                proposal.hold_seconds,
                reason=reason.strip() + " | UNVERIFIED_MOVEMENT; route and terrain checks bypassed",
                expected_effects=expected,
                delay_seconds=proposal.delay_seconds,
                force_move=True,
            )
        except Exception:
            failed = MinecraftPlanExecution(action_id, "FORCE_MOVE", "FAILED", expected)
            self._last_execution = (failed, self._sequence)
            self._last_execution_receipt_sequence = self._telemetry_receipt_sequence
            raise
        execution = MinecraftPlanExecution(action_id, "FORCE_MOVE", status, expected)
        self._last_execution = (execution, self._sequence)
        self._last_execution_receipt_sequence = self._telemetry_receipt_sequence
        return execution

    @_synchronized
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

    @_synchronized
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

    @_synchronized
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
            self._last_execution_receipt_sequence = self._telemetry_receipt_sequence
        return execution

    @_synchronized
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
        if not execution.expected_effects:
            return MinecraftEffectAssessment(
                "NEW_OBSERVATION_RECEIVED_NO_MOVEMENT_GUARANTEE",
                (),
                (),
                later,
            )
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



def main(argv: list[str] | None = None) -> int:
    """Run a live terminal console over the Fabric telemetry bridge."""
    parser = argparse.ArgumentParser(
        description="Observe Minecraft, plan with Eru, and optionally execute one approved step."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Loopback Minecraft snapshot server host.")
    parser.add_argument("--port", type=int, default=25580)
    parser.add_argument(
        "--source", choices=("poll", "post"), default="poll",
        help="poll the Minecraft mod server (default), or host the legacy POST receiver.",
    )
    parser.add_argument(
        "--poll-interval", type=float, default=0.25,
        help="Seconds between Minecraft snapshot requests (poll mode; default: 0.25).",
    )
    parser.add_argument("--database", default="data/minecraft_agent.sqlite")
    parser.add_argument(
        "--domain", default="domains/minecraft/domain.json",
        help="Path to a declarative domain knowledge package (JSON).",
    )
    parser.add_argument(
        "--navigation-profile", default="domains/minecraft/navigation.json",
        help="Path to conservative block classification data for route previews.",
    )
    parser.add_argument(
        "--navigation-step-seconds", type=float, default=0.12,
        help="Default key hold for one navigation hop (strictly capped at 0.25 seconds).",
    )
    parser.add_argument(
        "--enable-actions",
        action="store_true",
        help="Enable the guarded keyboard controller; read-only is the default.",
    )
    args = parser.parse_args(argv)
    try:
        domain_package = DomainPackage.load(args.domain)
    except Exception as error:
        parser.error(f"could not load domain package: {error}")
    try:
        navigation_profile = MinecraftNavigationProfile.load(args.navigation_profile)
    except Exception as error:
        parser.error(f"could not load navigation profile: {error}")
    session_holder: dict[str, MinecraftReasoningSession] = {}
    reasoning_queue: queue.Queue[tuple[MinecraftRawSnapshot, tuple[object, ...]]] = queue.Queue(maxsize=1)
    reasoning_stop = threading.Event()
    dropped_lock = threading.Lock()
    dropped_snapshots = 0

    def on_snapshot(snapshot, events) -> None:
        nonlocal dropped_snapshots
        session = session_holder.get("session")
        if session is None:
            return
        # This callback runs on the fast receiver/poller path. Record freshness
        # immediately, then hand expensive graph construction to another thread.
        session.note_telemetry_received()
        try:
            reasoning_queue.put_nowait((snapshot, events))
        except queue.Full:
            try:
                reasoning_queue.get_nowait()
                reasoning_queue.task_done()
            except queue.Empty:
                pass
            with dropped_lock:
                dropped_snapshots += 1
            try:
                reasoning_queue.put_nowait((snapshot, events))
            except queue.Full:
                # A concurrent worker/producer race is harmless: the next poll
                # will supply a newer sample. The raw sample is already archived.
                with dropped_lock:
                    dropped_snapshots += 1

    def process_reasoning_queue() -> None:
        nonlocal dropped_snapshots
        while not reasoning_stop.is_set() or not reasoning_queue.empty():
            try:
                snapshot, events = reasoning_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                session = session_holder.get("session")
                if session is None:
                    continue
                observation = session.observe(snapshot, update_telemetry_time=False)
                with dropped_lock:
                    skipped = dropped_snapshots
                    dropped_snapshots = 0
                print(
                    f"\n[Eru observed] {observation.dimension} "
                    f"pos={tuple(round(value, 2) for value in observation.player_position)} "
                    f"biome={observation.biome or 'unknown'} "
                    f"blocks={observation.block_count} entities={observation.entity_count}",
                    flush=True,
                )
                if skipped:
                    print(
                        f"  [Eru] Coalesced {skipped} intermediate reasoning sample(s); "
                        "all received snapshots remain archived.",
                        flush=True,
                    )
                for event in events:
                    print(f"  [event {event.attribution}] {event.kind}: {event.detail}", flush=True)
            except Exception as error:
                print(f"[Eru] Snapshot reasoning failed: {error}", flush=True)
            finally:
                reasoning_queue.task_done()

    reasoning_thread = threading.Thread(
        target=process_reasoning_queue,
        name="eru-minecraft-reasoning",
        daemon=True,
    )
    reasoning_thread.start()

    keyboard = MinecraftKeyboardController(enabled=args.enable_actions)
    runtime = MinecraftAgentRuntime(
        database=args.database, keyboard=keyboard, on_snapshot=on_snapshot
    )
    session = MinecraftReasoningSession(
        runtime=runtime,
        domain_package=domain_package,
        navigation_profile=navigation_profile,
    )
    session_holder["session"] = session
    server: MinecraftSnapshotServer | None = None
    poller: MinecraftSnapshotPoller | None = None
    server_thread: threading.Thread | None = None
    if args.source == "poll":
        poller = MinecraftSnapshotPoller(
            runtime, args.host, args.port, interval_seconds=args.poll_interval
        )
        poller.start()
    else:
        server = MinecraftSnapshotServer(runtime, args.host, args.port)
        server_thread = threading.Thread(
            target=server.serve_forever, name="eru-minecraft-http", daemon=True
        )
        server_thread.start()

    actions: dict[str, ActionSchema] = {
        schema.name: schema for schema in domain_package.actions
    }
    bindings: dict[str, MinecraftActionBinding] = {}
    last_proposal: MinecraftPlanProposal | None = None
    print(f"Loaded domain: {domain_package.name} v{domain_package.version} "
          f"({len(domain_package.predicates)} predicates, {len(domain_package.rules)} rules, "
          f"{len(domain_package.actions)} actions)")
    if args.source == "poll":
        print(
            f"Eru polling Minecraft JSON snapshots at {args.host}:{args.port} "
            f"every {args.poll_interval:g}s."
        )
    else:
        print(f"Eru Minecraft POST receiver listening at http://{server.address[0]}:{server.address[1]}/")
    print("Commands: domain, navigate, step, force, action, bind, actions, goal, explain, execute, assess, status, help, quit")
    print("Keyboard control: " + ("ENABLED (F8 emergency stop)" if args.enable_actions else "disabled/read-only"))
    try:
        while True:
            try:
                command = input("eru> ").strip()
            except EOFError:
                break
            if not command:
                continue
            name, _, remainder = command.partition(" ")
            name = name.casefold()
            remainder = remainder.strip()
            if name in {"quit", "exit"}:
                break
            if name == "help":
                print(
                    "domain  show loaded domain knowledge\n"
                    "action NAME (PRECONDITION) => (EFFECT) [DELETE (OLD_FACT)]\n"
                    "bind ACTION key[,key] seconds   e.g. bind STEP_EAST d 0.15\n"
                    "goal (SUBJECT PREDICATE OBJECT)\n"
                    "navigate X Y Z  preview a safe route inside the latest observed block sample\n"
                    "step X Y Z     propose and, after YES, execute exactly one camera-relative navigation hop\n"
                    "force DIRECTION [seconds] [--delay seconds]  send unverified movement after an optional cancellable delay\n"
                    "force has no duration cap; F8/Ctrl+C stop it and all keys are released on interruption.\n"
                    "step requires --enable-actions; each hop is capped at 0.25s and requires a new sample before continuing.\n"
                    "execute requires --enable-actions and a separate YES confirmation.\n"
                    "Only the first planned step is ever executed; replan after a new sample."
                )
            elif name == "domain":
                print(f"{domain_package.name} ({domain_package.identifier}) v{domain_package.version}")
                print(domain_package.description)
                print(f"Concepts: {len(domain_package.concepts)}; predicates: {len(domain_package.predicates)}; "
                      f"rules: {len(domain_package.rules)}; actions: {len(domain_package.actions)}")
                for predicate in domain_package.predicates:
                    print(f"  {predicate.name}: {predicate.description}")
            elif name == "action":
                try:
                    schema = parse_action_schema(remainder)
                    actions[schema.name] = schema
                    print(f"Registered {schema.name}: {len(schema.preconditions)} precondition(s), {len(schema.effects)} effect(s).")
                except Exception as error:
                    print(f"Action rejected: {error}")
            elif name == "bind":
                parts = remainder.split()
                if len(parts) != 3:
                    print("Usage: bind ACTION key[,key] seconds")
                    continue
                action_name, key_text, duration_text = parts
                try:
                    keys = tuple(key.strip().casefold() for key in key_text.split(","))
                    binding = MinecraftActionBinding(action_name, keys, float(duration_text))
                    bindings[action_name] = binding
                    print(f"Bound {action_name} to {keys} for {binding.hold_seconds:g}s.")
                except Exception as error:
                    print(f"Binding rejected: {error}")
            elif name == "actions":
                for action_name, schema in actions.items():
                    print(f"{action_name}: cost={schema.cost:g}")
                for action_name, binding in bindings.items():
                    print(f"  keyboard: {action_name} -> {binding.keys} ({binding.hold_seconds:g}s)")
                if not actions:
                    print("No planning actions registered.")
            elif name == "navigate":
                try:
                    coordinates = tuple(int(part) for part in remainder.split())
                    if len(coordinates) != 3:
                        raise ValueError("usage: navigate X Y Z")
                    route = session.navigate(coordinates)
                    from eru.runtime.minecraft_navigation import format_route
                    print(format_route(route))
                except Exception as error:
                    print(f"Navigation unavailable: {error}")
            elif name == "step":
                if not args.enable_actions:
                    print("Movement is disabled. Restart with --enable-actions after reviewing the local-world safety setup.")
                    continue
                try:
                    parts = remainder.split()
                    if len(parts) not in (3, 4):
                        raise ValueError("usage: step X Y Z [seconds]")
                    destination = tuple(int(part) for part in parts[:3])
                    duration = float(parts[3]) if len(parts) == 4 else args.navigation_step_seconds
                    proposal = session.propose_navigation_step(
                        destination, hold_seconds=duration
                    )
                    from eru.runtime.minecraft_navigation import format_route
                    print(format_route(proposal.route))
                    print(f"Next hop: {proposal.route.path[0]} -> {proposal.route.path[1]}")
                    print(f"Camera-relative keys: {proposal.keys}; hold: {proposal.hold_seconds:.3f}s")
                    if input("Execute ONLY this hop? Type YES: ").strip() != "YES":
                        print("Cancelled; no keys sent.")
                        continue
                    result = session.execute_navigation_step(
                        proposal,
                        reason="Explicit user approval for one observation-grounded navigation hop.",
                    )
                    print(f"Input result: {result.status}")
                    print("Wait for a fresh telemetry sample. Use assess, then issue step again to replan.")
                except Exception as error:
                    print(f"Navigation step refused/failed: {error}")
            elif name == "force":
                if not args.enable_actions:
                    print("Force move is disabled. Restart with --enable-actions after reviewing the local-world safety setup.")
                    continue
                try:
                    parts = remainder.split()
                    if not parts:
                        raise ValueError("usage: force forward|backward|left|right|jump [seconds] [--delay seconds]")
                    direction = parts[0]
                    positional: list[str] = []
                    delay = 0.0
                    index = 1
                    while index < len(parts):
                        if parts[index] == "--delay":
                            if index + 1 >= len(parts):
                                raise ValueError("--delay requires a number of seconds")
                            delay = float(parts[index + 1])
                            index += 2
                        else:
                            positional.append(parts[index])
                            index += 1
                    if len(positional) > 1:
                        raise ValueError("usage: force forward|backward|left|right|jump [seconds] [--delay seconds]")
                    duration = float(positional[0]) if positional else 0.15
                    proposal = session.propose_force_move(
                        direction, hold_seconds=duration, delay_seconds=delay
                    )
                    print(
                        f"UNVERIFIED_MOVEMENT: {proposal.direction} via {proposal.keys}, "
                        f"hold={proposal.hold_seconds:g}s, delay={proposal.delay_seconds:g}s"
                    )
                    print("WARNING: this bypasses route, block, hazard, and clearance checks.")
                    if input("Send ONLY this movement input? Type YES: ").strip() != "YES":
                        print("Cancelled; no keys sent.")
                        continue
                    result = session.execute_force_move(
                        proposal,
                        reason="Explicit user approval for one unverified force-move input.",
                    )
                    print(f"Input result: {result.status}")
                    print("Wait for a fresh telemetry sample before another force move.")
                except Exception as error:
                    print(f"Force move refused/failed: {error}")
            elif name == "goal":
                try:
                    if not remainder:
                        raise ValueError("provide one grounded CBit goal")
                    last_proposal = session.plan(remainder, tuple(actions.values()), max_plans=3)
                    for line in session.explain(last_proposal):
                        print(line)
                except Exception as error:
                    print(f"Planning rejected: {error}")
            elif name == "explain":
                if last_proposal is None:
                    print("No plan proposal yet.")
                else:
                    for line in session.explain(last_proposal):
                        print(line)
            elif name == "execute":
                if not args.enable_actions:
                    print("Execution is disabled. Restart with --enable-actions after reviewing the safety setup.")
                    continue
                if last_proposal is None or not last_proposal.result.found:
                    print("There is no successful plan to execute.")
                    continue
                if input("Execute ONLY the first step? Type YES: ").strip() != "YES":
                    print("Cancelled; no keys sent.")
                    continue
                try:
                    result = session.execute_first(
                        last_proposal, bindings,
                        reason="Explicit user approval in the Eru Minecraft console.",
                    )
                    print(f"Input result: {result.status if result else 'NO_STEP'}")
                    print("Wait for a fresh telemetry sample, then use assess or replan.")
                except Exception as error:
                    print(f"Execution refused/failed: {error}")
            elif name == "assess":
                try:
                    result = session.assess_last_execution()
                    print(f"Effect assessment: {result.status}")
                    print(f"Observed expected effects: {result.observed_effects}")
                    print(f"Fresh snapshots after action: {result.snapshots_after_action}")
                except Exception as error:
                    print(f"Assessment unavailable: {error}")
            elif name == "status":
                observation = session.latest_observation
                if observation is None:
                    print("Waiting for the first telemetry snapshot.")
                else:
                    print(
                        f"{observation.dimension} pos={observation.player_position} "
                        f"biome={observation.biome} blocks={observation.block_count} "
                        f"entities={observation.entity_count} sample={observation.snapshot_id}"
                    )
            else:
                print("Unknown command. Type help.")
    except KeyboardInterrupt:
        print("\nCtrl+C received; stopping the bridge.")
    finally:
        if poller is not None:
            poller.stop()
        if server is not None:
            server.shutdown()
        if server_thread is not None:
            server_thread.join(timeout=2.0)
        reasoning_stop.set()
        reasoning_thread.join(timeout=10.0)
        if reasoning_thread.is_alive():
            print("[Eru] Reasoning worker is still finishing its current snapshot.", flush=True)
        runtime.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
