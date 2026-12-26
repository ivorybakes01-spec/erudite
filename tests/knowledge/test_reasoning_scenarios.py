"""Readable, end-to-end reasoning scenarios.

These tests intentionally exercise several reasoning services rather than only
transitive graph inference. Every scenario states its background information,
the question/goal, the expected result, and the observed result. Paired
sufficient/insufficient cases help distinguish a reasoning error from a missing
premise or unusable evidence.

Run only this campaign with:
    python -m unittest tests.knowledge.test_reasoning_scenarios -v
"""

from __future__ import annotations

import unittest

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.arithmetic_reasoner import ArithmeticInput, ArithmeticReasoner
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
    SemanticCore,
)
from eru.knowledge.core.planning import PlanOption, PlanResult, PlannedStep, PlanningPattern
from eru.runtime.cbit_abduction import parse_abduction_rule
from eru.runtime.cbit_conversation import parse_cbit_tuple
from eru.runtime.cbit_planning import parse_action_schema, parse_goal


class ReasoningScenarioTests(unittest.TestCase):
    """Scenario tests with explicit knowledge setup and inspectable outcomes."""

    def report(
        self,
        name: str,
        background: tuple[str, ...],
        task: str,
        expected: str,
        actual: str,
        diagnosis: str,
    ) -> None:
        print("\n" + "=" * 76)
        print(f"SCENARIO: {name}")
        print("BACKGROUND LOADED:")
        for item in background:
            print(f"  - {item}")
        print(f"TASK: {task}")
        print(f"EXPECTED: {expected}")
        print(f"ACTUAL: {actual}")
        print(f"DIAGNOSIS: {diagnosis}")
        print("=" * 76, flush=True)

    def test_planning_uses_multiple_preconditions_and_a_two_step_action_chain(self) -> None:
        """Enough information: the planner should construct a valid two-step route."""
        api = DeveloperInterface()
        api.assert_cbit(
            parse_cbit_tuple("context=warehouse (MIRA HAS_KEY IRON_KEY)"),
            source="scenario:inventory",
        )
        api.assert_cbit(
            parse_cbit_tuple("context=warehouse (MIRA IS_AT GATE)"),
            source="scenario:location",
        )
        api.register_action(parse_action_schema(
            "unlock-gate (?PERSON HAS_KEY IRON_KEY) AND "
            "(?PERSON IS_AT GATE) => "
            "(?PERSON DOOR_OPEN GATE) DELETE (?PERSON HAS_KEY IRON_KEY)"
        ))
        api.register_action(parse_action_schema(
            "enter-room (?PERSON DOOR_OPEN GATE) => (?PERSON IN ROOM)"
        ))
        goal, context = parse_goal("context=warehouse (MIRA IN ROOM)")

        result = api.plan(goal, context=context)

        actual = (
            "No plan found." if not result.found
            else " -> ".join(step.action for step in result.steps)
        )
        self.report(
            "P01 — Unlock and enter",
            (
                "Mira has the iron key.",
                "Mira is at the gate.",
                "Unlocking requires both the key and being at the gate.",
                "Unlocking opens the gate and consumes the key.",
                "Entering requires the gate to be open.",
            ),
            "Find a plan that gets Mira into the room.",
            "unlock-gate -> enter-room",
            actual,
            "A missing or incorrect plan here is a reasoning/planning failure: "
            "both required starting facts and both action schemas were supplied.",
        )
        self.assertTrue(result.found, "All action preconditions were supplied.")
        self.assertEqual(
            [step.action for step in result.steps],
            ["unlock-gate", "enter-room"],
        )
        self.assertEqual(result.total_cost, 2.0)

    def test_planning_reports_no_plan_when_a_required_starting_fact_is_missing(self) -> None:
        """Insufficient information: do not confuse a missing key with bad search."""
        api = DeveloperInterface()
        api.assert_cbit(
            parse_cbit_tuple("context=warehouse (MIRA IS_AT GATE)"),
            source="scenario:location",
        )
        api.register_action(parse_action_schema(
            "unlock-gate (?PERSON HAS_KEY IRON_KEY) AND "
            "(?PERSON IS_AT GATE) => "
            "(?PERSON DOOR_OPEN GATE) DELETE (?PERSON HAS_KEY IRON_KEY)"
        ))
        api.register_action(parse_action_schema(
            "enter-room (?PERSON DOOR_OPEN GATE) => (?PERSON IN ROOM)"
        ))
        goal, context = parse_goal("context=warehouse (MIRA IN ROOM)")

        result = api.plan(goal, context=context)

        actual = (
            "A plan was found: " + " -> ".join(step.action for step in result.steps)
            if result.found
            else f"No plan; stop reason={result.stop_reason!r}."
        )
        self.report(
            "P02 — Missing key",
            (
                "Mira is at the gate.",
                "The unlock action requires Mira to have the iron key.",
                "No fact says whether Mira has the iron key.",
                "No other action can provide a key.",
            ),
            "Can Eru construct a plan that gets Mira into the room?",
            "No plan from the supplied state; the missing key is the blocking precondition.",
            actual,
            "This is an information gap, not automatically a reasoning failure. "
            "A plan that assumes the key exists would be an unsupported assumption.",
        )
        self.assertFalse(result.found)
        self.assertEqual(result.stop_reason, "no_plan")

    def test_planning_respects_consumed_resources_instead_of_reusing_them(self) -> None:
        """The first action consumes the key; a second unlock must not reuse it."""
        api = DeveloperInterface()
        api.assert_cbit(
            parse_cbit_tuple("(MIRA HAS_KEY IRON_KEY)"),
            source="scenario:inventory",
        )
        api.register_action(parse_action_schema(
            "unlock-first (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON DOOR_OPEN GATE) DELETE (?PERSON HAS_KEY IRON_KEY)"
        ))
        api.register_action(parse_action_schema(
            "unlock-second (?PERSON HAS_KEY IRON_KEY) AND "
            "(?PERSON DOOR_OPEN GATE) => (?PERSON SECOND_DOOR_OPEN VAULT)"
        ))
        goal, context = parse_goal("(MIRA SECOND_DOOR_OPEN VAULT)")

        result = api.plan(goal, context=context)

        actual = (
            "A plan was found: " + " -> ".join(step.action for step in result.steps)
            if result.found
            else f"No plan; stop reason={result.stop_reason!r}."
        )
        self.report(
            "P03 — Consumed resource",
            (
                "Mira has one iron key.",
                "Unlocking the first gate consumes that key.",
                "Unlocking the vault also requires the same iron key.",
                "There is no action that creates or returns a key.",
            ),
            "Can Mira open both gates in sequence?",
            "No; the key is consumed by the first unlock.",
            actual,
            "A plan that reuses the consumed key is a reasoning failure. "
            "The resource deletion is explicitly represented in the action schema.",
        )
        self.assertFalse(result.found)
        self.assertEqual(result.stop_reason, "no_plan")

    def test_decision_reasoning_can_prefer_a_safer_longer_plan(self) -> None:
        """Give the evaluator two valid plans directly; isolate decision scoring from search."""
        fast = PlanOption(
            (
                PlannedStep(
                    "fast-route",
                    (),
                    ("(MIRA AT DESTINATION)",),
                    cost=1.0,
                ),
            ),
            total_cost=1.0,
        )
        safe = PlanOption(
            (
                PlannedStep(
                    "prepare-route",
                    (),
                    ("(MIRA ROUTE_READY TRUE)",),
                    cost=1.0,
                ),
                PlannedStep(
                    "finish-safe-route",
                    (),
                    ("(MIRA AT DESTINATION)",),
                    cost=1.0,
                ),
            ),
            total_cost=2.0,
        )
        # The public interface accepts a PlanResult: one primary plan plus
        # explicitly supplied alternatives. This bypasses search while keeping
        # the evaluator's real input contract intact.
        supplied_result = PlanResult(
            goal="(MIRA AT DESTINATION)",
            context=None,
            found=True,
            steps=fast.steps,
            explored_states=0,
            total_cost=fast.total_cost,
            alternatives=(safe,),
        )
        decision = DeveloperInterface().evaluate_decisions(
            supplied_result,
            action_risks={
                "fast-route": 0.9,
                "prepare-route": 0.0,
                "finish-safe-route": 0.0,
            },
            cost_weight=1,
            risk_weight=2,
        )

        actual = (
            "No plan selected."
            if decision.selected is None
            else " -> ".join(step.action for step in decision.selected.plan.steps)
        )
        score_report = "; ".join(
            f"{' -> '.join(step.action for step in item.plan.steps)} "
            f"(cost={item.plan.total_cost}, risk={item.risk_score}, "
            f"weighted score={item.weighted_score})"
            for item in decision.options
        )
        self.report(
            "P04 — Cost versus risk",
            (
                "The evaluator is directly given TWO already-valid plans; planner search is not involved.",
                "Fast route: one action, total cost 1, explicitly assessed risk 0.9.",
                "Safe route: two actions, total cost 2, explicitly assessed risk 0.0.",
                "Decision weights: cost 1, risk 2.",
                "Expected scores: fast=1+(2*0.9)=2.8; safe=2+(2*0)=2.0.",
            ),
            "Select the plan with the lower weighted score.",
            "prepare-route -> finish-safe-route",
            f"Selected: {actual}. All scores: {score_report}.",
            "Both alternatives are explicitly supplied, so a wrong selection or "
            "incorrect score is a decision-evaluation failure, not missing information "
            "or planner pruning.",
        )
        self.assertEqual(len(decision.options), 2, "Both alternatives must reach the evaluator.")
        self.assertAlmostEqual(
            next(item.weighted_score for item in decision.options if item.plan == fast),
            2.8,
        )
        self.assertAlmostEqual(
            next(item.weighted_score for item in decision.options if item.plan == safe),
            2.0,
        )
        self.assertIsNotNone(decision.selected)
        self.assertEqual(
            [step.action for step in decision.selected.plan.steps],
            ["prepare-route", "finish-safe-route"],
        )

    def _measured_input(self, core: SemanticCore, name: str, value: int) -> ArithmeticInput:
        owner = core.create_concept(label=f"Owner {name}")
        item = core.create_concept(label=f"Measured quantity {name}")
        proposition = core.create_proposition(
            "HAS_QUANTITY",
            (
                Argument("SUBJECT", owner.id),
                Argument("OBJECT", item.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context=f"measurement:{name}",
        )
        evidence = core.create_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            f"scenario measurement {name}",
            1.0,
            content=f"The measured quantity {name} is {value} items.",
        )
        core.record_quantity_measurement(
            proposition.id,
            evidence.id,
            value,
            "ITEMS",
        )
        return ArithmeticInput(name, proposition.id, evidence.id)

    def test_arithmetic_combines_two_evidence_backed_measurements(self) -> None:
        """Enough information: calculate and preserve a verifiable evidence trace."""
        core = SemanticCore()
        first = self._measured_input(core, "first", 30)
        second = self._measured_input(core, "second", 45)

        result = ArithmeticReasoner(core).evaluate(
            "first + second",
            {"first": first, "second": second},
        )

        actual = f"{result.value}; trace verifies={result.verify(core)}."
        self.report(
            "P05 — Evidence-backed quantity calculation",
            (
                "Box A has a supported measured quantity of 30 items.",
                "Box B has a supported measured quantity of 45 items.",
                "Both measurements have matching supporting evidence.",
            ),
            "How many items are there in total?",
            "75 items, with a trace that verifies against the source measurements.",
            actual,
            "A wrong total is a calculation failure. A missing or mismatched "
            "measurement would instead be an input/evidence gap.",
        )
        self.assertEqual(str(result.value), "75")
        self.assertTrue(result.verify(core))

    def test_arithmetic_rejects_a_challenged_measurement_as_unresolved_input(self) -> None:
        """A numerical value exists, but conflicting evidence makes it unusable."""
        core = SemanticCore()
        measured = self._measured_input(core, "box", 30)
        core.create_evidence(
            measured.proposition_id,
            EvidenceStance.CHALLENGES,
            "scenario conflicting inspection",
            1.0,
            content="A second inspection disputes the recorded quantity.",
        )

        with self.assertRaisesRegex(ValueError, "unconflicted and supported"):
            ArithmeticReasoner(core).evaluate("box + 5", {"box": measured})

        self.report(
            "P06 — Challenged measurement",
            (
                "A measurement records 30 items.",
                "Supporting evidence exists for that measurement.",
                "A second evidence record explicitly challenges the same measurement.",
            ),
            "Calculate the total after adding 5 items.",
            "Do not calculate from the disputed input; report that the quantity is unresolved.",
            "ArithmeticReasoner rejected the input because its proposition is no longer "
            "unconflicted and supported.",
            "This is an evidence-quality limitation, not an arithmetic failure. "
            "The number 30 is present, but the evidence state does not authorize using it.",
        )

    def test_abduction_names_a_missing_condition_without_asserting_it(self) -> None:
        """Explain an observed effect by proposing, not inventing, a missing premise."""
        api = DeveloperInterface()
        effect, _ = api.assert_cbit(
            parse_cbit_tuple("context=storm-7 (RAIN CAUSES FLOOD)"),
            source="scenario:observed-effect",
        )
        rule = parse_abduction_rule(
            api,
            "rain-flood (?RAIN HAS_PROPERTY HEAVY) => (?RAIN CAUSES FLOOD)",
        )
        api.register_rule(rule)
        before = len(api.workspace.reasoner.core.propositions())

        candidates = api.abduce(effect.id)
        actual = (
            "No candidate explanation was produced."
            if not candidates
            else "; ".join(
                f"candidate conditions={candidate.conditions}; "
                f"missing={candidate.missing_conditions}; "
                f"status={candidate.hypothesis.status.value}"
                for candidate in candidates
            )
        )
        after = len(api.workspace.reasoner.core.propositions())
        self.report(
            "P07 — Abductive explanation",
            (
                "A flood is directly supported as an observed effect of rain in storm-7.",
                "An explicitly registered rule says heavy rain can explain a rain-caused flood.",
                "No fact says whether the rain was heavy.",
            ),
            "What possible missing condition could explain the observed effect?",
            "Propose HEAVY RAIN as a candidate condition, leave it unconfirmed, and do not add it as a fact.",
            actual,
            "No candidate despite a matching rule/effect is a reasoning failure. "
            "Treating the candidate as established truth is also a failure. "
            "The missing condition itself is not evidence that it occurred.",
        )
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].missing_conditions, ("(RAIN HAS_PROPERTY HEAVY)",))
        self.assertEqual(len(api.workspace.reasoner.core.propositions()), before)
        self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
