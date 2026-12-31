"""Tests for persistent agency state and bounded situation memory."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from eru.agent.agency import (
    AffectDimension,
    AffectSignal,
    GoalOrigin,
    GoalRecord,
    GoalStatus,
)
from eru.runtime.cbit_conversation import parse_cbit_tuple
from eru.agent.state import (
    AgencyEventType,
    AgencyStateStore,
    AgentStateCBitProtocol,
    ReflectionRecord,
    SituationBuffer,
    SituationObservation,
    WaypointRecord,
)


class AgencyStateStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "agency.sqlite3"
        self.store = AgencyStateStore(self.path)

    def tearDown(self) -> None:
        self.store.close()
        self.temp.cleanup()

    def test_goal_proposal_is_persisted_as_proposed(self) -> None:
        goal = GoalRecord(
            "G1", "(ERU EXPLORE AREA)", GoalOrigin.SELF_PROPOSED,
            source_event_id="EVENT_1",
        )
        self.store.propose_goal(goal)
        self.assertEqual(self.store.get_goal("G1"), goal)
        self.assertEqual(self.store.goals(status=GoalStatus.PROPOSED), (goal,))

    def test_self_proposed_goal_requires_explicit_review_to_activate(self) -> None:
        self.store.propose_goal(GoalRecord(
            "G1", "(ERU EXPLORE AREA)", GoalOrigin.SELF_PROPOSED,
        ))
        with self.assertRaises(ValueError):
            self.store.review_goal("G1", GoalStatus.ACTIVE, review_event_id="")
        active = self.store.review_goal(
            "G1", GoalStatus.ACTIVE, review_event_id="USER_REVIEW_1",
        )
        self.assertEqual(active.status, GoalStatus.ACTIVE)
        self.assertEqual(active.review_event_id, "USER_REVIEW_1")

    def test_goal_lifecycle_rejects_invalid_transition(self) -> None:
        self.store.propose_goal(GoalRecord(
            "G1", "(ERU EXPLORE AREA)", GoalOrigin.USER_ASSIGNED,
        ))
        with self.assertRaises(ValueError):
            self.store.review_goal("G1", GoalStatus.COMPLETED, review_event_id="R1")

    def test_goal_can_be_paused_and_resumed_with_review_events(self) -> None:
        self.store.propose_goal(GoalRecord(
            "G1", "(ERU EXPLORE AREA)", GoalOrigin.USER_ASSIGNED,
        ))
        self.store.review_goal("G1", GoalStatus.ACTIVE, review_event_id="R1")
        paused = self.store.review_goal("G1", GoalStatus.PAUSED, review_event_id="R2")
        resumed = self.store.review_goal("G1", GoalStatus.ACTIVE, review_event_id="R3")
        self.assertEqual(paused.status, GoalStatus.PAUSED)
        self.assertEqual(resumed.status, GoalStatus.ACTIVE)

    def test_rejected_goal_cannot_be_reactivated(self) -> None:
        self.store.propose_goal(GoalRecord(
            "G1", "(ERU EXPLORE AREA)", GoalOrigin.SELF_PROPOSED,
        ))
        self.store.review_goal("G1", GoalStatus.REJECTED, review_event_id="R1")
        with self.assertRaises(ValueError):
            self.store.review_goal("G1", GoalStatus.ACTIVE, review_event_id="R2")

    def test_goal_store_rejects_non_simple_cbit(self) -> None:
        with self.assertRaises(ValueError):
            self.store.propose_goal(GoalRecord(
                "G1", "(ERU EXPLORE AREA MODIFIER=PAST)", GoalOrigin.USER_ASSIGNED,
            ))

    def test_goal_proposal_and_review_are_audited(self) -> None:
        self.store.propose_goal(GoalRecord(
            "G1", "(ERU EXPLORE AREA)", GoalOrigin.USER_ASSIGNED,
        ))
        self.store.review_goal("G1", GoalStatus.ACTIVE, review_event_id="R1")
        events = self.store.events()
        self.assertEqual(
            tuple(event.event_type for event in events),
            (AgencyEventType.GOAL_PROPOSED, AgencyEventType.GOAL_REVIEWED),
        )
        self.assertEqual(events[1].subject_id, "G1")

    def test_affect_signals_replay_to_durable_state(self) -> None:
        self.store.record_affect_signal(AffectSignal(
            AffectDimension.CURIOSITY, 0.6, "OBS_1", "Unresolved nearby structure.",
        ))
        self.store.record_affect_signal(AffectSignal(
            AffectDimension.CURIOSITY, -0.2, "OBS_2", "Question was answered.",
        ))
        self.assertAlmostEqual(self.store.affect_state().curiosity, 0.4)

    def test_affect_state_survives_restart(self) -> None:
        self.store.record_affect_signal(AffectSignal(
            AffectDimension.CAUTION, 0.75, "OBS_1", "Hazard remains uncertain.",
        ))
        self.store.close()
        self.store = AgencyStateStore(self.path)
        self.assertAlmostEqual(self.store.affect_state().caution, 0.75)

    def test_affect_signals_do_not_change_goal_state(self) -> None:
        goal = GoalRecord("G1", "(ERU EXPLORE AREA)", GoalOrigin.SELF_PROPOSED)
        self.store.propose_goal(goal)
        self.store.record_affect_signal(AffectSignal(
            AffectDimension.PROGRESS_SATISFACTION, 1.0, "OBS_1", "Progress observed.",
        ))
        self.assertEqual(self.store.get_goal("G1").status, GoalStatus.PROPOSED)

    def test_reflection_is_persisted_without_mutating_goal(self) -> None:
        self.store.propose_goal(GoalRecord(
            "G1", "(ERU EXPLORE AREA)", GoalOrigin.USER_ASSIGNED,
        ))
        reflection = ReflectionRecord(
            "REF1", "ACTION_RESULT_1", "G1",
            "The route would be clear.", "A block obstructed the route.",
            "The local map omitted an obstacle.", "Nearby blocks are fully observed.",
            "Request a newer local observation before planning.",
        )
        stored = self.store.record_reflection(reflection)
        self.assertEqual(self.store.reflections(goal_id="G1"), (stored,))
        self.assertEqual(self.store.get_goal("G1").status, GoalStatus.PROPOSED)

    def test_reflection_requires_known_goal(self) -> None:
        reflection = ReflectionRecord(
            "REF1", "EVENT_1", "MISSING", "P", "O", "D", "A", "N",
        )
        with self.assertRaises(KeyError):
            self.store.record_reflection(reflection)

    def test_waypoint_is_scoped_to_environment_and_world(self) -> None:
        waypoint = WaypointRecord(
            "W1", "Home", "MINECRAFT", "world:overworld",
            10, 64, -5, "Return point", "OBS_1", "OBSERVED",
        )
        self.store.add_waypoint(waypoint)
        self.assertEqual(self.store.get_waypoint("W1").world_id, "world:overworld")
        self.assertEqual(self.store.waypoints(environment="MINECRAFT"), (self.store.get_waypoint("W1"),))

    def test_waypoint_does_not_imply_safety(self) -> None:
        waypoint = WaypointRecord(
            "W1", "Cave", "MINECRAFT", "world:overworld",
            10, 20, 30, "Previously explored cave", "OBS_1", "OBSERVED",
        )
        stored = self.store.add_waypoint(waypoint)
        self.assertFalse(hasattr(stored, "safe"))
        self.assertFalse(hasattr(stored, "reachable"))

    def test_waypoint_rejects_non_finite_coordinates(self) -> None:
        with self.assertRaises(ValueError):
            WaypointRecord(
                "W1", "Invalid", "MINECRAFT", "world:overworld",
                float("nan"), 64, 0, "Test", "OBS_1", "OBSERVED",
            )

    def test_waypoint_coordinates_must_be_complete(self) -> None:
        with self.assertRaises(ValueError):
            WaypointRecord(
                "W1", "Partial", "MINECRAFT", "world:overworld",
                1, None, 3, "Test", "OBS_1", "OBSERVED",
            )

    def test_waypoint_can_link_only_existing_goals(self) -> None:
        waypoint = WaypointRecord(
            "W1", "Base", "MINECRAFT", "world:overworld",
            None, None, None, "Project location", "OBS_1", "REPORTED",
            related_goal_ids=("G1",),
        )
        with self.assertRaises(KeyError):
            self.store.add_waypoint(waypoint)

    def test_waypoint_persists_without_coordinates(self) -> None:
        waypoint = WaypointRecord(
            "W1", "Conceptual location", "MINECRAFT", "world:overworld",
            None, None, None, "Named destination", "EVENT_1", "REPORTED",
        )
        self.store.add_waypoint(waypoint)
        self.store.close()
        self.store = AgencyStateStore(self.path)
        self.assertEqual(self.store.get_waypoint("W1").x, None)

    def test_event_log_is_ordered(self) -> None:
        self.store.propose_goal(GoalRecord(
            "G1", "(ERU EXPLORE AREA)", GoalOrigin.USER_ASSIGNED,
        ))
        self.store.record_affect_signal(AffectSignal(
            AffectDimension.CURIOSITY, 0.2, "OBS_1", "Unknown item.",
        ))
        events = self.store.events()
        self.assertEqual(tuple(item.event_id for item in events), (1, 2))
        self.assertEqual(events[1].event_type, AgencyEventType.AFFECT_SIGNAL_RECORDED)



class AgentStateCBitProtocolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.store = AgencyStateStore(Path(self.temp.name) / "agency.sqlite3")
        self.protocol = AgentStateCBitProtocol(self.store)

    def tearDown(self) -> None:
        self.store.close()
        self.temp.cleanup()

    def test_user_can_propose_goal_in_cbit(self) -> None:
        turn = self.protocol.handle(
            "(USER PROPOSE_GOAL G1 FOURTH=GOAL:(ERU EXPLORE AREA))",
            source_event_id="COMMUNICATION_1",
        )
        self.assertEqual(turn.status_cbit, "(ERU DIALOGUE_STATUS GOAL_PROPOSED)")
        self.assertEqual(self.store.get_goal("G1").status, GoalStatus.PROPOSED)
        self.assertIn("(ERU HAS_GOAL G1 FOURTH=CONTENT:(ERU EXPLORE AREA))", turn.response_cbits)
        for response in turn.response_cbits:
            parse_cbit_tuple(response)

    def test_goal_proposal_requires_source_event(self) -> None:
        with self.assertRaises(ValueError):
            self.protocol.handle(
                "(USER PROPOSE_GOAL G1 FOURTH=GOAL:(ERU EXPLORE AREA))"
            )

    def test_source_event_id_must_be_a_cbit_label(self) -> None:
        with self.assertRaises(ValueError):
            self.protocol.handle(
                "(USER PROPOSE_GOAL G1 FOURTH=GOAL:(ERU EXPLORE AREA))",
                source_event_id="not-valid",
            )

    def test_user_can_review_goal_in_cbit(self) -> None:
        self.protocol.handle(
            "(USER PROPOSE_GOAL G1 FOURTH=GOAL:(ERU EXPLORE AREA))",
            source_event_id="COMMUNICATION_1",
        )
        turn = self.protocol.handle(
            "(USER REVIEW_GOAL G1 FOURTH=STATUS:ACTIVE)",
            source_event_id="COMMUNICATION_2",
        )
        self.assertEqual(turn.response_cbits, (
            "(ERU GOAL_STATUS G1 FOURTH=STATUS:ACTIVE)",
        ))
        self.assertEqual(self.store.get_goal("G1").status, GoalStatus.ACTIVE)
        for response in turn.response_cbits:
            parse_cbit_tuple(response)

    def test_user_can_inspect_goal_in_cbit(self) -> None:
        self.protocol.handle(
            "(USER PROPOSE_GOAL G1 FOURTH=GOAL:(ERU EXPLORE AREA))",
            source_event_id="COMMUNICATION_1",
        )
        turn = self.protocol.handle("(USER INSPECT_GOAL G1)")
        self.assertIn(
            "(ERU GOAL_STATUS G1 FOURTH=STATUS:PROPOSED)",
            turn.response_cbits,
        )

    def test_user_can_list_goals_in_cbit(self) -> None:
        self.protocol.handle(
            "(USER PROPOSE_GOAL G1 FOURTH=GOAL:(ERU EXPLORE AREA))",
            source_event_id="COMMUNICATION_1",
        )
        turn = self.protocol.handle("(USER INSPECT_GOALS ALL)")
        self.assertEqual(turn.response_cbits, (
            "(ERU GOAL_STATUS G1 FOURTH=STATUS:PROPOSED)",
        ))


    def test_user_can_inspect_affect_state_in_cbit(self) -> None:
        self.store.record_affect_signal(AffectSignal(
            AffectDimension.CURIOSITY, 0.5, "OBS_1", "Unresolved question.",
        ))
        turn = self.protocol.handle("(USER INSPECT_AFFECT ALL)")
        self.assertEqual(len(turn.response_cbits), 5)
        values = {
            parse_cbit_tuple(item).object: parse_cbit_tuple(item).data.value
            for item in turn.response_cbits
        }
        self.assertEqual(values["CURIOSITY"], "0.5")

    def test_user_can_record_waypoint_in_cbit(self) -> None:
        payload = {
            "label": "Home Base",
            "environment": "MINECRAFT",
            "world_id": "server-a:overworld",
            "x": 10, "y": 64, "z": -5,
            "purpose": "Return point",
            "epistemic_status": "OBSERVED",
        }
        request = (
            "(USER RECORD_WAYPOINT W1 FOURTH=WAYPOINT:(W1 LOCATED_IN WORLD) "
            f"DATA=JSON:{json.dumps(json.dumps(payload))})"
        )
        turn = self.protocol.handle(request, source_event_id="COMMUNICATION_9")
        self.assertEqual(turn.status_cbit, "(ERU DIALOGUE_STATUS WAYPOINT_RECORDED)")
        waypoint = self.store.get_waypoint("W1")
        self.assertEqual(waypoint.label, "Home Base")
        self.assertEqual(waypoint.world_id, "server-a:overworld")
        self.assertEqual(waypoint.source_event_id, "COMMUNICATION_9")

    def test_waypoint_inspection_returns_structured_cbit(self) -> None:
        self.store.add_waypoint(WaypointRecord(
            "W1", "Home", "MINECRAFT", "world:overworld",
            10, 64, -5, "Return point", "OBS_1", "OBSERVED",
        ))
        turn = self.protocol.handle("(USER INSPECT_WAYPOINT W1)")
        parsed = parse_cbit_tuple(turn.response_cbits[0])
        self.assertEqual(parsed.predicate, "WAYPOINT_DETAILS")
        self.assertEqual(json.loads(parsed.data.value)["label"], "Home")

    def test_waypoint_cbit_requires_provenance(self) -> None:
        payload = {
            "label": "Home", "environment": "MINECRAFT",
            "world_id": "world:overworld", "purpose": "Return point",
            "epistemic_status": "OBSERVED",
        }
        request = (
            "(USER RECORD_WAYPOINT W1 FOURTH=WAYPOINT:(W1 LOCATED_IN WORLD) "
            f"DATA=JSON:{json.dumps(json.dumps(payload))})"
        )
        with self.assertRaises(ValueError):
            self.protocol.handle(request)

    def test_non_user_or_unknown_operations_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.protocol.handle("(ERU INSPECT_GOALS ALL)")
        with self.assertRaises(ValueError):
            self.protocol.handle("(USER DELETE_GOAL G1)")


class SituationBufferTests(unittest.TestCase):
    def observation(
        self, sequence: int, observed_at: float, payload: dict[str, object] | None = None,
        environment: str = "MINECRAFT",
    ) -> SituationObservation:
        return SituationObservation.create(
            sequence, environment, observed_at,
            payload or {"player_position": [1, 64, 2], "dimension": "overworld"},
        )

    def test_latest_observation_is_available_while_fresh(self) -> None:
        buffer = SituationBuffer(max_age_seconds=5)
        item = self.observation(1, 10)
        buffer.add(item)
        self.assertEqual(buffer.latest(now=12), item)

    def test_stale_observation_is_not_current(self) -> None:
        buffer = SituationBuffer(max_age_seconds=5)
        buffer.add(self.observation(1, 10))
        self.assertIsNone(buffer.latest(now=16))

    def test_non_finite_query_time_is_rejected(self) -> None:
        buffer = SituationBuffer()
        buffer.add(self.observation(1, 10))
        with self.assertRaises(ValueError):
            buffer.latest(now=float("nan"))

    def test_future_dated_observation_is_not_current(self) -> None:
        buffer = SituationBuffer(max_age_seconds=5)
        buffer.add(self.observation(1, 10))
        self.assertIsNone(buffer.latest(now=9))

    def test_observation_sequence_must_increase(self) -> None:
        buffer = SituationBuffer()
        buffer.add(self.observation(2, 10))
        with self.assertRaises(ValueError):
            buffer.add(self.observation(2, 11))

    def test_observation_timestamps_must_not_move_backwards(self) -> None:
        buffer = SituationBuffer()
        buffer.add(self.observation(2, 10))
        with self.assertRaises(ValueError):
            buffer.add(self.observation(3, 9))

    def test_environment_switch_discards_old_context(self) -> None:
        buffer = SituationBuffer()
        buffer.add(self.observation(1, 10, environment="MINECRAFT"))
        buffer.add(self.observation(2, 11, environment="OTHER"))
        self.assertEqual(len(buffer.history(now=12)), 1)
        self.assertEqual(buffer.latest(now=12).environment, "OTHER")

    def test_capacity_is_bounded(self) -> None:
        buffer = SituationBuffer(capacity=2, max_age_seconds=10)
        for sequence in range(3):
            buffer.add(self.observation(sequence, 10 + sequence))
        self.assertEqual(len(buffer), 2)
        self.assertEqual(tuple(item.sequence for item in buffer.history(now=12)), (1, 2))

    def test_observation_payload_is_defensively_decoded(self) -> None:
        payload = {"health": 20}
        item = self.observation(1, 10, payload)
        payload["health"] = 0
        self.assertEqual(item.payload["health"], 20)
        decoded = item.payload
        decoded["health"] = 0
        self.assertEqual(item.payload["health"], 20)

    def test_observation_rejects_non_finite_timestamp(self) -> None:
        with self.assertRaises(ValueError):
            SituationObservation.create(1, "MINECRAFT", float("nan"), {"health": 20})

    def test_observation_rejects_non_json_values(self) -> None:
        with self.assertRaises(ValueError):
            SituationObservation.create(1, "MINECRAFT", 10, {"bad": float("nan")})


if __name__ == "__main__":
    unittest.main()
