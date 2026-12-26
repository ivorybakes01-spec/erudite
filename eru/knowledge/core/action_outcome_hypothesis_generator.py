"""Generate provisional action/outcome hypotheses from recorded experiments.

This generator detects repeated observations under exactly matching recorded
conditions. It describes an empirical pattern; it does not infer causation,
generalize to unseen states, or execute experiments.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from eru.knowledge.core.hypotheses import (
    HypothesisRegistry,
    HypothesisStatus,
    SemanticHypothesis,
)
from eru.knowledge.core.scientific_learning import ScientificLearningSystem


@dataclass(frozen=True)
class ActionOutcomePattern:
    environment_id: str
    action: str
    state_before: tuple[tuple[str, str], ...]
    observed_outcome: str
    supporting_observation_ids: tuple[str, ...]
    challenging_observation_ids: tuple[str, ...]
    hypothesis: SemanticHypothesis


@dataclass(frozen=True)
class ExcludedActionOutcomeGroup:
    environment_id: str
    action: str
    state_before: tuple[tuple[str, str], ...]
    outcome: str
    observation_ids: tuple[str, ...]
    reason: str


@dataclass(frozen=True)
class HypothesisGenerationReport:
    patterns: tuple[ActionOutcomePattern, ...]
    excluded_groups: tuple[ExcludedActionOutcomeGroup, ...]


class ActionOutcomeHypothesisGenerator:
    """Generate candidates from repeated, exactly matched experiment records.

    Exact matching is intentionally conservative: no hidden similarity metric
    or unverified state abstraction is used. Every observation is an example,
    not necessarily an independent source or a causal demonstration.
    """

    def __init__(
        self,
        learning: ScientificLearningSystem,
        *,
        minimum_examples: int = 2,
    ) -> None:
        if (
            isinstance(minimum_examples, bool)
            or not isinstance(minimum_examples, int)
            or minimum_examples < 2
        ):
            raise ValueError("minimum_examples must be an integer of at least 2")
        self.learning = learning
        self.hypotheses: HypothesisRegistry = learning.hypotheses
        self.minimum_examples = minimum_examples

    @staticmethod
    def _context(action: str, state: tuple[tuple[str, str], ...]) -> str:
        return json.dumps(
            {"action": action, "state_before": list(state)},
            sort_keys=True,
            separators=(",", ":"),
        )

    def generate(self) -> HypothesisGenerationReport:
        groups: dict[
            tuple[str, str, tuple[tuple[str, str], ...]],
            list[object],
        ] = {}
        for observation in self.learning.observations():
            key = (
                observation.environment_id,
                observation.action,
                observation.state_before,
            )
            groups.setdefault(key, []).append(observation)

        patterns: list[ActionOutcomePattern] = []
        excluded: list[ExcludedActionOutcomeGroup] = []
        for (environment_id, action, state), observations in sorted(
            groups.items(), key=lambda item: item[0]
        ):
            by_outcome: dict[str, list[object]] = {}
            for observation in observations:
                by_outcome.setdefault(observation.outcome, []).append(observation)

            for outcome, matching in sorted(by_outcome.items()):
                support_ids = tuple(sorted(item.id for item in matching))
                if len(support_ids) < self.minimum_examples:
                    excluded.append(ExcludedActionOutcomeGroup(
                        environment_id, action, state, outcome,
                        support_ids,
                        "fewer than the required repeated observations",
                    ))
                    continue

                challenge_ids = tuple(sorted(
                    item.id for item in observations
                    if item.outcome != outcome
                ))
                context = self._context(action, state)
                interpretation = (
                    f"In environment {environment_id!r}, when the recorded "
                    f"starting state is {dict(state)!r} and action "
                    f"{action!r} is performed, the observed outcome is "
                    f"{outcome!r}."
                )
                existing = next((
                    item for item in self.hypotheses.all()
                    if item.target_kind == "ENVIRONMENT_MODEL"
                    and item.target_id == environment_id
                    and item.context == context
                    and item.interpretation == interpretation
                ), None)
                if existing is None:
                    hypothesis = self.hypotheses.propose(
                        "ENVIRONMENT_MODEL",
                        environment_id,
                        interpretation,
                        context=context,
                    )
                else:
                    hypothesis = existing

                if hypothesis.status not in {
                    HypothesisStatus.REJECTED,
                    HypothesisStatus.SUPERSEDED,
                }:
                    for observation_id in support_ids:
                        self.hypotheses.attach_evidence(
                            hypothesis.id,
                            f"observation:{observation_id}",
                            supports=True,
                        )
                    for observation_id in challenge_ids:
                        self.hypotheses.attach_evidence(
                            hypothesis.id,
                            f"observation:{observation_id}",
                            supports=False,
                        )
                    hypothesis = self.hypotheses.get(hypothesis.id)

                patterns.append(ActionOutcomePattern(
                    environment_id, action, state, outcome,
                    support_ids, challenge_ids, hypothesis,
                ))

        return HypothesisGenerationReport(
            tuple(patterns), tuple(excluded)
        )
