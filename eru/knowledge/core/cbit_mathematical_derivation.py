"""Create provisional, trace-bearing CBit conclusions from verified arithmetic."""
from __future__ import annotations

import json
from dataclasses import dataclass

from eru.knowledge.core.cbit_mathematical_reasoner import (
    CBitMathematicalReasoner, CBitMathematicalResult,
)
from eru.knowledge.core.semantic_core import (
    DerivationId, KnowledgeStatus, PropositionAssessment, PropositionId, SemanticCore,
)
from eru.knowledge.core.structured_data import StructuredData

RESULT_PREDICATE = "HAS_MATHEMATICAL_RESULT"
RESULT_DATA_KIND = "MATHEMATICAL_RESULT"
DERIVATION_RULE = "CBIT_MATHEMATICAL_REASONER_V1"


@dataclass(frozen=True)
class DerivedCBitMathematicalResult:
    calculation: CBitMathematicalResult
    result_cbit_id: PropositionId
    derivation_id: DerivationId
    payload: str

    def verify(self, core: SemanticCore) -> bool:
        try:
            if not self.calculation.verify(core):
                return False
            cbit = core.get_cbit(self.result_cbit_id)
            if cbit is None or cbit.predicate != RESULT_PREDICATE:
                return False
            if cbit.proposition.data is None or cbit.proposition.data.kind != RESULT_DATA_KIND:
                return False
            if cbit.proposition.data.value != self.payload:
                return False
            derivation = core.get_derivation(self.derivation_id)
            expected = (self.calculation.relationship_cbit_id, *self.calculation.operand_ids)
            return (
                derivation is not None
                and derivation.conclusion == self.result_cbit_id
                and derivation.premises == expected
                and core.assessment_for(self.result_cbit_id) is PropositionAssessment.INFERRED
                and core.status_for(self.result_cbit_id) is not KnowledgeStatus.CONTRADICTED
            )
        except (KeyError, TypeError, ValueError, ArithmeticError):
            return False


class CBitMathematicalDeriver:
    """Store a calculation as a derived CBit, never as direct evidence."""

    def __init__(self, core: SemanticCore) -> None:
        self.core = core

    def derive(self, relationship_cbit_id: PropositionId | str) -> DerivedCBitMathematicalResult:
        calculation = CBitMathematicalReasoner(self.core).solve(relationship_cbit_id)
        relationship = self.core.get_cbit(calculation.relationship_cbit_id)
        if relationship is None:
            raise ValueError("relationship CBit disappeared during derivation")

        trace = calculation.result.trace
        payload_object = {
            "schema": "CBIT_MATHEMATICAL_RESULT_V1",
            "relationship_cbit_id": str(calculation.relationship_cbit_id),
            "relationship": calculation.result.relationship.value,
            "operation": calculation.result.operation,
            "operand_cbit_ids": [str(item) for item in calculation.operand_ids],
            "premises": [
                {"proposition_id": str(p), "evidence_id": str(e)}
                for p, e in calculation.result.premises
            ],
            "operand_roles": list(calculation.result.operand_roles),
            "operand_values": [str(value) for value in calculation.result.operand_values],
            "operand_units": list(calculation.result.operand_units),
            "result": str(calculation.result.result),
            "result_unit": calculation.result.result_unit,
            "trace": {
                "expression": trace.expression,
                "variables": [[name, str(value)] for name, value in trace.variables],
                "steps": [
                    {"operator": step.operator,
                     "operands": [str(value) for value in step.operands],
                     "result": str(step.result)}
                    for step in trace.steps
                ],
                "result": str(trace.result),
            },
        }
        payload = json.dumps(payload_object, sort_keys=True, separators=(",", ":"))
        data = StructuredData(RESULT_DATA_KIND, payload)

        referent = next(
            (item for item in self.core.concepts() if item.label == "MATHEMATICAL_RESULT"),
            None,
        )
        if referent is None:
            referent = self.core.create_concept(label="MATHEMATICAL_RESULT")
        result_cbit = self.core.create_cbit(
            relationship.subject, RESULT_PREDICATE, referent.id,
            context=relationship.proposition.context, data=data,
        )

        premises = (calculation.relationship_cbit_id, *calculation.operand_ids)
        rule = f"{DERIVATION_RULE}:{calculation.result.relationship.value}"
        derivation = next(
            (item for item in self.core.derivations_for(result_cbit.id)
             if item.rule == rule and item.premises == premises),
            None,
        )
        if derivation is None:
            derivation = self.core.create_derivation(
                result_cbit.id, rule, premises, confidence=None,
            )

        # No evidence is fabricated and no status is promoted to established.
        # A new derived conclusion is explicitly marked PROVISIONAL for review.
        current_status = self.core.status_for(result_cbit.id)
        if current_status is KnowledgeStatus.UNKNOWN:
            self.core.set_status(
                result_cbit.id,
                KnowledgeStatus.PROVISIONAL,
                actor="system",
                reason="Calculated from supported CBits; awaiting explicit review.",
            )
        elif current_status is KnowledgeStatus.CONTRADICTED:
            raise ValueError("the mathematical result CBit is currently adjudicated contradicted")
        return DerivedCBitMathematicalResult(
            calculation, result_cbit.id, derivation.id, payload,
        )
