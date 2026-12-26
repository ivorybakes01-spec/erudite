"""Inspectable symbolic action/outcome models and disagreement-based probes.

Models are deliberately simple conjunctions over recorded state attributes.
They are candidate explanations, not causal laws or established facts.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from uuid import uuid4

from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.scientific_learning import ScientificLearningSystem


UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class ActionOutcomeModel:
    id: str
    environment_id: str
    action: str
    required_state: tuple[tuple[str, str], ...]
    outcome: str
    hypothesis_id: str
    abstraction: str

    def __post_init__(self) -> None:
        if not all((self.id.strip(), self.environment_id.strip(), self.action.strip(),
                    self.outcome.strip(), self.hypothesis_id.strip(), self.abstraction.strip())):
            raise ValueError("model identity, scope, outcome, hypothesis, and abstraction are required")
        keys = [key for key, _ in self.required_state]
        if len(keys) != len(set(keys)) or any(not k.strip() or not v.strip() for k, v in self.required_state):
            raise ValueError("model state conditions must have unique non-empty keys and values")
        object.__setattr__(self, "required_state", tuple(sorted(self.required_state)))


@dataclass(frozen=True)
class ModelPrediction:
    model_id: str
    hypothesis_id: str
    outcome: str
    explanation: str


@dataclass(frozen=True)
class DiscriminatingProbe:
    environment_id: str
    state_before: tuple[tuple[str, str], ...]
    action: str
    predictions: tuple[ModelPrediction, ...]

    @property
    def distinct_outcomes(self) -> tuple[str, ...]:
        return tuple(sorted({item.outcome for item in self.predictions}))


class SymbolicActionOutcomeModeler:
    """Build exact, compact conditional, and action-only candidate models.

    Compact conditions are searched from one property up to the configured
    maximum condition count. The action-only model uses a strict unique
    plurality over all recorded outcomes. All outputs remain provisional
    candidate explanations, not deterministic truth.
    """

    def __init__(
        self,
        learning: ScientificLearningSystem,
        *,
        max_condition_count: int = 2,
    ) -> None:
        if max_condition_count < 1:
            raise ValueError("max_condition_count must be at least one")
        self.learning = learning
        self.max_condition_count = max_condition_count

    def generate(self) -> tuple[ActionOutcomeModel, ...]:
        observations = self.learning.observations()
        groups: dict[tuple[str, str, tuple[tuple[str, str], ...], str], list[object]] = {}
        action_groups: dict[tuple[str, str], list[object]] = {}
        for item in observations:
            groups.setdefault((item.environment_id, item.action, item.state_before, item.outcome), []).append(item)
            action_groups.setdefault((item.environment_id, item.action), []).append(item)

        models: list[ActionOutcomeModel] = []
        exact_state_groups: dict[
            tuple[str, str, tuple[tuple[str, str], ...]], list[object]
        ] = {}
        for item in observations:
            exact_state_groups.setdefault(
                (item.environment_id, item.action, item.state_before), []
            ).append(item)

        for (environment, action, state), state_items in sorted(exact_state_groups.items()):
            outcomes = {item.outcome for item in state_items}
            context = self._context(action, state)
            for observed_outcome in sorted(outcomes):
                statement_prefix = (
                    f"Under action {action!r} and exact starting state "
                    f"{dict(state)!r}, the observed outcome is {observed_outcome!r}"
                )
                hypothesis = next((
                    h for h in self.learning.hypotheses.all()
                    if h.target_kind == "ENVIRONMENT_MODEL"
                    and h.target_id == environment
                    and h.context == context
                    and h.interpretation.startswith(statement_prefix)
                ), None)
                matching = [item for item in state_items if item.outcome == observed_outcome]
                if hypothesis is not None:
                    if hypothesis.status in {
                        HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED
                    }:
                        continue
                    for item in state_items:
                        self.learning.hypotheses.attach_evidence(
                            hypothesis.id,
                            f"observation:{item.id}",
                            supports=item.outcome == observed_outcome,
                        )
                    hypothesis = self.learning.hypothesis(hypothesis.id)
                elif len(matching) >= 2:
                    statement = statement_prefix + "."
                    hypothesis = self.learning.propose_hypothesis(
                        environment, statement, context=context
                    )
                    for item in state_items:
                        self.learning.hypotheses.attach_evidence(
                            hypothesis.id,
                            f"observation:{item.id}",
                            supports=item.outcome == observed_outcome,
                        )
                    hypothesis = self.learning.hypothesis(hypothesis.id)
                else:
                    continue

                if (
                    len(matching) >= 2
                    and hypothesis.status not in {
                        HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED
                    }
                ):
                    models.append(ActionOutcomeModel(
                        str(uuid4()), environment, action, state,
                        observed_outcome, hypothesis.id, "EXACT_STATE",
                    ))

        # Discover compact conjunctions that explain repeated outcomes.
        # Smaller conditions are considered first; a larger condition is
        # suppressed when an already accepted smaller condition explains the
        # same outcome for the same observed values.
        # Discover compact conjunctions that explain repeated outcomes.
        # Smaller conditions are considered first; a larger condition is
        # suppressed when an accepted smaller condition explains the same
        # outcome for the same observed values.
        for (environment, action), items in sorted(action_groups.items()):
            property_names = sorted({
                key for item in items for key, _ in item.state_before
            })
            accepted: list[tuple[tuple[str, ...], tuple[str, ...], str]] = []
            for size in range(1, min(self.max_condition_count, len(property_names)) + 1):
                for keys in combinations(property_names, size):
                    signatures = {
                        tuple(dict(item.state_before)[key] for key in keys)
                        for item in items
                        if all(key in dict(item.state_before) for key in keys)
                    }
                    for values in sorted(signatures):
                        matched = [
                            item for item in items
                            if all(dict(item.state_before).get(key) == value
                                   for key, value in zip(keys, values))
                            and all(key in dict(item.state_before) for key in keys)
                        ]
                        if len(matched) < 2:
                            continue
                        outcomes = {item.outcome for item in matched}
                        condition = tuple(zip(keys, values))
                        candidate_values = dict(condition)
                        context = self._context(action, condition)

                        # Synchronize every existing outcome hypothesis with
                        # all observations matching this condition, including
                        # contradictory observations added after discovery.
                        for observed_outcome in sorted(outcomes):
                            statement_prefix = (
                                f"When action {action!r} is performed with state "
                                f"conditions {dict(condition)!r}, the observed outcome "
                                f"is {observed_outcome!r}"
                            )
                            existing = next((
                                h for h in self.learning.hypotheses.all()
                                if h.target_kind == "ENVIRONMENT_MODEL"
                                and h.target_id == environment
                                and h.context == context
                                and h.interpretation.startswith(statement_prefix)
                            ), None)
                            if existing is not None and existing.status not in {
                                HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED
                            }:
                                for item in matched:
                                    self.learning.hypotheses.attach_evidence(
                                        existing.id,
                                        f"observation:{item.id}",
                                        supports=item.outcome == observed_outcome,
                                    )

                        if len(outcomes) != 1:
                            continue
                        outcome = next(iter(outcomes))
                        if any(
                            len(old_keys) < len(keys)
                            and old_outcome == outcome
                            and all(candidate_values.get(key) == value
                                    for key, value in zip(old_keys, old_values))
                            for old_keys, old_values, old_outcome in accepted
                        ):
                            continue
                        # Avoid a duplicate of an exact-state model.
                        if all(len(dict(item.state_before)) == size for item in matched):
                            continue

                        accepted.append((keys, values, outcome))
                        statement_prefix = (
                            f"When action {action!r} is performed with state "
                            f"conditions {dict(condition)!r}, the observed outcome "
                            f"is {outcome!r}"
                        )
                        hypothesis = next((
                            h for h in self.learning.hypotheses.all()
                            if h.target_kind == "ENVIRONMENT_MODEL"
                            and h.target_id == environment
                            and h.context == context
                            and h.interpretation.startswith(statement_prefix)
                        ), None)
                        if hypothesis is None:
                            hypothesis = self.learning.propose_hypothesis(
                                environment,
                                statement_prefix + f" across {len(matched)} matching trials.",
                                context=context,
                            )
                            for item in matched:
                                self.learning.hypotheses.attach_evidence(
                                    hypothesis.id,
                                    f"observation:{item.id}",
                                    supports=item.outcome == outcome,
                                )
                            hypothesis = self.learning.hypothesis(hypothesis.id)

                        if hypothesis.status not in {
                            HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED
                        }:
                            models.append(ActionOutcomeModel(
                                str(uuid4()), environment, action, condition,
                                outcome, hypothesis.id, "MINIMAL_CONDITION",
                            ))

        for (environment, action), items in sorted(action_groups.items()):
            counts: dict[str, int] = {}
            for item in items:
                counts[item.outcome] = counts.get(item.outcome, 0) + 1
            ordered = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
            states = {item.state_before for item in items}
            context = self._context(action, ())

            # Keep every previously proposed action-only outcome hypothesis
            # synchronized with all new observations, even when the current
            # sample is tied and therefore yields no plurality model.
            for observed_outcome in sorted(counts):
                statement_prefix = (
                    f"Across recorded starting states in environment {environment!r}, "
                    f"action {action!r} most often has observed outcome {observed_outcome!r}"
                )
                existing = next((
                    h for h in self.learning.hypotheses.all()
                    if h.target_kind == "ENVIRONMENT_MODEL"
                    and h.target_id == environment
                    and h.context == context
                    and h.interpretation.startswith(statement_prefix)
                ), None)
                if existing is not None and existing.status not in {
                    HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED
                }:
                    for item in items:
                        self.learning.hypotheses.attach_evidence(
                            existing.id,
                            f"observation:{item.id}",
                            supports=item.outcome == observed_outcome,
                        )

            if len(ordered) < 2 or ordered[0][1] == ordered[1][1] or len(states) < 2:
                continue

            outcome, count = ordered[0]
            statement_prefix = (
                f"Across recorded starting states in environment {environment!r}, "
                f"action {action!r} most often has observed outcome {outcome!r}"
            )
            hypothesis = next((
                h for h in self.learning.hypotheses.all()
                if h.target_kind == "ENVIRONMENT_MODEL"
                and h.target_id == environment
                and h.context == context
                and h.interpretation.startswith(statement_prefix)
            ), None)
            if hypothesis is None:
                statement = statement_prefix + (
                    f" ({count} of {len(items)} trials)."
                )
                hypothesis = self.learning.propose_hypothesis(
                    environment, statement, context=context
                )
                for item in items:
                    self.learning.hypotheses.attach_evidence(
                        hypothesis.id,
                        f"observation:{item.id}",
                        supports=item.outcome == outcome,
                    )
                hypothesis = self.learning.hypothesis(hypothesis.id)
            if hypothesis.status not in {
                HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED
            }:
                models.append(ActionOutcomeModel(
                    str(uuid4()), environment, action, (), outcome,
                    hypothesis.id, "ACTION_ONLY_PLURALITY",
                ))
        return tuple(models)

    @staticmethod
    def _context(action: str, state: tuple[tuple[str, str], ...]) -> str:
        import json
        return json.dumps({"action": action, "state_before": list(state)},
                          sort_keys=True, separators=(",", ":"))


class SymbolicPredictionEngine:
    """Apply explicit symbolic conditions; unmatched models return UNKNOWN."""

    @staticmethod
    def predict(
        model: ActionOutcomeModel,
        environment_id: str,
        state_before: dict[str, str],
        action: str,
    ) -> ModelPrediction:
        if model.environment_id != environment_id:
            raise ValueError("model belongs to a different environment")
        if model.action != action:
            return ModelPrediction(model.id, model.hypothesis_id, UNKNOWN, "action condition does not match")
        state = dict(state_before)
        if any(state.get(key) != value for key, value in model.required_state):
            return ModelPrediction(model.id, model.hypothesis_id, UNKNOWN, "required state conditions do not match")
        return ModelPrediction(
            model.id, model.hypothesis_id, model.outcome,
            f"matched {model.abstraction} conditions: action={action!r}, state_conditions={dict(model.required_state)!r}",
        )


class DiscriminatingExperimentFinder:
    """Find candidate probes where at least two models make concrete, different predictions."""

    def __init__(self, engine: SymbolicPredictionEngine | None = None) -> None:
        self.engine = engine or SymbolicPredictionEngine()

    def find(
        self,
        models: tuple[ActionOutcomeModel, ...],
        candidate_states: tuple[dict[str, str], ...],
        actions: tuple[str, ...],
        *,
        environment_id: str,
    ) -> tuple[DiscriminatingProbe, ...]:
        probes = []
        for state in candidate_states:
            for action in actions:
                predictions = tuple(
                    self.engine.predict(model, environment_id, state, action)
                    for model in models if model.environment_id == environment_id
                    and model.action == action
                )
                concrete = tuple(item for item in predictions if item.outcome != UNKNOWN)
                if len({item.outcome for item in concrete}) >= 2:
                    probes.append(DiscriminatingProbe(
                        environment_id, tuple(sorted(state.items())), action, concrete
                    ))
        return tuple(sorted(
            probes,
            key=lambda item: (
                -len(item.distinct_outcomes), item.action, item.state_before
            ),
        ))
