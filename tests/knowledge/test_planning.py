from __future__ import annotations

import unittest

from eru.dev import MotivationKind
from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.planning import ActionSchema, PlanningPattern
from eru.runtime.cbit_planning import parse_action_schema, parse_goal, parse_goals
from eru.runtime.cbit_conversation import parse_cbit_tuple


class PlanningTests(unittest.TestCase):
    def test_explicit_goal_agenda_prioritizes_goals_and_persists(self) -> None:
        interface = DeveloperInterface()
        lower = interface.create_goal(
            "goal-lower",
            PlanningPattern("AT", (("SUBJECT", "MIRA"), ("OBJECT", "GATE"))),
            context="quest",
            priority=10,
            description="Reach the gate.",
            source="player",
        )
        higher = interface.create_goal(
            "goal-higher",
            PlanningPattern("HAS", (("SUBJECT", "MIRA"), ("OBJECT", "LANTERN"))),
            context="quest",
            priority=80,
            description="Acquire the lantern.",
            source="player",
        )

        self.assertEqual(interface.goals(prioritized=True), (higher, lower))
        restored = DeveloperInterface.restore(interface.snapshot())
        self.assertEqual(restored.goals(prioritized=True), (higher, lower))

    def test_goal_agenda_rejects_ambiguous_or_unbounded_priorities(self) -> None:
        interface = DeveloperInterface()
        pattern = PlanningPattern("AT", (("SUBJECT", "MIRA"), ("OBJECT", "GATE")))
        for priority in (-1, 1001, True, 1.5):
            with self.subTest(priority=priority), self.assertRaises(ValueError):
                interface.create_goal(
                    "goal",
                    pattern,
                    context="quest",
                    priority=priority,
                    description="Reach the gate.",
                )
        with self.assertRaisesRegex(ValueError, "fully grounded"):
            interface.create_goal(
                "variable-goal",
                PlanningPattern("AT", (("SUBJECT", "?PERSON"), ("OBJECT", "GATE"))),
                context="quest",
                priority=10,
                description="Reach the gate.",
            )

    def test_goal_agenda_plans_in_priority_order_without_collapsing_context(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("context=quest-a (MIRA HAS_KEY IRON_KEY)"),
            source="quest-a",
        )
        interface.register_action(parse_action_schema(
            "unlock (?PERSON HAS_KEY IRON_KEY) => (?PERSON AT GATE)"
        ))
        interface.create_goal(
            "goal-b",
            PlanningPattern("AT", (("SUBJECT", "MIRA"), ("OBJECT", "GATE"))),
            context="quest-b",
            priority=5,
            description="Reach gate in another story.",
        )
        interface.create_goal(
            "goal-a",
            PlanningPattern("AT", (("SUBJECT", "MIRA"), ("OBJECT", "GATE"))),
            context="quest-a",
            priority=10,
            description="Reach gate.",
        )

        reports = interface.plan_goal_agenda()

        self.assertEqual([item.goal.id for item in reports], ["goal-a", "goal-b"])
        self.assertTrue(reports[0].result.found)
        self.assertFalse(reports[1].result.found)

    def test_risk_and_cost_evaluation_can_choose_safer_alternative(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(parse_cbit_tuple("(MIRA HAS_KEY IRON_KEY)"), source="user")
        interface.register_action(parse_action_schema(
            "fast COST=1 (?PERSON HAS_KEY IRON_KEY) => (?PERSON AT GATE)"
        ))
        interface.register_action(parse_action_schema(
            "prepare COST=1 (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON READY TRUE) DELETE (?PERSON HAS_KEY IRON_KEY)"
        ))
        interface.register_action(parse_action_schema(
            "safe-finish COST=1 (?PERSON READY TRUE) => (?PERSON AT GATE)"
        ))
        goal, context = parse_goal("(MIRA AT GATE)")
        plans = interface.plan(goal, context=context, max_plans=2)

        decision = interface.evaluate_decisions(
            plans,
            action_risks={"fast": 0.9, "prepare": 0.0, "safe-finish": 0.0},
            cost_weight=1,
            risk_weight=2,
        )

        self.assertEqual(
            [step.action for step in decision.selected.plan.steps],
            ["prepare", "safe-finish"],
        )
        self.assertEqual(decision.selected.risk_score, 0)
        risk_report = interface.evaluate_plan_risk(
            plans,
            action_risks={"fast": 0.9, "prepare": 0.0, "safe-finish": 0.0},
        )
        self.assertEqual(risk_report[0].additive_risk_score, 0.9)
        self.assertIn("not a calibrated probability", risk_report[0].note)

    def test_explicit_motivations_can_rank_plans_with_traceable_reasons(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("context=quest (MIRA HAS_KEY IRON_KEY)"),
            source="fixture:key",
        )
        interface.register_action(parse_action_schema(
            "fast COST=1 (?PERSON HAS_KEY IRON_KEY) => (?PERSON AT GATE)"
        ))
        interface.register_action(parse_action_schema(
            "prepare COST=1 (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON READY TRUE) DELETE (?PERSON HAS_KEY IRON_KEY)"
        ))
        interface.register_action(parse_action_schema(
            "safe-finish COST=1 (?PERSON READY TRUE) => (?PERSON AT GATE)"
        ))
        result = interface.plan(
            PlanningPattern("AT", (("SUBJECT", "MIRA"), ("OBJECT", "GATE"))),
            context="quest",
            max_plans=2,
        )
        subject = interface.workspace.reasoner.entity("ERU").id
        preference = interface.form_preference(
            subject,
            "fast",
            "AVOID",
            0.9,
            source="declared choice",
            context="quest",
        )
        motivation = interface.record_motivation_state(
            subject,
            MotivationKind.DESIRE,
            "prepare",
            ("review the route first",),
            source="explicit goal reflection",
            context="quest",
        )

        evaluation = interface.evaluate_motivated_decisions(
            result,
            subject,
            context="quest",
            action_risks={"fast": 0.0, "prepare": 0.0, "safe-finish": 0.0},
        )

        self.assertIsNotNone(evaluation.selected)
        self.assertEqual(
            [step.action for step in evaluation.selected.plan.steps],
            ["prepare", "safe-finish"],
        )
        selected = evaluation.selected
        fast_option = next(
            item
            for item in evaluation.options
            if item.plan.steps[0].action == "fast"
        )
        self.assertEqual(fast_option.preference_matches[0].record, preference)
        self.assertEqual(selected.motivation_matches[0].record, motivation)
        self.assertIn("does not execute", evaluation.policy_note)

    def test_conflicting_explicit_preferences_prevent_automatic_selection(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("context=quest (MIRA HAS_KEY IRON_KEY)"),
            source="fixture:key",
        )
        interface.register_action(parse_action_schema(
            "fast COST=1 (?PERSON HAS_KEY IRON_KEY) => (?PERSON AT GATE)"
        ))
        result = interface.plan(
            PlanningPattern("AT", (("SUBJECT", "MIRA"), ("OBJECT", "GATE"))),
            context="quest",
        )
        subject = interface.workspace.reasoner.entity("ERU").id
        interface.form_preference(
            subject, "fast", "PREFER", 0.8, source="choice-a", context="quest"
        )
        interface.form_preference(
            subject, "fast", "AVOID", 0.7, source="choice-b", context="quest"
        )

        evaluation = interface.evaluate_motivated_decisions(
            result,
            subject,
            context="quest",
            action_risks={"fast": 0.0},
        )

        self.assertIsNone(evaluation.selected)
        self.assertTrue(evaluation.conflicts)

    def test_risk_evaluation_requires_explicit_complete_action_assessments(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(parse_cbit_tuple("(MIRA HAS_KEY IRON_KEY)"), source="user")
        interface.register_action(parse_action_schema(
            "unlock (?PERSON HAS_KEY IRON_KEY) => (?PERSON AT GATE)"
        ))
        goal, context = parse_goal("(MIRA AT GATE)")
        plan = interface.plan(goal, context=context)

        with self.assertRaisesRegex(ValueError, "risk estimate missing"):
            interface.evaluate_plan_risk(plan, action_risks={})
        with self.assertRaisesRegex(ValueError, "between 0 and 1"):
            interface.evaluate_plan_risk(plan, action_risks={"unlock": 2})

    def test_replanning_uses_updated_supported_state_and_reports_change(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(parse_cbit_tuple("(MIRA HAS_KEY IRON_KEY)"), source="user")
        interface.register_action(parse_action_schema(
            "unlock (?PERSON HAS_KEY IRON_KEY) => (?PERSON AT GATE)"
        ))
        goal, context = parse_goal("(MIRA AT GATE)")
        initial = interface.plan(goal, context=context)
        self.assertEqual(len(initial.steps), 1)

        interface.assert_cbit(parse_cbit_tuple("(MIRA AT GATE)"), source="new observation")
        replanned = interface.replan(initial, goal, context=context)

        self.assertTrue(replanned.current.found)
        self.assertEqual(replanned.current.steps, ())
        self.assertTrue(replanned.changed)
        self.assertIn("changed", replanned.reason)

    def test_legacy_developer_snapshot_restores_without_goal_agenda(self) -> None:
        interface = DeveloperInterface()
        goal = interface.create_goal(
            "goal",
            PlanningPattern("AT", (("SUBJECT", "MIRA"), ("OBJECT", "GATE"))),
            context=None,
            priority=1,
            description="Reach gate.",
        )
        self.assertIsNotNone(goal)
        snapshot = interface.snapshot()
        snapshot["version"] = 1
        snapshot.pop("goals")

        restored = DeveloperInterface.restore(snapshot)

        self.assertEqual(restored.goals(), ())

    def test_planner_proposes_multistep_plan_without_asserting_effects(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("context=quest-1 (MIRA HAS_KEY IRON_KEY)"),
            source="user",
        )
        interface.register_action(parse_action_schema(
            "unlock (?PERSON HAS_KEY IRON_KEY) => (?PERSON DOOR_OPEN GATE)"
        ))
        interface.register_action(parse_action_schema(
            "enter (?PERSON DOOR_OPEN GATE) => (?PERSON IN ROOM)"
        ))
        goal, context = parse_goal("context=quest-1 (MIRA IN ROOM)")
        before = len(interface.workspace.reasoner.core.propositions())

        result = interface.plan(goal, context=context)

        self.assertTrue(result.found)
        self.assertEqual([step.action for step in result.steps], ["unlock", "enter"])
        self.assertEqual(
            result.steps[0].effects,
            ("(MIRA DOOR_OPEN GATE)",),
        )
        self.assertEqual(result.total_cost, 2.0)
        self.assertEqual(result.context, "quest-1")
        self.assertEqual(len(interface.workspace.reasoner.core.propositions()), before)
        self.assertEqual(
            interface.workspace.reasoner.core.propositions()[-1].predicate,
            "HAS_KEY",
        )

    def test_planner_prefers_least_cost_plan_to_shorter_plan(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("(MIRA HAS_KEY IRON_KEY)"),
            source="user",
        )
        interface.register_action(parse_action_schema(
            "direct COST=5 (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON AT DESTINATION)"
        ))
        interface.register_action(parse_action_schema(
            "prepare COST=0.25 (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON IS_READY TRUE)"
        ))
        interface.register_action(parse_action_schema(
            "finish COST=0.25 (?PERSON IS_READY TRUE) => "
            "(?PERSON AT DESTINATION)"
        ))
        goal, context = parse_goal("(MIRA AT DESTINATION)")

        result = interface.plan(goal, context=context)

        self.assertTrue(result.found)
        self.assertEqual([step.action for step in result.steps], ["prepare", "finish"])
        self.assertEqual(result.total_cost, 0.5)
        self.assertEqual([step.cost for step in result.steps], [0.25, 0.25])

    def test_planner_returns_ranked_alternatives_even_for_same_final_state(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("(MIRA HAS_KEY IRON_KEY)"),
            source="user",
        )
        interface.register_action(parse_action_schema(
            "direct COST=3 (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON AT DESTINATION)"
        ))
        interface.register_action(parse_action_schema(
            "prepare COST=0.5 (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON IS_READY TRUE)"
        ))
        interface.register_action(parse_action_schema(
            "finish COST=0.5 (?PERSON IS_READY TRUE) => "
            "(?PERSON AT DESTINATION) DELETE (?PERSON IS_READY TRUE)"
        ))
        goal, context = parse_goal("(MIRA AT DESTINATION)")

        result = interface.plan(goal, context=context, max_plans=2)

        self.assertTrue(result.found)
        self.assertEqual([step.action for step in result.steps], ["prepare", "finish"])
        self.assertEqual(result.total_cost, 1)
        self.assertEqual(len(result.alternatives), 1)
        self.assertEqual(
            [step.action for step in result.alternatives[0].steps],
            ["direct"],
        )
        self.assertEqual(result.alternatives[0].total_cost, 3)

    def test_planner_validates_requested_alternative_count(self) -> None:
        interface = DeveloperInterface()
        goal, context = parse_goal("(MIRA AT DESTINATION)")

        for max_plans in (0, -1, True, 1.5):
            with self.subTest(max_plans=max_plans), self.assertRaises(ValueError):
                interface.plan(goal, context=context, max_plans=max_plans)

    def test_planner_preserves_costlier_shallower_path_under_depth_limit(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("(MIRA HAS_KEY IRON_KEY)"),
            source="user",
        )
        interface.register_action(parse_action_schema(
            "expensive-ready COST=5 (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON IS_READY TRUE)"
        ))
        interface.register_action(parse_action_schema(
            "prepare COST=0.1 (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON PREPARED TRUE)"
        ))
        interface.register_action(parse_action_schema(
            "finish-prep COST=0.1 (?PERSON PREPARED TRUE) => "
            "(?PERSON IS_READY TRUE)"
        ))
        interface.register_action(parse_action_schema(
            "reach-goal COST=1 (?PERSON IS_READY TRUE) => "
            "(?PERSON AT DESTINATION)"
        ))
        goal, context = parse_goal("(MIRA AT DESTINATION)")

        result = interface.plan(goal, context=context, max_depth=2)

        self.assertTrue(result.found)
        self.assertEqual(
            [step.action for step in result.steps],
            ["expensive-ready", "reach-goal"],
        )
        self.assertEqual(result.total_cost, 6.0)

    def test_planner_respects_total_cost_budget(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("(MIRA HAS_KEY IRON_KEY)"),
            source="user",
        )
        interface.register_action(parse_action_schema(
            "direct COST=5 (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON AT DESTINATION)"
        ))
        interface.register_action(parse_action_schema(
            "prepare COST=0.25 (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON IS_READY TRUE)"
        ))
        interface.register_action(parse_action_schema(
            "finish COST=0.25 (?PERSON IS_READY TRUE) => "
            "(?PERSON AT DESTINATION)"
        ))
        goal, context = parse_goal("(MIRA AT DESTINATION)")

        affordable = interface.plan(goal, context=context, max_cost=0.5)
        over_budget = interface.plan(goal, context=context, max_cost=0.49)

        self.assertTrue(affordable.found)
        self.assertEqual(affordable.total_cost, 0.5)
        self.assertFalse(over_budget.found)
        self.assertEqual(over_budget.stop_reason, "max_cost")

    def test_planner_satisfies_all_conjunctive_goals(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("context=quest-1 (MIRA HAS_KEY IRON_KEY)"),
            source="user",
        )
        interface.register_action(parse_action_schema(
            "open-gate (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON DOOR_OPEN GATE)"
        ))
        interface.register_action(parse_action_schema(
            "prepare-lantern (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON HAS LANTERN)"
        ))
        goals, context = parse_goals(
            "context=quest-1 (MIRA DOOR_OPEN GATE) AND (MIRA HAS LANTERN)"
        )

        result = interface.plan_all(goals, context=context)

        self.assertTrue(result.found)
        self.assertEqual(result.goal, "(MIRA DOOR_OPEN GATE) AND (MIRA HAS LANTERN)")
        self.assertEqual(
            [step.action for step in result.steps],
            ["open-gate", "prepare-lantern"],
        )
        self.assertEqual(result.total_cost, 2)

    def test_planner_rejects_partially_satisfied_conjunctive_goals(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("(MIRA HAS_KEY IRON_KEY)"),
            source="user",
        )
        interface.register_action(parse_action_schema(
            "open-gate (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON DOOR_OPEN GATE)"
        ))
        goals, context = parse_goals(
            "(MIRA DOOR_OPEN GATE) AND (MIRA HAS LANTERN)"
        )

        result = interface.plan_all(goals, context=context)

        self.assertFalse(result.found)
        self.assertEqual(result.stop_reason, "no_plan")

    def test_planner_requires_goals_to_hold_simultaneously(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("(MIRA HAS_KEY IRON_KEY)"),
            source="user",
        )
        interface.register_action(parse_action_schema(
            "open-gate (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON DOOR_OPEN GATE) DELETE (?PERSON HAS_KEY IRON_KEY)"
        ))
        goals, context = parse_goals(
            "(MIRA HAS_KEY IRON_KEY) AND (MIRA DOOR_OPEN GATE)"
        )

        result = interface.plan_all(goals, context=context)

        self.assertFalse(result.found)
        self.assertEqual(result.stop_reason, "no_plan")

    def test_parse_goals_rejects_empty_and_mixed_contexts(self) -> None:
        for malformed in (
            "(MIRA IN ROOM) AND",
            "context=quest-a (MIRA IN ROOM) AND context=quest-b (MIRA AT GATE)",
        ):
            with self.subTest(malformed=malformed), self.assertRaises(ValueError):
                parse_goals(malformed)

    def test_planner_accepts_zero_cost_budget_and_rejects_invalid_budget(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(parse_cbit_tuple("(MIRA IN ROOM)"), source="user")
        goal, context = parse_goal("(MIRA IN ROOM)")

        result = interface.plan(goal, context=context, max_cost=0)

        self.assertTrue(result.found)
        self.assertEqual(result.total_cost, 0)
        for invalid_budget in (-1, float("inf"), float("nan"), True):
            with self.subTest(max_cost=invalid_budget), self.assertRaises(ValueError):
                interface.plan(goal, context=context, max_cost=invalid_budget)

    def test_planner_does_not_mix_contexts_or_use_observations(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("context=story-a (MIRA HAS_KEY IRON_KEY)"),
            source="a",
        )
        interface.observe(
            parse_cbit_tuple("context=story-a (MIRA DOOR_OPEN GATE)")
        )
        interface.register_action(parse_action_schema(
            "enter (?PERSON DOOR_OPEN GATE) => (?PERSON IN ROOM)"
        ))
        goal, context = parse_goal("context=story-a (MIRA IN ROOM)")

        result = interface.plan(goal, context=context)

        self.assertFalse(result.found)
        self.assertEqual(result.stop_reason, "no_plan")

    def test_delete_effect_removes_fact_from_hypothetical_state_only(self) -> None:
        interface = DeveloperInterface()
        held_key, _ = interface.assert_cbit(
            parse_cbit_tuple("context=quest-1 (MIRA HAS_KEY IRON_KEY)"),
            source="user",
        )
        interface.assert_cbit(
            parse_cbit_tuple("context=quest-1 (MIRA IS_AT GATE)"),
            source="user",
        )
        interface.register_action(parse_action_schema(
            "unlock (?PERSON HAS_KEY IRON_KEY) AND "
            "(?PERSON IS_AT GATE) => "
            "(?PERSON DOOR_OPEN GATE) DELETE (?PERSON HAS_KEY IRON_KEY)"
        ))
        goal, context = parse_goal("context=quest-1 (MIRA DOOR_OPEN GATE)")
        before = len(interface.workspace.reasoner.core.propositions())

        result = interface.plan(goal, context=context)

        self.assertTrue(result.found)
        self.assertEqual(
            result.steps[0].deleted_effects,
            ("(MIRA HAS_KEY IRON_KEY)",),
        )
        self.assertEqual(len(interface.workspace.reasoner.core.propositions()), before)
        self.assertEqual(
            interface.inspect(held_key.id).assessment.value,
            "SUPPORTED",
        )

    def test_delete_effect_prevents_reusing_consumed_resource(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("(MIRA HAS_KEY IRON_KEY)"),
            source="user",
        )
        interface.register_action(parse_action_schema(
            "unlock (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON DOOR_OPEN GATE) DELETE (?PERSON HAS_KEY IRON_KEY)"
        ))
        interface.register_action(parse_action_schema(
            "unlock-again (?PERSON HAS_KEY IRON_KEY) AND "
            "(?PERSON DOOR_OPEN GATE) => "
            "(?PERSON SECOND_DOOR_OPEN VAULT)"
        ))
        goal, context = parse_goal("(MIRA SECOND_DOOR_OPEN VAULT)")

        result = interface.plan(goal, context=context)

        self.assertFalse(result.found)
        self.assertEqual(result.stop_reason, "no_plan")

    def test_goal_already_supported_returns_empty_plan(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(parse_cbit_tuple("(MIRA IN ROOM)"), source="user")
        goal, context = parse_goal("(MIRA IN ROOM)")

        result = interface.plan(goal, context=context)

        self.assertTrue(result.found)
        self.assertEqual(result.steps, ())

    def test_planning_limits_are_reported(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(parse_cbit_tuple("(MIRA HAS_KEY IRON_KEY)"), source="user")
        interface.register_action(parse_action_schema(
            "unlock (?PERSON HAS_KEY IRON_KEY) => (?PERSON DOOR_OPEN GATE)"
        ))
        goal, context = parse_goal("(MIRA IN ROOM)")

        shallow = interface.plan(goal, context=context, max_depth=0)
        bounded = interface.plan(goal, context=context, max_states=1)

        self.assertFalse(shallow.found)
        self.assertEqual(shallow.stop_reason, "max_depth")
        self.assertFalse(bounded.found)
        self.assertEqual(bounded.stop_reason, "max_states")

    def test_action_schema_requires_bound_variables(self) -> None:
        with self.assertRaisesRegex(ValueError, "not bound by preconditions"):
            ActionSchema(
                "invalid",
                (PlanningPattern("HAS_KEY", (("SUBJECT", "?PERSON"), ("OBJECT", "KEY"))),),
                (PlanningPattern("IN", (("SUBJECT", "?PERSON"), ("OBJECT", "?PLACE"))),),
            )
        with self.assertRaisesRegex(ValueError, "finite and non-negative"):
            ActionSchema(
                "negative-cost",
                (PlanningPattern("HAS_KEY", (("SUBJECT", "?PERSON"), ("OBJECT", "KEY"))),),
                (PlanningPattern("IN", (("SUBJECT", "?PERSON"), ("OBJECT", "ROOM"))),),
                cost=-1,
            )

    def test_actions_round_trip_in_developer_snapshot(self) -> None:
        interface = DeveloperInterface()
        action = parse_action_schema(
            "unlock COST=2.5 (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON DOOR_OPEN GATE) DELETE (?PERSON HAS_KEY IRON_KEY)"
        )
        interface.register_action(action)

        restored = DeveloperInterface.restore(interface.snapshot())

        self.assertEqual(restored.actions(), (action,))

    def test_legacy_action_snapshot_without_delete_effects_restores(self) -> None:
        action = parse_action_schema(
            "unlock (?PERSON HAS_KEY IRON_KEY) => (?PERSON DOOR_OPEN GATE)"
        )
        snapshot = action.to_dict()
        snapshot.pop("delete_effects")
        snapshot.pop("cost")

        restored = ActionSchema.from_dict(snapshot)

        self.assertEqual(restored.delete_effects, ())
        self.assertEqual(restored.cost, 1.0)


if __name__ == "__main__":
    unittest.main()
