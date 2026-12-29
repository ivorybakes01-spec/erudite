"""Live local Minecraft observation bridge and guarded keyboard control.

The adapter accepts the raw JSON emitted by the user's Fabric telemetry mod.
It preserves every original field and treats the sampled block/entity lists as
visibility windows, not complete world maps.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import sqlite3
import socket
import subprocess
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Mapping
from uuid import uuid4


MAX_BODY_BYTES = 2 * 1024 * 1024
MAX_ACTION_SECONDS = 1.0
SAFE_KEYS = frozenset({"w", "a", "s", "d", "space", "shift", "e", "1", "2", "3", "4", "5", "6", "7", "8", "9"})


def _number(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{label} must be finite")
    return result


def _position(value: object, label: str, *, integral: bool = False) -> tuple[float, float, float]:
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{label} must be a three-number array")
    result = tuple(_number(part, f"{label}[{index}]") for index, part in enumerate(value))
    if integral and any(not part.is_integer() for part in result):
        raise ValueError(f"{label} block coordinates must be whole numbers")
    return result  # type: ignore[return-value]


@dataclass(frozen=True)
class MinecraftRawSnapshot:
    """Validated view over the mod's original payload; raw retains all fields."""

    observed_at_ms: int
    player: Mapping[str, Any]
    blocks: tuple[Mapping[str, Any], ...]
    entities: tuple[Mapping[str, Any], ...]
    screen: Any
    chat: tuple[Any, ...]
    raw: Mapping[str, Any]

    @classmethod
    def parse(cls, payload: object) -> "MinecraftRawSnapshot":
        if not isinstance(payload, dict):
            raise ValueError("snapshot root must be a JSON object")
        observed = payload.get("time")
        if isinstance(observed, bool) or not isinstance(observed, int) or observed < 0:
            raise ValueError("time must be a non-negative integer millisecond timestamp")
        player = payload.get("player")
        if not isinstance(player, dict):
            raise ValueError("player must be a JSON object")
        _position(player.get("pos"), "player.pos")
        blocks_raw = payload.get("blocks")
        entities_raw = payload.get("entities")
        chat_raw = payload.get("chat", [])
        if not isinstance(blocks_raw, list) or not isinstance(entities_raw, list):
            raise ValueError("blocks and entities must be JSON arrays")
        if not isinstance(chat_raw, list):
            raise ValueError("chat must be a JSON array")
        blocks: list[Mapping[str, Any]] = []
        for index, item in enumerate(blocks_raw):
            if not isinstance(item, dict):
                raise ValueError(f"blocks[{index}] must be an object")
            _position(item.get("pos"), f"blocks[{index}].pos", integral=True)
            if not isinstance(item.get("id"), str):
                raise ValueError(f"blocks[{index}].id must be text")
            blocks.append(item)
        entities: list[Mapping[str, Any]] = []
        seen_ids: set[str] = set()
        for index, item in enumerate(entities_raw):
            if not isinstance(item, dict):
                raise ValueError(f"entities[{index}] must be an object")
            _position(item.get("pos"), f"entities[{index}].pos")
            entity_id = item.get("uuid")
            if not isinstance(entity_id, str) or not entity_id:
                raise ValueError(f"entities[{index}].uuid must be non-empty text")
            if entity_id in seen_ids:
                raise ValueError("entity UUIDs must be unique within a snapshot")
            seen_ids.add(entity_id)
            if not isinstance(item.get("id"), str):
                raise ValueError(f"entities[{index}].id must be text")
            entities.append(item)
        return cls(
            observed, player, tuple(blocks), tuple(entities),
            payload.get("screen"), tuple(chat_raw), payload,
        )

    @property
    def player_position(self) -> tuple[float, float, float]:
        return _position(self.player["pos"], "player.pos")

    @property
    def dimension(self) -> str | None:
        value = self.player.get("dimension")
        return value if isinstance(value, str) else None

    @property
    def biome(self) -> str | None:
        value = self.player.get("biome")
        return value if isinstance(value, str) else None


@dataclass(frozen=True)
class MinecraftEvent:
    kind: str
    detail: str
    observed_at_ms: int
    attribution: str
    action_id: str | None = None


