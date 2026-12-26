from __future__ import annotations

import unittest

from eru.knowledge.core.scientific_learning import ScientificLearningSystem
from eru.knowledge.core.symbolic_action_outcome_models import (
    DiscriminatingExperimentFinder,
    SymbolicActionOutcomeModeler,
    SymbolicPredictionEngine,
    UNKNOWN,
)


class SymbolicActionOutcomeModelTests(unittest.TestCase):
    def _record(self, learning, state, outcome, label):
        placeholder = learning.propose_hypothesis("toy", f"record {label}")
        proposal = learning.propose_experiment(
            "toy", state, "press", f"trial {label}", {placeholder.id: outcome}
        )
        learning.record_result(proposal.id, outcome, source=label, state_before=state)

    def test_competing_abstractions_disagree_on_observed_context(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"switch": "off", "cover": "open"}, "light_on", "a")
        self._record(learning, {"switch": "off", "cover": "open"}, "light_on", "b")
        self._record(learning, {"switch": "off", "cover": "open"}, "light_on", "b2")
        self._record(learning, {"switch": "off", "cover": "closed"}, "no_change", "c")
        self._record(learning, {"switch": "off", "cover": "closed"}, "no_change", "d")

        models = SymbolicActionOutcomeModeler(learning).generate()
        exact = [m for m in models if m.abstraction == "EXACT_STATE"]
        broad = [m for m in models if m.abstraction == "ACTION_ONLY_PLURALITY"]
        self.assertEqual(len(exact), 2)
        self.assertEqual(len(broad), 1)
        engine = SymbolicPredictionEngine()
        exact_prediction = next(
            engine.predict(m, "toy", {"switch": "off", "cover": "closed"}, "press")
            for m in exact if dict(m.required_state).get("cover") == "closed"
        )
        broad_prediction = engine.predict(
            broad[0], "toy", {"switch": "off", "cover": "closed"}, "press"
        )
        self.assertEqual(exact_prediction.outcome, "no_change")
        self.assertEqual(broad_prediction.outcome, "light_on")

    def test_unmatched_conditions_return_unknown_not_false(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"switch": "off"}, "light_on", "a")
        self._record(learning, {"switch": "off"}, "light_on", "b")
        model = SymbolicActionOutcomeModeler(learning).generate()[0]
        result = SymbolicPredictionEngine.predict(
            model, "toy", {"switch": "on"}, "press"
        )
        self.assertEqual(result.outcome, UNKNOWN)

    def test_finder_only_returns_concrete_disagreement(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"switch": "off", "cover": "open"}, "light_on", "a")
        self._record(learning, {"switch": "off", "cover": "open"}, "light_on", "b")
        self._record(learning, {"switch": "off", "cover": "open"}, "light_on", "b2")
        self._record(learning, {"switch": "off", "cover": "closed"}, "no_change", "c")
        self._record(learning, {"switch": "off", "cover": "closed"}, "no_change", "d")
        models = SymbolicActionOutcomeModeler(learning).generate()
        probes = DiscriminatingExperimentFinder().find(
            models, ({"switch": "off", "cover": "closed"},),
            ("press",), environment_id="toy",
        )
        self.assertEqual(len(probes), 1)
        self.assertEqual(set(probes[0].distinct_outcomes), {"light_on", "no_change"})

    def test_tied_action_outcomes_do_not_create_plurality_model(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"switch": "off", "cover": "open"}, "light_on", "a")
        self._record(learning, {"switch": "off", "cover": "open"}, "light_on", "b")
        self._record(learning, {"switch": "off", "cover": "closed"}, "no_change", "c")
        self._record(learning, {"switch": "off", "cover": "closed"}, "no_change", "d")

        models = SymbolicActionOutcomeModeler(learning).generate()
        self.assertFalse(any(m.abstraction == "ACTION_ONLY_PLURALITY" for m in models))

    def test_cross_environment_prediction_is_rejected(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"switch": "off"}, "light_on", "a")
        self._record(learning, {"switch": "off"}, "light_on", "b")
        model = SymbolicActionOutcomeModeler(learning).generate()[0]
        with self.assertRaises(ValueError):
            SymbolicPredictionEngine.predict(model, "other", {"switch": "off"}, "press")


if __name__ == "__main__":
    unittest.main()
