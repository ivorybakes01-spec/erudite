from __future__ import annotations

import unittest

from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.relational_rule_discoverer import RelationalRuleDiscoverer
from eru.knowledge.core.scientific_learning import ScientificLearningSystem


class RelationalRuleDiscovererTests(unittest.TestCase):
    def _record(self, learning, state, outcome, source, *, action="inspect", env="lab"):
        learning.record_observation(env, state, action, outcome, source=source)

    def test_discovers_same_equality_rule_across_different_values_and_irrelevant_fields(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"clue": "1", "hidden_sources": "1", "board_x": "4"}, "MINE", "a")
        self._record(learning, {"clue": "2", "hidden_sources": "2", "board_x": "9"}, "MINE", "b")
        self._record(learning, {"clue": "3", "hidden_sources": "3", "board_x": "2"}, "MINE", "c")
        self._record(learning, {"clue": "1", "hidden_sources": "2", "board_x": "4"}, "SAFE", "d")
        report = RelationalRuleDiscoverer(learning).discover(environment_id="lab", action="inspect")
        candidate = next(
            item for item in report.candidates
            if item.expression.text == "clue == hidden_sources" and item.outcome == "MINE"
        )
        self.assertEqual(candidate.support_count, 3)
        self.assertEqual(candidate.challenge_count, 0)
        self.assertEqual(candidate.hypothesis.status, HypothesisStatus.SUPPORTED)

    def test_later_counterexample_challenges_existing_rule_without_erasing_observations(self):
        learning = ScientificLearningSystem()
        for index, value in enumerate(("1", "2")):
            self._record(learning, {"left": value, "right": value}, "A", f"support-{index}")
        discoverer = RelationalRuleDiscoverer(learning)
        initial = discoverer.discover(environment_id="lab", action="inspect")
        candidate = next(
            item for item in initial.candidates
            if item.expression.text == "left == right" and item.outcome == "A"
        )
        self._record(learning, {"left": "5", "right": "5"}, "B", "counterexample")
        revised = discoverer.discover(environment_id="lab", action="inspect")
        updated = next(item for item in revised.candidates if item.hypothesis.id == candidate.hypothesis.id)
        self.assertEqual((updated.support_count, updated.challenge_count), (2, 1))
        self.assertEqual(updated.hypothesis.status, HypothesisStatus.CHALLENGED)
        self.assertEqual(len(learning.observations()), 3)

    def test_discovers_three_term_arithmetic_relationship(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"a": "1", "b": "2", "total": "3"}, "MATCH", "one")
        self._record(learning, {"a": "4", "b": "5", "total": "9"}, "MATCH", "two")
        report = RelationalRuleDiscoverer(learning).discover(environment_id="lab", action="inspect")
        self.assertTrue(any(
            item.expression.text == "a + b == total" and item.outcome == "MATCH"
            for item in report.candidates
        ))

    def test_scopes_discovery_to_environment_and_action(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"a": "1", "b": "1"}, "A", "one")
        self._record(learning, {"a": "2", "b": "2"}, "A", "two")
        self._record(learning, {"a": "3", "b": "3"}, "A", "other-action", action="wait")
        self._record(learning, {"a": "4", "b": "4"}, "A", "other-env", env="elsewhere")
        report = RelationalRuleDiscoverer(learning).discover(environment_id="lab", action="inspect")
        self.assertEqual(report.observations_considered, 2)

    def test_candidate_exposes_plain_language_explanation_and_math_detail(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"signal": "1", "sources": "1"}, "A", "one")
        self._record(learning, {"signal": "4", "sources": "4"}, "A", "two")
        report = RelationalRuleDiscoverer(learning).discover(
            environment_id="lab", action="inspect"
        )
        candidate = next(
            item for item in report.candidates
            if item.expression.text == "signal == sources" and item.outcome == "A"
        )
        self.assertIn("signal and sources had the same value", candidate.plain_language_reasoning)
        self.assertIn("every example", candidate.plain_language_reasoning.lower())
        self.assertEqual(candidate.expression.text, "signal == sources")
        self.assertEqual(len(candidate.traces), 2)
        self.assertIn("signal = 1", candidate.traces[0].explanation)
        self.assertTrue(candidate.traces[0].supports_candidate)

    def test_candidate_explains_mixed_evidence_and_nonmatching_examples(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"left": "1", "right": "1"}, "RED", "one")
        self._record(learning, {"left": "2", "right": "2"}, "RED", "two")
        self._record(learning, {"left": "3", "right": "3"}, "BLUE", "three")
        self._record(learning, {"left": "4", "right": "5"}, "RED", "four")
        report = RelationalRuleDiscoverer(learning).discover(
            environment_id="lab", action="inspect"
        )
        candidate = next(
            item for item in report.candidates
            if item.expression.text == "left == right" and item.outcome == "RED"
        )
        self.assertEqual(candidate.assessment, "MIXED_EVIDENCE")
        self.assertEqual(candidate.nonmatching_observation_count, 1)
        self.assertIn("not reliable yet", candidate.plain_language_reasoning)
        self.assertIn("When this did not happen", candidate.plain_language_reasoning)

    def test_promising_candidate_compares_matching_and_nonmatching_examples(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"a": "1", "b": "2", "total": "3"}, "MATCH", "one")
        self._record(learning, {"a": "4", "b": "5", "total": "9"}, "MATCH", "two")
        self._record(learning, {"a": "2", "b": "4", "total": "9"}, "NO_MATCH", "three")
        report = RelationalRuleDiscoverer(learning).discover(
            environment_id="lab", action="inspect"
        )
        candidate = next(
            item for item in report.candidates
            if item.expression.text == "a + b == total" and item.outcome == "MATCH"
        )
        self.assertEqual(candidate.assessment, "PROMISING_IN_THIS_SAMPLE")
        self.assertIn("promising pattern", candidate.plain_language_reasoning)

    def test_discovers_ordering_relationship_with_different_values(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"left": "1", "right": "3"}, "LOW", "one")
        self._record(learning, {"left": "2", "right": "8"}, "LOW", "two")
        report = RelationalRuleDiscoverer(learning).discover(
            environment_id="lab", action="inspect"
        )
        self.assertTrue(any(
            item.expression.text == "left < right" and item.outcome == "LOW"
            for item in report.candidates
        ))

    def test_ignores_missing_and_non_numeric_properties_without_treating_them_as_zero(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"left": "1", "right": "1", "note": "unknown"}, "A", "one")
        self._record(learning, {"left": "2", "right": "2"}, "A", "two")
        report = RelationalRuleDiscoverer(learning).discover(
            environment_id="lab", action="inspect"
        )
        candidate = next(
            item for item in report.candidates
            if item.expression.text == "left == right" and item.outcome == "A"
        )
        self.assertEqual(candidate.support_count, 2)
        self.assertNotIn("note", candidate.expression.required_properties)
        self.assertEqual(candidate.evaluated_observation_count, 2)

    def test_discovers_subtraction_when_operand_order_differs_from_property_sort_order(self):
        learning = ScientificLearningSystem()
        self._record(learning, {"larger": "9", "smaller": "4", "difference": "5"}, "MATCH", "one")
        self._record(learning, {"larger": "15", "smaller": "6", "difference": "9"}, "MATCH", "two")
        report = RelationalRuleDiscoverer(learning).discover(
            environment_id="lab", action="inspect"
        )
        self.assertTrue(any(
            item.expression.text == "larger - smaller == difference"
            and item.outcome == "MATCH" for item in report.candidates
        ))


if __name__ == "__main__":
    unittest.main()