class MinecraftEventTracker:
    """Diff consecutive samples without mistaking visibility changes for world edits."""

    def __init__(self) -> None:
        self._previous: MinecraftRawSnapshot | None = None

    def update(
        self,
        current: MinecraftRawSnapshot,
        *,
        active_action_id: str | None = None,
        external_input_during_action: bool = False,
    ) -> tuple[MinecraftEvent, ...]:
        previous = self._previous
        self._previous = current
        if previous is None:
            return (MinecraftEvent(
                "INITIAL_OBSERVATION",
                f"First sample: {len(current.blocks)} blocks and {len(current.entities)} entities in view",
                current.observed_at_ms, "BASELINE",
            ),)

        events: list[MinecraftEvent] = []
        player_attribution = (
            "MIXED_OR_EXTERNAL_INPUT"
            if active_action_id and external_input_during_action
            else "ERU_ACTION_CORRELATED"
            if active_action_id
            else "OUTSIDE_ERU_ACTION"
        )
        world_attribution = "WORLD_CHANGE_UNATTRIBUTED"
        old_player, new_player = previous.player, current.player

        def changed(key: str) -> bool:
            return old_player.get(key) != new_player.get(key)

        old_pos, new_pos = previous.player_position, current.player_position
        if old_pos != new_pos:
            events.append(MinecraftEvent(
                "PLAYER_MOVED", f"Player position changed from {old_pos} to {new_pos}",
                current.observed_at_ms, player_attribution, active_action_id,
            ))
        for key, label in (
            ("yaw", "PLAYER_TURNED"), ("pitch", "PLAYER_LOOKED"),
            ("health", "PLAYER_HEALTH_CHANGED"), ("food", "PLAYER_HUNGER_CHANGED"),
            ("armor", "PLAYER_ARMOR_CHANGED"), ("air", "PLAYER_AIR_CHANGED"),
            ("xpLevel", "PLAYER_XP_LEVEL_CHANGED"), ("xpProgress", "PLAYER_XP_CHANGED"),
            ("dimension", "PLAYER_DIMENSION_CHANGED"), ("biome", "PLAYER_BIOME_CHANGED"),
            ("light", "PLAYER_LIGHT_CHANGED"),
            ("selectedSlot", "PLAYER_SELECTED_SLOT_CHANGED"),
            ("inventory", "PLAYER_INVENTORY_CHANGED"), ("effects", "PLAYER_EFFECTS_CHANGED"),
        ):
            if changed(key):
                events.append(MinecraftEvent(
                    label, f"{key}: {old_player.get(key)!r} -> {new_player.get(key)!r}",
                    current.observed_at_ms, player_attribution, active_action_id,
                ))

        if changed("dayTime"):
            events.append(MinecraftEvent(
                "WORLD_TIME_CHANGED",
                f"dayTime: {old_player.get('dayTime')!r} -> {new_player.get('dayTime')!r}",
                current.observed_at_ms, "WORLD_ENVIRONMENTAL_CHANGE",
            ))

        old_blocks = {
            tuple(int(value) for value in _position(item["pos"], "block.pos")): item
            for item in previous.blocks
        }
        new_blocks = {
            tuple(int(value) for value in _position(item["pos"], "block.pos")): item
            for item in current.blocks
        }
        for position in sorted(old_blocks.keys() & new_blocks.keys()):
            old, new = old_blocks[position], new_blocks[position]
            if old.get("id") != new.get("id") or old.get("state") != new.get("state"):
                events.append(MinecraftEvent(
                    "OBSERVED_BLOCK_CHANGED",
                    f"Block at {position}: {old.get('state', old.get('id'))} -> {new.get('state', new.get('id'))}",
                    current.observed_at_ms, world_attribution,
                ))
        entered = new_blocks.keys() - old_blocks.keys()
        left = old_blocks.keys() - new_blocks.keys()
        if entered:
            events.append(MinecraftEvent(
                "BLOCKS_ENTERED_VIEW", f"{len(entered)} block positions entered the sampled view",
                current.observed_at_ms, "VISIBILITY_WINDOW",
            ))
        if left:
            events.append(MinecraftEvent(
                "BLOCKS_LEFT_VIEW", f"{len(left)} block positions left the sampled view; this does not mean they were removed",
                current.observed_at_ms, "VISIBILITY_WINDOW",
            ))

        old_entities = {str(item["uuid"]): item for item in previous.entities}
        new_entities = {str(item["uuid"]): item for item in current.entities}
        for entity_uuid in sorted(old_entities.keys() & new_entities.keys()):
            old, new = old_entities[entity_uuid], new_entities[entity_uuid]
            if old.get("pos") != new.get("pos"):
                events.append(MinecraftEvent(
                    "ENTITY_MOVED",
                    f"{new.get('name', new.get('id'))} ({entity_uuid}) moved from {old.get('pos')} to {new.get('pos')}",
                    current.observed_at_ms, world_attribution,
                ))
        added_entities = new_entities.keys() - old_entities.keys()
        removed_entities = old_entities.keys() - new_entities.keys()
        if added_entities:
            events.append(MinecraftEvent(
                "ENTITIES_ENTERED_VIEW", f"{len(added_entities)} entities entered the sampled view",
                current.observed_at_ms, "VISIBILITY_WINDOW",
            ))
        if removed_entities:
            events.append(MinecraftEvent(
                "ENTITIES_LEFT_VIEW", f"{len(removed_entities)} entities left the sampled view; this does not establish death or despawn",
                current.observed_at_ms, "VISIBILITY_WINDOW",
            ))
        if current.chat != previous.chat and len(current.chat) >= len(previous.chat):
            new_chat = current.chat[len(previous.chat):]
            for entry in new_chat:
                events.append(MinecraftEvent(
                    "CHAT_RECEIVED", json.dumps(entry, ensure_ascii=False, sort_keys=True),
                    current.observed_at_ms, "EXTERNAL_MESSAGE",
                ))
        return tuple(events)


