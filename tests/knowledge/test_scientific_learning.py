from __future__ import annotations

import unittest

from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.scientific_learning import (
    PredictionStance,
    ScientificLearningSystem,
)


class ScientificLearningTests(unittest.TestCase):
    def setUp(self):
        self.learning = ScientificLearningSystem()
        self.h1 = self.learning.propose_hypothesis(
            "unknown-box", "Pressing the left control opens the lid."
        )
        self.h2 = self.learning.propose_hypothesis(
            "unknown-box", "Pressing the left control activates a light."
        )

    def test_observation_supports_prediction_without_confirming_truth(self):
        proposal = self.learning.propose_experiment(
            "unknown-box", {"lid": "closed", "light": "off"},
            "press-left", "Distinguish what the left control does.",
            {self.h1.id: "lid-opens", self.h2.id: "light-turns-on"},
        )
        result = self.learning.record_result(
            proposal.id, "lid-opens", source="controlled observation"
        )

        by_hypothesis = {item.hypothesis_id: item for item in result.predictions}
        self.assertEqual(by_hypothesis[self.h1.id].stance, PredictionStance.SUPPORTS)
        self.assertEqual(by_hypothesis[self.h2.id].stance, PredictionStance.CHALLENGES)
        self.assertEqual(self.learning.hypothesis(self.h1.id).status, HypothesisStatus.SUPPORTED)
        self.assertEqual(self.learning.hypothesis(self.h2.id).status, HypothesisStatus.CHALLENGED)
        self.assertNotIn(
            self.learning.hypothesis(self.h1.id).status,
            {HypothesisStatus.CONFIRMED, HypothesisStatus.REJECTED},
        )
        print()
        print("SCIENTIFIC LEARNING REPORT SL01")
        print("Environment: unfamiliar box; starting observation: lid closed, light off.")
        print("Experiment: press the left control.")
        print("Hypothesis 1 predicted: lid opens. Actual: lid opens. SUPPORTS.")
        print("Hypothesis 2 predicted: light turns on. Actual: lid opens. CHALLENGES.")
        print("Result: one provisional hypothesis supported; the alternative challenged.")
        print("Truth status: neither hypothesis automatically confirmed or rejected.")

    def test_falsification_seeking_ranks_discriminating_experiment_first(self):
        broad = self.learning.propose_experiment(
            "unknown-box", {"state": "idle"}, "press-right",
            "Both hypotheses predict the same result.",
            {self.h1.id: "beep", self.h2.id: "beep"},
        )
        discriminating = self.learning.propose_experiment(
            "unknown-box", {"state": "idle"}, "press-left",
            "The hypotheses predict different results.",
            {self.h1.id: "lid-opens", self.h2.id: "light-turns-on"},
        )
        ranking = self.learning.rank_experiments()
        self.assertEqual(ranking[0].proposal_id, discriminating.id)
        self.assertEqual(ranking[0].distinct_predicted_outcomes, 2)
        self.assertEqual(ranking[1].distinct_predicted_outcomes, 1)
        self.assertNotEqual(broad.id, discriminating.id)

    def test_missing_prediction_is_not_treated_as_challenge(self):
        proposal = self.learning.propose_experiment(
            "unknown-box", {"state": "idle"}, "press-left",
            "Test only the first hypothesis.",
            {self.h1.id: "lid-opens"},
        )
        self.learning.record_result(proposal.id, "lid-opens", source="observation")
        self.assertEqual(self.learning.hypothesis(self.h2.id).status, HypothesisStatus.CANDIDATE)

    def test_experiment_cannot_be_evaluated_twice(self):
        proposal = self.learning.propose_experiment(
            "unknown-box", {"state": "idle"}, "press-left", "test",
            {self.h1.id: "opens"},
        )
        self.learning.record_result(proposal.id, "opens", source="observation")
        with self.assertRaisesRegex(ValueError, "only be evaluated once"):
            self.learning.record_result(proposal.id, "opens", source="second observation")

    def test_experiment_rejects_hypothesis_from_another_environment(self):
        other = self.learning.propose_hypothesis("other-box", "The right control resets it.")
        with self.assertRaisesRegex(ValueError, "for this environment"):
            self.learning.propose_experiment(
                "unknown-box", {"state": "idle"}, "press-left", "wrong scope",
                {other.id: "reset"},
            )

    def test_state_mismatch_is_rejected(self):
        proposal = self.learning.propose_experiment(
            "unknown-box", {"lid": "closed"}, "press-left", "test",
            {self.h1.id: "opens"},
        )
        with self.assertRaisesRegex(ValueError, "does not match"):
            self.learning.record_result(
                proposal.id, "opens", source="observation",
                state_before={"lid": "already open"},
            )
        self.assertEqual(self.learning.observations(), ())

    def test_snapshot_round_trip_preserves_experiments_and_evidence(self):
        proposal = self.learning.propose_experiment(
            "unknown-box", {"state": "idle"}, "press-left", "test",
            {self.h1.id: "opens", self.h2.id: "lights"},
        )
        self.learning.record_result(proposal.id, "opens", source="observation")
        restored = ScientificLearningSystem.from_dict(self.learning.to_dict())
        self.assertEqual(len(restored.observations()), 1)
        self.assertEqual(len(restored.evaluations()), 1)
        self.assertEqual(restored.hypothesis(self.h1.id).status, HypothesisStatus.SUPPORTED)
        self.assertEqual(restored.hypothesis(self.h2.id).status, HypothesisStatus.CHALLENGED)

    def test_empty_predictions_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "at least one"):
            self.learning.propose_experiment(
                "unknown-box", {"state": "idle"}, "press", "empty", {}
            )


if __name__ == "__main__":
    unittest.main()
