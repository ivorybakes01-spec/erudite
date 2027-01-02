"""Local browser interface for Eru's interactive Minesweeper session.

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
from demos.minesweeper_web.learning import (
    MinesweeperExperienceLearner,
    SHARED_MINESWEEPER_LEARNER,
)
from eru.knowledge.core.minesweeper_environment import MinesweeperEnvironmentAdapter
from eru.knowledge.core.interactive_scientific_exploration import InteractiveScientificExplorationSession
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle
from eru.knowledge.core.minesweeper_uncertainty import MinesweeperRiskEstimator
from eru.knowledge.core.minesweeper_lookahead import MinesweeperLookahead
from eru.knowledge.core.world_context import WorldContextEngine, WorldContextSnapshot
from eru.knowledge.core.world_model import WorldModel
from eru.knowledge.core.uncertain_decisions import (
    DecisionContext,
    DecisionOutcome,
    UncertainAction,
    UncertainDecisionPolicy,
    evaluate_uncertain_actions,
)

HOST, PORT = "127.0.0.1", 8765
HTML_PATH = Path(__file__).with_name("index.html")



class MinesweeperLabActionPolicy:
    """Select actions from visible state only; never receive the game or hidden layout."""

    def __init__(
        self,
        *,
        decision_mode: str,
        max_risk: float,
        tie_breaker: str,
        reasoner: MinesweeperReasoner,
        risk_estimator: MinesweeperRiskEstimator,
        lookahead_analyzer: MinesweeperLookahead,
        guess_rng: random.Random,
        learning_memory: MinesweeperExperienceLearner | None = None,
    ) -> None:
        self.decision_mode = decision_mode
        self.max_risk = max_risk
        self.tie_breaker = tie_breaker
        self.reasoner = reasoner
        self.risk_estimator = risk_estimator
        self.lookahead_analyzer = lookahead_analyzer
        self.guess_rng = guess_rng
        self.learning_memory = learning_memory or SHARED_MINESWEEPER_LEARNER
        self.last_decision: dict[str, Any] = {}

    def choose_with_context(
        self, state: dict[str, str], legal_actions: tuple[str, ...],
        context: WorldContextSnapshot,
    ) -> str | None:
        """Make the current observation history available to policy evaluation."""
        if self.decision_mode == "learn":
            action, decision = self.learning_memory.choose_action(
                state, legal_actions, self.guess_rng, context=context
            )
            self.last_decision = decision
        else:
            action = self(state, legal_actions)
        if context is not None and "world_context_evidence" not in self.last_decision:
            self.last_decision["world_context_evidence"] = {
                "environment_id": context.environment_id,
                "recent_observation_ids": [
                    item.id for item in context.recent_observations
                ],
                "recent_action_ids": [item.id for item in context.actions],
                "recent_actions": [
                    {
                        "id": item.id,
                        "actor": item.actor.value,
                        "description": item.description,
                        "before_observation_id": item.before_observation_id,
                        "after_observation_id": item.after_observation_id,
                    }
                    for item in context.actions
                ],
                "changed_keys": [item.key for item in context.changes],
            }
        return action

    def __call__(self, state: dict[str, str], legal_actions: tuple[str, ...]) -> str | None:
        self.last_decision = {}
        if self.decision_mode == "learn":
            action, decision = self.learning_memory.choose_action(
                state, legal_actions, self.guess_rng
            )
            self.last_decision = decision
            return action

        rows = tuple(state["board"].split("|"))
        analysis = self.reasoner.analyze(rows)

        if analysis.contradiction:
            self.last_decision = {
                "terminal_status": "error",
                "reason": "Eru detected inconsistent visible constraints: " + analysis.contradiction,
            }
            return None

        def choose(cell: tuple[int, int], operation: str, reason: str, **details: Any) -> str | None:
            action = f"{operation}:{cell[0]}:{cell[1]}"
            if action not in legal_actions:
                return None
            self.last_decision = {
                "action": action,
                "cell": cell,
                "history_action": "REVEAL" if operation == "reveal" else "FLAG",
                "reason": reason,
                **details,
            }
            return action

        if analysis.safe_cells:
            cell = analysis.safe_cells[0]
            deduction = next((item for item in analysis.deductions if item.cell == cell), None)
            return choose(
                cell, "reveal",
                deduction.explanation if deduction else "The visible constraints force this square safe.",
                evidence=[{"clue": list(source), "constraint_cells": [list(x) for x in sorted(item.cells)],
                           "mine_count": item.mine_count}
                          for item in analysis.constraints for source in item.sources if cell in item.cells],
            )

        if analysis.mine_cells:
            cell = analysis.mine_cells[0]
            deduction = next((item for item in analysis.deductions if item.cell == cell), None)
            return choose(
                cell, "flag",
                deduction.explanation if deduction else "The visible constraints force this square to contain a mine.",
                evidence=[{"clue": list(source), "constraint_cells": [list(x) for x in sorted(item.cells)],
                           "mine_count": item.mine_count}
                          for item in analysis.constraints for source in item.sources if cell in item.cells],
            )

        if self.decision_mode == "deductions":
            self.last_decision = {
                "reason": "No safe square or mine is logically forced by the visible board. "
                          "Deductions-only mode is enabled, so Eru abstained rather than guessing."
            }
            return None

        risk = self.risk_estimator.estimate(rows, analysis.constraints)
        if risk.contradiction:
            self.last_decision = {
                "terminal_status": "error",
                "reason": "Risk estimation found inconsistent constraints: " + risk.contradiction,
            }
            return None

        if risk.unsupported_reason or not risk.estimates:
            if self.decision_mode == "lookahead":
                self.last_decision = {
                    "reason": "Lookahead requires a supported visible-constraint model. "
                              + (risk.unsupported_reason or "No risk estimates are available.")
                              + " No uninformed fallback is used in lookahead mode."
                }
                return None
            hidden = [
                (r, c) for r in range(len(rows)) for c in range(len(rows[0]))
                if rows[r][c] == "?"
            ]
            if not hidden:
                self.last_decision = {"reason": "No hidden cells remain."}
                return None
            cell = self.guess_rng.choice(hidden)
            return choose(
                cell, "reveal",
                "No usable risk estimate was available. The GAME context permits an exploratory "
                "choice; this is not a probability estimate or safety claim.",
                history_action="UNINFORMED_GUESS",
                choice_basis="Uniform choice among hidden cells because no supported estimate was available.",
            )

        certain_safe = next((item for item in risk.estimates if item.mine_probability == 0.0), None)
        if certain_safe is not None:
            return choose(
                certain_safe.cell, "reveal",
                f"Exact enumeration found this cell safe in all {certain_safe.total_assignments} "
                "satisfying assignments of its local clue component.",
            )
        certain_mine = next((item for item in risk.estimates if item.mine_probability == 1.0), None)
        if certain_mine is not None:
            return choose(
                certain_mine.cell, "flag",
                f"Exact enumeration found this cell mined in all {certain_mine.total_assignments} "
                "satisfying assignments of its local clue component.",
            )

        if self.decision_mode == "lookahead":
            lookahead = self.lookahead_analyzer.analyze(rows, analysis.constraints)
            if lookahead.contradiction or not lookahead.candidates:
                detail = lookahead.contradiction or (
                    lookahead.unsupported[0][1] if lookahead.unsupported
                    else "No candidate has a supported lookahead model."
                )
                self.last_decision = {
                    "reason": "Eru could not complete a supported scenario analysis: " + detail
                }
                return None
            eligible = [item for item in lookahead.candidates if item.mine_probability <= self.max_risk]
            if not eligible:
                self.last_decision = {
                    "reason": f"Every lookahead candidate exceeds the configured {self.max_risk:.0%} maximum mine-risk threshold."
                }
                return None
            best_score = max(item.expected_followup_deductions for item in eligible)
            best = [item for item in eligible if abs(item.expected_followup_deductions - best_score) < 1e-12]
            lowest_risk = min(item.mine_probability for item in best)
            best = [item for item in best if abs(item.mine_probability - lowest_risk) < 1e-12]
            if len(best) > 1 and self.tie_breaker == "abstain":
                self.last_decision = {
                    "reason": "Lookahead found tied candidates with equal expected follow-up deductions "
                              "and equal mine risk; tie policy is abstain."
                }
                return None
            chosen = min(best, key=lambda item: item.cell)
            return choose(
                chosen.cell, "reveal",
                "Eru compared hypothetical clue outcomes using visible constraints, preferred the "
                "candidate with the greatest expected follow-up deductions within the risk limit, "
                "and used lower estimated risk as the tie-break.",
                estimated_mine_probability=chosen.mine_probability,
                expected_followup_deductions=chosen.expected_followup_deductions,
                scenario_outcomes=[
                    {"label": item.label, "probability": item.probability,
                     "followup_safe": item.followup_safe, "followup_mines": item.followup_mines}
                    for item in chosen.outcomes
                ],
                scenario_branch_count=len(chosen.scenario_run.nodes),
                history_action="LOOKAHEAD_GUESS",
            )

        actions = tuple(
            UncertainAction(
                f"{item.cell[0]:03d},{item.cell[1]:03d}",
                (
                    DecisionOutcome("safe reveal", 1.0 - item.mine_probability, 1.0),
                    DecisionOutcome("mine hit", item.mine_probability, -1.0),
                ),
                "Uniformly weighted satisfying assignments of visible local clue constraints; "
                "global remaining-mine count omitted.",
            )
            for item in risk.estimates
        )
        decision = evaluate_uncertain_actions(
            actions,
            policy=UncertainDecisionPolicy(
                maximum_loss_probability=self.max_risk,
                tie_breaker=self.tie_breaker,
            ),
        )
        if decision.selected is None:
            self.last_decision = {
                "reason": decision.explanation + f" Stop reason: {decision.stop_reason}."
            }
            return None
        row, col = (int(value) for value in decision.selected.action.action_id.split(","))
        estimate = next(item for item in risk.estimates if item.cell == (row, col))
        return choose(
            (row, col), "reveal",
            decision.explanation + " This remains an uncertain choice, not a deduction.",
            estimated_mine_probability=estimate.mine_probability,
            estimate_basis=decision.selected.action.estimate_basis,
            history_action="GUESS",
        )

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
    visible: list[list[str]] = field(default_factory=list)
    status: str = "ready"
    moves: int = 0
    reasoner: MinesweeperReasoner = field(default_factory=MinesweeperReasoner)
    history: list[dict[str, Any]] = field(default_factory=list)
    guess_rng: random.Random = field(default_factory=random.Random, repr=False)
    adapter: MinesweeperEnvironmentAdapter | None = field(default=None, init=False, repr=False)
    learning_cycle: ScientificLearningCycle = field(default_factory=ScientificLearningCycle, init=False, repr=False)
    interactive_session: InteractiveScientificExplorationSession | None = field(default=None, init=False, repr=False)
    action_policy: Any = field(default=None, init=False, repr=False)
    world_model: WorldModel | None = field(default=None, init=False, repr=False)
    world_context: WorldContextEngine | None = field(default=None, init=False, repr=False)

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
        if decision_mode not in {"deductions", "risk", "lookahead", "learn"}:
            raise ValueError("Decision mode must be deductions, risk, lookahead, or learn.")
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
        mines = set(rng.sample(candidates, mine_count))
        # The environment adapter is the sole owner of game transitions,
        # including the engine-provided empty opening.
        game.adapter = MinesweeperEnvironmentAdapter(
            game.view(), mines, first_reveal_safe=False
        )
        game.adapter.execute_action(f"reveal:{sr}:{sc}")
        game.visible = [
            list(row) for row in game.adapter.observe()["board"].split("|")
        ]
        game.status = game.adapter.observe()["status"].lower()
        game.world_model = WorldModel(game.adapter.environment_id)
        game.world_model.observe(
            game.adapter.observe(), source="minesweeper:initial-visible-state"
        )
        game.world_context = WorldContextEngine(game.world_model)
        game.history.append({
            "turn": 0, "action": "INITIAL REVEAL",
            "cell": list(safe_start),
            "reason": "The game engine opened the configured first square with zero adjacent mines. "
                      "Eru receives only the resulting visible clue.",
        })
        if game.status == "won":
            game.history.append({
                "turn": 0, "action": "WIN",
                "reason": "The engine-provided opening revealed every non-mine square.",
            })
        game.action_policy = MinesweeperLabActionPolicy(
            decision_mode=game.decision_mode,
            max_risk=game.max_risk,
            tie_breaker=game.tie_breaker,
            reasoner=game.reasoner,
            risk_estimator=game.risk_estimator,
            lookahead_analyzer=game.lookahead_analyzer,
            guess_rng=game.guess_rng,
            learning_memory=SHARED_MINESWEEPER_LEARNER,
        )
        game.interactive_session = InteractiveScientificExplorationSession(
            game.learning_cycle,
            game.adapter,
            action_policy=game.action_policy,
            use_discriminating_experiments=False,
            context=game.world_context,
            action_guard=lambda action, state: (
                dict(game.adapter.observe()) == dict(state)
                and action in game.adapter.available_actions()
            ),
        )
        if game.decision_mode == "learn":
            game.action_policy.learning_memory.record_game_started()
            if game.status == "won":
                game.action_policy.learning_memory.record_game_result("won")
        return game

    def _choose_start(self, rng: random.Random) -> tuple[int, int]:
        if self.first_mode == "random":
            return rng.randrange(self.height), rng.randrange(self.width)
        if self.first_mode == "custom":
            assert self.first_cell is not None
            return self.first_cell
        return self.height // 2, self.width // 2

    def view(self) -> tuple[str, ...]:
        return tuple("".join(row) for row in self.visible)

    def public_state(self) -> dict[str, Any]:
        analysis = (
            self.reasoner.analyze(self.view())
            if self.status == "playing" and self.decision_mode != "learn"
            else None
        )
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
        context_snapshot = self.world_context.build() if self.world_context is not None else None
        return {
            "width": self.width, "height": self.height,
            "mine_count": self.mine_count,
            "status": self.status, "moves": self.moves,
            "decision_mode": self.decision_mode, "decision_context": self.decision_context.value,
            "max_risk": self.max_risk,
            "tie_breaker": self.tie_breaker,
            "visible": self.view(),
            "history": self.history[-100:],
            "learning": self.action_policy.learning_memory.public_summary()
            if self.decision_mode == "learn" and self.action_policy is not None else None,
            "world_context": None if context_snapshot is None else {
                "observation_count": len(self.world_model.observations()),
                "recent_observations": [
                    {"id": item.id, "sequence": item.sequence, "values": dict(item.values)}
                    for item in context_snapshot.recent_observations
                ],
                "changes": [
                    {
                        "key": item.key,
                        "previous_value": item.previous_value,
                        "current_value": item.current_value,
                        "before_observation_id": item.before_observation_id,
                        "after_observation_id": item.after_observation_id,
                    }
                    for item in context_snapshot.changes
                ],
                "actions": [
                    {
                        "id": item.id, "actor": item.actor.value,
                        "description": item.description,
                        "before_observation_id": item.before_observation_id,
                        "after_observation_id": item.after_observation_id,
                    }
                    for item in context_snapshot.actions
                ],
            },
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
        """Execute exactly one policy-selected move through the generic session."""
        if self.status != "playing":
            return self.public_state()
        if self.adapter is None or self.interactive_session is None:
            raise RuntimeError("Minesweeper environment session was not initialized")

        report = self.interactive_session.run(max_actions=1)
        decision = self.action_policy.last_decision
        visible_state = dict(self.adapter.observe())
        self.visible = [list(row) for row in visible_state["board"].split("|")]
        self.moves += report.actions_executed

        if report.actions_executed:
            observation = report.cycle_reports[-1].observation
            action = decision.get("action", "ACTION")
            if self.decision_mode == "learn":
                self.action_policy.learning_memory.record_transition(
                    dict(observation.state_before), action, observation.outcome
                )
            cell = decision.get("cell")
            outcome = observation.outcome
            entry = {
                "turn": self.moves,
                "action": decision.get("history_action", action.upper()),
                "cell": list(cell) if cell is not None else None,
                "reason": decision.get("reason", "The configured Minesweeper policy selected this action."),
                "outcome": outcome,
            }
            for key in (
                "estimated_mine_probability",
                "estimate_basis",
                "expected_followup_deductions",
                "scenario_outcomes",
                "scenario_branch_count",
                "choice_basis",
                "evidence",
                "learning_basis",
                "learned_hypothesis",
                "learned_support",
                "learned_condition",
                "world_context_evidence",
            ):
                if key in decision:
                    entry[key] = decision[key]
            history_action = decision.get("history_action", "REVEAL")
            if outcome == "MINE_HIT":
                if cell is not None:
                    self.visible[cell[0]][cell[1]] = "*"
                hit_actions = {
                    "UNINFORMED_GUESS": "UNINFORMED_GUESS_HIT",
                    "LEARNED_PREDICTION": "LEARNED_PREDICTION_HIT",
                    "LEARNING_EXPLORATION": "LEARNING_EXPLORATION_HIT",
                    "LOOKAHEAD_GUESS": "LOOKAHEAD_GUESS_HIT",
                    "GUESS": "GUESS_HIT",
                }
                entry["action"] = hit_actions.get(history_action, "REVEAL_HIT")
                entry["reason"] = entry["reason"] + " The reveal hit a mine."
            else:
                reveal_actions = {
                    "UNINFORMED_GUESS": "UNINFORMED_GUESS_REVEAL",
                    "LEARNED_PREDICTION": "LEARNED_PREDICTION_REVEAL",
                    "LEARNING_EXPLORATION": "LEARNING_EXPLORATION_REVEAL",
                    "LOOKAHEAD_GUESS": "LOOKAHEAD_GUESS_REVEAL",
                    "GUESS": "GUESS_REVEAL",
                }
                entry["action"] = reveal_actions.get(history_action, history_action)
            self.history.append(entry)

        if visible_state["status"] == "LOST":
            self.status = "lost"
        elif visible_state["status"] == "WON":
            self.status = "won"
            self.history.append({
                "turn": self.moves + 1,
                "action": "WIN",
                "reason": "Every non-mine square has been revealed.",
            })
        elif report.stop_reason == "ACTION_POLICY_ABSTAINED":
            self.status = "error" if decision.get("terminal_status") == "error" else "stalled"
            self.history.append({
                "turn": self.moves + 1,
                "action": "STOP" if self.status == "error" else "ABSTAIN",
                "reason": decision.get(
                    "reason",
                    "No action met the configured policy; Eru abstained.",
                ),
            })
        elif report.stop_reason == "NO_LEGAL_ACTIONS":
            self.status = "stalled"

        if self.decision_mode == "learn" and self.status in {"won", "lost"}:
            self.action_policy.learning_memory.record_game_result(self.status)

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
            elif self.path == "/api/teacher-guidance":
                if SESSION is None:
                    raise ValueError("Start a game first.")
                if SESSION.decision_mode != "learn":
                    raise ValueError("Teacher guidance is available only in Learn from experience mode.")
                guidance = SESSION.action_policy.learning_memory.submit_guidance(
                    str(data.get("kind", "QUESTION")),
                    str(data.get("content", "")),
                    str(data.get("scope", "general")),
                )
                self._send(200, {"guidance": guidance, "state": SESSION.public_state()})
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
