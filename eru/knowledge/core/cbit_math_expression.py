"""Evidence-backed CBit entry point for symbolic expressions and equations.

The input is one supported CBit with a supported mathematical DATA kind.
This module deliberately handles mathematics only after the CBit meaning and
source evidence have been supplied; it is not a language translator.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from eru.knowledge.core.mathematical_algebra import (
    Polynomial, solve_polynomial_equation_with_rational_roots,
)
from eru.knowledge.core.mathematical_expression import (
    parse_equation, parse_expression, solve_polynomial_equation,
    solve_linear_system, parse_inequality, solve_linear_inequality,
    solve_quadratic_inequality,
)
from eru.knowledge.core.semantic_core import (
    DerivationId, EvidenceStance, KnowledgeStatus, PropositionAssessment,
    PropositionId, SemanticCore,
)
from eru.knowledge.core.structured_data import StructuredData


EXPRESSION_DATA_KIND = "MATH_EXPRESSION"
EQUATION_DATA_KIND = "MATH_EQUATION"
SYSTEM_DATA_KIND = "MATH_SYSTEM"
INEQUALITY_DATA_KIND = "MATH_INEQUALITY"
QUADRATIC_INEQUALITY_DATA_KIND = "MATH_QUADRATIC_INEQUALITY"
RESULT_DATA_KIND = "MATH_RESULT"
RESULT_PREDICATE = "HAS_MATHEMATICAL_RESULT"
DERIVATION_RULE = "CBIT_MATH_EXPRESSION_V1"


@dataclass(frozen=True)
class CBitMathOutcome:
    source_cbit_id: PropositionId
    result_cbit_id: PropositionId
    derivation_id: DerivationId
    payload: str
    status: str

    def verify(self, core: SemanticCore) -> bool:
        try:
            source = core.get_cbit(self.source_cbit_id)
            result = core.get_cbit(self.result_cbit_id)
            derivation = core.get_derivation(self.derivation_id)
            if source is None or result is None or derivation is None:
                return False
            if core.assessment_for(self.source_cbit_id) is not PropositionAssessment.SUPPORTED:
                return False
            if (
                result.predicate != RESULT_PREDICATE
                or result.subject != source.subject
                or result.proposition.context != source.proposition.context
                or result.proposition.data is None
            ):
                return False
            if result.proposition.data.kind != RESULT_DATA_KIND:
                return False
            if result.proposition.data.value != self.payload:
                return False
            if derivation.conclusion != self.result_cbit_id:
                return False
            if derivation.premises != (self.source_cbit_id,):
                return False
            if core.assessment_for(self.result_cbit_id) is not PropositionAssessment.INFERRED:
                return False
            if core.status_for(self.result_cbit_id) is KnowledgeStatus.CONTRADICTED:
                return False
            computed = CBitMathExpressionDeriver(core)._compute(source)
            return computed == self.payload
        except (KeyError, TypeError, ValueError, ArithmeticError):
            return False


class CBitMathExpressionDeriver:
    """Solve a supported CBit expression/equation and store a provisional result."""

    def __init__(self, core: SemanticCore) -> None:
        self.core = core

    def solve(self, source_cbit_id: PropositionId | str) -> CBitMathOutcome:
        identifier = PropositionId(str(source_cbit_id))
        source = self.core.get_cbit(identifier)
        if source is None:
            raise KeyError(f"unknown mathematical CBit: {identifier}")
        if self.core.assessment_for(identifier) is not PropositionAssessment.SUPPORTED:
            raise ValueError("mathematical source CBit must currently be supported")
        evidence = tuple(
            item for item in self.core.active_evidence_for(identifier)
            if item.stance is EvidenceStance.SUPPORTS
        )
        if not evidence:
            raise ValueError("mathematical source CBit needs active supporting evidence")
        payload = self._compute(source)
        result_kind = next(
            (item for item in self.core.concepts() if item.label == "MATHEMATICAL_RESULT"),
            None,
        )
        if result_kind is None:
            result_kind = self.core.create_concept(label="MATHEMATICAL_RESULT")
        result = self.core.create_cbit(
            source.subject, RESULT_PREDICATE, result_kind.id,
            context=source.proposition.context,
            data=StructuredData(RESULT_DATA_KIND, payload),
        )
        if self.core.status_for(result.id) is KnowledgeStatus.CONTRADICTED:
            raise ValueError("the mathematical result CBit is adjudicated contradicted")
        rule = DERIVATION_RULE
        derivation = next((
            item for item in self.core.derivations_for(result.id)
            if item.rule == rule and item.premises == (identifier,)
        ), None)
        if derivation is None:
            derivation = self.core.create_derivation(
                result.id, rule, (identifier,), confidence=None,
            )
        if self.core.status_for(result.id) is KnowledgeStatus.UNKNOWN:
            self.core.set_status(
                result.id, KnowledgeStatus.PROVISIONAL, actor="system",
                reason="Computed from a supported mathematical CBit; awaiting review.",
            )
        return CBitMathOutcome(identifier, result.id, derivation.id, payload, "SOLVED")

    def _compute(self, source: Any) -> str:
        data = source.proposition.data
        if data is None or data.kind not in {EXPRESSION_DATA_KIND, EQUATION_DATA_KIND, SYSTEM_DATA_KIND, INEQUALITY_DATA_KIND, QUADRATIC_INEQUALITY_DATA_KIND}:
            raise ValueError("source CBit DATA must be a supported mathematical kind")
        try:
            value = json.loads(data.value)
        except (json.JSONDecodeError, TypeError) as error:
            raise ValueError("mathematical CBit DATA must be valid JSON") from error
        if not isinstance(value, dict):
            raise ValueError("mathematical CBit DATA must be a JSON object")

        if data.kind == EXPRESSION_DATA_KIND:
            if set(value) != {"expression", "variables"}:
                raise ValueError('MATH_EXPRESSION requires exactly "expression" and "variables"')
            if not isinstance(value["expression"], str) or not isinstance(value["variables"], dict):
                raise ValueError("expression must be text and variables must be an object")
            variables: dict[str, Decimal] = {}
            for name, amount in value["variables"].items():
                if not isinstance(name, str) or not name.isidentifier():
                    raise ValueError("variable names must be valid identifiers")
                if isinstance(amount, bool) or not isinstance(amount, (str, int, float)):
                    raise ValueError("variable values must be decimal-compatible numbers")
                variables[name] = Decimal(str(amount))
            expression = parse_expression(value["expression"])
            result = expression.evaluate(variables)
            output = {
                "schema": "CBIT_MATH_RESULT_V1", "kind": "EXPRESSION",
                "expression": expression.to_notation(),
                "variables": {key: str(item) for key, item in sorted(variables.items())},
                "result": str(result), "verified": True,
            }
        elif data.kind == EQUATION_DATA_KIND:
            if set(value) != {"equation", "variable"}:
                raise ValueError('MATH_EQUATION requires exactly "equation" and "variable"')
            if not isinstance(value["equation"], str) or not isinstance(value["variable"], str):
                raise ValueError("equation and variable must be text")
            variable = value["variable"]
            if not variable.isidentifier():
                raise ValueError("equation variable must be a valid identifier")
            equation = parse_equation(value["equation"])
            left = Polynomial.from_expression(equation.left, variable)
            right = Polynomial.from_expression(equation.right, variable)
            difference = left - right
            if difference.is_zero:
                raise ValueError("equation is an identity with infinitely many solutions")
            if difference.degree <= 2:
                solution = solve_polynomial_equation(equation, variable)
            else:
                solution = solve_polynomial_equation_with_rational_roots(equation, variable)
            output = {
                "schema": "CBIT_MATH_RESULT_V1", "kind": "EQUATION",
                "equation": equation.to_notation(), "variable": variable,
                "degree": difference.degree, "method": solution.method,
                "solutions": [_canonical_decimal(item) for item in solution.values],
                "verified": solution.verify(),
            }
            if not solution.verify():
                raise ArithmeticError("equation solution failed verification")
        elif data.kind == SYSTEM_DATA_KIND:
            if set(value) != {"equations", "variables"}:
                raise ValueError('MATH_SYSTEM requires exactly "equations" and "variables"')
            equations_source = value["equations"]
            variables = value["variables"]
            if (
                not isinstance(equations_source, list)
                or not isinstance(variables, list)
                or not all(isinstance(item, str) for item in equations_source)
                or not all(isinstance(item, str) for item in variables)
            ):
                raise ValueError("system equations and variables must be arrays of strings")
            equations = tuple(parse_equation(item) for item in equations_source)
            solution = solve_linear_system(equations, tuple(variables))
            output = {
                "schema": "CBIT_MATH_RESULT_V1", "kind": "LINEAR_SYSTEM",
                "equations": [item.to_notation() for item in equations],
                "variables": list(solution.variables),
                "solutions": {
                    name: _canonical_decimal(amount)
                    for name, amount in solution.as_mapping().items()
                },
                "method": solution.method,
                "verified": solution.verify(),
            }
            if not solution.verify():
                raise ArithmeticError("linear-system solution failed verification")
        elif data.kind == INEQUALITY_DATA_KIND:
            if set(value) != {"inequality", "variable"}:
                raise ValueError('MATH_INEQUALITY requires exactly "inequality" and "variable"')
            if not isinstance(value["inequality"], str) or not isinstance(value["variable"], str):
                raise ValueError("inequality and variable must be text")
            variable = value["variable"]
            left, relation, right = parse_inequality(value["inequality"])
            solution = solve_linear_inequality(left, relation, right, variable)
            boundary = _canonical_decimal(solution.boundary)
            output = {
                "schema": "CBIT_MATH_RESULT_V1", "kind": "LINEAR_INEQUALITY",
                "inequality": value["inequality"], "variable": variable,
                "relation": solution.relation, "boundary": boundary,
                "solution_notation": f"{variable} {solution.relation} {boundary}",
                "method": solution.method, "verified": True,
            }
        else:
            if set(value) != {"inequality", "variable"}:
                raise ValueError('MATH_QUADRATIC_INEQUALITY requires exactly "inequality" and "variable"')
            if not isinstance(value["inequality"], str) or not isinstance(value["variable"], str):
                raise ValueError("inequality and variable must be text")
            variable = value["variable"]
            left, relation, right = parse_inequality(value["inequality"])
            solution = solve_quadratic_inequality(left, relation, right, variable)
            output = {
                "schema": "CBIT_MATH_RESULT_V1", "kind": "QUADRATIC_INEQUALITY",
                "inequality": value["inequality"], "variable": variable,
                "relation": relation,
                "coefficients": [_canonical_decimal(item) for item in solution.coefficients],
                "roots": [_canonical_decimal(item) for item in solution.roots],
                "solution_notation": solution.solution_notation,
                "method": solution.method, "verified": True,
            }
        return json.dumps(output, sort_keys=True, separators=(",", ":"))


def _canonical_decimal(value: Decimal) -> str:
    """Serialize finite values, snapping numerical noise near exact integers."""
    if not value.is_finite():
        raise ValueError("mathematical results must be finite")
    nearest_integer = value.to_integral_value()
    if abs(value - nearest_integer) <= Decimal("1e-40"):
        value = nearest_integer
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in {"-0", ""} else text
