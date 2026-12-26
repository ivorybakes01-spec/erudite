"""Generate falsifiable candidate hypotheses directly from recorded observations.

This component searches observed state-property combinations and outcomes. It
reports both supporting and challenging trials, makes no causal claim, and
never promotes a hypothesis to established truth.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
import json

from eru.knowledge.core.hypotheses import HypothesisStatus, SemanticHypothesis
from eru.knowledge.core.scientific_learning import ScientificLearningSystem


@dataclass(frozen=True)
class ObservationHypothesisCandidate:
    hypothesis: SemanticHypothesis
    condition: tuple[tuple[str, str], ...]
    outcome: str
    support_count: int
    challenge_count: int
    matching_trial_count: int


@dataclass(frozen=True)
class ExcludedObservationPattern:
    condition: tuple[tuple[str, str], ...]
    outcome: str
    support_count: int
    reason: str


@dataclass(frozen=True)
class ObservationHypothesisGenerationReport:
    environment_id: str
    action: str
    observations_considered: int
    candidates: tuple[ObservationHypothesisCandidate, ...]
    excluded: tuple[ExcludedObservationPattern, ...]

    @property
    def generated_count(self) -> int:
        return len(self.candidates)


class ObservationHypothesisGenerator:
    """Discover observational regularities without requiring a clean outcome split.

    For each observed property-value combination, it proposes a separate
    candidate for every outcome seen at least minimum_support times.
    Other outcomes under the same condition become challenging evidence.
    Search is bounded by max_condition_count.
    """

    def __init__(
        self,
        learning: ScientificLearningSystem,
        *,
        minimum_support: int = 2,
        max_condition_count: int = 2,
    ) -> None:
        if minimum_support < 2:
            raise ValueError("minimum_support must be at least two")
        if max_condition_count < 1:
            raise ValueError("max_condition_count must be at least one")
        self.learning = learning
        self.minimum_support = minimum_support
        self.max_condition_count = max_condition_count

    @staticmethod
    def _learning_features(state_before) -> dict[str, str]:
        """Use an explicit compact feature view when an environment supplies one.

        Raw state remains in the evidence ledger. The optional projection lets
        an adapter distinguish reusable features from incidental details such
        as absolute coordinates, unique object IDs, or a full rendered map.
        Environments without a projection retain the historical behavior.
        """
        state = dict(state_before)
        raw_projection = state.get("learning_features")
        if raw_projection is None:
            return state
        try:
            projection = json.loads(raw_projection)
        except (TypeError, json.JSONDecodeError):
            return {key: value for key, value in state.items() if key != "learning_features"}
        if not isinstance(projection, dict):
            return {key: value for key, value in state.items() if key != "learning_features"}
        return {
            str(key): str(value)
            for key, value in projection.items()
            if isinstance(key, str) and isinstance(value, (str, int, float, bool))
        }

    def generate(
        self, *, environment_id: str, action: str
    ) -> ObservationHypothesisGenerationReport:
        if not environment_id.strip() or not action.strip():
            raise ValueError("environment and action must not be empty")
        observations = tuple(
            item for item in self.learning.observations()
            if item.environment_id == environment_id and item.action == action
        )
        feature_states = {
            item.id: self._learning_features(item.state_before)
            for item in observations
        }
        property_names = sorted({
            key for values in feature_states.values() for key in values
        })
        candidates: list[ObservationHypothesisCandidate] = []
        excluded: list[ExcludedObservationPattern] = []
        accepted_clean: list[tuple[tuple[str, ...], tuple[str, ...], str]] = []

        for size in range(1, min(self.max_condition_count, len(property_names)) + 1):
            for keys in combinations(property_names, size):
                signatures = {
                    tuple(feature_states[item.id][key] for key in keys)
                    for item in observations
                    if all(key in feature_states[item.id] for key in keys)
                }
                for values in sorted(signatures):
                    condition = tuple(zip(keys, values))
                    condition_values = dict(condition)
                    matched = [
                        item for item in observations
                        if all(feature_states[item.id].get(key) == value
                               for key, value in condition)
                    ]
                    outcome_counts: dict[str, int] = {}
                    for item in matched:
                        outcome_counts[item.outcome] = outcome_counts.get(item.outcome, 0) + 1

                    for outcome, support_count in sorted(outcome_counts.items()):
                        if support_count < self.minimum_support:
                            excluded.append(ExcludedObservationPattern(
                                condition, outcome, support_count,
                                f"only {support_count} supporting trials; "
                                f"minimum is {self.minimum_support}",
                            ))
                            continue

                        if any(
                            len(old_keys) < len(keys)
                            and old_outcome == outcome
                            and all(condition_values.get(key) == value
                                    for key, value in zip(old_keys, old_values))
                            for old_keys, old_values, old_outcome in accepted_clean
                        ):
                            excluded.append(ExcludedObservationPattern(
                                condition, outcome, support_count,
                                "a smaller unchallenged condition already covers these values",
                            ))
                            continue

                        context = json.dumps(
                            {"action": action, "state_before": list(condition)},
                            sort_keys=True, separators=(",", ":"),
                        )
                        statement_prefix = (
                            f"In recorded trials, action {action!r} with state "
                            f"conditions {dict(condition)!r} has produced outcome {outcome!r}"
                        )
                        hypothesis = next((
                            item for item in self.learning.hypotheses.all()
                            if item.target_kind == "ENVIRONMENT_MODEL"
                            and item.target_id == environment_id
                            and item.context == context
                            and item.interpretation.startswith(statement_prefix)
                        ), None)
                        if hypothesis is None:
                            hypothesis = self.learning.propose_hypothesis(
                                environment_id,
                                statement_prefix + ". This is an observed pattern, not an established rule.",
                                context=context,
                            )

                        if hypothesis.status in {
                            HypothesisStatus.CONFIRMED,
                            HypothesisStatus.REJECTED,
                            HypothesisStatus.SUPERSEDED,
                        }:
                            excluded.append(ExcludedObservationPattern(
                                condition, outcome, support_count,
                                f"matching hypothesis is adjudicated or terminal ({hypothesis.status.value})",
                            ))
                            continue

                        for item in matched:
                            self.learning.hypotheses.attach_evidence(
                                hypothesis.id,
                                f"observation:{item.id}",
                                supports=item.outcome == outcome,
                            )
                        hypothesis = self.learning.hypothesis(hypothesis.id)
                        challenge_count = len(matched) - support_count
                        candidates.append(ObservationHypothesisCandidate(
                            hypothesis, condition, outcome, support_count,
                            challenge_count, len(matched),
                        ))
                        if challenge_count == 0:
                            accepted_clean.append((keys, values, outcome))

        candidates.sort(key=lambda item: (
            len(item.condition), item.condition, item.outcome, item.hypothesis.id
        ))
        excluded.sort(key=lambda item: (
            len(item.condition), item.condition, item.outcome, item.reason
        ))
        return ObservationHypothesisGenerationReport(
            environment_id, action, len(observations),
            tuple(candidates), tuple(excluded),
        )
