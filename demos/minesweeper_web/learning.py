"""Experience-driven Minesweeper learner built on the generic scientific-learning system.

This plugin does not contain Minesweeper deduction rules. It converts a target
cell's visible local neighborhood into neutral symbolic features, records the
observed result of revealing that target, and proposes provisional patterns
from repeated experience. Learned patterns guide exploration only; they are
never treated as proofs or used to flag cells.
"""
from __future__ import annotations

import json
import random
from typing import Mapping

from eru.knowledge.core.observation_hypothesis_generator import (
    ObservationHypothesisGenerator,
)
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle


class MinesweeperExperienceLearner:
    """Persistent, evidence-backed pattern learner for Minesweeper reveal actions."""

    ENVIRONMENT_ID = "eru.minesweeper.v1"

    def __init__(self, cycle: ScientificLearningCycle | None = None) -> None:
        self.cycle = cycle or ScientificLearningCycle()
        self.generator = ObservationHypothesisGenerator(
            self.cycle.learning, minimum_support=2, max_condition_count=2
        )
        self.games_played = 0
        self.games_won = 0
        self.games_lost = 0

    @staticmethod
    def _neighbors(rows: tuple[str, ...], row: int, col: int):
        height, width = len(rows), len(rows[0])
        for nr in range(max(0, row - 1), min(height, row + 2)):
            for nc in range(max(0, col - 1), min(width, col + 2)):
                if (nr, nc) != (row, col):
                    yield nr, nc

    @classmethod
    def features_for_target(
        cls, state: Mapping[str, str], action: str
    ) -> dict[str, str]:
        """Describe visible neighborhood structure without solving its meaning."""
        if not action.startswith("reveal:"):
            raise ValueError("the learner only models reveal actions")
        try:
            _, row_text, col_text = action.split(":")
            row, col = int(row_text), int(col_text)
            rows = tuple(state["board"].split("|"))
        except (KeyError, ValueError) as exc:
            raise ValueError("invalid visible board or reveal action") from exc
        if not rows or not rows[0] or any(len(item) != len(rows[0]) for item in rows):
            raise ValueError("visible board must be a non-empty rectangle")
        if not (0 <= row < len(rows) and 0 <= col < len(rows[0])):
            raise ValueError("reveal target is outside the visible board")
        if rows[row][col] != "?":
            raise ValueError("reveal target must currently be hidden")

        height, width = len(rows), len(rows[0])
        features: dict[str, str] = {
            "board_height": str(height),
            "board_width": str(width),
            "board_hidden_count": str(sum(cell == "?" for line in rows for cell in line)),
            "board_flag_count": str(sum(cell == "F" for line in rows for cell in line)),
            "board_revealed_count": str(sum(cell.isdigit() for line in rows for cell in line)),
            "target_edge_count": str(
                8 - sum(1 for _ in cls._neighbors(rows, row, col))
            ),
            "target_position": (
                "corner" if row in {0, height - 1} and col in {0, width - 1}
                else "edge" if row in {0, height - 1} or col in {0, width - 1}
                else "interior"
            ),
        }
        symbol_counts = {"hidden": 0, "flag": 0, "clue": 0}
        clue_context: dict[str, dict[str, str]] = {}
        directions = (
            ("NW", -1, -1), ("N", -1, 0), ("NE", -1, 1),
            ("W", 0, -1),                    ("E", 0, 1),
            ("SW", 1, -1),  ("S", 1, 0), ("SE", 1, 1),
        )
        for direction, row_delta, col_delta in directions:
            nr, nc = row + row_delta, col + col_delta
            if not (0 <= nr < height and 0 <= nc < width):
                features[f"neighbor_{direction}"] = "EDGE"
                continue
            value = rows[nr][nc]
            if value == "?":
                features[f"neighbor_{direction}"] = "HIDDEN"
                symbol_counts["hidden"] += 1
            elif value == "F":
                features[f"neighbor_{direction}"] = "FLAG"
                symbol_counts["flag"] += 1
            else:
                features[f"neighbor_{direction}"] = f"CLUE_{value}"
                symbol_counts["clue"] += 1
                hidden_around_clue = sum(
                    rows[ar][ac] == "?"
                    for ar, ac in cls._neighbors(rows, nr, nc)
                )
                flags_around_clue = sum(
                    rows[ar][ac] == "F"
                    for ar, ac in cls._neighbors(rows, nr, nc)
                )
                revealed_around_clue = sum(
                    rows[ar][ac].isdigit()
                    for ar, ac in cls._neighbors(rows, nr, nc)
                )
                # Keep directional clue context together as one bounded feature.
                clue_context[direction] = {
                    "value": value,
                    "hidden": str(hidden_around_clue),
                    "flags": str(flags_around_clue),
                    "revealed": str(revealed_around_clue),
                }

        for key, value in symbol_counts.items():
            features[f"adjacent_{key}_count"] = str(value)
        if clue_context:
            features["nearby_clue_context"] = json.dumps(
                clue_context, sort_keys=True, separators=(",", ":")
            )
        return features

    def record_transition(
        self,
        state_before: Mapping[str, str],
        action: str,
        observed_outcome: str,
    ) -> None:
        """Record a normalized outcome while retaining the source observation."""
        if not action.startswith("reveal:"):
            return
        features = self.features_for_target(state_before, action)
        outcome = "MINE_HIT" if observed_outcome == "MINE_HIT" else "SAFE_REVEAL"
        self.cycle.learning.record_observation(
            self.ENVIRONMENT_ID,
            features,
            "reveal",
            outcome,
            source="minesweeper-visible-action-result",
        )
        self.generator.generate(
            environment_id=self.ENVIRONMENT_ID, action="reveal"
        )

    def choose_action(
        self,
        state: Mapping[str, str],
        legal_actions: tuple[str, ...],
        rng: random.Random,
    ) -> tuple[str | None, dict[str, object]]:
        """Prefer repeatedly observed safe contexts; otherwise explore uniformly."""
        reveal_actions = tuple(
            action for action in legal_actions if action.startswith("reveal:")
        )
        if not reveal_actions:
            return None, {
                "reason": "Learning mode only explores reveal actions; no reveal is available."
            }

        report = self.generator.generate(
            environment_id=self.ENVIRONMENT_ID, action="reveal"
        )
        candidates_by_action = []
        learned_mine_actions: set[str] = set()
        for action in reveal_actions:
            features = self.features_for_target(state, action)
            matching = [
                candidate for candidate in report.candidates
                if candidate.support_count >= 2
                and candidate.challenge_count == 0
                and any(key.startswith("nearby_clue_") for key, _ in candidate.condition)
                and all(features.get(key) == value for key, value in candidate.condition)
            ]
            safe = [
                candidate for candidate in matching
                if candidate.outcome == "SAFE_REVEAL"
            ]
            mine = [
                candidate for candidate in matching
                if candidate.outcome == "MINE_HIT"
            ]
            if mine:
                # A matching mine pattern, including a conflict, is not safe to explore blindly.
                learned_mine_actions.add(action)
            if safe and not mine:
                best = max(
                    safe,
                    key=lambda item: (
                        item.support_count, -len(item.condition),
                        tuple(item.condition),
                    ),
                )
                candidates_by_action.append((action, best))

        if candidates_by_action:
            action, candidate = max(
                candidates_by_action,
                key=lambda pair: (
                    pair[1].support_count,
                    -len(pair[1].condition),
                    pair[0],
                ),
            )
            _, row_text, col_text = action.split(":")
            return action, {
                "action": action,
                "cell": (int(row_text), int(col_text)),
                "history_action": "LEARNED_PREDICTION",
                "learning_basis": "A matching provisional pattern has repeated safe-reveal outcomes.",
                "learned_hypothesis": candidate.hypothesis.interpretation,
                "learned_support": candidate.support_count,
                "learned_condition": dict(candidate.condition),
                "reason": (
                    "Eru selected this cell using a provisional pattern learned from "
                    f"{candidate.support_count} matching observations. This is an empirical "
                    "prediction, not a proof of safety."
                ),
            }

        unexplored = tuple(action for action in reveal_actions if action not in learned_mine_actions)
        if not unexplored:
            return None, {
                "reason": "Every available reveal matches a repeated provisional mine-hit pattern. "
                          "Learning mode abstained rather than treating an empirical prediction as certainty."
            }
        action = rng.choice(unexplored)
        _, row_text, col_text = action.split(":")
        return action, {
            "action": action,
            "cell": (int(row_text), int(col_text)),
            "history_action": "LEARNING_EXPLORATION",
            "learning_basis": "No sufficiently supported matching pattern was available; exploratory reveal.",
            "reason": (
                "No learned pattern currently supports this target. Eru selected an "
                "exploratory reveal to collect another observation; no safety claim is made."
            ),
        }

    def record_game_started(self) -> None:
        """Count a newly generated learning-mode board as a game played."""
        self.games_played += 1

    def record_game_result(self, status: str) -> None:
        """Count terminal outcomes; stalled/error sessions are neither wins nor losses."""
        normalized = status.lower()
        if normalized not in {"won", "lost"}:
            return
        if normalized == "won":
            self.games_won += 1
        else:
            self.games_lost += 1

    def public_summary(self) -> dict[str, object]:
        report = self.generator.generate(
            environment_id=self.ENVIRONMENT_ID, action="reveal"
        )
        return {
            "observations": len(self.cycle.learning.observations()),
            "games_played": self.games_played,
            "games_won": self.games_won,
            "games_lost": self.games_lost,
            "hypotheses": [
                {
                    "statement": item.hypothesis.interpretation,
                    "condition": dict(item.condition),
                    "outcome": item.outcome,
                    "support": item.support_count,
                    "challenges": item.challenge_count,
                    "status": item.hypothesis.status.value,
                }
                for item in report.candidates
            ],
        }


SHARED_MINESWEEPER_LEARNER = MinesweeperExperienceLearner()
