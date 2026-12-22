"""Observed and derived quantity states with explicit provenance."""


from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from eru.knowledge.core.calculator import CalculationTrace
    from eru.knowledge.core.semantic_core import ConceptId, DerivationId, EventId, EvidenceId, PropositionId


@dataclass(frozen=True)
class QuantityState:
    """An observed quantity for one owner and one item kind."""

    owner_id: ConceptId
    item_kind_id: ConceptId
    proposition_id: PropositionId
    evidence_id: EvidenceId
    value: Decimal
    unit: str

    def __post_init__(self) -> None:
        if isinstance(self.value, bool):
            raise ValueError("quantity state value must be a finite number")
        try:
            value = self.value if isinstance(self.value, Decimal) else Decimal(str(self.value))
        except (InvalidOperation, ValueError) as error:
            raise ValueError("quantity state value must be a finite number") from error
        if not value.is_finite() or value < 0:
            raise ValueError("quantity state value must be finite and non-negative")
        if not self.unit.strip():
            raise ValueError("quantity state unit must not be empty")
        object.__setattr__(self, "value", value)
        object.__setattr__(self, "unit", self.unit.strip().upper())



@dataclass(frozen=True)
class QuantityChangeObservation:
    """Evidence-backed before/after quantity observations around an event."""

    id: str
    owner_id: ConceptId
    item_kind_id: ConceptId
    event_id: EventId
    before_proposition_id: PropositionId
    before_evidence_id: EvidenceId
    after_proposition_id: PropositionId
    after_evidence_id: EvidenceId
    occurrence_proposition_id: PropositionId
    occurrence_evidence_id: EvidenceId


@dataclass(frozen=True)
class QuantityTransition:
    """Acquisition transition from an observed or previously derived quantity state."""

    owner_id: ConceptId
    item_kind_id: ConceptId
    starting_proposition_id: PropositionId
    starting_evidence_id: EvidenceId
    event_id: EventId
    occurrence_proposition_id: PropositionId
    occurrence_evidence_id: EvidenceId
    success_proposition_id: PropositionId
    success_evidence_id: EvidenceId
    amount_proposition_id: PropositionId
    amount_evidence_id: EvidenceId
    starting_derived_state_id: str | None = None


@dataclass(frozen=True)
class DerivedQuantityState:
    """A calculated quantity state with explicit source and derivation references."""

    id: str
    owner_id: ConceptId
    item_kind_id: ConceptId
    transition: QuantityTransition
    value: Decimal
    unit: str
    conclusion_proposition_id: PropositionId
    derivation_id: DerivationId
    trace: CalculationTrace

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("derived quantity state ID must not be empty")
        if isinstance(self.value, bool):
            raise ValueError("derived quantity value must be a finite non-negative number")
        try:
            value = self.value if isinstance(self.value, Decimal) else Decimal(str(self.value))
        except (InvalidOperation, ValueError) as error:
            raise ValueError("derived quantity value must be a finite non-negative number") from error
        if not value.is_finite() or value < 0:
            raise ValueError("derived quantity value must be a finite non-negative number")
        if not self.unit.strip():
            raise ValueError("derived quantity unit must not be empty")
        object.__setattr__(self, "value", value)
        object.__setattr__(self, "unit", self.unit.strip().upper())

    def verify(self, core) -> bool:
        """Recheck source evidence, arithmetic, conclusion, and derivation links."""
        from eru.knowledge.core.acquisition_quantity_reasoner import AcquisitionQuantityReasoner
        from eru.knowledge.core.semantic_core import PropositionAssessment

        if self not in core.derived_quantity_states():
            return False
        if self.transition.owner_id != self.owner_id or self.transition.item_kind_id != self.item_kind_id:
            return False
        try:
            result = AcquisitionQuantityReasoner(core).evaluate(self.transition)
        except (KeyError, ValueError, ArithmeticError):
            return False
        if result.value != self.value or result.unit != self.unit or result.trace != self.trace:
            return False
        proposition = core.get_proposition(self.conclusion_proposition_id)
        derivation = core.get_derivation(self.derivation_id)
        if proposition is None or derivation is None:
            return False
        if proposition.predicate != "HAS_QUANTITY":
            return False
        if proposition.referent_for_role("SUBJECT") != self.owner_id:
            return False
        if proposition.referent_for_role("OBJECT") != self.item_kind_id:
            return False
        if proposition.data is None or proposition.data.kind != "NUMBER" or Decimal(proposition.data.value) != self.value:
            return False
        expected_premises = (
            self.transition.starting_proposition_id,
            self.transition.amount_proposition_id,
            self.transition.occurrence_proposition_id,
            self.transition.success_proposition_id,
        )
        return (
            derivation.conclusion == self.conclusion_proposition_id
            and derivation.rule == "ACQUISITION_QUANTITY_ADDITION_V1"
            and derivation.premises == expected_premises
            and core.assessment_for(self.conclusion_proposition_id) in (
                PropositionAssessment.INFERRED,
                PropositionAssessment.SUPPORTED,
            )
            and self.trace.verify()
        )
