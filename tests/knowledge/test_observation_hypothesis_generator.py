from __future__ import annotations

import unittest

from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.scientific_learning import ScientificLearningSystem
from eru.knowledge.core.observation_hypothesis_generator import (
    ObservationHypothesisGenerator,
)


class ObservationHypothesisGeneratorTests(unittest.TestCase):
    def _record(self, learning, state, outcome, label, *, environment="lab", action="activate"):
        placeholder = learning.propose_hypothesis(environment, f"record {label}")
        proposal = learning.propose_experiment(
            environment, state, action, f"trial {label}", {placeholder.id: outcome}
        )
        learning.record_result(
            proposal.id, outcome, source=label, state_before=state
        )

    def _report(self, name, expected, actual):
        passed = expected == actual
        print(
            f"\nSCIENTIFIC HYPOTHESIS TEST: {name}\n"
            f"  Expected: {expected}\n"
            f"  Actual:   {actual}\n"
            f"  Result:   {'PASS' if passed else 'FAIL'}"
        )
        self.assertEqual(actual, expected)

    def test_generates_multiple_outcome_candidates_and_challenge_evidence(self):
        learning = ScientificLearningSystem()
        for label, outcome in (
            ("a1", "warm"), ("a2", "warm"), ("a3", "warm"),
            ("a4", "cold"), ("a5", "cold"),
        ):
            self._record(learning, {"dial": "high", "room": "north"}, outcome, label)

        report = ObservationHypothesisGenerator(learning).generate(
            environment_id="lab", action="activate"
        )
        high_dial = [
            item for item in report.candidates
            if dict(item.condition) == {"dial": "high"}
        ]
        actual = sorted(
            (item.outcome, item.support_count, item.challenge_count,
             item.hypothesis.status.value)
            for item in high_dial
        )
        expected = [
            ("cold", 2, 3, "CHALLENGED"),
            ("warm", 3, 2, "CHALLENGED"),
        ]
        self._report("conflicting observations retain competing explanations",
                     expected, actual)

    def test_discovers_compact_condition_and_omits_irrelevant_property(self):
        learning = ScientificLearningSystem()
        trials = (
            ({"cover": "open", "lamp": "old"}, "glow"),
            ({"cover": "open", "lamp": "new"}, "glow"),
            ({"cover": "closed", "lamp": "old"}, "dark"),
            ({"cover": "closed", "lamp": "new"}, "dark"),
        )
        for index, (state, outcome) in enumerate(trials):
            self._record(learning, state, outcome, f"compact-{index}")

        report = ObservationHypothesisGenerator(learning).generate(
            environment_id="lab", action="activate"
        )
        actual = sorted(
            (
                (dict(item.condition), item.outcome)
                for item in report.candidates
                if len(item.condition) == 1
            ),
            key=lambda candidate: (tuple(sorted(candidate[0].items())), candidate[1]),
        )
        expected = [
            ({"cover": "closed"}, "dark"),
            ({"cover": "open"}, "glow"),
        ]
        self._report("minimal conditions are found from recorded variation",
                     expected, actual)

    def test_insufficient_repetitions_are_excluded(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"mode": "x"}, "one", "single")
        report = ObservationHypothesisGenerator(learning).generate(
            environment_id="lab", action="activate"
        )
        actual = (report.generated_count, len(report.excluded))
        self._report("one observation is not enough to propose a pattern",
                     (0, 1), actual)

    def test_isolates_environment_and_action(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"mode": "x"}, "red", "a")
        self._record(learning, {"mode": "x"}, "red", "b")
        self._record(learning, {"mode": "x"}, "blue", "other-action", action="wait")
        self._record(learning, {"mode": "x"}, "green", "other-env", environment="elsewhere")
        report = ObservationHypothesisGenerator(learning).generate(
            environment_id="lab", action="activate"
        )
        actual = (report.observations_considered,
                  sorted(item.outcome for item in report.candidates))
        self._report("only requested environment and action are analyzed",
                     (2, ["red"]), actual)

    def test_repeated_generation_reuses_hypothesis_and_evidence(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"mode": "x"}, "red", "a")
        self._record(learning, {"mode": "x"}, "red", "b")
        generator = ObservationHypothesisGenerator(learning)
        first = generator.generate(environment_id="lab", action="activate")
        second = generator.generate(environment_id="lab", action="activate")
        actual = (
            len(learning.hypotheses.all()),
            first.candidates[0].hypothesis.id == second.candidates[0].hypothesis.id,
            len(second.candidates[0].hypothesis.evidence),
        )
        self._report("generation is idempotent and does not duplicate evidence",
                     (3, True, 2), actual)


    def test_later_conflict_challenges_existing_candidate(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"mode": "quiet"}, "idle", "first")
        self._record(learning, {"mode": "quiet"}, "idle", "second")
        generator = ObservationHypothesisGenerator(learning)
        initial = generator.generate(environment_id="lab", action="activate")
        candidate = next(item for item in initial.candidates
                         if item.outcome == "idle")

        self._record(learning, {"mode": "quiet"}, "active", "later-conflict")
        revised = generator.generate(environment_id="lab", action="activate")
        updated = next(item for item in revised.candidates
                       if item.hypothesis.id == candidate.hypothesis.id)
        actual = (
            updated.support_count,
            updated.challenge_count,
            updated.hypothesis.status.value,
        )
        self._report("a later contradictory observation challenges the old candidate",
                     (2, 1, "CHALLENGED"), actual)

    def test_two_property_candidate_is_generated_when_needed(self):
        learning = ScientificLearningSystem()
        trials = (
            ({"a": "0", "b": "0"}, "left"),
            ({"a": "0", "b": "0"}, "left"),
            ({"a": "0", "b": "1"}, "right"),
            ({"a": "0", "b": "1"}, "right"),
            ({"a": "1", "b": "0"}, "right"),
            ({"a": "1", "b": "0"}, "right"),
            ({"a": "1", "b": "1"}, "left"),
            ({"a": "1", "b": "1"}, "left"),
        )
        for index, (state, outcome) in enumerate(trials):
            self._record(learning, state, outcome, f"two-property-{index}")

        report = ObservationHypothesisGenerator(
            learning, max_condition_count=2
        ).generate(environment_id="lab", action="activate")
        two_property = [
            item for item in report.candidates if len(item.condition) == 2
        ]
        actual = sorted(item.outcome for item in two_property)
        self._report("two-property combinations are searched when single properties do not explain the split",
                     ["left", "left", "right", "right"], actual)

    def test_explicit_learning_features_ignore_incidental_world_differences(self):
        import json

        learning = ScientificLearningSystem()
        for index, (player_x, target_x, object_id) in enumerate(
            ((8, 7, "block-10"), (31, 30, "block-99"))
        ):
            state = {
                "agent_x": str(player_x),
                "target_x": str(target_x),
                "target_object_id": object_id,
                "viewport": "different full map " + ("A" * (100 + index)),
                "learning_features": json.dumps({
                    "target_relation": "LEFT_OF_PLAYER",
                    "target_relative_x": "-1",
                    "target_relative_y": "0",
                    "target_tile": "T",
                }),
            }
            self._record(learning, state, "PLACED_WOOD", f"spatial-{index}")

        report = ObservationHypothesisGenerator(learning).generate(
            environment_id="lab", action="activate"
        )
        relation_candidate = next(
            item for item in report.candidates
            if dict(item.condition) == {"target_relation": "LEFT_OF_PLAYER"}
            and item.outcome == "PLACED_WOOD"
        )
        self.assertEqual(relation_candidate.support_count, 2)
        self.assertEqual(relation_candidate.challenge_count, 0)
        self.assertNotIn("agent_x", dict(relation_candidate.condition))
        self.assertNotIn("target_object_id", dict(relation_candidate.condition))

    def test_configuration_limits_are_validated(self):
        learning = ScientificLearningSystem()
        actual = []
        for kwargs in (
            {"minimum_support": 1},
            {"max_condition_count": 0},
        ):
            try:
                ObservationHypothesisGenerator(learning, **kwargs)
            except ValueError:
                actual.append("rejected")
            else:
                actual.append("accepted")
        self._report("unsafe search configuration is rejected",
                     ["rejected", "rejected"], actual)

    def test_adjudicated_hypothesis_is_not_revised_by_automatic_discovery(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"mode": "quiet"}, "idle", "first")
        self._record(learning, {"mode": "quiet"}, "idle", "second")
        generator = ObservationHypothesisGenerator(learning)
        initial = generator.generate(environment_id="lab", action="activate")
        hypothesis = initial.candidates[0].hypothesis
        learning.hypotheses.adjudicate(
            hypothesis.id, HypothesisStatus.CONFIRMED,
            reason="explicit human review",
        )
        self._record(learning, {"mode": "quiet"}, "active", "later-conflict")
        revised = generator.generate(environment_id="lab", action="activate")
        preserved = learning.hypothesis(hypothesis.id)
        actual = (
            preserved.status.value,
            len(preserved.evidence),
            any("adjudicated or terminal" in item.reason for item in revised.excluded),
        )
        self._report("automatic discovery preserves an explicit adjudication",
                     ("CONFIRMED", 2, True), actual)


if __name__ == "__main__":
    unittest.main(verbosity=2)
