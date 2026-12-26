"""Generate bounded, evidence-grounded investigation tasks from a world model.

This module proposes structured intents only. It does not create beliefs,
invent environment actions, execute tasks, or replace the planner.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum

from eru.knowledge.core.world_model import WorldModel


class WorldTaskKind(str, Enum):
    IDENTIFY_ENTITY = "IDENTIFY_ENTITY"
    CLASSIFY_ENTITY = "CLASSIFY_ENTITY"
    INVESTIGATE_CHANGE = "INVESTIGATE_CHANGE"
    OBSERVE_PROPERTY = "OBSERVE_PROPERTY"


class WorldTaskStatus(str, Enum):
    PROPOSED = "PROPOSED"
    ACCEPTED = "ACCEPTED"
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    BLOCKED = "BLOCKED"
    ABANDONED = "ABANDONED"
    NEEDS_REVIEW = "NEEDS_REVIEW"


_TERMINAL = {
    WorldTaskStatus.COMPLETED,
    WorldTaskStatus.ABANDONED,
    WorldTaskStatus.NEEDS_REVIEW,
}
_TRANSITIONS = {
    WorldTaskStatus.PROPOSED: {
        WorldTaskStatus.ACCEPTED,
        WorldTaskStatus.ABANDONED,
        WorldTaskStatus.NEEDS_REVIEW,
    },
    WorldTaskStatus.ACCEPTED: {
        WorldTaskStatus.ACTIVE,
        WorldTaskStatus.BLOCKED,
        WorldTaskStatus.ABANDONED,
        WorldTaskStatus.NEEDS_REVIEW,
    },
    WorldTaskStatus.ACTIVE: {
        WorldTaskStatus.COMPLETED,
        WorldTaskStatus.BLOCKED,
        WorldTaskStatus.ABANDONED,
        WorldTaskStatus.NEEDS_REVIEW,
    },
    WorldTaskStatus.BLOCKED: {
        WorldTaskStatus.ACCEPTED,
        WorldTaskStatus.ABANDONED,
        WorldTaskStatus.NEEDS_REVIEW,
    },
    WorldTaskStatus.COMPLETED: set(),
    WorldTaskStatus.ABANDONED: set(),
    WorldTaskStatus.NEEDS_REVIEW: set(),
}


@dataclass(frozen=True)
class WorldTask:
    """A structured intent; labels are identifiers, not asserted explanations."""

    id: str
    environment_id: str
    kind: WorldTaskKind
    status: WorldTaskStatus
    evidence_observation_ids: tuple[str, ...]
    target_entity_id: str | None = None
    state_key: str | None = None
    previous_value: str | None = None
    current_value: str | None = None
    property_name: str | None = None
    reference_entity_id: str | None = None
    required_output: tuple[str, ...] = ()
    step_budget: int = 5

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.environment_id.strip():
            raise ValueError("task and environment IDs must be non-empty")
        if not self.evidence_observation_ids:
            raise ValueError("a world task must cite at least one observation")
        if len(set(self.evidence_observation_ids)) != len(self.evidence_observation_ids):
            raise ValueError("task observation provenance IDs must be unique")
        if self.step_budget < 1:
            raise ValueError("task step budget must be positive")
        if self.kind is WorldTaskKind.INVESTIGATE_CHANGE:
            if (
                not self.state_key
                or self.previous_value is None
                or self.current_value is None
                or len(self.evidence_observation_ids) != 2
            ):
                raise ValueError("change investigation needs a key, two values, and two observations")
        elif self.kind is WorldTaskKind.OBSERVE_PROPERTY:
            if not self.target_entity_id or not self.property_name or not self.reference_entity_id:
                raise ValueError("property observation needs target, property, and reference entity")
        elif self.target_entity_id is None:
            raise ValueError("entity investigation needs a target entity")


class WorldTaskGenerator:
    """Derive generic investigation intents from observed uncertainty/change.

    No environment-specific task templates, action names, causes, or goals are
    assumed. The caller decides whether to accept and how to pursue a task.
    """

    def __init__(self, *, default_step_budget: int = 5) -> None:
        if isinstance(default_step_budget, bool) or default_step_budget < 1:
            raise ValueError("default_step_budget must be a positive integer")
        self.default_step_budget = default_step_budget
        self._seen: set[tuple[object, ...]] = set()
        self._tasks: dict[str, WorldTask] = {}

    def tasks(self) -> tuple[WorldTask, ...]:
        return tuple(self._tasks.values())

    def generate(
        self, world: WorldModel, *, max_proposals: int = 20
    ) -> tuple[WorldTask, ...]:
        if isinstance(max_proposals, bool) or max_proposals < 1:
            raise ValueError("max_proposals must be a positive integer")
        candidates: list[tuple[tuple[object, ...], WorldTaskKind, dict[str, object]]] = []

        # An unnamed referent is a more basic gap than an unknown type.
        for entity in world.entities():
            if entity.label is None:
                signature = (WorldTaskKind.IDENTIFY_ENTITY, entity.id)
                candidates.append((signature, WorldTaskKind.IDENTIFY_ENTITY, {
                    "evidence_observation_ids": (entity.first_observation_id,),
                    "target_entity_id": entity.id,
                    "required_output": ("ENTITY_IDENTITY",),
                }))
            elif entity.type_label is None:
                signature = (WorldTaskKind.CLASSIFY_ENTITY, entity.id)
                candidates.append((signature, WorldTaskKind.CLASSIFY_ENTITY, {
                    "evidence_observation_ids": (
                        entity.first_observation_id, entity.last_observation_id
                    ) if entity.first_observation_id != entity.last_observation_id
                    else (entity.first_observation_id,),
                    "target_entity_id": entity.id,
                    "required_output": ("ENTITY_TYPE",),
                }))

        # Compare each reported key with its last reported value. Omitted keys
        # do not erase history and never generate an absence/deletion task.
        last: dict[str, tuple[str, str]] = {}
        for observation in sorted(world.observations(), key=lambda item: item.sequence):
            for key, value in observation.values:
                previous = last.get(key)
                if previous is not None and previous[0] != value:
                    signature = (
                        WorldTaskKind.INVESTIGATE_CHANGE, key,
                        previous[0], value, previous[1], observation.id,
                    )
                    candidates.append((signature, WorldTaskKind.INVESTIGATE_CHANGE, {
                        "evidence_observation_ids": (previous[1], observation.id),
                        "state_key": key,
                        "previous_value": previous[0],
                        "current_value": value,
                        "required_output": ("CHANGE_EXPLANATION_OR_UNRESOLVED",),
                    }))
                last[key] = (value, observation.id)

        # Reuse a property that has already been observed on one entity as a
        # reason to inspect whether it is observable on another entity. This
        # proposes a measurement, not a shared-property assumption.
        known_properties: dict[str, list[tuple[str, str]]] = {}
        covered: set[tuple[str, str]] = set()
        origin_to_observation = {
            str(origin.id): origin.description.removeprefix("World observation ID: ")
            for origin in world.core.evidence_origins()
            if origin.description.startswith("World observation ID: ")
        }
        for proposition in world.core.propositions():
            if proposition.predicate != "HAS_PROPERTY" or proposition.context != world.environment_id:
                continue
            args = {item.role: item.referent for item in proposition.arguments}
            subject = next((item for item in world.entities() if item.concept_id == args.get("SUBJECT")), None)
            prop_concept = world.core.resolve_referent(args.get("PROPERTY")) if args.get("PROPERTY") is not None else None
            property_name = getattr(prop_concept, "label", None)
            if subject is None or not property_name:
                continue
            evidence = world.core.evidence_for(proposition.id)
            observation_ids = tuple(dict.fromkeys(
                origin_to_observation[str(item.underlying_origin_id)]
                for item in evidence
                if item.stance.value == "SUPPORTS"
                and str(item.underlying_origin_id) in origin_to_observation
            ))
            if not observation_ids:
                continue
            covered.add((subject.id, property_name))
            known_properties.setdefault(property_name, []).append((subject.id, observation_ids[-1]))

        entities_by_id = {item.id: item for item in world.entities()}
        for property_name, exemplars in sorted(known_properties.items()):
            for target in world.entities():
                if target.label is None or (target.id, property_name) in covered:
                    continue
                for reference_id, property_observation_id in exemplars:
                    if reference_id == target.id:
                        continue
                    provenance = tuple(dict.fromkeys((
                        property_observation_id, target.first_observation_id
                    )))
                    signature = (
                        WorldTaskKind.OBSERVE_PROPERTY, target.id, property_name,
                        reference_id, provenance,
                    )
                    candidates.append((signature, WorldTaskKind.OBSERVE_PROPERTY, {
                        "evidence_observation_ids": provenance,
                        "target_entity_id": target.id,
                        "property_name": property_name,
                        "reference_entity_id": reference_id,
                        "required_output": ("PROPERTY_VALUE_OR_UNOBSERVED",),
                    }))
                    break

        generated: list[WorldTask] = []
        for signature, kind, fields in candidates:
            if signature in self._seen:
                continue
            if len(generated) >= max_proposals:
                break
            task = WorldTask(
                id=f"WORLD_TASK_{len(self._tasks) + 1}",
                environment_id=world.environment_id,
                kind=kind,
                status=WorldTaskStatus.PROPOSED,
                step_budget=self.default_step_budget,
                **fields,
            )
            self._seen.add(signature)
            self._tasks[task.id] = task
            generated.append(task)
        return tuple(generated)

    def transition(self, task_id: str, status: WorldTaskStatus) -> WorldTask:
        if not isinstance(status, WorldTaskStatus):
            raise TypeError("status must be a WorldTaskStatus")
        try:
            current = self._tasks[task_id]
        except KeyError as error:
            raise KeyError(f"unknown world task ID: {task_id}") from error
        if status not in _TRANSITIONS[current.status]:
            raise ValueError(
                f"invalid world-task transition: {current.status.value} -> {status.value}"
            )
        updated = replace(current, status=status)
        self._tasks[task_id] = updated
        return updated
