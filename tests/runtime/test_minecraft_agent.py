from __future__ import annotations

import json
import sqlite3
import socketserver
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen

from eru.runtime.minecraft_agent import (
    MinecraftActionBinding,
    MinecraftAgentRuntime,
    MinecraftEventTracker,
    MinecraftKeyboardController,
    MinecraftObservationStore,
    MinecraftPlanExecutor,
    MinecraftRawSnapshot,
    MinecraftSnapshotPoller,
    MinecraftSnapshotServer,
)


def payload(
    *,
    time_ms: int = 1_000,
    player_pos: list[float] | None = None,
    health: float = 20.0,
    blocks: list[dict] | None = None,
    entities: list[dict] | None = None,
    chat: list[object] | None = None,
) -> dict:
    return {
        "time": time_ms,
        "player": {
            "pos": player_pos or [1.5, 64.0, -2.5],
            "yaw": 0.0,
            "pitch": 0.0,
            "health": health,
            "maxHealth": 20.0,
            "food": 20,
            "armor": 0,
            "air": 300,
            "xpLevel": 0,
            "xpProgress": 0.0,
            "dimension": "minecraft:overworld",
            "biome": "minecraft:plains",
            "light": 15,
            "dayTime": 1000,
            "selectedSlot": 0,
            "inventory": [{"id": "minecraft:oak_log", "count": 4, "slot": 0}],
            "effects": [],
        },
        "blocks": blocks if blocks is not None else [
            {"pos": [1.0, 63.0, -2.0], "id": "minecraft:grass_block", "state": "grass"}
        ],
        "entities": entities if entities is not None else [
            {
                "id": "minecraft:cow",
                "uuid": "cow-uuid",
                "name": "Cow",
                "pos": [4.0, 64.0, -2.0],
                "yaw": 90.0,
                "mainHand": "minecraft:air",
            }
        ],
        "screen": None,
        "chat": chat if chat is not None else [],
    }


class MinecraftRawSnapshotTests(unittest.TestCase):
    def test_parser_preserves_complete_original_payload(self) -> None:
        original = payload()
        snapshot = MinecraftRawSnapshot.parse(original)
        self.assertEqual(snapshot.raw, original)
        self.assertEqual(snapshot.player_position, (1.5, 64.0, -2.5))
        self.assertEqual(snapshot.biome, "minecraft:plains")
        self.assertEqual(snapshot.blocks[0]["state"], "grass")
        self.assertEqual(snapshot.entities[0]["uuid"], "cow-uuid")
        self.assertEqual(snapshot.player["inventory"][0]["count"], 4)

    def test_parser_rejects_invalid_positions_and_duplicate_entity_ids(self) -> None:
        invalid = payload()
        invalid["player"]["pos"] = [1, float("nan"), 2]
        with self.assertRaisesRegex(ValueError, "finite"):
            MinecraftRawSnapshot.parse(invalid)

        duplicate = payload(entities=[
            {"id": "minecraft:cow", "uuid": "same", "pos": [0, 0, 0]},
            {"id": "minecraft:pig", "uuid": "same", "pos": [1, 0, 0]},
        ])
        with self.assertRaisesRegex(ValueError, "unique"):
            MinecraftRawSnapshot.parse(duplicate)

    def test_block_coordinates_must_be_integral_but_may_be_encoded_as_floats(self) -> None:
        valid = payload(blocks=[
            {"pos": [1.0, 63.0, -2.0], "id": "minecraft:stone", "state": "stone"}
        ])
        self.assertEqual(len(MinecraftRawSnapshot.parse(valid).blocks), 1)
        invalid = payload(blocks=[
            {"pos": [1.25, 63.0, -2.0], "id": "minecraft:stone"}
        ])
        with self.assertRaisesRegex(ValueError, "whole numbers"):
            MinecraftRawSnapshot.parse(invalid)


