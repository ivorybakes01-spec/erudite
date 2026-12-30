"""Read-only workbench state and snapshot presentation."""

from __future__ import annotations

from pathlib import Path
from threading import RLock
from typing import Any, Callable


class WorkbenchStateService:
    """Build read-only views from the workbench's current workspace."""

    def __init__(
        self,
        interface_provider: Callable[[], Any],
        *,
        lock: RLock,
        workspace_path_provider: Callable[[], Path | None],
    ) -> None:
        self._interface_provider = interface_provider
        self._lock = lock
        self._workspace_path_provider = workspace_path_provider

    def state(self) -> dict[str, Any]:
        with self._lock:
            interface = self._interface_provider()
            workspace_path = self._workspace_path_provider()
            core = interface.workspace.reasoner.core
            propositions = []
            for item in core.propositions():
                def label(referent: str) -> str:
                    resolved = core.resolve_referent(referent)
                    value = getattr(resolved, "label", None) or str(referent)
                    return value.rsplit(" [ConceptNet", 1)[0]

                args = {
                    argument.role: label(str(argument.referent))
                    for argument in item.arguments
                }
                statement = (
                    f"({args.get('SUBJECT', '?')} {item.predicate} "
                    f"{args.get('OBJECT', '?')})"
                )
                display_statement = (
                    f"{args.get('SUBJECT', '?')} — "
                    f"{item.predicate.replace('_', ' ').lower()} → "
                    f"{args.get('OBJECT', '?')}"
                )
                extra = [
                    f"{role}={value}"
                    for role, value in args.items()
                    if role not in {"SUBJECT", "OBJECT"}
                ]
                if extra:
                    statement = statement[:-1] + " " + " ".join(extra) + ")"
                    display_statement += " · " + " · ".join(extra)
                evidence = core.evidence_for(item.id)
                propositions.append({
                    "id": str(item.id),
                    "statement": statement,
                    "display_statement": display_statement,
                    "context": item.context,
                    "assessment": core.assessment_for(item.id).value,
                    "evidence_count": len(evidence),
                    "evidence_sources": sorted({record.source for record in evidence}),
                })
            return {
                "propositions": propositions,
                "rules": [rule.name for rule in interface.rules()],
                "hypotheses": [
                    {
                        "id": item.id,
                        "target_kind": item.target_kind,
                        "target_id": item.target_id,
                        "interpretation": item.interpretation,
                        "status": item.status.value,
                    }
                    for item in interface.workspace.hypotheses.all()
                ],
                "persistence": {
                    "enabled": workspace_path is not None,
                    "saved": (
                        workspace_path is not None and workspace_path.is_file()
                    ),
                    "path": str(workspace_path) if workspace_path is not None else None,
                },
            }

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return self._interface_provider().snapshot()
