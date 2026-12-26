"""Select experiments that distinguish provisional symbolic explanations.

The selector never invents executable actions or starting states. Those are
supplied by an environment adapter. It only evaluates explicit candidate
models, proposes tests where they disagree, and ranks those tests.
"""
from __future__ import annotations

from dataclasses import dataclass

from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.observation_hypothesis_generator import (
    ObservationHypothesisGenerator,
)
from eru.knowledge.core.scientific_learning import (
    ExperimentDiscrimination,
    ExperimentProposal,
    ScientificLearningSystem,
)
from eru.knowledge.core.symbolic_action_outcome_models import (
    ActionOutcomeModel,
    DiscriminatingExperimentFinder,
    SymbolicActionOutcomeModeler,
)


@dataclass(frozen=True)
class SelectedExperiment:
    proposal: ExperimentProposal
    discrimination: ExperimentDiscrimination


@dataclass(frozen=True)
class ExperimentSelectionReport:
    environment_id: str
    models_considered: int
    probes_considered: int
    selected: tuple[SelectedExperiment, ...]

    @property
    def selected_count(self) -> int:
        return len(self.selected)


class AutonomousExperimentSelector:
    """Turn model disagreement into ranked, falsifiable experiment proposals.

    Candidate states and actions must come from an environment adapter or
    caller. The selector does not inspect hidden state, invent actions, execute
    experiments, or assign probabilities. It prefers concrete disagreement:
    an observed result can support some tested hypotheses and challenge others.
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
        self.modeler = SymbolicActionOutcomeModeler(
            learning, max_condition_count=max_condition_count
        )
        self.observation_generator = ObservationHypothesisGenerator(
            learning, minimum_support=2,
            max_condition_count=max_condition_count,
        )
        self.finder = DiscriminatingExperimentFinder()

    def select(
        self,
        *,
        environment_id: str,
        candidate_states: tuple[dict[str, str], ...],
        actions: tuple[str, ...],
        max_experiments: int | None = None,
    ) -> ExperimentSelectionReport:
        if not environment_id.strip():
            raise ValueError("environment must not be empty")
        if not actions or any(not action.strip() for action in actions):
            raise ValueError("at least one non-empty candidate action is required")
        if max_experiments is not None and max_experiments < 1:
            raise ValueError("max_experiments must be at least one")

        # Combine model abstractions with direct observation-pattern candidates.
        # The latter retain competing outcomes under the same condition even
        # when the symbolic modeler's clean-condition/plurality filters omit
        # them. Candidate conditions are exact recorded property constraints;
        # they are not promoted to universal or causal rules.
        models = [
            model for model in self.modeler.generate()
            if model.environment_id == environment_id
        ]
        represented_patterns = {
            (model.action, model.required_state, model.outcome)
            for model in models
        }
        for action in dict.fromkeys(actions):
            report = self.observation_generator.generate(
                environment_id=environment_id, action=action
            )
            for candidate in report.candidates:
                pattern = (action, candidate.condition, candidate.outcome)
                if pattern in represented_patterns:
                    continue
                represented_patterns.add(pattern)
                models.append(ActionOutcomeModel(
                    id=f"OBSERVATION_PATTERN:{candidate.hypothesis.id}",
                    environment_id=environment_id,
                    action=action,
                    required_state=candidate.condition,
                    outcome=candidate.outcome,
                    hypothesis_id=candidate.hypothesis.id,
                    abstraction="OBSERVATION_PATTERN",
                ))
        models = tuple(models)
        probes = self.finder.find(
            models, candidate_states, actions, environment_id=environment_id
        )

        pending = {
            (
                proposal.environment_id,
                proposal.state_before,
                proposal.action,
                tuple(sorted(
                    (item.hypothesis_id, item.expected_outcome)
                    for item in proposal.predictions
                )),
            )
            for proposal in self.learning.proposals()
            if not proposal.is_evaluated
        }
        prepared = []
        for probe in probes:
            # Multiple model abstractions may refer to the same hypothesis.
            # Collapse identical predictions, but reject a probe if one
            # hypothesis would have to make two incompatible predictions.
            by_hypothesis: dict[str, set[str]] = {}
            for prediction in probe.predictions:
                hypothesis = self.learning.hypothesis(prediction.hypothesis_id)
                if hypothesis.status in {
                    HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED
                }:
                    continue
                by_hypothesis.setdefault(prediction.hypothesis_id, set()).add(
                    prediction.outcome
                )
            if any(len(outcomes) != 1 for outcomes in by_hypothesis.values()):
                continue
            predictions = {
                hypothesis_id: next(iter(outcomes))
                for hypothesis_id, outcomes in by_hypothesis.items()
            }
            if len(set(predictions.values())) < 2:
                continue
            signature = (
                environment_id,
                tuple(sorted(probe.state_before)),
                probe.action,
                tuple(sorted(predictions.items())),
            )
            if signature in pending:
                continue
            prepared.append((probe, predictions, signature))

        prepared.sort(
            key=lambda item: (
                -len(set(item[1].values())),
                -len(item[1]),
                item[0].action,
                item[0].state_before,
            )
        )
        if max_experiments is not None:
            prepared = prepared[:max_experiments]

        proposals: list[ExperimentProposal] = []
        for probe, predictions, signature in prepared:
            purpose = (
                "Distinguish competing provisional explanations. "
                "A result matching one prediction will challenge alternatives."
            )
            proposal = self.learning.propose_experiment(
                environment_id,
                dict(probe.state_before),
                probe.action,
                purpose,
                predictions,
            )
            pending.add(signature)
            proposals.append(proposal)

        rankings = {
            item.proposal_id: item
            for item in self.learning.rank_experiments(
                tuple(item.id for item in proposals)
            )
        }
        ranked = sorted(
            (
                SelectedExperiment(proposal, rankings[proposal.id])
                for proposal in proposals
            ),
            key=lambda item: (
                -item.discrimination.disagreement_score,
                -item.discrimination.hypotheses_tested,
                item.proposal.action,
                item.proposal.state_before,
                item.proposal.id,
            ),
        )
        if max_experiments is not None:
            ranked = ranked[:max_experiments]
        return ExperimentSelectionReport(
            environment_id=environment_id,
            models_considered=len(models),
            probes_considered=len(probes),
            selected=tuple(ranked),
        )
