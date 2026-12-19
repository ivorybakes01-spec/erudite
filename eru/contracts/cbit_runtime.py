"""Narrow protocols for CBit runtime operations over the developer workspace."""

from __future__ import annotations

from typing import Any, Protocol

from eru.contracts.cbit import PropositionRecord


class CBitWorkspaceView(Protocol):
    """Workspace access needed by read-only CBit response helpers."""

    workspace: Any


class CBitInspectionView(CBitWorkspaceView, Protocol):
    """Inspection operations needed by CBit formatting and conversation helpers."""

    def inspect(self, proposition_id: Any) -> PropositionRecord: ...


class CBitSnapshotView(Protocol):
    """Snapshot and restoration operations for isolated reasoning branches."""

    def snapshot(self) -> dict[str, Any]: ...

    def restore(self, snapshot: dict[str, Any]) -> Any: ...


class CBitQuestionView(CBitWorkspaceView, CBitSnapshotView, Protocol):
    """Operations needed to run isolated hypothetical CBit questions."""

    def observe(self, value: Any) -> Any: ...

    def add_evidence(self, *args: Any, **kwargs: Any) -> Any: ...

    def infer(self, **kwargs: Any) -> Any: ...


class CBitAbductionView(CBitWorkspaceView, Protocol):
    """Abduction operations needed by the CBit abduction command."""

    def abduce(self, proposition_id: Any) -> Any: ...


class CBitImaginationView(CBitWorkspaceView, CBitSnapshotView, Protocol):
    """Operations needed to run and isolate hypothetical CBit scenarios."""

    def observe(self, value: Any) -> Any: ...

    def snapshot(self) -> dict[str, Any]: ...

    def add_evidence(self, *args: Any, **kwargs: Any) -> Any: ...

    def infer(self, **kwargs: Any) -> Any: ...

    def imagine(self, assumption: Any, **kwargs: Any) -> Any: ...
