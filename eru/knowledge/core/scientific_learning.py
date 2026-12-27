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
class ObservedActionPattern:
    """A repeated state/action/outcome association from recorded trials.

    This is an observational candidate, not a causal law or an executable rule.
    """

    hypothesis: SemanticHypothesis
    environment_id: str
    state_before: tuple[tuple[str, str], ...]
    action: str
    observed_outcome: str
    supporting_observation_ids: tuple[str, ...]
    challenging_observation_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not all((self.environment_id.strip(), self.action.strip(), self.observed_outcome.strip())):
            raise ValueError("observed pattern environment, action, and outcome are required")
        if self.hypothesis.target_kind != "ENVIRONMENT_MODEL" or self.hypothesis.target_id != self.environment_id:
            raise ValueError("observed pattern hypothesis must target its environment")
        if len(self.supporting_observation_ids) < 2:
            raise ValueError("observed action patterns require at least two supporting trials")
        if len(set(self.supporting_observation_ids)) != len(self.supporting_observation_ids):
            raise ValueError("supporting observation IDs must be unique")
        if len(set(self.challenging_observation_ids)) != len(self.challenging_observation_ids):
            raise ValueError("challenging observation IDs must be unique")
        if set(self.supporting_observation_ids) & set(self.challenging_observation_ids):
            raise ValueError("an observation cannot both support and challenge a pattern")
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

    def discover_observed_action_patterns(
        self, *, minimum_examples: int = 2
    ) -> tuple[ObservedActionPattern, ...]:
        """Mine repeated exact state/action/outcome patterns from observations.

        Each recorded trial is one example. Only exact matching starting states
        and actions are compared. Different outcomes challenge one another.
        Missing state keys are not generalized, and no causal relationship is
        inferred from the sequence of records.
        """
        if (
            isinstance(minimum_examples, bool)
            or not isinstance(minimum_examples, int)
            or minimum_examples < 2
        ):
            raise ValueError("minimum_examples must be an integer of at least 2")

        groups: dict[
            tuple[str, tuple[tuple[str, str], ...], str],
            list[ScientificObservation],
        ] = {}
        for observation in self._observations.values():
            key = (
                observation.environment_id,
                observation.state_before,
                observation.action,
            )
            groups.setdefault(key, []).append(observation)

        discovered: list[ObservedActionPattern] = []
        for (environment_id, state_before, action), trials in sorted(
            groups.items(), key=lambda item: repr(item[0])
        ):
            outcomes = sorted({item.outcome for item in trials})
            for outcome in outcomes:
                supporting = tuple(sorted(
                    item.id for item in trials if item.outcome == outcome
                ))
                if len(supporting) < minimum_examples:
                    continue
                challenging = tuple(sorted(
                    item.id for item in trials if item.outcome != outcome
                ))
                interpretation = (
                    f"In environment {environment_id!r}, the exact observed starting "
                    f"state {dict(state_before)!r} followed by action {action!r} "
                    f"was recorded with outcome {outcome!r}."
                )
                existing = next(
                    (
                        item for item in self.hypotheses.all()
                        if item.target_kind == "ENVIRONMENT_MODEL"
                        and item.target_id == environment_id
                        and item.context is None
                        and item.interpretation == interpretation
                    ),
                    None,
                )
                if existing is not None and existing.status in {
                    HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED
                }:
                    # A terminal human decision is not silently recreated.
                    continue
                hypothesis = existing or self.hypotheses.propose(
                    "ENVIRONMENT_MODEL", environment_id, interpretation
                )
                # Confirmed interpretations are not silently rewritten by
                # background discovery. New observations remain visible in
                # this returned pattern and can be explicitly reviewed.
                if hypothesis.status is not HypothesisStatus.CONFIRMED:
                    known = {
                        (item.evidence_id, item.stance)
                        for item in hypothesis.evidence
                    }
                    for observation_id in supporting:
                        if (observation_id, "SUPPORTS") not in known:
                            hypothesis = self.hypotheses.attach_evidence(
                                hypothesis.id, observation_id, supports=True
                            )
                    for observation_id in challenging:
                        if (observation_id, "CHALLENGES") not in known:
                            hypothesis = self.hypotheses.attach_evidence(
                                hypothesis.id, observation_id, supports=False
                            )
                discovered.append(ObservedActionPattern(
                    self.hypotheses.get(hypothesis.id),
                    environment_id,
                    state_before,
                    action,
                    outcome,
                    supporting,
                    challenging,
                ))
        return tuple(discovered)

    def propose_discriminating_experiments(
        self, *, minimum_examples: int = 2
    ) -> tuple[ExperimentProposal, ...]:
        """Propose repeat trials where observed outcome hypotheses disagree.

        Proposals reuse only actions and exact starting states already observed.
        They are recommendations for an external environment adapter or human;
        this method never executes an action.
        """
        patterns = self.discover_observed_action_patterns(
            minimum_examples=minimum_examples
        )
        groups: dict[
            tuple[str, tuple[tuple[str, str], ...], str],
            list[ObservedActionPattern],
        ] = {}
        for pattern in patterns:
            if pattern.hypothesis.status in {
                HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED
            }:
                continue
            key = (pattern.environment_id, pattern.state_before, pattern.action)
            groups.setdefault(key, []).append(pattern)

        purpose = (
            "Repeat an observed action from the same recorded starting state "
            "to distinguish competing outcome hypotheses."
        )
        proposals: list[ExperimentProposal] = []
        for (environment_id, state_before, action), candidates in sorted(
            groups.items(), key=lambda item: repr(item[0])
        ):
            if len({item.observed_outcome for item in candidates}) < 2:
                continue
            predictions = {
                item.hypothesis.id: item.observed_outcome
                for item in candidates
            }
            existing = next(
                (
                    item for item in self._proposals.values()
                    if not item.is_evaluated
                    and item.environment_id == environment_id
                    and item.state_before == state_before
                    and item.action == action
                    and item.purpose == purpose
                    and {
                        prediction.hypothesis_id: prediction.expected_outcome
                        for prediction in item.predictions
                    } == predictions
                ),
                None,
            )
            proposals.append(existing or self.propose_experiment(
                environment_id,
                dict(state_before),
                action,
                purpose,
                predictions,
            ))
        return tuple(proposals)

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
