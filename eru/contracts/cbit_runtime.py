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


class CBitQuestionView(Protocol):
    """Snapshot operations needed to isolate hypothetical question assumptions."""

    def snapshot(self) -> dict[str, Any]: ...

    def restore(self, snapshot: dict[str, Any]) -> CBitQuestionView: ...


class CBitAbductionView(CBitWorkspaceView, Protocol):
    """Abduction operations needed by the CBit abduction command."""

    def abduce(self, proposition_id: Any) -> Any: ...


class CBitImaginationView(CBitWorkspaceView, Protocol):
    """Operations needed to run and isolate hypothetical CBit scenarios."""

    def observe(self, value: Any) -> Any: ...

    def snapshot(self) -> dict[str, Any]: ...

    def imagine(self, assumption: Any, **kwargs: Any) -> Any: ...
