"""Typed autobiographical relationships and durable waypoint lifecycle.

This module extends Memory Core without changing its record schema. Memory records
remain the source objects; this module adds explicit, provenance-bearing links and
a lifecycle for waypoint records. Links are navigational memory structure, not
automatic proof of the propositions described by their endpoints.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import sqlite3
from typing import Iterable
from uuid import uuid4

from eru.knowledge.stores.memory_core import (
    EpistemicStatus,
    LongTermMemoryStore,
    MemoryOrigin,
    MemoryRecord,
    MemoryKind,
)



@dataclass(frozen=True)
class WorkingContextSnapshot:
    """One ephemeral, scoped observation snapshot; never persisted implicitly."""

    id: str
    environment_id: str
    scope: str
    values: tuple[tuple[str, str], ...]
    source: str
    observed_at: str
    related_memory_ids: tuple[str, ...] = ()


class WorkingContextMemory:
    """Bounded in-memory context for the current environment and active task.

    Scopes are caller-defined (for example LOCAL_AREA, INVENTORY, PATHFINDING,
    or ACTIVE_TASK). The class does not assume Minecraft or any other adapter.
    """

    def __init__(self, capacity: int = 64) -> None:
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
            raise ValueError("working-context capacity must be a positive integer")
        self.capacity = capacity
        self._frames: OrderedDict[str, WorkingContextSnapshot] = OrderedDict()

    def put(
        self,
        environment_id: str,
        scope: str,
        values: Iterable[tuple[str, str]],
        *,
        source: str,
        observed_at: str | None = None,
        related_memory_ids: Iterable[str] = (),
        snapshot_id: str | None = None,
    ) -> WorkingContextSnapshot:
        if not isinstance(environment_id, str) or not environment_id.strip():
            raise ValueError("environment_id must be non-empty")
        if not isinstance(scope, str) or not scope.strip():
            raise ValueError("scope must be non-empty")
        if not isinstance(source, str) or not source.strip():
            raise ValueError("source must be non-empty")
        pairs = tuple(values)
        if any(
            not isinstance(pair, (tuple, list)) or len(pair) != 2
            or not all(isinstance(part, str) and part.strip() for part in pair)
            for pair in pairs
        ):
            raise ValueError("context values must be non-empty string key/value pairs")
        keys = [pair[0] for pair in pairs]
        if len(keys) != len(set(keys)):
            raise ValueError("context value keys must be unique")
        related = tuple(related_memory_ids)
        if any(not isinstance(item, str) or not item.strip() for item in related):
            raise ValueError("related memory IDs must be non-empty strings")
        timestamp = _now() if observed_at is None else observed_at
        try:
            parsed = datetime.fromisoformat(timestamp)
        except (TypeError, ValueError) as error:
            raise ValueError("observed_at must be a timezone-aware ISO-8601 timestamp") from error
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("observed_at must include a timezone offset")
        identifier = str(uuid4()) if snapshot_id is None else snapshot_id
        if not isinstance(identifier, str) or not identifier.strip():
            raise ValueError("snapshot_id must be non-empty")
        if identifier in self._frames:
            raise ValueError(f"working-context snapshot already exists: {identifier}")
        frame = WorkingContextSnapshot(
            identifier, environment_id.strip(), scope.strip(),
            tuple((key.strip(), value.strip()) for key, value in pairs),
            source.strip(), timestamp, tuple(dict.fromkeys(related)),
        )
        self._frames[identifier] = frame
        while len(self._frames) > self.capacity:
            self._frames.popitem(last=False)
        return frame

    def get(self, snapshot_id: str) -> WorkingContextSnapshot:
        try:
            frame = self._frames.pop(snapshot_id)
        except KeyError as error:
            raise KeyError(f"unknown working-context snapshot: {snapshot_id}") from error
        self._frames[snapshot_id] = frame
        return frame

    def latest(
        self, *, environment_id: str | None = None, scope: str | None = None
    ) -> WorkingContextSnapshot | None:
        for frame in reversed(self._frames.values()):
            if environment_id is not None and frame.environment_id != environment_id:
                continue
            if scope is not None and frame.scope != scope:
                continue
            return frame
        return None

    def recent(
        self, *, environment_id: str | None = None, scope: str | None = None,
        limit: int = 10,
    ) -> tuple[WorkingContextSnapshot, ...]:
        if limit < 1:
            raise ValueError("limit must be positive")
        frames = [
            frame for frame in reversed(self._frames.values())
            if (environment_id is None or frame.environment_id == environment_id)
            and (scope is None or frame.scope == scope)
        ]
        return tuple(frames[:limit])

    def expire_before(self, timestamp: str) -> tuple[str, ...]:
        try:
            cutoff = datetime.fromisoformat(timestamp)
        except (TypeError, ValueError) as error:
            raise ValueError("timestamp must be a timezone-aware ISO-8601 timestamp") from error
        if cutoff.tzinfo is None or cutoff.utcoffset() is None:
            raise ValueError("timestamp must include a timezone offset")
        expired = []
        for identifier, frame in tuple(self._frames.items()):
            observed = datetime.fromisoformat(frame.observed_at)
            if observed < cutoff:
                expired.append(identifier)
                del self._frames[identifier]
        return tuple(expired)

    def clear(self) -> None:
        self._frames.clear()

    def ids(self) -> tuple[str, ...]:
        return tuple(self._frames)

    def __len__(self) -> int:
        return len(self._frames)


class MemoryRelationKind(str, Enum):
    RELATED_TO = "RELATED_TO"
    PART_OF = "PART_OF"
    ABOUT = "ABOUT"
    SUPPORTS = "SUPPORTS"
    CONTRADICTS = "CONTRADICTS"
    DEPENDS_ON = "DEPENDS_ON"
    CAUSED_BY = "CAUSED_BY"
    EXPERIENCED_WITH = "EXPERIENCED_WITH"
    SIGNIFICANT_TO = "SIGNIFICANT_TO"
    WORKS_TOWARD = "WORKS_TOWARD"
    BLOCKED_BY = "BLOCKED_BY"
    CORRECTS = "CORRECTS"
    SUPERSEDES = "SUPERSEDES"
    TARGETS = "TARGETS"


class WaypointStatus(str, Enum):
    PLANNED = "PLANNED"
    ACTIVE = "ACTIVE"
    BLOCKED = "BLOCKED"
    PAUSED = "PAUSED"
    ACHIEVED = "ACHIEVED"
    ABANDONED = "ABANDONED"


@dataclass(frozen=True)
class MemoryLink:
    id: int
    source_memory_id: str
    relation: MemoryRelationKind
    target_memory_id: str
    origin: MemoryOrigin
    epistemic_status: EpistemicStatus
    source: str
    importance: float
    created_at: str
    active: bool


@dataclass(frozen=True)
class MemoryLinkEvent:
    event_id: int
    link_id: int
    event_type: str
    note: str
    occurred_at: str


@dataclass(frozen=True)
class MemoryTraversalResult:
    record: MemoryRecord
    depth: int
    link_ids: tuple[int, ...]
    relationships: tuple[MemoryRelationKind, ...]


@dataclass(frozen=True)
class WaypointRecord:
    memory: MemoryRecord
    status: WaypointStatus
    target_memory_id: str | None
    due_at: str | None
    completed_at: str | None
    updated_at: str


@dataclass(frozen=True)
class WaypointEvent:
    event_id: int
    memory_id: str
    old_status: WaypointStatus | None
    new_status: WaypointStatus
    note: str
    occurred_at: str


_WAYPOINT_TRANSITIONS = {
    WaypointStatus.PLANNED: {
        WaypointStatus.ACTIVE, WaypointStatus.PAUSED, WaypointStatus.ABANDONED,
    },
    WaypointStatus.ACTIVE: {
        WaypointStatus.BLOCKED, WaypointStatus.PAUSED,
        WaypointStatus.ACHIEVED, WaypointStatus.ABANDONED,
    },
    WaypointStatus.BLOCKED: {
        WaypointStatus.ACTIVE, WaypointStatus.PAUSED, WaypointStatus.ABANDONED,
    },
    WaypointStatus.PAUSED: {
        WaypointStatus.PLANNED, WaypointStatus.ACTIVE, WaypointStatus.ABANDONED,
    },
    WaypointStatus.ACHIEVED: set(),
    WaypointStatus.ABANDONED: set(),
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_due_at(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError("due_at must be a non-empty timezone-aware ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise ValueError("due_at must be a valid ISO-8601 timestamp") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("due_at must include a timezone offset")
    return value


class MemoryStructureStore:
    """Typed links and waypoint history sharing a Memory Core SQLite database."""

    def __init__(self, memory: LongTermMemoryStore) -> None:
        if not isinstance(memory, LongTermMemoryStore):
            raise TypeError("memory must be a LongTermMemoryStore")
        if memory.path == ":memory:":
            raise ValueError("MemoryStructureStore requires a file-backed LongTermMemoryStore")
        self.memory = memory
        self._connection = sqlite3.connect(memory.path)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys=ON")
        self._connection.execute("PRAGMA busy_timeout=5000")
        self._connection.execute("PRAGMA synchronous=FULL")
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS memory_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_memory_id TEXT NOT NULL REFERENCES memory_records(id),
                relation TEXT NOT NULL,
                target_memory_id TEXT NOT NULL REFERENCES memory_records(id),
                origin TEXT NOT NULL,
                epistemic_status TEXT NOT NULL,
                source TEXT NOT NULL,
                importance REAL NOT NULL CHECK (importance >= 0 AND importance <= 1),
                created_at TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
                CHECK (source_memory_id <> target_memory_id)
            );
            CREATE INDEX IF NOT EXISTS memory_links_source
                ON memory_links(source_memory_id, active);
            CREATE INDEX IF NOT EXISTS memory_links_target
                ON memory_links(target_memory_id, active);
            CREATE TABLE IF NOT EXISTS memory_link_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                link_id INTEGER NOT NULL REFERENCES memory_links(id),
                event_type TEXT NOT NULL,
                note TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS memory_waypoints (
                memory_id TEXT PRIMARY KEY REFERENCES memory_records(id),
                status TEXT NOT NULL,
                target_memory_id TEXT REFERENCES memory_records(id),
                due_at TEXT,
                completed_at TEXT,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS memory_waypoint_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                memory_id TEXT NOT NULL REFERENCES memory_waypoints(memory_id),
                old_status TEXT,
                new_status TEXT NOT NULL,
                note TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            );
            """
        )
        self._connection.commit()

    def _active_record(self, memory_id: str) -> MemoryRecord:
        record = self.memory.get(memory_id, include_archived=False)
        if self.memory.supersession_for(memory_id)[0] is not None:
            raise KeyError(f"superseded memory is not active: {memory_id}")
        return record

    def add_link(
        self,
        source_memory_id: str,
        relation: MemoryRelationKind,
        target_memory_id: str,
        *,
        origin: MemoryOrigin,
        source: str,
        epistemic_status: EpistemicStatus = EpistemicStatus.UNKNOWN,
        importance: float = 0.5,
    ) -> MemoryLink:
        if not isinstance(relation, MemoryRelationKind):
            raise TypeError("relation must be a MemoryRelationKind")
        if not isinstance(origin, MemoryOrigin):
            raise TypeError("origin must be a MemoryOrigin")
        if not isinstance(epistemic_status, EpistemicStatus):
            raise TypeError("epistemic_status must be an EpistemicStatus")
        if not isinstance(source, str) or not source.strip():
            raise ValueError("link source must be non-empty")
        if not 0.0 <= float(importance) <= 1.0:
            raise ValueError("importance must be between 0 and 1")
        if source_memory_id == target_memory_id:
            raise ValueError("a memory cannot link to itself")
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            self._active_record(source_memory_id)
            self._active_record(target_memory_id)
            cursor = self._connection.execute(
                """INSERT INTO memory_links (
                    source_memory_id, relation, target_memory_id, origin,
                    epistemic_status, source, importance, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (source_memory_id, relation.value, target_memory_id, origin.value,
                 epistemic_status.value, source.strip(), float(importance), _now()),
            )
            link_id = int(cursor.lastrowid)
            self._record_link_event(link_id, "CREATED", "")
            link = self.get_link(link_id)
        return link

    def get_link(self, link_id: int, *, include_inactive: bool = True) -> MemoryLink:
        row = self._connection.execute(
            "SELECT * FROM memory_links WHERE id=?", (link_id,)
        ).fetchone()
        if row is None or (not row["active"] and not include_inactive):
            raise KeyError(f"unknown active memory link: {link_id}")
        return self._link_from_row(row)

    def links_from(
        self, memory_id: str, *, relation: MemoryRelationKind | None = None,
        include_inactive: bool = False,
    ) -> tuple[MemoryLink, ...]:
        self.memory.get(memory_id)
        clauses = ["source_memory_id=?"]
        values: list[object] = [memory_id]
        if relation is not None:
            if not isinstance(relation, MemoryRelationKind):
                raise TypeError("relation must be a MemoryRelationKind")
            clauses.append("relation=?")
            values.append(relation.value)
        if not include_inactive:
            clauses.append("active=1")
        rows = self._connection.execute(
            "SELECT * FROM memory_links WHERE " + " AND ".join(clauses)
            + " ORDER BY id", values
        ).fetchall()
        return tuple(self._link_from_row(row) for row in rows)

    def links_to(
        self, memory_id: str, *, relation: MemoryRelationKind | None = None,
        include_inactive: bool = False,
    ) -> tuple[MemoryLink, ...]:
        self.memory.get(memory_id)
        clauses = ["target_memory_id=?"]
        values: list[object] = [memory_id]
        if relation is not None:
            if not isinstance(relation, MemoryRelationKind):
                raise TypeError("relation must be a MemoryRelationKind")
            clauses.append("relation=?")
            values.append(relation.value)
        if not include_inactive:
            clauses.append("active=1")
        rows = self._connection.execute(
            "SELECT * FROM memory_links WHERE " + " AND ".join(clauses)
            + " ORDER BY id", values
        ).fetchall()
        return tuple(self._link_from_row(row) for row in rows)

    def retract_link(self, link_id: int, *, note: str) -> MemoryLink:
        if not isinstance(note, str) or not note.strip():
            raise ValueError("a non-empty retraction note is required")
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            link = self.get_link(link_id)
            if not link.active:
                raise ValueError("memory link is already inactive")
            self._connection.execute(
                "UPDATE memory_links SET active=0 WHERE id=?", (link_id,)
            )
            self._record_link_event(link_id, "RETRACTED", note.strip())
            updated = self.get_link(link_id)
        return updated

    def link_events(self, link_id: int) -> tuple[MemoryLinkEvent, ...]:
        self.get_link(link_id)
        rows = self._connection.execute(
            "SELECT * FROM memory_link_events WHERE link_id=? ORDER BY event_id",
            (link_id,),
        ).fetchall()
        return tuple(MemoryLinkEvent(
            row["event_id"], row["link_id"], row["event_type"],
            row["note"], row["occurred_at"],
        ) for row in rows)

    def traverse(
        self, memory_id: str, *, max_depth: int = 2,
        relation: MemoryRelationKind | None = None, limit: int = 100,
    ) -> tuple[MemoryTraversalResult, ...]:
        """Navigate explicitly stored links in either direction; never infer links."""
        self._active_record(memory_id)
        if max_depth < 1 or limit < 1:
            raise ValueError("max_depth and limit must be positive")
        if relation is not None and not isinstance(relation, MemoryRelationKind):
            raise TypeError("relation must be a MemoryRelationKind")
        visited = {memory_id}
        frontier = [(memory_id, (), ())]
        results: list[MemoryTraversalResult] = []
        for depth in range(1, max_depth + 1):
            next_frontier = []
            for current, path_ids, path_relations in frontier:
                links = self.links_from(current, relation=relation) + self.links_to(
                    current, relation=relation
                )
                for link in links:
                    neighbor = (
                        link.target_memory_id if link.source_memory_id == current
                        else link.source_memory_id
                    )
                    if neighbor in visited:
                        continue
                    try:
                        record = self._active_record(neighbor)
                    except KeyError:
                        # Keep the historical link, but do not traverse into an
                        # archived or otherwise inactive endpoint.
                        continue
                    visited.add(neighbor)
                    link_ids = path_ids + (link.id,)
                    relationships = path_relations + (link.relation,)
                    results.append(MemoryTraversalResult(
                        record, depth, link_ids, relationships
                    ))
                    next_frontier.append((neighbor, link_ids, relationships))
                    if len(results) >= limit:
                        return tuple(results)
            frontier = next_frontier
            if not frontier:
                break
        return tuple(results)

    def create_waypoint(
        self, memory_id: str, *, target_memory_id: str | None = None,
        due_at: str | None = None,
    ) -> WaypointRecord:
        due_at = _validate_due_at(due_at)
        timestamp = _now()
        try:
            with self._connection:
                self._connection.execute("BEGIN IMMEDIATE")
                record = self._active_record(memory_id)
                if record.kind is not MemoryKind.WAYPOINT:
                    raise ValueError("waypoint memory must have kind WAYPOINT")
                if target_memory_id is not None:
                    self._active_record(target_memory_id)
                    if target_memory_id == memory_id:
                        raise ValueError("a waypoint cannot target itself")
                self._connection.execute(
                    """INSERT INTO memory_waypoints
                       (memory_id, status, target_memory_id, due_at, completed_at, updated_at)
                       VALUES (?, ?, ?, ?, NULL, ?)""",
                    (memory_id, WaypointStatus.PLANNED.value, target_memory_id, due_at, timestamp),
                )
                self._record_waypoint_event(memory_id, None, WaypointStatus.PLANNED, "created")
                waypoint = self.get_waypoint(memory_id)
        except sqlite3.IntegrityError as error:
            existing = self._connection.execute(
                "SELECT 1 FROM memory_waypoints WHERE memory_id=?", (memory_id,)
            ).fetchone()
            if existing is not None:
                raise ValueError(f"waypoint already exists: {memory_id}") from error
            raise
        return waypoint

    def get_waypoint(self, memory_id: str) -> WaypointRecord:
        row = self._connection.execute(
            "SELECT * FROM memory_waypoints WHERE memory_id=?", (memory_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"unknown waypoint: {memory_id}")
        return self._waypoint_from_row(row)

    def list_waypoints(
        self, *, status: WaypointStatus | None = None, limit: int = 100
    ) -> tuple[WaypointRecord, ...]:
        if limit < 1:
            raise ValueError("limit must be positive")
        if status is not None and not isinstance(status, WaypointStatus):
            raise TypeError("status must be a WaypointStatus")
        query = "SELECT * FROM memory_waypoints"
        values: list[object] = []
        if status is not None:
            query += " WHERE status=?"
            values.append(status.value)
        query += " ORDER BY updated_at DESC, memory_id LIMIT ?"
        values.append(limit)
        rows = self._connection.execute(query, values).fetchall()
        results = []
        for row in rows:
            try:
                self._active_record(row["memory_id"])
            except KeyError:
                continue
            results.append(self._waypoint_from_row(row))
        return tuple(results)

    def transition_waypoint(
        self, memory_id: str, status: WaypointStatus, *, note: str
    ) -> WaypointRecord:
        if not isinstance(status, WaypointStatus):
            raise TypeError("status must be a WaypointStatus")
        if not isinstance(note, str) or not note.strip():
            raise ValueError("a non-empty transition note is required")
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            self._active_record(memory_id)
            current = self.get_waypoint(memory_id)
            if status not in _WAYPOINT_TRANSITIONS[current.status]:
                raise ValueError(
                    f"invalid waypoint transition: {current.status.value} -> {status.value}"
                )
            timestamp = _now()
            completed_at = timestamp if status is WaypointStatus.ACHIEVED else None
            self._connection.execute(
                """UPDATE memory_waypoints SET status=?, completed_at=?, updated_at=?
                   WHERE memory_id=?""",
                (status.value, completed_at, timestamp, memory_id),
            )
            self._record_waypoint_event(memory_id, current.status, status, note.strip())
            updated = self.get_waypoint(memory_id)
        return updated

    def waypoint_events(self, memory_id: str) -> tuple[WaypointEvent, ...]:
        self.get_waypoint(memory_id)
        rows = self._connection.execute(
            "SELECT * FROM memory_waypoint_events WHERE memory_id=? ORDER BY event_id",
            (memory_id,),
        ).fetchall()
        return tuple(WaypointEvent(
            row["event_id"], row["memory_id"],
            WaypointStatus(row["old_status"]) if row["old_status"] else None,
            WaypointStatus(row["new_status"]), row["note"], row["occurred_at"],
        ) for row in rows)

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "MemoryStructureStore":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _record_link_event(self, link_id: int, event_type: str, note: str) -> None:
        self._connection.execute(
            """INSERT INTO memory_link_events (link_id, event_type, note, occurred_at)
               VALUES (?, ?, ?, ?)""",
            (link_id, event_type, note, _now()),
        )

    def _record_waypoint_event(
        self, memory_id: str, old: WaypointStatus | None,
        new: WaypointStatus, note: str,
    ) -> None:
        self._connection.execute(
            """INSERT INTO memory_waypoint_events
               (memory_id, old_status, new_status, note, occurred_at)
               VALUES (?, ?, ?, ?, ?)""",
            (memory_id, old.value if old else None, new.value, note, _now()),
        )

    @staticmethod
    def _link_from_row(row: sqlite3.Row) -> MemoryLink:
        return MemoryLink(
            row["id"], row["source_memory_id"], MemoryRelationKind(row["relation"]),
            row["target_memory_id"], MemoryOrigin(row["origin"]),
            EpistemicStatus(row["epistemic_status"]), row["source"],
            float(row["importance"]), row["created_at"], bool(row["active"]),
        )

    def _waypoint_from_row(self, row: sqlite3.Row) -> WaypointRecord:
        return WaypointRecord(
            self.memory.get(row["memory_id"]), WaypointStatus(row["status"]),
            row["target_memory_id"], row["due_at"], row["completed_at"], row["updated_at"],
        )
