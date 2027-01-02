"""Inspectable autobiographical memory with separate working and long-term stores.

Memories preserve what Eru was told, observed, inferred, or explicitly confirmed.
A stored memory is a record of an experience or representation, not automatic proof
that the represented claim is true. Long-term storage is persistent; working memory
is bounded and intentionally disposable.
"""
from __future__ import annotations
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import json
import re
import sqlite3
from pathlib import Path
from typing import Iterable
from uuid import uuid4


class MemoryKind(str, Enum):
    PROJECT = "PROJECT"
    GOAL = "GOAL"
    RELATIONSHIP = "RELATIONSHIP"
    EXPERIENCE = "EXPERIENCE"
    CONCEPT = "CONCEPT"
    ATTITUDE = "ATTITUDE"
    WAYPOINT = "WAYPOINT"
    NOTE = "NOTE"


class MemoryOrigin(str, Enum):
    OBSERVED = "OBSERVED"
    TOLD = "TOLD"
    INFERRED = "INFERRED"
    SELF_RECORDED = "SELF_RECORDED"
    USER_CONFIRMED = "USER_CONFIRMED"


class EpistemicStatus(str, Enum):
    REPORTED = "REPORTED"
    OBSERVED = "OBSERVED"
    INFERRED = "INFERRED"
    ADJUDICATED = "ADJUDICATED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class MemoryDraft:
    kind: MemoryKind
    content: str
    origin: MemoryOrigin
    source: str
    epistemic_status: EpistemicStatus = EpistemicStatus.UNKNOWN
    importance: float = 0.5
    tags: tuple[str, ...] = ()
    related_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class MemoryRecord:
    id: str
    kind: MemoryKind
    content: str
    origin: MemoryOrigin
    source: str
    epistemic_status: EpistemicStatus
    importance: float
    tags: tuple[str, ...]
    related_ids: tuple[str, ...]
    created_at: str
    updated_at: str
    archived: bool = False


@dataclass(frozen=True)
class MemorySearchResult:
    record: MemoryRecord
    score: float
    matched_terms: tuple[str, ...]


@dataclass(frozen=True)
class MemoryEvent:
    """Append-only audit event preserving a memory's prior representations."""

    event_id: int
    memory_id: str
    event_type: str
    content_snapshot: str
    origin: MemoryOrigin
    epistemic_status: EpistemicStatus
    source: str
    occurred_at: str



@dataclass(frozen=True)
class MemorySupersession:
    """Append-only adjudication that one memory supersedes another."""
    supersession_id: int
    prior_memory_id: str
    successor_memory_id: str
    adjudicator: str
    source: str
    note: str
    occurred_at: str

@dataclass
class _WorkingEntry:
    draft: MemoryDraft
    memory_id: str
    created_at: str
    rehearsals: int = 0


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _terms(value: str) -> set[str]:
    return {term.casefold() for term in re.findall(r"[\w'-]+", value) if len(term) > 1}


