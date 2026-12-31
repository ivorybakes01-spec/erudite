"""HTTP transport and server lifecycle for the local developer workbench."""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from eru.dev.scenarios import list_scenarios
from eru.dev.workbench_page import PAGE as _PAGE
from eru.dev.cbit_foundry_page import PAGE as _FOUNDRY_PAGE
from eru.dev.cbit_foundry_graph_page import PAGE as _FOUNDRY_GRAPH_PAGE
from eru.dev.workbench_serialization import _json_value

_READ_ONLY_POST_ENDPOINTS = frozenset({
    "/api/scenarios/run", "/api/lexicon/lookup", "/api/translation/english-to-cbit", "/api/native-cbit/search",
    "/api/native-cbit/category", "/api/native-cbit/senses", "/api/native-cbit/ask",
    "/api/inspect", "/api/compare", "/api/cbit/validate", "/api/conceptnet/search",
})


def _is_read_only_reasoning_command(path: str, payload: dict[str, Any]) -> bool:
    if path != "/api/cbit/talk":
        return False
    cbit = payload.get("cbit")
    if not isinstance(cbit, str):
        return False
    command = cbit.strip().upper()
    return (
        command.startswith("WHAT IF ")
        or command.startswith("TRACE ")
        or command == "CHECK TIME"
        or command.startswith("CHECK TIME ")
    )


def make_handler(workbench: DeveloperWorkbench):
    class Handler(BaseHTTPRequestHandler):
        server_version = "EruWorkbench/1.0"

        def log_message(self, fmt: str, *args: Any) -> None:
            # Keep the local dev server quiet except for explicit errors.
            return

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == "/":
                self._send(200, _PAGE.encode("utf-8"), "text/html; charset=utf-8")
                return
            if path == "/foundry":
                self._send(200, _FOUNDRY_PAGE.encode("utf-8"), "text/html; charset=utf-8")
                return
            if path == "/foundry/graph":
                self._send(200, _FOUNDRY_GRAPH_PAGE.encode("utf-8"), "text/html; charset=utf-8")
                return
            if path == "/guide":
                guide_path = Path(__file__).resolve().parents[2] / "docs" / "WORKBENCH_USER_GUIDE.md"
                try:
                    guide = guide_path.read_bytes()
                except OSError as error:
                    self._json(500, {"error": f"could not read workbench guide: {error}"})
                    return
                self._send(200, guide, "text/markdown; charset=utf-8")
                return
            if path == "/api/state":
                status, value = workbench.handle(path, {})
                self._json(status, value)
                return
            if path == "/api/knowledge/status":
                status, value = workbench.handle(path, {})
                self._json(status, value)
                return
            if path == "/api/tools":
                self._json(200, workbench.tool_catalog())
                return
            if path == "/api/scenarios":
                self._json(200, list_scenarios())
                return
            if path == "/api/snapshot":
                snapshot = workbench.snapshot()
                body = json.dumps(snapshot, indent=2).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Disposition", "attachment; filename=eru-workspace.json")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)
                return
            self._json(404, {"error": "endpoint not found"})

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length < 1 or length > 1_000_000:
                    raise ValueError("request body must be between 1 byte and 1 MB")
                raw = self.rfile.read(length)
                payload = json.loads(raw)
                if not isinstance(payload, dict):
                    raise TypeError("request body must be a JSON object")
                status, result = workbench.handle(path, payload)
                if (
                    status == 200
                    and path not in _READ_ONLY_POST_ENDPOINTS
                    and not _is_read_only_reasoning_command(path, payload)
                ):
                    workbench.persist()
                self._json(status, result)
            except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
                self._json(400, {"error": str(error)})
            except Exception as error:  # return useful dev feedback, keep server alive
                self._json(500, {"error": f"{type(error).__name__}: {error}"})

        def _json(self, status: int, value: Any) -> None:
            body = json.dumps(_json_value(value), indent=2).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8")

    return Handler


def serve(
    host: str = "127.0.0.1",
    port: int = 8765,
    workspace_path: str | Path = "data/eru_workbench_workspace.json",
) -> None:
    from eru.dev.ui import DeveloperWorkbench

    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("the developer workbench only binds to loopback addresses")
    workbench = DeveloperWorkbench(workspace_path=workspace_path)
    server = ThreadingHTTPServer((host, port), make_handler(workbench))
    print(f"Eru Developer Workbench running at http://{host}:{port}/")
    print(f"Workspace autosaves to {workbench.workspace_path}")
    print("Press Ctrl+C to stop the local server.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Eru Developer Workbench.")
    finally:
        server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local Eru developer workbench")
    parser.add_argument("--host", default="127.0.0.1", help="loopback host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--workspace",
        default="data/eru_workbench_workspace.json",
        help="local autosave snapshot path (default: data/eru_workbench_workspace.json)",
    )
    args = parser.parse_args()
    serve(args.host, args.port, args.workspace)
