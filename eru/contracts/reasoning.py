"""Narrow structural protocols for reasoning orchestration boundaries."""

from __future__ import annotations

from typing import Any, Protocol


class ReasonerQuestionView(Protocol):
    """The minimal reasoner surface needed to compile a yes/no question."""

    def entity(self, label: str) -> Any: ...

    def create_triple(
        self,
        subject: Any,
        predicate: str,
        obj: Any,
        *,
        context: str | None = None,
    ) -> Any: ...


class ReasoningWorkspaceView(Protocol):
    """Workspace surface required by the English question adapter."""

    reasoner: ReasonerQuestionView


class ReasoningInterfaceView(Protocol):
    """Structural interface accepted by the English question adapter."""

    workspace: ReasoningWorkspaceView
