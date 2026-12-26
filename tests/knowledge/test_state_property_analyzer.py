from __future__ import annotations

import unittest

from eru.knowledge.core.scientific_learning import ScientificLearningSystem
from eru.knowledge.core.state_property_analyzer import (
    StatePropertyAnalyzer,
    StatePropertyStatus,
)


class StatePropertyAnalyzerTests(unittest.TestCase):
    def _record(self, learning, state, outcome, label):
        hypothesis = learning.propose_hypothesis("toy", f"placeholder {label}")
        proposal = learning.propose_experiment(
            "toy", state, "press", f"trial {label}", {hypothesis.id: outcome}
        )
        learning.record_result(proposal.id, outcome, source=label, state_before=state)

    def test_finds_property_with_disjoint_outcome_sets(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"switch": "off", "cover": "open"}, "light_on", "a")
        self._record(learning, {"switch": "off", "cover": "open"}, "light_on", "b")
        self._record(learning, {"switch": "off", "cover": "closed"}, "no_change", "c")
        self._record(learning, {"switch": "off", "cover": "closed"}, "no_change", "d")

        assessments = {
            item.property_name: item
            for item in StatePropertyAnalyzer(learning).analyze(
                environment_id="toy", action="press"
            )
        }
        self.assertEqual(
            assessments["cover"].status, StatePropertyStatus.DISCRIMINATING
        )
        self.assertEqual(
            assessments["switch"].status, StatePropertyStatus.INSUFFICIENT_VARIATION
        )
        self.assertIn("not evidence of causation", assessments["cover"].explanation)

    def test_reports_partial_discrimination_when_only_some_value_pairs_separate(self):
        learning = ScientificLearningSystem()
        trials = (
            ({"mode": "a"}, "red"),
            ({"mode": "a"}, "red"),
            ({"mode": "b"}, "blue"),
            ({"mode": "b"}, "blue"),
            ({"mode": "c"}, "red"),
            ({"mode": "c"}, "blue"),
        )
        for index, (state, outcome) in enumerate(trials):
            self._record(learning, state, outcome, str(index))

        result = StatePropertyAnalyzer(learning).analyze(
            environment_id="toy", action="press"
        )[0]
        self.assertEqual(result.property_name, "mode")
        self.assertEqual(
            result.status, StatePropertyStatus.PARTIALLY_DISCRIMINATING
        )

    def test_reports_no_discrimination_when_outcome_sets_overlap(self):
        learning = ScientificLearningSystem()
        trials = (
            ({"mode": "a"}, "red"),
            ({"mode": "a"}, "blue"),
            ({"mode": "b"}, "red"),
            ({"mode": "b"}, "blue"),
        )
        for index, (state, outcome) in enumerate(trials):
            self._record(learning, state, outcome, str(index))

        result = StatePropertyAnalyzer(learning).analyze(
            environment_id="toy", action="press"
        )[0]
        self.assertEqual(result.status, StatePropertyStatus.NOT_DISCRIMINATING)

    def test_missing_property_is_explicitly_profiled(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"mode": "a"}, "red", "a")
        self._record(learning, {"mode": "a"}, "red", "b")
        self._record(learning, {}, "blue", "c")
        self._record(learning, {}, "blue", "d")

        result = StatePropertyAnalyzer(learning).analyze(
            environment_id="toy", action="press"
        )[0]
        self.assertEqual(result.status, StatePropertyStatus.DISCRIMINATING)
        self.assertIn(None, result.values_observed)

    def test_ignores_other_actions_and_environments(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"mode": "a"}, "red", "a")
        self._record(learning, {"mode": "b"}, "blue", "b")
        other = learning.propose_hypothesis("other", "placeholder")
        proposal = learning.propose_experiment(
            "other", {"mode": "c"}, "press", "other env", {other.id: "green"}
        )
        learning.record_result(proposal.id, "green", source="other")
        result = StatePropertyAnalyzer(learning).analyze(
            environment_id="toy", action="press"
        )[0]
        self.assertEqual(result.status, StatePropertyStatus.DISCRIMINATING)


if __name__ == "__main__":
    unittest.main()
