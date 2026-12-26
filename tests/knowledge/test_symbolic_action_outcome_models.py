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

    def test_minimal_condition_model_omits_irrelevant_state_properties(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"switch": "off", "cover": "open"}, "light_on", "a")
        self._record(learning, {"switch": "off", "cover": "open"}, "light_on", "b")
        self._record(learning, {"switch": "off", "cover": "closed"}, "no_change", "c")
        self._record(learning, {"switch": "off", "cover": "closed"}, "no_change", "d")

        models = SymbolicActionOutcomeModeler(learning).generate()
        compact = [m for m in models if m.abstraction == "MINIMAL_CONDITION"]
        open_model = next(
            m for m in compact if dict(m.required_state).get("cover") == "open"
        )
        self.assertEqual(dict(open_model.required_state), {"cover": "open"})
        prediction = SymbolicPredictionEngine.predict(
            open_model, "toy", {"switch": "on", "cover": "open"}, "press"
        )
        self.assertEqual(prediction.outcome, "light_on")

    def test_two_property_condition_is_retained_when_no_single_property_separates(self):
        learning = ScientificLearningSystem()
        trials = (
            ({"switch": "off", "cover": "open", "temperature": "mild"}, "red"),
            ({"switch": "off", "cover": "open", "temperature": "mild"}, "red"),
            ({"switch": "off", "cover": "closed", "temperature": "mild"}, "blue"),
            ({"switch": "off", "cover": "closed", "temperature": "mild"}, "blue"),
            ({"switch": "on", "cover": "open", "temperature": "mild"}, "blue"),
            ({"switch": "on", "cover": "open", "temperature": "mild"}, "blue"),
            ({"switch": "on", "cover": "closed", "temperature": "mild"}, "red"),
            ({"switch": "on", "cover": "closed", "temperature": "mild"}, "red"),
        )
        for index, (state, outcome) in enumerate(trials):
            self._record(learning, state, outcome, f"pair-{index}")

        models = SymbolicActionOutcomeModeler(
            learning, max_condition_count=2
        ).generate()
        compact = [m for m in models if m.abstraction == "MINIMAL_CONDITION"]
        self.assertTrue(compact)
        self.assertTrue(all(len(m.required_state) == 2 for m in compact))
        self.assertEqual(
            {m.outcome for m in compact}, {"red", "blue"}
        )

    def test_condition_complexity_limit_is_validated(self):
        learning = ScientificLearningSystem()
        with self.assertRaises(ValueError):
            SymbolicActionOutcomeModeler(learning, max_condition_count=0)

    def test_new_conflicting_trial_challenges_existing_conditional_hypothesis(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"switch": "off", "cover": "open"}, "light_on", "a")
        self._record(learning, {"switch": "off", "cover": "open"}, "light_on", "b")

        initial_models = SymbolicActionOutcomeModeler(learning).generate()
        conditional = next(
            model for model in initial_models
            if model.abstraction == "MINIMAL_CONDITION"
            and dict(model.required_state) == {"cover": "open"}
        )
        original_hypothesis = learning.hypothesis(conditional.hypothesis_id)
        self.assertEqual(original_hypothesis.status.value, "SUPPORTED")

        placeholder = learning.propose_hypothesis("toy", "record conflicting trial")
        proposal = learning.propose_experiment(
            "toy", {"switch": "off", "cover": "open"}, "press",
            "conflicting trial", {placeholder.id: "no_change"},
        )
        evaluation = learning.record_result(
            proposal.id, "no_change", source="conflict",
            state_before={"switch": "off", "cover": "open"},
        )

        SymbolicActionOutcomeModeler(learning).generate()
        revised_hypothesis = learning.hypothesis(conditional.hypothesis_id)
        self.assertEqual(revised_hypothesis.status.value, "CHALLENGED")
        self.assertIn(
            f"observation:{evaluation.observation.id}",
            {item.evidence_id for item in revised_hypothesis.evidence
             if item.stance == "CHALLENGES"},
        )

    def test_new_conflicting_trial_challenges_existing_exact_state_hypothesis(self):
        learning = ScientificLearningSystem()
        state = {"switch": "off", "cover": "open"}
        self._record(learning, state, "light_on", "exact-a")
        self._record(learning, state, "light_on", "exact-b")

        initial_models = SymbolicActionOutcomeModeler(learning).generate()
        exact = next(
            model for model in initial_models
            if model.abstraction == "EXACT_STATE"
            and model.outcome == "light_on"
        )

        placeholder = learning.propose_hypothesis("toy", "record exact conflict")
        proposal = learning.propose_experiment(
            "toy", state, "press", "exact-state conflicting trial",
            {placeholder.id: "no_change"},
        )
        evaluation = learning.record_result(
            proposal.id, "no_change", source="exact-conflict", state_before=state,
        )
        SymbolicActionOutcomeModeler(learning).generate()

        hypothesis = learning.hypothesis(exact.hypothesis_id)
        self.assertEqual(hypothesis.status.value, "CHALLENGED")
        self.assertIn(
            f"observation:{evaluation.observation.id}",
            {item.evidence_id for item in hypothesis.evidence
             if item.stance == "CHALLENGES"},
        )

    def test_new_conflicting_trial_challenges_existing_action_only_hypothesis(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"room": "a"}, "light_on", "broad-a")
        self._record(learning, {"room": "b"}, "light_on", "broad-b")
        self._record(learning, {"room": "c"}, "light_on", "broad-c")
        self._record(learning, {"room": "d"}, "no_change", "broad-d")

        initial_models = SymbolicActionOutcomeModeler(learning).generate()
        broad = next(
            model for model in initial_models
            if model.abstraction == "ACTION_ONLY_PLURALITY"
        )

        self._record(learning, {"room": "e"}, "no_change", "broad-conflict")
        SymbolicActionOutcomeModeler(learning).generate()

        hypothesis = learning.hypothesis(broad.hypothesis_id)
        self.assertEqual(hypothesis.status.value, "CHALLENGED")
        self.assertTrue(any(
            item.stance == "CHALLENGES" for item in hypothesis.evidence
        ))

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
