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
    """Human-readable evaluation of one observation where the pattern holds."""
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
    evaluated_observation_count: int
    nonmatching_outcome_counts: tuple[tuple[str, int], ...]
    traces: tuple[RelationalObservationTrace, ...]

    @property
    def nonmatching_observation_count(self) -> int:
        return sum(count for _, count in self.nonmatching_outcome_counts)

    @property
    def assessment(self) -> str:
        """Describe sample separation without presenting it as a probability."""
        if self.challenge_count:
            return "MIXED_EVIDENCE"
        if self.nonmatching_observation_count == 0:
            return "NOT_TESTED_AGAINST_COUNTEREXAMPLES"
        if any(name == self.outcome for name, _ in self.nonmatching_outcome_counts):
            return "DOES_NOT_DISTINGUISH_OUTCOME"
        return "PROMISING_IN_THIS_SAMPLE"

    @property
    def plain_language_reasoning(self) -> str:
        relation = self._plain_relation()
        total = self.evaluated_observation_count
        matched = self.matching_observation_count
        other_outcomes = ", ".join(
            f"{count} ended {name}" for name, count in self.nonmatching_outcome_counts
        ) or "there were no checked examples where it was false"

        lines = [
            f"I noticed that {relation}.",
            f"I could check this in {total} examples. It was true in {matched} of them.",
        ]
        if self.support_count == matched:
            lines.append(
                f"Every example where this happened ended {self.outcome} "
                f"({self.support_count} example{'s' if self.support_count != 1 else ''})."
            )
        else:
            lines.append(
                f"When this happened, {self.support_count} examples ended {self.outcome}, "
                f"but {self.challenge_count} ended differently."
            )
        if self.nonmatching_observation_count:
            lines.append(
                f"When this did not happen, {other_outcomes}."
            )

        if self.assessment == "PROMISING_IN_THIS_SAMPLE":
            lines.append(
                "This is a promising pattern in the examples I have seen: it matches "
                "the target outcome when present and separates it from the checked "
                "examples where it is absent. I need more varied examples before relying on it."
            )
        elif self.assessment == "MIXED_EVIDENCE":
            lines.append(
                "This pattern is not reliable yet: I found an example where it happened "
                "but the outcome was different."
            )
        elif self.assessment == "DOES_NOT_DISTINGUISH_OUTCOME":
            lines.append(
                "This pattern does not clearly identify the outcome: the same outcome "
                "also occurred when the pattern was absent."
            )
        else:
            lines.append(
                "I have not yet seen an example where this pattern was absent, so I "
                "cannot tell whether it helps distinguish this outcome."
            )
        lines.append("This is a provisional observation, not a proven rule.")
        return " ".join(lines)

    @property
    def english_reasoning(self) -> str:
        """Backward-compatible name for the plain-language explanation."""
        return self.plain_language_reasoning

    def _plain_relation(self) -> str:
        names = self.expression.required_properties
        if self.expression.operation == "EQUAL":
            return f"{names[0]} and {names[1]} had the same value"
        if self.expression.operation == "LESS_THAN":
            return f"{names[0]} was smaller than {names[1]}"
        if self.expression.operation == "GREATER_THAN":
            return f"{names[0]} was larger than {names[1]}"
        if self.expression.operation == "SUM_EQUALS":
            return f"adding {names[0]} and {names[1]} gave {names[2]}"
        if self.expression.operation == "DIFFERENCE_EQUALS":
            return f"subtracting {names[1]} from {names[0]} gave {names[2]}"
        return "a numeric relationship held"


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
    def _has_values(expression: RelationalExpression, values) -> bool:
        return all(name in values for name in expression.required_properties)

    @staticmethod
    def _holds(expression: RelationalExpression, values) -> bool:
        names = expression.required_properties
        if not RelationalRuleDiscoverer._has_values(expression, values):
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
            evaluated = [
                item for item in observations
                if self._has_values(expression, numeric_states[item.id])
            ]
            matched = [
                item for item in evaluated
                if self._holds(expression, numeric_states[item.id])
            ]
            nonmatching = [item for item in evaluated if item not in matched]
            if not matched:
                continue
            outcome_counts = {}
            for item in matched:
                outcome_counts[item.outcome] = outcome_counts.get(item.outcome, 0) + 1
            nonmatching_counts = {}
            for item in nonmatching:
                nonmatching_counts[item.outcome] = nonmatching_counts.get(item.outcome, 0) + 1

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
                    hypothesis=hypothesis,
                    expression=expression,
                    outcome=outcome,
                    support_count=support_count,
                    challenge_count=len(matched) - support_count,
                    matching_observation_count=len(matched),
                    evaluated_observation_count=len(evaluated),
                    nonmatching_outcome_counts=tuple(sorted(nonmatching_counts.items())),
                    traces=tuple(traces),
                ))

        assessment_order = {
            "PROMISING_IN_THIS_SAMPLE": 0,
            "MIXED_EVIDENCE": 1,
            "DOES_NOT_DISTINGUISH_OUTCOME": 2,
            "NOT_TESTED_AGAINST_COUNTEREXAMPLES": 3,
        }
        candidates.sort(key=lambda item: (
            assessment_order[item.assessment],
            -item.support_count,
            item.challenge_count,
            item.expression.text,
            item.outcome,
        ))
        return RelationalRuleDiscoveryReport(
            environment_id, action, len(observations), tuple(candidates)
        )
