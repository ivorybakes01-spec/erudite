import unittest

from eru.knowledge.core.world_model import WorldModel
from eru.knowledge.core.world_task_cycle import WorldTaskCycle
from eru.knowledge.core.world_task_generation import WorldTaskStatus


class WorldTaskCycleTests(unittest.TestCase):
    def make_world(self):
        world = WorldModel("test-world")
        observation, _ = world.observe({"room": "A"}, source="test")
        world.register_entity(observation.id)
        return world

    def test_review_generates_and_ranks_without_accepting(self):
        world = self.make_world()
        cycle = WorldTaskCycle()

        report = cycle.review(world)

        self.assertEqual(len(report.newly_proposed), 1)
        self.assertEqual(report.selected_task_id, report.newly_proposed[0].id)
        self.assertEqual(
            report.newly_proposed[0].status, WorldTaskStatus.PROPOSED
        )
        self.assertEqual(cycle.tasks(), report.newly_proposed)

    def test_acceptance_is_an_explicit_separate_step(self):
        world = self.make_world()
        cycle = WorldTaskCycle()
        report = cycle.review(world)

        accepted = cycle.accept(report.selected_task_id)

        self.assertEqual(accepted.status, WorldTaskStatus.ACCEPTED)
        self.assertEqual(cycle.tasks()[0].status, WorldTaskStatus.ACCEPTED)

    def test_cannot_accept_before_review(self):
        cycle = WorldTaskCycle()
        with self.assertRaises(RuntimeError):
            cycle.accept("WORLD_TASK_1")

    def test_cannot_accept_task_outside_latest_ranked_review(self):
        cycle = WorldTaskCycle()
        cycle.review(self.make_world())

        with self.assertRaises(ValueError):
            cycle.accept("not-ranked")

    def test_review_is_idempotent_for_unchanged_world(self):
        world = self.make_world()
        cycle = WorldTaskCycle()

        first = cycle.review(world)
        second = cycle.review(world)

        self.assertEqual(len(first.newly_proposed), 1)
        self.assertEqual(second.newly_proposed, ())
        self.assertEqual(first.selected_task_id, second.selected_task_id)

    def test_rank_limit_is_forwarded(self):
        world = self.make_world()
        observation, _ = world.observe({"room": "B"}, source="test")
        cycle = WorldTaskCycle()

        report = cycle.review(world, max_ranked=1)

        self.assertLessEqual(len(report.evaluation.ranked), 1)
        self.assertEqual(report.evaluation.tasks_considered, 2)


if __name__ == "__main__":
    unittest.main()