class MinecraftObservationStoreTests(unittest.TestCase):
    def test_earlier_uncompressed_database_is_migrated_without_losing_snapshots(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/minecraft.sqlite"
            old_payload = payload()
            connection = sqlite3.connect(path)
            connection.execute("""
                CREATE TABLE raw_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    observed_at_ms INTEGER NOT NULL,
                    received_at_ms INTEGER NOT NULL,
                    payload_json TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    snapshot_row_id INTEGER NOT NULL REFERENCES raw_snapshots(id),
                    kind TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    observed_at_ms INTEGER NOT NULL,
                    attribution TEXT NOT NULL,
                    action_id TEXT
                )
            """)
            connection.execute("""
                CREATE TABLE actions (
                    action_id TEXT PRIMARY KEY,
                    keys_json TEXT NOT NULL,
                    hold_seconds REAL NOT NULL,
                    reason TEXT NOT NULL,
                    started_at_ms INTEGER NOT NULL,
                    finished_at_ms INTEGER,
                    status TEXT NOT NULL
                )
            """)
            connection.execute(
                "INSERT INTO raw_snapshots(observed_at_ms,received_at_ms,payload_json) VALUES(?,?,?)",
                (1_000, 1_001, json.dumps(old_payload)),
            )
            connection.commit()
            connection.close()

            store = MinecraftObservationStore(path)
            try:
                self.assertEqual(store.raw_payload(1), old_payload)
                new_id = store.record(MinecraftRawSnapshot.parse(payload(time_ms=2_000)), ())
                self.assertEqual(store.raw_payload(new_id), payload(time_ms=2_000))
                action_columns = {
                    row[1] for row in store._db.execute("PRAGMA table_info(actions)")
                }
                self.assertIn("expected_effects_json", action_columns)
            finally:
                store.close()


class MinecraftEventTrackerTests(unittest.TestCase):
    def test_first_sample_is_baseline_not_a_world_change(self) -> None:
        tracker = MinecraftEventTracker()
        events = tracker.update(MinecraftRawSnapshot.parse(payload()))
        self.assertEqual([item.kind for item in events], ["INITIAL_OBSERVATION"])
        self.assertEqual(events[0].attribution, "BASELINE")

    def test_player_changes_are_attributed_to_eru_only_during_its_action_window(self) -> None:
        tracker = MinecraftEventTracker()
        tracker.update(MinecraftRawSnapshot.parse(payload()))
        changed = payload(time_ms=1_250, player_pos=[2.5, 64.0, -2.5], health=18.0)
        events = tracker.update(
            MinecraftRawSnapshot.parse(changed), active_action_id="walk-forward-1"
        )
        by_kind = {item.kind: item for item in events}
        self.assertEqual(by_kind["PLAYER_MOVED"].attribution, "ERU_ACTION_CORRELATED")
        self.assertEqual(by_kind["PLAYER_MOVED"].action_id, "walk-forward-1")
        self.assertEqual(by_kind["PLAYER_HEALTH_CHANGED"].attribution, "ERU_ACTION_CORRELATED")

        external = payload(time_ms=1_500, player_pos=[3.5, 64.0, -2.5])
        next_events = tracker.update(MinecraftRawSnapshot.parse(external))
        moved = next(item for item in next_events if item.kind == "PLAYER_MOVED")
        self.assertEqual(moved.attribution, "OUTSIDE_ERU_ACTION")
        self.assertIsNone(moved.action_id)

    def test_day_cycle_change_is_not_attributed_to_an_eru_action(self) -> None:
        tracker = MinecraftEventTracker()
        tracker.update(MinecraftRawSnapshot.parse(payload()))
        changed = payload(time_ms=1_250)
        changed["player"]["dayTime"] = 1001
        events = tracker.update(
            MinecraftRawSnapshot.parse(changed),
            active_action_id="walk-forward",
        )
        time_event = next(item for item in events if item.kind == "WORLD_TIME_CHANGED")
        self.assertEqual(time_event.attribution, "WORLD_ENVIRONMENTAL_CHANGE")
        self.assertIsNone(time_event.action_id)

    def test_manual_input_during_eru_action_is_marked_as_mixed(self) -> None:
        tracker = MinecraftEventTracker()
        tracker.update(MinecraftRawSnapshot.parse(payload()))
        events = tracker.update(
            MinecraftRawSnapshot.parse(payload(time_ms=1_250, player_pos=[2.5, 64.0, -2.5])),
            active_action_id="walk-forward",
            external_input_during_action=True,
        )
        moved = next(item for item in events if item.kind == "PLAYER_MOVED")
        self.assertEqual(moved.attribution, "MIXED_OR_EXTERNAL_INPUT")
        self.assertEqual(moved.action_id, "walk-forward")

    def test_visibility_window_changes_are_not_claimed_as_world_edits(self) -> None:
        tracker = MinecraftEventTracker()
        first = payload(
            blocks=[{"pos": [1.0, 63.0, -2.0], "id": "minecraft:stone", "state": "stone"}],
            entities=[{"id": "minecraft:cow", "uuid": "cow", "name": "Cow", "pos": [1, 64, 0]}],
        )
        tracker.update(MinecraftRawSnapshot.parse(first))
        second = payload(
            time_ms=1_250,
            blocks=[{"pos": [2.0, 63.0, -2.0], "id": "minecraft:dirt", "state": "dirt"}],
            entities=[],
        )
        events = tracker.update(MinecraftRawSnapshot.parse(second))
        kinds = {item.kind for item in events}
        self.assertIn("BLOCKS_ENTERED_VIEW", kinds)
        self.assertIn("BLOCKS_LEFT_VIEW", kinds)
        self.assertIn("ENTITIES_LEFT_VIEW", kinds)
        self.assertNotIn("OBSERVED_BLOCK_CHANGED", kinds)
        entity_left = next(item for item in events if item.kind == "ENTITIES_LEFT_VIEW")
        self.assertIn("does not establish death", entity_left.detail)

    def test_same_observed_block_coordinate_can_report_a_real_change(self) -> None:
        tracker = MinecraftEventTracker()
        first = payload(blocks=[
            {"pos": [1.0, 63.0, -2.0], "id": "minecraft:stone", "state": "stone"}
        ])
        tracker.update(MinecraftRawSnapshot.parse(first))
        second = payload(time_ms=1_250, blocks=[
            {"pos": [1.0, 63.0, -2.0], "id": "minecraft:dirt", "state": "dirt"}
        ])
        events = tracker.update(MinecraftRawSnapshot.parse(second))
        changed = next(item for item in events if item.kind == "OBSERVED_BLOCK_CHANGED")
        self.assertEqual(changed.attribution, "WORLD_CHANGE_UNATTRIBUTED")

    def test_chat_append_is_reported_as_external_message(self) -> None:
        tracker = MinecraftEventTracker()
        tracker.update(MinecraftRawSnapshot.parse(payload(chat=[])))
        events = tracker.update(MinecraftRawSnapshot.parse(payload(
            time_ms=1_250, chat=[{"text": "hello"}]
        )))
        chat = next(item for item in events if item.kind == "CHAT_RECEIVED")
        self.assertEqual(chat.attribution, "EXTERNAL_MESSAGE")
        self.assertIn("hello", chat.detail)


class MinecraftHTTPBridgeTests(unittest.TestCase):
    def test_loopback_post_is_received_and_archived(self) -> None:
        runtime = MinecraftAgentRuntime(database=":memory:")
        server = MinecraftSnapshotServer(runtime, port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            host, port = server.address
            request = Request(
                f"http://{host}:{port}/",
                data=json.dumps(payload()).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(request, timeout=3) as response:
                self.assertEqual(response.status, 204)
            self.assertEqual(runtime.snapshots_received, 1)
            self.assertEqual(runtime.store.raw_payload(1), payload())
        finally:
            server.shutdown()
            thread.join(timeout=3)
            runtime.close()

    def test_server_refuses_non_loopback_binding(self) -> None:
        runtime = MinecraftAgentRuntime(database=":memory:")
        try:
            with self.assertRaisesRegex(ValueError, "loopback"):
                MinecraftSnapshotServer(runtime, host="0.0.0.0", port=25580)
        finally:
            runtime.close()


class MinecraftSnapshotPollingTests(unittest.TestCase):
    def test_poller_reads_raw_json_and_ignores_duplicate_snapshot_timestamps(self) -> None:
        snapshot_payload = payload(time_ms=5_000)

        class Handler(socketserver.BaseRequestHandler):
            def handle(self) -> None:
                self.request.settimeout(1)
                received = b""
                while b"\r\n\r\n" not in received:
                    chunk = self.request.recv(4096)
                    if not chunk:
                        return
                    received += chunk
                self.request.sendall(json.dumps(snapshot_payload).encode("utf-8"))
                # Keep the socket open: the poller must stop at the JSON object.
                self.request.recv(1)

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        server = Server(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        runtime = MinecraftAgentRuntime(database=":memory:")
        try:
            poller = MinecraftSnapshotPoller(
                runtime, "127.0.0.1", server.server_address[1]
            )
            self.assertTrue(poller.poll_once())
            self.assertFalse(poller.poll_once())
            self.assertEqual(runtime.snapshots_received, 1)
            self.assertEqual(runtime.store.raw_payload(1), snapshot_payload)
        finally:
            runtime.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_poller_rejects_non_loopback_targets_and_unsafe_intervals(self) -> None:
        runtime = MinecraftAgentRuntime(database=":memory:")
        try:
            with self.assertRaisesRegex(ValueError, "loopback"):
                MinecraftSnapshotPoller(runtime, "0.0.0.0", 25580)
            with self.assertRaisesRegex(ValueError, "interval_seconds"):
                MinecraftSnapshotPoller(
                    runtime, interval_seconds=0.001
                )
        finally:
            runtime.close()


class _FakeController:
    def __init__(self) -> None:
        self.pressed: set[object] = set()
        self.press_calls: list[object] = []
        self.first_press = threading.Event()

    def press(self, key: object) -> None:
        self.press_calls.append(key)
        self.pressed.add(key)
        self.first_press.set()

    def release(self, key: object) -> None:
        self.pressed.discard(key)


class _FakeListener:
    def __init__(self, on_press=None) -> None:
        self.on_press = on_press

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass


class MinecraftKeyboardSafetyTests(unittest.TestCase):
    def _fake_pynput(self) -> tuple[types.ModuleType, _FakeController]:
        fake_controller = _FakeController()

        class Key:
            space = object()
            shift = object()
            f8 = object()

        class KeyCode:
            @staticmethod
            def from_char(value: str) -> str:
                return value

        fake_keyboard = types.SimpleNamespace(
            Key=Key,
            KeyCode=KeyCode,
            Controller=lambda: fake_controller,
            Listener=_FakeListener,
        )
        module = types.ModuleType("pynput")
        module.keyboard = fake_keyboard
        return module, fake_controller

    def test_emergency_stop_releases_all_held_keys_and_latches_off(self) -> None:
        module, fake_controller = self._fake_pynput()
        previous = sys.modules.get("pynput")
        sys.modules["pynput"] = module
        try:
            controller = MinecraftKeyboardController(enabled=True)
            controller._assert_minecraft_focused = lambda: None
            worker = threading.Thread(
                target=controller.execute,
                args=("move-1", ("w", "space"), 30.0),
                kwargs={"allow_unbounded_hold": True},
            )
            worker.start()
            self.assertTrue(fake_controller.first_press.wait(timeout=2))
            controller.emergency_stop("test stop")
            worker.join(timeout=2)
            self.assertFalse(worker.is_alive())
            self.assertEqual(fake_controller.pressed, set())
            self.assertIsNone(controller.active_action_id)
            with self.assertRaisesRegex(RuntimeError, "latched"):
                controller.execute("move-2", ("w",), 0.1)
            controller.close()
        finally:
            if previous is None:
                sys.modules.pop("pynput", None)
            else:
                sys.modules["pynput"] = previous

    def test_force_move_waits_for_minecraft_focus_then_starts(self) -> None:
        module, fake_controller = self._fake_pynput()
        previous = sys.modules.get("pynput")
        sys.modules["pynput"] = module
        try:
            controller = MinecraftKeyboardController(enabled=True)
            focus_ready = threading.Event()
            def focus_check():
                if not focus_ready.is_set():
                    raise RuntimeError("Minecraft is not the focused window; refusing input.")
            controller._assert_minecraft_focused = focus_check
            worker = threading.Thread(
                target=controller.execute,
                kwargs={
                    "action_id": "wait-for-game",
                    "keys": ("w",),
                    "hold_seconds": 30.0,
                    "allow_unbounded_hold": True,
                    "wait_for_focus": True,
                },
            )
            worker.start()
            time.sleep(0.15)
            self.assertFalse(fake_controller.first_press.is_set())
            focus_ready.set()
            self.assertTrue(fake_controller.first_press.wait(timeout=2))
            controller.emergency_stop("test stop after focus")
            worker.join(timeout=2)
            self.assertFalse(worker.is_alive())
            self.assertEqual(fake_controller.pressed, set())
            controller.close()
        finally:
            if previous is None:
                sys.modules.pop("pynput", None)
            else:
                sys.modules["pynput"] = previous

    def test_force_runtime_accepts_long_holds_and_forwards_cancellable_delay(self) -> None:
        class RecordingKeyboard:
            enabled = True
            stopped = threading.Event()
            def __init__(self):
                self.calls = []
            @property
            def attribution_state(self):
                return None, False
            def execute(self, action_id, keys, duration, **kwargs):
                self.calls.append((action_id, keys, duration, kwargs))
            def close(self):
                pass

        keyboard = RecordingKeyboard()
        runtime = MinecraftAgentRuntime(database=":memory:", keyboard=keyboard)
        try:
            status = runtime.execute_action(
                "force-long", ("w",), 45.0,
                reason="test long force move",
                delay_seconds=3.5,
                force_move=True,
            )
            self.assertEqual(status, "COMPLETED_INPUT")
            self.assertEqual(keyboard.calls[0][2], 45.0)
            self.assertEqual(keyboard.calls[0][3], {
                "delay_seconds": 3.5,
                "allow_unbounded_hold": True,
                "wait_for_focus": True,
            })
            row = runtime.store._db.execute(
                "SELECT hold_seconds, reason FROM actions WHERE action_id='force-long'"
            ).fetchone()
            self.assertEqual(row[0], 45.0)
            self.assertIn("start delay=3.5s", row[1])
            with self.assertRaisesRegex(ValueError, "at most 1.0"):
                runtime.execute_action(
                    "normal-long", ("w",), 45.0,
                    reason="normal actions remain bounded",
                )
        finally:
            runtime.close()

    def test_force_move_delay_is_cancellable_before_any_key_is_pressed(self) -> None:
        module, fake_controller = self._fake_pynput()
        previous = sys.modules.get("pynput")
        sys.modules["pynput"] = module
        try:
            controller = MinecraftKeyboardController(enabled=True)
            controller._assert_minecraft_focused = lambda: None
            worker = threading.Thread(
                target=controller.execute,
                kwargs={
                    "action_id": "delayed-force",
                    "keys": ("w",),
                    "hold_seconds": 30.0,
                    "delay_seconds": 5.0,
                    "allow_unbounded_hold": True,
                },
            )
            worker.start()
            time.sleep(0.05)
            self.assertFalse(fake_controller.first_press.is_set())
            controller.emergency_stop("cancel delayed force")
            worker.join(timeout=2)
            self.assertFalse(worker.is_alive())
            self.assertFalse(fake_controller.first_press.is_set())
            self.assertEqual(fake_controller.pressed, set())
            controller.close()
        finally:
            if previous is None:
                sys.modules.pop("pynput", None)
            else:
                sys.modules["pynput"] = previous

    def test_runtime_records_action_input_without_claiming_world_success(self) -> None:
        module, _ = self._fake_pynput()
        previous = sys.modules.get("pynput")
        sys.modules["pynput"] = module
        runtime = None
        try:
            controller = MinecraftKeyboardController(enabled=True)
            controller._assert_minecraft_focused = lambda: None
            runtime = MinecraftAgentRuntime(database=":memory:", keyboard=controller)
            status = runtime.execute_action(
                "test-walk",
                ("w",),
                0.02,
                reason="Move forward for a short observation step.",
            )
            self.assertEqual(status, "COMPLETED_INPUT")
            row = runtime.store._db.execute(
                "SELECT status, reason FROM actions WHERE action_id='test-walk'"
            ).fetchone()
            self.assertEqual(tuple(row), (
                "COMPLETED_INPUT",
                "Move forward for a short observation step.",
            ))
        finally:
            if runtime is not None:
                runtime.close()
            if previous is None:
                sys.modules.pop("pynput", None)
            else:
                sys.modules["pynput"] = previous

    def test_distinct_manual_keypress_during_action_is_detected(self) -> None:
        module, _ = self._fake_pynput()
        previous = sys.modules.get("pynput")
        sys.modules["pynput"] = module
        try:
            controller = MinecraftKeyboardController(enabled=True)
            controller._active_action_id = "move-forward"
            controller._synthetic_keys.add("w")
            controller._on_key_press("a")
            self.assertTrue(controller.external_input_during_action)
            controller._on_key_press("w")
            self.assertTrue(controller.external_input_during_action)
            controller.close()
        finally:
            if previous is None:
                sys.modules.pop("pynput", None)
            else:
                sys.modules["pynput"] = previous

    def test_eru_plan_executes_only_its_first_bound_step(self) -> None:
        from types import SimpleNamespace

        module, fake_controller = self._fake_pynput()
        previous = sys.modules.get("pynput")
        sys.modules["pynput"] = module
        runtime = None
        try:
            controller = MinecraftKeyboardController(enabled=True)
            controller._assert_minecraft_focused = lambda: None
            runtime = MinecraftAgentRuntime(database=":memory:", keyboard=controller)
            executor = MinecraftPlanExecutor(runtime)
            plan = SimpleNamespace(
                found=True,
                steps=(
                    SimpleNamespace(
                        action="walk_forward",
                        bindings=(("DIRECTION", "NORTH"),),
                        effects=("PLAYER_ATTEMPTED_MOVE_FORWARD",),
                    ),
                    SimpleNamespace(
                        action="jump",
                        bindings=(),
                        effects=("PLAYER_ATTEMPTED_JUMP",),
                    ),
                ),
            )
            result = executor.execute_next(
                plan,
                {"walk_forward": MinecraftActionBinding("walk_forward", ("w",), 0.02)},
                reason="Explore the current area.",
            )
            self.assertEqual(result.action_name, "walk_forward")
            self.assertEqual(result.status, "COMPLETED_INPUT")
            self.assertEqual(result.expected_effects, ("PLAYER_ATTEMPTED_MOVE_FORWARD",))
            self.assertEqual(fake_controller.press_calls, ["w"])
            stored = runtime.store._db.execute(
                "SELECT expected_effects_json FROM actions WHERE action_id=?",
                (result.action_id,),
            ).fetchone()
            self.assertEqual(json.loads(stored[0]), ["PLAYER_ATTEMPTED_MOVE_FORWARD"])
        finally:
            if runtime is not None:
                runtime.close()
            if previous is None:
                sys.modules.pop("pynput", None)
            else:
                sys.modules["pynput"] = previous

    def test_eru_plan_executor_rejects_unbound_or_unfound_plans(self) -> None:
        from types import SimpleNamespace

        runtime = MinecraftAgentRuntime(database=":memory:")
        try:
            executor = MinecraftPlanExecutor(runtime)
            with self.assertRaisesRegex(ValueError, "did not find"):
                executor.execute_next(
                    SimpleNamespace(found=False, steps=()),
                    {},
                    reason="test",
                )
            with self.assertRaisesRegex(ValueError, "no keyboard binding"):
                executor.execute_next(
                    SimpleNamespace(
                        found=True,
                        steps=(SimpleNamespace(action="unknown", bindings=(), effects=()),),
                    ),
                    {},
                    reason="test",
                )
        finally:
            runtime.close()

    def test_release_failure_does_not_prevent_releasing_remaining_keys(self) -> None:
        class PartiallyFailingController(_FakeController):
            def release(self, key: object) -> None:
                if key == "w":
                    raise RuntimeError("synthetic release failure")
                super().release(key)

        module, _ = self._fake_pynput()
        previous = sys.modules.get("pynput")
        sys.modules["pynput"] = module
        try:
            controller = MinecraftKeyboardController(enabled=True)
            failing = PartiallyFailingController()
            controller._controller = failing
            controller._held.update({"w", "a"})
            failing.pressed.update({"w", "a"})
            controller.emergency_stop("release failure test")
            self.assertEqual(failing.pressed, {"w"})
            self.assertNotIn("a", controller._held)
            self.assertNotIn("w", controller._held)
            controller.close()
        finally:
            if previous is None:
                sys.modules.pop("pynput", None)
            else:
                sys.modules["pynput"] = previous

    def test_focus_guard_refuses_to_send_keys_to_another_application(self) -> None:
        result = types.SimpleNamespace(returncode=0, stdout="Terminal window")
        with patch("eru.runtime.minecraft_agent.subprocess.run", return_value=result):
            with self.assertRaisesRegex(RuntimeError, "not the focused window"):
                MinecraftKeyboardController._assert_minecraft_focused()

    def test_controller_rejects_unsafe_or_unbounded_keypresses(self) -> None:
        module, _ = self._fake_pynput()
        previous = sys.modules.get("pynput")
        sys.modules["pynput"] = module
        try:
            controller = MinecraftKeyboardController(enabled=True)
            with self.assertRaisesRegex(ValueError, "allowlist"):
                controller.execute("drop-item", ("q",), 0.1)
            with self.assertRaisesRegex(ValueError, "at most"):
                controller.execute("long-hold", ("w",), 10.0)
            controller.close()
        finally:
            if previous is None:
                sys.modules.pop("pynput", None)
            else:
                sys.modules["pynput"] = previous


if __name__ == "__main__":
    unittest.main()
