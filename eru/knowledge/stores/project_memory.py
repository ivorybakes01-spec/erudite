"""Explicit project continuity built on provenance-bearing autobiographical memory.

Project membership is never guessed: every update, question, or next step is
linked to a project by an explicit API call and a recorded related-memory ID.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from eru.knowledge.stores.memory_core import (
    EpistemicStatus,
    LongTermMemoryStore,
    MemoryDraft,
    MemoryKind,
    MemoryOrigin,
    MemoryRecord,
    MemorySearchResult,
)


class ProjectEntryKind(str, Enum):
    UPDATE = "PROJECT_UPDATE"
    OPEN_QUESTION = "PROJECT_OPEN_QUESTION"
    NEXT_STEP = "PROJECT_NEXT_STEP"
    CORRECTION = "PROJECT_CORRECTION"


@dataclass(frozen=True)
class ProjectContext:
    project: MemoryRecord
    updates: tuple[MemoryRecord, ...]
    open_questions: tuple[MemoryRecord, ...]
    next_steps: tuple[MemoryRecord, ...]
    corrections: tuple[MemoryRecord, ...] = ()


class ProjectMemory:
    """Project ledger whose membership and status changes are always explicit."""

    def __init__(self, store: LongTermMemoryStore) -> None:
        if not isinstance(store, LongTermMemoryStore):
            raise TypeError("store must be a LongTermMemoryStore")
        self.store = store

    def create_project(
        self, title: str, *, source: str,
        origin: MemoryOrigin = MemoryOrigin.USER_CONFIRMED,
        epistemic_status: EpistemicStatus = EpistemicStatus.ADJUDICATED,
        importance: float = 0.9,
    ) -> MemoryRecord:
        return self.store.add(MemoryDraft(
            kind=MemoryKind.PROJECT, content=title, origin=origin, source=source,
            epistemic_status=epistemic_status, importance=importance,
            tags=("PROJECT_ROOT",),
        ))

    def add_update(
        self, project_id: str, content: str, *, source: str,
        origin: MemoryOrigin = MemoryOrigin.TOLD,
        epistemic_status: EpistemicStatus = EpistemicStatus.REPORTED,
    ) -> MemoryRecord:
        return self._add_entry(project_id, ProjectEntryKind.UPDATE, content,
                               source=source, origin=origin, epistemic_status=epistemic_status)

    def add_open_question(
        self, project_id: str, content: str, *, source: str,
        origin: MemoryOrigin = MemoryOrigin.TOLD,
        epistemic_status: EpistemicStatus = EpistemicStatus.REPORTED,
    ) -> MemoryRecord:
        return self._add_entry(project_id, ProjectEntryKind.OPEN_QUESTION, content,
                               source=source, origin=origin, epistemic_status=epistemic_status)

    def add_next_step(
        self, project_id: str, content: str, *, source: str,
        origin: MemoryOrigin = MemoryOrigin.TOLD,
        epistemic_status: EpistemicStatus = EpistemicStatus.REPORTED,
    ) -> MemoryRecord:
        return self._add_entry(project_id, ProjectEntryKind.NEXT_STEP, content,
                               source=source, origin=origin, epistemic_status=epistemic_status)

    def add_correction(
        self, project_id: str, corrected_memory_id: str, content: str, *,
        source: str, origin: MemoryOrigin = MemoryOrigin.TOLD,
        epistemic_status: EpistemicStatus = EpistemicStatus.REPORTED,
    ) -> MemoryRecord:
        """Append a correction linked to the same project and prior entry."""
        return self._add_entry(
            project_id, ProjectEntryKind.CORRECTION, content,
            source=source, origin=origin, epistemic_status=epistemic_status,
            corrected_memory_id=corrected_memory_id,
        )

    def _add_entry(
        self, project_id: str, entry_kind: ProjectEntryKind, content: str, *,
        source: str, origin: MemoryOrigin, epistemic_status: EpistemicStatus,
        corrected_memory_id: str | None = None,
    ) -> MemoryRecord:
        project = self.store.get(project_id, include_archived=False)
        if project.kind is not MemoryKind.PROJECT or "PROJECT_ROOT" not in project.tags:
            raise ValueError("project_id must identify an active project root")
        if self.store.supersession_for(project_id)[0] is not None:
            raise ValueError("project root has been superseded")
        related_ids = [project_id]
        tags = [entry_kind.value, f"PROJECT:{project_id}"]
        if corrected_memory_id is not None:
            corrected = self.store.get(corrected_memory_id, include_archived=False)
            if self.store.supersession_for(corrected_memory_id)[0] is not None:
                raise ValueError("corrected memory has already been superseded")
            if (project_id not in corrected.related_ids
                    or f"PROJECT:{project_id}" not in corrected.tags):
                raise ValueError("corrected memory must belong to the same project")
            if corrected_memory_id == project_id:
                raise ValueError("a project root cannot be corrected as an entry")
            related_ids.append(corrected_memory_id)
            tags.append(f"CORRECTS:{corrected_memory_id}")
        entry = self.store.add(MemoryDraft(
            kind=MemoryKind.NOTE, content=content, origin=origin, source=source,
            epistemic_status=epistemic_status, importance=0.7,
            tags=tuple(tags), related_ids=tuple(related_ids),
        ))
        self.store.revise(
            project_id, content=project.content, importance=project.importance,
            tags=project.tags, related_ids=(*project.related_ids, entry.id),
            epistemic_status=project.epistemic_status,
        )
        return entry

    def suggest_projects(
        self, query: str, *, limit: int = 5
    ) -> tuple[MemorySearchResult, ...]:
        """Return lexical candidates only; callers must explicitly select one."""
        if limit < 1:
            raise ValueError("limit must be positive")
        candidates = self.store.search(query, kind=MemoryKind.PROJECT, limit=limit * 4)
        return tuple(
            item for item in candidates
            if "PROJECT_ROOT" in item.record.tags and not item.record.archived
        )[:limit]

    def context(self, project_id: str) -> ProjectContext:
        project = self.store.get(project_id, include_archived=False)
        if project.kind is not MemoryKind.PROJECT or "PROJECT_ROOT" not in project.tags:
            raise ValueError("project_id must identify an active project root")
        if self.store.supersession_for(project_id)[0] is not None:
            raise ValueError("project root has been superseded")
        entries = []
        for entry_id in project.related_ids:
            entry = self.store.get(entry_id, include_archived=True)
            if entry.archived or self.store.supersession_for(entry_id)[0] is not None:
                continue
            if project_id not in entry.related_ids or f"PROJECT:{project_id}" not in entry.tags:
                raise ValueError(f"project link integrity failure for memory {entry_id}")
            entries.append(entry)
        entries.sort(key=lambda item: (item.created_at, item.id))

        def select(kind: ProjectEntryKind) -> tuple[MemoryRecord, ...]:
            return tuple(item for item in entries if kind.value in item.tags)

        return ProjectContext(
            project=project,
            updates=select(ProjectEntryKind.UPDATE),
            open_questions=select(ProjectEntryKind.OPEN_QUESTION),
            next_steps=select(ProjectEntryKind.NEXT_STEP),
            corrections=select(ProjectEntryKind.CORRECTION),
        )
