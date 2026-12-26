from __future__ import annotations

import unittest

from eru.knowledge.core.initial_exploration_policy import (
    InitialExplorationPolicy,
)


class InitialExplorationPolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = InitialExplorationPolicy()

    def test_round_robin_schedule_covers_supplied_pairs(self):
        plan = self.policy.plan(
            candidate_states=(
                {"surface": "rough"},
                {"surface": "smooth"},
            ),
            candidate_actions=("sample", "tap"),
            repetitions_per_pair=2,
        )
        self.assertEqual(len(plan), 8)
        self.assertEqual(
            [
                (dict(item.state_before)["surface"], item.action, item.repetition)
                for item in plan
            ],
            [
                ("rough", "sample", 1),
                ("rough", "tap", 1),
                ("smooth", "sample", 1),
                ("smooth", "tap", 1),
                ("rough", "sample", 2),
                ("rough", "tap", 2),
                ("smooth", "sample", 2),
                ("smooth", "tap", 2),
            ],
        )
        self.assertEqual([item.index for item in plan], list(range(8)))

    def test_budget_truncates_schedule_without_exceeding_limit(self):
        plan = self.policy.plan(
            candidate_states=({"mode": "a"}, {"mode": "b"}),
            candidate_actions=("press", "pull"),
            repetitions_per_pair=3,
            max_trials=5,
        )
        self.assertEqual(len(plan), 5)
        self.assertEqual(plan[-1].repetition, 2)

    def test_duplicate_states_and_actions_are_not_repeated(self):
        plan = self.policy.plan(
            candidate_states=(
                {"mode": "a", "level": "1"},
                {"level": "1", "mode": "a"},
            ),
            candidate_actions=("press", "press"),
        )
        self.assertEqual(len(plan), 2)
        self.assertEqual({item.action for item in plan}, {"press"})

    def test_empty_visible_state_is_valid(self):
        plan = self.policy.plan(
            candidate_states=({},),
            candidate_actions=("observe",),
            repetitions_per_pair=1,
        )
        self.assertEqual(plan[0].state_before, ())

    def test_invalid_or_unbounded_inputs_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "visible state"):
            self.policy.plan(candidate_states=(), candidate_actions=("sample",))
        with self.assertRaisesRegex(ValueError, "candidate action"):
            self.policy.plan(candidate_states=({},), candidate_actions=())
        with self.assertRaisesRegex(ValueError, "positive integer"):
            self.policy.plan(
                candidate_states=({},),
                candidate_actions=("sample",),
                repetitions_per_pair=0,
            )
        with self.assertRaisesRegex(ValueError, "positive integer"):
            self.policy.plan(
                candidate_states=({},),
                candidate_actions=("sample",),
                max_trials=0,
            )
        with self.assertRaises(ValueError):
            self.policy.plan(
                candidate_states=({"bad": ""},),
                candidate_actions=("sample",),
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
