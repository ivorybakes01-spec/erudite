"""Experience-driven Minesweeper learner built on the generic scientific-learning system.

This plugin does not contain Minesweeper deduction rules. It converts a target
cell's visible local neighborhood into neutral symbolic features, records the
observed result of revealing that target, and proposes provisional patterns
from repeated experience. Learned patterns can guide exploration or trigger
reversible provisional flags; they are never treated as proofs.
"""
from __future__ import annotations

import json
import random
from typing import Mapping

from eru.knowledge.core.observation_hypothesis_generator import (
    ObservationHypothesisGenerator,
)
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle
from eru.knowledge.core.world_context import WorldContextSnapshot
from eru.knowledge.core.teaching_interface import (
    GuidanceKind, GuidanceReviewStatus, TeachingInterface,
)


class MinesweeperExperienceLearner:
    """Learn reveal outcomes and use repeated patterns to guide reveal/flag actions."""

    ENVIRONMENT_ID = "eru.minesweeper.v1"

    def __init__(self, cycle: ScientificLearningCycle | None = None) -> None:
        self.cycle = cycle or ScientificLearningCycle()
        self.generator = ObservationHypothesisGenerator(
            self.cycle.learning, minimum_support=2, max_condition_count=2
        )
        self._generation_cache_key: tuple[int, str | None] | None = None
        self._generation_cache = None
        self._generation_calls = 0
        self._generation_cache_hits = 0
        self.games_played = 0
        self.games_won = 0
        self.games_lost = 0
        self.teaching = TeachingInterface()

    def _generate_report(self):
        """Generate hypotheses once per observation-ledger version."""
        observations = tuple(
            item for item in self.cycle.learning.observations()
            if item.environment_id == self.ENVIRONMENT_ID and item.action == "reveal"
        )
        key = (len(observations), observations[-1].id if observations else None)
        if key == self._generation_cache_key and self._generation_cache is not None:
            self._generation_cache_hits += 1
            return self._generation_cache
        report = self.generator.generate(
            environment_id=self.ENVIRONMENT_ID, action="reveal"
        )
        self._generation_cache_key = key
        self._generation_cache = report
        self._generation_calls += 1
        return report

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
        if not action.startswith(("reveal:", "unflag:")):
            raise ValueError("the learner only models reveal targets and flagged-target review")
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
        expected = "F" if action.startswith("unflag:") else "?"
        if rows[row][col] != expected:
            raise ValueError("target visibility does not match the requested action")

        height, width = len(rows), len(rows[0])
        features: dict[str, str] = {
            "board_height": str(height),
            "board_width": str(width),
            "board_hidden_count": str(
                sum(cell == "?" for line in rows for cell in line)
                + int(action.startswith("unflag:"))
            ),
            "board_flag_count": str(
                sum(cell == "F" for line in rows for cell in line)
                - int(action.startswith("unflag:"))
            ),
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
                # For an unflag review, reconstruct the neighborhood as it
                # was before this target was flagged. Otherwise nearby clue
                # context changes solely because the target became F, causing
                # a matching learned pattern to appear to disappear.
                def effective_cell(ar: int, ac: int) -> str:
                    if action.startswith("unflag:") and (ar, ac) == (row, col):
                        return "?"
                    return rows[ar][ac]

                clue_neighbors = tuple(cls._neighbors(rows, nr, nc))
                hidden_around_clue = sum(
                    effective_cell(ar, ac) == "?"
                    for ar, ac in clue_neighbors
                )
                flags_around_clue = sum(
                    effective_cell(ar, ac) == "F"
                    for ar, ac in clue_neighbors
                )
                revealed_around_clue = sum(
                    effective_cell(ar, ac).isdigit()
                    for ar, ac in clue_neighbors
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

    GUIDANCE_SCOPES = {
        "general", "directional_neighborhood", "nearby_clue_context", "board_context"
    }

    def submit_guidance(
        self, kind: str, content: str, scope: str = "general",
        *, source: str = "human_teacher", teacher_id: str = "human",
    ) -> dict[str, object]:
        """Record teacher input and queue its structured focus for independent investigation."""
        if scope not in self.GUIDANCE_SCOPES:
            raise ValueError("unsupported Minesweeper investigation scope")
        item = self.teaching.submit(
            self.ENVIRONMENT_ID, GuidanceKind(kind), content,
            source=source, teacher_id=teacher_id, scope=scope,
        )
        review = self.teaching.record_review(
            item.id, GuidanceReviewStatus.INVESTIGATING,
            "Queued as an investigation priority. The learner will test relevant visible "
            "observations; this guidance does not select an action or establish a rule.",
        )
        return {
            "id": item.id, "kind": item.kind.value, "content": item.content,
            "scope": item.scope, "source": item.source, "teacher_id": item.teacher_id,
            "review": review.status.value, "review_rationale": review.rationale,
        }

    def _condition_matches_focus(self, condition: tuple[tuple[str, str], ...]) -> bool:
        guidance = self.teaching.all_guidance(environment_id=self.ENVIRONMENT_ID)
        if not guidance:
            return any(key.startswith("nearby_clue_") for key, _ in condition)
        scope = guidance[-1].scope or "general"
        keys = tuple(key for key, _ in condition)
        if scope == "directional_neighborhood":
            return any(key.startswith("neighbor_") for key in keys)
        if scope == "nearby_clue_context":
            return any(key.startswith("nearby_clue_") for key in keys)
        if scope == "board_context":
            return any(key.startswith(("board_", "target_", "adjacent_")) for key in keys)
        return True

    def _guidance_focus_score(self, features: Mapping[str, str]) -> int:
        guidance = self.teaching.all_guidance(environment_id=self.ENVIRONMENT_ID)
        if not guidance:
            return 0
        scope = guidance[-1].scope or "general"
        if scope == "directional_neighborhood":
            return sum(key.startswith("neighbor_") and value != "EDGE"
                       for key, value in features.items())
        if scope == "nearby_clue_context":
            context = features.get("nearby_clue_context")
            return len(json.loads(context)) if context else 0
        if scope == "board_context":
            # Prioritize targets whose visible aggregate context is more informative.
            return (
                int(features.get("target_position") == "corner")
                + 2 * int(features.get("adjacent_clue_count", "0") != "0")
                + int(features.get("adjacent_flag_count", "0") != "0")
            )
        return 0

    def guidance_summary(self) -> list[dict[str, object]]:
        result = []
        for item in self.teaching.all_guidance(environment_id=self.ENVIRONMENT_ID):
            review = self.teaching.latest_review(item.id)
            result.append({
                "id": item.id, "kind": item.kind.value, "content": item.content,
                "scope": item.scope, "source": item.source, "teacher_id": item.teacher_id,
                "review": review.status.value if review else "UNREVIEWED",
                "review_rationale": review.rationale if review else "",
            })
        return result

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
        self._generation_cache_key = None
        self._generation_cache = None

    @staticmethod
    def _context_evidence(context: WorldContextSnapshot) -> dict[str, object]:
        """Summarize supplied provenance; do not infer causes from chronology."""
        return {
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

    def choose_action(
        self,
        state: Mapping[str, str],
        legal_actions: tuple[str, ...],
        rng: random.Random,
        *,
        context: WorldContextSnapshot | None = None,
    ) -> tuple[str | None, dict[str, object]]:
        """Choose from learned experience and retain the supplied context evidence."""
        action, decision = self._choose_action_from_experience(
            state, legal_actions, rng
        )
        if context is not None:
            decision["world_context_evidence"] = self._context_evidence(context)
        return action, decision

    def _choose_action_from_experience(
        self,
        state: Mapping[str, str],
        legal_actions: tuple[str, ...],
        rng: random.Random,
    ) -> tuple[str | None, dict[str, object]]:
        """Prefer repeatedly observed safe contexts; otherwise explore uniformly."""
        reveal_actions = tuple(
            action for action in legal_actions if action.startswith("reveal:")
        )
        unflag_actions = tuple(
            action for action in legal_actions if action.startswith("unflag:")
        )
        if not reveal_actions and not unflag_actions:
            return None, {
                "reason": "No hidden cells or existing flags are available for investigation."
            }

        report = self._generate_report()
        candidates_by_action = []
        mine_flags = []
        learned_mine_actions: set[str] = set()
        for action in reveal_actions:
            features = self.features_for_target(state, action)
            matching = [
                candidate for candidate in report.candidates
                if candidate.support_count >= 2
                and candidate.challenge_count == 0
                and all(features.get(key) == value for key, value in candidate.condition)
                and self._condition_matches_focus(candidate.condition)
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
                # A repeated mine-hit pattern is a reason not to reveal this
                # cell. Flagging is a distinct, reversible action, not proof.
                learned_mine_actions.add(action)
                best_mine = max(
                    mine,
                    key=lambda item: (
                        item.support_count, -len(item.condition),
                        tuple(item.condition),
                    ),
                )
                _, row_text, col_text = action.split(":")
                flag_action = f"flag:{row_text}:{col_text}"
                if flag_action in legal_actions:
                    mine_flags.append((flag_action, best_mine))
            if safe and not mine:
                best = max(
                    safe,
                    key=lambda item: (
                        item.support_count, -len(item.condition),
                        tuple(item.condition),
                    ),
                )
                candidates_by_action.append((action, best))

        # A learned mine pattern should trigger a flag before Eru explores
        # another cell. This is explicitly an empirical warning, not a proof.
        if mine_flags:
            action, candidate = max(
                mine_flags,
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
                "history_action": "LEARNED_MINE_FLAG",
                "learning_basis": "A repeated provisional pattern matches prior mine-hit outcomes.",
                "learned_hypothesis": candidate.hypothesis.interpretation,
                "learned_support": candidate.support_count,
                "learned_condition": dict(candidate.condition),
                "reason": (
                    "Eru flagged this cell because its visible context matches "
                    f"{candidate.support_count} prior mine-hit observations. This is "
                    "an empirical prediction, not a proof; a flag does not verify the cell."
                ),
            }

        # Reconsider existing flags after the visible context changes. A flag
        # is only an empirical warning; if its mine-hit pattern no longer matches,
        # make the cell available again rather than permanently blocking a safe cell.
        for action in legal_actions:
            if not action.startswith("unflag:"):
                continue
            features = self.features_for_target(state, action)
            matching_mine = any(
                candidate.outcome == "MINE_HIT"
                and candidate.support_count >= 2
                and candidate.challenge_count == 0
                and all(features.get(key) == value for key, value in candidate.condition)
                and self._condition_matches_focus(candidate.condition)
                for candidate in report.candidates
            )
            if not matching_mine:
                _, row_text, col_text = action.split(":")
                return action, {
                    "action": action,
                    "cell": (int(row_text), int(col_text)),
                    "history_action": "LEARNED_FLAG_REVIEW",
                    "reason": (
                        "Eru removed an earlier empirical flag because the current visible "
                        "context no longer matches a repeated mine-hit pattern. The cell is "
                        "available for fresh investigation; this does not establish safety."
                    ),
                }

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
        # Teacher focus changes which visible contexts are investigated first, never
        # the legal action itself or the expected outcome.
        if self.teaching.all_guidance(environment_id=self.ENVIRONMENT_ID):
            scores = {
                action: self._guidance_focus_score(self.features_for_target(state, action))
                for action in unexplored
            }
            best_score = max(scores.values())
            unexplored = tuple(action for action in unexplored if scores[action] == best_score)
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
        report = self._generate_report()
        observations = tuple(
            item for item in self.cycle.learning.observations()
            if item.environment_id == self.ENVIRONMENT_ID and item.action == "reveal"
        )
        mine_hits = sum(item.outcome == "MINE_HIT" for item in observations)
        safe_reveals = sum(item.outcome == "SAFE_REVEAL" for item in observations)
        return {
            "observations": len(observations),
            "mine_hit_observations": mine_hits,
            "safe_reveal_observations": safe_reveals,
            "patterns_discovered": len(report.candidates),
            "mine_hit_patterns": sum(item.outcome == "MINE_HIT" for item in report.candidates),
            "safe_reveal_patterns": sum(item.outcome == "SAFE_REVEAL" for item in report.candidates),
            "patterns_with_challenges": sum(item.challenge_count > 0 for item in report.candidates),
            "eligible_mine_patterns": sum(
                item.outcome == "MINE_HIT"
                and item.support_count >= self.generator.minimum_support
                and item.challenge_count == 0
                for item in report.candidates
            ),
            "excluded_pattern_count": len(report.excluded),
            "discovery_generation_calls": self._generation_calls,
            "discovery_cache_hits": self._generation_cache_hits,
            "games_played": self.games_played,
            "games_won": self.games_won,
            "games_lost": self.games_lost,
            "teacher_guidance": self.guidance_summary(),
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
