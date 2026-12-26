"""Discover general numeric relationships in recorded environment observations.

The discoverer proposes small, inspectable arithmetic expressions over named
numeric observations. It does not assign domain meaning to fields, assume
causation, execute actions, or promote hypotheses to truth. Raw observations
remain in ScientificLearningSystem's append-only ledger.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from itertools import combinations, permutations
import json

from eru.knowledge.core.hypotheses import HypothesisStatus, SemanticHypothesis
from eru.knowledge.core.scientific_learning import ScientificLearningSystem


@dataclass(frozen=True)
class RelationalExpression:
    """A bounded arithmetic relationship between observed numeric properties."""

    text: str
    required_properties: tuple[str, ...]
    operation: str


@dataclass(frozen=True)
class RelationalObservationTrace:
    """Human-readable evaluation of one matching observation."""
    observation_id: str
    property_values: tuple[tuple[str, str], ...]
    observed_outcome: str
    supports_candidate: bool
    explanation: str


@dataclass(frozen=True)
class RelationalRuleCandidate:
    hypothesis: SemanticHypothesis
    expression: RelationalExpression
    outcome: str
    support_count: int
    challenge_count: int
    matching_observation_count: int
    traces: tuple[RelationalObservationTrace, ...]

    @property
    def english_reasoning(self) -> str:
        stance = "supported" if self.challenge_count == 0 else "challenged"
        return (f"I found {self.expression.text}. It matched {self.matching_observation_count} observations; "
                f"{self.support_count} support the association with {self.outcome}, "
                f"while {self.challenge_count} challenge it. This is not proof of a universal rule.")


@dataclass(frozen=True)
class RelationalRuleDiscoveryReport:
    environment_id: str
    action: str
    observations_considered: int
    candidates: tuple[RelationalRuleCandidate, ...]


class RelationalRuleDiscoverer:
    """Search for reusable arithmetic relations rather than exact state patterns.

    Initial grammar:
      * A == B, A < B, A > B
      * A + B == C
      * A - B == C

    Numeric values are parsed from observations; feature names remain variables.
    Thus examples with different concrete values can support the same expression.
    The grammar is intentionally small and inspectable, and can be extended
    without adding environment-specific rules.
    """

    FORMAT = "eru.relational-rule-discovery"
    VERSION = 1

    def __init__(
        self,
        learning: ScientificLearningSystem,
        *,
        minimum_support: int = 2,
        max_numeric_properties: int = 12,
    ) -> None:
        if isinstance(minimum_support, bool) or not isinstance(minimum_support, int) or minimum_support < 2:
            raise ValueError("minimum_support must be an integer of at least two")
        if isinstance(max_numeric_properties, bool) or not isinstance(max_numeric_properties, int) or max_numeric_properties < 2:
            raise ValueError("max_numeric_properties must be an integer of at least two")
        self.learning = learning
        self.minimum_support = minimum_support
        self.max_numeric_properties = max_numeric_properties

    @staticmethod
    def _numeric_state(state_before):
        values = {}
        for key, raw in state_before:
            try:
                value = Decimal(raw)
            except (InvalidOperation, ValueError):
                continue
            if value.is_finite():
                values[key] = value
        return values

    @staticmethod
    def _expressions(property_names: tuple[str, ...]):
        for left, right in combinations(property_names, 2):
            yield RelationalExpression(f"{left} == {right}", (left, right), "EQUAL")
            yield RelationalExpression(f"{left} < {right}", (left, right), "LESS_THAN")
            yield RelationalExpression(f"{left} > {right}", (left, right), "GREATER_THAN")
        for first, second in combinations(property_names, 2):
            for result in property_names:
                if result in {first, second}:
                    continue
                yield RelationalExpression(
                    f"{first} + {second} == {result}",
                    (first, second, result), "SUM_EQUALS"
                )
                for minuend, subtrahend in permutations((first, second)):
                    yield RelationalExpression(
                        f"{minuend} - {subtrahend} == {result}",
                        (minuend, subtrahend, result), "DIFFERENCE_EQUALS"
                    )

    @staticmethod
    def _holds(expression: RelationalExpression, values) -> bool:
        names = expression.required_properties
        if any(name not in values for name in names):
            return False
        if expression.operation == "EQUAL":
            return values[names[0]] == values[names[1]]
        if expression.operation == "LESS_THAN":
            return values[names[0]] < values[names[1]]
        if expression.operation == "GREATER_THAN":
            return values[names[0]] > values[names[1]]
        if expression.operation == "SUM_EQUALS":
            return values[names[0]] + values[names[1]] == values[names[2]]
        if expression.operation == "DIFFERENCE_EQUALS":
            return values[names[0]] - values[names[1]] == values[names[2]]
        raise ValueError(f"unsupported relational operation: {expression.operation}")

    def discover(self, *, environment_id: str, action: str) -> RelationalRuleDiscoveryReport:
        if not environment_id.strip() or not action.strip():
            raise ValueError("environment and action must not be empty")
        observations = tuple(
            item for item in self.learning.observations()
            if item.environment_id == environment_id and item.action == action
        )
        numeric_states = {item.id: self._numeric_state(item.state_before) for item in observations}
        property_names = tuple(sorted({
            name for values in numeric_states.values() for name in values
        })[: self.max_numeric_properties])

        candidates = []
        for expression in self._expressions(property_names):
            matched = [
                item for item in observations
                if self._holds(expression, numeric_states[item.id])
            ]
            if not matched:
                continue
            outcome_counts = {}
            for item in matched:
                outcome_counts[item.outcome] = outcome_counts.get(item.outcome, 0) + 1

            for outcome, support_count in sorted(outcome_counts.items()):
                if support_count < self.minimum_support:
                    continue
                context = json.dumps(
                    {"action": action, "expression": expression.text, "outcome": outcome},
                    sort_keys=True, separators=(",", ":"),
                )
                statement = (
                    f"In recorded {environment_id!r} trials for action {action!r}, "
                    f"the numeric relationship {expression.text} has been associated "
                    f"with outcome {outcome!r}. This is a provisional candidate, "
                    "not an established rule."
                )
                hypothesis = next((
                    item for item in self.learning.hypotheses.all()
                    if item.target_kind == "ENVIRONMENT_MODEL"
                    and item.target_id == environment_id
                    and item.context == context
                    and item.status not in {
                        HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED
                    }
                ), None)
                if hypothesis is None:
                    hypothesis = self.learning.propose_hypothesis(
                        environment_id, statement, context=context
                    )
                if hypothesis.status in {
                    HypothesisStatus.CONFIRMED,
                    HypothesisStatus.REJECTED,
                    HypothesisStatus.SUPERSEDED,
                }:
                    continue
                for item in matched:
                    self.learning.hypotheses.attach_evidence(
                        hypothesis.id,
                        f"observation:{item.id}",
                        supports=item.outcome == outcome,
                    )
                hypothesis = self.learning.hypothesis(hypothesis.id)
                traces = []
                for item in matched:
                    values = numeric_states[item.id]
                    rendered = ", ".join(
                        f"{name} = {values[name]}" for name in expression.required_properties
                    )
                    supports = item.outcome == outcome
                    stance_text = "supports" if supports else "challenges"
                    explanation = (
                        f"Observation {item.id}: {rendered}; {expression.text} holds. "
                        f"The observed outcome was {item.outcome!r}, which {stance_text} "
                        f"the candidate association with {outcome!r}."
                    )
                    traces.append(RelationalObservationTrace(
                        item.id,
                        tuple((name, str(values[name])) for name in expression.required_properties),
                        item.outcome, supports, explanation,
                    ))
                candidates.append(RelationalRuleCandidate(
                    hypothesis, expression, outcome, support_count,
                    len(matched) - support_count, len(matched), tuple(traces),
                ))

        candidates.sort(key=lambda item: (
            len(item.expression.required_properties),
            item.expression.text, item.outcome, item.hypothesis.id,
        ))
        return RelationalRuleDiscoveryReport(
            environment_id, action, len(observations), tuple(candidates)
        )
