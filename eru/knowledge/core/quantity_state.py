"""Evidence-backed observed quantity states.

Derived state transitions are intentionally not implemented in this module yet.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from eru.knowledge.core.semantic_core import ConceptId, EventId, EvidenceId, PropositionId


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
class QuantityTransition:
    """Evidence-linked acquisition candidate; it does not calculate a new state."""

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

