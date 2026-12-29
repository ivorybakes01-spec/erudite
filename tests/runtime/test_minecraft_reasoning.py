from __future__ import annotations

import unittest
import time

from eru.knowledge.core.planning import ActionSchema, PlanningPattern
from eru.knowledge.core.semantic_core import EvidenceOrigin, EvidenceStance
from eru.domains import DomainPackage
from eru.runtime.minecraft_agent import MinecraftActionBinding, MinecraftRawSnapshot
from eru.runtime.minecraft_navigation import MinecraftNavigationProfile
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

    def test_minecraft_domain_package_applies_its_explicit_rule(self) -> None:
        package = DomainPackage.load("domains/minecraft/domain.json")
        session = MinecraftReasoningSession(domain_package=package)
        observation = session.observe(MinecraftRawSnapshot.parse(payload()))
        inferred = [
            item for item in session.reasoner.query(supported_only=True)
            if item.predicate == "ENTITY_VISIBLE"
            and item.context == observation.context
        ]
        self.assertEqual(len(inferred), 1)
        self.assertTrue(session.reasoner.core.derivations_for(inferred[0].id))

        later = session.observe(MinecraftRawSnapshot.parse(payload(time=2000)))
        all_inferred = [
            item for item in session.reasoner.query(supported_only=True)
            if item.predicate == "ENTITY_VISIBLE"
            and item.context in {observation.context, later.context}
        ]
        self.assertEqual({item.context for item in all_inferred}, {
            observation.context, later.context
        })

    def test_observe_records_telemetry_freshness(self) -> None:
        session = MinecraftReasoningSession()
        session.observe(MinecraftRawSnapshot.parse(payload()))
        self.assertIsNotNone(session._latest_received_monotonic)
        first_received = session._latest_received_monotonic
        session.observe(MinecraftRawSnapshot.parse(payload(time=2000)))
        self.assertGreaterEqual(session._latest_received_monotonic, first_received)

    def test_deferred_reasoning_does_not_make_old_telemetry_look_fresh(self) -> None:
        session = MinecraftReasoningSession()
        first = MinecraftRawSnapshot.parse(payload())
        session.observe(first)
        session.note_telemetry_received()
        received_at = session._latest_received_monotonic
        session._latest_received_monotonic -= 3.0

        # A queued sample may be processed after it was received. Processing
        # must not reset the actual telemetry-arrival clock.
        session.observe(
            MinecraftRawSnapshot.parse(payload(time=2000)),
            update_telemetry_time=False,
        )
        self.assertLess(session._latest_received_monotonic, received_at)

    def test_note_telemetry_received_refreshes_before_reasoning_finishes(self) -> None:
        session = MinecraftReasoningSession()
        session.observe(MinecraftRawSnapshot.parse(payload()))
        session._latest_received_monotonic -= 3.0
        session.note_telemetry_received()
        self.assertLess(
            time.monotonic() - session._latest_received_monotonic,
            0.1,
        )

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

    def test_actual_fabric_field_names_are_mapped_for_hunger_and_xp(self) -> None:
        raw = payload()
        raw["player"]["food"] = 17
        raw["player"]["xpLevel"] = 9
        raw["player"].pop("hunger", None)
        raw["player"].pop("xp_level", None)
        session = MinecraftReasoningSession()
        observation = session.observe(MinecraftRawSnapshot.parse(raw))
        self.assertIn(
            "(MINECRAFT_PLAYER PLAYER_HUNGER_VALUE HUNGER_N_17)",
            observation.fact_strings,
        )
        self.assertIn(
            "(MINECRAFT_PLAYER PLAYER_XP_LEVEL XP_LEVEL_N_9)",
            observation.fact_strings,
        )

    def test_inventory_hotbar_and_effects_become_observation_facts(self) -> None:
        raw = payload()
        raw["player"]["inventory"] = [
            {"id": "minecraft:oak_log", "count": 4, "slot": 0},
            {"id": "minecraft:iron_pickaxe", "count": 1, "slot": 1},
            {"id": "minecraft:air", "count": "invalid", "slot": 2},
            {"id": "minecraft:diamond", "count": 3, "slot": -1},
        ]
        raw["player"]["selectedSlot"] = 1
        raw["player"]["effects"] = [{"id": "minecraft:speed"}]
        session = MinecraftReasoningSession(
            domain_package=DomainPackage.load("domains/minecraft/domain.json")
        )
        observation = session.observe(MinecraftRawSnapshot.parse(raw))
        self.assertIn(
            "(ITEM_STACK_N_0_MINECRAFT_OAK_LOG ITEM_STACK_TYPE ITEM_MINECRAFT_OAK_LOG)",
            observation.fact_strings,
        )
        self.assertIn(
            "(ITEM_STACK_N_0_MINECRAFT_OAK_LOG ITEM_STACK_COUNT COUNT_N_4)",
            observation.fact_strings,
        )
        self.assertIn(
            "(MINECRAFT_PLAYER PLAYER_SELECTED_HOTBAR_SLOT SLOT_N_1)",
            observation.fact_strings,
        )
        self.assertIn(
            "(MINECRAFT_PLAYER PLAYER_HAS_STATUS_EFFECT EFFECT_MINECRAFT_SPEED)",
            observation.fact_strings,
        )
        self.assertFalse(any("COUNT_INVALID" in fact for fact in observation.fact_strings))
        self.assertFalse(any("ITEM_MINECRAFT_DIAMOND" in fact for fact in observation.fact_strings))

    def test_session_navigation_uses_latest_snapshot_and_external_profile(self) -> None:
        blocks = []
        for x in range(-1, 4):
            for z in range(-1, 3):
                blocks.extend([
                    {"pos": [x, 63, z], "id": "minecraft:stone"},
                    {"pos": [x, 64, z], "id": "minecraft:air"},
                    {"pos": [x, 65, z], "id": "minecraft:air"},
                ])
        raw = payload()
        raw["blocks"] = blocks
        profile = MinecraftNavigationProfile(
            frozenset({"minecraft:air"}),
            frozenset({"minecraft:stone"}),
            frozenset({"minecraft:lava"}),
            frozenset({"minecraft:water"}),
        )
        session = MinecraftReasoningSession(navigation_profile=profile)
        session.observe(MinecraftRawSnapshot.parse(raw))
        route = session.navigate((2, 64, 1))
        self.assertEqual(route.status, "ROUTE_FOUND")
        self.assertEqual(route.path[0], (0, 64, 0))
        self.assertEqual(route.path[-1], (2, 64, 1))


    def _navigation_fixture(self, *, yaw=0.0, time=1000, position=(0.2, 64.0, 0.2)):
        raw = payload(time=time, position=position)
        raw["player"]["yaw"] = yaw
        # The general payload includes a zombie for perception tests. Keep
        # route-planning fixtures free of entities unless a test adds one.
        raw["entities"] = []
        blocks = []
        for x in range(-1, 4):
            for z in range(-1, 3):
                blocks.extend([
                    {"pos": [x, 63, z], "id": "minecraft:stone"},
                    {"pos": [x, 64, z], "id": "minecraft:air"},
                    {"pos": [x, 65, z], "id": "minecraft:air"},
                ])
        raw["blocks"] = blocks
        return MinecraftRawSnapshot.parse(raw)

    def test_navigation_step_proposal_uses_camera_yaw_and_is_bounded(self):
        profile = MinecraftNavigationProfile(
            frozenset({"minecraft:air"}),
            frozenset({"minecraft:stone"}),
            frozenset({"minecraft:lava"}),
            frozenset({"minecraft:water"}),
        )
        session = MinecraftReasoningSession(navigation_profile=profile)
        session.observe(self._navigation_fixture(yaw=45))
        proposal = session.propose_navigation_step((2, 64, 0))
        self.assertEqual(proposal.route.path[:2], ((0, 64, 0), (1, 64, 0)))
        self.assertEqual(proposal.keys, ("s", "a"))
        self.assertEqual(proposal.hold_seconds, 0.12)
        with self.assertRaisesRegex(ValueError, "at most 0.25"):
            session.propose_navigation_step((2, 64, 0), hold_seconds=0.5)

    def test_navigation_step_execution_requires_fresh_proposal_and_records_expected_position(self):
        class FakeRuntime:
            def __init__(self):
                from types import SimpleNamespace
                self.keyboard = SimpleNamespace(enabled=True)
                self.calls = []
            def execute_action(self, action_id, keys, hold_seconds, *, reason, expected_effects, delay_seconds=0.0, force_move=False):
                self.calls.append((action_id, keys, hold_seconds, reason, expected_effects, delay_seconds, force_move))
                return "COMPLETED_INPUT"

        profile = MinecraftNavigationProfile(
            frozenset({"minecraft:air"}),
            frozenset({"minecraft:stone"}),
            frozenset({"minecraft:lava"}),
            frozenset({"minecraft:water"}),
        )
        runtime = FakeRuntime()
        session = MinecraftReasoningSession(runtime=runtime, navigation_profile=profile)
        session.observe(self._navigation_fixture(yaw=0))
        proposal = session.propose_navigation_step((2, 64, 0))
        from dataclasses import replace
        forged = replace(proposal, hold_seconds=0.5)
        with self.assertRaisesRegex(ValueError, "at most 0.25"):
            session.execute_navigation_step(forged, reason="Test approval")
        result = session.execute_navigation_step(proposal, reason="Test approval")
        self.assertEqual(result.status, "COMPLETED_INPUT")
        self.assertEqual(runtime.calls[0][1], ("a",))
        self.assertEqual(runtime.calls[0][4], ("(MINECRAFT_PLAYER PLAYER_AT MC_POS_XP1_YP64_ZP0)",))
        self.assertEqual(session.assess_last_execution().status, "WAITING_FOR_NEW_OBSERVATION")
        with self.assertRaisesRegex(RuntimeError, "waiting for a fresh Minecraft telemetry sample"):
            session.propose_navigation_step((2, 64, 0))
        session.observe(
            self._navigation_fixture(
                yaw=0, time=1250, position=(1.2, 64.0, 0.2)
            )
        )
        replanned = session.propose_navigation_step((2, 64, 0))
        self.assertEqual(replanned.route.path[:2], ((1, 64, 0), (2, 64, 0)))
        self.assertEqual(
            session.assess_last_execution().status,
            "EXPECTED_EFFECTS_OBSERVED",
        )

    def test_failed_navigation_input_still_requires_reobservation(self):
        from types import SimpleNamespace
        class FailingRuntime:
            keyboard = SimpleNamespace(enabled=True)
            def execute_action(self, *args, **kwargs):
                raise RuntimeError("simulated input failure")
        profile = MinecraftNavigationProfile(
            frozenset({"minecraft:air"}),
            frozenset({"minecraft:stone"}),
            frozenset({"minecraft:lava"}),
            frozenset({"minecraft:water"}),
        )
        session = MinecraftReasoningSession(
            runtime=FailingRuntime(), navigation_profile=profile
        )
        session.observe(self._navigation_fixture())
        proposal = session.propose_navigation_step((2, 64, 0))
        with self.assertRaisesRegex(RuntimeError, "simulated input failure"):
            session.execute_navigation_step(proposal, reason="Test approval")
        with self.assertRaisesRegex(RuntimeError, "waiting for a fresh Minecraft telemetry sample"):
            session.propose_navigation_step((2, 64, 0))

    def test_navigation_step_refuses_stale_or_missing_orientation(self):
        class FakeRuntime:
            def __init__(self):
                from types import SimpleNamespace
                self.keyboard = SimpleNamespace(enabled=True)
            def execute_action(self, *args, **kwargs):
                raise AssertionError("stale proposal must not send keys")
        profile = MinecraftNavigationProfile(
            frozenset({"minecraft:air"}),
            frozenset({"minecraft:stone"}),
            frozenset({"minecraft:lava"}),
            frozenset({"minecraft:water"}),
        )
        session = MinecraftReasoningSession(runtime=FakeRuntime(), navigation_profile=profile)
        session.observe(self._navigation_fixture(yaw=0))
        proposal = session.propose_navigation_step((2, 64, 0))
        session.observe(self._navigation_fixture(yaw=90, time=1250))
        with self.assertRaisesRegex(ValueError, "stale observation"):
            session.execute_navigation_step(proposal, reason="Test approval")

        raw = self._navigation_fixture(yaw=0, time=1500).raw
        raw["player"].pop("yaw")
        session.observe(MinecraftRawSnapshot.parse(raw))
        with self.assertRaisesRegex(ValueError, "finite numeric"):
            session.propose_navigation_step((2, 64, 0))


    def test_navigation_execution_refuses_disabled_keyboard_even_with_runtime(self):
        class DisabledRuntime:
            class Keyboard:
                enabled = False
            keyboard = Keyboard()
            def execute_action(self, *args, **kwargs):
                raise AssertionError("disabled keyboard must never receive input")
        profile = MinecraftNavigationProfile(
            frozenset({"minecraft:air"}),
            frozenset({"minecraft:stone"}),
            frozenset({"minecraft:lava"}),
            frozenset({"minecraft:water"}),
        )
        session = MinecraftReasoningSession(
            runtime=DisabledRuntime(), navigation_profile=profile
        )
        session.observe(self._navigation_fixture())
        proposal = session.propose_navigation_step((2, 64, 0))
        with self.assertRaisesRegex(RuntimeError, "keyboard control is disabled"):
            session.execute_navigation_step(proposal, reason="Test approval")

    def test_navigation_step_requires_runtime_and_safe_route(self):
        profile = MinecraftNavigationProfile(
            frozenset({"minecraft:air"}),
            frozenset({"minecraft:stone"}),
            frozenset({"minecraft:lava"}),
            frozenset({"minecraft:water"}),
        )
        session = MinecraftReasoningSession(navigation_profile=profile)
        session.observe(self._navigation_fixture())
        proposal = session.propose_navigation_step((2, 64, 0))
        with self.assertRaisesRegex(RuntimeError, "requires a MinecraftAgentRuntime"):
            session.execute_navigation_step(proposal, reason="Test approval")
        with self.assertRaisesRegex(ValueError, "cannot propose movement"):
            session.propose_navigation_step((20, 64, 0))

    def test_navigation_requires_profile_and_observation(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "no Minecraft telemetry"):
            MinecraftReasoningSession().navigate((1, 64, 0))
        session = MinecraftReasoningSession()
        session.observe(MinecraftRawSnapshot.parse(payload()))
        with self.assertRaisesRegex(RuntimeError, "no Minecraft navigation profile"):
            session.navigate((1, 64, 0))

    def test_force_move_is_explicit_unverified_and_requires_new_sample(self):
        from types import SimpleNamespace

        class FakeRuntime:
            def __init__(self):
                self.keyboard = SimpleNamespace(enabled=True)
                self.calls = []
            def execute_action(self, action_id, keys, hold_seconds, *, reason, expected_effects, delay_seconds=0.0, force_move=False):
                self.calls.append((action_id, keys, hold_seconds, reason, expected_effects, delay_seconds, force_move))
                return "COMPLETED_INPUT"

        runtime = FakeRuntime()
        session = MinecraftReasoningSession(runtime=runtime)
        session.observe(MinecraftRawSnapshot.parse(payload()))
        proposal = session.propose_force_move(
            "forward", hold_seconds=12.5, delay_seconds=2.25
        )
        self.assertEqual(proposal.keys, ("w",))
        self.assertEqual(proposal.hold_seconds, 12.5)
        self.assertEqual(proposal.delay_seconds, 2.25)
        result = session.execute_force_move(
            proposal, reason="Explicit test approval"
        )
        self.assertEqual(result.action_name, "FORCE_MOVE")
        self.assertEqual(result.status, "COMPLETED_INPUT")
        self.assertEqual(runtime.calls[0][1], ("w",))
        self.assertEqual(runtime.calls[0][2], 12.5)
        self.assertEqual(runtime.calls[0][4], ())
        self.assertEqual(runtime.calls[0][5], 2.25)
        self.assertTrue(runtime.calls[0][6])
        self.assertIn("UNVERIFIED_MOVEMENT", runtime.calls[0][3])
        with self.assertRaisesRegex(RuntimeError, "fresh Minecraft telemetry"):
            session.propose_force_move("left")

        session.observe(MinecraftRawSnapshot.parse(payload(time=2000)))
        assessment = session.assess_last_execution()
        self.assertEqual(
            assessment.status, "NEW_OBSERVATION_RECEIVED_NO_MOVEMENT_GUARANTEE"
        )

    def test_force_move_retry_gate_uses_received_not_processed_samples(self):
        from types import SimpleNamespace

        class FakeRuntime:
            keyboard = SimpleNamespace(enabled=True)
            def execute_action(self, *args, **kwargs):
                return "COMPLETED_INPUT"

        session = MinecraftReasoningSession(runtime=FakeRuntime())
        session.observe(MinecraftRawSnapshot.parse(payload()))
        first = session.propose_force_move("forward")
        session.execute_force_move(first, reason="First approved move")

        # Simulate a fresh snapshot arriving while the reasoning worker is
        # still busy processing an earlier queued snapshot.
        session.note_telemetry_received()
        next_proposal = session.propose_force_move("left")
        self.assertEqual(next_proposal.direction, "left")

    def test_force_move_rejects_unsafe_directions_and_invalid_timing(self):
        session = MinecraftReasoningSession()
        session.observe(MinecraftRawSnapshot.parse(payload()))
        with self.assertRaisesRegex(ValueError, "direction must be"):
            session.propose_force_move("diagonal")
        with self.assertRaisesRegex(ValueError, "greater than 0"):
            session.propose_force_move("forward", hold_seconds=0)
        with self.assertRaisesRegex(ValueError, "delay"):
            session.propose_force_move("forward", delay_seconds=-1)
        with self.assertRaisesRegex(ValueError, "finite"):
            session.propose_force_move("forward", hold_seconds=float("inf"))

        class DisabledRuntime:
            keyboard = type("Keyboard", (), {"enabled": False})()
            def execute_action(self, *args, **kwargs):
                raise AssertionError("disabled keyboard must not receive input")

        disabled = MinecraftReasoningSession(runtime=DisabledRuntime())
        disabled.observe(MinecraftRawSnapshot.parse(payload()))
        proposal = disabled.propose_force_move("jump")
        with self.assertRaisesRegex(RuntimeError, "force move is disabled"):
            disabled.execute_force_move(proposal, reason="Test approval")

    def test_force_move_remains_valid_when_live_telemetry_advances_during_confirmation(self):
        class FakeRuntime:
            keyboard = type("Keyboard", (), {"enabled": True})()
            def __init__(self):
                self.calls = []
            def execute_action(self, action_id, keys, hold_seconds, **kwargs):
                self.calls.append((keys, hold_seconds, kwargs))
                return "COMPLETED_INPUT"

        runtime = FakeRuntime()
        session = MinecraftReasoningSession(runtime=runtime)
        session.observe(MinecraftRawSnapshot.parse(payload()))
        proposal = session.propose_force_move("right", hold_seconds=3.0)
        # The poller continues observing while the CLI waits for YES.
        session.observe(MinecraftRawSnapshot.parse(payload(time=2000, position=(4.2, 64.0, 0.2))))
        result = session.execute_force_move(proposal, reason="User approved force move")
        self.assertEqual(result.status, "COMPLETED_INPUT")
        self.assertEqual(runtime.calls[0][0], ("d",))
        self.assertEqual(runtime.calls[0][1], 3.0)
        self.assertTrue(runtime.calls[0][2]["force_move"])

    def test_force_move_rejects_when_telemetry_has_actually_stopped(self):
        class FakeRuntime:
            keyboard = type("Keyboard", (), {"enabled": True})()
            def execute_action(self, *args, **kwargs):
                raise AssertionError("stale telemetry must be rejected before input")

        session = MinecraftReasoningSession(runtime=FakeRuntime())
        session.observe(MinecraftRawSnapshot.parse(payload()))
        proposal = session.propose_force_move("right")
        session._latest_received_monotonic -= 3.0
        with self.assertRaisesRegex(ValueError, "telemetry is stale"):
            session.execute_force_move(proposal, reason="Test approval")

    def test_goal_planner_uses_current_observation_and_explains_plan(self) -> None:

        class DisabledRuntime:
            keyboard = type("Keyboard", (), {"enabled": False})()
            def execute_action(self, *args, **kwargs):
                raise AssertionError("disabled keyboard must not receive input")

        disabled = MinecraftReasoningSession(runtime=DisabledRuntime())
        disabled.observe(MinecraftRawSnapshot.parse(payload()))
        proposal = disabled.propose_force_move("jump")
        with self.assertRaisesRegex(RuntimeError, "force move is disabled"):
            disabled.execute_force_move(proposal, reason="Test approval")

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


    def test_first_step_execution_requires_fresh_observation_for_assessment(self) -> None:
        class FakeRuntime:
            def __init__(self) -> None:
                self.calls = []

            def execute_action(self, action_id, keys, hold_seconds, *, reason, expected_effects):
                self.calls.append((action_id, keys, hold_seconds, reason, expected_effects))
                return "COMPLETED_INPUT"

        runtime = FakeRuntime()
        session = MinecraftReasoningSession(runtime=runtime)
        session.observe(MinecraftRawSnapshot.parse(payload()))
        start = PlanningPattern(
            "PLAYER_AT",
            (("SUBJECT", "MINECRAFT_PLAYER"), ("OBJECT", "MC_POS_XP0_YP64_ZP0")),
        )
        destination = PlanningPattern(
            "PLAYER_AT",
            (("SUBJECT", "MINECRAFT_PLAYER"), ("OBJECT", "MC_POS_XP1_YP64_ZP0")),
        )
        action = ActionSchema("STEP_EAST", (start,), (destination,), (start,))
        proposal = session.plan(
            "(MINECRAFT_PLAYER PLAYER_AT MC_POS_XP1_YP64_ZP0)", (action,)
        )
        execution = session.execute_first(
            proposal,
            {"STEP_EAST": MinecraftActionBinding("STEP_EAST", ("d",), 0.1)},
            reason="Test-only explicit approval",
        )
        self.assertEqual(execution.status, "COMPLETED_INPUT")
        self.assertEqual(len(runtime.calls), 1)
        self.assertEqual(session.assess_last_execution().status, "WAITING_FOR_NEW_OBSERVATION")

        session.observe(
            MinecraftRawSnapshot.parse(
                payload(time=1250, position=(1.2, 64.0, 0.2))
            )
        )
        assessment = session.assess_last_execution()
        self.assertEqual(assessment.status, "EXPECTED_EFFECTS_OBSERVED")
        self.assertEqual(assessment.snapshots_after_action, 1)

    def test_stale_plan_cannot_be_executed(self) -> None:
        class FakeRuntime:
            def execute_action(self, *args, **kwargs):
                raise AssertionError("stale plan must be rejected before input")

        session = MinecraftReasoningSession(runtime=FakeRuntime())
        session.observe(MinecraftRawSnapshot.parse(payload()))
        start = PlanningPattern(
            "PLAYER_AT",
            (("SUBJECT", "MINECRAFT_PLAYER"), ("OBJECT", "MC_POS_XP0_YP64_ZP0")),
        )
        destination = PlanningPattern(
            "PLAYER_AT",
            (("SUBJECT", "MINECRAFT_PLAYER"), ("OBJECT", "MC_POS_XP1_YP64_ZP0")),
        )
        action = ActionSchema("STEP_EAST", (start,), (destination,), (start,))
        proposal = session.plan(
            "(MINECRAFT_PLAYER PLAYER_AT MC_POS_XP1_YP64_ZP0)", (action,)
        )
        session.observe(
            MinecraftRawSnapshot.parse(
                payload(time=1250, position=(0.3, 64.0, 0.2))
            )
        )
        with self.assertRaisesRegex(ValueError, "stale observation"):
            session.execute_first(
                proposal,
                {"STEP_EAST": MinecraftActionBinding("STEP_EAST", ("d",), 0.1)},
                reason="Test-only explicit approval",
            )

    def test_plan_requires_an_observation(self) -> None:
        empty = MinecraftReasoningSession()
        with self.assertRaisesRegex(RuntimeError, "no Minecraft telemetry"):
            empty.plan("(MINECRAFT_PLAYER PLAYER_AT MC_POS_XP0_YP64_ZP0)", ())


if __name__ == "__main__":
    unittest.main()
