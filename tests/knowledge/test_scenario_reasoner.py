"""Behavioral tests for bounded forward and counterfactual scenarios."""

from __future__ import annotations

import unittest

from eru.knowledge.core.planning import PlanningPattern
from eru.knowledge.core.scenario_reasoner import (
    ScenarioAction,
    ScenarioChange,
    ScenarioChangeKind,
    ScenarioFact,
    ScenarioOutcome,
    ScenarioReasoner,
    ScenarioState,
    ScenarioStatus,
)


def p(predicate: str, subject: str, obj: str) -> PlanningPattern:
    return PlanningPattern(predicate, (("SUBJECT", subject), ("OBJECT", obj)))


class ScenarioReasonerTests(unittest.TestCase):
    def test_forward_simulation_branches_into_success_and_failure(self) -> None:
        initial = ScenarioState.from_patterns((p("HAS_TOOL", "MIRA", "HAMMER"),))
        action = ScenarioAction(
            "build_bridge",
            (p("HAS_TOOL", "?PERSON", "HAMMER"),),
            (
                ScenarioOutcome("bridge_holds", "declared stable construction model", (p("BRIDGE_READY", "?PERSON", "RIVER"),)),
                ScenarioOutcome("bridge_collapses", "declared unstable construction model", (p("BRIDGE_FAILED", "?PERSON", "RIVER"),)),
            ),
        )
        run = ScenarioReasoner().simulate(
            initial, (action,), goal=p("BRIDGE_READY", "MIRA", "RIVER"), max_depth=3
        )
        self.assertEqual(run.kind, "FORWARD")
        self.assertEqual(len(run.nodes), 3)
        self.assertEqual(len(run.successful_nodes), 1)
        self.assertEqual(
            {node.outcome for node in run.leaves},
            {"bridge_holds", "bridge_collapses"},
        )
        self.assertTrue(all(node.status in {ScenarioStatus.GOAL_REACHED, ScenarioStatus.DEAD_END} for node in run.leaves))
        self.assertFalse(run.truncated)

    def test_counterfactual_modifies_a_copy_and_keeps_original_unchanged(self) -> None:
        initial = ScenarioState.from_patterns((p("HAS_TOOL", "MIRA", "HAMMER"),))
        action = ScenarioAction(
            "build_bridge",
            (p("HAS_TOOL", "?PERSON", "HAMMER"),),
            (ScenarioOutcome("built", "explicit action model", (p("BRIDGE_READY", "?PERSON", "RIVER"),)),),
        )
        change = ScenarioChange(
            ScenarioChangeKind.REMOVE,
            p("HAS_TOOL", "MIRA", "HAMMER"),
            "What if Mira had not brought the hammer?",
        )
        run = ScenarioReasoner().simulate_counterfactual(initial, (change,), (action,))
        self.assertEqual(run.kind, "COUNTERFACTUAL")
        self.assertTrue(initial.contains(p("HAS_TOOL", "MIRA", "HAMMER")))
        self.assertFalse(run.starting_state.contains(p("HAS_TOOL", "MIRA", "HAMMER")))
        self.assertEqual(run.leaves[0].status, ScenarioStatus.DEAD_END)
        self.assertEqual(run.changes, (change,))

    def test_scenario_effects_never_mutate_semantic_input_state(self) -> None:
        initial = ScenarioState.from_patterns((p("AT", "MIRA", "GATE"),))
        action = ScenarioAction(
            "open_gate",
            (p("AT", "?PERSON", "GATE"),),
            (ScenarioOutcome("opened", "declared rule", (p("OPEN", "GATE", "TRUE"),)),),
        )
        run = ScenarioReasoner().simulate(initial, (action,))
        self.assertFalse(initial.contains(p("OPEN", "GATE", "TRUE")))
        self.assertTrue(run.leaves[0].state.contains(p("OPEN", "GATE", "TRUE")))

    def test_depth_limit_is_explicit_not_reported_as_failure(self) -> None:
        initial = ScenarioState.from_patterns((p("AT", "MIRA", "A"),))
        action = ScenarioAction(
            "move",
            (p("AT", "?PERSON", "A"),),
            (ScenarioOutcome("moved", "declared movement model", (p("AT", "?PERSON", "B"),), (p("AT", "?PERSON", "A"),)),),
        )
        run = ScenarioReasoner().simulate(initial, (action,), goal=p("AT", "MIRA", "C"), max_depth=1)
        self.assertEqual(run.leaves[0].status, ScenarioStatus.DEPTH_LIMIT)
        self.assertFalse(run.truncated)
        self.assertFalse(run.successful_nodes)

    def test_cycle_is_detected_within_a_branch(self) -> None:
        initial = ScenarioState.from_patterns((p("AT", "MIRA", "A"),))
        to_b = ScenarioAction("to_b", (p("AT", "?PERSON", "A"),), (ScenarioOutcome("move", "model", (p("AT", "?PERSON", "B"),), (p("AT", "?PERSON", "A"),)),))
        to_a = ScenarioAction("to_a", (p("AT", "?PERSON", "B"),), (ScenarioOutcome("move", "model", (p("AT", "?PERSON", "A"),), (p("AT", "?PERSON", "B"),)),))
        run = ScenarioReasoner().simulate(initial, (to_b, to_a), max_depth=5)
        self.assertEqual(run.leaves[0].status, ScenarioStatus.CYCLE)

    def test_scenario_limit_reports_truncation(self) -> None:
        initial = ScenarioState.from_patterns((p("READY", "MIRA", "TRUE"),))
        action = ScenarioAction(
            "choose",
            (p("READY", "?PERSON", "TRUE"),),
            tuple(
                ScenarioOutcome(f"option_{index}", "declared alternative", (p("CHOSE", "?PERSON", f"OPTION_{index}"),))
                for index in range(5)
            ),
        )
        run = ScenarioReasoner().simulate(initial, (action,), max_scenarios=3)
        self.assertTrue(run.truncated)
        self.assertEqual(run.stop_reason, "max_scenarios")
        self.assertEqual(len(run.nodes), 3)

    def test_unmodeled_probability_is_not_fabricated(self) -> None:
        action = ScenarioAction(
            "cross",
            (p("AT", "?PERSON", "BANK"),),
            (
                ScenarioOutcome("safe", "qualitative model only", (p("AT", "?PERSON", "OTHER_BANK"),)),
                ScenarioOutcome("blocked", "qualitative model only", (p("BLOCKED", "?PERSON", "RIVER"),)),
            ),
        )
        self.assertFalse(hasattr(action.outcomes[0], "probability"))
        self.assertEqual(action.outcomes[0].basis, "qualitative model only")

    def test_invalid_counterfactual_removal_is_rejected(self) -> None:
        initial = ScenarioState.from_patterns((p("AT", "MIRA", "GATE"),))
        change = ScenarioChange(ScenarioChangeKind.REMOVE, p("HAS_KEY", "MIRA", "KEY"), "test absent fact")
        with self.assertRaisesRegex(ValueError, "absent"):
            ScenarioReasoner().simulate_counterfactual(initial, (change,), ())


if __name__ == "__main__":
    unittest.main()
