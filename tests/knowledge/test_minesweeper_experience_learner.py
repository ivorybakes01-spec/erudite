import random
import unittest

from demos.minesweeper_web.learning import MinesweeperExperienceLearner
from eru.knowledge.core.world_context import WorldContextEngine
from eru.knowledge.core.world_model import WorldModel


class MinesweeperExperienceLearnerTests(unittest.TestCase):
    def test_repeated_mine_hit_pattern_causes_a_flag_not_another_reveal(self):
        learner = MinesweeperExperienceLearner()
        state = {"board": "1??|???"}

        learner.record_transition(state, "reveal:0:1", "MINE_HIT")
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")

        action, decision = learner.choose_action(
            state,
            (
                "reveal:0:1", "flag:0:1",
                "reveal:0:2", "flag:0:2",
            ),
            random.Random(4),
        )

        self.assertEqual(action, "flag:0:1")
        self.assertEqual(decision["history_action"], "LEARNED_MINE_FLAG")
        self.assertEqual(decision["learned_support"], 2)
        self.assertIn("not a proof", decision["reason"])

    def test_flag_is_kept_while_its_mine_hit_pattern_still_matches(self):
        learner = MinesweeperExperienceLearner()
        state = {"board": "1??|???"}
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")

        flagged_state = {"board": "1F?|???"}
        action, decision = learner.choose_action(
            flagged_state,
            ("unflag:0:1", "reveal:0:2", "flag:0:2"),
            random.Random(4),
        )

        self.assertNotEqual(action, "unflag:0:1")
        self.assertNotEqual(decision.get("history_action"), "LEARNED_FLAG_REVIEW")

    def test_flag_review_still_runs_when_no_hidden_reveal_actions_remain(self):
        learner = MinesweeperExperienceLearner()
        state = {"board": "1??|???"}
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")

        changed_state = {"board": "1F1|?2?"}
        action, decision = learner.choose_action(
            changed_state,
            ("unflag:0:1",),
            random.Random(4),
        )

        self.assertEqual(action, "unflag:0:1")
        self.assertEqual(decision["history_action"], "LEARNED_FLAG_REVIEW")

    def test_flag_is_reconsidered_when_visible_context_changes(self):
        learner = MinesweeperExperienceLearner()
        state = {"board": "1??|???"}
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")

        changed_state = {"board": "1F1|?2?"}
        action, decision = learner.choose_action(
            changed_state,
            ("unflag:0:1", "reveal:1:0", "flag:1:0"),
            random.Random(4),
        )

        self.assertEqual(action, "unflag:0:1")
        self.assertEqual(decision["history_action"], "LEARNED_FLAG_REVIEW")

    def test_decision_retains_world_context_as_separate_evidence(self):
        learner = MinesweeperExperienceLearner()
        world = WorldModel(learner.ENVIRONMENT_ID)
        observation, _ = world.observe(
            {"board": "1??|???"}, source="minesweeper:visible"
        )
        context = WorldContextEngine(world).build()

        action, decision = learner.choose_action(
            {"board": "1??|???"},
            ("reveal:0:1", "reveal:0:2"),
            random.Random(4),
            context=context,
        )

        self.assertIn(action, {"reveal:0:1", "reveal:0:2"})
        evidence = decision["world_context_evidence"]
        self.assertEqual(evidence["environment_id"], learner.ENVIRONMENT_ID)
        self.assertEqual(evidence["recent_observation_ids"], [observation.id])
        self.assertEqual(evidence["recent_actions"], [])
        self.assertIsInstance(evidence["changed_keys"], list)

    def test_discovery_is_cached_between_decisions_and_summaries(self):
        learner = MinesweeperExperienceLearner()
        state = {"board": "1??|???"}
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")

        learner.choose_action(
            state,
            ("reveal:0:1", "flag:0:1", "reveal:0:2", "flag:0:2"),
            random.Random(4),
        )
        summary = learner.public_summary()

        self.assertEqual(summary["mine_hit_observations"], 2)
        self.assertEqual(summary["safe_reveal_observations"], 0)
        self.assertEqual(summary["discovery_generation_calls"], 1)
        self.assertGreaterEqual(summary["discovery_cache_hits"], 1)

    def test_new_observation_invalidates_discovery_cache(self):
        learner = MinesweeperExperienceLearner()
        state = {"board": "1??|???"}
        learner.record_transition(state, "reveal:0:1", "MINE_HIT")
        learner.choose_action(
            state, ("reveal:0:1", "flag:0:1"), random.Random(4)
        )
        learner.record_transition(state, "reveal:0:2", "SAFE_REVEAL")
        summary = learner.public_summary()

        self.assertEqual(summary["observations"], 2)
        self.assertEqual(summary["discovery_generation_calls"], 2)
        self.assertEqual(summary["mine_hit_observations"], 1)
        self.assertEqual(summary["safe_reveal_observations"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
