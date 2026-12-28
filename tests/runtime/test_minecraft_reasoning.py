from __future__ import annotations

import unittest

from eru.knowledge.core.planning import ActionSchema, PlanningPattern
from eru.knowledge.core.semantic_core import EvidenceOrigin, EvidenceStance
from eru.runtime.minecraft_agent import MinecraftRawSnapshot
from eru.runtime.minecraft_reasoning import MinecraftReasoningSession


def payload(
    *,
    time: int = 1000,
    position: tuple[float, float, float] = (0.2, 64.0, 0.2),
) -> dict[str, object]:
    return {
        "time": time,
        "player": {
            "pos": list(position),
            "dimension": "minecraft:overworld",
            "biome": "minecraft:plains",
            "health": 20,
            "hunger": 18,
            "armor": 4,
            "xp_level": 3,
        },
        "blocks": [
            {"pos": [1, 64, 0], "id": "minecraft:stone", "state": {}},
        ],
        "entities": [
            {
                "pos": [2.5, 64.0, 0.5],
                "uuid": "00000000-0000-0000-0000-000000000001",
                "id": "minecraft:zombie",
            }
        ],
        "screen": None,
        "chat": [],
    }


class MinecraftReasoningSessionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.session = MinecraftReasoningSession()
        self.snapshot = MinecraftRawSnapshot.parse(payload())
        self.observation = self.session.observe(self.snapshot)

    def test_observation_creates_snapshot_scoped_evidence(self) -> None:
        self.assertIn(
            "(MINECRAFT_PLAYER PLAYER_AT MC_POS_XP0_YP64_ZP0)",
            self.observation.fact_strings,
        )
        self.assertIn(
            "(BLOCK_MINECRAFT_STONE BLOCK_AT MC_POS_XP1_YP64_ZP0)",
            self.observation.fact_strings,
        )
        self.assertIn(
            "(MINECRAFT_PLAYER PLAYER_IN_BIOME BIOME_MINECRAFT_PLAINS)",
            self.observation.fact_strings,
        )

        triples = [
            item for item in self.session.reasoner.triples()
            if item.context == self.observation.context
        ]
        self.assertGreaterEqual(len(triples), 8)
        for triple in triples:
            evidence = self.session.reasoner.core.evidence_for(triple.id)
            self.assertTrue(evidence)
            self.assertTrue(
                all(item.stance is EvidenceStance.SUPPORTS for item in evidence)
            )
            self.assertTrue(
                all(item.origin is EvidenceOrigin.OBSERVATION for item in evidence)
            )

    def test_goal_planner_uses_current_observation_and_explains_plan(self) -> None:
        start = PlanningPattern(
            "PLAYER_AT",
            (
                ("SUBJECT", "MINECRAFT_PLAYER"),
                ("OBJECT", "MC_POS_XP0_YP64_ZP0"),
            ),
        )
        destination = PlanningPattern(
            "PLAYER_AT",
            (
                ("SUBJECT", "MINECRAFT_PLAYER"),
                ("OBJECT", "MC_POS_XP1_YP64_ZP0"),
            ),
        )
        action = ActionSchema(
            "STEP_EAST",
            (start,),
            (destination,),
            (start,),
            0.5,
        )
        proposal = self.session.plan(
            "(MINECRAFT_PLAYER PLAYER_AT MC_POS_XP1_YP64_ZP0)",
            (action,),
        )
        self.assertTrue(proposal.result.found)
        self.assertEqual(len(proposal.result.steps), 1)
        self.assertEqual(proposal.result.steps[0].action, "STEP_EAST")
        explanation = self.session.explain(proposal)
        self.assertTrue(any("STEP_EAST" in line for line in explanation))
        self.assertTrue(any("proposal" in line.lower() for line in explanation))

    def test_new_sample_prevents_planning_from_stale_player_position(self) -> None:
        start = PlanningPattern(
            "PLAYER_AT",
            (
                ("SUBJECT", "MINECRAFT_PLAYER"),
                ("OBJECT", "MC_POS_XP0_YP64_ZP0"),
            ),
        )
        destination = PlanningPattern(
            "PLAYER_AT",
            (
                ("SUBJECT", "MINECRAFT_PLAYER"),
                ("OBJECT", "MC_POS_XP1_YP64_ZP0"),
            ),
        )
        action = ActionSchema("STEP_EAST", (start,), (destination,), (start,))
        self.session.observe(
            MinecraftRawSnapshot.parse(
                payload(time=1250, position=(5.2, 64.0, 0.2))
            )
        )
        proposal = self.session.plan(
            "(MINECRAFT_PLAYER PLAYER_AT MC_POS_XP1_YP64_ZP0)",
            (action,),
        )
        self.assertFalse(proposal.result.found)
        self.assertEqual(proposal.result.stop_reason, "no_plan")

    def test_already_satisfied_goal_returns_empty_plan(self) -> None:
        proposal = self.session.plan(
            "(MINECRAFT_PLAYER PLAYER_AT MC_POS_XP0_YP64_ZP0)",
            (),
        )
        self.assertTrue(proposal.result.found)
        self.assertEqual(proposal.result.steps, ())
        self.assertEqual(proposal.result.total_cost, 0.0)

    def test_plan_requires_an_observation(self) -> None:
        empty = MinecraftReasoningSession()
        with self.assertRaisesRegex(RuntimeError, "no Minecraft telemetry"):
            empty.plan("(MINECRAFT_PLAYER PLAYER_AT MC_POS_XP0_YP64_ZP0)", ())


if __name__ == "__main__":
    unittest.main()
