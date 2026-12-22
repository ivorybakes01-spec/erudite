"""Verified arithmetic over event-linked before/after quantity observations.

This module calculates the net difference between two observed states. It does
not claim that the referenced event caused that difference or learn an event rule.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from eru.knowledge.core.calculator import CalculationTrace, calculate_with_trace
from eru.knowledge.core.quantity_state import QuantityChangeObservation, QuantityState
from eru.knowledge.core.quantity_units import convert_value, unit_definition
from eru.knowledge.core.semantic_core import (
    EvidenceStance,
    PropositionAssessment,
    SemanticCore,
)


@dataclass(frozen=True)
class QuantityDifferenceResult:
    """A replayable net difference between two supported quantity observations."""

    observation: QuantityChangeObservation
    before_value: Decimal
    after_value: Decimal
    unit: str
    trace: CalculationTrace

    @property
    def difference(self) -> Decimal:
        """Return after minus before; negative values are valid."""
        return self.trace.result

    def verify(self, core: SemanticCore) -> bool:
        if self.observation not in core.quantity_change_observations():
            return False

        before = _find_state(
            core,
            self.observation,
            self.observation.before_proposition_id,
            self.observation.before_evidence_id,
        )
        after = _find_state(
            core,
            self.observation,
            self.observation.after_proposition_id,
            self.observation.after_evidence_id,
        )
        if before is None or after is None:
            return False
        if not _supported(core, before.proposition_id, before.evidence_id):
            return False
        if not _supported(core, after.proposition_id, after.evidence_id):
            return False
        if not _supported(
            core,
            self.observation.occurrence_proposition_id,
            self.observation.occurrence_evidence_id,
        ):
            return False

        try:
            if unit_definition(before.unit).dimension != "count":
                return False
            if unit_definition(after.unit).dimension != "count":
                return False
            after_value = convert_value(after.value, after.unit, before.unit)
        except ValueError:
            return False

        expected_trace = calculate_with_trace(
            "after - before",
            {"after": after_value, "before": before.value},
        )
        return (
            self.before_value == before.value
            and self.after_value == after_value
            and self.unit == before.unit
            and self.trace == expected_trace
            and self.trace.verify()
        )


class QuantityDifferenceReasoner:
    """Calculate a net quantity difference without assigning event causation."""

    def __init__(self, core: SemanticCore) -> None:
        self.core = core

    def evaluate(
        self, observation: QuantityChangeObservation
    ) -> QuantityDifferenceResult:
        if observation not in self.core.quantity_change_observations():
            raise ValueError("quantity change observation is not registered in this core")

        before = _find_state(
            self.core,
            observation,
            observation.before_proposition_id,
            observation.before_evidence_id,
        )
        after = _find_state(
            self.core,
            observation,
            observation.after_proposition_id,
            observation.after_evidence_id,
        )
        if before is None or after is None:
            raise ValueError("quantity change observation references missing quantity states")
        for state in (before, after):
            if not _supported(self.core, state.proposition_id, state.evidence_id):
                raise ValueError("quantity state evidence is no longer unconflicted and supported")
        if not _supported(
            self.core,
            observation.occurrence_proposition_id,
            observation.occurrence_evidence_id,
        ):
            raise ValueError("event occurrence evidence is no longer unconflicted and supported")

        if unit_definition(before.unit).dimension != "count" or unit_definition(after.unit).dimension != "count":
            raise ValueError("quantity difference requires compatible count units")
        after_value = convert_value(after.value, after.unit, before.unit)
        trace = calculate_with_trace(
            "after - before",
            {"after": after_value, "before": before.value},
        )
        result = QuantityDifferenceResult(
            observation=observation,
            before_value=before.value,
            after_value=after_value,
            unit=before.unit,
            trace=trace,
        )
        if not result.verify(self.core):
            raise ArithmeticError("quantity difference calculation failed verification")
        return result


def _find_state(
    core: SemanticCore,
    observation: QuantityChangeObservation,
    proposition_id,
    evidence_id,
) -> QuantityState | None:
    return next(
        (
            state
            for state in core.quantity_states()
            if state.owner_id == observation.owner_id
            and state.item_kind_id == observation.item_kind_id
            and state.proposition_id == proposition_id
            and state.evidence_id == evidence_id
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
