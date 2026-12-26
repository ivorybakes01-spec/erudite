"""Evidence-backed representation of a particular observed world.

WorldModel is an adapter over SemanticCore, not a second truth database. It
stores stable local entity handles and observation history while canonical
claims and their evidence remain in SemanticCore. Missing observations are
never converted into negative claims.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Mapping
from uuid import uuid4

from eru.knowledge.core.semantic_core import (
    Argument,
    ConceptId,
    EvidenceOrigin,
    EvidenceStance,
    KnowledgeStatus,
    Polarity,
    Proposition,
    Quantification,
    Scope,
    SemanticCore,
)


def _id() -> str:
    return str(uuid4())


class ObservationCoverage(str, Enum):
    NOT_OBSERVED = "NOT_OBSERVED"
    OBSERVED_PRESENT = "OBSERVED_PRESENT"
    OBSERVED_ABSENT = "OBSERVED_ABSENT"


@dataclass(frozen=True)
class WorldObservation:
    id: str
    environment_id: str
    sequence: int
    source: str
    values: tuple[tuple[str, str], ...]
    observed_at: str | None = None


@dataclass(frozen=True)
class WorldEntity:
    """Stable identity for a referent; its label/type may remain unknown."""

    id: str
    concept_id: ConceptId
    environment_id: str
    label: str | None
    type_label: str | None
    first_observation_id: str
    last_observation_id: str


@dataclass(frozen=True)
class WorldChange:
    key: str
    previous_value: str | None
    current_value: str | None


class WorldModel:
    """Record observations about one environment without guessing hidden facts.

    Use record_property/record_relationship only when the caller has actual
    evidence for the stated value or absence. The caller supplies observation
    IDs so every proposition remains traceable to a recorded observation.
    """

    FORMAT = "eru.world-model"
    VERSION = 1

    def __init__(
        self,
        environment_id: str,
        *,
        core: SemanticCore | None = None,
        environment_label: str | None = None,
    ) -> None:
        if not isinstance(environment_id, str) or not environment_id.strip():
            raise ValueError("environment_id must be non-empty")
        self.environment_id = environment_id
        self.core = core if core is not None else SemanticCore()
        self._environment_concept = self.core.create_concept(
            label=environment_label or environment_id,
            description="Identity of the environment in which observations were made.",
        )
        self._observations: dict[str, WorldObservation] = {}
        self._entities: dict[str, WorldEntity] = {}
        self._sequence = 0
        self._latest_values: dict[str, str] = {}

    @property
    def environment_concept_id(self) -> ConceptId:
        return self._environment_concept.id

    def observations(self) -> tuple[WorldObservation, ...]:
        return tuple(self._observations.values())

    def entities(self) -> tuple[WorldEntity, ...]:
        return tuple(self._entities.values())

    def observe(
        self,
        values: Mapping[str, str],
        *,
        source: str,
        observed_at: str | None = None,
    ) -> tuple[WorldObservation, tuple[WorldChange, ...]]:
        """Append one visible snapshot and compare it with the prior snapshot.

        Only keys present in the new snapshot are compared. A missing key means
        that the interface did not report it; it is not treated as deletion.
        """
        if not isinstance(source, str) or not source.strip():
            raise ValueError("observation source must be non-empty")
        normalized = dict(values)
        if any(
            not isinstance(key, str) or not key.strip()
            or not isinstance(value, str) or not value.strip()
            for key, value in normalized.items()
        ):
            raise ValueError("observation keys and values must be non-empty strings")
        self._sequence += 1
        observation = WorldObservation(
            _id(), self.environment_id, self._sequence, source,
            tuple(sorted(normalized.items())), observed_at,
        )
        changes = tuple(
            WorldChange(key, self._latest_values.get(key), value)
            for key, value in sorted(normalized.items())
            if key not in self._latest_values or self._latest_values[key] != value
        )
        self._observations[observation.id] = observation
        self._latest_values.update(normalized)
        return observation, changes

    def get_observation(self, observation_id: str) -> WorldObservation:
        return self._observations[observation_id]

    def register_entity(
        self,
        observation_id: str,
        *,
        label: str | None = None,
        type_label: str | None = None,
        entity_id: str | None = None,
    ) -> WorldEntity:
        """Register an observed referent; unknown labels/types are permitted."""
        observation = self._require_observation(observation_id)
        if label is not None and (not isinstance(label, str) or not label.strip()):
            raise ValueError("entity label must be non-empty when supplied")
        if type_label is not None and (
            not isinstance(type_label, str) or not type_label.strip()
        ):
            raise ValueError("entity type must be non-empty when supplied")
        key = entity_id or _id()
        if not isinstance(key, str) or not key.strip():
            raise ValueError("entity_id must be non-empty")
        if key in self._entities:
            current = self._entities[key]
            if current.environment_id != self.environment_id:
                raise ValueError("entity belongs to a different environment")
            updated = WorldEntity(
                current.id, current.concept_id, current.environment_id,
                current.label if label is None else label,
                current.type_label if type_label is None else type_label,
                current.first_observation_id, observation_id,
            )
            self._entities[key] = updated
            return updated
        concept = self.core.create_concept(
            label=label,
            description=(
                "Observed-world referent. Its identity does not establish an "
                "unknown type, properties, or behavior."
            ),
        )
        entity = WorldEntity(
            key, concept.id, self.environment_id, label, type_label,
            observation_id, observation_id,
        )
        self._entities[key] = entity
        environment_claim = self.core.create_proposition(
            "OBSERVED_IN",
            (
                Argument("SUBJECT", concept.id),
                Argument("ENVIRONMENT", self._environment_concept.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context=self.environment_id,
        )
        self._attach_evidence(environment_claim, observation, f"Entity {key} registered in visible observation.")
        return entity

    def record_property(
        self,
        entity_id: str,
        property_name: str,
        value: str,
        observation_id: str,
        *,
        present: bool = True,
    ) -> Proposition:
        """Record an evidenced property value or explicitly observed absence."""
        entity = self._require_entity(entity_id)
        observation = self._require_observation(observation_id)
        self._validate_term(property_name, "property_name")
        self._validate_term(value, "property value")
        property_concept = self.core.create_concept(
            label=property_name,
            description="Property vocabulary item used in an observed-world claim.",
        )
        value_concept = self.core.create_concept(
            label=value,
            description="Observed value label; its meaning is context-dependent.",
        )
        proposition = self.core.create_proposition(
            "HAS_PROPERTY",
            (
                Argument("SUBJECT", entity.concept_id),
                Argument("PROPERTY", property_concept.id),
                Argument("VALUE", value_concept.id),
            ),
            polarity=Polarity.POSITIVE if present else Polarity.NEGATIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context=self.environment_id,
        )
        self._attach_evidence(
            proposition, observation,
            f"Observed property {property_name}={value} for entity {entity_id}; present={present}.",
        )
        return proposition

    def record_relationship(
        self,
        subject_id: str,
        relationship: str,
        object_id: str,
        observation_id: str,
        *,
        present: bool = True,
    ) -> Proposition:
        """Record an observed relationship; no causal meaning is implied."""
        subject = self._require_entity(subject_id)
        obj = self._require_entity(object_id)
        observation = self._require_observation(observation_id)
        self._validate_term(relationship, "relationship")
        relation_concept = self.core.create_concept(
            label=relationship,
            description="Relationship label; it does not imply causation.",
        )
        proposition = self.core.create_proposition(
            "HAS_RELATIONSHIP",
            (
                Argument("SUBJECT", subject.concept_id),
                Argument("RELATIONSHIP", relation_concept.id),
                Argument("OBJECT", obj.concept_id),
            ),
            polarity=Polarity.POSITIVE if present else Polarity.NEGATIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context=self.environment_id,
        )
        self._attach_evidence(
            proposition, observation,
            f"Observed relationship {subject_id} {relationship} {object_id}; present={present}.",
        )
        return proposition

    def property_coverage(
        self, entity_id: str, property_name: str, value: str
    ) -> ObservationCoverage:
        """Return evidence coverage without treating missing records as false."""
        entity = self._require_entity(entity_id)
        self._validate_term(property_name, "property_name")
        self._validate_term(value, "property value")
        for proposition in self.core.propositions():
            if proposition.predicate != "HAS_PROPERTY" or proposition.context != self.environment_id:
                continue
            args = {item.role: item.referent for item in proposition.arguments}
            if args.get("SUBJECT") != entity.concept_id:
                continue
            prop = self.core.resolve_referent(args["PROPERTY"])
            val = self.core.resolve_referent(args["VALUE"])
            if getattr(prop, "label", None) == property_name and getattr(val, "label", None) == value:
                evidence = self.core.evidence_for(proposition.id)
                if evidence:
                    if any(item.stance is EvidenceStance.SUPPORTS for item in evidence):
                        return (
                            ObservationCoverage.OBSERVED_PRESENT
                            if proposition.polarity is Polarity.POSITIVE
                            else ObservationCoverage.OBSERVED_ABSENT
                        )
        return ObservationCoverage.NOT_OBSERVED

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "environment_id": self.environment_id,
            "environment_concept_id": str(self._environment_concept.id),
            "semantic_core": self.core.to_dict(),
            "sequence": self._sequence,
            "observations": [
                {
                    "id": item.id, "environment_id": item.environment_id,
                    "sequence": item.sequence, "source": item.source,
                    "values": [list(pair) for pair in item.values],
                    "observed_at": item.observed_at,
                }
                for item in self._observations.values()
            ],
            "entities": [
                {
                    "id": item.id, "concept_id": str(item.concept_id),
                    "environment_id": item.environment_id, "label": item.label,
                    "type_label": item.type_label,
                    "first_observation_id": item.first_observation_id,
                    "last_observation_id": item.last_observation_id,
                }
                for item in self._entities.values()
            ],
            "latest_values": dict(self._latest_values),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "WorldModel":
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported world-model snapshot")
        core_payload = payload.get("semantic_core")
        if not isinstance(core_payload, dict):
            raise TypeError("world-model semantic_core must be an object")
        model = cls.__new__(cls)
        model.environment_id = str(payload["environment_id"])
        if not model.environment_id.strip():
            raise ValueError("environment_id must be non-empty")
        model.core = SemanticCore.from_dict(core_payload)
        model._environment_concept = model.core.get_concept(
            ConceptId(str(payload["environment_concept_id"]))
        )
        if model._environment_concept is None:
            raise ValueError("world-model environment concept is missing")
        model._sequence = int(payload.get("sequence", 0))
        model._observations = {}
        for raw in payload.get("observations", []):
            if not isinstance(raw, dict):
                raise TypeError("world-model observations must be objects")
            item = WorldObservation(
                str(raw["id"]), str(raw["environment_id"]), int(raw["sequence"]),
                str(raw["source"]),
                tuple((str(pair[0]), str(pair[1])) for pair in raw["values"]),
                None if raw.get("observed_at") is None else str(raw["observed_at"]),
            )
            if item.environment_id != model.environment_id or item.id in model._observations:
                raise ValueError("invalid or duplicate world observation")
            model._observations[item.id] = item
        model._entities = {}
        for raw in payload.get("entities", []):
            if not isinstance(raw, dict):
                raise TypeError("world-model entities must be objects")
            item = WorldEntity(
                str(raw["id"]), ConceptId(str(raw["concept_id"])),
                str(raw["environment_id"]),
                None if raw.get("label") is None else str(raw["label"]),
                None if raw.get("type_label") is None else str(raw["type_label"]),
                str(raw["first_observation_id"]), str(raw["last_observation_id"]),
            )
            if item.environment_id != model.environment_id or item.id in model._entities:
                raise ValueError("invalid or duplicate world entity")
            if model.core.get_concept(item.concept_id) is None:
                raise ValueError("world entity references a missing semantic concept")
            if item.first_observation_id not in model._observations or item.last_observation_id not in model._observations:
                raise ValueError("world entity references a missing observation")
            model._entities[item.id] = item
        latest = payload.get("latest_values", {})
        if not isinstance(latest, dict):
            raise TypeError("latest_values must be an object")
        model._latest_values = {str(k): str(v) for k, v in latest.items()}
        if model._sequence < len(model._observations):
            raise ValueError("world-model sequence precedes its observation history")
        return model

    def _attach_evidence(
        self, proposition: Proposition, observation: WorldObservation, content: str
    ) -> None:
        origin_record = self.core.create_evidence_origin(
            f"World observation ID: {observation.id}"
        )
        self.core.create_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            observation.source,
            1.0,
            content=content,
            origin=EvidenceOrigin.OBSERVATION,
            underlying_origin_id=origin_record.id,
        )

    def _require_observation(self, observation_id: str) -> WorldObservation:
        try:
            return self._observations[observation_id]
        except KeyError as error:
            raise KeyError(f"unknown observation ID: {observation_id}") from error

    def _require_entity(self, entity_id: str) -> WorldEntity:
        try:
            return self._entities[entity_id]
        except KeyError as error:
            raise KeyError(f"unknown world entity ID: {entity_id}") from error

    @staticmethod
    def _validate_term(value: str, name: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be non-empty")
