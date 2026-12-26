from __future__ import annotations

import unittest

from eru.knowledge.core.scientific_learning import ExperimentProposal
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle
from eru.knowledge.core.scientific_environment import (
    EnvironmentExperimentResult,
    ScientificExperimentRunner,
)
from eru.knowledge.core.symbolic_action_outcome_models import (
    ActionOutcomeModel,
    SymbolicPredictionEngine,
    UNKNOWN,
)


class OpaqueControlEnvironment:
    """A black-box test environment; its transition rule is not exposed."""

    environment_id = "opaque-control-lab"

    def __init__(self):
        self._visible_state: dict[str, str] = {}

    def reset(self, visible_state: dict[str, str]) -> None:
        self._visible_state = dict(visible_state)

    def observe(self) -> dict[str, str]:
        return dict(self._visible_state)

    def available_actions(self) -> tuple[str, ...]:
        return ("sample",)

    def execute(self, action: str) -> str:
        if action not in self.available_actions():
            raise ValueError("action is not available")
        # Hidden environment mechanism. The learner never receives this code,
        # the environment object, or any hidden-state field.
        if self._visible_state.get("surface") == "rough":
            return "resonant"
        return "silent"


class VisibleOnlyAdapter:
    """Expose only visible state, available actions, and returned outcomes."""

    def __init__(self, environment: OpaqueControlEnvironment):
        self._environment = environment

    @property
    def environment_id(self) -> str:
        return self._environment.environment_id

    def available_actions(self) -> tuple[str, ...]:
        return self._environment.available_actions()

    def run_trial(
        self, visible_state: dict[str, str], action: str
    ) -> tuple[dict[str, str], str]:
        self._environment.reset(visible_state)
        state_before = self._environment.observe()
        outcome = self._environment.execute(action)
        return state_before, outcome

    def execute_experiment(\n        self, proposal: ExperimentProposal\n    ) -> EnvironmentExperimentResult:
        if proposal.environment_id != self.environment_id:
            raise ValueError("proposal belongs to another environment")
        if proposal.action not in self.available_actions():
            raise ValueError("action is not available")
        requested_state = dict(proposal.state_before)
        self._environment.reset(requested_state)
        actual_state = self._environment.observe()
        if actual_state != requested_state:
            raise ValueError("proposed state is not reachable")
        outcome = self._environment.execute(proposal.action)
        return EnvironmentExperimentResult(
            environment_id=self.environment_id,
            state_before=actual_state,
            outcome=outcome,
            source=f"opaque-adapter:{proposal.id}",
        )


