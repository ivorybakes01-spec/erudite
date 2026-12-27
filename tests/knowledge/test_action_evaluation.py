from __future__ import annotations

import unittest

from eru.knowledge.core.action_evaluation import (
    ActionEvaluator,
    AssessmentBasis,
    AssessmentDirection,
    AssessmentMagnitude,
    ConfidenceLevel,
    DimensionAssessment,
    EvaluationDimension,
)


class ActionEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.evaluator = ActionEvaluator()

    def test_keeps_progress_information_risk_and_cost_independent(self):
        evaluation = self.evaluator.evaluate(
            "open-cell-A",
            "test-world",
            (
                DimensionAssessment(
                    EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.INCREASE,
                    AssessmentMagnitude.LOW,
                    AssessmentBasis.PREDICTED,
                    ConfidenceLevel.MODERATE,
                    ("hypothesis:progress-1",),
                    "The action may reveal a route toward the active goal.",
                ),
                DimensionAssessment(
                    EvaluationDimension.INFORMATION_GAIN,
                    AssessmentDirection.INCREASE,
                    AssessmentMagnitude.HIGH,
                    AssessmentBasis.PREDICTED,
                    ConfidenceLevel.HIGH,
                    ("hypothesis:information-2",),
                    "The result distinguishes several competing explanations.",
                ),
                DimensionAssessment(
                    EvaluationDimension.RISK,
                    AssessmentDirection.INCREASE,
                    AssessmentMagnitude.SEVERE,
                    AssessmentBasis.PREDICTED,
                    ConfidenceLevel.MODERATE,
                    ("risk-model:3",),
                    "The action may cause an unrecoverable task failure.",
                ),
                DimensionAssessment(
                    EvaluationDimension.COST,
                    AssessmentDirection.INCREASE,
                    AssessmentMagnitude.LOW,
                    AssessmentBasis.PREDICTED,
                    ConfidenceLevel.LOW,
                    ("cost-estimate:4",),
                    "The action consumes one limited attempt.",
                ),
            ),
            goal_id="complete-task",
        )

        self.assertEqual(
            evaluation.assessment_for(EvaluationDimension.GOAL_PROGRESS).magnitude,
            AssessmentMagnitude.LOW,
        )
        self.assertEqual(
            evaluation.assessment_for(EvaluationDimension.INFORMATION_GAIN).magnitude,
            AssessmentMagnitude.HIGH,
        )
        self.assertEqual(
            evaluation.assessment_for(EvaluationDimension.RISK).magnitude,
            AssessmentMagnitude.SEVERE,
        )
        self.assertEqual(
            evaluation.assessment_for(EvaluationDimension.COST).magnitude,
            AssessmentMagnitude.LOW,
        )
        self.assertFalse(hasattr(evaluation, "score"))
        self.assertFalse(hasattr(evaluation, "selected_action"))

    def test_unknown_is_explicit_and_not_treated_as_no_change(self):
        unknown = DimensionAssessment(
            EvaluationDimension.RISK,
            AssessmentDirection.UNKNOWN,
            AssessmentMagnitude.UNKNOWN,
            AssessmentBasis.UNKNOWN,
            ConfidenceLevel.UNKNOWN,
            (),
            "There is not enough evidence to assess this risk.",
        )

        evaluation = self.evaluator.evaluate(
            "candidate-action", "test-world", (unknown,)
        )

        self.assertEqual(
            evaluation.assessment_for(EvaluationDimension.RISK).direction,
            AssessmentDirection.UNKNOWN,
        )

    def test_observed_assessment_requires_evidence(self):
        with self.assertRaisesRegex(ValueError, "evidence identifier"):
            DimensionAssessment(
                EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE,
                AssessmentMagnitude.LOW,
                AssessmentBasis.OBSERVED,
                ConfidenceLevel.HIGH,
                (),
                "Progress was observed.",
            )

    def test_predicted_assessment_requires_explicit_confidence(self):
        with self.assertRaisesRegex(ValueError, "confidence"):
            DimensionAssessment(
                EvaluationDimension.RISK,
                AssessmentDirection.INCREASE,
                AssessmentMagnitude.MODERATE,
                AssessmentBasis.PREDICTED,
                ConfidenceLevel.UNKNOWN,
                ("hypothesis:risk",),
                "A provisional model predicts increased risk.",
            )

    def test_unknown_basis_cannot_smuggle_in_an_assessment(self):
        with self.assertRaisesRegex(ValueError, "unknown assessments"):
            DimensionAssessment(
                EvaluationDimension.COST,
                AssessmentDirection.NO_CHANGE,
                AssessmentMagnitude.NONE,
                AssessmentBasis.UNKNOWN,
                ConfidenceLevel.UNKNOWN,
                (),
                "No cost is known.",
            )

    def test_duplicate_dimensions_are_rejected(self):
        assessment = DimensionAssessment(
            EvaluationDimension.INFORMATION_GAIN,
            AssessmentDirection.INCREASE,
            AssessmentMagnitude.LOW,
            AssessmentBasis.OBSERVED,
            ConfidenceLevel.HIGH,
            ("observation:1",),
            "A new distinction was observed.",
        )
        with self.assertRaisesRegex(ValueError, "only once"):
            self.evaluator.evaluate(
                "action", "test-world", (assessment, assessment)
            )

    def test_goal_context_is_optional_but_never_invented(self):
        evaluation = self.evaluator.evaluate(
            "observe", "test-world",
            (
                DimensionAssessment(
                    EvaluationDimension.INFORMATION_GAIN,
                    AssessmentDirection.INCREASE,
                    AssessmentMagnitude.MODERATE,
                    AssessmentBasis.OBSERVED,
                    ConfidenceLevel.HIGH,
                    ("observation:2",),
                    "The observation resolved one unknown property.",
                ),
            ),
        )

        self.assertIsNone(evaluation.goal_id)


if __name__ == "__main__":
    unittest.main(verbosity=2)
