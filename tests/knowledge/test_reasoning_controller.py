from __future__ import annotations

from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from eru.dev import (
    CBitInput,
    CorrectionReview,
    DeveloperInterface,
    EvidenceOrigin,
    ReasoningController,
    ReasoningStatus,
    ReasoningTask,
    StopReason,
)
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    PropositionAssessment,
    Quantification,
    Scope,
)
from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.planning import ActionSchema, PlanningPattern
from eru.knowledge.core.reasoning_controller import (
    OperationOutcome,
    OperationProposal,
    ReasoningAdequacyStatus,
    _compare_related_rule_predictions,
)
from eru.knowledge.core.triple_rules import (
    RuleSafety,
    TriplePattern,
    TripleRule,
    Variable,
)


class ReasoningControllerTests(unittest.TestCase):
    def support(self, interface: DeveloperInterface, subject: str, predicate: str, obj: str, *, context: str):
        proposition, _ = interface.assert_cbit(
            CBitInput(subject, predicate, obj, context=context),
            source=f"test:{subject}:{predicate}:{obj}",
            origin=EvidenceOrigin.TESTIMONY,
        )
        return proposition

    def test_non_applicability_diagnostics_are_specific_and_persisted(self) -> None:
        interface = DeveloperInterface()
        reasoner = interface.workspace.reasoner
        goal = reasoner.create_triple(
            reasoner.entity("DEVICE"),
            "IS_A",
            reasoner.entity("APPLIANCE"),
            context="diagnostic-test",
        )
        report = ReasoningController(interface).run(
            ReasoningTask(
                "Inspect why registered reasoning operations cannot proceed.",
                (str(goal.id),),
                "diagnostic-test",
            )
        )

        final_record = report.selection_records[-1]
        diagnostics = {
            item.operation: item
            for item in final_record.applicability_diagnostics
        }
        self.assertEqual(
            set(diagnostics),
            {
                "compare_direct_evidence",
                "apply_context_scoped_rules",
                "discover_candidate_rules",
                "generate_explanation_candidates",
                "plan_for_unresolved_goals",
                "lookup_goal_patterns",
            },
        )
        self.assertTrue(
            all(item.status == "NOT_APPLICABLE" for item in diagnostics.values())
        )
        self.assertIn("two focused referents", diagnostics["compare_direct_evidence"].reason)
        self.assertIn("No registered rules", diagnostics["apply_context_scoped_rules"].reason)
        self.assertIn("directly supported", diagnostics["discover_candidate_rules"].reason)
        self.assertIn("did not request explanations", diagnostics["generate_explanation_candidates"].reason)
        self.assertIn("did not request planning", diagnostics["plan_for_unresolved_goals"].reason)
        self.assertIn("no open-slot query patterns", diagnostics["lookup_goal_patterns"].reason)

        stored = interface.reasoning_task(report.task_id)["runs"][-1]
        stored_diagnostics = stored["selection_records"][-1]["applicability_diagnostics"]
        self.assertEqual(
            {item["operation"] for item in stored_diagnostics},
            set(diagnostics),
        )
        self.assertTrue(
            all(item["status"] == "NOT_APPLICABLE" for item in stored_diagnostics)
        )

    def test_custom_operation_without_diagnostic_is_reported_as_unreported(self) -> None:
        interface = DeveloperInterface()
        goal = interface.workspace.reasoner.create_triple(
            interface.workspace.reasoner.entity("DEVICE"),
            "IS_A",
            interface.workspace.reasoner.entity("APPLIANCE"),
            context="custom-diagnostic-test",
        )

        class OpaqueOperation:
            name = "opaque_operation"

            def propose(self, state):
                return None

            def execute(self, state):
                raise AssertionError("non-applicable operation must not execute")

        report = ReasoningController(interface, (OpaqueOperation(),)).run(
            ReasoningTask(
                "Do not invent a reason for an opaque operation.",
                (str(goal.id),),
                "custom-diagnostic-test",
            )
        )
        diagnostic = report.selection_records[-1].applicability_diagnostics[0]
        self.assertEqual(diagnostic.status, "UNREPORTED")
        self.assertIn("no structured non-applicability explanation", diagnostic.reason)

    def test_evaluator_feedback_boundedly_adapts_operation_selection(self) -> None:
        interface = DeveloperInterface()
        goal = interface.workspace.reasoner.create_triple(
            interface.workspace.reasoner.entity("DEVICE"),
            "IS_A",
            interface.workspace.reasoner.entity("APPLIANCE"),
            context="adaptation-test",
        )

        class FixedOperation:
            def __init__(self, name: str, expected_progress: float, relevance: float):
                self.name = name
                self.expected_progress = expected_progress
                self.relevance = relevance

            def propose(self, state):
                if self.name in state.completed_operations:
                    return None
                return OperationProposal(
                    self.name,
                    f"Evaluate {self.name}.",
                    self.expected_progress,
                    self.relevance,
                    0.0,
                    0.0,
                )

            def execute(self, state):
                return OperationOutcome(f"Ran {self.name}.")

        operations = (
            FixedOperation("method_a", 0.5, 0.8),
            FixedOperation("method_b", 0.6, 0.75),
        )
        task = ReasoningTask(
            "Evaluate the device claim.",
            (str(goal.id),),
            "adaptation-test",
            max_steps=1,
        )

        first = ReasoningController(interface, operations).run(task)
        self.assertEqual(first.steps[0].operation, "method_b")
        interface.record_reasoning_operation_outcome(
            first.task_id,
            1,
            "method_b",
            -1,
            source="test:evaluator",
            notes="This method was not useful for this context.",
        )

        second = ReasoningController(interface, operations).run(task)
        self.assertEqual(second.steps[0].operation, "method_a")
        interface.record_reasoning_operation_outcome(
            second.task_id,
            1,
            "method_a",
            1,
            source="test:evaluator",
        )

        third = ReasoningController(interface, operations).run(task)
        self.assertEqual(third.steps[0].operation, "method_a")
        self.assertEqual(third.steps[0].feedback_count, 1)
        self.assertEqual(third.steps[0].feedback_mean_reward, 1.0)
        stored_step = interface.reasoning_task(third.task_id)["runs"][0]["steps"][0]
        self.assertEqual(stored_step["feedback_scope"], "exact operation")

        restored = DeveloperInterface.restore(interface.snapshot())
        resumed = ReasoningController(restored, operations).resume(third.task_id)
        self.assertEqual(resumed.steps[0].operation, "method_a")
        self.assertEqual(resumed.steps[0].feedback_count, 1)

    def test_interrupted_run_is_checkpointed_and_resumed_from_saved_workspace(self) -> None:
        interface = DeveloperInterface()
        goal = interface.workspace.reasoner.create_triple(
            interface.workspace.reasoner.entity("DEVICE"),
            "IS_A",
            interface.workspace.reasoner.entity("APPLIANCE"),
            context="interruption-test",
        )

        class FixedOperation:
            def __init__(self, name: str, progress: float, fail: bool = False):
                self.name = name
                self.progress = progress
                self.fail = fail

            def propose(self, state):
                if self.name in state.completed_operations:
                    return None
                return OperationProposal(
                    self.name,
                    f"Run {self.name}.",
                    self.progress,
                    1.0,
                    0.0,
                    0.0,
                )

            def execute(self, state):
                if self.fail:
                    raise RuntimeError("simulated operation interruption")
                return OperationOutcome(f"Completed {self.name}.")

        operations = (
            FixedOperation("first_operation", 0.9),
            FixedOperation("interrupted_operation", 0.5, fail=True),
        )
        task = ReasoningTask(
            "Check whether the device is an appliance.",
            (str(goal.id),),
            "interruption-test",
        )
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "workspace.json")
            interface.set_checkpoint_callback(lambda: interface.save(path))
            with self.assertRaisesRegex(RuntimeError, "simulated operation interruption"):
                ReasoningController(interface, operations).run(task)

            restored = DeveloperInterface.load(path)
            task_id, _ = restored.reasoning_tasks()[0]
            partial = restored.reasoning_task(task_id)["runs"][0]
            self.assertEqual(partial["status"], "RUNNING")
            self.assertEqual(
                [step["operation"] for step in partial["steps"]],
                ["first_operation", "interrupted_operation"],
            )
            self.assertEqual(
                partial["steps"][-1]["summary"],
                "Operation failed (RuntimeError); no outcome was recorded.",
            )

            resumed = restored.resume_reasoning_task(task_id)
            history = restored.reasoning_task(task_id)["runs"]
            self.assertEqual(history[0]["status"], "INTERRUPTED")
            self.assertEqual(len(history), 2)
            self.assertEqual(resumed.task_id, task_id)

    def test_test_a_compares_evidence_and_keeps_unknown_goal_unresolved(self) -> None:
        interface = DeveloperInterface()
        reasoner = interface.workspace.reasoner
        context = "test-a"
        a_is_metal = self.support(interface, "A", "IS_A", "METAL", context=context)
        a_attracted = self.support(
            interface, "A", "ATTRACTED_TO", "MAGNET_M", context=context
        )
        b_is_metal = self.support(interface, "B", "IS_A", "METAL", context=context)
        c_attracted = self.support(
            interface, "C", "ATTRACTED_TO", "MAGNET_M", context=context
        )

        positive = reasoner.create_triple(
            reasoner.entity("B"), "ATTRACTED_TO", reasoner.entity("MAGNET_M"),
            context=context,
        )
        negative = reasoner.core.create_proposition(
            positive.predicate,
            positive.arguments,
            polarity=Polarity.NEGATIVE,
            scope=positive.scope,
            quantification=positive.quantification,
            context=positive.context,
        )
        interface.add_evidence(
            negative.id,
            EvidenceStance.SUPPORTS,
            "test:B:not-attracted",
            1.0,
            origin=EvidenceOrigin.TESTIMONY,
        )
        initial_rule_count = len(interface.rules())
        initial_hypothesis_count = len(interface.workspace.hypotheses.all())
        goal = reasoner.create_triple(
            reasoner.entity("C"), "IS_A", reasoner.entity("METAL"),
            context=context,
        )
        initial_proposition_count = len(reasoner.core.propositions())
        focus = tuple(
            str(reasoner.entity(label).id) for label in ("A", "B", "C")
        )

        report = ReasoningController(interface).run(
            ReasoningTask(
                "Determine what follows about these objects and what remains unknown.",
                (str(goal.id),),
                context,
                focus_referents=focus,
            )
        )

        self.assertEqual(report.status, ReasoningStatus.UNRESOLVED)
        self.assertEqual(report.stop_reason, StopReason.NO_APPLICABLE_OPERATION)
        self.assertEqual(report.unresolved_goal_ids, (str(goal.id),))
        self.assertEqual(report.goals[0].assessment, PropositionAssessment.UNKNOWN)
        for observed in (a_is_metal, a_attracted, b_is_metal, c_attracted, negative):
            self.assertEqual(
                reasoner.core.assessment_for(observed.id),
                PropositionAssessment.SUPPORTED,
            )
        self.assertEqual(
            reasoner.core.assessment_for(positive.id),
            PropositionAssessment.UNKNOWN,
        )
        self.assertEqual(
            [step.operation for step in report.steps],
            ["compare_direct_evidence", "discover_candidate_rules"],
        )
        self.assertIn("found 0 query-relevant candidate rule(s)", report.steps[1].summary)
        self.assertEqual(report.discovered_rules, ())
        self.assertEqual(len(report.information_gaps), 1)
        gap = report.information_gaps[0]
        self.assertEqual(gap.assessment, PropositionAssessment.UNKNOWN)
        self.assertIn("(C IS_A METAL)", gap.claim)
        self.assertIn("direct source or observation", gap.next_question)
        self.assertEqual(gap.evidence, ())
        self.assertEqual(len(report.contrasts), 2)
        contrast = next(
            item
            for item in report.contrasts
            if {
                item.positive_subject_label,
                item.negative_subject_label,
            }
            == {"A", "B"}
        )
        self.assertEqual(
            (contrast.positive_subject_label, contrast.negative_subject_label),
            ("A", "B"),
        )
        self.assertEqual(contrast.predicate, "ATTRACTED_TO")
        self.assertIn("(A IS_A METAL)", contrast.shared_propositions)
        self.assertEqual(len(reasoner.core.propositions()), initial_proposition_count)
        self.assertEqual(len(interface.rules()), initial_rule_count)
        self.assertEqual(
            len(interface.workspace.hypotheses.all()),
            initial_hypothesis_count,
        )
        self.assertEqual(reasoner.core.evidence_for(goal.id), ())
        self.assertEqual(reasoner.core.assessment_for(goal.id), PropositionAssessment.UNKNOWN)

    def test_controller_applies_only_explicitly_context_scoped_registered_rules(self) -> None:
        interface = DeveloperInterface()
        context = "scoped-task"
        premise = self.support(interface, "ALPHA", "CONNECTED_TO", "BETA", context=context)
        reasoner = interface.workspace.reasoner
        goal = reasoner.create_triple(
            reasoner.entity("ALPHA"), "IS_A", reasoner.entity("THING"),
            context=context,
        )
        variable = Variable("SUBJECT")
        beta_id = str(reasoner.entity("BETA").id)
        thing_id = str(reasoner.entity("THING").id)
        interface.register_rule(
            TripleRule(
                "connected-entities-are-things",
                (
                    TriplePattern(
                        variable,
                        "CONNECTED_TO",
                        beta_id,
                        scope=Scope.INDIVIDUAL,
                        quantification=Quantification.NONE,
                        polarity=Polarity.POSITIVE,
                        context=context,
                        context_is_set=True,
                    ),
                ),
                TriplePattern(
                    variable,
                    "IS_A",
                    thing_id,
                    scope=Scope.INDIVIDUAL,
                    quantification=Quantification.NONE,
                    polarity=Polarity.POSITIVE,
                    context=context,
                    context_is_set=True,
                ),
                safety=RuleSafety.DEFEASIBLE,
            )
        )
        self.support(interface, "GAMMA", "CONNECTED_TO", "DELTA", context=context)
        same_context_goal = reasoner.create_triple(
            reasoner.entity("GAMMA"), "IS_A", reasoner.entity("THING"),
            context=context,
        )
        external_rule = TripleRule(
            "separately-managed-same-context-rule",
            (
                TriplePattern(
                    Variable("SUBJECT"),
                    "CONNECTED_TO",
                    str(reasoner.entity("DELTA").id),
                    scope=Scope.INDIVIDUAL,
                    quantification=Quantification.NONE,
                    polarity=Polarity.POSITIVE,
                    context=context,
                    context_is_set=True,
                ),
            ),
            TriplePattern(
                Variable("SUBJECT"),
                "IS_A",
                thing_id,
                scope=Scope.INDIVIDUAL,
                quantification=Quantification.NONE,
                polarity=Polarity.POSITIVE,
                context=context,
                context_is_set=True,
            ),
        )
        separate_run = interface.workspace.infer(
            (external_rule,),
            context_scope=(context,),
        )
        self.assertTrue(separate_run.converged)
        same_context_derivations = reasoner.core.derivations_for(same_context_goal.id)
        other_context = "other-task"
        self.support(interface, "GAMMA", "CONNECTED_TO", "DELTA", context=other_context)
        other_goal = reasoner.create_triple(
            reasoner.entity("GAMMA"), "IS_A", reasoner.entity("THING"),
            context=other_context,
        )
        interface.register_rule(
            TripleRule(
                "other-context-connected-entities-are-things",
                (
                    TriplePattern(
                        Variable("SUBJECT"),
                        "CONNECTED_TO",
                        str(reasoner.entity("DELTA").id),
                        scope=Scope.INDIVIDUAL,
                        quantification=Quantification.NONE,
                        polarity=Polarity.POSITIVE,
                        context=other_context,
                        context_is_set=True,
                    ),
                ),
                TriplePattern(
                    Variable("SUBJECT"),
                    "IS_A",
                    thing_id,
                    scope=Scope.INDIVIDUAL,
                    quantification=Quantification.NONE,
                    polarity=Polarity.POSITIVE,
                    context=other_context,
                    context_is_set=True,
                ),
            )
        )
        other_run = interface.infer(
            rule_names=("other-context-connected-entities-are-things",),
            context_scope=(other_context,),
        )
        self.assertTrue(other_run.converged)
        other_derivations = reasoner.core.derivations_for(other_goal.id)

        report = ReasoningController(interface).run(
            ReasoningTask("Establish the target proposition if a registered rule supports it.",
                          (str(goal.id),), context)
        )

        self.assertEqual(report.status, ReasoningStatus.COMPLETE)
        self.assertEqual(report.stop_reason, StopReason.ALL_GOALS_SUPPORTED)
        self.assertEqual(
            [step.operation for step in report.steps],
            ["apply_context_scoped_rules"],
        )
        self.assertTrue(report.steps[0].made_progress)
        self.assertEqual(report.goals[0].assessment, PropositionAssessment.INFERRED)
        self.assertEqual(len(reasoner.core.evidence_for(goal.id)), 0)
        self.assertTrue(reasoner.core.derivations_for(goal.id))
        self.assertEqual(reasoner.core.assessment_for(premise.id), PropositionAssessment.SUPPORTED)
        self.assertEqual(
            reasoner.core.derivations_for(other_goal.id),
            other_derivations,
        )
        self.assertEqual(
            reasoner.core.derivations_for(same_context_goal.id),
            same_context_derivations,
        )

    def test_unscoped_rules_are_not_run_automatically(self) -> None:
        interface = DeveloperInterface()
        reasoner = interface.workspace.reasoner
        context = "isolated"
        self.support(interface, "ALPHA", "CONNECTED_TO", "BETA", context=context)
        goal = reasoner.create_triple(
            reasoner.entity("ALPHA"), "IS_A", reasoner.entity("THING"),
            context=context,
        )
        interface.register_rule(
            TripleRule(
                "unscoped-rule",
                (TriplePattern(Variable("SUBJECT"), "CONNECTED_TO", "BETA"),),
                TriplePattern(Variable("SUBJECT"), "IS_A", "THING"),
            )
        )

        report = ReasoningController(interface).run(
            ReasoningTask("Check a target without changing unrelated contexts.",
                          (str(goal.id),), context)
        )

        self.assertEqual(report.status, ReasoningStatus.UNRESOLVED)
        self.assertEqual(report.steps, ())
        self.assertEqual(reasoner.core.assessment_for(goal.id), PropositionAssessment.UNKNOWN)
        self.assertEqual(reasoner.core.derivations_for(goal.id), ())

    def test_explicit_explanation_request_returns_hypotheses_without_asserting_them(self) -> None:
        interface = DeveloperInterface()
        context = "explanation-task"
        effect = self.support(interface, "RAIN", "CAUSES", "FLOOD", context=context)
        reasoner = interface.workspace.reasoner
        heavy_id = reasoner.entity("HEAVY").id
        flood_id = reasoner.entity("FLOOD").id
        variable = Variable("RAIN")
        interface.register_rule(
            TripleRule(
                "heavy-rain-explains-flood",
                (
                    TriplePattern(
                        variable,
                        "HAS_PROPERTY",
                        heavy_id,
                        context=context,
                        context_is_set=True,
                    ),
                ),
                TriplePattern(
                    variable,
                    "CAUSES",
                    flood_id,
                    context=context,
                    context_is_set=True,
                ),
            )
        )
        initial_proposition_count = len(reasoner.core.propositions())
        initial_evidence = reasoner.core.evidence_for(effect.id)

        report = ReasoningController(interface).run(
            ReasoningTask(
                "Explain the directly supported outcome.",
                (str(effect.id),),
                context,
                explain_supported_goals=True,
            )
        )

        self.assertEqual(report.status, ReasoningStatus.COMPLETE)
        self.assertEqual(
            [step.operation for step in report.steps],
            ["generate_explanation_candidates"],
        )
        self.assertEqual(len(report.abductive_candidates), 1)
        candidate = report.abductive_candidates[0]
        self.assertEqual(candidate.rule_name, "heavy-rain-explains-flood")
        self.assertEqual(candidate.missing_conditions, ("(RAIN HAS_PROPERTY HEAVY)",))
        self.assertEqual(candidate.hypothesis.target_id, str(effect.id))
        self.assertEqual(len(reasoner.core.propositions()), initial_proposition_count)
        self.assertEqual(reasoner.core.evidence_for(effect.id), initial_evidence)
        self.assertEqual(
            reasoner.core.assessment_for(effect.id),
            PropositionAssessment.SUPPORTED,
        )

    def test_abduction_requires_explicit_request_supported_goal_and_matching_scoped_rule(self) -> None:
        interface = DeveloperInterface()
        context = "no-explanation"
        goal = self.support(interface, "RAIN", "CAUSES", "FLOOD", context=context)
        reasoner = interface.workspace.reasoner

        not_requested = ReasoningController(interface).run(
            ReasoningTask("Check the supported outcome.", (str(goal.id),), context)
        )
        requested_without_rule = ReasoningController(interface).run(
            ReasoningTask(
                "Explain the supported outcome.",
                (str(goal.id),),
                context,
                explain_supported_goals=True,
            )
        )
        unknown = reasoner.create_triple(
            reasoner.entity("RAIN"),
            "HAS_PROPERTY",
            reasoner.entity("HEAVY"),
            context=context,
        )
        requested_unknown = ReasoningController(interface).run(
            ReasoningTask(
                "Explain an unknown outcome.",
                (str(unknown.id),),
                context,
                explain_supported_goals=True,
            )
        )

        self.assertEqual(not_requested.steps, ())
        self.assertEqual(requested_without_rule.steps, ())
        self.assertEqual(requested_unknown.steps, ())
        self.assertEqual(requested_unknown.abductive_candidates, ())
        self.assertEqual(
            reasoner.core.assessment_for(unknown.id),
            PropositionAssessment.UNKNOWN,
        )

    def test_controller_does_not_abduce_an_inferred_goal(self) -> None:
        interface = DeveloperInterface()
        context = "inferred-explanation"
        premise = self.support(
            interface, "SUN", "RADIATES", "LIGHT", context=context
        )
        reasoner = interface.workspace.reasoner
        light_id = reasoner.entity("LIGHT").id
        star_id = reasoner.entity("STAR").id
        variable = Variable("SUN")
        rule = TripleRule(
            "radiating-sun-is-star",
            (
                TriplePattern(
                    variable,
                    "RADIATES",
                    light_id,
                    context=context,
                    context_is_set=True,
                ),
            ),
            TriplePattern(
                variable,
                "IS_A",
                star_id,
                context=context,
                context_is_set=True,
            ),
        )
        interface.register_rule(rule)
        goal = reasoner.create_triple(
            reasoner.entity("SUN"),
            "IS_A",
            reasoner.entity("STAR"),
            context=context,
        )
        interface.infer(rule_names=(rule.name,))
        self.assertEqual(
            reasoner.core.assessment_for(goal.id),
            PropositionAssessment.INFERRED,
        )

        report = ReasoningController(interface).run(
            ReasoningTask(
                "Explain how the inferred outcome follows.",
                (str(goal.id),),
                context,
                explain_supported_goals=True,
            )
        )

        self.assertEqual(report.steps, ())
        self.assertEqual(report.abductive_candidates, ())
        self.assertEqual(reasoner.core.assessment_for(premise.id), PropositionAssessment.SUPPORTED)

    def test_explicit_planning_request_returns_advisory_plan_without_asserting_goal(self) -> None:
        interface = DeveloperInterface()
        context = "controller-plan"
        self.support(interface, "ALICE", "HAS_KEY", "BRASS_KEY", context=context)
        reasoner = interface.workspace.reasoner
        goal = reasoner.create_triple(
            reasoner.entity("ALICE"),
            "AT",
            reasoner.entity("GATE"),
            context=context,
        )
        interface.register_action(
            ActionSchema(
                "unlock-gate",
                (
                    PlanningPattern(
                        "HAS_KEY",
                        (("SUBJECT", "?PERSON"), ("OBJECT", "BRASS_KEY")),
                    ),
                ),
                (
                    PlanningPattern(
                        "AT",
                        (("SUBJECT", "?PERSON"), ("OBJECT", "GATE")),
                    ),
                ),
            )
        )
        before_propositions = len(reasoner.core.propositions())
        before_goal_evidence = reasoner.core.evidence_for(goal.id)

        report = ReasoningController(interface).run(
            ReasoningTask(
                "Find a hypothetical way to reach the gate.",
                (str(goal.id),),
                context,
                plan_unresolved_goals=True,
            )
        )

        self.assertEqual(report.status, ReasoningStatus.UNRESOLVED)
        self.assertEqual(
            [step.operation for step in report.steps],
            ["plan_for_unresolved_goals"],
        )
        self.assertEqual(len(report.plans), 1)
        plan = report.plans[0]
        self.assertEqual(type(plan).__name__, "ReasoningPlan")
        self.assertEqual(plan.proposition_id, str(goal.id))
        self.assertTrue(plan.result.found)
        self.assertEqual([step.action for step in plan.result.steps], ["unlock-gate"])
        self.assertTrue(report.steps[0].made_progress)
        self.assertEqual(len(reasoner.core.propositions()), before_propositions)
        self.assertEqual(reasoner.core.evidence_for(goal.id), before_goal_evidence)
        self.assertEqual(
            reasoner.core.assessment_for(goal.id),
            PropositionAssessment.UNKNOWN,
        )

    def test_planning_is_opt_in_and_requires_registered_actions(self) -> None:
        interface = DeveloperInterface()
        context = "planning-opt-in"
        goal = interface.workspace.reasoner.create_triple(
            interface.workspace.reasoner.entity("ALICE"),
            "AT",
            interface.workspace.reasoner.entity("GATE"),
            context=context,
        )

        unrequested = ReasoningController(interface).run(
            ReasoningTask("Check the goal.", (str(goal.id),), context)
        )
        requested_without_actions = ReasoningController(interface).run(
            ReasoningTask(
                "Plan for the goal.",
                (str(goal.id),),
                context,
                plan_unresolved_goals=True,
            )
        )

        self.assertEqual(unrequested.steps, ())
        self.assertEqual(unrequested.plans, ())
        self.assertEqual(requested_without_actions.steps, ())
        self.assertEqual(requested_without_actions.plans, ())

    def test_feedback_review_analyzes_correction_without_adjudicating_claims(self) -> None:
        interface = DeveloperInterface()
        wrong, _ = interface.assert_cbit(
            CBitInput("MIRA", "OWNS", "BOAT", context="correction"),
            source="source:initial",
            origin=EvidenceOrigin.DOCUMENT,
        )
        corrected, _ = interface.assert_cbit(
            CBitInput("MIRA", "OWNS", "KAYAK", context="correction"),
            source="source:correction",
            origin=EvidenceOrigin.DOCUMENT,
        )
        feedback = interface.record_feedback(
            wrong.id,
            corrected.id,
            source="reviewer:one",
            notes="The cited source says kayak.",
        )
        core = interface.workspace.reasoner.core
        initial_proposition_count = len(core.propositions())
        initial_evidence_count = len(core.evidences())
        initial_hypothesis_count = len(interface.workspace.hypotheses.all())

        review = ReasoningController(interface).review_feedback(feedback)

        self.assertIsInstance(review, CorrectionReview)
        self.assertEqual(review.feedback, feedback)
        self.assertEqual(
            review.original_analysis.assessment,
            PropositionAssessment.CONFLICTING,
        )
        self.assertEqual(
            review.previous_analysis.assessment,
            PropositionAssessment.SUPPORTED,
        )
        self.assertEqual(
            review.change_summary,
            "Original assessment changed from SUPPORTED to CONFLICTING after feedback was recorded.",
        )
        self.assertIn(
            f"Evidence added since review baseline: {feedback.challenging_evidence_id}.",
            review.trace_changes,
        )
        self.assertEqual(
            review.previous_trace.nodes[0].assessment,
            PropositionAssessment.SUPPORTED,
        )
        self.assertEqual(review.previous_trace.nodes[0].predicate, "OWNS")
        self.assertEqual(
            next(
                item.referent_label
                for item in review.previous_trace.nodes[0].arguments
                if item.role == "SUBJECT"
            ),
            "MIRA",
        )
        self.assertEqual(review.previous_trace.nodes[0].context, "correction")
        self.assertEqual(
            review.current_trace.nodes[0].assessment,
            PropositionAssessment.CONFLICTING,
        )
        self.assertEqual(
            review.corrected_analysis.assessment,
            PropositionAssessment.SUPPORTED,
        )
        self.assertEqual(
            {item.proposition_id for item in review.related_claims},
            {str(wrong.id), str(corrected.id)},
        )
        self.assertIn("no claim was automatically accepted or withdrawn", review.recommendation)
        self.assertEqual(len(core.propositions()), initial_proposition_count)
        self.assertEqual(len(core.evidences()), initial_evidence_count)
        self.assertEqual(
            len(interface.workspace.hypotheses.all()),
            initial_hypothesis_count,
        )
        restored = DeveloperInterface.restore(interface.snapshot())
        restored_review = ReasoningController(restored).review_feedback(
            restored.workspace.adaptation.feedback[0]
        )
        self.assertEqual(
            restored_review.previous_analysis,
            review.previous_analysis,
        )
        self.assertEqual(
            restored_review.previous_trace,
            review.previous_trace,
        )
        self.assertEqual(restored_review.change_summary, review.change_summary)
        self.assertEqual(restored_review.trace_changes, review.trace_changes)

    def test_explicitly_rated_diagnosis_is_retained_as_a_future_precedent(self) -> None:
        interface = DeveloperInterface()
        context = "diagnosis-learning"
        self.support(interface, "MIRA", "HAS_KEY", "BRASS_KEY", context=context)
        self.support(interface, "JUNO", "HAS_KEY", "BRASS_KEY", context=context)
        reasoner = interface.workspace.reasoner
        mira_goal = reasoner.create_triple(
            reasoner.entity("MIRA"), "CAN_OPEN", reasoner.entity("GATE"),
            context=context,
        )
        juno_goal = reasoner.create_triple(
            reasoner.entity("JUNO"), "CAN_OPEN", reasoner.entity("GATE"),
            context=context,
        )
        person = Variable("PERSON")
        interface.register_rule(
            TripleRule(
                "key-opens-gate",
                (
                    TriplePattern(
                        person,
                        "HAS_KEY",
                        str(reasoner.entity("BRASS_KEY").id),
                        context=context,
                        context_is_set=True,
                    ),
                ),
                TriplePattern(
                    person,
                    "CAN_OPEN",
                    str(reasoner.entity("GATE").id),
                    context=context,
                    context_is_set=True,
                ),
            )
        )
        interface.infer(rule_names=("key-opens-gate",))
        feedback_one = interface.record_feedback(
            mira_goal.id, None, source="reviewer:one", notes="Review the derivation."
        )
        controller = ReasoningController(interface)
        review_one = controller.review_feedback(feedback_one)
        candidate = next(
            item for item in review_one.root_cause_candidates
            if item.kind == "DERIVATION_REVIEW_REQUIRED"
        )
        rating = controller.record_review_candidate_rating(
            review_one,
            candidate,
            0.75,
            rating_id="diagnosis-rating:case-one",
            reviewer="evaluator:one",
            notes="This rule needs review for missing conditions.",
        )
        with self.assertRaisesRegex(ValueError, "recorded in this workspace"):
            ReasoningController(DeveloperInterface()).record_review_candidate_rating(
                review_one,
                candidate,
                1.0,
                rating_id="diagnosis-rating:foreign",
                reviewer="evaluator:one",
            )

        restored = DeveloperInterface.restore(interface.snapshot())
        feedback_two = restored.record_feedback(
            juno_goal.id, None, source="reviewer:two", notes="Review this use too."
        )
        review_two = ReasoningController(restored).review_feedback(feedback_two)

        self.assertEqual(rating.reward, Decimal("0.75"))
        self.assertEqual(len(restored.workspace.adaptation.correction_diagnosis_ratings), 1)
        self.assertEqual(review_two.prior_diagnosis_ratings, (rating,))
        self.assertEqual(
            review_two.prior_diagnosis_ratings[0].challenging_evidence_id,
            feedback_one.challenging_evidence_id,
        )
        self.assertEqual(
            restored.inspect(mira_goal.id).assessment,
            PropositionAssessment.CHALLENGED,
        )
        self.assertEqual(
            restored.inspect(juno_goal.id).assessment,
            PropositionAssessment.CHALLENGED,
        )

    def test_feedback_review_without_replacement_keeps_unknown_as_unknown(self) -> None:
        interface = DeveloperInterface()
        unsupported = interface.observe(
            CBitInput("MIRA", "OWNS", "BOAT", context="correction")
        ).cbit.proposition
        feedback = interface.record_feedback(
            unsupported.id,
            None,
            source="reviewer:one",
            notes="This is not supported by the source.",
        )

        review = ReasoningController(interface).review_feedback(feedback)

        self.assertIsNone(review.corrected_analysis)
        self.assertIn("do not infer a corrected value", review.recommendation)
        self.assertEqual(
            interface.inspect(unsupported.id).assessment,
            PropositionAssessment.CHALLENGED,
        )
        self.assertEqual(
            interface.workspace.reasoner.core.evidence_for(unsupported.id)[0].stance,
            EvidenceStance.CHALLENGES,
        )

    def test_feedback_review_preserves_derivation_and_premise_provenance(self) -> None:
        interface = DeveloperInterface()
        context = "derived-correction"
        premise, _ = interface.assert_cbit(
            CBitInput("MIRA", "HAS_KEY", "BRASS_KEY", context=context),
            source="source:key",
            origin=EvidenceOrigin.DOCUMENT,
        )
        reasoner = interface.workspace.reasoner
        goal = reasoner.create_triple(
            reasoner.entity("MIRA"),
            "CAN_OPEN",
            reasoner.entity("GATE"),
            context=context,
        )
        variable = Variable("PERSON")
        interface.register_rule(
            TripleRule(
                "key-opens-gate",
                (
                    TriplePattern(
                        variable,
                        "HAS_KEY",
                        str(reasoner.entity("BRASS_KEY").id),
                        context=context,
                        context_is_set=True,
                    ),
                ),
                TriplePattern(
                    variable,
                    "CAN_OPEN",
                    str(reasoner.entity("GATE").id),
                    context=context,
                    context_is_set=True,
                ),
            )
        )
        interface.infer(rule_names=("key-opens-gate",))
        feedback = interface.record_feedback(
            goal.id,
            None,
            source="reviewer:one",
            notes="The key observation does not establish that the gate can be opened.",
        )
        self.assertEqual(len(feedback.previous_rule_definitions), 1)
        self.assertEqual(feedback.previous_rule_definitions[0][0], "key-opens-gate")

        review = ReasoningController(interface).review_feedback(feedback)

        original_root = review.previous_trace.nodes[0]
        self.assertEqual(original_root.assessment, PropositionAssessment.INFERRED)
        self.assertEqual(len(original_root.derivations), 1)
        derivation = original_root.derivations[0]
        self.assertEqual(derivation.rule, "key-opens-gate")
        self.assertEqual(derivation.premise_ids, (str(premise.id),))
        self.assertEqual(
            next(
                item.referent_label
                for item in original_root.arguments
                if item.role == "SUBJECT"
            ),
            "MIRA",
        )
        premise_node = next(
            node
            for node in review.previous_trace.nodes
            if node.proposition_id == str(premise.id)
        )
        self.assertEqual(premise_node.assessment, PropositionAssessment.SUPPORTED)
        self.assertEqual(premise_node.predicate, "HAS_KEY")
        self.assertEqual(
            next(
                item.referent_label
                for item in premise_node.arguments
                if item.role == "OBJECT"
            ),
            "BRASS_KEY",
        )
        self.assertTrue(any("Root assessment changed" in item for item in review.trace_changes))
        self.assertEqual(
            review.original_analysis.assessment,
            PropositionAssessment.CHALLENGED,
        )
        self.assertEqual(len(review.root_cause_candidates), 1)
        self.assertEqual(
            review.root_cause_candidates[0].kind,
            "DERIVATION_REVIEW_REQUIRED",
        )
        self.assertEqual(
            review.root_cause_candidates[0].derivation_id,
            derivation.id,
        )
        self.assertIn(
            "not a root-cause finding",
            review.root_cause_candidates[0].description,
        )
        restored = DeveloperInterface.restore(interface.snapshot())
        restored_feedback = restored.workspace.adaptation.feedback[0]
        self.assertEqual(
            restored_feedback.previous_rule_definitions,
            feedback.previous_rule_definitions,
        )
        restored_review = ReasoningController(restored).review_feedback(
            restored_feedback
        )
        self.assertEqual(
            restored_review.root_cause_candidates,
            review.root_cause_candidates,
        )
        self.assertEqual(
            restored_review.rule_validations,
            review.rule_validations,
        )

    def test_feedback_review_tests_registered_rule_in_isolated_copy(self) -> None:
        interface = DeveloperInterface()
        context = "rule-validation"
        mira_premise = self.support(
            interface, "MIRA", "HAS_KEY", "BRASS_KEY", context=context
        )
        self.support(interface, "NOOR", "HAS_KEY", "BRASS_KEY", context=context)
        self.support(interface, "TALA", "HAS_KEY", "BRASS_KEY", context=context)
        self.support(interface, "JUNO", "HAS_KEY", "BRASS_KEY", context=context)
        self.support(interface, "KAI", "HAS_KEY", "IRON_KEY", context=context)
        tala_conclusion = self.support(
            interface, "TALA", "CAN_OPEN", "GATE", context=context
        )
        reasoner = interface.workspace.reasoner
        negative = reasoner.core.create_proposition(
            "CAN_OPEN",
            (
                Argument("SUBJECT", reasoner.entity("NOOR").id),
                Argument("OBJECT", reasoner.entity("GATE").id),
            ),
            polarity=Polarity.NEGATIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context=context,
        )
        interface.add_evidence(
            negative.id,
            EvidenceStance.SUPPORTS,
            "source:noor-cannot-open",
            1.0,
            origin=EvidenceOrigin.TESTIMONY,
        )
        goal = reasoner.create_triple(
            reasoner.entity("MIRA"),
            "CAN_OPEN",
            reasoner.entity("GATE"),
            context=context,
        )
        person = Variable("PERSON")
        interface.register_rule(
            TripleRule(
                "key-opens-gate",
                (
                    TriplePattern(
                        person,
                        "HAS_KEY",
                        str(reasoner.entity("BRASS_KEY").id),
                        context=context,
                        context_is_set=True,
                    ),
                ),
                TriplePattern(
                    person,
                    "CAN_OPEN",
                    str(reasoner.entity("GATE").id),
                    context=context,
                    context_is_set=True,
                ),
            )
        )
        interface.register_rule(
            TripleRule(
                "open-gate-enables-entry",
                (
                    TriplePattern(
                        person,
                        "CAN_OPEN",
                        str(reasoner.entity("GATE").id),
                        context=context,
                        context_is_set=True,
                    ),
                ),
                TriplePattern(
                    person,
                    "CAN_ENTER",
                    str(reasoner.entity("GATE").id),
                    context=context,
                    context_is_set=True,
                ),
            )
        )
        interface.register_rule(
            TripleRule(
                "entry-grants-access",
                (
                    TriplePattern(
                        person,
                        "CAN_ENTER",
                        str(reasoner.entity("GATE").id),
                        context=context,
                        context_is_set=True,
                    ),
                ),
                TriplePattern(
                    person,
                    "HAS_ACCESS",
                    str(reasoner.entity("GATE").id),
                    context=context,
                    context_is_set=True,
                ),
            )
        )
        interface.infer(rule_names=("key-opens-gate",))
        feedback = interface.record_feedback(
            goal.id,
            None,
            source="reviewer:one",
            notes="Having the key does not establish that the gate can be opened.",
        )
        before = interface.snapshot()

        review = ReasoningController(interface).review_feedback(feedback)

        self.assertEqual(interface.snapshot(), before)
        self.assertEqual(len(review.rule_validations), 1)
        validation = review.rule_validations[0]
        self.assertTrue(validation.evaluated)
        self.assertEqual(validation.rule_name, "key-opens-gate")
        self.assertEqual(validation.conclusion_count, 4)
        self.assertIn("MIRA", " ".join(validation.conclusions))
        self.assertIn("NOOR", " ".join(validation.conclusions))
        self.assertEqual(
            validation.counterexample_proposition_ids,
            (str(negative.id),),
        )
        self.assertEqual(
            interface.inspect(mira_premise.proposition.id).assessment,
            PropositionAssessment.SUPPORTED,
        )

        revision = TripleRule(
            "key-opens-gate",
            (
                TriplePattern(
                    person,
                    "HAS_KEY",
                    Variable("KEY"),
                    context=context,
                    context_is_set=True,
                ),
            ),
            TriplePattern(
                person,
                "CAN_OPEN",
                str(reasoner.entity("GATE").id),
                context=context,
                context_is_set=True,
            ),
            exceptions=(
                TriplePattern(
                    person,
                    "CAN_OPEN",
                    str(reasoner.entity("GATE").id),
                    polarity=Polarity.NEGATIVE,
                    context=context,
                    context_is_set=True,
                ),
            ),
        )
        before_revision_test = reasoner.to_dict()
        before_rules = interface.rules()
        revision_test = ReasoningController(interface).test_rule_revision(
            feedback,
            revision,
        )

        self.assertEqual(reasoner.to_dict(), before_revision_test)
        self.assertEqual(interface.rules(), before_rules)
        self.assertTrue(revision_test.evaluated)
        self.assertEqual(revision_test.conclusion_count, 4)
        self.assertEqual(len(revision_test.generated_example_results), 10)
        self.assertIn("INFERRED", revision_test.generated_example_results[0])
        self.assertIn(
            "REVISION_TEST_KEY_OPENS_GATE_1_PERSON",
            revision_test.generated_example_results[0],
        )
        self.assertNotIn("MIRA", revision_test.generated_example_results[0])
        self.assertEqual(
            revision_test.generated_example_results[1],
            "generated-2 [exception-block]: BLOCKED_BY_EXCEPTION",
        )
        self.assertEqual(
            revision_test.generated_example_results[2],
            "generated-3 [missing-premise-1]: NO_CONCLUSION",
        )
        self.assertEqual(
            revision_test.generated_example_results[3],
            "generated-4 [wrong-context-premise-1]: NO_CONCLUSION",
        )
        self.assertIn("INFERRED", revision_test.generated_example_results[4])
        self.assertIn("positive-alias-all-1", revision_test.generated_example_results[4])
        self.assertIn("INFERRED", revision_test.generated_example_results[5])
        self.assertIn("positive-alias-groups-2", revision_test.generated_example_results[5])
        self.assertEqual(
            set(revision_test.predicted_proposition_ids),
            {
                str(goal.id),
                str(tala_conclusion.proposition.id),
                next(
                    str(proposition.id)
                    for proposition in reasoner.core.propositions()
                    if proposition.predicate == "CAN_OPEN"
                    and proposition.subject == reasoner.entity("JUNO").id
                    and proposition.polarity is Polarity.POSITIVE
                ),
            },
        )
        self.assertEqual(
            revision_test.directly_supported_prediction_ids,
            (str(tala_conclusion.proposition.id),),
        )
        self.assertEqual(revision_test.counterexample_proposition_ids, ())
        self.assertEqual(
            len(revision_test.inconclusive_predictions),
            3,
        )
        self.assertTrue(
            any("MIRA" in item for item in revision_test.inconclusive_predictions)
        )
        self.assertTrue(
            any("JUNO" in item for item in revision_test.inconclusive_predictions)
        )
        self.assertTrue(
            any("KAI" in item for item in revision_test.inconclusive_predictions)
        )
        self.assertFalse(revision_test.truncated)
        self.assertTrue(
            any(
                "open-gate-enables-entry" in item and "candidate adds" in item
                and "KAI" in item
                for item in revision_test.related_rule_results
            ),
            revision_test.related_rule_results,
        )
        self.assertTrue(
            any(
                "entry-grants-access" in item and "candidate adds" in item
                and "KAI" in item
                for item in revision_test.related_rule_results
            ),
            revision_test.related_rule_results,
        )
        self.assertTrue(
            any(
                str(tala_conclusion.proposition.id) in item
                and "PREDICTED_WITH_EVIDENCE_WITHHELD" in item
                for item in revision_test.held_out_results
            ),
            revision_test.held_out_results,
        )
        saved_tests = interface.workspace.adaptation.rule_revision_tests
        self.assertEqual(len(saved_tests), 1)
        self.assertEqual(saved_tests[0].rule_name, revision.name)
        self.assertEqual(
            saved_tests[0].generated_example_results,
            revision_test.generated_example_results,
        )
        self.assertEqual(
            saved_tests[0].related_rule_results,
            revision_test.related_rule_results,
        )
        self.assertEqual(saved_tests[0].held_out_results, revision_test.held_out_results)
        self.assertEqual(
            saved_tests[0].feedback_challenging_evidence_id,
            feedback.challenging_evidence_id,
        )
        restored = DeveloperInterface.restore(interface.snapshot())
        self.assertEqual(
            restored.workspace.adaptation.rule_revision_tests,
            saved_tests,
        )
        legacy_record_snapshot = interface.snapshot()
        legacy_workspace = legacy_record_snapshot["workspace"]
        self.assertIsInstance(legacy_workspace, dict)
        legacy_adaptation = legacy_workspace["adaptation"]
        self.assertIsInstance(legacy_adaptation, dict)
        revision_records = legacy_adaptation["rule_revision_tests"]
        self.assertIsInstance(revision_records, list)
        revision_records[0].pop("related_rule_results")
        revision_records[0].pop("held_out_results")
        restored_legacy_record = DeveloperInterface.restore(legacy_record_snapshot)
        self.assertEqual(
            restored_legacy_record.workspace.adaptation.rule_revision_tests[0].related_rule_results,
            (),
        )
        self.assertEqual(
            restored_legacy_record.workspace.adaptation.rule_revision_tests[0].held_out_results,
            (),
        )
        legacy_snapshot = interface.snapshot()
        workspace_snapshot = legacy_snapshot["workspace"]
        self.assertIsInstance(workspace_snapshot, dict)
        adaptation_snapshot = workspace_snapshot["adaptation"]
        self.assertIsInstance(adaptation_snapshot, dict)
        adaptation_snapshot.pop("rule_revision_tests")
        restored_legacy = DeveloperInterface.restore(legacy_snapshot)
        self.assertEqual(
            restored_legacy.workspace.adaptation.rule_revision_tests,
            (),
        )
        candidate = interface.propose_rule_revision(
            feedback,
            revision,
            rationale="The negative opening report should block this inference.",
        )
        self.assertEqual(candidate.target_kind, "RULE_REVISION")
        self.assertEqual(candidate.status, HypothesisStatus.CANDIDATE)
        self.assertIn("counterexamples", candidate.interpretation)
        self.assertIn("Related-rule replay:", candidate.interpretation)
        self.assertIn("KAI", candidate.interpretation)
        self.assertIn("Held-out checks:", candidate.interpretation)
        self.assertIn("PREDICTED_WITH_EVIDENCE_WITHHELD", candidate.interpretation)
        self.assertEqual(interface.rules(), before_rules)
        self.assertEqual(interface.candidate_rule(candidate.id), revision)
        restored_candidate_interface = DeveloperInterface.restore(interface.snapshot())
        self.assertEqual(
            restored_candidate_interface.candidate_rule(candidate.id),
            revision,
        )
        self.assertEqual(
            restored_candidate_interface.workspace.hypotheses.get(candidate.id).status,
            HypothesisStatus.CANDIDATE,
        )
        approved_rule = restored_candidate_interface.approve_candidate_rule(
            candidate.id
        )
        self.assertEqual(approved_rule, revision)
        self.assertIn(revision, restored_candidate_interface.rules())
        self.assertNotIn(
            TripleRule(
                "key-opens-gate",
                (
                    TriplePattern(
                        person,
                        "HAS_KEY",
                        str(reasoner.entity("BRASS_KEY").id),
                        context=context,
                        context_is_set=True,
                    ),
                ),
                TriplePattern(
                    person,
                    "CAN_OPEN",
                    str(reasoner.entity("GATE").id),
                    context=context,
                    context_is_set=True,
                ),
            ),
            restored_candidate_interface.rules(),
        )
        self.assertEqual(
            restored_candidate_interface.workspace.reasoner.core.derivations_for(
                goal.id
            ),
            (),
        )

    def test_generated_rule_revision_examples_check_join_and_each_premise(self) -> None:
        interface = DeveloperInterface()
        context = "generated-joins"
        self.support(interface, "MIRA", "HAS_KEY", "BRASS_KEY", context=context)
        self.support(interface, "MIRA", "HAS_ACCESS", "GATE", context=context)
        reasoner = interface.workspace.reasoner
        goal = reasoner.create_triple(
            reasoner.entity("MIRA"),
            "CAN_OPEN",
            reasoner.entity("GATE"),
            context=context,
        )
        person = Variable("PERSON")
        key = str(reasoner.entity("BRASS_KEY").id)
        gate = str(reasoner.entity("GATE").id)
        original = TripleRule(
            "key-and-access-open-gate",
            (
                TriplePattern(
                    person,
                    "HAS_KEY",
                    key,
                    context=context,
                    context_is_set=True,
                ),
                TriplePattern(
                    person,
                    "HAS_ACCESS",
                    gate,
                    context=context,
                    context_is_set=True,
                ),
            ),
            TriplePattern(
                person,
                "CAN_OPEN",
                gate,
                context=context,
                context_is_set=True,
            ),
        )
        interface.register_rule(original)
        interface.infer(rule_names=(original.name,))
        feedback = interface.record_feedback(
            goal.id,
            None,
            source="reviewer:join-test",
            notes="The rule needs both conditions to belong to the same person.",
        )
        revision = TripleRule(
            original.name,
            original.premises,
            original.conclusion,
            exceptions=(
                TriplePattern(
                    person,
                    "CAN_OPEN",
                    gate,
                    polarity=Polarity.NEGATIVE,
                    context=context,
                    context_is_set=True,
                ),
            ),
        )

        result = ReasoningController(interface).test_rule_revision(
            feedback,
            revision,
            generated_examples=7,
        )

        self.assertEqual(len(result.generated_example_results), 7)
        self.assertIn("INFERRED", result.generated_example_results[0])
        self.assertIn("BLOCKED_BY_EXCEPTION", result.generated_example_results[1])
        self.assertIn("missing-premise-1]: NO_CONCLUSION", result.generated_example_results[2])
        self.assertIn("missing-premise-2]: NO_CONCLUSION", result.generated_example_results[3])
        self.assertIn("wrong-context-premise-1]: NO_CONCLUSION", result.generated_example_results[4])
        self.assertIn("wrong-context-premise-2]: NO_CONCLUSION", result.generated_example_results[5])
        self.assertIn("binding-mismatch-PERSON-premise-2]: NO_CONCLUSION", result.generated_example_results[6])

    def test_feedback_review_flags_a_premise_that_lost_support_after_correction(self) -> None:
        interface = DeveloperInterface()
        context = "premise-correction"
        premise, _ = interface.assert_cbit(
            CBitInput("MIRA", "HAS_KEY", "BRASS_KEY", context=context),
            source="source:key",
            origin=EvidenceOrigin.DOCUMENT,
        )
        reasoner = interface.workspace.reasoner
        goal = reasoner.create_triple(
            reasoner.entity("MIRA"),
            "CAN_OPEN",
            reasoner.entity("GATE"),
            context=context,
        )
        variable = Variable("PERSON")
        interface.register_rule(
            TripleRule(
                "key-opens-gate",
                (
                    TriplePattern(
                        variable,
                        "HAS_KEY",
                        str(reasoner.entity("BRASS_KEY").id),
                        context=context,
                        context_is_set=True,
                    ),
                ),
                TriplePattern(
                    variable,
                    "CAN_OPEN",
                    str(reasoner.entity("GATE").id),
                    context=context,
                    context_is_set=True,
                ),
            )
        )
        interface.infer(rule_names=("key-opens-gate",))
        feedback = interface.record_feedback(
            goal.id,
            None,
            source="reviewer:one",
            notes="Review the original inference.",
        )
        new_evidence = interface.add_evidence(
            premise.id,
            EvidenceStance.CHALLENGES,
            "reviewer:two",
            1.0,
            origin=EvidenceOrigin.HUMAN_REVIEW,
        )

        review = ReasoningController(interface).review_feedback(feedback)

        self.assertEqual(len(review.root_cause_candidates), 1)
        candidate = review.root_cause_candidates[0]
        self.assertEqual(candidate.kind, "PREMISE_SUPPORT_CHANGED")
        self.assertEqual(candidate.proposition_id, str(premise.id))
        self.assertEqual(candidate.evidence_ids, (str(new_evidence.id),))
        self.assertIn("review that premise", candidate.description)

    def test_feedback_review_rejects_feedback_not_recorded_in_this_workspace(self) -> None:
        interface = DeveloperInterface()
        foreign = DeveloperInterface()
        actual, _ = foreign.assert_cbit(
            CBitInput("MIRA", "OWNS", "BOAT"),
            source="source:initial",
            origin=EvidenceOrigin.DOCUMENT,
        )
        feedback = foreign.record_feedback(
            actual.id,
            None,
            source="reviewer:one",
        )

        with self.assertRaisesRegex(ValueError, "must be recorded"):
            ReasoningController(interface).review_feedback(feedback)

    def test_step_budget_is_reported_when_useful_work_remains(self) -> None:
        interface = DeveloperInterface()
        reasoner = interface.workspace.reasoner
        context = "budgeted"
        self.support(interface, "A", "IS_A", "METAL", context=context)
        self.support(interface, "A", "ATTRACTED_TO", "MAGNET", context=context)
        self.support(interface, "B", "IS_A", "METAL", context=context)
        self.support(interface, "B", "ATTRACTED_TO", "MAGNET", context=context)
        goal = reasoner.create_triple(
            reasoner.entity("C"), "IS_A", reasoner.entity("METAL"),
            context=context,
        )
        metal_id = str(reasoner.entity("METAL").id)
        thing_id = str(reasoner.entity("THING").id)
        interface.register_rule(
            TripleRule(
                "metal-objects-are-things",
                (
                    TriplePattern(
                        Variable("SUBJECT"),
                        "IS_A",
                        metal_id,
                        scope=Scope.INDIVIDUAL,
                        quantification=Quantification.NONE,
                        polarity=Polarity.POSITIVE,
                        context=context,
                        context_is_set=True,
                    ),
                ),
                TriplePattern(
                    Variable("SUBJECT"),
                    "IS_A",
                    thing_id,
                    scope=Scope.INDIVIDUAL,
                    quantification=Quantification.NONE,
                    polarity=Polarity.POSITIVE,
                    context=context,
                    context_is_set=True,
                ),
            )
        )

        report = ReasoningController(interface).run(
            ReasoningTask(
                "Review focused evidence.",
                (str(goal.id),),
                context,
                focus_referents=(
                    str(reasoner.entity("A").id),
                    str(reasoner.entity("B").id),
                ),
                max_steps=1,
            )
        )

        self.assertEqual(report.status, ReasoningStatus.BUDGET_EXHAUSTED)
        self.assertEqual(report.adequacy.status, ReasoningAdequacyStatus.BUDGET_EXHAUSTED)
        self.assertEqual(report.stop_reason, StopReason.STEP_BUDGET_EXHAUSTED)
        self.assertEqual(report.selection_records[-1].selected_operation, None)
        self.assertGreater(len(report.selection_records[-1].candidates), 0)
        self.assertEqual(len(report.steps), 1)

    def test_task_rejects_goal_from_a_different_context(self) -> None:
        interface = DeveloperInterface()
        reasoner = interface.workspace.reasoner
        goal = reasoner.create_triple(
            reasoner.entity("A"), "IS_A", reasoner.entity("THING"),
            context="other",
        )

        with self.assertRaisesRegex(ValueError, "context must match"):
            ReasoningController(interface).run(
                ReasoningTask("Inspect goal.", (str(goal.id),), "task")
            )

    def test_task_criteria_met_is_not_reported_as_a_truth_certificate(self) -> None:
        interface = DeveloperInterface()
        proposition = self.support(
            interface, "WATER", "HAS_PROPERTY", "TRANSPARENCY",
            context="adequacy-supported",
        )

        report = ReasoningController(interface).run(
            ReasoningTask(
                "Check the supplied claim.",
                (str(proposition.id),),
                "adequacy-supported",
            )
        )

        self.assertEqual(report.status, ReasoningStatus.COMPLETE)
        self.assertEqual(
            report.adequacy.status,
            ReasoningAdequacyStatus.TASK_CRITERIA_MET,
        )
        self.assertEqual(report.adequacy.resolved_goal_ids, (str(proposition.id),))
        self.assertTrue(any("not universal proof" in item for item in report.adequacy.limitations))

    def test_test_b_reports_missing_evidence_without_inventing_a_value(self) -> None:
        interface = DeveloperInterface()
        reasoner = interface.workspace.reasoner
        goal = reasoner.create_triple(
            reasoner.entity("SAMPLE"), "HAS_PROPERTY", reasoner.entity("DENSITY"),
            context="test-b",
        )

        report = ReasoningController(interface).run(
            ReasoningTask(
                "Determine whether the sample has a known density.",
                (str(goal.id),),
                "test-b",
            )
        )

        self.assertEqual(report.status, ReasoningStatus.UNRESOLVED)
        self.assertEqual(report.adequacy.status, ReasoningAdequacyStatus.UNRESOLVED_EVIDENCE)
        self.assertEqual(report.adequacy.unresolved_goal_ids, (str(goal.id),))
        self.assertEqual(report.unresolved_goal_ids, (str(goal.id),))
        self.assertEqual(
            report.selection_records[-1].rationale,
            "No registered operation declared itself applicable to the current task state.",
        )
        saved_review = interface.reasoning_task(report.task_id)["runs"][0]["adequacy"]
        self.assertEqual(saved_review["status"], "UNRESOLVED_EVIDENCE")
        self.assertEqual(len(report.information_gaps), 1)
        self.assertIn("(SAMPLE HAS_PROPERTY DENSITY)", report.information_gaps[0].claim)
        self.assertIn("What direct source or observation", report.information_gaps[0].next_question)
        self.assertEqual(reasoner.core.assessment_for(goal.id), PropositionAssessment.UNKNOWN)
        self.assertEqual(reasoner.core.evidence_for(goal.id), ())

    def test_test_c_preserves_conflicting_sources_and_requests_review(self) -> None:
        interface = DeveloperInterface()
        proposition = self.support(
            interface, "DEVICE", "IS", "ENABLED", context="test-c"
        )
        challenge = interface.add_evidence(
            proposition.id,
            EvidenceStance.CHALLENGES,
            "document:maintenance-log",
            1.0,
            origin=EvidenceOrigin.DOCUMENT,
        )

        report = ReasoningController(interface).run(
            ReasoningTask(
                "Assess the conflicting reports about the device.",
                (str(proposition.id),),
                "test-c",
            )
        )

        self.assertEqual(report.status, ReasoningStatus.UNRESOLVED)
        self.assertEqual(report.goals[0].assessment, PropositionAssessment.CONFLICTING)
        self.assertEqual(report.adequacy.status, ReasoningAdequacyStatus.CONFLICTING_EVIDENCE)
        self.assertEqual(len(report.information_gaps), 1)
        gap = report.information_gaps[0]
        self.assertEqual(
            gap.evidence,
            (
                (str(interface.inspect(proposition.id).evidence[0].id), "SUPPORTS"),
                (str(challenge.id), "CHALLENGES"),
            ),
        )
        self.assertIn("resolve conflicting evidence", gap.next_question)
        self.assertEqual(len(gap.source_profiles), 2)
        supporting_profile = next(
            profile for profile in gap.source_profiles
            if "SUPPORTS" in profile.stances
        )
        challenge_profile = next(
            profile for profile in gap.source_profiles
            if "CHALLENGES" in profile.stances
        )
        self.assertEqual(supporting_profile.origins, ("TESTIMONY",))
        self.assertEqual(challenge_profile.origins, ("DOCUMENT",))
        self.assertEqual(challenge_profile.confidence_values, (1.0,))
        self.assertIn("no validated reliability history", gap.source_reliability_note)
        saved_gap = interface.reasoning_task(report.task_id)["runs"][0][
            "information_gaps"
        ][0]
        self.assertEqual(len(saved_gap["source_profiles"]), 2)
        self.assertEqual(
            saved_gap["source_reliability_note"],
            gap.source_reliability_note,
        )
        self.assertEqual(len(interface.inspect(proposition.id).evidence), 2)

    def test_source_reliability_reviews_are_context_scoped_and_advisory(self) -> None:
        interface = DeveloperInterface()
        proposition = self.support(
            interface, "DEVICE", "IS", "ENABLED", context="source-review-test"
        )
        supported_evidence = interface.inspect(proposition.id).evidence[0]
        challenge = interface.add_evidence(
            proposition.id,
            EvidenceStance.CHALLENGES,
            "document:maintenance-log",
            1.0,
            origin=EvidenceOrigin.DOCUMENT,
        )
        interface.record_source_reliability_review(
            "review:field-1",
            supported_evidence.source,
            0.8,
            reviewer="evaluator:one",
            evidence_ids=(supported_evidence.id,),
            context="source-review-test",
            notes="Checked against the maintenance record.",
        )
        interface.record_source_reliability_review(
            "review:log-1",
            "document:maintenance-log",
            -0.6,
            reviewer="evaluator:one",
            evidence_ids=(challenge.id,),
            context="source-review-test",
        )

        report = ReasoningController(interface).run(
            ReasoningTask(
                "Assess the conflicting device reports.",
                (str(proposition.id),),
                "source-review-test",
            )
        )

        self.assertEqual(report.status, ReasoningStatus.UNRESOLVED)
        self.assertEqual(
            interface.inspect(proposition.id).assessment,
            PropositionAssessment.CONFLICTING,
        )
        profiles = {
            profile.source: profile
            for profile in report.information_gaps[0].source_profiles
        }
        self.assertEqual(profiles[supported_evidence.source].reliability_review_count, 1)
        self.assertEqual(profiles[supported_evidence.source].reliability_mean_reward, 0.8)
        self.assertEqual(
            profiles[supported_evidence.source].reliability_review_ids,
            ("review:field-1",),
        )
        self.assertEqual(profiles["document:maintenance-log"].reliability_mean_reward, -0.6)
        self.assertIn("advisory", report.information_gaps[0].source_reliability_note)
        saved_gap = interface.reasoning_task(report.task_id)["runs"][0][
            "information_gaps"
        ][0]
        saved_profiles = {
            item["source"]: item for item in saved_gap["source_profiles"]
        }
        self.assertEqual(
            saved_profiles[supported_evidence.source]["reliability_review_ids"],
            ["review:field-1"],
        )
        self.assertEqual(
            interface.source_reliability_value(
                supported_evidence.source, context="another-context"
            ),
            (0, None, "none", ()),
        )

        restored = DeveloperInterface.restore(interface.snapshot())
        restored_profile = restored.workspace.adaptation.source_reliability_reviews[0]
        self.assertEqual(restored_profile.evidence_ids, (str(supported_evidence.id),))
        self.assertEqual(
            restored.source_reliability_value(
                supported_evidence.source, context="source-review-test"
            ),
            (1, Decimal("0.8"), "context", ("review:field-1",)),
        )
        legacy = interface.snapshot()
        adaptation = legacy["workspace"]["adaptation"]
        self.assertIsInstance(adaptation, dict)
        adaptation.pop("source_reliability_reviews")
        restored_legacy = DeveloperInterface.restore(legacy)
        self.assertEqual(
            restored_legacy.workspace.adaptation.source_reliability_reviews, ()
        )

    def test_source_reliability_review_rejects_mismatched_evidence_source(self) -> None:
        interface = DeveloperInterface()
        proposition = self.support(
            interface, "DEVICE", "IS", "ENABLED", context="source-review-test"
        )
        evidence = interface.inspect(proposition.id).evidence[0]
        with self.assertRaisesRegex(ValueError, "not 'other-source'"):
            interface.record_source_reliability_review(
                "review:mismatch",
                "other-source",
                0.5,
                reviewer="evaluator:one",
                evidence_ids=(evidence.id,),
                context="source-review-test",
            )

    def test_related_rule_replay_is_bounded_on_a_cyclic_rule_component(self) -> None:
        interface = DeveloperInterface()
        context = "cyclic-revision-test"
        self.support(interface, "MIRA", "HAS_KEY", "BRASS_KEY", context=context)
        reasoner = interface.workspace.reasoner
        person = Variable("PERSON")

        def pattern(predicate: str, obj: str) -> TriplePattern:
            return TriplePattern(
                person,
                predicate,
                str(reasoner.entity(obj).id),
                context=context,
                context_is_set=True,
            )

        original = TripleRule(
            "key-opens-gate",
            (pattern("HAS_KEY", "BRASS_KEY"),),
            pattern("CAN_OPEN", "GATE"),
        )
        cycle_open_enter = TripleRule(
            "open-allows-entry",
            (pattern("CAN_OPEN", "GATE"),),
            pattern("CAN_ENTER", "GATE"),
        )
        cycle_enter_open = TripleRule(
            "entry-allows-opening",
            (pattern("CAN_ENTER", "GATE"),),
            pattern("CAN_OPEN", "GATE"),
        )
        for rule in (original, cycle_open_enter, cycle_enter_open):
            interface.register_rule(rule)
        revision = TripleRule(
            "key-opens-gate",
            (pattern("HAS_ACCESS", "GATE"),),
            pattern("CAN_OPEN", "GATE"),
        )

        results = _compare_related_rule_predictions(
            interface,
            original,
            revision,
            context,
            max_conclusions=10,
        )

        self.assertIn("compared 2 transitively predicate-connected rule(s)", results[0])
        self.assertTrue(
            any(
                "open-allows-entry: candidate removes" in item
                and "CAN_ENTER" in item
                and "MIRA" in item
                for item in results
            ),
            results,
        )
        self.assertFalse(any("truncated" in item for item in results), results)

    def test_related_rule_replay_reports_the_twenty_rule_cap(self) -> None:
        interface = DeveloperInterface()
        context = "large-rule-replay-test"
        self.support(interface, "MIRA", "HAS_KEY", "BRASS_KEY", context=context)
        reasoner = interface.workspace.reasoner
        person = Variable("PERSON")

        def pattern(predicate: str, obj: str) -> TriplePattern:
            return TriplePattern(
                person,
                predicate,
                str(reasoner.entity(obj).id),
                context=context,
                context_is_set=True,
            )

        original = TripleRule(
            "key-starts-chain",
            (pattern("HAS_KEY", "BRASS_KEY"),),
            pattern("CHAIN_00", "GATE"),
        )
        interface.register_rule(original)
        for index in range(21):
            interface.register_rule(
                TripleRule(
                    f"chain-{index:02d}",
                    (pattern(f"CHAIN_{index:02d}", "GATE"),),
                    pattern(f"CHAIN_{index + 1:02d}", "GATE"),
                )
            )
        revision = TripleRule(
            original.name,
            (pattern("HAS_ACCESS", "GATE"),),
            pattern("CHAIN_00", "GATE"),
        )

        results = _compare_related_rule_predictions(
            interface,
            original,
            revision,
            context,
            max_conclusions=100,
        )

        self.assertIn("compared 20 transitively predicate-connected rule(s)", results[0])
        self.assertTrue(
            any("truncated by its rule or conclusion budget" in item for item in results),
            results,
        )

    def test_test_d_selects_inference_then_comparison_without_operation_instructions(self) -> None:
        interface = DeveloperInterface()
        reasoner = interface.workspace.reasoner
        context = "test-d"
        first = reasoner.core.create_proposition(
            "IS_A",
            (
                Argument("SUBJECT", reasoner.entity("VORP").id),
                Argument("OBJECT", reasoner.entity("NARU").id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.EVERY,
            context=context,
        )
        second = reasoner.core.create_proposition(
            "IS_A",
            (
                Argument("SUBJECT", reasoner.entity("NARU").id),
                Argument("OBJECT", reasoner.entity("KELD").id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.EVERY,
            context=context,
        )
        for proposition in (first, second):
            interface.add_evidence(
                proposition.id,
                EvidenceStance.SUPPORTS,
                f"dataset:{proposition.id}",
                1.0,
                origin=EvidenceOrigin.DOCUMENT,
            )
        self.support(
            interface, "VORP", "HAS_PROPERTY", "SENSOR", context=context
        )
        self.support(
            interface, "NARU", "HAS_PROPERTY", "SENSOR", context=context
        )
        self.support(
            interface, "VORP", "HAS_PROPERTY", "ALERT", context=context
        )
        positive_alert = reasoner.create_triple(
            reasoner.entity("NARU"),
            "HAS_PROPERTY",
            reasoner.entity("ALERT"),
            context=context,
        )
        negative_alert = reasoner.core.create_proposition(
            positive_alert.predicate,
            positive_alert.arguments,
            polarity=Polarity.NEGATIVE,
            scope=positive_alert.scope,
            quantification=positive_alert.quantification,
            context=positive_alert.context,
        )
        interface.add_evidence(
            negative_alert.id,
            EvidenceStance.SUPPORTS,
            "dataset:naru-not-alert",
            1.0,
            origin=EvidenceOrigin.DOCUMENT,
        )
        goal = reasoner.core.create_proposition(
            "IS_A",
            (
                Argument("SUBJECT", reasoner.entity("VORP").id),
                Argument("OBJECT", reasoner.entity("KELD").id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.EVERY,
            context=context,
        )
        unknown_goal = reasoner.create_triple(
            reasoner.entity("KELD"),
            "HAS_PROPERTY",
            reasoner.entity("ALERT"),
            context=context,
        )
        vorp, naru, keld = (
            str(reasoner.entity(label).id) for label in ("VORP", "NARU", "KELD")
        )
        qualifier = {
            "scope": Scope.KIND,
            "quantification": Quantification.EVERY,
            "polarity": Polarity.POSITIVE,
            "context": context,
            "context_is_set": True,
        }
        interface.register_rule(
            TripleRule(
                "test-d-universal-category-chain",
                (
                    TriplePattern(Variable("MEMBER"), "IS_A", Variable("MIDDLE"), **qualifier),
                    TriplePattern(Variable("MIDDLE"), "IS_A", Variable("CATEGORY"), **qualifier),
                ),
                TriplePattern(Variable("MEMBER"), "IS_A", Variable("CATEGORY"), **qualifier),
                safety=RuleSafety.DEDUCTIVE,
            )
        )

        report = ReasoningController(interface).run(
            ReasoningTask(
                "Assess the supplied relationships and determine what follows.",
                (str(goal.id), str(unknown_goal.id)),
                context,
                focus_referents=(
                    str(reasoner.entity("VORP").id),
                    str(reasoner.entity("NARU").id),
                ),
            )
        )

        self.assertEqual(report.status, ReasoningStatus.UNRESOLVED)
        self.assertEqual(report.stop_reason, StopReason.NO_APPLICABLE_OPERATION)
        self.assertEqual(report.goals[0].assessment, PropositionAssessment.INFERRED)
        self.assertEqual(
            report.goals[1].assessment,
            PropositionAssessment.UNKNOWN,
        )
        self.assertEqual(
            [step.operation for step in report.steps],
            ["apply_context_scoped_rules", "compare_direct_evidence"],
        )
        self.assertTrue(all(step.made_progress for step in report.steps))
        self.assertEqual(len(report.selection_records), len(report.steps) + 1)
        self.assertEqual(
            [item.selected_operation for item in report.selection_records[:-1]],
            [step.operation for step in report.steps],
        )
        self.assertEqual(
            report.adequacy.status,
            ReasoningAdequacyStatus.UNRESOLVED_EVIDENCE,
        )
        self.assertTrue(reasoner.core.derivations_for(goal.id))
        self.assertEqual(len(reasoner.core.evidence_for(goal.id)), 0)
        self.assertEqual(reasoner.core.evidence_for(unknown_goal.id), ())
        self.assertEqual(reasoner.core.derivations_for(unknown_goal.id), ())
        self.assertEqual(len(report.contrasts), 1)
        contrast = report.contrasts[0]
        self.assertEqual(
            (contrast.positive_subject_label, contrast.negative_subject_label),
            ("VORP", "NARU"),
        )
        self.assertIn("(VORP HAS_PROPERTY SENSOR)", contrast.shared_propositions)
        self.assertEqual({first.subject, second.subject}, {vorp, naru})
        self.assertEqual(goal.object, keld)
        saved_run = interface.reasoning_task(report.task_id)["runs"][0]
        self.assertEqual(len(saved_run["selection_records"]), len(report.selection_records))
        self.assertEqual(
            saved_run["selection_records"][0]["selected_operation"],
            "apply_context_scoped_rules",
        )
        self.assertEqual(saved_run["adequacy"]["status"], "UNRESOLVED_EVIDENCE")

    def test_controller_discovers_candidate_rule_without_asserting_prediction(self) -> None:
        interface = DeveloperInterface()
        context = "induction-task"
        reasoner = interface.workspace.reasoner
        for subject in ("SEDAN", "TRUCK"):
            self.support(interface, subject, "IS_A", "VEHICLE", context=context)
            self.support(
                interface, subject, "HAS_PROPERTY", "WHEELS", context=context
            )
        self.support(interface, "VAN", "IS_A", "VEHICLE", context=context)
        goal = reasoner.create_triple(
            reasoner.entity("VAN"),
            "HAS_PROPERTY",
            reasoner.entity("WHEELS"),
            context=context,
        )
        initial_rule_count = len(interface.rules())

        report = ReasoningController(interface).run(
            ReasoningTask(
                "Check whether repeated examples suggest the missing property.",
                (str(goal.id),),
                context,
            )
        )

        self.assertEqual(report.status, ReasoningStatus.UNRESOLVED)
        self.assertEqual(
            [step.operation for step in report.steps],
            ["discover_candidate_rules"],
        )
        self.assertTrue(report.discovered_rules)
        candidate = next(
            item
            for item in report.discovered_rules
            if "IS_A VEHICLE" in item.rule_text
            and "HAS_PROPERTY WHEELS" in item.rule_text
        )
        self.assertIn(
            'context="induction-task" (VAN HAS_PROPERTY WHEELS)',
            candidate.predictions,
        )
        self.assertEqual(candidate.status, "SUPPORTED")
        self.assertEqual(len(interface.rules()), initial_rule_count)
        self.assertEqual(reasoner.core.assessment_for(goal.id), PropositionAssessment.UNKNOWN)
        self.assertEqual(reasoner.core.evidence_for(goal.id), ())
        self.assertEqual(reasoner.core.derivations_for(goal.id), ())


if __name__ == "__main__":
    unittest.main()
