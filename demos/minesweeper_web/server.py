"""Local browser spectator for Eru's Minesweeper reasoner.

Run from the repository root:
    python demos/minesweeper_web/server.py

Then open http://127.0.0.1:8765 in a browser.
The browser never receives the hidden mine layout.
"""
from __future__ import annotations

import json
import random
import sys
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eru.knowledge.core.minesweeper_reasoner import MinesweeperReasoner
from eru.knowledge.core.minesweeper_uncertainty import MinesweeperRiskEstimator
from eru.knowledge.core.minesweeper_lookahead import MinesweeperLookahead
from eru.knowledge.core.uncertain_decisions import (
    DecisionContext,
    DecisionOutcome,
    UncertainAction,
    UncertainDecisionPolicy,
    evaluate_uncertain_actions,
)

HOST, PORT = "127.0.0.1", 8765
HTML_PATH = Path(__file__).with_name("index.html")


@dataclass
class GameSession:
    width: int
    height: int
    mine_count: int
    seed: int | None
    first_mode: str = "center"
    first_cell: tuple[int, int] | None = None
    decision_mode: str = "deductions"
    decision_context: DecisionContext = DecisionContext.GAME
    max_risk: float = 1.0
    tie_breaker: str = "stable_id"
    risk_estimator: MinesweeperRiskEstimator = field(default_factory=MinesweeperRiskEstimator)
    lookahead_analyzer: MinesweeperLookahead = field(default_factory=MinesweeperLookahead)
    mines: set[tuple[int, int]] = field(default_factory=set, repr=False)
    visible: list[list[str]] = field(default_factory=list)
    status: str = "ready"
    moves: int = 0
    reasoner: MinesweeperReasoner = field(default_factory=MinesweeperReasoner)
    history: list[dict[str, Any]] = field(default_factory=list)
    guess_rng: random.Random = field(default_factory=random.Random, repr=False)

    @classmethod
    def create(cls, width: int, height: int, mine_count: int,
               seed: int | None, first_mode: str = "center",
               first_cell: tuple[int, int] | None = None,
               decision_mode: str = "deductions", max_risk: float = 1.0,
               tie_breaker: str = "stable_id") -> "GameSession":
        if not (5 <= width <= 30 and 5 <= height <= 24):
            raise ValueError("Board width must be 5–30 and height 5–24.")
        if not (1 <= mine_count <= width * height - 9):
            raise ValueError("Mine count must leave at least nine safe cells.")
        if decision_mode not in {"deductions", "risk", "lookahead"}:
            raise ValueError("Decision mode must be deductions, risk, or lookahead.")
        if tie_breaker not in {"abstain", "stable_id"}:
            raise ValueError("Tie-breaker must be abstain or stable_id.")
        if (
            isinstance(max_risk, bool)
            or not isinstance(max_risk, (int, float))
            or not 0.0 <= max_risk <= 1.0
        ):
            raise ValueError("Maximum estimated mine risk must be between 0 and 1.")
        if first_mode not in {"center", "random", "custom"}:
            raise ValueError("First move must be center, random, or custom.")
        if first_mode == "custom":
            if first_cell is None:
                raise ValueError("Choose a valid first cell for custom mode.")
            if not (0 <= first_cell[0] < height and 0 <= first_cell[1] < width):
                raise ValueError("Custom first cell is outside the board.")
        if seed is None:
            seed = random.SystemRandom().randrange(0, 2**32)
        game = cls(
            width=width, height=height, mine_count=mine_count, seed=seed,
            first_mode=first_mode, first_cell=first_cell,
            decision_mode=decision_mode, max_risk=float(max_risk),
            tie_breaker=tie_breaker, decision_context=DecisionContext.GAME,
            guess_rng=random.Random(seed ^ 0x455255),
        )
        game.visible = [["?" for _ in range(width)] for _ in range(height)]
        rng = random.Random(seed)
        safe_start = game._choose_start(rng)
        # Guarantee an empty opening (zero adjacent mines), as in common
        # Minesweeper rules. This is game setup, not information exposed to Eru.
        sr, sc = safe_start
        opening_area = {
            (r, c) for r in range(max(0, sr - 1), min(height, sr + 2))
            for c in range(max(0, sc - 1), min(width, sc + 2))
        }
        candidates = [
            (r, c) for r in range(height) for c in range(width)
            if (r, c) not in opening_area
        ]
        game.mines = set(rng.sample(candidates, mine_count))
        game._reveal(safe_start)
        game.status = "playing"
        game.history.append({
            "turn": 0, "action": "INITIAL REVEAL",
            "cell": list(safe_start),
            "reason": "The game engine opened the configured first square with zero adjacent mines. "
                      "Eru receives only the resulting visible clue.",
        })
        return game

    def _choose_start(self, rng: random.Random) -> tuple[int, int]:
        if self.first_mode == "random":
            return rng.randrange(self.height), rng.randrange(self.width)
        if self.first_mode == "custom":
            assert self.first_cell is not None
            return self.first_cell
        return self.height // 2, self.width // 2

    def _neighbors(self, row: int, col: int):
        for nr in range(max(0, row - 1), min(self.height, row + 2)):
            for nc in range(max(0, col - 1), min(self.width, col + 2)):
                if (nr, nc) != (row, col):
                    yield nr, nc

    def _count(self, cell: tuple[int, int]) -> int:
        return sum(neighbor in self.mines for neighbor in self._neighbors(*cell))

    def _reveal(self, cell: tuple[int, int]) -> None:
        r, c = cell
        if self.visible[r][c] != "?":
            return
        self.visible[r][c] = str(self._count(cell))
        # Standard zero expansion is performed by the game engine, not Eru.
        queue = [cell]
        seen = {cell}
        while queue:
            current = queue.pop()
            if self.visible[current[0]][current[1]] != "0":
                continue
            for neighbor in self._neighbors(*current):
                nr, nc = neighbor
                if neighbor in seen or neighbor in self.mines or self.visible[nr][nc] != "?":
                    continue
                seen.add(neighbor)
                self.visible[nr][nc] = str(self._count(neighbor))
                if self.visible[nr][nc] == "0":
                    queue.append(neighbor)

    def _won(self) -> bool:
        return all(
            (r, c) in self.mines or self.visible[r][c] != "?"
            for r in range(self.height) for c in range(self.width)
        )

    def view(self) -> tuple[str, ...]:
        return tuple("".join(row) for row in self.visible)

    def public_state(self) -> dict[str, Any]:
        analysis = self.reasoner.analyze(self.view()) if self.status == "playing" else None
        risk_analysis = None
        lookahead_analysis = None
        if (
            analysis is not None
            and not analysis.contradiction
            and not analysis.has_forced_move
            and self.decision_mode in {"risk", "lookahead"}
        ):
            risk_analysis = self.risk_estimator.estimate(self.view(), analysis.constraints)
            if self.decision_mode == "lookahead":
                lookahead_analysis = self.lookahead_analyzer.analyze(
                    self.view(), analysis.constraints
                )
        return {
            "width": self.width, "height": self.height,
            "mine_count": self.mine_count,
            "status": self.status, "moves": self.moves,
            "decision_mode": self.decision_mode, "decision_context": self.decision_context.value,
            "max_risk": self.max_risk,
            "tie_breaker": self.tie_breaker,
            "visible": self.view(),
            "history": self.history[-100:],
            "analysis": None if analysis is None else {
                "safe": [list(cell) for cell in analysis.safe_cells],
                "mines": [list(cell) for cell in analysis.mine_cells],
                "contradiction": analysis.contradiction,
                "constraints": [
                    {"cells": [list(cell) for cell in sorted(item.cells)],
                     "count": item.mine_count,
                     "sources": [list(cell) for cell in item.sources]}
                    for item in analysis.constraints
                ],
                "deductions": [
                    {"cell": list(item.cell), "kind": item.kind,
                     "explanation": item.explanation,
                     "sources": [list(cell) for cell in item.sources]}
                    for item in analysis.deductions
                ],
                "risk_estimates": [] if risk_analysis is None else [
                    {
                        "cell": list(item.cell),
                        "mine_probability": item.mine_probability,
                        "mine_assignments": item.mine_assignments,
                        "total_assignments": item.total_assignments,
                        "component_size": item.component_size,
                    }
                    for item in risk_analysis.estimates
                ],
                "risk_contradiction": None if risk_analysis is None else risk_analysis.contradiction,
                "risk_unsupported": None if risk_analysis is None else risk_analysis.unsupported_reason,
                "lookahead_candidates": [] if lookahead_analysis is None else [
                    {
                        "cell": list(item.cell),
                        "mine_probability": item.mine_probability,
                        "expected_followup_deductions": item.expected_followup_deductions,
                        "outcomes": [
                            {
                                "label": outcome.label,
                                "assignments": outcome.assignments,
                                "total_assignments": outcome.total_assignments,
                                "probability": outcome.probability,
                                "followup_safe": outcome.followup_safe,
                                "followup_mines": outcome.followup_mines,
                            }
                            for outcome in item.outcomes
                        ],
                        "scenario_count": len(item.scenario_run.nodes),
                        "scenario_truncated": item.scenario_run.truncated,
                    }
                    for item in lookahead_analysis.candidates
                ],
                "lookahead_unsupported": [] if lookahead_analysis is None else [
                    {"cell": list(cell), "reason": reason}
                    for cell, reason in lookahead_analysis.unsupported
                ],
                "lookahead_contradiction": None if lookahead_analysis is None else lookahead_analysis.contradiction,
                "lookahead_unavailable_reason": (
                    None if self.decision_mode != "lookahead" else
                    (
                        risk_analysis.unsupported_reason
                        if risk_analysis is not None and risk_analysis.unsupported_reason
                        else "No candidate lookahead branches are supported."
                        if lookahead_analysis is not None and not lookahead_analysis.candidates
                        else None
                    )
                ),
            },
        }

    def step(self) -> dict[str, Any]:
        if self.status != "playing":
            return self.public_state()
        analysis = self.reasoner.analyze(self.view())
        if analysis.contradiction:
            self.status = "error"
            self.history.append({"turn": self.moves + 1, "action": "STOP",
                                 "reason": "Eru detected inconsistent visible constraints: "
                                           + analysis.contradiction})
            return self.public_state()

        # Reveal a forced safe cell before placing any flags.
        if analysis.safe_cells:
            cell = analysis.safe_cells[0]
            self._reveal(cell)
            self.moves += 1
            self.history.append({
                "turn": self.moves, "action": "REVEAL", "cell": list(cell),
                "reason": next((d.explanation for d in analysis.deductions
                                if d.cell == cell), "The visible constraints force this square safe."),
                "evidence": [{"clue": list(s), "constraint_cells": [
                    list(x) for x in sorted(c.cells)
                ], "mine_count": c.mine_count}
                    for c in analysis.constraints for s in c.sources if cell in c.cells],
            })
        elif analysis.mine_cells:
            cell = analysis.mine_cells[0]
            self.visible[cell[0]][cell[1]] = "F"
            self.moves += 1
            self.history.append({
                "turn": self.moves, "action": "FLAG", "cell": list(cell),
                "reason": next((d.explanation for d in analysis.deductions
                                if d.cell == cell), "The visible constraints force this square to contain a mine."),
                "evidence": [{"clue": list(s), "constraint_cells": [
                    list(x) for x in sorted(c.cells)
                ], "mine_count": c.mine_count}
                    for c in analysis.constraints for s in c.sources if cell in c.cells],
            })
        else:
            if self.decision_mode in {"risk", "lookahead"}:
                risk_analysis = self.risk_estimator.estimate(self.view(), analysis.constraints)
                if risk_analysis.contradiction:
                    self.status = "error"
                    self.history.append({
                        "turn": self.moves + 1, "action": "STOP",
                        "reason": "Risk estimation found inconsistent constraints: "
                                  + risk_analysis.contradiction,
                    })
                elif risk_analysis.unsupported_reason or not risk_analysis.estimates:
                    reason = risk_analysis.unsupported_reason or "No risk estimates are available."
                    hidden_cells = [
                        (r, c)
                        for r in range(self.height)
                        for c in range(self.width)
                        if self.visible[r][c] == "?"
                    ]
                    if self.decision_mode == "lookahead":
                        self.status = "stalled"
                        self.history.append({
                            "turn": self.moves + 1, "action": "ABSTAIN",
                            "reason": (
                                "Lookahead requires a supported visible-constraint model. "
                                + reason + " No uninformed fallback is used in lookahead mode."
                            ),
                        })
                    elif self.decision_context.permits_uninformed_choice and hidden_cells:
                        # The game context explicitly permits exploration even
                        # when no defensible probability model is available.
                        # Selection is reproducible from the game seed, but is
                        # not represented as a risk estimate or deduction.
                        cell = self.guess_rng.choice(hidden_cells)
                        row, col = cell
                        self.moves += 1
                        if cell in self.mines:
                            self.visible[row][col] = "*"
                            self.status = "lost"
                            action = "UNINFORMED_GUESS_HIT"
                            result_text = "The uninformed game guess hit a mine."
                        else:
                            self._reveal(cell)
                            action = "UNINFORMED_GUESS_REVEAL"
                            result_text = "The uninformed game guess revealed a safe square."
                        self.history.append({
                            "turn": self.moves, "action": action, "cell": [row, col],
                            "choice_basis": (
                                "No usable risk estimate was available. The GAME context "
                                "permits exploration, so Eru selected uniformly from the "
                                "currently hidden cells. No probability estimate or safety "
                                "claim is asserted."
                            ),
                            "reason": reason + " " + result_text,
                        })
                    else:
                        self.status = "stalled"
                        self.history.append({
                            "turn": self.moves + 1, "action": "ABSTAIN",
                            "reason": reason + " The current decision context does not permit an uninformed choice.",
                        })
                elif any(item.mine_probability == 0.0 for item in risk_analysis.estimates):
                    estimate = next(
                        item for item in risk_analysis.estimates
                        if item.mine_probability == 0.0
                    )
                    cell = estimate.cell
                    self._reveal(cell)
                    self.moves += 1
                    self.history.append({
                        "turn": self.moves, "action": "REVEAL", "cell": list(cell),
                        "reason": (
                            "Exhaustive enumeration found this cell safe in every "
                            f"one of {estimate.total_assignments} satisfying local assignments. "
                            "This is a constraint deduction, not a guess."
                        ),
                    })
                elif any(item.mine_probability == 1.0 for item in risk_analysis.estimates):
                    estimate = next(
                        item for item in risk_analysis.estimates
                        if item.mine_probability == 1.0
                    )
                    cell = estimate.cell
                    self.visible[cell[0]][cell[1]] = "F"
                    self.moves += 1
                    self.history.append({
                        "turn": self.moves, "action": "FLAG", "cell": list(cell),
                        "reason": (
                            "Exhaustive enumeration found this cell mined in every "
                            f"one of {estimate.total_assignments} satisfying local assignments. "
                            "This is a constraint deduction, not a guess."
                        ),
                    })
                elif self.decision_mode == "lookahead":
                    lookahead = self.lookahead_analyzer.analyze(
                        self.view(), analysis.constraints
                    )
                    if lookahead.contradiction or not lookahead.candidates:
                        self.status = "stalled"
                        detail = lookahead.contradiction or (
                            lookahead.unsupported[0][1] if lookahead.unsupported
                            else "No candidate has a supported lookahead model."
                        )
                        self.history.append({
                            "turn": self.moves + 1, "action": "ABSTAIN",
                            "reason": "Eru could not complete a supported scenario analysis: " + detail,
                        })
                    else:
                        eligible = [
                            item for item in lookahead.candidates
                            if item.mine_probability <= self.max_risk
                        ]
                        if not eligible:
                            self.status = "stalled"
                            self.history.append({
                                "turn": self.moves + 1, "action": "ABSTAIN",
                                "reason": (
                                    "Every lookahead candidate exceeds the configured "
                                    f"{self.max_risk:.0%} maximum mine-risk threshold."
                                ),
                            })
                        else:
                            best_value = max(item.expected_followup_deductions for item in eligible)
                            best = [
                                item for item in eligible
                                if abs(item.expected_followup_deductions - best_value) < 1e-12
                            ]
                            lowest_risk = min(item.mine_probability for item in best)
                            best = [
                                item for item in best
                                if abs(item.mine_probability - lowest_risk) < 1e-12
                            ]
                            if len(best) > 1 and self.tie_breaker == "abstain":
                                self.status = "stalled"
                                self.history.append({
                                    "turn": self.moves + 1, "action": "ABSTAIN",
                                    "reason": (
                                        "Lookahead found tied candidates with equal expected "
                                        "follow-up deductions and equal mine risk; tie policy is abstain."
                                    ),
                                })
                            else:
                                chosen = min(best, key=lambda item: item.cell)
                                row, col = chosen.cell
                                self.moves += 1
                                if chosen.mine_probability >= 1.0:
                                    self.visible[row][col] = "*"
                                    self.status = "lost"
                                    action = "LOOKAHEAD_GUESS_HIT"
                                    result_text = "The scenario-selected uncertain reveal hit a mine."
                                else:
                                    self._reveal(chosen.cell)
                                    action = "LOOKAHEAD_GUESS_REVEAL"
                                    result_text = "The scenario-selected uncertain reveal was safe."
                                self.history.append({
                                    "turn": self.moves, "action": action, "cell": [row, col],
                                    "estimated_mine_probability": chosen.mine_probability,
                                    "expected_followup_deductions": chosen.expected_followup_deductions,
                                    "scenario_outcomes": [
                                        {
                                            "label": item.label,
                                            "probability": item.probability,
                                            "followup_safe": item.followup_safe,
                                            "followup_mines": item.followup_mines,
                                        }
                                        for item in chosen.outcomes
                                    ],
                                    "scenario_branch_count": len(chosen.scenario_run.nodes),
                                    "reason": (
                                        "Eru compared hypothetical clue outcomes using only visible "
                                        "constraints, preferred the candidate with the greatest "
                                        "expected number of follow-up deductions among candidates "
                                        "within the risk limit, and used lower risk as the tie-break. "
                                        + result_text
                                    ),
                                })
                else:
                    actions = tuple(
                        UncertainAction(
                            f"{item.cell[0]:03d},{item.cell[1]:03d}",
                            (
                                DecisionOutcome("safe reveal", 1.0 - item.mine_probability, 1.0),
                                DecisionOutcome("mine hit", item.mine_probability, -1.0),
                            ),
                            (
                                "Uniformly weighted satisfying assignments of the visible "
                                "local clue constraints; global remaining-mine count omitted."
                            ),
                        )
                        for item in risk_analysis.estimates
                    )
                    decision = evaluate_uncertain_actions(
                        actions,
                        policy=UncertainDecisionPolicy(
                            maximum_loss_probability=self.max_risk,
                            tie_breaker=self.tie_breaker,
                        ),
                    )
                    if decision.selected is None:
                        self.status = "stalled"
                        self.history.append({
                            "turn": self.moves + 1, "action": "ABSTAIN",
                            "reason": decision.explanation
                                      + f" Stop reason: {decision.stop_reason}.",
                        })
                    else:
                        row, col = (
                            int(value)
                            for value in decision.selected.action.action_id.split(",")
                        )
                        cell = (row, col)
                        estimate = next(
                            item for item in risk_analysis.estimates
                            if item.cell == cell
                        )
                        self.moves += 1
                        if cell in self.mines:
                            self.visible[row][col] = "*"
                            self.status = "lost"
                            action = "GUESS_HIT"
                            result_text = "The uncertain choice hit a mine."
                        else:
                            self._reveal(cell)
                            action = "GUESS_REVEAL"
                            result_text = "The uncertain choice revealed a safe square."
                        self.history.append({
                            "turn": self.moves, "action": action, "cell": [row, col],
                            "estimated_mine_probability": estimate.mine_probability,
                            "estimate_basis": actions[0].estimate_basis,
                            "reason": (
                                decision.explanation + " " + result_text
                            ),
                        })
            else:
                self.status = "stalled"
                self.history.append({
                    "turn": self.moves + 1, "action": "ABSTAIN",
                    "reason": "No safe square or mine is logically forced by the visible board. "
                              "Deductions-only mode is enabled, so Eru stopped rather than guessing.",
                })
        if self.status == "playing" and self._won():
            self.status = "won"
            self.history.append({"turn": self.moves + 1, "action": "WIN",
                                 "reason": "Every non-mine square has been revealed."})
        return self.public_state()


