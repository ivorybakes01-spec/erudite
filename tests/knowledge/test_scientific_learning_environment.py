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

    def execute_trial(
        self, state_before: dict[str, str], action: str
    ) -> EnvironmentExperimentResult:
        if action not in self.available_actions():
            raise ValueError("action is not available")
        self._environment.reset(state_before)
        actual_state = self._environment.observe()
        if actual_state != state_before:
            raise ValueError("requested state is not reachable")
        outcome = self._environment.execute(action)
        return EnvironmentExperimentResult(
            environment_id=self.environment_id,
            state_before=actual_state,
            outcome=outcome,
            source="opaque-adapter:initial-trial",
        )

    def execute_experiment(
        self, proposal: ExperimentProposal
    ) -> EnvironmentExperimentResult:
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

        evaluation = ScientificExperimentRunner(
            cycle,
            adapter,
            # The adapter intentionally exposes no observe() method. Its
            # execute_experiment boundary validates reachability and the actual
            # pre-action state; this guard checks the agency-level action choice.
            action_guard=lambda action, state: action == proposal.action,
        ).execute(proposal)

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

    def test_runner_agency_guard_refuses_before_environment_execution(self):
        adapter = VisibleOnlyAdapter(OpaqueControlEnvironment())
        cycle = ScientificLearningCycle()
        hypothesis = cycle.learning.propose_hypothesis(
            adapter.environment_id, "The action returns resonant."
        )
        proposal = cycle.learning.propose_experiment(
            adapter.environment_id,
            {"surface": "rough", "switch": "on"},
            "sample",
            "Check a known candidate.",
            {hypothesis.id: "resonant"},
        )
        runner = ScientificExperimentRunner(
            cycle,
            adapter,
            action_guard=lambda action, state: False,
        )
        with self.assertRaisesRegex(PermissionError, "agency action guard refused"):
            runner.execute(proposal)
        self.assertFalse(cycle.learning.proposals()[0].is_evaluated)
        self.assertEqual(cycle.learning.observations(), ())

    def test_runner_rejects_non_boolean_agency_guard_result(self):
        adapter = VisibleOnlyAdapter(OpaqueControlEnvironment())
        cycle = ScientificLearningCycle()
        hypothesis = cycle.learning.propose_hypothesis(
            adapter.environment_id, "The action returns resonant."
        )
        proposal = cycle.learning.propose_experiment(
            adapter.environment_id,
            {"surface": "rough", "switch": "on"},
            "sample",
            "Check a known candidate.",
            {hypothesis.id: "resonant"},
        )
        runner = ScientificExperimentRunner(
            cycle,
            adapter,
            action_guard=lambda action, state: "allowed",
        )
        with self.assertRaisesRegex(TypeError, "must return a boolean"):
            runner.execute(proposal)
        self.assertFalse(cycle.learning.proposals()[0].is_evaluated)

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

            def execute_experiment(
                self, requested: ExperimentProposal
            ) -> EnvironmentExperimentResult:
                return EnvironmentExperimentResult(
                    environment_id=self.environment_id,
                    state_before={"surface": "smooth"},
                    outcome="silent",
                    source="mismatched-test-adapter",
                )

        mismatched_adapter = MismatchedAdapter()
        runner = ScientificExperimentRunner(
            cycle,
            mismatched_adapter,
            action_guard=lambda action, state: True,
        )
        with self.assertRaisesRegex(ValueError, "different from the proposed"):
            runner.execute(proposal)
        self.assertFalse(cycle.learning.proposals()[0].is_evaluated)
        self.assertEqual(cycle.learning.observations(), ())


    def _record_trials(self, cycle, environment_id, trials):
        for index, (state, action, outcome) in enumerate(trials):
            cycle.learning.record_observation(
                environment_id,
                state,
                action,
                outcome,
                source=f"robustness-trial-{index}",
            )

    def test_noise_is_retained_as_challenge_not_silently_discarded(self):
        cycle = ScientificLearningCycle(minimum_support=2)
        trials = [
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "silent"),
        ]
        self._record_trials(cycle, "noise-lab", trials)

        report = cycle.generator.generate(
            environment_id="noise-lab", action="sample"
        )
        candidate = next(
            item for item in report.candidates
            if item.condition == (("surface", "rough"),)
            and item.outcome == "resonant"
        )

        self.assertEqual(
            (candidate.support_count, candidate.challenge_count,
             candidate.hypothesis.status.value),
            (3, 1, "CHALLENGED"),
        )
        print(
            "\nROBUST LEARNING REPORT RBL01\n"
            "GIVEN: Three matching outcomes and one noisy contrary outcome.\n"
            "EXPECTED: Preserve the repeated pattern and explicitly retain the exception.\n"
            "ACTUAL: 3 supporting trials, 1 challenging trial; status=CHALLENGED.\n"
            "BOUNDARY: The system records an inconsistency; it does not estimate noise probabilities.\n"
            "RESULT: PASS"
        )

    def test_missing_and_irrelevant_properties_do_not_pollute_compact_pattern(self):
        cycle = ScientificLearningCycle(max_condition_count=2)
        trials = [
            ({"surface": "rough", "irrelevant": "fixed", "sensor": "high"}, "sample", "resonant"),
            ({"surface": "rough", "irrelevant": "fixed"}, "sample", "resonant"),
            ({"surface": "rough", "irrelevant": "fixed", "sensor": "low"}, "sample", "resonant"),
            ({"surface": "smooth", "irrelevant": "fixed", "sensor": "high"}, "sample", "silent"),
            ({"surface": "smooth", "irrelevant": "fixed"}, "sample", "silent"),
            ({"surface": "smooth", "irrelevant": "fixed", "sensor": "low"}, "sample", "silent"),
        ]
        self._record_trials(cycle, "partial-state-lab", trials)

        report = cycle.generator.generate(
            environment_id="partial-state-lab", action="sample"
        )
        rough = next(
            item for item in report.candidates
            if item.condition == (("surface", "rough"),)
            and item.outcome == "resonant"
        )
        smooth = next(
            item for item in report.candidates
            if item.condition == (("surface", "smooth"),)
            and item.outcome == "silent"
        )

        self.assertEqual(rough.support_count, 3)
        self.assertEqual(smooth.support_count, 3)
        self.assertNotIn("irrelevant", dict(rough.condition))
        self.assertNotIn("sensor", dict(rough.condition))
        self.assertNotIn("irrelevant", dict(smooth.condition))
        self.assertNotIn("sensor", dict(smooth.condition))
        print(
            "\nPARTIAL STATE LEARNING REPORT RBL02\n"
            "GIVEN: A stable relevant property, a constant irrelevant property, and a sometimes-missing sensor field.\n"
            "EXPECTED: Learn the surface pattern without requiring absent fields or adding irrelevant ones.\n"
            "ACTUAL: Both surface candidates used only surface and included all three matching trials.\n"
            "BOUNDARY: Missing fields are unknown; omission from a candidate is not proof of irrelevance.\n"
            "RESULT: PASS"
        )

    def test_patterns_are_scoped_to_each_action(self):
        cycle = ScientificLearningCycle()
        trials = [
            ({"control": "left"}, "press", "door_open"),
            ({"control": "left"}, "press", "door_open"),
            ({"control": "left"}, "pull", "alarm"),
            ({"control": "left"}, "pull", "alarm"),
        ]
        self._record_trials(cycle, "multi-action-lab", trials)

        press = cycle.generator.generate(
            environment_id="multi-action-lab", action="press"
        )
        pull = cycle.generator.generate(
            environment_id="multi-action-lab", action="pull"
        )

        self.assertEqual(
            {item.outcome for item in press.candidates}, {"door_open"}
        )
        self.assertEqual(
            {item.outcome for item in pull.candidates}, {"alarm"}
        )
        self.assertEqual(press.observations_considered, 2)
        self.assertEqual(pull.observations_considered, 2)

    def test_behavior_change_challenges_old_pattern_and_preserves_new_candidate(self):
        cycle = ScientificLearningCycle()
        trials = [
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "silent"),
            ({"surface": "rough"}, "sample", "silent"),
        ]
        self._record_trials(cycle, "drifting-lab", trials)

        report = cycle.generator.generate(
            environment_id="drifting-lab", action="sample"
        )
        candidates = {
            item.outcome: item for item in report.candidates
            if item.condition == (("surface", "rough"),)
        }

        self.assertEqual(set(candidates), {"resonant", "silent"})
        self.assertEqual(candidates["resonant"].challenge_count, 2)
        self.assertEqual(candidates["silent"].challenge_count, 2)
        self.assertEqual(candidates["resonant"].hypothesis.status.value, "CHALLENGED")
        self.assertEqual(candidates["silent"].hypothesis.status.value, "CHALLENGED")
        print(
            "\nENVIRONMENT CHANGE REPORT RBL03\n"
            "GIVEN: The same visible condition first yields resonant, then silent.\n"
            "EXPECTED: Preserve both patterns and challenge the earlier explanation.\n"
            "ACTUAL: Both candidates remain visible with 2 supporting and 2 challenging trials.\n"
            "BOUNDARY: The learner detects inconsistency; it does not yet infer when or why drift occurred.\n"
            "RESULT: PASS"
        )

    def test_noisy_observations_preserve_dominant_patterns_and_challenges(self):
        cycle = ScientificLearningCycle(max_condition_count=2)
        trials = (
            ({"surface": "rough", "irrelevant": "a"}, "sample", "resonant"),
            ({"surface": "rough", "irrelevant": "b"}, "sample", "resonant"),
            ({"surface": "rough", "irrelevant": "a"}, "sample", "resonant"),
            ({"surface": "rough", "irrelevant": "b"}, "sample", "silent"),
            ({"surface": "smooth", "irrelevant": "a"}, "sample", "silent"),
            ({"surface": "smooth", "irrelevant": "b"}, "sample", "silent"),
            ({"surface": "smooth", "irrelevant": "a"}, "sample", "silent"),
            ({"surface": "smooth", "irrelevant": "b"}, "sample", "resonant"),
        )
        for index, (state, action, outcome) in enumerate(trials):
            cycle.process_observation(
                environment_id="noisy-observation-lab",
                state_before=state,
                action=action,
                outcome=outcome,
                source=f"noisy-trial-{index}",
                candidate_states=(),
                candidate_actions=("sample", "tap"),
            )

        report = cycle.generator.generate(
            environment_id="noisy-observation-lab", action="sample"
        )
        rough = next(
            item for item in report.candidates
            if item.condition == (("surface", "rough"),)
            and item.outcome == "resonant"
        )
        smooth = next(
            item for item in report.candidates
            if item.condition == (("surface", "smooth"),)
            and item.outcome == "silent"
        )
        self.assertEqual((rough.support_count, rough.challenge_count), (3, 1))
        self.assertEqual((smooth.support_count, smooth.challenge_count), (3, 1))
        self.assertNotIn("irrelevant", dict(rough.condition))
        self.assertNotIn("irrelevant", dict(smooth.condition))
        print(
            "\nNOISY OBSERVATION REPORT NOL01\n"
            "GIVEN: Two visible patterns each have three dominant outcomes and one contradiction.\n"
            "EXPECTED: Preserve both dominant candidates and retain contradictory evidence.\n"
            "ACTUAL: rough->resonant 3/1; smooth->silent 3/1; irrelevant field omitted.\n"
            "BOUNDARY: Deterministic robustness test; no probability or noise-rate inference.\n"
            "RESULT: PASS"
        )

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
