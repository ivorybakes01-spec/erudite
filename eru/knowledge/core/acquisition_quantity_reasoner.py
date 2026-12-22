"""Semantically justified quantity addition for validated acquisitions.

This layer accepts only an already validated acquisition transition. It does not
create or persist a new quantity state; it returns a verifiable calculation
candidate while preserving the observed starting state.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from eru.knowledge.core.calculator import CalculationTrace, calculate_with_trace
from eru.knowledge.core.quantity_state import DerivedQuantityState, QuantityState, QuantityTransition
from eru.knowledge.core.quantity_units import convert_value, unit_definition
from eru.knowledge.core.semantic_core import (
    EvidenceStance,
    PropositionAssessment,
    SemanticCore,
)


@dataclass(frozen=True)
class AcquisitionQuantityResult:
    """Calculated quantity with its validated transition and source references."""

    transition: QuantityTransition
    starting_state: QuantityState | DerivedQuantityState
    starting_value: Decimal
    acquired_value: Decimal
    unit: str
    trace: CalculationTrace

    @property
    def value(self) -> Decimal:
        return self.trace.result

    def verify(self, core: SemanticCore) -> bool:
        if self.transition not in core.quantity_transitions():
            return False
        if isinstance(self.starting_state, DerivedQuantityState):
            if self.starting_state not in core.derived_quantity_states() or not self.starting_state.verify(core):
                return False
        elif self.starting_state not in core.quantity_states():
            return False
        transition = self.transition
        if self.starting_state.owner_id != transition.owner_id or self.starting_state.item_kind_id != transition.item_kind_id:
            return False
        if isinstance(self.starting_state, DerivedQuantityState):
            if transition.starting_derived_state_id != self.starting_state.id or self.starting_state.conclusion_proposition_id != transition.starting_proposition_id:
                return False
            expected_start, starting_unit = self.starting_state.value, self.starting_state.unit
        else:
            if transition.starting_derived_state_id is not None or self.starting_state.proposition_id != transition.starting_proposition_id or self.starting_state.evidence_id != transition.starting_evidence_id:
                return False
            starting_measurement = _measurement(core, transition.starting_proposition_id, transition.starting_evidence_id)
            if starting_measurement is None or not _supported(core, transition.starting_proposition_id, transition.starting_evidence_id):
                return False
            expected_start, starting_unit = starting_measurement.value, starting_measurement.unit

        amount_measurement = _measurement(
            core, transition.amount_proposition_id, transition.amount_evidence_id
        )
        if amount_measurement is None:
            return False
        if not _supported(core, transition.amount_proposition_id, transition.amount_evidence_id):
            return False
        if not _supported(core, transition.occurrence_proposition_id, transition.occurrence_evidence_id):
            return False
        if not _supported(core, transition.success_proposition_id, transition.success_evidence_id):
            return False
        if unit_definition(starting_unit).dimension != "count":
            return False
        if unit_definition(amount_measurement.unit).dimension != "count":
            return False

        converted_amount = convert_value(
            amount_measurement.value, amount_measurement.unit, starting_unit
        )
        if self.starting_value != expected_start or self.acquired_value != converted_amount:
            return False
        if self.unit != starting_unit:
            return False
        if dict(self.trace.variables) != {
            "acquired": converted_amount,
            "starting": expected_start,
        }:
            return False
        return self.trace.expression == "starting + acquired" and self.trace.verify()


class AcquisitionQuantityReasoner:
    """Apply the explicit additive rule to one validated acquisition transition."""

    def __init__(self, core: SemanticCore) -> None:
        self.core = core

    def evaluate(self, transition: QuantityTransition) -> AcquisitionQuantityResult:
        if transition not in self.core.quantity_transitions():
            raise ValueError("acquisition transition is not registered in this core")
        if transition.starting_derived_state_id is not None:
            starting_state = next((state for state in self.core.derived_quantity_states() if state.id == transition.starting_derived_state_id), None)
            if starting_state is None or not starting_state.verify(self.core):
                raise ValueError("acquisition transition has no valid starting derived quantity state")
            if starting_state.conclusion_proposition_id != transition.starting_proposition_id:
                raise ValueError("starting derived quantity proposition does not match transition")
            starting_value, starting_unit = starting_state.value, starting_state.unit
        else:
            starting_state = next((state for state in self.core.quantity_states() if state.owner_id == transition.owner_id and state.item_kind_id == transition.item_kind_id and state.proposition_id == transition.starting_proposition_id and state.evidence_id == transition.starting_evidence_id), None)
            if starting_state is None:
                raise ValueError("acquisition transition has no registered starting quantity state")
            starting = _measurement(self.core, transition.starting_proposition_id, transition.starting_evidence_id)
            if starting is None or not _supported(self.core, transition.starting_proposition_id, transition.starting_evidence_id):
                raise ValueError("starting observed quantity is no longer supported")
            starting_value, starting_unit = starting.value, starting.unit

        amount = _measurement(self.core, transition.amount_proposition_id, transition.amount_evidence_id)
        if amount is None:
            raise ValueError("acquisition transition is missing its amount measurement")
        for proposition_id, evidence_id in (
            (transition.amount_proposition_id, transition.amount_evidence_id),
            (transition.occurrence_proposition_id, transition.occurrence_evidence_id),
            (transition.success_proposition_id, transition.success_evidence_id),
        ):
            if not _supported(self.core, proposition_id, evidence_id):
                raise ValueError("acquisition transition evidence is no longer unconflicted and supported")

        if unit_definition(starting_unit).dimension != "count" or unit_definition(amount.unit).dimension != "count":
            raise ValueError("acquisition addition requires compatible count units")
        acquired_value = convert_value(amount.value, amount.unit, starting_unit)
        trace = calculate_with_trace(
            "starting + acquired",
            {"starting": starting_value, "acquired": acquired_value},
        )
        result = AcquisitionQuantityResult(
            transition, starting_state, starting_value, acquired_value, starting_unit, trace
        )
        if not result.verify(self.core):
            raise ArithmeticError("acquisition quantity calculation failed verification")
        return result

    def derive(self, transition: QuantityTransition):
        """Persist the verified result once, retaining its inspectable proof links."""
        result = self.evaluate(transition)
        return self.core.record_derived_quantity_state(result)


def _measurement(core: SemanticCore, proposition_id, evidence_id):
    return next(
        (
            item for item in core.quantity_measurements_for(proposition_id)
            if item.evidence_id == evidence_id
        ),
        None,
    )


def _supported(core: SemanticCore, proposition_id, evidence_id) -> bool:
    evidence = core.get_evidence(evidence_id)
    return (
        evidence is not None
        and evidence.proposition_id == proposition_id
        and evidence.stance is EvidenceStance.SUPPORTS
        and core.assessment_for(proposition_id) is PropositionAssessment.SUPPORTED
    )