SESSION: GameSession | None = None


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, payload: Any, content_type: str = "application/json") -> None:
        body = payload if isinstance(payload, bytes) else (
            json.dumps(payload).encode("utf-8") if content_type == "application/json"
            else str(payload).encode("utf-8")
        )
        self.send_response(status)
        self.send_header("Content-Type", content_type + ("; charset=utf-8" if "charset" not in content_type else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        global SESSION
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
                first_cell = None
                if data.get("first_mode") == "custom":
                    first_cell = (int(data["first_row"]), int(data["first_col"]))
                seed_value = data.get("seed")
                seed = None if seed_value in (None, "") else int(seed_value)
                SESSION = GameSession.create(
                    int(data["width"]), int(data["height"]), int(data["mines"]),
                    seed, data.get("first_mode", "center"), first_cell,
                    data.get("decision_mode", "deductions"),
                    float(data.get("max_risk", 1.0)),
                    data.get("tie_breaker", "stable_id"),
                )
                self._send(200, SESSION.public_state())
            elif self.path == "/api/step":
                if SESSION is None:
                    raise ValueError("Start a game first.")
                self._send(200, SESSION.step())
            elif self.path == "/api/reset":
                if SESSION is None:
                    raise ValueError("Start a game first.")
                SESSION = GameSession.create(
                    SESSION.width, SESSION.height, SESSION.mine_count,
                    SESSION.seed, SESSION.first_mode, SESSION.first_cell,
                    SESSION.decision_mode, SESSION.max_risk, SESSION.tie_breaker,
                )
                self._send(200, SESSION.public_state())
            else:
                self._send(404, {"error": "Not found"})
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            self._send(400, {"error": str(exc)})

    def log_message(self, fmt, *args):
        print("[Minesweeper Web] " + fmt % args)


if __name__ == "__main__":
    print(f"Eru Minesweeper spectator: http://{HOST}:{PORT}")
    print("Local only: the hidden mine layout stays on this Python process.")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
