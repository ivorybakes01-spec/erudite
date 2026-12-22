"""Evidence-bound arithmetic orchestration.

This layer connects measured values to the generic calculator. It deliberately
does not decide which operation is semantically justified or infer result units.
Those decisions require domain reasoning and are kept separate.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from collections.abc import Mapping

from eru.knowledge.core.calculator import CalculationTrace, calculate_with_trace
from eru.knowledge.core.semantic_core import (
    EvidenceId,
    PropositionAssessment,
    PropositionId,
    SemanticCore,
)


@dataclass(frozen=True)
class ArithmeticInput:
    """A calculator variable bound to one evidence-backed measurement."""

    name: str
    proposition_id: PropositionId
    evidence_id: EvidenceId


@dataclass(frozen=True)
class ArithmeticEvaluation:
    """A numeric calculation and the evidence-backed inputs used to produce it."""

    trace: CalculationTrace
    inputs: tuple[ArithmeticInput, ...]

    @property
    def value(self) -> Decimal:
        return self.trace.result

    def verify(self, core: SemanticCore) -> bool:
        """Check the arithmetic trace and that every input remains supported."""
        if not self.trace.verify():
            return False
        for item in self.inputs:
            measurement = next(
                (
                    candidate
                    for candidate in core.quantity_measurements_for(item.proposition_id)
                    if candidate.evidence_id == item.evidence_id
                ),
                None,
            )
            evidence = core.get_evidence(item.evidence_id)
            if measurement is None or evidence is None:
                return False
            if evidence.proposition_id != item.proposition_id:
                return False
            if evidence.stance.value != "SUPPORTS":
                return False
            if core.assessment_for(item.proposition_id) is not PropositionAssessment.SUPPORTED:
                return False
            if dict(self.trace.variables).get(item.name) != measurement.value:
                return False
        return True


class ArithmeticReasoner:
    """Bind explicit numeric variables to SemanticCore evidence, then calculate."""

    def __init__(self, core: SemanticCore) -> None:
        self.core = core

    def evaluate(
        self,
        expression: str,
        inputs: Mapping[str, ArithmeticInput],
    ) -> ArithmeticEvaluation:
        if not inputs:
            raise ValueError("at least one evidence-backed arithmetic input is required")

        values: dict[str, Decimal] = {}
        ordered_inputs: list[ArithmeticInput] = []
        for name, item in inputs.items():
            if name != item.name:
                raise ValueError("input mapping key must match its variable name")
            if name in values:
                raise ValueError(f"duplicate arithmetic variable: {name}")
            evidence = self.core.get_evidence(item.evidence_id)
            if evidence is None or evidence.proposition_id != item.proposition_id:
                raise ValueError(f"input {name!r} does not reference matching evidence")
            if evidence.stance.value != "SUPPORTS":
                raise ValueError(f"input {name!r} requires supporting evidence")
            if self.core.assessment_for(item.proposition_id) is not PropositionAssessment.SUPPORTED:
                raise ValueError(f"input {name!r} is not unconflicted and supported")
            measurement = next(
                (
                    candidate
                    for candidate in self.core.quantity_measurements_for(item.proposition_id)
                    if candidate.evidence_id == item.evidence_id
                ),
                None,
            )
            if measurement is None:
                raise ValueError(f"input {name!r} has no matching quantity measurement")
            values[name] = measurement.value
            ordered_inputs.append(item)

        trace = calculate_with_trace(expression, values)
        result = ArithmeticEvaluation(trace, tuple(ordered_inputs))
        if not result.verify(self.core):
            raise ArithmeticError("arithmetic evidence trace failed verification")
        return result