class LongTermMemoryStore:
    """SQLite-backed memory records; no record is promoted into world truth."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self._connection = sqlite3.connect(self.path)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA busy_timeout=5000")
        self._connection.execute("PRAGMA foreign_keys=ON")
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS memory_records (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                content TEXT NOT NULL,
                origin TEXT NOT NULL,
                source TEXT NOT NULL,
                epistemic_status TEXT NOT NULL,
                importance REAL NOT NULL CHECK (importance >= 0 AND importance <= 1),
                tags_json TEXT NOT NULL,
                related_ids_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                archived INTEGER NOT NULL DEFAULT 0 CHECK (archived IN (0, 1))
            )
            """
        )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS memory_kind_status ON memory_records(kind, archived)"
        )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS memory_updated ON memory_records(updated_at)"
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS memory_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                memory_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                content_snapshot TEXT NOT NULL,
                origin TEXT NOT NULL,
                epistemic_status TEXT NOT NULL,
                source TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS memory_events_by_memory "
            "ON memory_events(memory_id, event_id)"
        )

        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS memory_supersessions (
                supersession_id INTEGER PRIMARY KEY AUTOINCREMENT,
                prior_memory_id TEXT NOT NULL REFERENCES memory_records(id),
                successor_memory_id TEXT NOT NULL REFERENCES memory_records(id),
                adjudicator TEXT NOT NULL,
                source TEXT NOT NULL,
                note TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                UNIQUE(prior_memory_id),
                UNIQUE(successor_memory_id),
                CHECK(prior_memory_id <> successor_memory_id)
            )
        """)
        self._connection.execute("""
            CREATE TRIGGER IF NOT EXISTS memory_supersessions_no_update
            BEFORE UPDATE ON memory_supersessions
            BEGIN SELECT RAISE(ABORT, 'memory supersession history is append-only'); END
        """)
        self._connection.execute("""
            CREATE TRIGGER IF NOT EXISTS memory_supersessions_no_delete
            BEFORE DELETE ON memory_supersessions
            BEGIN SELECT RAISE(ABORT, 'memory supersession history is append-only'); END
        """)
        self._connection.execute("PRAGMA synchronous=FULL")
        self._connection.commit()

    @staticmethod
    def _validate_draft(draft: MemoryDraft) -> None:
        if not isinstance(draft, MemoryDraft):
            raise TypeError("draft must be a MemoryDraft")
        if not isinstance(draft.kind, MemoryKind):
            raise TypeError("kind must be a MemoryKind")
        if not isinstance(draft.origin, MemoryOrigin):
            raise TypeError("origin must be a MemoryOrigin")
        if not isinstance(draft.epistemic_status, EpistemicStatus):
            raise TypeError("epistemic_status must be an EpistemicStatus")
        if not isinstance(draft.content, str) or not draft.content.strip():
            raise ValueError("memory content must be non-empty")
        if not isinstance(draft.source, str) or not draft.source.strip():
            raise ValueError("memory source must be non-empty")
        if not 0.0 <= float(draft.importance) <= 1.0:
            raise ValueError("importance must be between 0 and 1")
        if any(not isinstance(tag, str) or not tag.strip() for tag in draft.tags):
            raise ValueError("memory tags must be non-empty strings")
        if any(not isinstance(item, str) or not item.strip() for item in draft.related_ids):
            raise ValueError("related memory IDs must be non-empty strings")

    def add(self, draft: MemoryDraft, *, memory_id: str | None = None) -> MemoryRecord:
        self._validate_draft(draft)
        identifier = (memory_id or str(uuid4())).strip()
        if not identifier:
            raise ValueError("memory_id must be non-empty")
        timestamp = _now()
        try:
            with self._connection:
                self._connection.execute(
                    """INSERT INTO memory_records (
                        id, kind, content, origin, source, epistemic_status, importance,
                        tags_json, related_ids_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (identifier, draft.kind.value, draft.content.strip(), draft.origin.value,
                     draft.source.strip(), draft.epistemic_status.value, float(draft.importance),
                     json.dumps(tuple(dict.fromkeys(draft.tags))),
                     json.dumps(tuple(dict.fromkeys(draft.related_ids))), timestamp, timestamp),
                )
                record = self.get(identifier)
                self._record_event(record, "CREATED")
        except sqlite3.IntegrityError as error:
            existing = self._connection.execute(
                "SELECT 1 FROM memory_records WHERE id=?", (identifier,)
            ).fetchone()
            if existing is not None:
                raise ValueError(f"memory ID already exists: {identifier}") from error
            raise
        return record

    def revise(
        self, memory_id: str, *, content: str, importance: float | None = None,
        tags: Iterable[str] | None = None, related_ids: Iterable[str] | None = None,
        epistemic_status: EpistemicStatus | None = None,
    ) -> MemoryRecord:
        if not isinstance(content, str) or not content.strip():
            raise ValueError("memory content must be non-empty")
        with self._connection:
            # Read and write under one reserved transaction so concurrent
            # revisions cannot silently overwrite fields based on stale state.
            self._connection.execute("BEGIN IMMEDIATE")
            current = self.get(memory_id)
            if self.supersession_for(memory_id)[0] is not None:
                raise ValueError("superseded memories are immutable; create a successor record")
            new_importance = current.importance if importance is None else float(importance)
            if not 0.0 <= new_importance <= 1.0:
                raise ValueError("importance must be between 0 and 1")
            new_tags = current.tags if tags is None else tuple(tags)
            new_related = current.related_ids if related_ids is None else tuple(related_ids)
            if any(not isinstance(item, str) or not item.strip()
                   for item in (*new_tags, *new_related)):
                raise ValueError("tags and related IDs must be non-empty strings")
            status = current.epistemic_status if epistemic_status is None else epistemic_status
            if not isinstance(status, EpistemicStatus):
                raise TypeError("epistemic_status must be an EpistemicStatus")
            self._connection.execute(
                """UPDATE memory_records SET content=?, importance=?, tags_json=?,
                   related_ids_json=?, epistemic_status=?, updated_at=? WHERE id=?""",
                (content.strip(), new_importance, json.dumps(tuple(dict.fromkeys(new_tags))),
                 json.dumps(tuple(dict.fromkeys(new_related))), status.value, _now(), memory_id),
            )
            record = self.get(memory_id)
            self._record_event(record, "REVISED")
        return record

    def get(self, memory_id: str, *, include_archived: bool = True) -> MemoryRecord:
        row = self._connection.execute(
            "SELECT * FROM memory_records WHERE id=?", (memory_id,)
        ).fetchone()
        if row is None or (row["archived"] and not include_archived):
            raise KeyError(f"unknown memory ID: {memory_id}")
        return self._from_row(row)

    def list(
        self, *, kind: MemoryKind | None = None, include_archived: bool = False,
        include_superseded: bool = False, limit: int = 100,
    ) -> tuple[MemoryRecord, ...]:
        if limit < 1:
            raise ValueError("limit must be positive")
        clauses: list[str] = []
        values: list[object] = []
        if kind is not None:
            if not isinstance(kind, MemoryKind):
                raise TypeError("kind must be a MemoryKind")
            clauses.append("kind=?")
            values.append(kind.value)
        if not include_archived:
            clauses.append("archived=0")
        if not include_superseded:
            clauses.append(
                "id NOT IN (SELECT prior_memory_id FROM memory_supersessions)"
            )
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self._connection.execute(
            f"SELECT * FROM memory_records{where} ORDER BY updated_at DESC, id LIMIT ?",
            (*values, limit),
        ).fetchall()
        return tuple(self._from_row(row) for row in rows)

    def search(
        self, query: str, *, kind: MemoryKind | None = None,
        include_archived: bool = False, include_superseded: bool = False,
        limit: int = 20,
    ) -> tuple[MemorySearchResult, ...]:
        if not isinstance(query, str):
            raise TypeError("query must be a string")
        if limit < 1:
            raise ValueError("limit must be positive")
        query_terms = _terms(query)
        candidates = self.list(
            kind=kind, include_archived=include_archived,
            include_superseded=include_superseded, limit=10000,
        )
        results: list[MemorySearchResult] = []
        for record in candidates:
            searchable = _terms(record.content) | _terms(" ".join(record.tags))
            matched = tuple(sorted(query_terms & searchable))
            if query_terms and not matched:
                continue
            coverage = len(matched) / max(1, len(query_terms))
            score = 0.75 * coverage + 0.25 * record.importance if query_terms else record.importance
            results.append(MemorySearchResult(record, score, matched))
        results.sort(key=lambda item: (-item.score, item.record.id))
        return tuple(results[:limit])

    def archive(self, memory_id: str) -> MemoryRecord:
        self.get(memory_id)
        with self._connection:
            self._connection.execute(
                "UPDATE memory_records SET archived=1, updated_at=? WHERE id=?",
                (_now(), memory_id),
            )
            record = self.get(memory_id)
            self._record_event(record, "ARCHIVED")
        return record

    def restore(self, memory_id: str) -> MemoryRecord:
        self.get(memory_id)
        with self._connection:
            self._connection.execute(
                "UPDATE memory_records SET archived=0, updated_at=? WHERE id=?",
                (_now(), memory_id),
            )
            record = self.get(memory_id)
            self._record_event(record, "RESTORED")
        return record

    def events(self, memory_id: str) -> tuple[MemoryEvent, ...]:
        """Return immutable historical snapshots in creation order."""
        self.get(memory_id)
        rows = self._connection.execute(
            "SELECT * FROM memory_events WHERE memory_id=? ORDER BY event_id",
            (memory_id,),
        ).fetchall()
        return tuple(
            MemoryEvent(
                event_id=row["event_id"],
                memory_id=row["memory_id"],
                event_type=row["event_type"],
                content_snapshot=row["content_snapshot"],
                origin=MemoryOrigin(row["origin"]),
                epistemic_status=EpistemicStatus(row["epistemic_status"]),
                source=row["source"],
                occurred_at=row["occurred_at"],
            )
            for row in rows
        )

    def _record_event(self, record: MemoryRecord, event_type: str) -> None:
        self._connection.execute(
            """INSERT INTO memory_events (
                memory_id, event_type, content_snapshot, origin,
                epistemic_status, source, occurred_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (record.id, event_type, record.content, record.origin.value,
             record.epistemic_status.value, record.source, _now()),
        )


    def supersede(
        self, prior_memory_id: str, successor_memory_id: str, *,
        adjudicator: str, source: str, note: str, approved: bool,
    ) -> MemorySupersession:
        """Append explicit adjudication without overwriting either record."""
        if not isinstance(approved, bool) or not approved:
            raise PermissionError("supersession requires explicit approved=True")
        for name, value in (("adjudicator", adjudicator), ("source", source), ("note", note)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")
        for name, value in (("prior_memory_id", prior_memory_id),
                            ("successor_memory_id", successor_memory_id)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        if prior_memory_id == successor_memory_id:
            raise ValueError("a memory cannot supersede itself")
        timestamp = _now()
        try:
            with self._connection:
                # Acquire the write reservation before checking the chain. This
                # serializes competing adjudications and prevents reciprocal
                # supersessions from both passing a stale cycle check.
                self._connection.execute("BEGIN IMMEDIATE")
                prior = self.get(prior_memory_id, include_archived=False)
                successor = self.get(successor_memory_id, include_archived=False)
                if prior.kind is not successor.kind:
                    raise ValueError("supersession requires matching memory kinds")
                cursor, seen = successor_memory_id, set()
                while True:
                    if cursor == prior_memory_id:
                        raise ValueError("supersession would create a cycle")
                    if cursor in seen:
                        raise ValueError("existing supersession chain is cyclic")
                    seen.add(cursor)
                    row = self._connection.execute(
                        "SELECT successor_memory_id FROM memory_supersessions WHERE prior_memory_id=?",
                        (cursor,),
                    ).fetchone()
                    if row is None:
                        break
                    cursor = row["successor_memory_id"]
                result = self._connection.execute(
                    """INSERT INTO memory_supersessions
                       (prior_memory_id, successor_memory_id, adjudicator, source, note, occurred_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (prior_memory_id, successor_memory_id, adjudicator.strip(),
                     source.strip(), note.strip(), timestamp),
                )
                identifier = int(result.lastrowid)
        except sqlite3.IntegrityError as error:
            raise ValueError("memory already has a supersession predecessor or successor") from error
        return MemorySupersession(
            identifier, prior_memory_id, successor_memory_id,
            adjudicator.strip(), source.strip(), note.strip(), timestamp,
        )

    def supersession_for(
        self, memory_id: str,
    ) -> tuple[MemorySupersession | None, MemorySupersession | None]:
        """Return (record this supersedes, record that supersedes this)."""
        self.get(memory_id)
        rows = []
        for column in ("prior_memory_id", "successor_memory_id"):
            rows.append(self._connection.execute(
                f"SELECT * FROM memory_supersessions WHERE {column}=?", (memory_id,)
            ).fetchone())
        def convert(row):
            if row is None:
                return None
            return MemorySupersession(
                row["supersession_id"], row["prior_memory_id"], row["successor_memory_id"],
                row["adjudicator"], row["source"], row["note"], row["occurred_at"],
            )
        return convert(rows[0]), convert(rows[1])

    def count(self, *, include_archived: bool = True) -> int:
        where = "" if include_archived else " WHERE archived=0"
        return int(self._connection.execute(
            f"SELECT COUNT(*) FROM memory_records{where}"
        ).fetchone()[0])

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "LongTermMemoryStore":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @staticmethod
    def _from_row(row: sqlite3.Row) -> MemoryRecord:
        return MemoryRecord(
            id=row["id"], kind=MemoryKind(row["kind"]), content=row["content"],
            origin=MemoryOrigin(row["origin"]), source=row["source"],
            epistemic_status=EpistemicStatus(row["epistemic_status"]),
            importance=float(row["importance"]), tags=tuple(json.loads(row["tags_json"])),
            related_ids=tuple(json.loads(row["related_ids_json"])),
            created_at=row["created_at"], updated_at=row["updated_at"],
            archived=bool(row["archived"]),
        )


class WorkingMemory:
    """Bounded, session-local LRU memory. It never writes to disk by itself."""

    def __init__(self, capacity: int = 64) -> None:
        if capacity < 1:
            raise ValueError("working-memory capacity must be at least 1")
        self.capacity = capacity
        self._entries: OrderedDict[str, _WorkingEntry] = OrderedDict()

    def put(self, draft: MemoryDraft, *, memory_id: str | None = None) -> str:
        LongTermMemoryStore._validate_draft(draft)
        identifier = (memory_id or str(uuid4())).strip()
        if not identifier:
            raise ValueError("memory_id must be non-empty")
        if identifier in self._entries:
            raise ValueError(f"working-memory ID already exists: {identifier}")
        self._entries[identifier] = _WorkingEntry(draft, identifier, _now())
        while len(self._entries) > self.capacity:
            self._entries.popitem(last=False)
        return identifier

    def get(self, memory_id: str) -> MemoryDraft:
        try:
            entry = self._entries.pop(memory_id)
        except KeyError as error:
            raise KeyError(f"unknown working-memory ID: {memory_id}") from error
        self._entries[memory_id] = entry
        return entry.draft

    def rehearse(self, memory_id: str) -> int:
        try:
            entry = self._entries[memory_id]
        except KeyError as error:
            raise KeyError(f"unknown working-memory ID: {memory_id}") from error
        entry.rehearsals += 1
        self._entries.move_to_end(memory_id)
        return entry.rehearsals

    def consolidate(
        self, memory_id: str, store: LongTermMemoryStore, *,
        minimum_rehearsals: int = 2,
    ) -> MemoryRecord:
        if minimum_rehearsals < 1:
            raise ValueError("minimum_rehearsals must be at least 1")
        try:
            entry = self._entries[memory_id]
        except KeyError as error:
            raise KeyError(f"unknown working-memory ID: {memory_id}") from error
        if entry.rehearsals < minimum_rehearsals:
            raise ValueError("memory has not met the consolidation threshold")
        return store.add(entry.draft, memory_id=memory_id)

    def search(
        self, query: str, *, kind: MemoryKind | None = None, limit: int = 20
    ) -> tuple[MemorySearchResult, ...]:
        if not isinstance(query, str):
            raise TypeError("query must be a string")
        if limit < 1:
            raise ValueError("limit must be positive")
        query_terms = _terms(query)
        results: list[MemorySearchResult] = []
        for entry in self._entries.values():
            item = entry.draft
            if kind is not None and item.kind is not kind:
                continue
            matched = tuple(sorted(query_terms & (
                _terms(item.content) | _terms(" ".join(item.tags))
            )))
            if query_terms and not matched:
                continue
            coverage = len(matched) / max(1, len(query_terms))
            score = 0.75 * coverage + 0.25 * item.importance if query_terms else item.importance
            record = MemoryRecord(
                id=entry.memory_id, kind=item.kind, content=item.content,
                origin=item.origin, source=item.source,
                epistemic_status=item.epistemic_status, importance=item.importance,
                tags=item.tags, related_ids=item.related_ids,
                created_at=entry.created_at, updated_at=entry.created_at,
                archived=False,
            )
            results.append(MemorySearchResult(record, score, matched))
        results.sort(key=lambda item: (-item.score, item.record.id))
        return tuple(results[:limit])

    def discard(self, memory_id: str) -> None:
        try:
            del self._entries[memory_id]
        except KeyError as error:
            raise KeyError(f"unknown working-memory ID: {memory_id}") from error

    def clear(self) -> None:
        self._entries.clear()

    def ids(self) -> tuple[str, ...]:
        return tuple(self._entries)

    def __len__(self) -> int:
        return len(self._entries)


class MemoryCore:
    """Coordinates separate working and persistent autobiographical memory."""

    def __init__(self, long_term: LongTermMemoryStore, *, working_capacity: int = 64) -> None:
        if not isinstance(long_term, LongTermMemoryStore):
            raise TypeError("long_term must be a LongTermMemoryStore")
        self.long_term = long_term
        self.working = WorkingMemory(working_capacity)

    def remember_now(self, draft: MemoryDraft, *, memory_id: str | None = None) -> str:
        return self.working.put(draft, memory_id=memory_id)

    def consolidate(self, memory_id: str, *, minimum_rehearsals: int = 2) -> MemoryRecord:
        return self.working.consolidate(
            memory_id, self.long_term, minimum_rehearsals=minimum_rehearsals
        )

    def recall(
        self, query: str, *, kind: MemoryKind | None = None, limit: int = 20
    ) -> tuple[MemorySearchResult, ...]:
        if not isinstance(query, str):
            raise TypeError("query must be a string")
        if limit < 1:
            raise ValueError("limit must be positive")
        results = {item.record.id: item for item in self.long_term.search(
            query, kind=kind, limit=10000
        )}
        for item in self.working.search(query, kind=kind, limit=10000):
            # A persisted copy is authoritative for retrieval; don't duplicate it.
            if item.record.id not in results:
                results[item.record.id] = item
        ordered = sorted(results.values(), key=lambda item: (-item.score, item.record.id))
        return tuple(ordered[:limit])
