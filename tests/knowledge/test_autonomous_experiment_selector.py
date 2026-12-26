from __future__ import annotations

import unittest

from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.scientific_learning import ScientificLearningSystem
from eru.knowledge.core.autonomous_experiment_selector import (
    AutonomousExperimentSelector,
)


class AutonomousExperimentSelectorTests(unittest.TestCase):
    def _record(self, learning, outcome, label, state=None):
        state = state or {"mode": "same"}
        placeholder = learning.propose_hypothesis("lab", f"placeholder {label}")
        proposal = learning.propose_experiment(
            "lab", state, "activate", f"record {label}",
            {placeholder.id: outcome},
        )
        learning.record_result(
            proposal.id, outcome, source=label, state_before=state
        )

    def test_selects_probe_where_competing_models_disagree(self):
        learning = ScientificLearningSystem()
        for index, outcome in enumerate(("warm", "warm", "cold", "cold")):
            self._record(learning, outcome, f"trial-{index}")
        report = AutonomousExperimentSelector(learning).select(
            environment_id="lab",
            candidate_states=({"mode": "same"},),
            actions=("activate",),
        )
        self.assertEqual(report.models_considered, 2)
        self.assertEqual(report.probes_considered, 1)
        self.assertEqual(report.selected_count, 1)
        selected = report.selected[0]
        self.assertEqual(selected.discrimination.distinct_predicted_outcomes, 2)
        self.assertEqual(
            {item.expected_outcome for item in selected.proposal.predictions},
            {"warm", "cold"},
        )
        self.assertIn("challenge alternatives", selected.proposal.purpose)
        print(
            "\nAUTONOMOUS EXPERIMENT SELECTION AE01\n"
            "GIVEN: Four observations under the same state/action: "
            "warm, warm, cold, cold.\n"
            "EXPECTED: Preserve both explanations and propose a test where "
            "their predictions differ.\n"
            f"ACTUAL: {selected.discrimination.hypotheses_tested} hypotheses "
            f"predict {selected.discrimination.distinct_predicted_outcomes} "
            "distinct outcomes.\n"
            "RESULT: PASS"
        )


    def test_uses_competing_observation_candidates_missing_from_symbolic_models(self):
        learning = ScientificLearningSystem()
        trials = (
            ({"mode": "x", "noise": "a"}, "warm"),
            ({"mode": "x", "noise": "b"}, "warm"),
            ({"mode": "x", "noise": "c"}, "cold"),
            ({"mode": "x", "noise": "d"}, "cold"),
        )
        for index, (state, outcome) in enumerate(trials):
            self._record(learning, outcome, f"observation-pattern-{index}", state)

        # The symbolic modeler has no clean conditional winner, no repeated
        # exact state, and no action-only plurality (the outcomes are tied).
        from eru.knowledge.core.symbolic_action_outcome_models import (
            SymbolicActionOutcomeModeler,
        )
        self.assertEqual(SymbolicActionOutcomeModeler(learning).generate(), ())

        report = AutonomousExperimentSelector(learning).select(
            environment_id="lab",
            candidate_states=({"mode": "x", "noise": "unseen"},),
            actions=("activate",),
        )
        self.assertEqual(report.selected_count, 1)
        proposal = report.selected[0].proposal
        actual = sorted(item.expected_outcome for item in proposal.predictions)
        self.assertEqual(actual, ["cold", "warm"])
        self.assertTrue(all(
            learning.hypothesis(item.hypothesis_id).status
            in {HypothesisStatus.SUPPORTED, HypothesisStatus.CHALLENGED}
            for item in proposal.predictions
        ))
        print(
            "\\nOBSERVATION-DRIVEN EXPERIMENT SELECTION AE02\\n"
            "GIVEN: Four distinct starting states share mode=x; two yield "
            "warm and two yield cold.\\n"
            "EXPECTED: Use both observation-derived candidates to propose a "
            "probe, even though the symbolic modeler emits no models.\\n"
            f"ACTUAL: {len(proposal.predictions)} provisional hypotheses "
            f"predict {actual}; selected state={dict(proposal.state_before)!r}.\\n"
            "BOUNDARY: Predictions apply only to the recorded condition "
            "and action; no truth promotion or execution occurs.\\n"
            "RESULT: PASS"
        )

    def test_observation_candidates_do_not_predict_for_unmatched_conditions(self):
        learning = ScientificLearningSystem()
        for index, noise in enumerate(("a", "b", "c", "d")):
            outcome = "warm" if index < 2 else "cold"
            self._record(
                learning, outcome, f"unmatched-{index}",
                {"mode": "x", "noise": noise},
            )
        report = AutonomousExperimentSelector(learning).select(
            environment_id="lab",
            candidate_states=({"mode": "other", "noise": "unseen"},),
            actions=("activate",),
        )
        self.assertEqual(report.selected, ())

    def test_adjudicated_observation_candidate_is_not_used_for_selection(self):
        learning = ScientificLearningSystem()
        for index, noise in enumerate(("a", "b", "c", "d")):
            outcome = "warm" if index < 2 else "cold"
            self._record(
                learning, outcome, f"terminal-{index}",
                {"mode": "x", "noise": noise},
            )
        from eru.knowledge.core.observation_hypothesis_generator import (
            ObservationHypothesisGenerator,
        )
        generated = ObservationHypothesisGenerator(learning).generate(
            environment_id="lab", action="activate"
        )
        target = next(item.hypothesis for item in generated.candidates
                      if item.condition == (("mode", "x"),))
        learning.hypotheses.adjudicate(
            target.id, HypothesisStatus.REJECTED,
            reason="explicit human review",
        )
        report = AutonomousExperimentSelector(learning).select(
            environment_id="lab",
            candidate_states=({"mode": "x", "noise": "unseen"},),
            actions=("activate",),
        )
        self.assertEqual(report.selected, ())

    def test_no_probe_when_models_do_not_disagree(self):
        learning = ScientificLearningSystem()
        self._record(learning, "warm", "a")
        self._record(learning, "warm", "b")
        report = AutonomousExperimentSelector(learning).select(
            environment_id="lab",
            candidate_states=({"mode": "same"},),
            actions=("activate",),
        )
        self.assertEqual(report.selected, ())

    def test_selector_is_idempotent_for_pending_proposals(self):
        learning = ScientificLearningSystem()
        for index, outcome in enumerate(("warm", "warm", "cold", "cold")):
            self._record(learning, outcome, f"trial-{index}")
        selector = AutonomousExperimentSelector(learning)
        kwargs = {
            "environment_id": "lab",
            "candidate_states": ({"mode": "same"},),
            "actions": ("activate",),
        }
        first = selector.select(**kwargs)
        second = selector.select(**kwargs)
        self.assertEqual(first.selected_count, 1)
        self.assertEqual(second.selected_count, 0)
        self.assertEqual(len(learning.proposals()), 5)

    def test_result_updates_competing_hypotheses(self):
        learning = ScientificLearningSystem()
        for index, outcome in enumerate(("warm", "warm", "cold", "cold")):
            self._record(learning, outcome, f"trial-{index}")
        report = AutonomousExperimentSelector(learning).select(
            environment_id="lab",
            candidate_states=({"mode": "same"},),
            actions=("activate",),
        )
        proposal = report.selected[0].proposal
        evaluation = learning.record_result(
            proposal.id, "warm", source="controlled follow-up",
            state_before={"mode": "same"},
        )
        stances = {item.expected_outcome: item.stance.value
                   for item in evaluation.predictions}
        self.assertEqual(stances, {"warm": "SUPPORTS", "cold": "CHALLENGES"})
        # Both candidates already had contrary historical observations, so
        # the new result must not erase that challenge history.
        for item in evaluation.predictions:
            hypothesis = learning.hypothesis(item.hypothesis_id)
            self.assertEqual(hypothesis.status, HypothesisStatus.CHALLENGED)
            self.assertEqual(len(hypothesis.evidence), 5)

    def test_max_experiments_limits_created_proposals(self):
        learning = ScientificLearningSystem()
        for index, (state, outcome) in enumerate((
            ({"mode": "a"}, "warm"), ({"mode": "a"}, "warm"),
            ({"mode": "a"}, "cold"), ({"mode": "a"}, "cold"),
            ({"mode": "b"}, "bright"), ({"mode": "b"}, "bright"),
            ({"mode": "b"}, "dark"), ({"mode": "b"}, "dark"),
        )):
            self._record(learning, outcome, f"limited-{index}", state)
        before = len(learning.proposals())
        report = AutonomousExperimentSelector(learning).select(
            environment_id="lab",
            candidate_states=({"mode": "a"}, {"mode": "b"}),
            actions=("activate",),
            max_experiments=1,
        )
        self.assertEqual(report.selected_count, 1)
        self.assertEqual(len(learning.proposals()) - before, 1)

    def test_rejects_invalid_limits_and_empty_actions(self):
        learning = ScientificLearningSystem()
        with self.assertRaises(ValueError):
            AutonomousExperimentSelector(learning, max_condition_count=0)
        selector = AutonomousExperimentSelector(learning)
        with self.assertRaises(ValueError):
            selector.select(
                environment_id="lab", candidate_states=({"x": "y"},),
                actions=(), 
            )
        with self.assertRaises(ValueError):
            selector.select(
                environment_id="lab", candidate_states=({"x": "y"},),
                actions=("activate",), max_experiments=0,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
