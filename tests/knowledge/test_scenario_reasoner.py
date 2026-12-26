"""Behavioral tests for bounded forward and counterfactual scenarios."""

from __future__ import annotations

import unittest

from eru.contracts.cbit import CBitInput
from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.planning import ActionSchema, PlanningPattern
from eru.knowledge.core.scenario_reasoner import (
    ScenarioAction,
    ScenarioChange,
    ScenarioChangeKind,
    ScenarioOutcome,
    ScenarioReasoner,
    ScenarioState,
    ScenarioStatus,
)


def p(predicate: str, subject: str, obj: str) -> PlanningPattern:
    return PlanningPattern(predicate, (("SUBJECT", subject), ("OBJECT", obj)))


class ScenarioReasonerTests(unittest.TestCase):
    def report(self, name, given, task, expected, actual, diagnosis):
        print("\n" + "=" * 72)
        print(f"SCENARIO: {name}")
        print("GIVEN:")
        for item in given:
            print(f"  - {item}")
        print(f"TASK: {task}")
        print(f"EXPECTED: {expected}")
        print(f"ACTUAL: {actual}")
        print(f"DIAGNOSIS: {diagnosis}")
        print("=" * 72, flush=True)

    def test_forward_simulation_branches_into_success_and_failure(self) -> None:
        initial = ScenarioState.from_patterns((p("HAS_TOOL", "MIRA", "HAMMER"),))
        action = ScenarioAction(
            "build_bridge",
            (p("HAS_TOOL", "?PERSON", "HAMMER"),),
            (
                ScenarioOutcome(
                    "bridge_holds", "declared stable construction model",
                    (p("BRIDGE_READY", "?PERSON", "RIVER"),),
                    (p("HAS_TOOL", "?PERSON", "HAMMER"),),
                ),
                ScenarioOutcome(
                    "bridge_collapses", "declared unstable construction model",
                    (p("BRIDGE_FAILED", "?PERSON", "RIVER"),),
                    (p("HAS_TOOL", "?PERSON", "HAMMER"),),
                ),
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
        self.report(
            "SR01 — Forward branching",
            ("Mira has a hammer.", "Building a bridge has two declared outcomes: it holds or collapses."),
            "Explore the possible results of building the bridge.",
            "Two branches; only the bridge-holds branch reaches the goal.",
            f"{len(run.nodes) - 1} branches; {len(run.successful_nodes)} goal-reaching branch; "
            + ", ".join(sorted(node.outcome or "root" for node in run.leaves)),
            "The engine explores declared alternatives without assigning probabilities.",
        )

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
        self.report(
            "SR02 — Counterfactual missing tool",
            ("Actual starting state: Mira has a hammer.", "Counterfactual: remove the hammer."),
            "What if Mira had not brought the hammer?",
            "The original state stays unchanged; the counterfactual route cannot build.",
            f"Original has hammer={initial.contains(p('HAS_TOOL', 'MIRA', 'HAMMER'))}; "
            f"counterfactual has hammer={run.starting_state.contains(p('HAS_TOOL', 'MIRA', 'HAMMER'))}; "
            f"leaf={run.leaves[0].status.value}",
            "The altered starting state is isolated from the original state.",
        )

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
        self.assertTrue(all(node.status is ScenarioStatus.SCENARIO_LIMIT for node in run.leaves))
        self.report(
            "SR06 — Branch budget",
            ("One action declares five distinct outcomes.", "The scenario budget is three nodes including the root."),
            "Explore every declared outcome within the budget.",
            "Exploration stops at three nodes and clearly marks unexplored branches as truncated.",
            f"nodes={len(run.nodes)}; truncated={run.truncated}; stop={run.stop_reason}; "
            + f"leaf statuses={[node.status.value for node in run.leaves]}",
            "The engine must not imply it explored branches that the budget prevented it from reaching.",
        )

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


    def test_developer_interface_simulates_only_supported_facts_in_exact_context(self) -> None:
        dev = DeveloperInterface()
        dev.assert_cbit(
            CBitInput("MIRA", "HAS_TOOL", "HAMMER", context="quest"),
            source="inventory:quest",
        )
        dev.assert_cbit(
            CBitInput("MIRA", "HAS_TOOL", "SAW", context="other-quest"),
            source="inventory:other",
        )
        dev.observe(
            CBitInput("MIRA", "HAS_KEY", "KEY", context="quest")
        )
        action = ActionSchema(
            "build_bridge",
            (p("HAS_TOOL", "?PERSON", "HAMMER"),),
            (p("BRIDGE_READY", "?PERSON", "RIVER"),),
        )
        dev.register_action(action)

        run = dev.simulate_scenarios(
            context="quest",
            goal=p("BRIDGE_READY", "MIRA", "RIVER"),
            max_depth=1,
        )

        self.assertTrue(run.initial_state.contains(p("HAS_TOOL", "MIRA", "HAMMER")))
        self.assertFalse(run.initial_state.contains(p("HAS_TOOL", "MIRA", "SAW")))
        self.assertFalse(run.initial_state.contains(p("HAS_KEY", "MIRA", "KEY")))
        self.assertEqual(len(run.successful_nodes), 1)
        self.assertEqual(run.successful_nodes[0].action, "build_bridge")
        self.assertFalse(
            any(
                item.predicate == "BRIDGE_READY"
                for item in dev.workspace.reasoner.triples()
            )
        )

    def test_developer_interface_counterfactual_keeps_real_knowledge_unchanged(self) -> None:
        dev = DeveloperInterface()
        dev.assert_cbit(
            CBitInput("MIRA", "HAS_TOOL", "HAMMER", context="quest"),
            source="inventory:quest",
        )
        dev.register_action(
            ActionSchema(
                "build_bridge",
                (p("HAS_TOOL", "?PERSON", "HAMMER"),),
                (p("BRIDGE_READY", "?PERSON", "RIVER"),),
            )
        )
        change = ScenarioChange(
            ScenarioChangeKind.REMOVE,
            p("HAS_TOOL", "MIRA", "HAMMER"),
            "Assume Mira did not bring the hammer.",
        )

        run = dev.simulate_counterfactual_scenarios(
            (change,),
            context="quest",
            goal=p("BRIDGE_READY", "MIRA", "RIVER"),
        )

        self.assertTrue(run.initial_state.contains(p("HAS_TOOL", "MIRA", "HAMMER")))
        self.assertFalse(run.starting_state.contains(p("HAS_TOOL", "MIRA", "HAMMER")))
        self.assertEqual(run.leaves[0].status, ScenarioStatus.DEAD_END)
        record = dev.workspace.reasoner.query(
            predicate="HAS_TOOL",
            supported_only=True,
        )
        self.assertEqual(len(record), 1)

    def test_developer_interface_accepts_explicit_multiple_outcomes(self) -> None:
        dev = DeveloperInterface()
        dev.assert_cbit(
            CBitInput("MIRA", "AT", "BANK"),
            source="map:current-position",
        )
        model = ScenarioAction(
            "cross_river",
            (p("AT", "?PERSON", "BANK"),),
            (
                ScenarioOutcome(
                    "reaches_other_bank",
                    "explicit qualitative environment model",
                    (p("AT", "?PERSON", "OTHER_BANK"),),
                ),
                ScenarioOutcome(
                    "blocked",
                    "explicit qualitative environment model",
                    (p("BLOCKED", "?PERSON", "RIVER"),),
                ),
            ),
        )

        run = dev.simulate_scenarios(
            action_models=(model,),
            max_depth=1,
        )

        self.assertEqual(
            {node.outcome for node in run.leaves},
            {"reaches_other_bank", "blocked"},
        )
        self.assertEqual(len(run.leaves), 2)
        self.assertTrue(all(node.outcome_basis for node in run.leaves))
        self.assertFalse(hasattr(model.outcomes[0], "probability"))

    def test_registered_scenario_action_branches_and_survives_snapshot(self) -> None:
        dev = DeveloperInterface()
        dev.assert_cbit(
            CBitInput("MIRA", "AT", "BANK"),
            source="map:current-position",
        )
        dev.register_action(
            ActionSchema(
                "cross_river",
                (p("AT", "?PERSON", "BANK"),),
                (p("AT", "?PERSON", "OTHER_BANK"),),
            )
        )
        explicit_model = ScenarioAction(
            "cross_river",
            (p("AT", "?PERSON", "BANK"),),
            (
                ScenarioOutcome(
                    "reaches_other_bank",
                    "explicitly authored environment alternative",
                    (p("AT", "?PERSON", "OTHER_BANK"),),
                ),
                ScenarioOutcome(
                    "blocked",
                    "explicitly authored environment alternative",
                    (p("BLOCKED", "?PERSON", "RIVER"),),
                ),
            ),
        )
        dev.register_scenario_action(explicit_model)

        restored = DeveloperInterface.restore(dev.snapshot())
        run = restored.simulate_scenarios(max_depth=1)

        self.assertEqual(
            {node.outcome for node in run.leaves},
            {"reaches_other_bank", "blocked"},
        )
        self.assertEqual(restored.scenario_actions(), (explicit_model,))
        self.assertFalse(
            any(
                item.predicate == "BLOCKED"
                for item in restored.workspace.reasoner.triples()
            )
        )
        self.report(
            "SR09 — Registered multi-outcome model",
            (
                "Mira is at the river bank.",
                "A deterministic planning action exists for crossing.",
                "A separately registered scenario model declares success and blocked outcomes.",
            ),
            "Restore Eru from a snapshot and explore the registered crossing model.",
            "Both explicit branches are explored; the blocked result remains hypothetical.",
            "branches="
            + ", ".join(sorted(node.outcome or "root" for node in run.leaves))
            + "; persisted="
            + str(restored.scenario_actions() == (explicit_model,))
            + "; real_BLOCKED_fact="
            + str(any(item.predicate == "BLOCKED" for item in restored.workspace.reasoner.triples())),
            "Explicit qualitative models override the one-outcome planning adapter without changing real knowledge.",
        )

    def test_scenario_action_snapshot_rejects_unbound_outcome_variables(self) -> None:
        malformed = {
            "name": "bad",
            "preconditions": [
                {"predicate": "AT", "arguments": [["SUBJECT", "?PERSON"], ["OBJECT", "BANK"]]}
            ],
            "outcomes": [
                {
                    "label": "bad",
                    "basis": "test",
                    "add_effects": [
                        {"predicate": "AT", "arguments": [["SUBJECT", "?PERSON"], ["OBJECT", "?PLACE"]]}
                    ],
                    "delete_effects": [],
                }
            ],
        }
        with self.assertRaisesRegex(ValueError, "not bound"):
            ScenarioAction.from_dict(malformed)

    def test_action_schema_adapter_does_not_invent_failure_outcomes(self) -> None:
        action = ActionSchema(
            "open_gate",
            (p("HAS_KEY", "?PERSON", "KEY"),),
            (p("GATE_OPEN", "?PERSON", "GATE"),),
            (p("HAS_KEY", "?PERSON", "KEY"),),
        )

        scenario_action = ScenarioAction.from_action_schema(action)

        self.assertEqual(len(scenario_action.outcomes), 1)
        self.assertEqual(scenario_action.outcomes[0].label, "declared_effects")
        self.assertEqual(
            scenario_action.outcomes[0].basis,
            "registered deterministic action schema: open_gate",
        )
        self.assertFalse(hasattr(scenario_action.outcomes[0], "probability"))

if __name__ == "__main__":
    unittest.main()
