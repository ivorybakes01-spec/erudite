"""Inspectable episodic memory: ordered experiences, participants, actions and outcomes.

Episodes are records of what was reported, observed or self-recorded. They are
not automatically world facts. Steps are append-only and retain attribution and
epistemic status independently; causal attribution is never inferred by storage.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import json
import re
import sqlite3
from pathlib import Path
from typing import Iterable
from uuid import uuid4

from eru.knowledge.stores.memory_core import EpistemicStatus, MemoryOrigin


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ActionAttribution(str, Enum):
    SELF = "SELF"
    EXTERNAL = "EXTERNAL"
    JOINT = "JOINT"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class EpisodeStepDraft:
    actor: str
    action: str
    result: str = ""
    target: str = ""
    source: str = "unspecified"
    origin: MemoryOrigin = MemoryOrigin.TOLD
    epistemic_status: EpistemicStatus = EpistemicStatus.UNKNOWN
    attribution: ActionAttribution = ActionAttribution.UNKNOWN
    occurred_at: str | None = None


@dataclass(frozen=True)
class EpisodeDraft:
    title: str
    summary: str
    source: str
    origin: MemoryOrigin
    epistemic_status: EpistemicStatus = EpistemicStatus.UNKNOWN
    importance: float = 0.5
    tags: tuple[str, ...] = ()
    participants: tuple[str, ...] = ()
    related_memory_ids: tuple[str, ...] = ()
    started_at: str | None = None
    ended_at: str | None = None


@dataclass(frozen=True)
class Episode:
    id: str
    title: str
    summary: str
    source: str
    origin: MemoryOrigin
    epistemic_status: EpistemicStatus
    importance: float
    tags: tuple[str, ...]
    participants: tuple[str, ...]
    related_memory_ids: tuple[str, ...]
    started_at: str
    ended_at: str | None
    created_at: str


@dataclass(frozen=True)
class EpisodeStep:
    step_id: int
    episode_id: str
    ordinal: int
    actor: str
    action: str
    result: str
    target: str
    source: str
    origin: MemoryOrigin
    epistemic_status: EpistemicStatus
    attribution: ActionAttribution
    occurred_at: str


@dataclass(frozen=True)
class EpisodeSearchResult:
    episode: Episode
    score: float
    matched_terms: tuple[str, ...]


def _terms(value: str) -> set[str]:
    return {part.casefold() for part in re.findall(r"[\w'-]+", value) if len(part) > 1}


def _timestamp(value: str | None, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty timezone-aware ISO timestamp")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"{field} must be an ISO timestamp") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone offset")
    return parsed.isoformat()


class EpisodicMemoryStore:
    """SQLite-backed episode and ordered-step store.

    The store can share a database file with LongTermMemoryStore. It creates
    separate tables and does not alter semantic memory records. Episodes and
    steps are immutable through this API; corrections are recorded as new
    episodes linked by related_memory_ids or an external typed-memory link.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self._connection = sqlite3.connect(self.path)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA busy_timeout=5000")
        self._connection.execute("PRAGMA foreign_keys=ON")
        self._connection.execute("PRAGMA synchronous=FULL")
        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS episodic_records (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                source TEXT NOT NULL,
                origin TEXT NOT NULL,
                epistemic_status TEXT NOT NULL,
                importance REAL NOT NULL CHECK (importance >= 0 AND importance <= 1),
                tags_json TEXT NOT NULL,
                participants_json TEXT NOT NULL,
                related_memory_ids_json TEXT NOT NULL,
                started_at TEXT NOT NULL,
                ended_at TEXT,
                created_at TEXT NOT NULL
            )
        """)
        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS episodic_steps (
                step_id INTEGER PRIMARY KEY AUTOINCREMENT,
                episode_id TEXT NOT NULL REFERENCES episodic_records(id),
                ordinal INTEGER NOT NULL,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                result TEXT NOT NULL,
                target TEXT NOT NULL,
                source TEXT NOT NULL,
                origin TEXT NOT NULL,
                epistemic_status TEXT NOT NULL,
                attribution TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                UNIQUE(episode_id, ordinal)
            )
        """)
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS episodic_started ON episodic_records(started_at)"
        )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS episodic_steps_order ON episodic_steps(episode_id, ordinal)"
        )
        self._connection.commit()

    @staticmethod
    def _validate_draft(draft: EpisodeDraft) -> None:
        if not isinstance(draft, EpisodeDraft):
            raise TypeError("draft must be an EpisodeDraft")
        for field_name in ("title", "summary", "source"):
            value = getattr(draft, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"episode {field_name} must be non-empty")
        if not isinstance(draft.origin, MemoryOrigin):
            raise TypeError("origin must be a MemoryOrigin")
        if not isinstance(draft.epistemic_status, EpistemicStatus):
            raise TypeError("epistemic_status must be an EpistemicStatus")
        if not 0.0 <= float(draft.importance) <= 1.0:
            raise ValueError("importance must be between 0 and 1")
        for values, name in ((draft.tags, "tags"), (draft.participants, "participants"),
                             (draft.related_memory_ids, "related_memory_ids")):
            if any(not isinstance(item, str) or not item.strip() for item in values):
                raise ValueError(f"{name} must contain non-empty strings")
        start = _timestamp(draft.started_at, "started_at")
        end = _timestamp(draft.ended_at, "ended_at")
        if end is not None and start is not None and end < start:
            raise ValueError("ended_at cannot precede started_at")

    @staticmethod
    def _validate_step(step: EpisodeStepDraft) -> None:
        if not isinstance(step, EpisodeStepDraft):
            raise TypeError("steps must contain EpisodeStepDraft values")
        for name in ("actor", "action", "source"):
            value = getattr(step, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"step {name} must be non-empty")
        if not isinstance(step.origin, MemoryOrigin):
            raise TypeError("step origin must be a MemoryOrigin")
        if not isinstance(step.epistemic_status, EpistemicStatus):
            raise TypeError("step epistemic_status must be an EpistemicStatus")
        if not isinstance(step.attribution, ActionAttribution):
            raise TypeError("step attribution must be an ActionAttribution")
        for name in ("result", "target"):
            if not isinstance(getattr(step, name), str):
                raise TypeError(f"step {name} must be a string")
        _timestamp(step.occurred_at, "step occurred_at")

    def record(self, draft: EpisodeDraft, steps: Iterable[EpisodeStepDraft] = (),
               *, episode_id: str | None = None) -> Episode:
        self._validate_draft(draft)
        prepared = tuple(steps)
        for step in prepared:
            self._validate_step(step)
        identifier = (episode_id or str(uuid4())).strip()
        if not identifier:
            raise ValueError("episode_id must be non-empty")
        created = _now()
        started = _timestamp(draft.started_at, "started_at") or created
        ended = _timestamp(draft.ended_at, "ended_at")
        if ended is not None and datetime.fromisoformat(ended) < datetime.fromisoformat(started):
            raise ValueError("ended_at cannot precede started_at")
        try:
            with self._connection:
                self._connection.execute("""
                    INSERT INTO episodic_records
                    (id,title,summary,source,origin,epistemic_status,importance,
                     tags_json,participants_json,related_memory_ids_json,
                     started_at,ended_at,created_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (identifier, draft.title.strip(), draft.summary.strip(),
                      draft.source.strip(), draft.origin.value, draft.epistemic_status.value,
                      float(draft.importance), json.dumps(tuple(dict.fromkeys(draft.tags))),
                      json.dumps(tuple(dict.fromkeys(draft.participants))),
                      json.dumps(tuple(dict.fromkeys(draft.related_memory_ids))),
                      started, ended, created))
                for ordinal, step in enumerate(prepared):
                    self._connection.execute("""
                        INSERT INTO episodic_steps
                        (episode_id,ordinal,actor,action,result,target,source,origin,
                         epistemic_status,attribution,occurred_at)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?)
                    """, (identifier, ordinal, step.actor.strip(), step.action.strip(),
                          step.result.strip(), step.target.strip(), step.source.strip(),
                          step.origin.value, step.epistemic_status.value,
                          step.attribution.value,
                          _timestamp(step.occurred_at, "step occurred_at") or started))
        except sqlite3.IntegrityError as error:
            existing = self._connection.execute(
                "SELECT 1 FROM episodic_records WHERE id=?", (identifier,)
            ).fetchone()
            if existing is not None:
                raise ValueError(f"episode ID already exists: {identifier}") from error
            raise
        return self.get(identifier)

    def get(self, episode_id: str) -> Episode:
        row = self._connection.execute(
            "SELECT * FROM episodic_records WHERE id=?", (episode_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"unknown episode ID: {episode_id}")
        return self._from_row(row)

    def steps(self, episode_id: str) -> tuple[EpisodeStep, ...]:
        self.get(episode_id)
        rows = self._connection.execute(
            "SELECT * FROM episodic_steps WHERE episode_id=? ORDER BY ordinal",
            (episode_id,),
        ).fetchall()
        return tuple(EpisodeStep(
            step_id=row["step_id"], episode_id=row["episode_id"], ordinal=row["ordinal"],
            actor=row["actor"], action=row["action"], result=row["result"],
            target=row["target"], source=row["source"], origin=MemoryOrigin(row["origin"]),
            epistemic_status=EpistemicStatus(row["epistemic_status"]),
            attribution=ActionAttribution(row["attribution"]), occurred_at=row["occurred_at"],
        ) for row in rows)

    def list(self, *, participant: str | None = None, tag: str | None = None,
             limit: int = 100) -> tuple[Episode, ...]:
        if limit < 1:
            raise ValueError("limit must be positive")
        rows = self._connection.execute(
            "SELECT * FROM episodic_records ORDER BY started_at DESC, id LIMIT ?",
            (limit * 5 if participant or tag else limit,),
        ).fetchall()
        records = tuple(self._from_row(row) for row in rows)
        if participant is not None:
            records = tuple(item for item in records if participant in item.participants)
        if tag is not None:
            records = tuple(item for item in records if tag in item.tags)
        return records[:limit]

    def search(self, query: str, *, limit: int = 20) -> tuple[EpisodeSearchResult, ...]:
        if not isinstance(query, str):
            raise TypeError("query must be a string")
        if limit < 1:
            raise ValueError("limit must be positive")
        query_terms = _terms(query)
        rows = self._connection.execute(
            "SELECT * FROM episodic_records ORDER BY started_at DESC"
        ).fetchall()
        results = []
        for row in rows:
            episode = self._from_row(row)
            searchable = _terms(episode.title + " " + episode.summary + " " +
                                " ".join(episode.tags + episode.participants))
            matched = tuple(sorted(query_terms & searchable))
            if query_terms and not matched:
                continue
            coverage = len(matched) / max(1, len(query_terms))
            score = 0.75 * coverage + 0.25 * episode.importance if query_terms else episode.importance
            results.append(EpisodeSearchResult(episode, score, matched))
        results.sort(key=lambda item: (-item.score, item.episode.started_at, item.episode.id))
        return tuple(results[:limit])

    def count(self) -> int:
        return int(self._connection.execute(
            "SELECT COUNT(*) FROM episodic_records"
        ).fetchone()[0])

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "EpisodicMemoryStore":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @staticmethod
    def _from_row(row: sqlite3.Row) -> Episode:
        return Episode(
            id=row["id"], title=row["title"], summary=row["summary"], source=row["source"],
            origin=MemoryOrigin(row["origin"]), epistemic_status=EpistemicStatus(row["epistemic_status"]),
            importance=float(row["importance"]), tags=tuple(json.loads(row["tags_json"])),
            participants=tuple(json.loads(row["participants_json"])),
            related_memory_ids=tuple(json.loads(row["related_memory_ids_json"])),
            started_at=row["started_at"], ended_at=row["ended_at"], created_at=row["created_at"],
        )
