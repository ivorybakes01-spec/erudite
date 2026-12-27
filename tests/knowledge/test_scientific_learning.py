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


    def test_observed_patterns_require_repeated_exact_trials(self):
        learning = ScientificLearningSystem()
        first = learning.record_observation(
            "room", {"door": "closed"}, "press-button", "door-open",
            source="visible trial 1",
        )
        self.assertEqual(learning.discover_observed_action_patterns(), ())
        second = learning.record_observation(
            "room", {"door": "closed"}, "press-button", "door-open",
            source="visible trial 2",
        )

        patterns = learning.discover_observed_action_patterns()
        self.assertEqual(len(patterns), 1)
        pattern = patterns[0]
        self.assertEqual(pattern.environment_id, "room")
        self.assertEqual(pattern.state_before, (("door", "closed"),))
        self.assertEqual(pattern.action, "press-button")
        self.assertEqual(pattern.observed_outcome, "door-open")
        self.assertEqual(
            set(pattern.supporting_observation_ids), {first.id, second.id}
        )
        self.assertEqual(pattern.challenging_observation_ids, ())
        self.assertEqual(pattern.hypothesis.status, HypothesisStatus.SUPPORTED)
        self.assertIn("was recorded with outcome", pattern.hypothesis.interpretation)

    def test_conflicting_outcomes_challenge_each_other(self):
        learning = ScientificLearningSystem()
        observations = []
        for index in range(2):
            observations.append(learning.record_observation(
                "room", {"door": "closed"}, "press-button", "door-open",
                source=f"open trial {index}",
            ))
        for index in range(2):
            observations.append(learning.record_observation(
                "room", {"door": "closed"}, "press-button", "light-on",
                source=f"light trial {index}",
            ))

        patterns = learning.discover_observed_action_patterns()
        self.assertEqual(
            {item.observed_outcome for item in patterns},
            {"door-open", "light-on"},
        )
        for pattern in patterns:
            self.assertEqual(len(pattern.supporting_observation_ids), 2)
            self.assertEqual(len(pattern.challenging_observation_ids), 2)
            self.assertEqual(pattern.hypothesis.status, HypothesisStatus.CHALLENGED)
        self.assertTrue(all(
            item.stance in {"SUPPORTS", "CHALLENGES"}
            for pattern in patterns for item in pattern.hypothesis.evidence
        ))

    def test_observation_patterns_do_not_mix_environments_or_starting_states(self):
        learning = ScientificLearningSystem()
        learning.record_observation(
            "room-a", {"door": "closed"}, "press-button", "door-open",
            source="a1",
        )
        learning.record_observation(
            "room-a", {"door": "open"}, "press-button", "door-open",
            source="a2",
        )
        learning.record_observation(
            "room-b", {"door": "closed"}, "press-button", "door-open",
            source="b1",
        )
        self.assertEqual(learning.discover_observed_action_patterns(), ())

    def test_observed_pattern_discovery_is_idempotent(self):
        learning = ScientificLearningSystem()
        for index in range(3):
            learning.record_observation(
                "room", {"switch": "up"}, "flip-switch", "lamp-on",
                source=f"trial-{index}",
            )
        first = learning.discover_observed_action_patterns()
        hypothesis_count = len(learning.hypotheses.all())
        evidence = first[0].hypothesis.evidence
        second = learning.discover_observed_action_patterns()
        self.assertEqual(len(second), 1)
        self.assertEqual(second[0].hypothesis.id, first[0].hypothesis.id)
        self.assertEqual(len(learning.hypotheses.all()), hypothesis_count)
        self.assertEqual(second[0].hypothesis.evidence, evidence)

    def test_conflicting_observed_patterns_propose_repeatable_discriminating_trial(self):
        learning = ScientificLearningSystem()
        for outcome in ("door-open", "light-on"):
            for index in range(2):
                learning.record_observation(
                    "room", {"door": "closed"}, "press-button", outcome,
                    source=f"{outcome}-{index}",
                )

        proposals = learning.propose_discriminating_experiments()
        self.assertEqual(len(proposals), 1)
        proposal = proposals[0]
        self.assertEqual(proposal.environment_id, "room")
        self.assertEqual(proposal.state_before, (("door", "closed"),))
        self.assertEqual(proposal.action, "press-button")
        self.assertEqual(
            {item.expected_outcome for item in proposal.predictions},
            {"door-open", "light-on"},
        )
        self.assertEqual(len(proposal.predictions), 2)
        repeated = learning.propose_discriminating_experiments()
        self.assertEqual(repeated, proposals)
        self.assertEqual(len(learning.proposals()), 1)
        self.assertFalse(proposal.is_evaluated)

    def test_discovered_patterns_and_discriminating_trials_survive_snapshot(self):
        learning = ScientificLearningSystem()
        for outcome in ("door-open", "light-on"):
            for index in range(2):
                learning.record_observation(
                    "room", {"door": "closed"}, "press-button", outcome,
                    source=f"{outcome}-{index}",
                )
        before_patterns = learning.discover_observed_action_patterns()
        before_proposals = learning.propose_discriminating_experiments()

        restored = ScientificLearningSystem.from_dict(learning.to_dict())
        after_patterns = restored.discover_observed_action_patterns()
        after_proposals = restored.propose_discriminating_experiments()
        self.assertEqual(
            {item.hypothesis.id for item in after_patterns},
            {item.hypothesis.id for item in before_patterns},
        )
        self.assertEqual(
            {item.id for item in after_proposals},
            {item.id for item in before_proposals},
        )

    def test_terminal_observed_pattern_hypothesis_is_not_recreated(self):
        learning = ScientificLearningSystem()
        for index in range(2):
            learning.record_observation(
                "room", {"switch": "down"}, "flip", "lamp-on",
                source=f"trial-{index}",
            )
        pattern = learning.discover_observed_action_patterns()[0]
        learning.hypotheses.adjudicate(
            pattern.hypothesis.id,
            HypothesisStatus.REJECTED,
            reason="Explicit review rejected this interpretation.",
        )
        self.assertEqual(learning.discover_observed_action_patterns(), ())
        self.assertEqual(len(learning.hypotheses.all()), 1)


if __name__ == "__main__":
    unittest.main()
