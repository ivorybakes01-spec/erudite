"""Environment-independent vocabulary for representing observed worlds.

The vocabulary defines representational concepts, not facts about any particular
world. It does not create entities, infer properties, or decide what is true.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable


class WorldConceptKind(str, Enum):
    """Broad representational role of a world concept."""

    ENTITY = "ENTITY"
    PROPERTY = "PROPERTY"
    RELATIONSHIP = "RELATIONSHIP"
    ACTION = "ACTION"
    EVENT = "EVENT"
    STATE = "STATE"
    CHANGE = "CHANGE"
    OBSERVATION = "OBSERVATION"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class WorldConcept:
    """One named concept in the general world vocabulary."""

    id: str
    label: str
    kind: WorldConceptKind
    definition: str
    parent_id: str | None = None
    limitations: str = ""

    def __post_init__(self) -> None:
        if any(
            not isinstance(value, str) or not value.strip()
            for value in (self.id, self.label, self.definition)
        ):
            raise ValueError("world concept ID, label, and definition must be non-empty")
        if self.parent_id is not None and (
            not isinstance(self.parent_id, str) or not self.parent_id.strip()
        ):
            raise ValueError("parent concept ID must be non-empty when supplied")
        if not isinstance(self.kind, WorldConceptKind):
            raise TypeError("kind must be a WorldConceptKind")
        if not isinstance(self.limitations, str):
            raise TypeError("concept limitations must be a string")


class WorldVocabulary:
    """A small extensible catalog of concepts used to describe a world.

    Entries are definitions in Eru's representational vocabulary. They are not
    SemanticCore propositions and cannot be treated as observations or facts.
    """

    FORMAT = "eru.world-vocabulary"
    VERSION = 1

    def __init__(self, concepts: Iterable[WorldConcept] = ()) -> None:
        self._concepts: dict[str, WorldConcept] = {}
        for concept in concepts:
            self.add(concept)

    def add(self, concept: WorldConcept) -> WorldConcept:
        if not isinstance(concept, WorldConcept):
            raise TypeError("concept must be a WorldConcept")
        if concept.id in self._concepts:
            if self._concepts[concept.id] == concept:
                return concept
            raise ValueError(f"world concept ID already exists: {concept.id}")
        if concept.parent_id is not None and concept.parent_id not in self._concepts:
            raise ValueError(f"unknown parent world concept: {concept.parent_id}")
        self._concepts[concept.id] = concept
        return concept

    def get(self, concept_id: str) -> WorldConcept:
        return self._concepts[concept_id]

    def all(self) -> tuple[WorldConcept, ...]:
        return tuple(self._concepts.values())

    def by_kind(self, kind: WorldConceptKind) -> tuple[WorldConcept, ...]:
        return tuple(item for item in self._concepts.values() if item.kind is kind)

    def children_of(self, concept_id: str) -> tuple[WorldConcept, ...]:
        self.get(concept_id)
        return tuple(
            item for item in self._concepts.values()
            if item.parent_id == concept_id
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "concepts": [
                {
                    "id": item.id,
                    "label": item.label,
                    "kind": item.kind.value,
                    "definition": item.definition,
                    "parent_id": item.parent_id,
                    "limitations": item.limitations,
                }
                for item in self._concepts.values()
            ],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "WorldVocabulary":
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported world-vocabulary snapshot")
        raw_concepts = payload.get("concepts")
        if not isinstance(raw_concepts, list):
            raise TypeError("world-vocabulary concepts must be a list")
        vocabulary = cls()
        for raw in raw_concepts:
            if not isinstance(raw, dict):
                raise TypeError("world-vocabulary entries must be objects")
            parent_id = raw.get("parent_id")
            vocabulary.add(WorldConcept(
                id=str(raw["id"]),
                label=str(raw["label"]),
                kind=WorldConceptKind(raw["kind"]),
                definition=str(raw["definition"]),
                parent_id=None if parent_id is None else str(parent_id),
                limitations=str(raw.get("limitations", "")),
            ))
        return vocabulary


def general_world_vocabulary() -> WorldVocabulary:
    """Return Eru's minimal, environment-independent world concepts.

    The entries define ways to represent something if it is encountered. They
    do not assert that any particular entity, property, action, or event exists.
    """
    return WorldVocabulary((
        WorldConcept(
            "entity", "Entity", WorldConceptKind.ENTITY,
            "Something represented as an individual or identifiable thing.",
            limitations=(
                "Recognizing an entity does not identify its type, properties, "
                "behavior, or existence beyond the evidence that prompted the record."
            ),
        ),
        WorldConcept(
            "agent", "Agent", WorldConceptKind.ENTITY,
            "An entity represented as capable of acting in the modeled context.",
            parent_id="entity",
            limitations="Agency must be supported in context; do not infer intention from movement alone.",
        ),
        WorldConcept(
            "object", "Object", WorldConceptKind.ENTITY,
            "An entity represented as a thing that can be observed or interacted with.",
            parent_id="entity",
        ),
        WorldConcept(
            "location", "Location", WorldConceptKind.ENTITY,
            "An entity or region used to represent where something may be situated.",
            parent_id="entity",
            limitations="A location label does not establish exact coordinates or boundaries.",
        ),
        WorldConcept(
            "resource", "Resource", WorldConceptKind.ENTITY,
            "An entity treated as potentially usable, consumable, or available for some purpose.",
            parent_id="entity",
            limitations="Usefulness and availability depend on context and require evidence.",
        ),
        WorldConcept(
            "property", "Property", WorldConceptKind.PROPERTY,
            "A characteristic or value that may be attributed to an entity or state.",
            limitations="An unobserved property remains unknown, not false.",
        ),
        WorldConcept(
            "relationship", "Relationship", WorldConceptKind.RELATIONSHIP,
            "A represented connection or association between entities or other concepts.",
            limitations="A relationship label alone does not establish causation.",
        ),
        WorldConcept(
            "action", "Action", WorldConceptKind.ACTION,
            "A represented operation that an agent or system may perform or attempt.",
            limitations="An available or attempted action is not proof that it succeeded.",
        ),
        WorldConcept(
            "event", "Event", WorldConceptKind.EVENT,
            "Something represented as occurring within a world or modeled process.",
            limitations="An event record should preserve its source and observed time or order when available.",
        ),
        WorldConcept(
            "state", "State", WorldConceptKind.STATE,
            "A representation of relevant conditions at a particular point or interval.",
            limitations="A state description may be partial and must not imply that unrecorded details are absent.",
        ),
        WorldConcept(
            "change", "Change", WorldConceptKind.CHANGE,
            "A difference between represented states or observations.",
            limitations="A change after an action does not by itself prove that the action caused it.",
        ),
        WorldConcept(
            "observation", "Observation", WorldConceptKind.OBSERVATION,
            "A record of information received from an observer, sensor, or environment interface.",
            limitations="An observation is evidence with provenance, not automatic truth.",
        ),
        WorldConcept(
            "unknown", "Unknown", WorldConceptKind.UNKNOWN,
            "A value, identity, relationship, rule, or explanation that is not currently established.",
            limitations="Unknown must remain distinct from false, absent, or impossible.",
        ),
    ))
