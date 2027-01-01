"""Interpret explicitly structured CBit mathematics as evidence-backed problems.

The bridge is deliberately schema-driven: it never guesses an operation from
numbers, labels, or prose. A supported relationship CBit and supported operand
CBits are required before arithmetic can run.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from eru.knowledge.core.mathematical_reasoner import (
    MathematicalProblem,
    MathematicalReasoner,
    MathematicalResult,
    MathematicalRelationship,
    QuantityOperand,
)
from eru.knowledge.core.semantic_core import (
    EvidenceStance,
    PropositionAssessment,
    PropositionId,
    SemanticCore,
)


RELATIONSHIP_PREDICATE = "MATHEMATICAL_RELATION"
OPERAND_PREDICATE = "HAS_MATH_OPERAND"
QUANTITY_DATA_KIND = "QUANTITY"


@dataclass(frozen=True)
class CBitMathematicalResult:
    """A calculation with the exact CBit propositions that supplied its meaning."""

    relationship_cbit_id: PropositionId
    operand_ids: tuple[PropositionId, ...]
    result: MathematicalResult

    def verify(self, core: SemanticCore) -> bool:
        try:
            replay = CBitMathematicalReasoner(core).solve(self.relationship_cbit_id)
        except (KeyError, ValueError, TypeError, ArithmeticError):
            return False
        return replay == self


class CBitMathematicalReasoner:
    """Resolve a small explicit CBit math graph, then delegate arithmetic."""

    def __init__(self, core: SemanticCore) -> None:
        self.core = core

    def solve(self, problem_id: PropositionId | str) -> CBitMathematicalResult:
        target = PropositionId(str(problem_id))
        problem = self.core.get_proposition(target)
        if problem is None:
            raise KeyError(f"unknown mathematical problem CBit: {target}")
        target_cbit = self.core.get_cbit(target)
        if target_cbit is None or target_cbit.predicate != RELATIONSHIP_PREDICATE:
            raise ValueError("reference must identify a MATHEMATICAL_RELATION CBit")
        subject = problem.referent_for_role("SUBJECT")
        if subject is None:
            raise ValueError("problem CBit has no subject")

        relationships = [
            item for item in self.core.cbits()
            if item.subject == subject
            and item.predicate == RELATIONSHIP_PREDICATE
            and item.proposition.context == problem.context
        ]
        if len(relationships) != 1:
            raise ValueError("a problem needs exactly one MATHEMATICAL_RELATION CBit")
        relationship_cbit = relationships[0]
        self._require_supported(relationship_cbit.id, "relationship")
        relationship_label = self._label(relationship_cbit.object)
        try:
            relationship = MathematicalRelationship(relationship_label)
        except ValueError as error:
            raise ValueError(
                f"unsupported mathematical relationship: {relationship_label}"
            ) from error

        operand_cb = [
            item for item in self.core.cbits()
            if item.subject == subject
            and item.predicate == OPERAND_PREDICATE
            and item.proposition.context == problem.context
        ]
        if not operand_cb:
            raise ValueError("the problem has no HAS_MATH_OPERAND CBits")

        role_order = {
            MathematicalRelationship.NET_CHANGE: ("BEFORE", "AFTER"),
            MathematicalRelationship.EQUAL_GROUPS: ("GROUPS", "EACH"),
            MathematicalRelationship.EQUAL_SHARING: ("TOTAL", "GROUPS"),
            MathematicalRelationship.PERCENT_OF: ("BASE", "RATE"),
            MathematicalRelationship.PERCENT_CHANGE: ("BEFORE", "AFTER"),
            MathematicalRelationship.RATE: ("QUANTITY", "TIME"),
        }.get(relationship)
        if role_order is not None:
            by_role: dict[str, Any] = {}
            for item in operand_cb:
                component = item.fourth_component
                if component is None:
                    raise ValueError("every operand CBit needs a named fourth-component role")
                role = component.role
                if role in by_role:
                    raise ValueError(f"duplicate operand role: {role}")
                by_role[role] = item
            if set(by_role) != set(role_order):
                raise ValueError(
                    f"{relationship.value} requires exactly these operand roles: "
                    + ", ".join(role_order)
                )
            operand_cb = [by_role[role] for role in role_order]
        else:
            for item in operand_cb:
                if item.fourth_component is None:
                    raise ValueError("every part operand needs a named fourth-component role")
                if item.fourth_component.role != "PART":
                    raise ValueError("TOTAL_OF_PARTS operands must use the PART role")

        operands: list[QuantityOperand] = []
        operand_ids: list[PropositionId] = []
        for item in operand_cb:
            self._require_supported(item.id, "operand")
            data = item.proposition.data
            if data is None or data.kind != QUANTITY_DATA_KIND:
                raise ValueError(
                    f"operand CBit {item.id} needs DATA=QUANTITY with value and unit"
                )
            try:
                payload = json.loads(data.value)
            except (json.JSONDecodeError, TypeError) as error:
                raise ValueError("QUANTITY data must be a JSON object") from error
            if not isinstance(payload, dict) or set(payload) != {"value", "unit"}:
                raise ValueError('QUANTITY data must contain exactly "value" and "unit"')
            if not isinstance(payload["unit"], str) or not payload["unit"].strip():
                raise ValueError("QUANTITY data needs a non-empty unit")
            if isinstance(payload["value"], bool) or not isinstance(
                payload["value"], (str, int, float)
            ):
                raise ValueError("QUANTITY value must be a decimal-compatible number")
            evidence = self._single_supporting_evidence(item.id)
            try:
                self.core.record_quantity_measurement(
                    item.id, evidence.id, Decimal(str(payload["value"])), payload["unit"]
                )
            except (ValueError, TypeError, ArithmeticError) as error:
                raise ValueError(f"invalid quantity on operand CBit {item.id}: {error}") from error
            component = item.fourth_component
            role = component.role if component is not None else "PART"
            operands.append(QuantityOperand(item.id, evidence.id, role))
            operand_ids.append(item.id)

        problem = MathematicalProblem(relationship, tuple(operands))
        result = MathematicalReasoner(self.core).solve(problem)
        return CBitMathematicalResult(target, tuple(operand_ids), result)

    def _require_supported(self, proposition_id: PropositionId, label: str) -> None:
        if self.core.assessment_for(proposition_id) is not PropositionAssessment.SUPPORTED:
            raise ValueError(f"mathematical {label} CBit must currently be supported")

    def _single_supporting_evidence(self, proposition_id: PropositionId):
        evidence = tuple(
            item for item in self.core.active_evidence_for(proposition_id)
            if item.stance is EvidenceStance.SUPPORTS
        )
        if not evidence:
            raise ValueError(f"CBit {proposition_id} has no active supporting evidence")
        # The quantity is part of proposition identity, so all active support
        # records attest to the same payload. The first is retained as provenance.
        return evidence[0]

    def _label(self, referent_id) -> str:
        resolved = self.core.resolve_referent(referent_id)
        label = getattr(resolved, "label", None)
        if not isinstance(label, str) or not label:
            raise ValueError("mathematical CBit component must reference a labelled concept")
        return label
