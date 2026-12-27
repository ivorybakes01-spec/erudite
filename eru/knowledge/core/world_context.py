"""Context windows built from observed changes and explicit action history.

The world model remains the evidence source. This module creates bounded,
explainable views over that evidence; it does not infer causes or promote
attributions into facts.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from uuid import uuid4

from eru.knowledge.core.world_model import WorldModel, WorldObservation


def _id() -> str:
    return str(uuid4())


class ActionActor(str, Enum):
    SELF = "SELF"
    WORLD = "WORLD"
    UNKNOWN = "UNKNOWN"


class AttributionKind(str, Enum):
    SELF = "SELF"
    WORLD = "WORLD"
    MIXED = "MIXED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class WorldActionRecord:
    id: str
    actor: ActionActor
    description: str
    before_observation_id: str
    after_observation_id: str | None = None


@dataclass(frozen=True)
class ChangeAttribution:
    """A provisional explanation proposal, never an asserted causal fact."""

    id: str
    key: str
    before_observation_id: str
    after_observation_id: str
    kind: AttributionKind
    evidence_observation_ids: tuple[str, ...]
    action_ids: tuple[str, ...]
    explanation: str


@dataclass(frozen=True)
class ContextChange:
    key: str
    previous_value: str
    current_value: str
    before_observation_id: str
    after_observation_id: str


@dataclass(frozen=True)
class WorldContextSnapshot:
    environment_id: str
    current_observation: WorldObservation | None
    recent_observations: tuple[WorldObservation, ...]
    changes: tuple[ContextChange, ...]
    actions: tuple[WorldActionRecord, ...]
    attributions: tuple[ChangeAttribution, ...]
    omitted_observation_count: int
    omitted_change_count: int
    focused_keys: tuple[str, ...]


class WorldContextEngine:
    """Maintain action/attribution context and build bounded world views.

    Call record_action immediately before an action. Complete it when the next
    observation arrives. Attribution is always explicit and provisional:
    temporal proximity alone is never treated as causation.
    """

    FORMAT = "eru.world-context"
    VERSION = 1

    def __init__(self, world: WorldModel) -> None:
        if not isinstance(world, WorldModel):
            raise TypeError("world must be a WorldModel")
        self.world = world
        self._actions: dict[str, WorldActionRecord] = {}
        self._attributions: dict[str, ChangeAttribution] = {}
        self._indexed_observation_count = 0
        self._last_values: dict[str, tuple[str, str]] = {}
        self._change_index: list[ContextChange] = []
        self._total_changes = 0
        self._max_indexed_changes = 1024

    def actions(self) -> tuple[WorldActionRecord, ...]:
        return tuple(self._actions.values())

    def attributions(self) -> tuple[ChangeAttribution, ...]:
        return tuple(self._attributions.values())

    def record_action(
        self,
        description: str,
        *,
        actor: ActionActor = ActionActor.SELF,
        before_observation_id: str | None = None,
    ) -> WorldActionRecord:
        if not isinstance(actor, ActionActor):
            raise TypeError("actor must be an ActionActor")
        if not isinstance(description, str) or not description.strip():
            raise ValueError("action description must be non-empty")
        observations = self.world.observations()
        if before_observation_id is None:
            if not observations:
                raise ValueError("an observation is required before recording an action")
            before_observation_id = observations[-1].id
        self.world.get_observation(before_observation_id)
        record = WorldActionRecord(
            _id(), actor, description, before_observation_id
        )
        self._actions[record.id] = record
        return record

    def complete_action(
        self, action_id: str, after_observation_id: str
    ) -> WorldActionRecord:
        try:
            current = self._actions[action_id]
        except KeyError as error:
            raise KeyError(f"unknown action ID: {action_id}") from error
        after = self.world.get_observation(after_observation_id)
        before = self.world.get_observation(current.before_observation_id)
        if after.sequence <= before.sequence:
            raise ValueError("action outcome observation must follow its prior observation")
        if current.after_observation_id is not None:
            raise ValueError("action already has an outcome observation")
        updated = WorldActionRecord(
            current.id, current.actor, current.description,
            current.before_observation_id, after_observation_id,
        )
        self._actions[action_id] = updated
        return updated

    def propose_attribution(
        self,
        key: str,
        before_observation_id: str,
        after_observation_id: str,
        kind: AttributionKind,
        *,
        explanation: str,
        evidence_observation_ids: tuple[str, ...],
        action_ids: tuple[str, ...] = (),
    ) -> ChangeAttribution:
        """Attach an explicitly supplied, provisional explanation to a change."""
        if not isinstance(kind, AttributionKind):
            raise TypeError("kind must be an AttributionKind")
        if not isinstance(key, str) or not key.strip():
            raise ValueError("change key must be non-empty")
        if not isinstance(explanation, str) or not explanation.strip():
            raise ValueError("attribution explanation must be non-empty")
        before = self.world.get_observation(before_observation_id)
        after = self.world.get_observation(after_observation_id)
        if before.sequence >= after.sequence:
            raise ValueError("change observations must be in chronological order")
        before_values, after_values = dict(before.values), dict(after.values)
        if key not in before_values or key not in after_values:
            raise ValueError("both observations must report the changed key")
        if before_values[key] == after_values[key]:
            raise ValueError("the supplied observations do not show a change for this key")
        evidence_ids = tuple(dict.fromkeys(evidence_observation_ids))
        if not {before_observation_id, after_observation_id}.issubset(evidence_ids):
            raise ValueError("attribution evidence must include both change observations")
        for observation_id in evidence_ids:
            self.world.get_observation(observation_id)
        linked_actions = tuple(dict.fromkeys(action_ids))
        for action_id in linked_actions:
            if action_id not in self._actions:
                raise KeyError(f"unknown action ID: {action_id}")
        if kind in (AttributionKind.SELF, AttributionKind.MIXED) and not linked_actions:
            raise ValueError("self or mixed attribution requires a linked action record")
        linked_actors = {self._actions[item].actor for item in linked_actions}
        if kind is AttributionKind.SELF and ActionActor.SELF not in linked_actors:
            raise ValueError("self attribution requires a SELF action")
        if kind is AttributionKind.WORLD and ActionActor.WORLD not in linked_actors:
            raise ValueError("world attribution requires a WORLD action record")
        if kind is AttributionKind.MIXED and not {
            ActionActor.SELF, ActionActor.WORLD
        }.issubset(linked_actors):
            raise ValueError("mixed attribution requires both SELF and WORLD action records")
        for action_id in linked_actions:
            action = self._actions[action_id]
            action_before = self.world.get_observation(action.before_observation_id)
            if action.after_observation_id is None:
                raise ValueError("causal attribution requires a completed action record")
            action_after = self.world.get_observation(action.after_observation_id)
            if not (
                before.sequence <= action_before.sequence
                < action_after.sequence <= after.sequence
            ):
                raise ValueError("linked action must fall within the changed observation interval")
        record = ChangeAttribution(
            _id(), key, before_observation_id, after_observation_id,
            kind, evidence_ids, linked_actions, explanation,
        )
        self._attributions[record.id] = record
        return record

    def build(
        self,
        *,
        recent_limit: int = 10,
        focused_keys: tuple[str, ...] = (),
    ) -> WorldContextSnapshot:
        if isinstance(recent_limit, bool) or recent_limit < 1:
            raise ValueError("recent_limit must be a positive integer")
        if any(not isinstance(key, str) or not key.strip() for key in focused_keys):
            raise ValueError("focused keys must be non-empty strings")
        observations = self.world.observations()
        recent = observations[-recent_limit:]
        recent_ids = {item.id for item in recent}
        self._refresh_change_index(observations)
        focus = set(focused_keys)
        changes = [
            item for item in self._change_index
            if item.after_observation_id in recent_ids
            and (not focus or item.key in focus)
        ]
        relevant_actions = tuple(
            item for item in self._actions.values()
            if item.before_observation_id in recent_ids
            or item.after_observation_id in recent_ids
        )
        relevant_attributions = tuple(
            item for item in self._attributions.values()
            if item.after_observation_id in recent_ids
            and (not focus or item.key in focus)
        )
        return WorldContextSnapshot(
            self.world.environment_id,
            observations[-1] if observations else None,
            tuple(recent),
            tuple(changes),
            relevant_actions,
            relevant_attributions,
            max(0, len(observations) - len(recent)),
            max(0, self._total_changes - len(self._change_index)),
            tuple(sorted(focus)),
        )

    def _refresh_change_index(
        self, observations: tuple[WorldObservation, ...]
    ) -> None:
        """Index only newly appended observations; raw evidence stays in WorldModel."""
        for observation in observations[self._indexed_observation_count:]:
            for key, value in observation.values:
                previous = self._last_values.get(key)
                if previous is not None and previous[1] != value:
                    self._change_index.append(ContextChange(
                        key, previous[1], value, previous[0], observation.id
                    ))
                    self._total_changes += 1
                self._last_values[key] = (observation.id, value)
            self._indexed_observation_count += 1
        if len(self._change_index) > self._max_indexed_changes:
            excess = len(self._change_index) - self._max_indexed_changes
            del self._change_index[:excess]

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "environment_id": self.world.environment_id,
            "actions": [
                {
                    "id": item.id, "actor": item.actor.value,
                    "description": item.description,
                    "before_observation_id": item.before_observation_id,
                    "after_observation_id": item.after_observation_id,
                }
                for item in self._actions.values()
            ],
            "attributions": [
                {
                    "id": item.id, "key": item.key,
                    "before_observation_id": item.before_observation_id,
                    "after_observation_id": item.after_observation_id,
                    "kind": item.kind.value,
                    "evidence_observation_ids": list(item.evidence_observation_ids),
                    "action_ids": list(item.action_ids),
                    "explanation": item.explanation,
                }
                for item in self._attributions.values()
            ],
        }

    @classmethod
    def from_dict(cls, world: WorldModel, payload: dict[str, object]) -> "WorldContextEngine":
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported world-context snapshot")
        if payload.get("environment_id") != world.environment_id:
            raise ValueError("world-context environment does not match world model")
        engine = cls(world)
        for raw in payload.get("actions", []):
            if not isinstance(raw, dict):
                raise TypeError("world-context actions must be objects")
            before_id = str(raw["before_observation_id"])
            world.get_observation(before_id)
            after_raw = raw.get("after_observation_id")
            after_id = None if after_raw is None else str(after_raw)
            if after_id is not None:
                world.get_observation(after_id)
            item = WorldActionRecord(
                str(raw["id"]), ActionActor(str(raw["actor"])),
                str(raw["description"]), before_id, after_id,
            )
            if item.id in engine._actions or not item.description.strip():
                raise ValueError("invalid or duplicate world action")
            engine._actions[item.id] = item
        for raw in payload.get("attributions", []):
            if not isinstance(raw, dict):
                raise TypeError("world-context attributions must be objects")
            item = ChangeAttribution(
                str(raw["id"]), str(raw["key"]),
                str(raw["before_observation_id"]), str(raw["after_observation_id"]),
                AttributionKind(str(raw["kind"])),
                tuple(str(value) for value in raw["evidence_observation_ids"]),
                tuple(str(value) for value in raw["action_ids"]),
                str(raw["explanation"]),
            )
            for observation_id in (
                item.before_observation_id, item.after_observation_id,
                *item.evidence_observation_ids,
            ):
                world.get_observation(observation_id)
            if any(action_id not in engine._actions for action_id in item.action_ids):
                raise ValueError("world-context attribution references a missing action")
            if item.id in engine._attributions or not item.key.strip() or not item.explanation.strip():
                raise ValueError("invalid or duplicate change attribution")
            engine._attributions[item.id] = item
        return engine