class MinecraftObservationStore:
    """Append-only SQLite archive of full raw snapshots and derived event records."""

    def __init__(self, path: str | Path = "data/minecraft_agent.sqlite") -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS raw_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                observed_at_ms INTEGER NOT NULL,
                received_at_ms INTEGER NOT NULL,
                payload_gzip BLOB NOT NULL
            )
        """)
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                snapshot_row_id INTEGER NOT NULL REFERENCES raw_snapshots(id),
                kind TEXT NOT NULL,
                detail TEXT NOT NULL,
                observed_at_ms INTEGER NOT NULL,
                attribution TEXT NOT NULL,
                action_id TEXT
            )
        """)
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS actions (
                action_id TEXT PRIMARY KEY,
                keys_json TEXT NOT NULL,
                hold_seconds REAL NOT NULL,
                reason TEXT NOT NULL,
                expected_effects_json TEXT NOT NULL DEFAULT '[]',
                started_at_ms INTEGER NOT NULL,
                finished_at_ms INTEGER,
                status TEXT NOT NULL
            )
        """)
        raw_columns = {
            str(row[1]) for row in self._db.execute("PRAGMA table_info(raw_snapshots)")
        }
        if "payload_gzip" not in raw_columns:
            self._db.execute("ALTER TABLE raw_snapshots ADD COLUMN payload_gzip BLOB")
            raw_columns.add("payload_gzip")
        self._legacy_payload_json = "payload_json" in raw_columns
        if self._legacy_payload_json:
            legacy_rows = self._db.execute(
                "SELECT id, payload_json FROM raw_snapshots WHERE payload_gzip IS NULL"
            ).fetchall()
            for row_id, old_json in legacy_rows:
                packed = gzip.compress(str(old_json).encode("utf-8"), compresslevel=6)
                self._db.execute(
                    "UPDATE raw_snapshots SET payload_gzip=? WHERE id=?",
                    (packed, row_id),
                )
        action_columns = {
            str(row[1]) for row in self._db.execute("PRAGMA table_info(actions)")
        }
        if "expected_effects_json" not in action_columns:
            self._db.execute(
                "ALTER TABLE actions ADD COLUMN expected_effects_json TEXT NOT NULL DEFAULT '[]'"
            )
        self._db.commit()

    def record(self, snapshot: MinecraftRawSnapshot, events: tuple[MinecraftEvent, ...]) -> int:
        encoded = json.dumps(snapshot.raw, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        compressed = gzip.compress(encoded.encode("utf-8"), compresslevel=6)
        with self._lock:
            received_at_ms = int(time.time() * 1000)
            if self._legacy_payload_json:
                cursor = self._db.execute(
                    "INSERT INTO raw_snapshots(observed_at_ms,received_at_ms,payload_json,payload_gzip) VALUES(?,?,?,?)",
                    (snapshot.observed_at_ms, received_at_ms, "", compressed),
                )
            else:
                cursor = self._db.execute(
                    "INSERT INTO raw_snapshots(observed_at_ms,received_at_ms,payload_gzip) VALUES(?,?,?)",
                    (snapshot.observed_at_ms, received_at_ms, compressed),
                )
            row_id = int(cursor.lastrowid)
            self._db.executemany(
                "INSERT INTO events(snapshot_row_id,kind,detail,observed_at_ms,attribution,action_id) VALUES(?,?,?,?,?,?)",
                [(row_id, e.kind, e.detail, e.observed_at_ms, e.attribution, e.action_id) for e in events],
            )
            self._db.commit()
            return row_id

    def raw_payload(self, snapshot_row_id: int) -> dict[str, Any]:
        """Return the exact archived JSON payload for one stored sample."""
        with self._lock:
            row = self._db.execute(
                "SELECT payload_gzip FROM raw_snapshots WHERE id=?",
                (snapshot_row_id,),
            ).fetchone()
        if row is None:
            raise KeyError(f"unknown Minecraft snapshot row: {snapshot_row_id}")
        decoded = gzip.decompress(row[0]).decode("utf-8")
        value = json.loads(decoded)
        if not isinstance(value, dict):
            raise ValueError("archived Minecraft payload is not a JSON object")
        return value

    def start_action(
        self,
        action_id: str,
        keys: tuple[str, ...],
        hold_seconds: float,
        reason: str,
        expected_effects: tuple[str, ...] = (),
    ) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO actions(action_id,keys_json,hold_seconds,reason,expected_effects_json,started_at_ms,status) VALUES(?,?,?,?,?,?,?)",
                (
                    action_id, json.dumps(keys), hold_seconds, reason,
                    json.dumps(expected_effects), int(time.time() * 1000), "RUNNING",
                ),
            )
            self._db.commit()

    def finish_action(self, action_id: str, status: str) -> None:
        if status not in {"COMPLETED_INPUT", "STOPPED", "FAILED"}:
            raise ValueError("invalid action completion status")
        with self._lock:
            cursor = self._db.execute(
                "UPDATE actions SET finished_at_ms=?,status=? WHERE action_id=? AND status='RUNNING'",
                (int(time.time() * 1000), status, action_id),
            )
            if cursor.rowcount != 1:
                raise KeyError(f"no running action record: {action_id}")
            self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()


class MinecraftKeyboardController:
    """Bounded keyboard injection with Ctrl+C and independent F8 emergency stop."""

    def __init__(self, *, enabled: bool = False) -> None:
        self.enabled = enabled
        self.stopped = threading.Event()
        self._lock = threading.RLock()
        self._held: set[object] = set()
        self._synthetic_keys: set[object] = set()
        self._active_action_id: str | None = None
        self._external_input_during_action = False
        self._keyboard = None
        self._listener = None
        if enabled:
            try:
                from pynput import keyboard
            except ImportError as error:
                raise RuntimeError(
                    "Keyboard actions require pynput. Install requirements-minecraft.txt."
                ) from error
            self._keyboard = keyboard
            self._controller = keyboard.Controller()
            self._listener = keyboard.Listener(on_press=self._on_key_press)
            self._listener.start()

    @property
    def active_action_id(self) -> str | None:
        with self._lock:
            return self._active_action_id

    def _on_key_press(self, key: object) -> None:
        if self._keyboard is not None and key == self._keyboard.Key.f8:
            self.emergency_stop("F8 emergency stop")
            return
        with self._lock:
            if self._active_action_id is not None and key not in self._synthetic_keys:
                self._external_input_during_action = True

    @property
    def external_input_during_action(self) -> bool:
        with self._lock:
            return self._external_input_during_action

    @property
    def attribution_state(self) -> tuple[str | None, bool]:
        with self._lock:
            return self._active_action_id, self._external_input_during_action

    @staticmethod
    def _assert_minecraft_focused() -> None:
        try:
            result = subprocess.run(
                ["xdotool", "getwindowfocus", "getwindowname"],
                capture_output=True,
                text=True,
                timeout=1.0,
                check=False,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired) as error:
            raise RuntimeError(
                "Keyboard control requires xdotool and an X11 Minecraft window; refusing to send global keys."
            ) from error
        if result.returncode != 0 or "minecraft" not in result.stdout.casefold():
            raise RuntimeError(
                "Minecraft is not the focused window; refusing to send keyboard input."
            )

    def execute(
        self, action_id: str, keys: tuple[str, ...], hold_seconds: float, *,
        delay_seconds: float = 0.0, allow_unbounded_hold: bool = False,
        wait_for_focus: bool = False,
    ) -> None:
        if not self.enabled:
            raise RuntimeError("action execution is disabled; restart with --enable-actions")
        if self.stopped.is_set():
            raise RuntimeError("emergency stop is latched; restart Eru to re-arm")
        if not isinstance(action_id, str) or not action_id.strip():
            raise ValueError("action_id must be non-empty text")
        if (
            not keys
            or len(keys) > 3
            or len(set(keys)) != len(keys)
            or any(key not in SAFE_KEYS for key in keys)
        ):
            raise ValueError(
                "actions need 1-3 unique keys selected from the safe allowlist: "
                + ", ".join(sorted(SAFE_KEYS))
            )
        duration = _number(hold_seconds, "hold_seconds")
        delay = _number(delay_seconds, "delay_seconds")
        if duration <= 0:
            raise ValueError("hold_seconds must be greater than 0")
        if not allow_unbounded_hold and duration > MAX_ACTION_SECONDS:
            raise ValueError(f"hold_seconds must be greater than 0 and at most {MAX_ACTION_SECONDS}")
        if delay < 0:
            raise ValueError("delay_seconds must be zero or greater")
        assert self._keyboard is not None
        if not wait_for_focus:
            self._assert_minecraft_focused()
        resolved = [self._resolve_key(key) for key in keys]
        with self._lock:
            if self._active_action_id is not None:
                raise RuntimeError("another Minecraft action is already running")
            self._active_action_id = action_id
            self._external_input_during_action = False
        try:
            if wait_for_focus:
                print(
                    "[ERU] Force move queued. Switch focus to the Minecraft window; "
                    "movement starts only after Minecraft is detected. Press F8 to cancel.",
                    flush=True,
                )
                while not self.stopped.is_set():
                    try:
                        self._assert_minecraft_focused()
                        break
                    except RuntimeError as error:
                        if "not the focused window" not in str(error):
                            raise
                        self.stopped.wait(0.1)
                if self.stopped.is_set():
                    return

            delay_started = time.monotonic()
            next_focus_check = delay_started + 0.1
            while not self.stopped.is_set() and time.monotonic() - delay_started < delay:
                now = time.monotonic()
                if now >= next_focus_check:
                    try:
                        self._assert_minecraft_focused()
                    except RuntimeError:
                        self.emergency_stop("Minecraft lost focus during force-move delay")
                        break
                    next_focus_check = now + 0.1
                remaining = delay - (now - delay_started)
                self.stopped.wait(min(max(remaining, 0.0), 0.02))
            if self.stopped.is_set():
                return
            self._assert_minecraft_focused()
            with self._lock:
                for key in resolved:
                    if self.stopped.is_set():
                        break
                    self._synthetic_keys.add(key)
                    self._controller.press(key)
                    self._held.add(key)
                    if self.stopped.is_set():
                        self._release_all_locked()
                        break
            hold_started = time.monotonic()
            next_focus_check = hold_started + 0.1
            while not self.stopped.is_set() and time.monotonic() - hold_started < duration:
                now = time.monotonic()
                if now >= next_focus_check:
                    try:
                        self._assert_minecraft_focused()
                    except RuntimeError:
                        self.emergency_stop("Minecraft lost focus")
                        break
                    next_focus_check = now + 0.1
                remaining = duration - (now - hold_started)
                self.stopped.wait(min(max(remaining, 0.0), 0.02))
        finally:
            with self._lock:
                self._release_all_locked()
                self._active_action_id = None
                self._external_input_during_action = False

    def _resolve_key(self, name: str) -> object:
        assert self._keyboard is not None
        if name == "space":
            return self._keyboard.Key.space
        if name == "shift":
            return self._keyboard.Key.shift
        if len(name) == 1:
            return self._keyboard.KeyCode.from_char(name)
        raise ValueError(f"unsupported key: {name}")

    def _release_all_locked(self) -> None:
        failures: list[str] = []
        for key in tuple(self._held):
            try:
                self._controller.release(key)
            except Exception as error:
                failures.append(str(error))
            finally:
                self._held.discard(key)
                self._synthetic_keys.discard(key)
        if failures:
            print(
                "[ERU STOP WARNING] One or more key-release calls failed: "
                + "; ".join(failures),
                flush=True,
            )

    def release_all(self) -> None:
        with self._lock:
            if self.enabled:
                self._release_all_locked()

    def emergency_stop(self, reason: str = "emergency stop") -> None:
        self.stopped.set()
        self.release_all()
        print(f"\n[ERU STOPPED] {reason}. All held keys released; no further actions will run.", flush=True)

    def close(self) -> None:
        self.emergency_stop("shutdown")
        if self._listener is not None:
            self._listener.stop()


class MinecraftAgentRuntime:
    def __init__(
        self,
        *,
        database: str | Path = "data/minecraft_agent.sqlite",
        keyboard: MinecraftKeyboardController | None = None,
        on_snapshot: Callable[[MinecraftRawSnapshot, tuple[MinecraftEvent, ...]], None] | None = None,
    ) -> None:
        self.store = MinecraftObservationStore(database)
        self.keyboard = keyboard or MinecraftKeyboardController(enabled=False)
        self.tracker = MinecraftEventTracker()
        self.on_snapshot = on_snapshot
        self.snapshots_received = 0
        self._receive_lock = threading.Lock()

    def receive(self, payload: object) -> MinecraftRawSnapshot:
        snapshot = MinecraftRawSnapshot.parse(payload)
        with self._receive_lock:
            active_action_id, external_input = self.keyboard.attribution_state
            events = self.tracker.update(
                snapshot,
                active_action_id=active_action_id,
                external_input_during_action=external_input,
            )
            row_id = self.store.record(snapshot, events)
            self.snapshots_received += 1
        if self.on_snapshot is not None:
            self.on_snapshot(snapshot, events)
        else:
            print(
                f"[Minecraft #{row_id}] {snapshot.dimension or 'dimension unknown'} "
                f"pos={tuple(round(v, 2) for v in snapshot.player_position)} "
                f"biome={snapshot.biome or 'unknown'} "
                f"health={snapshot.player.get('health', '?')} "
                f"entities={len(snapshot.entities)} blocks={len(snapshot.blocks)}",
                flush=True,
            )
            for event in events:
                print(f"  - {event.kind} [{event.attribution}] {event.detail}", flush=True)
        return snapshot

    def execute_action(
        self,
        action_id: str,
        keys: tuple[str, ...],
        hold_seconds: float,
        *,
        reason: str,
        expected_effects: tuple[str, ...] = (),
        delay_seconds: float = 0.0,
        force_move: bool = False,
    ) -> str:
        if not isinstance(action_id, str) or not action_id.strip():
            raise ValueError("action_id must be non-empty text")
        if (
            not keys
            or len(keys) > 3
            or len(set(keys)) != len(keys)
            or any(key not in SAFE_KEYS for key in keys)
        ):
            raise ValueError("actions need 1-3 unique keys from the safe allowlist")
        duration = _number(hold_seconds, "hold_seconds")
        delay = _number(delay_seconds, "delay_seconds")
        if duration <= 0 or (not force_move and duration > MAX_ACTION_SECONDS):
            raise ValueError("hold_seconds must be greater than 0" + ("" if force_move else f" and at most {MAX_ACTION_SECONDS}"))
        if delay < 0:
            raise ValueError("delay_seconds must be zero or greater")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("every Minecraft action needs an explicit reason")
        if not isinstance(expected_effects, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in expected_effects
        ):
            raise ValueError("expected_effects must be a tuple of non-empty strings")
        logged_reason = reason.strip()
        if delay:
            logged_reason += f" | start delay={delay:g}s"
        if force_move:
            logged_reason += " | unbounded force-move duration enabled"
        self.store.start_action(
            action_id, keys, duration, logged_reason, expected_effects
        )
        try:
            self.keyboard.execute(
                action_id, keys, duration, delay_seconds=delay,
                allow_unbounded_hold=force_move,
                wait_for_focus=force_move,
            )
        except Exception:
            self.store.finish_action(action_id, "FAILED")
            raise
        status = "STOPPED" if self.keyboard.stopped.is_set() else "COMPLETED_INPUT"
        self.store.finish_action(action_id, status)
        return status

    def close(self) -> None:
        try:
            self.keyboard.close()
        finally:
            self.store.close()


@dataclass(frozen=True)
class MinecraftActionBinding:
    """Map one explicit Eru planner action name to a bounded keyboard input."""

    action_name: str
    keys: tuple[str, ...]
    hold_seconds: float

    def __post_init__(self) -> None:
        if not isinstance(self.action_name, str) or not self.action_name.strip():
            raise ValueError("action binding name must be non-empty text")
        if (
            not self.keys
            or len(self.keys) > 3
            or len(set(self.keys)) != len(self.keys)
            or any(key not in SAFE_KEYS for key in self.keys)
        ):
            raise ValueError("action bindings need 1-3 unique keys from the safe allowlist")
        duration = _number(self.hold_seconds, "hold_seconds")
        if duration <= 0 or duration > MAX_ACTION_SECONDS:
            raise ValueError(f"hold_seconds must be greater than 0 and at most {MAX_ACTION_SECONDS}")


@dataclass(frozen=True)
class MinecraftPlanExecution:
    action_id: str
    action_name: str
    status: str
    expected_effects: tuple[str, ...]


class MinecraftPlanExecutor:
    """Execute only the first step of a supported Eru plan, then require re-observation."""

    def __init__(self, runtime: MinecraftAgentRuntime) -> None:
        self.runtime = runtime

    def execute_next(
        self,
        plan: object,
        bindings: Mapping[str, MinecraftActionBinding],
        *,
        reason: str,
    ) -> MinecraftPlanExecution | None:
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("plan execution needs an explicit reason")
        if getattr(plan, "found", False) is not True:
            raise ValueError("cannot execute a plan that Eru did not find")
        steps = getattr(plan, "steps", None)
        if not isinstance(steps, (tuple, list)):
            raise TypeError("Eru plan steps must be a tuple or list")
        if not steps:
            return None
        step = steps[0]
        action_name = getattr(step, "action", None)
        if not isinstance(action_name, str) or action_name not in bindings:
            raise ValueError(f"no keyboard binding registered for planned action: {action_name!r}")
        binding = bindings[action_name]
        if binding.action_name != action_name:
            raise ValueError("action binding key and declared action name do not match")
        raw_bindings = getattr(step, "bindings", ())
        if not isinstance(raw_bindings, (tuple, list)):
            raise TypeError("planned step bindings must be a tuple or list")
        binding_text = ", ".join(f"{key}={value}" for key, value in raw_bindings)
        step_reason = (
            f"{reason.strip()} | Eru plan step: {action_name}"
            + (f" | variables: {binding_text}" if binding_text else "")
        )
        action_id = f"eru-minecraft-{uuid4()}"
        expected = tuple(str(item) for item in getattr(step, "effects", ()))
        status = self.runtime.execute_action(
            action_id,
            binding.keys,
            binding.hold_seconds,
            reason=step_reason,
            expected_effects=expected,
        )
        return MinecraftPlanExecution(action_id, action_name, status, expected)


class _SnapshotHandler(BaseHTTPRequestHandler):
    runtime: MinecraftAgentRuntime

    def do_POST(self) -> None:
        if self.path not in ("/", "/snapshot"):
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_error(400, "invalid Content-Length")
            return
        if length <= 0 or length > MAX_BODY_BYTES:
            self.send_error(413, "snapshot body must be between 1 byte and 2 MiB")
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            snapshot = MinecraftRawSnapshot.parse(payload)
            self.runtime.receive(snapshot.raw)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as error:
            self.send_error(400, str(error))
            return
        self.send_response(204)
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        return


class MinecraftSnapshotServer:
    """Loopback-only HTTP POST receiver for the Fabric telemetry mod."""

    def __init__(
        self,
        runtime: MinecraftAgentRuntime,
        host: str = "127.0.0.1",
        port: int = 25580,
    ) -> None:
        if host not in ("127.0.0.1", "localhost"):
            raise ValueError("Minecraft telemetry receiver must bind to loopback only")
        handler = type(
            "BoundMinecraftSnapshotHandler",
            (_SnapshotHandler,),
            {"runtime": runtime},
        )
        self.server = ThreadingHTTPServer((host, port), handler)
        self.server.daemon_threads = True

    @property
    def address(self) -> tuple[str, int]:
        host, port = self.server.server_address[:2]
        return str(host), int(port)

    def serve_forever(self) -> None:
        self.server.serve_forever(poll_interval=0.1)

    def shutdown(self) -> None:
        self.server.shutdown()
        self.server.server_close()



class MinecraftSnapshotPoller:
    """Poll a loopback Minecraft JSON socket and feed fresh snapshots to Eru.

    The current Fabric mod exposes a raw JSON response (without HTTP headers)
    after a GET request. This client reads until one complete JSON object is
    available, so it also works if the mod keeps the socket open for streaming.
    """

    def __init__(
        self,
        runtime: MinecraftAgentRuntime,
        host: str = "127.0.0.1",
        port: int = 25580,
        *,
        interval_seconds: float = 0.25,
        timeout_seconds: float = 2.0,
        on_error: Callable[[Exception], None] | None = None,
    ) -> None:
        if host not in ("127.0.0.1", "localhost"):
            raise ValueError("Minecraft snapshot polling must target loopback only")
        interval = _number(interval_seconds, "interval_seconds")
        timeout = _number(timeout_seconds, "timeout_seconds")
        if interval < 0.05 or interval > 5.0:
            raise ValueError("interval_seconds must be between 0.05 and 5 seconds")
        if timeout <= 0 or timeout > 10.0:
            raise ValueError("timeout_seconds must be greater than 0 and at most 10 seconds")
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError("port must be an integer from 1 to 65535")
        self.runtime = runtime
        self.host = host
        self.port = port
        self.interval_seconds = interval
        self.timeout_seconds = timeout
        self.on_error = on_error
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_observed_at_ms: int | None = None
        self._error_active = False

    def fetch_payload(self) -> dict[str, Any]:
        """Fetch one complete JSON object without waiting for socket EOF."""
        received = bytearray()
        decoder = json.JSONDecoder()
        with socket.create_connection(
            (self.host, self.port), timeout=self.timeout_seconds
        ) as connection:
            connection.settimeout(self.timeout_seconds)
            request = (
                f"GET / HTTP/1.0\r\nHost: {self.host}\r\n"
                "Connection: close\r\n\r\n"
            ).encode("ascii")
            connection.sendall(request)
            while True:
                chunk = connection.recv(65536)
                if not chunk:
                    break
                received.extend(chunk)
                if len(received) > MAX_BODY_BYTES:
                    raise ValueError("Minecraft snapshot response exceeds 2 MiB")

                body = bytes(received)
                if body.startswith(b"HTTP/"):
                    separator = body.find(b"\r\n\r\n")
                    if separator < 0:
                        continue
                    status_line = body.split(b"\r\n", 1)[0]
                    if b" 200 " not in status_line:
                        raise ValueError(
                            f"Minecraft snapshot server returned {status_line!r}"
                        )
                    body = body[separator + 4:]
                try:
                    text = body.decode("utf-8")
                except UnicodeDecodeError:
                    continue
                try:
                    payload, _ = decoder.raw_decode(text.lstrip())
                except json.JSONDecodeError:
                    continue
                if not isinstance(payload, dict):
                    raise ValueError("Minecraft snapshot response must be a JSON object")
                return payload

        if not received:
            raise ValueError("Minecraft snapshot server returned an empty response")
        raise ValueError("Minecraft snapshot server closed before a complete JSON object arrived")

    def poll_once(self) -> bool:
        """Ingest one new timestamped snapshot; return False for a duplicate."""
        payload = self.fetch_payload()
        snapshot = MinecraftRawSnapshot.parse(payload)
        if (
            self._last_observed_at_ms is not None
            and snapshot.observed_at_ms <= self._last_observed_at_ms
        ):
            return False
        self.runtime.receive(snapshot.raw)
        self._last_observed_at_ms = snapshot.observed_at_ms
        return True

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                received = self.poll_once()
                if self._error_active:
                    print("[Eru] Minecraft snapshot connection restored.", flush=True)
                    self._error_active = False
                if not received:
                    self._stop.wait(self.interval_seconds)
                    continue
            except Exception as error:
                if not self._error_active:
                    message = f"[Eru] Waiting for Minecraft snapshot server: {error}"
                    if self.on_error is not None:
                        self.on_error(error)
                    else:
                        print(message, flush=True)
                    self._error_active = True
            self._stop.wait(self.interval_seconds)

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            raise RuntimeError("Minecraft snapshot poller is already running")
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="eru-minecraft-poller", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.timeout_seconds + 1.0)
            self._thread = None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Connect Eru to the local Minecraft telemetry mod.")
    parser.add_argument("--host", default="127.0.0.1", help="Loopback address only (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=25580)
    parser.add_argument("--database", default="data/minecraft_agent.sqlite")
    parser.add_argument(
        "--enable-actions", action="store_true",
        help="Enable guarded keyboard injection; observation-only is the default.",
    )
    args = parser.parse_args(argv)
    keyboard = MinecraftKeyboardController(enabled=args.enable_actions)
    runtime = MinecraftAgentRuntime(database=args.database, keyboard=keyboard)
    server = MinecraftSnapshotServer(runtime, args.host, args.port)
    print(f"Eru Minecraft bridge listening on http://{server.address[0]}:{server.address[1]}/", flush=True)
    print("Observation mode: " + ("ACTION INPUT ENABLED" if args.enable_actions else "read-only"), flush=True)
    if args.enable_actions:
        print("Emergency stop: press F8 or press Ctrl+C in this terminal.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nCtrl+C received; stopping Eru and releasing keys.", flush=True)
    finally:
        server.shutdown()
        runtime.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