class ScientificLearningEnvironmentTests(unittest.TestCase):
    def test_discovers_pattern_and_predicts_held_out_visible_state(self):
        adapter = VisibleOnlyAdapter(OpaqueControlEnvironment())
        cycle = ScientificLearningCycle(max_condition_count=2)
        training_states = (
            {"surface": "rough", "switch": "on"},
            {"surface": "rough", "switch": "off"},
            {"surface": "smooth", "switch": "on"},
            {"surface": "smooth", "switch": "off"},
        )

        # The learner receives only adapter outputs. It is never given the
        # environment object, transition implementation, or a rule description.
        trial_count = 0
        for state in training_states:
            for _ in range(2):
                visible_state, outcome = adapter.run_trial(state, "sample")
                cycle.process_observation(
                    environment_id=adapter.environment_id,
                    state_before=visible_state,
                    action="sample",
                    outcome=outcome,
                    source=f"opaque-adapter-trial-{trial_count}",
                    candidate_states=(),
                    candidate_actions=adapter.available_actions(),
                )
                trial_count += 1

        discovery = cycle.generator.generate(
            environment_id=adapter.environment_id, action="sample"
        )
        rough_candidate = next(
            item for item in discovery.candidates
            if item.condition == (("surface", "rough"),)
            and item.outcome == "resonant"
        )
        smooth_candidate = next(
            item for item in discovery.candidates
            if item.condition == (("surface", "smooth"),)
            and item.outcome == "silent"
        )

        rough_model = ActionOutcomeModel(
            id="held-out-rough-pattern",
            environment_id=adapter.environment_id,
            action="sample",
            required_state=rough_candidate.condition,
            outcome=rough_candidate.outcome,
            hypothesis_id=rough_candidate.hypothesis.id,
            abstraction="OBSERVATION_PATTERN",
        )
        smooth_model = ActionOutcomeModel(
            id="held-out-smooth-pattern",
            environment_id=adapter.environment_id,
            action="sample",
            required_state=smooth_candidate.condition,
            outcome=smooth_candidate.outcome,
            hypothesis_id=smooth_candidate.hypothesis.id,
            abstraction="OBSERVATION_PATTERN",
        )

        # The switch value was never seen during training. Only the visible
        # surface condition is used by these candidate explanations.
        held_out_rough = {"surface": "rough", "switch": "unseen"}
        held_out_smooth = {"surface": "smooth", "switch": "unseen"}
        rough_prediction = SymbolicPredictionEngine.predict(
            rough_model, adapter.environment_id, held_out_rough, "sample"
        )
        smooth_prediction = SymbolicPredictionEngine.predict(
            smooth_model, adapter.environment_id, held_out_smooth, "sample"
        )
        _, actual_rough = adapter.run_trial(held_out_rough, "sample")
        _, actual_smooth = adapter.run_trial(held_out_smooth, "sample")

        self.assertEqual(rough_candidate.support_count, 4)
        self.assertEqual(rough_candidate.challenge_count, 0)
        self.assertEqual(smooth_candidate.support_count, 4)
        self.assertEqual(smooth_candidate.challenge_count, 0)
        self.assertEqual(rough_prediction.outcome, actual_rough)
        self.assertEqual(smooth_prediction.outcome, actual_smooth)
        self.assertEqual(actual_rough, "resonant")
        self.assertEqual(actual_smooth, "silent")
        self.assertEqual(
            cycle.learning.hypothesis(rough_candidate.hypothesis.id).status.value,
            "SUPPORTED",
        )
        self.assertEqual(
            cycle.learning.hypothesis(smooth_candidate.hypothesis.id).status.value,
            "SUPPORTED",
        )

        print(
            "\nOPAQUE ENVIRONMENT LEARNING REPORT OEL01\n"
            "GIVEN: Eight visible trials; no environment rule or hidden "
            "state was supplied to the learning system.\n"
            "EXPECTED: Discover a repeatable surface/outcome pattern and "
            "predict held-out states with a previously unseen switch value.\n"
            f"ACTUAL: surface=rough -> {rough_prediction.outcome} "
            f"(environment returned {actual_rough}); "
            f"surface=smooth -> {smooth_prediction.outcome} "
            f"(environment returned {actual_smooth}).\n"
            "BOUNDARY: The adapter exposed only visible state, legal action, "
            "and outcome. Predictions remain provisional patterns, not "
            "established causal rules.\n"
            "RESULT: PASS"
        )


    def test_adapter_executes_selected_proposal_and_records_visible_result(self):
        adapter = VisibleOnlyAdapter(OpaqueControlEnvironment())
        cycle = ScientificLearningCycle()
        resonant = cycle.learning.propose_hypothesis(
            adapter.environment_id, "The sample action returns resonant."
        )
        silent = cycle.learning.propose_hypothesis(
            adapter.environment_id, "The sample action returns silent."
        )
        proposal = cycle.learning.propose_experiment(
            adapter.environment_id,
            {"surface": "rough", "switch": "on"},
            "sample",
            "Distinguish two competing outcome explanations.",
            {resonant.id: "resonant", silent.id: "silent"},
        )

        evaluation = ScientificExperimentRunner(cycle, adapter).execute(proposal)

        self.assertEqual(evaluation.observation.outcome, "resonant")
        self.assertEqual(evaluation.observation.state_before, proposal.state_before)
        self.assertEqual(
            {item.hypothesis_id: item.stance.value for item in evaluation.predictions},
            {resonant.id: "SUPPORTS", silent.id: "CHALLENGES"},
        )
        self.assertTrue(evaluation.proposal.is_evaluated)
        self.assertEqual(len(cycle.learning.observations()), 1)
        print(
            "\nENVIRONMENT ADAPTER EXECUTION REPORT SAE01\n"
            "GIVEN: Two provisional predictions and a selected experiment.\n"
            "EXPECTED: Adapter validates the proposal, executes it, and returns only visible evidence.\n"
            "ACTUAL: The returned outcome was recorded; one prediction was supported and one challenged.\n"
            "BOUNDARY: The runner received no environment internals or transition rule.\n"
            "RESULT: PASS"
        )

    def test_runner_rejects_result_from_mismatched_starting_state(self):
        cycle = ScientificLearningCycle()
        adapter = VisibleOnlyAdapter(OpaqueControlEnvironment())
        hypothesis = cycle.learning.propose_hypothesis(
            adapter.environment_id, "The action returns resonant."
        )
        proposal = cycle.learning.propose_experiment(
            adapter.environment_id,
            {"surface": "rough"},
            "sample",
            "Check a known candidate.",
            {hypothesis.id: "resonant"},
        )

        class MismatchedAdapter:
            environment_id = adapter.environment_id

            def execute_experiment(\n                self, requested: ExperimentProposal\n            ) -> EnvironmentExperimentResult:
                return EnvironmentExperimentResult(
                    environment_id=self.environment_id,
                    state_before={"surface": "smooth"},
                    outcome="silent",
                    source="mismatched-test-adapter",
                )

        runner = ScientificExperimentRunner(cycle, MismatchedAdapter())
        with self.assertRaisesRegex(ValueError, "different from the proposed"):
            runner.execute(proposal)
        self.assertFalse(cycle.learning.proposals()[0].is_evaluated)
        self.assertEqual(cycle.learning.observations(), ())

    def test_unmatched_visible_conditions_remain_unknown(self):
        adapter = VisibleOnlyAdapter(OpaqueControlEnvironment())
        cycle = ScientificLearningCycle()
        for index, state in enumerate((
            {"surface": "rough"}, {"surface": "rough"},
        )):
            visible_state, outcome = adapter.run_trial(state, "sample")
            cycle.learning.record_observation(
                adapter.environment_id, visible_state, "sample", outcome,
                source=f"unknown-boundary-{index}",
            )
        discovery = cycle.generator.generate(
            environment_id=adapter.environment_id, action="sample"
        )
        candidate = next(
            item for item in discovery.candidates
            if item.condition == (("surface", "rough"),)
        )
        model = ActionOutcomeModel(
            id="known-rough-only",
            environment_id=adapter.environment_id,
            action="sample",
            required_state=candidate.condition,
            outcome=candidate.outcome,
            hypothesis_id=candidate.hypothesis.id,
            abstraction="OBSERVATION_PATTERN",
        )
        prediction = SymbolicPredictionEngine.predict(
            model, adapter.environment_id, {"surface": "unknown"}, "sample"
        )
        self.assertEqual(prediction.outcome, UNKNOWN)


if __name__ == "__main__":
    unittest.main(verbosity=2)
