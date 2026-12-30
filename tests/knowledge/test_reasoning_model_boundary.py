from __future__ import annotations

import unittest
from typing import get_type_hints

from eru.knowledge.core.operation_selection import OperationProposal
from eru.knowledge.core.reasoning_controller import (
    GoalAssessment,
    ReasoningAdequacyReview,
    ReasoningAdequacyStatus,
    ReasoningReport,
    ReasoningState,
    ReasoningStatus,
    ReasoningTask,
    StopReason,
)
from eru.knowledge.core.reasoning_models import (
    GoalAssessment as ModelGoalAssessment,
    ReasoningAdequacyReview as ModelReasoningAdequacyReview,
    ReasoningAdequacyStatus as ModelReasoningAdequacyStatus,
    ReasoningReport as ModelReasoningReport,
    ReasoningState as ModelReasoningState,
    ReasoningStatus as ModelReasoningStatus,
    ReasoningTask as ModelReasoningTask,
    StopReason as ModelStopReason,
)


class ReasoningModelBoundaryTests(unittest.TestCase):
    def test_controller_preserves_legacy_model_import_identity(self) -> None:
        pairs = (
            (GoalAssessment, ModelGoalAssessment),
            (ReasoningAdequacyReview, ModelReasoningAdequacyReview),
            (ReasoningAdequacyStatus, ModelReasoningAdequacyStatus),
            (ReasoningReport, ModelReasoningReport),
            (ReasoningState, ModelReasoningState),
            (ReasoningStatus, ModelReasoningStatus),
            (ReasoningTask, ModelReasoningTask),
            (StopReason, ModelStopReason),
        )
        for public_name, model_name in pairs:
            with self.subTest(name=public_name.__name__):
                self.assertIs(public_name, model_name)

    def test_public_model_annotations_remain_resolvable(self) -> None:
        from eru.knowledge.core.reasoning_models import ReasoningOperation

        task_hints = get_type_hints(ReasoningTask)
        self.assertIn("query_patterns", task_hints)
        operation_hints = get_type_hints(ReasoningOperation.propose)
        self.assertEqual(operation_hints["return"], OperationProposal | None)

    def test_reasoning_task_validation_is_unchanged(self) -> None:
        task = ReasoningTask(
            objective="inspect the supplied goal",
            goal_ids=("goal-1",),
            context=None,
        )
        self.assertEqual(task.goal_ids, ("goal-1",))
        with self.assertRaises(ValueError):
            ReasoningTask(objective=" ", goal_ids=("goal-1",), context=None)

    def test_adequacy_review_retains_default_limitations(self) -> None:
        review = ReasoningAdequacyReview(
            status=ReasoningAdequacyStatus.SEARCH_EXHAUSTED,
            resolved_goal_ids=(),
            unresolved_goal_ids=("goal-1",),
            unresolved_query_count=0,
            unresolved_query_descriptions=(),
            stop_reason=StopReason.NO_APPLICABLE_OPERATION,
        )
        self.assertEqual(len(review.limitations), 3)
        self.assertIn("No available operation", review.limitations[-1])


if __name__ == "__main__":
    unittest.main()
