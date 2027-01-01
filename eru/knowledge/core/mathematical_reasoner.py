"""Semantic operation selection and evidence-checked quantity arithmetic.

This layer chooses an operation only from an explicit, typed relationship in a
mathematical problem. It never guesses an operation from the presence of
numbers. Existing acquisition transitions remain handled by the specialised
AcquisitionQuantityReasoner.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Iterable

from eru.knowledge.core.calculator import CalculationTrace, calculate_with_trace
from eru.knowledge.core.quantity_units import convert_value, unit_definition
from eru.knowledge.core.semantic_core import (
    EvidenceStance,
    PropositionAssessment,
    PropositionId,
    EvidenceId,
    SemanticCore,
)


class MathematicalRelationship(str, Enum):
    TOTAL_OF_PARTS = "TOTAL_OF_PARTS"
    NET_CHANGE = "NET_CHANGE"
    EQUAL_GROUPS = "EQUAL_GROUPS"
    EQUAL_SHARING = "EQUAL_SHARING"


class MathematicalDisposition(str, Enum):
    SOLVED = "SOLVED"
    INSUFFICIENT_OPERANDS = "INSUFFICIENT_OPERANDS"
    AMBIGUOUS_RELATIONSHIP = "AMBIGUOUS_RELATIONSHIP"


@dataclass(frozen=True)
class QuantityOperand:
    proposition_id: PropositionId
    evidence_id: EvidenceId
    role: str

    def __post_init__(self) -> None:
        if not isinstance(self.role, str) or not self.role.strip():
            raise ValueError("operand role must be a non-empty string")


@dataclass(frozen=True)
class MathematicalProblem:
    relationship: MathematicalRelationship | None
    operands: tuple[QuantityOperand, ...]
    description: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.operands, tuple):
            object.__setattr__(self, "operands", tuple(self.operands))
        if any(not isinstance(item, QuantityOperand) for item in self.operands):
            raise TypeError("operands must be QuantityOperand records")
        if len({(item.proposition_id, item.evidence_id) for item in self.operands}) != len(self.operands):
            raise ValueError("mathematical problem must not repeat an operand")


@dataclass(frozen=True)
class MathematicalResult:
    relationship: MathematicalRelationship
    operation: str
    operand_roles: tuple[str, ...]
    operand_values: tuple[Decimal, ...]
    operand_units: tuple[str, ...]
    result: Decimal
    result_unit: str
    trace: CalculationTrace
    premises: tuple[tuple[PropositionId, EvidenceId], ...]

    def verify(self, core: SemanticCore) -> bool:
        try:
            replay = MathematicalReasoner(core).solve(
                MathematicalProblem(self.relationship, tuple(
                    QuantityOperand(p, e, role)
                    for (p, e), role in zip(self.premises, self.operand_roles, strict=True)
                ))
            )
        except (KeyError, ValueError, ArithmeticError, TypeError):
            return False
        return replay == self


@dataclass(frozen=True)
class MathematicalReview:
    disposition: MathematicalDisposition
    result: MathematicalResult | None
    explanation: str


class MathematicalReasoner:
    """Select and execute arithmetic from explicit semantic relationships."""

    def __init__(self, core: SemanticCore) -> None:
        self.core = core

    def review(self, problem: MathematicalProblem) -> MathematicalReview:
        if problem.relationship is None:
            return MathematicalReview(
                MathematicalDisposition.AMBIGUOUS_RELATIONSHIP, None,
                "The quantities are known, but their mathematical relationship is not specified.",
            )
        try:
            result = self.solve(problem)
        except ValueError as error:
            return MathematicalReview(
                MathematicalDisposition.INSUFFICIENT_OPERANDS, None, str(error)
            )
        return MathematicalReview(
            MathematicalDisposition.SOLVED, result,
            f"Selected {result.operation} because the problem explicitly specifies "
            f"{problem.relationship.value}; the calculation trace is replayable.",
        )

    def solve(self, problem: MathematicalProblem) -> MathematicalResult:
        if not isinstance(problem, MathematicalProblem):
            raise TypeError("problem must be a MathematicalProblem")
        relationship = problem.relationship
        if relationship is None:
            raise ValueError("mathematical relationship is ambiguous")
        required = {
            MathematicalRelationship.TOTAL_OF_PARTS: (2, None),
            MathematicalRelationship.NET_CHANGE: (2, 2),
            MathematicalRelationship.EQUAL_GROUPS: (2, 2),
            MathematicalRelationship.EQUAL_SHARING: (2, 2),
        }[relationship]
        minimum, maximum = required
        if len(problem.operands) < minimum or (maximum is not None and len(problem.operands) != maximum):
            raise ValueError("the specified relationship has an invalid number of operands")

        measurements = []
        for operand in problem.operands:
            evidence = self.core.get_evidence(operand.evidence_id)
            if evidence is None or evidence.proposition_id != operand.proposition_id:
                raise ValueError("operand evidence does not match its proposition")
            if evidence.stance is not EvidenceStance.SUPPORTS:
                raise ValueError("each quantity operand requires supporting evidence")
            if self.core.assessment_for(operand.proposition_id) is not PropositionAssessment.SUPPORTED:
                raise ValueError("each quantity proposition must currently be supported")
            measurement = next((
                item for item in self.core.quantity_measurements_for(operand.proposition_id)
                if item.evidence_id == operand.evidence_id
            ), None)
            if measurement is None:
                raise ValueError("an operand has no active typed quantity measurement")
            measurements.append(measurement)

        values = tuple(item.value for item in measurements)
        units = tuple(item.unit for item in measurements)
        if relationship in (MathematicalRelationship.TOTAL_OF_PARTS, MathematicalRelationship.NET_CHANGE):
            base = measurements[0]
            dimension = unit_definition(base.unit).dimension
            if any(unit_definition(item.unit).dimension != dimension for item in measurements):
                raise ValueError("addition and subtraction require quantities of the same dimension")
            normalized = tuple(convert_value(item.value, item.unit, base.unit) for item in measurements)
            if relationship is MathematicalRelationship.TOTAL_OF_PARTS:
                expression = " + ".join(f"v{i}" for i in range(len(normalized)))
                variables = {f"v{i}": value for i, value in enumerate(normalized)}
            else:
                expression = "after - before"
                variables = {"after": normalized[1], "before": normalized[0]}
            result_unit = base.unit
        else:
            if relationship is MathematicalRelationship.EQUAL_GROUPS:
                expression, variables = "groups * each", {
                    "groups": values[0], "each": values[1]
                }
            else:
                if values[1] == 0:
                    raise ValueError("equal sharing cannot divide by zero")
                expression, variables = "total / groups", {
                    "total": values[0], "groups": values[1]
                }
            result_unit = f"({units[0]}*{units[1]})" if relationship is MathematicalRelationship.EQUAL_GROUPS else f"({units[0]}/{units[1]})"

        trace = calculate_with_trace(expression, variables)
        operation = {
            MathematicalRelationship.TOTAL_OF_PARTS: "ADDITION",
            MathematicalRelationship.NET_CHANGE: "SUBTRACTION",
            MathematicalRelationship.EQUAL_GROUPS: "MULTIPLICATION",
            MathematicalRelationship.EQUAL_SHARING: "DIVISION",
        }[relationship]
        result = MathematicalResult(
            relationship, operation, tuple(item.role for item in problem.operands),
            values, units, trace.result, result_unit, trace,
            tuple((item.proposition_id, item.evidence_id) for item in problem.operands),
        )
        if not result.verify(self.core):
            raise ArithmeticError("mathematical result failed independent replay")
        return result
