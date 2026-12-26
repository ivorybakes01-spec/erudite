"""Deterministic sequence memory for short- and long-term recall exercises.

This module models episodic sequence retention, not semantic facts or beliefs.
Short-term entries are session-local and capacity-limited. Rehearsal can
consolidate an entry into long-term memory, which can be saved and restored.
No sequence is inferred or completed when it is absent from both stores.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Iterable

SCHEMA_VERSION = 1


@dataclass(frozen=True)
class SequenceRecall:
    memory_id: str
    found: bool
    sequence: tuple[str, ...] | None
    store: str | None

    @property
    def exact(self) -> bool:
        return self.found and self.sequence is not None


@dataclass
class _SequenceRecord:
    memory_id: str
    sequence: tuple[str, ...]
    presentations: int = 1
    rehearsals: int = 0

    def to_dict(self) -> dict:
        return {
            "memory_id": self.memory_id,
            "sequence": list(self.sequence),
            "presentations": self.presentations,
            "rehearsals": self.rehearsals,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "_SequenceRecord":
        return cls(
            memory_id=data["memory_id"],
            sequence=tuple(data["sequence"]),
            presentations=int(data.get("presentations", 1)),
            rehearsals=int(data.get("rehearsals", 0)),
        )


class SequenceMemory:
    """A small, inspectable memory-game backend.

    present() places a sequence in short-term memory. The short-term store is
    bounded by short_term_capacity; adding a new sequence evicts the least
    recently presented entry when full.

    rehearse() increments the rehearsal count. Once the configured threshold
    is reached, the sequence is copied into long-term memory. Consolidation
    does not depend on wall-clock time or claim biological realism.

    save_long_term() persists only consolidated memories. A newly loaded
    instance therefore starts with an empty short-term store.
    """

    def __init__(
        self,
        short_term_capacity: int = 5,
        consolidation_repetitions: int = 3,
    ) -> None:
        if short_term_capacity < 1:
            raise ValueError("short_term_capacity must be at least 1")
        if consolidation_repetitions < 1:
            raise ValueError("consolidation_repetitions must be at least 1")
        self.short_term_capacity = short_term_capacity
        self.consolidation_repetitions = consolidation_repetitions
        self._short_term: OrderedDict[str, _SequenceRecord] = OrderedDict()
        self._long_term: dict[str, _SequenceRecord] = {}
        self._next_id = 1

    @staticmethod
    def _normalize(sequence: Iterable[str]) -> tuple[str, ...]:
        normalized = tuple(str(item).strip().upper() for item in sequence)
        if not normalized or any(not item for item in normalized):
            raise ValueError("a sequence must contain non-empty items")
        return normalized

    @property
    def short_term_ids(self) -> tuple[str, ...]:
        return tuple(self._short_term)

    @property
    def long_term_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._long_term))

    def present(
        self,
        sequence: Iterable[str],
        memory_id: str | None = None,
    ) -> str:
        normalized = self._normalize(sequence)
        if memory_id is None:
            while (
                f"sequence-{self._next_id}" in self._short_term
                or f"sequence-{self._next_id}" in self._long_term
            ):
                self._next_id += 1
            memory_id = f"sequence-{self._next_id}"
            self._next_id += 1
        memory_id = str(memory_id).strip()
        if not memory_id:
            raise ValueError("memory_id must not be empty")

        existing = self._short_term.get(memory_id) or self._long_term.get(memory_id)
        if existing is not None:
            if existing.sequence != normalized:
                raise ValueError(
                    f"memory_id {memory_id!r} already identifies a different sequence"
                )
            existing.presentations += 1
            if memory_id in self._short_term:
                self._short_term.move_to_end(memory_id)
            else:
                self._short_term[memory_id] = _SequenceRecord(
                    memory_id, existing.sequence, existing.presentations, existing.rehearsals
                )
                self._evict_if_needed()
            return memory_id

        self._short_term[memory_id] = _SequenceRecord(memory_id, normalized)
        self._evict_if_needed()
        return memory_id

    def _evict_if_needed(self) -> None:
        while len(self._short_term) > self.short_term_capacity:
            self._short_term.popitem(last=False)

    def rehearse(self, memory_id: str) -> int:
        record = self._short_term.get(memory_id)
        if record is None:
            raise KeyError(f"{memory_id!r} is not in short-term memory")
        record.rehearsals += 1
        if record.rehearsals >= self.consolidation_repetitions:
            existing = self._long_term.get(memory_id)
            if existing is None:
                self._long_term[memory_id] = _SequenceRecord(
                    memory_id,
                    record.sequence,
                    record.presentations,
                    record.rehearsals,
                )
            else:
                existing.presentations = max(existing.presentations, record.presentations)
                existing.rehearsals = max(existing.rehearsals, record.rehearsals)
        return record.rehearsals

    def recall(self, memory_id: str) -> SequenceRecall:
        short = self._short_term.get(memory_id)
        if short is not None:
            return SequenceRecall(memory_id, True, short.sequence, "SHORT_TERM")
        long = self._long_term.get(memory_id)
        if long is not None:
            return SequenceRecall(memory_id, True, long.sequence, "LONG_TERM")
        return SequenceRecall(memory_id, False, None, None)

    def distract(self, sequence: Iterable[str], memory_id: str | None = None) -> str:
        """Present an unrelated sequence, consuming one short-term slot."""
        return self.present(sequence, memory_id)

    def save_long_term(self, path: str | Path) -> None:
        data = {
            "schema_version": SCHEMA_VERSION,
            "short_term_capacity": self.short_term_capacity,
            "consolidation_repetitions": self.consolidation_repetitions,
            "long_term": [
                self._long_term[key].to_dict()
                for key in sorted(self._long_term)
            ],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)

    @classmethod
    def load_long_term(
        cls,
        path: str | Path,
        *,
        short_term_capacity: int | None = None,
    ) -> "SequenceMemory":
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if data.get("schema_version") != SCHEMA_VERSION:
            raise ValueError(
                f"unsupported sequence memory schema version: {data.get('schema_version')}"
            )
        capacity = (
            short_term_capacity
            if short_term_capacity is not None
            else int(data["short_term_capacity"])
        )
        memory = cls(
            short_term_capacity=capacity,
            consolidation_repetitions=int(data["consolidation_repetitions"]),
        )
        for item in data.get("long_term", []):
            record = _SequenceRecord.from_dict(item)
            if not record.memory_id or not record.sequence:
                raise ValueError("saved long-term memory contains an invalid record")
            if record.memory_id in memory._long_term:
                raise ValueError(f"duplicate saved memory id: {record.memory_id}")
            memory._long_term[record.memory_id] = record
        return memory
