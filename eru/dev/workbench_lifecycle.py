"""Workspace construction, replacement, and persistence for the workbench."""

from __future__ import annotations

from pathlib import Path
from threading import RLock
from typing import Any, Callable, Protocol, runtime_checkable

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.reasoning_workspace import ReasoningWorkspace
from eru.knowledge.lexical_base import OpenEnglishWordNet


@runtime_checkable
class LifecycleHost(Protocol):
    lexical_database: str
    workspace_path: Path | None
    lock: RLock
    interface: DeveloperInterface

    def persist(self) -> None: ...


class WorkbenchLifecycleService:
    """Own the active workspace lifecycle and persistence callback wiring."""

    def __init__(self, workbench: LifecycleHost) -> None:
        self.workbench = workbench

    def _lexical_base(self) -> OpenEnglishWordNet | None:
        path = Path(self.workbench.lexical_database)
        return OpenEnglishWordNet(str(path)) if path.is_file() else None

    def new_interface(self) -> DeveloperInterface:
        return DeveloperInterface(
            ReasoningWorkspace(lexical_base=self._lexical_base())
        )

    def load_or_create_interface(self) -> DeveloperInterface:
        path = self.workbench.workspace_path
        if path is not None and path.is_file():
            return DeveloperInterface.load(
                str(path), lexical_base=self._lexical_base()
            )
        return self.new_interface()

    def attach(self, interface: DeveloperInterface) -> DeveloperInterface:
        interface.set_checkpoint_callback(self.workbench.persist)
        return interface

    def persist(self) -> None:
        with self.workbench.lock:
            path = self.workbench.workspace_path
            if path is not None:
                self.workbench.interface.save(str(path))

    def replace(self, interface: DeveloperInterface) -> DeveloperInterface:
        with self.workbench.lock:
            self.workbench.interface = self.attach(interface)
            return self.workbench.interface

    def restore(self, payload: dict[str, Any]) -> DeveloperInterface:
        return self.replace(
            DeveloperInterface.restore(
                payload, lexical_base=self._lexical_base()
            )
        )

    def reset(self) -> DeveloperInterface:
        return self.replace(self.new_interface())
