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
from eru.knowledge.core.sideview_sandbox_environment import (
    SideViewSandbox, CuriosityPolicy, SideViewWorldObservationAdapter,
)
from eru.knowledge.core.world_model import WorldModel
from eru.knowledge.core.world_task_observation_session import WorldTaskObservationSession
from eru.knowledge.core.world_task_pursuit import WorldTaskPursuitPolicy

HOST, PORT = "127.0.0.1", 8766
HTML_PATH = Path(__file__).with_name("index.html")


class SandboxSession:
    def __init__(self, seed: int = 17) -> None:
        self.seed = int(seed)
        self.world = SideViewSandbox(self.seed)
        self.cycle = ScientificLearningCycle()
        self.policy = CuriosityPolicy()
        self.session = InteractiveScientificExplorationSession(
            self.cycle, self.world, action_policy=self.policy,
            # Keep the sandbox's action choice with its spatial novelty policy.
            # Hypothesis generation remains observational; it must not turn every
            # candidate explanation into another world-configuration experiment.
            use_discriminating_experiments=False,
            # This adapter is an isolated local simulation. Authorize only actions
            # still exposed by its live legal-action interface; no host action is
            # performed by the sandbox.
            action_guard=lambda action, state: (
                not self.world.is_terminal
                and action in self.world.available_actions()
            ),
        )
        self.history: list[dict[str, Any]] = []
        self.mode = "curiosity"

        # The general world-task system observes the same public adapter surface
        # as the scientific learner. It does not select or execute sandbox actions.
        self.task_world = WorldModel(
            self.world.environment_id,
            environment_label="Side-view sandbox",
        )
        self.task_environment = SideViewWorldObservationAdapter(self.world)
        self.task_observation = WorldTaskObservationSession(self.task_world)
        self.task_pursuit = WorldTaskPursuitPolicy(
            minimum_utility=0.0,
            max_acceptances=1,
        )
        self.task_decisions: dict[str, dict[str, Any]] = {}
        self._record_task_observation("initial-world-snapshot")

    def _record_task_observation(self, source: str) -> None:
        """Feed one visible snapshot into Eru's general investigation pipeline."""
        observed = self.task_observation.observe_environment(
            self.task_environment,
            source=source,
            max_proposals=20,
            max_ranked=None,
        )
        pursuit = self.task_pursuit.decide(
            observed.cycle,
            self.task_observation.cycle,
        )
        for decision in pursuit.decisions:
            request = decision.request
            self.task_decisions[decision.task_id] = {
                "utility": decision.utility,
                "accepted": decision.accepted,
                "reason": decision.reason,
                "request": None if request is None else {
                    "target_kind": request.target_kind,
                    "target_id": request.target_id,
                    "question": request.question,
                    "required_output": list(request.required_output),
                    "evidence_observation_ids": list(request.evidence_observation_ids),
                },
            }

    def public_state(self) -> dict[str, Any]:
        data = self.world.render_data()
        data.update({
            "seed": self.seed,
            "mode": self.mode,
            "observations": len(self.cycle.learning.observations()),
            "hypotheses": [
                {
                    "outcome": item.target_kind,
                    "statement": item.interpretation,
                    "support": sum(1 for evidence in item.evidence if evidence.stance == "SUPPORTS"),
                    "challenges": sum(1 for evidence in item.evidence if evidence.stance == "CHALLENGES"),
                    "status": item.status.value if hasattr(item.status, "value") else str(item.status),
                    "context": item.context,
                }
                for item in self.cycle.learning.hypotheses.all()
            ],
            "decisions": self.history[-80:],
            "investigations": [
                {
                    "id": task.id,
                    "kind": task.kind.value,
                    "status": task.status.value,
                    "utility": self.task_decisions.get(task.id, {}).get("utility"),
                    "decision": self.task_decisions.get(task.id, {}).get("reason", "AWAITING_EVALUATION"),
                    "request": self.task_decisions.get(task.id, {}).get("request"),
                    "evidence_observation_ids": list(task.evidence_observation_ids),
                    "state_key": task.state_key,
                    "previous_value": task.previous_value,
                    "current_value": task.current_value,
                }
                for task in self.task_observation.cycle.tasks()[-20:]
            ],
            "is_terminal": self.world.is_terminal,
        })
        return data

    def set_mode(self, mode: str) -> dict[str, Any]:
        if mode not in {"curiosity", "player"}:
            raise ValueError("mode must be curiosity or player")
        self.mode = mode
        return self.public_state()

    def player_action(self, action: str) -> dict[str, Any]:
        if self.mode != "player":
            raise ValueError("switch to You play mode before sending player actions")
        if action not in self.world.available_actions():
            raise ValueError("that action is not currently available")
        result = self.world.execute_action(action)
        # Keep the autonomous novelty memory aligned with what Eru observed
        # while the human was controlling the same world.
        before_state = dict(result.state_before)
        after_state = dict(self.world.observe())
        for observed_state in (before_state, after_state):
            try:
                px, py = (int(value) for value in observed_state["agent_position"].split(",", 1))
                position = (px, py)
                self.policy.visited_positions.add(position)
                self.policy.position_visits[position] = max(
                    1, self.policy.position_visits.get(position, 0)
                )
                self.policy.visited_columns.add(px)
                self.policy.column_visits[px] = max(
                    1, self.policy.column_visits.get(px, 0)
                )
            except (KeyError, ValueError):
                pass
        if action in {"move:left", "move:right"}:
            try:
                before_x = int(before_state["agent_x"])
                after_x = int(after_state["agent_x"])
                if before_x != after_x:
                    self.policy.tried_transitions.add((before_x, after_x, action))
                    self.policy.preferred_direction = "right" if after_x > before_x else "left"
                self.policy.last_position = (
                    int(after_state["agent_x"]), int(after_state["agent_y"])
                )
            except (KeyError, ValueError):
                pass
            # Human actions are already reconciled; do not replay them as Eru's
            # previous action on the next policy call.
            self.policy.last_action = None
        if action.startswith(("mine:", "chop:", "place:")):
            direction = action.split(":", 1)[1]
            dx, dy = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}[direction]
            px, py = (int(value) for value in dict(result.state_before)["agent_position"].split(",", 1))
            self.policy.tried_interactions.add((
                action.split(":", 1)[0], direction,
                dict(result.state_before).get("target_tile", "UNKNOWN"),
            ))
        self.cycle.learning.record_observation(
            self.world.environment_id, dict(result.state_before), action,
            result.outcome, source=f"human-player:step:{len(self.world.history)}",
        )
        self.history.append({
            "step": len(self.world.history),
            "action": action,
            "reason": "You performed this action. Eru recorded the visible starting state and its consequence.",
            "outcome": result.outcome,
            "actor": "YOU",
            "spatial": {
                key: result.state_before[key]
                for key in (
                    "target_relation", "target_relative_x", "target_relative_y",
                    "target_tile", "target_object_id", "target_x", "target_y",
                )
                if key in result.state_before
            },
        })
        self.cycle.generator.generate(
            environment_id=self.world.environment_id, action=action,
        )
        self._record_task_observation(
            source=f"human-player:step:{len(self.world.history)}"
        )
        return self.public_state()

    def step(self) -> dict[str, Any]:
        if self.mode != "curiosity":
            raise ValueError("switch to Eru curiosity mode before asking Eru to act")
        before_count = len(self.world.history)
        report = self.session.run(max_actions=1)
        if len(self.world.history) > before_count:
            transition = self.world.history[-1]
            if report.discriminating_experiments:
                reason = (
                    "Eru selected this legal action to test competing provisional "
                    "explanations; the observed result will support or challenge them."
                )
            else:
                decision = dict(self.policy.last_decision)
                reason = decision.get("reason", "Curiosity policy selected a legal action.")
            self.history.append({
                "step": transition.step,
                "action": transition.action,
                "reason": reason,
                "outcome": transition.outcome,
                "actor": "ERU",
                "spatial": {
                    key: value for key, value in dict(transition.before).items()
                    if key in {
                        "target_relation", "target_relative_x", "target_relative_y",
                        "target_tile", "target_object_id", "target_x", "target_y",
                    }
                },
            })
            self._record_task_observation(
                source=f"eru-curiosity:step:{transition.step}"
            )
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
            elif self.path == "/api/mode":
                if SESSION is None:
                    raise ValueError("Generate a world first.")
                self._send(200, SESSION.set_mode(str(data.get("mode", ""))))
            elif self.path == "/api/action":
                if SESSION is None:
                    raise ValueError("Generate a world first.")
                self._send(200, SESSION.player_action(str(data.get("action", ""))))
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
