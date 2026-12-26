from __future__ import annotations

import unittest

from eru.knowledge.core.operation_selection import OperationProposal
from eru.knowledge.core.world_task_evaluation import WorldTaskEvaluator
from eru.knowledge.core.world_task_generation import (
    WorldTask,
    WorldTaskKind,
    WorldTaskStatus,
)


def make_task(
    task_id: str,
    kind: WorldTaskKind,
    *,
    status: WorldTaskStatus = WorldTaskStatus.PROPOSED,
    step_budget: int = 3,
) -> WorldTask:
    common = {
        "id": task_id,
        "environment_id": "evaluation-world",
        "kind": kind,
        "status": status,
        "evidence_observation_ids": ("observation-1",),
        "step_budget": step_budget,
        "required_output": ("RESULT_OR_UNRESOLVED",),
    }
    if kind is WorldTaskKind.INVESTIGATE_CHANGE:
        common.update({
            "evidence_observation_ids": ("observation-1", "observation-2"),
            "state_key": "door",
            "previous_value": "closed",
            "current_value": "open",
        })
    elif kind is WorldTaskKind.OBSERVE_PROPERTY:
        common.update({
            "evidence_observation_ids": ("observation-1", "observation-2"),
            "target_entity_id": "entity-2",
            "property_name": "color",
            "reference_entity_id": "entity-1",
        })
    else:
        common["target_entity_id"] = "entity-1"
    return WorldTask(**common)


class WorldTaskEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.evaluator = WorldTaskEvaluator()

    def test_ranks_investigations_by_shared_transparent_utility(self):
        tasks = (
            make_task("identify", WorldTaskKind.IDENTIFY_ENTITY),
            make_task("classify", WorldTaskKind.CLASSIFY_ENTITY),
            make_task("change", WorldTaskKind.INVESTIGATE_CHANGE),
            make_task("property", WorldTaskKind.OBSERVE_PROPERTY),
        )
        report = self.evaluator.evaluate(tasks)
        self.assertEqual(
            [item.task_id for item in report.ranked],
            ["change", "property", "classify", "identify"],
        )
        self.assertEqual([item.rank for item in report.ranked], [1, 2, 3, 4])
        self.assertEqual(report.selected_task_id, "change")
        self.assertTrue(all(isinstance(item.proposal, OperationProposal) for item in report.ranked))

    def test_evaluation_exposes_each_scoring_factor_and_rationale(self):
        task = make_task("inspect", WorldTaskKind.OBSERVE_PROPERTY, step_budget=4)
        result = self.evaluator.evaluate((task,)).ranked[0]
        proposal = result.proposal
        self.assertEqual(proposal.expected_progress, 0.60)
        self.assertEqual(proposal.relevance, 0.80)
        self.assertEqual(proposal.risk, 0.10)
        self.assertAlmostEqual(proposal.cost, 0.425)
        self.assertIn("without transferring", proposal.rationale)
        self.assertIn("Evidence observations: 2", proposal.rationale)

    def test_only_proposed_tasks_are_ranked(self):
        proposed = make_task("new", WorldTaskKind.IDENTIFY_ENTITY)
        accepted = make_task(
            "accepted", WorldTaskKind.INVESTIGATE_CHANGE,
            status=WorldTaskStatus.ACCEPTED,
        )
        report = self.evaluator.evaluate((proposed, accepted))
        self.assertEqual(report.tasks_considered, 2)
        self.assertEqual(report.eligible_count, 1)
        self.assertEqual([item.task_id for item in report.ranked], ["new"])

    def test_max_tasks_bounds_returned_ranking_not_candidate_count(self):
        tasks = (
            make_task("a", WorldTaskKind.IDENTIFY_ENTITY),
            make_task("b", WorldTaskKind.CLASSIFY_ENTITY),
            make_task("c", WorldTaskKind.INVESTIGATE_CHANGE),
        )
        report = self.evaluator.evaluate(tasks, max_tasks=2)
        self.assertEqual(report.tasks_considered, 3)
        self.assertEqual(report.eligible_count, 3)
        self.assertEqual(len(report.ranked), 2)

    def test_evaluation_does_not_change_task_status(self):
        task = make_task("unchanged", WorldTaskKind.CLASSIFY_ENTITY)
        self.evaluator.evaluate((task,))
        self.assertIs(task.status, WorldTaskStatus.PROPOSED)

    def test_empty_or_ineligible_input_has_no_selected_task(self):
        self.assertIsNone(self.evaluator.evaluate(()).selected_task_id)
        accepted = make_task(
            "done-for-now", WorldTaskKind.IDENTIFY_ENTITY,
            status=WorldTaskStatus.ACCEPTED,
        )
        report = self.evaluator.evaluate((accepted,))
        self.assertEqual(report.ranked, ())
        self.assertIsNone(report.selected_task_id)

    def test_duplicate_task_ids_are_rejected(self):
        task = make_task("duplicate", WorldTaskKind.IDENTIFY_ENTITY)
        with self.assertRaises(ValueError):
            self.evaluator.evaluate((task, task))

    def test_invalid_limits_are_rejected(self):
        task = make_task("one", WorldTaskKind.IDENTIFY_ENTITY)
        for limit in (0, -1, True, 1.5):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    self.evaluator.evaluate((task,), max_tasks=limit)

    def test_non_tuple_input_is_rejected(self):
        task = make_task("one", WorldTaskKind.IDENTIFY_ENTITY)
        with self.assertRaises(TypeError):
            self.evaluator.evaluate([task])


if __name__ == "__main__":
    unittest.main()
