"""Experience-driven scientific learning without neural networks.

This module manages falsifiable hypotheses, explicit predictions, experiment
selection by disagreement, and append-only observation/evaluation records.
It does not invent hypotheses from raw data or execute environment actions:
an environment adapter or reasoning component supplies candidate hypotheses,
predictions, and observed results. No evidence count promotes a hypothesis to
truth.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from uuid import uuid4

from eru.knowledge.core.hypotheses import (
    HypothesisRegistry,
    HypothesisStatus,
    SemanticHypothesis,
)


class PredictionStance(str, Enum):
    SUPPORTS = "SUPPORTS"
    CHALLENGES = "CHALLENGES"


@dataclass(frozen=True)
class HypothesisPrediction:
    hypothesis_id: str
    expected_outcome: str

    def __post_init__(self) -> None:
        if not self.hypothesis_id.strip() or not self.expected_outcome.strip():
            raise ValueError("prediction hypothesis and expected outcome must not be empty")


@dataclass(frozen=True)
class ScientificObservation:
    id: str
    environment_id: str
    state_before: tuple[tuple[str, str], ...]
    action: str
    outcome: str
    source: str

    def __post_init__(self) -> None:
        if not all((self.id.strip(), self.environment_id.strip(), self.action.strip(),
                    self.outcome.strip(), self.source.strip())):
            raise ValueError("observation identity, environment, action, outcome, and source are required")
        keys = [key for key, _ in self.state_before]
        if len(keys) != len(set(keys)):
            raise ValueError("observation state keys must be unique")
        if any(not key.strip() or not value.strip() for key, value in self.state_before):
            raise ValueError("observation state keys and values must not be empty")
        object.__setattr__(self, "state_before", tuple(sorted(self.state_before)))


@dataclass(frozen=True)
class ExperimentProposal:
    id: str
    environment_id: str
    state_before: tuple[tuple[str, str], ...]
    action: str
    purpose: str
    predictions: tuple[HypothesisPrediction, ...]
    observation_id: str | None = None
    observed_outcome: str | None = None

    def __post_init__(self) -> None:
        if not all((self.id.strip(), self.environment_id.strip(), self.action.strip(),
                    self.purpose.strip())):
            raise ValueError("experiment identity, environment, action, and purpose are required")
        ids = [item.hypothesis_id for item in self.predictions]
        if len(ids) != len(set(ids)):
            raise ValueError("an experiment may contain only one prediction per hypothesis")
        if not self.predictions:
            raise ValueError("an experiment requires at least one explicit prediction")
        if (self.observation_id is None) != (self.observed_outcome is None):
            raise ValueError("evaluated experiments require both observation ID and observed outcome")
        if self.observed_outcome is not None and not self.observed_outcome.strip():
            raise ValueError("observed outcome must not be empty")
        keys = [key for key, _ in self.state_before]
        if len(keys) != len(set(keys)):
            raise ValueError("experiment state keys must be unique")
        object.__setattr__(self, "state_before", tuple(sorted(self.state_before)))

    @property
    def is_evaluated(self) -> bool:
        return self.observation_id is not None


@dataclass(frozen=True)
class PredictionEvaluation:
    hypothesis_id: str
    expected_outcome: str
    observed_outcome: str
    stance: PredictionStance
    evidence_id: str


@dataclass(frozen=True)
class ExperimentEvaluation:
    proposal: ExperimentProposal
    observation: ScientificObservation
    predictions: tuple[PredictionEvaluation, ...]


@dataclass(frozen=True)
class ExperimentDiscrimination:
    proposal_id: str
    distinct_predicted_outcomes: int
    hypotheses_tested: int

    @property
    def disagreement_score(self) -> int:
        return max(0, self.distinct_predicted_outcomes - 1)


class ScientificLearningSystem:
    """Append-only scientific experiment manager over a hypothesis registry.

    Candidate generation is deliberately separate: this class does not guess
    what an environment means. It evaluates supplied, falsifiable predictions
    against observations and ranks experiments that make competing hypotheses
    disagree. Status remains provisional (SUPPORTED/CHALLENGED).
    """

    FORMAT = "eru.scientific-learning"
    VERSION = 1

    def __init__(self, hypotheses: HypothesisRegistry | None = None) -> None:
        self.hypotheses = hypotheses or HypothesisRegistry()
        self._proposals: dict[str, ExperimentProposal] = {}
        self._observations: dict[str, ScientificObservation] = {}
        self._evaluations: dict[str, ExperimentEvaluation] = {}

    def propose_hypothesis(
        self, environment_id: str, statement: str, *, context: str | None = None
    ) -> SemanticHypothesis:
        if not environment_id.strip() or not statement.strip():
            raise ValueError("environment and hypothesis statement must not be empty")
        return self.hypotheses.propose(
            "ENVIRONMENT_MODEL",
            environment_id,
            statement,
            context=context,
        )

    def propose_experiment(
        self,
        environment_id: str,
        state_before: dict[str, str],
        action: str,
        purpose: str,
        predictions: dict[str, str],
    ) -> ExperimentProposal:
        if not predictions:
            raise ValueError("experiment requires predictions from at least one hypothesis")
        prediction_items = tuple(
            HypothesisPrediction(hypothesis_id, expected)
            for hypothesis_id, expected in sorted(predictions.items())
        )
        for prediction in prediction_items:
            hypothesis = self.hypotheses.get(prediction.hypothesis_id)
            if hypothesis.target_kind != "ENVIRONMENT_MODEL" or hypothesis.target_id != environment_id:
                raise ValueError("all predictions must reference hypotheses for this environment")
            if hypothesis.status in {HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED}:
                raise ValueError("terminal hypotheses cannot predict new experiments")
        proposal = ExperimentProposal(
            str(uuid4()), environment_id, tuple(state_before.items()),
            action, purpose, prediction_items,
        )
        self._proposals[proposal.id] = proposal
        return proposal

    def rank_experiments(
        self, proposal_ids: tuple[str, ...] | None = None
    ) -> tuple[ExperimentDiscrimination, ...]:
        """Rank experiments by how clearly competing hypotheses disagree.

        This is an ordinal experiment-design heuristic, not a probability or
        confidence estimate. It prefers more distinct predicted outcomes, then
        more hypotheses tested, with stable action/purpose tie-breaking.
        """
        selected = (
            tuple(self._proposals.values())
            if proposal_ids is None
            else tuple(self._proposals[item] for item in proposal_ids)
        )
        scores = []
        for proposal in selected:
            if proposal.is_evaluated:
                continue
            scores.append(ExperimentDiscrimination(
                proposal.id,
                len({item.expected_outcome for item in proposal.predictions}),
                len(proposal.predictions),
            ))
        return tuple(sorted(
            scores,
            key=lambda item: (
                -item.disagreement_score,
                -item.hypotheses_tested,
                self._proposals[item.proposal_id].action,
                self._proposals[item.proposal_id].purpose,
                item.proposal_id,
            ),
        ))

    def record_observation(
        self,
        environment_id: str,
        state_before: dict[str, str],
        action: str,
        outcome: str,
        *,
        source: str,
    ) -> ScientificObservation:
        """Record an observed trial even when no hypothesis predicted it.

        This supports initial exploration: Eru must be able to accumulate
        observations before it has generated its first candidate hypotheses.
        The record is still scoped to an environment and action and is not
        treated as support for any hypothesis until a candidate is compared
        against it by a discovery component.
        """
        observation = ScientificObservation(
            str(uuid4()),
            environment_id,
            tuple(state_before.items()),
            action,
            outcome,
            source,
        )
        self._observations[observation.id] = observation
        return observation

    def record_result(
        self,
        proposal_id: str,
        observed_outcome: str,
        *,
        source: str,
        state_before: dict[str, str] | None = None,
    ) -> ExperimentEvaluation:
        proposal = self._proposals[proposal_id]
        if proposal.is_evaluated:
            raise ValueError("an experiment proposal can only be evaluated once")
        if not observed_outcome.strip() or not source.strip():
            raise ValueError("observed outcome and source must not be empty")
        if state_before is not None and tuple(sorted(state_before.items())) != proposal.state_before:
            raise ValueError("observed experiment state does not match the proposed starting state")

        for prediction in proposal.predictions:
            hypothesis = self.hypotheses.get(prediction.hypothesis_id)
            if hypothesis.status in {HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED}:
                raise ValueError("a predicted hypothesis became terminal before the experiment was evaluated")
        observation = ScientificObservation(
            str(uuid4()), proposal.environment_id, proposal.state_before,
            proposal.action, observed_outcome, source,
        )
        comparisons = []
        for prediction in proposal.predictions:
            stance = (
                PredictionStance.SUPPORTS
                if prediction.expected_outcome == observed_outcome
                else PredictionStance.CHALLENGES
            )
            evidence_id = f"experiment:{proposal.id}:hypothesis:{prediction.hypothesis_id}"
            self.hypotheses.attach_evidence(
                prediction.hypothesis_id,
                evidence_id,
                supports=stance is PredictionStance.SUPPORTS,
            )
            comparisons.append(PredictionEvaluation(
                prediction.hypothesis_id,
                prediction.expected_outcome,
                observed_outcome,
                stance,
                evidence_id,
            ))

        updated = replace(
            proposal,
            observation_id=observation.id,
            observed_outcome=observed_outcome,
        )
        self._proposals[proposal_id] = updated
        self._observations[observation.id] = observation
        evaluation = ExperimentEvaluation(updated, observation, tuple(comparisons))
        self._evaluations[proposal_id] = evaluation
        return evaluation

    def hypothesis(self, hypothesis_id: str) -> SemanticHypothesis:
        return self.hypotheses.get(hypothesis_id)

    def observations(self) -> tuple[ScientificObservation, ...]:
        return tuple(self._observations.values())

    def proposals(self) -> tuple[ExperimentProposal, ...]:
        return tuple(self._proposals.values())

    def evaluations(self) -> tuple[ExperimentEvaluation, ...]:
        return tuple(self._evaluations.values())

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "hypotheses": self.hypotheses.to_dict(),
            "proposals": [
                {
                    "id": item.id,
                    "environment_id": item.environment_id,
                    "state_before": [list(pair) for pair in item.state_before],
                    "action": item.action,
                    "purpose": item.purpose,
                    "predictions": [
                        {"hypothesis_id": prediction.hypothesis_id,
                         "expected_outcome": prediction.expected_outcome}
                        for prediction in item.predictions
                    ],
                    "observation_id": item.observation_id,
                    "observed_outcome": item.observed_outcome,
                }
                for item in self._proposals.values()
            ],
            "observations": [
                {
                    "id": item.id,
                    "environment_id": item.environment_id,
                    "state_before": [list(pair) for pair in item.state_before],
                    "action": item.action,
                    "outcome": item.outcome,
                    "source": item.source,
                }
                for item in self._observations.values()
            ],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "ScientificLearningSystem":
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported scientific-learning snapshot")
        raw_hypotheses = payload.get("hypotheses")
        raw_proposals = payload.get("proposals")
        raw_observations = payload.get("observations")
        if not isinstance(raw_hypotheses, dict) or not isinstance(raw_proposals, list) or not isinstance(raw_observations, list):
            raise TypeError("scientific-learning snapshot sections have invalid types")
        system = cls(HypothesisRegistry.from_dict(raw_hypotheses))
        for raw in raw_proposals:
            if not isinstance(raw, dict):
                raise TypeError("experiment proposal must be an object")
            predictions = tuple(HypothesisPrediction(
                str(item["hypothesis_id"]), str(item["expected_outcome"])
            ) for item in raw["predictions"])
            item = ExperimentProposal(
                str(raw["id"]), str(raw["environment_id"]),
                tuple((str(pair[0]), str(pair[1])) for pair in raw["state_before"]),
                str(raw["action"]), str(raw["purpose"]), predictions,
                raw.get("observation_id"), raw.get("observed_outcome"),
            )
            if item.id in system._proposals:
                raise ValueError("duplicate experiment proposal ID")
            system._proposals[item.id] = item
        for raw in raw_observations:
            if not isinstance(raw, dict):
                raise TypeError("scientific observation must be an object")
            item = ScientificObservation(
                str(raw["id"]), str(raw["environment_id"]),
                tuple((str(pair[0]), str(pair[1])) for pair in raw["state_before"]),
                str(raw["action"]), str(raw["outcome"]), str(raw["source"]),
            )
            if item.id in system._observations:
                raise ValueError("duplicate scientific observation ID")
            system._observations[item.id] = item
        for proposal_id, proposal in system._proposals.items():
            for prediction in proposal.predictions:
                hypothesis = system.hypotheses.get(prediction.hypothesis_id)
                if hypothesis.target_kind != "ENVIRONMENT_MODEL" or hypothesis.target_id != proposal.environment_id:
                    raise ValueError("snapshot prediction references a hypothesis from another environment")
            if proposal.is_evaluated:
                observation = system._observations.get(proposal.observation_id)
                if (
                    observation is None
                    or observation.outcome != proposal.observed_outcome
                    or observation.environment_id != proposal.environment_id
                    or observation.action != proposal.action
                    or observation.state_before != proposal.state_before
                ):
                    raise ValueError("evaluated proposal is missing its matching observation")
                comparisons = []
                for prediction in proposal.predictions:
                    stance = (
                        PredictionStance.SUPPORTS
                        if prediction.expected_outcome == observation.outcome
                        else PredictionStance.CHALLENGES
                    )
                    comparisons.append(PredictionEvaluation(
                        prediction.hypothesis_id, prediction.expected_outcome,
                        observation.outcome, stance,
                        f"experiment:{proposal.id}:hypothesis:{prediction.hypothesis_id}",
                    ))
                system._evaluations[proposal_id] = ExperimentEvaluation(
                    proposal, observation, tuple(comparisons)
                )
        return system
