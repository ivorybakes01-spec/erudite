"""Local browser lab for Eru's side-view block sandbox.

Run: python -m demos.object_world_web.server
Open: http://127.0.0.1:8766
"""
from __future__ import annotations

import json
import random
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eru.knowledge.core.interactive_scientific_exploration import InteractiveScientificExplorationSession
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle
from eru.knowledge.core.sideview_sandbox_environment import SideViewSandbox, CuriousSandboxPolicy

HOST, PORT = "127.0.0.1", 8766
HTML_PATH = Path(__file__).with_name("index.html")


class SandboxSession:
    def __init__(self, seed: int = 17) -> None:
        self.seed = int(seed)
        self.world = SideViewSandbox(self.seed)
        self.cycle = ScientificLearningCycle()
        self.policy = CuriousSandboxPolicy()
        self.session = InteractiveScientificExplorationSession(
            self.cycle, self.world, action_policy=self.policy,
            use_discriminating_experiments=False,
        )
        self.history: list[dict[str, Any]] = []

    def public_state(self) -> dict[str, Any]:
        data = self.world.render_data()
        data.update({
            "seed": self.seed,
            "observations": len(self.cycle.learning.observations()),
            "hypotheses": [
                {
                    "outcome": item.outcome,
                    "statement": item.interpretation,
                    "support": sum(1 for evidence in item.evidence if evidence.stance == "SUPPORTS"),
                    "challenges": sum(1 for evidence in item.evidence if evidence.stance == "CHALLENGES"),
                    "status": item.status.value if hasattr(item.status, "value") else str(item.status),
                    "condition": dict(item.condition),
                }
                for item in self.cycle.learning.hypotheses.all()
            ],
            "decisions": self.history[-80:],
            "is_terminal": self.world.is_terminal,
        })
        return data

    def step(self) -> dict[str, Any]:
        before_count = len(self.world.history)
        report = self.session.run(max_actions=1)
        if len(self.world.history) > before_count:
            transition = self.world.history[-1]
            decision = dict(self.policy.last_decision)
            self.history.append({
                "step": transition.step,
                "action": transition.action,
                "reason": decision.get("reason", "Exploration policy selected a legal action."),
                "outcome": transition.outcome,
            })
        elif report.stop_reason != "ACTION_BUDGET_REACHED":
            self.history.append({
                "step": len(self.world.history) + 1,
                "action": "NO ACTION",
                "reason": f"Exploration paused: {report.stop_reason}.",
                "outcome": report.stop_reason,
            })
        return self.public_state()


SESSION: SandboxSession | None = SandboxSession()


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, payload: Any, content_type: str = "application/json") -> None:
        body = payload if isinstance(payload, bytes) else (
            json.dumps(payload).encode("utf-8") if content_type == "application/json"
            else str(payload).encode("utf-8")
        )
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/?"):
            self._send(200, HTML_PATH.read_bytes(), "text/html")
        elif self.path == "/api/state":
            self._send(200, SESSION.public_state() if SESSION else {"status": "not_started"})
        else:
            self._send(404, {"error": "Not found"})

    def do_POST(self):
        global SESSION
        try:
            length = int(self.headers.get("Content-Length", "0"))
            data = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/new":
                seed = data.get("seed")
                SESSION = SandboxSession(random.SystemRandom().randrange(0, 2**31) if seed in (None, "") else int(seed))
                self._send(200, SESSION.public_state())
            elif self.path == "/api/step":
                if SESSION is None:
                    raise ValueError("Generate a world first.")
                self._send(200, SESSION.step())
            elif self.path == "/api/reset":
                if SESSION is None:
                    SESSION = SandboxSession()
                else:
                    SESSION = SandboxSession(SESSION.seed)
                self._send(200, SESSION.public_state())
            else:
                self._send(404, {"error": "Not found"})
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            self._send(400, {"error": str(exc)})

    def log_message(self, fmt, *args):
        print("[Eru Side-view Sandbox] " + fmt % args)


if __name__ == "__main__":
    print(f"Eru side-view sandbox: http://{HOST}:{PORT}")
    print("Local only. Eru receives the explored viewport, inventory, and legal actions.")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
