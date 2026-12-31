"""Read-only, evidence-preserving inspection of Eru's known world.

This module deliberately performs no inference, promotion, identity merging, or
mutation. It assembles existing SemanticCore records into inspectable views.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from eru.knowledge.core.semantic_core_models import (
    Concept,
    ConceptId,
    Derivation,
    Event,
    Evidence,
    KnowledgeStatus,
    Proposition,
    PropositionId,
    PropositionAssessment,
    QuantityMeasurement,
    SpatialPosition,
    SpatialRegion,
)

if TYPE_CHECKING:
    from eru.knowledge.core.semantic_core import SemanticCore


@dataclass(frozen=True)
class PropositionWorldView:
    proposition: Proposition
    status: KnowledgeStatus
    assessment: PropositionAssessment
    evidence: tuple[Evidence, ...]
    derivations: tuple[Derivation, ...]
    quantity_measurements: tuple[QuantityMeasurement, ...]
    spatial_positions: tuple[SpatialPosition, ...]
    spatial_regions: tuple[SpatialRegion, ...]


@dataclass(frozen=True)
class EntityWorldView:
    """All currently registered information connected to one entity identity.

    A Concept is a referent identity, not proof of a real-world entity.
    Relationships retain their complete role-bearing propositions.
    """

    concept: Concept
    relationships: tuple[PropositionWorldView, ...]
    participating_events: tuple[Event, ...]
    gaps: tuple[str, ...]

    @property
    def has_active_relationship_evidence(self) -> bool:
        """Whether any relationship involving this identity has active evidence.

        This is not an existence verdict: evidence may concern a property or
        relation and its stance/status still needs inspection.
        """
        return any(view.evidence for view in self.relationships)


@dataclass(frozen=True)
class WorldInventory:
    """Read-only overview of registered world-model records."""

    entity_count: int
    proposition_count: int
    evidence_count: int
    active_evidence_count: int
    event_frame_count: int
    entities_without_relationships: tuple[ConceptId, ...]
    propositions_without_active_evidence: tuple[str, ...]
    unresolved_propositions: tuple[str, ...]


class WorldUnderstanding:
    """Read-only inspection service over the canonical SemanticCore."""

    def __init__(self, core: SemanticCore) -> None:
        self._core = core

    def _proposition_view(self, proposition: Proposition) -> PropositionWorldView:
        evidence = self._core.active_evidence_for(proposition.id)
        return PropositionWorldView(
            proposition=proposition,
            status=self._core.status_for(proposition.id),
            assessment=self._core.assessment_for(proposition.id),
            evidence=evidence,
            derivations=self._core.derivations_for(proposition.id),
            quantity_measurements=self._core.quantity_measurements_for(proposition.id),
            spatial_positions=self._core.spatial_positions_for(proposition.id),
            spatial_regions=self._core.spatial_regions_for(proposition.id),
        )

    def inspect_entity(self, concept_id: ConceptId) -> EntityWorldView:
        concept = self._core.get_concept(concept_id)
        if concept is None:
            raise KeyError(f"unknown entity identity: {concept_id}")

        relationships = tuple(
            self._proposition_view(proposition)
            for proposition in self._core.propositions()
            if any(argument.referent == concept_id for argument in proposition.arguments)
        )
        events = tuple(
            event
            for event in self._core.events()
            if any(argument.referent == concept_id for argument in event.roles)
        )
        gaps: list[str] = []
        if not relationships:
            gaps.append("NO_RECORDED_RELATIONSHIPS")
        if not any(view.evidence for view in relationships):
            gaps.append("NO_ACTIVE_EVIDENCE_FOR_RELATIONSHIPS")
        if any(view.assessment in {
            PropositionAssessment.UNKNOWN,
            PropositionAssessment.CHALLENGED,
            PropositionAssessment.CONFLICTING,
        } for view in relationships):
            gaps.append("UNRESOLVED_OR_CONFLICTING_RELATIONSHIPS")
        if events:
            gaps.append("EVENT_FRAMES_DO_NOT_ESTABLISH_EVENT_OCCURRENCE")
        return EntityWorldView(
            concept=concept,
            relationships=relationships,
            participating_events=events,
            gaps=tuple(gaps),
        )

    def inspect_proposition(self, proposition_id: PropositionId) -> PropositionWorldView:
        proposition = self._core.get_proposition(proposition_id)
        if proposition is None:
            raise KeyError(f"unknown proposition: {proposition_id}")
        return self._proposition_view(proposition)

    def inventory(self) -> WorldInventory:
        propositions = self._core.propositions()
        active = tuple(
            evidence for evidence in self._core.evidences()
            if self._core.is_evidence_active(evidence.id)
        )
        without_active = tuple(
            str(proposition.id) for proposition in propositions
            if not self._core.active_evidence_for(proposition.id)
        )
        unresolved = tuple(
            str(proposition.id) for proposition in propositions
            if self._core.assessment_for(proposition.id) in {
                PropositionAssessment.UNKNOWN,
                PropositionAssessment.CHALLENGED,
                PropositionAssessment.CONFLICTING,
            }
        )
        connected = {
            argument.referent
            for proposition in propositions
            for argument in proposition.arguments
        }
        return WorldInventory(
            entity_count=len(self._core.concepts()),
            proposition_count=len(propositions),
            evidence_count=len(self._core.evidences()),
            active_evidence_count=len(active),
            event_frame_count=len(self._core.events()),
            entities_without_relationships=tuple(
                concept.id for concept in self._core.concepts()
                if concept.id not in connected
            ),
            propositions_without_active_evidence=without_active,
            unresolved_propositions=unresolved,
        )
