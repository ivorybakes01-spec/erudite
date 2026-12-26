from __future__ import annotations

import unittest

from eru.knowledge.core.action_outcome_hypothesis_generator import (
    ActionOutcomeHypothesisGenerator,
)
from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.scientific_learning import ScientificLearningSystem


class ActionOutcomeHypothesisGeneratorTests(unittest.TestCase):
    def _record(self, learning, state, action, outcome, label):
        hypothesis = learning.propose_hypothesis("toy-room", f"placeholder {label}")
        proposal = learning.propose_experiment(
            "toy-room", state, action, f"record {label}",
            {hypothesis.id: outcome},
        )
        return learning.record_result(
            proposal.id, outcome, source=label, state_before=state
        )

    def test_repeated_matching_experiments_generate_candidate(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"switch": "off"}, "press", "light_on", "trial-1")
        self._record(learning, {"switch": "off"}, "press", "light_on", "trial-2")

        report = ActionOutcomeHypothesisGenerator(learning).generate()
        pattern = next(item for item in report.patterns if item.observed_outcome == "light_on")
        self.assertEqual(len(pattern.supporting_observation_ids), 2)
        self.assertEqual(pattern.challenging_observation_ids, ())
        self.assertEqual(pattern.hypothesis.status, HypothesisStatus.SUPPORTED)
        self.assertNotIn("caus", pattern.hypothesis.interpretation.lower())

    def test_single_observation_does_not_generate_hypothesis(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"switch": "off"}, "press", "light_on", "trial-1")
        report = ActionOutcomeHypothesisGenerator(learning).generate()
        self.assertEqual(report.patterns, ())
        self.assertEqual(len(report.excluded_groups), 1)

    def test_conflicting_outcome_challenges_repeated_pattern(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"switch": "off"}, "press", "light_on", "trial-1")
        self._record(learning, {"switch": "off"}, "press", "light_on", "trial-2")
        self._record(learning, {"switch": "off"}, "press", "no_change", "trial-3")

        report = ActionOutcomeHypothesisGenerator(learning).generate()
        light_pattern = next(item for item in report.patterns if item.observed_outcome == "light_on")
        self.assertEqual(len(light_pattern.challenging_observation_ids), 1)
        self.assertEqual(light_pattern.hypothesis.status, HypothesisStatus.CHALLENGED)
        self.assertTrue(any(item.observed_outcome == "no_change" for item in report.excluded_groups))

        print("\\nACTION OUTCOME HYPOTHESIS REPORT AH01")
        print("GIVEN: The same starting state (switch=off) and action (press) were")
        print("       recorded three times: light_on, light_on, then no_change.")
        print("EXPECTED: Two matching outcomes create a provisional pattern; the")
        print("          contrary outcome challenges it rather than being ignored.")
        print(f"ACTUAL: {len(light_pattern.supporting_observation_ids)} supporting")
        print(f"        observation(s), {len(light_pattern.challenging_observation_ids)}")
        print(f"        challenging observation(s); status={light_pattern.hypothesis.status.value}.")
        print("ALSO: The one-off no_change outcome is reported as insufficiently")
        print("      repeated to create its own hypothesis.")
        print("RESULT: PASS\\n")

    def test_different_starting_states_are_not_merged(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"switch": "off"}, "press", "light_on", "trial-1")
        self._record(learning, {"switch": "on"}, "press", "light_on", "trial-2")
        report = ActionOutcomeHypothesisGenerator(learning).generate()
        self.assertEqual(report.patterns, ())
        self.assertEqual(len(report.excluded_groups), 2)

    def test_repeated_generation_is_idempotent(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"switch": "off"}, "press", "light_on", "trial-1")
        self._record(learning, {"switch": "off"}, "press", "light_on", "trial-2")
        generator = ActionOutcomeHypothesisGenerator(learning)
        first = generator.generate()
        second = generator.generate()
        self.assertEqual(len(learning.hypotheses.all()), 3)
        self.assertEqual(first.patterns[0].hypothesis.id, second.patterns[0].hypothesis.id)
        self.assertEqual(len(second.patterns[0].hypothesis.evidence), 2)

    def test_boolean_minimum_examples_is_rejected(self):
        with self.assertRaises(ValueError):
            ActionOutcomeHypothesisGenerator(ScientificLearningSystem(), minimum_examples=True)


if __name__ == "__main__":
    unittest.main()
