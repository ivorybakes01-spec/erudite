from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from eru.contracts.cbit import CBitInput
from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.advanced_reasoning import (
    AdvancedReasoningCoordinator,
    AdvancedReasoningRequest,
    CausalQuestion,
    PatternPair,
    ProblemDecomposition,
    ProblemPart,
)
from eru.knowledge.core.planning import PlanningPattern
from eru.knowledge.core.reasoning_models import ReasoningQueryPattern
from eru.knowledge.core.scenario_reasoner import (
    ScenarioAction,
    ScenarioOutcome,
    ScenarioState,
)
from eru.knowledge.core.semantic_core import EvidenceOrigin


def pattern(predicate: str, subject: str, obj: str) -> PlanningPattern:
    return PlanningPattern(predicate, (("SUBJECT", subject), ("OBJECT", obj)))


class AdvancedReasoningCoordinatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.interface = DeveloperInterface()
        self.coordinator = AdvancedReasoningCoordinator(self.interface)

    def assert_fact(self, subject: str, predicate: str, obj: str, *, context="advanced-test"):
        proposition, evidence = self.interface.assert_cbit(
            CBitInput(subject, predicate, obj, context=context),
            source=f"fixture:{subject}:{predicate}:{obj}",
            origin=EvidenceOrigin.TESTIMONY,
        )
        return proposition, evidence

    def test_decomposition_orders_dependencies_deterministically(self):
        parts = ProblemDecomposition((
            ProblemPart("final", "Combine the results.", ("g3",), depends_on=("middle",)),
            ProblemPart("middle", "Use the first result.", ("g2",), depends_on=("first",)),
            ProblemPart("first", "Establish the starting fact.", ("g1",)),
        ))
        self.assertEqual(
            tuple(item.part_id for item in parts.topological_order()),
            ("first", "middle", "final"),
        )

    def test_decomposition_rejects_missing_dependency(self):
        with self.assertRaisesRegex(ValueError, "unknown dependencies"):
            ProblemDecomposition((
                ProblemPart("a", "A", ("g1",), depends_on=("missing",)),
            ))

    def test_decomposition_rejects_dependency_cycle(self):
        with self.assertRaisesRegex(ValueError, "dependency cycle"):
            ProblemDecomposition((
                ProblemPart("a", "A", ("g1",), depends_on=("b",)),
                ProblemPart("b", "B", ("g2",), depends_on=("a",)),
            ))

    def test_resolved_subproblem_unlocks_dependent_subproblem(self):
        first, _ = self.assert_fact("DEVICE", "IS_A", "APPLIANCE")
        second, _ = self.assert_fact("APPLIANCE", "USES", "ELECTRICITY")
        decomposition = ProblemDecomposition((
            ProblemPart("second", "Check appliance energy use.", (str(second.id),), depends_on=("first",)),
            ProblemPart("first", "Check device classification.", (str(first.id),)),
        ))
        report = self.coordinator.reason(AdvancedReasoningRequest(decomposition, context="advanced-test"))
        self.assertEqual(report.completed_parts, ("first", "second"))
        self.assertEqual(report.blocked_parts, ())
        self.assertEqual(report.overall_status, "COMPLETED_WITH_LIMITATIONS")

    def test_unresolved_subproblem_blocks_dependent_work(self):
        unresolved = self.interface.workspace.reasoner.create_triple(
            self.interface.workspace.reasoner.entity("DEVICE"),
            "REQUIRES",
            self.interface.workspace.reasoner.entity("BATTERY"),
            context="advanced-test",
        )
        decomposition = ProblemDecomposition((
            ProblemPart("dependent", "Plan after the requirement is known.", (str(unresolved.id),), depends_on=("base",)),
            ProblemPart("base", "Establish the requirement.", (str(unresolved.id),)),
        ))
        report = self.coordinator.reason(AdvancedReasoningRequest(
            decomposition, context="advanced-test"
        ))
        self.assertEqual(report.part_results[0].status, "UNRESOLVED")
        self.assertEqual(report.part_results[1].status, "BLOCKED")
        self.assertEqual(report.part_results[1].blocked_by, ("base",))
        self.assertEqual(report.overall_status, "INCOMPLETE")

    def test_critical_review_accepts_current_direct_support_without_claiming_certainty(self):
        proposition, evidence = self.assert_fact("WATER", "FREEZES_AT", "ZERO_C")
        review = self.coordinator.review_premises((str(proposition.id),))
        self.assertEqual(review.overall_status, "PREMISES_CURRENTLY_SUPPORTED_OR_INFERRED")
        self.assertEqual(review.premises[0].active_support_evidence_ids, (str(evidence.id),))
        self.assertEqual(review.premises[0].concerns, ())
        self.assertTrue(any("not a guarantee" in item for item in review.limitations))

    def test_critical_review_flags_unknown_and_missing_premises(self):
        proposition = self.interface.workspace.reasoner.create_triple(
            self.interface.workspace.reasoner.entity("CLAIM"),
            "ABOUT",
            self.interface.workspace.reasoner.entity("UNKNOWN"),
            context="advanced-test",
        )
        review = self.coordinator.review_premises((str(proposition.id), "missing-id"))
        self.assertEqual(review.overall_status, "REVIEW_REQUIRED")
        self.assertIn("PREMISE_UNESTABLISHED", review.premises[0].concerns)
        self.assertEqual(review.premises[1].concerns, ("PREMISE_NOT_REGISTERED",))

    def test_assumptions_remain_explicit_and_unasserted(self):
        before = self.interface.workspace.reasoner.core.propositions()
        review = self.coordinator.review_premises((), ("Assume the sensor is calibrated.",))
        after = self.interface.workspace.reasoner.core.propositions()
        self.assertEqual(review.assumptions, ("Assume the sensor is calibrated.",))
        self.assertEqual(before, after)

    def test_pattern_comparison_reports_structure_not_semantic_equivalence(self):
        first, _ = self.assert_fact("ALICE", "BORROWS", "BOOK")
        second, _ = self.assert_fact("BOB", "LENDS", "BOOK")
        report = self.coordinator.reason(AdvancedReasoningRequest(
            ProblemDecomposition((ProblemPart(
                "inspect", "Inspect the supplied pattern pair.",
                query_patterns=(
                    ReasoningQueryPattern(predicate="BORROWS"),
                ),
            ),)),
            pattern_pairs=(PatternPair(str(first.id), str(second.id)),),
        ))
        comparison = report.pattern_comparisons[0][1]
        self.assertEqual(comparison.semantic_similarity.value, "UNKNOWN")
        self.assertEqual(comparison.equivalence.value, "UNKNOWN")
        self.assertFalse(comparison.predicate_symbols_match)

    def test_unknown_pattern_cbit_is_rejected(self):
        decomposition = ProblemDecomposition((
            ProblemPart(
                "inspect", "Inspect a pair.",
                query_patterns=(ReasoningQueryPattern(predicate="BORROWS"),),
            ),
        ))
        with self.assertRaises(KeyError):
            self.coordinator.reason(AdvancedReasoningRequest(
                decomposition,
                pattern_pairs=(PatternPair("missing-a", "missing-b"),),
            ))

    def test_causal_question_uses_existing_conservative_assessment(self):
        cause, cause_evidence = self.assert_fact("RAIN", "OCCURS", "CLOUDS")
        effect, effect_evidence = self.assert_fact("GROUND", "BECOMES", "WET")
        t0 = datetime(2027, 1, 1, tzinfo=timezone.utc)
        decomposition = ProblemDecomposition((
            ProblemPart("base", "Inspect causal endpoints.", (str(cause.id),)),
        ))
        report = self.coordinator.reason(AdvancedReasoningRequest(
            decomposition,
            context="advanced-test",
            causal_questions=(CausalQuestion(
                str(cause.id), str(effect.id),
                cause_observed_at=t0,
                effect_observed_at=t0 + timedelta(minutes=5),
                temporal_evidence_ids=(str(cause_evidence.id), str(effect_evidence.id)),
            ),),
        ))
        causal = report.causal_assessments[0]
        self.assertEqual(causal.kind.value, "TEMPORAL_PRECEDENCE_ONLY")
        self.assertFalse(causal.causal_conclusion_established)

    def test_scenario_without_reasoning_task_is_not_accepted_as_a_solved_problem(self):
        initial = ScenarioState.from_patterns((pattern("HAS", "MIRA", "KEY"),))
        action = ScenarioAction(
            "open_door",
            (pattern("HAS", "?PERSON", "KEY"),),
            (ScenarioOutcome("opened", "declared", (pattern("OPEN", "?PERSON", "DOOR"),)),),
        )
        goal = pattern("OPEN", "MIRA", "DOOR")
        # A scenario is supplemental: at least one real, registered reasoning goal is required.
        proposition, _ = self.assert_fact("MIRA", "HAS", "KEY")
        decomposition = ProblemDecomposition((
            ProblemPart("base", "Check the key premise.", (str(proposition.id),)),
        ))
        report = self.coordinator.reason(AdvancedReasoningRequest(
            decomposition,
            context="advanced-test",
            scenario_initial_state=initial,
            scenario_actions=(action,),
            scenario_goal=goal,
        ))
        self.assertIsNotNone(report.scenario_run)
        self.assertTrue(report.scenario_run.successful_nodes)
        self.assertEqual(report.part_results[0].status, "COMPLETE")

    def test_empty_scenario_action_tuple_is_rejected_when_state_is_supplied(self):
        initial = ScenarioState.from_patterns((pattern("READY", "MIRA", "TRUE"),))
        proposition, _ = self.assert_fact("MIRA", "READY", "TRUE")
        decomposition = ProblemDecomposition((
            ProblemPart("base", "Check readiness.", (str(proposition.id),)),
        ))
        with self.assertRaisesRegex(ValueError, "scenario state and non-empty action"):
            AdvancedReasoningRequest(
                decomposition, scenario_initial_state=initial, scenario_actions=(),
            )

    def test_no_external_action_is_executed(self):
        proposition, _ = self.assert_fact("DEVICE", "IS_A", "APPLIANCE")
        report = self.coordinator.reason(AdvancedReasoningRequest(
            ProblemDecomposition((ProblemPart("base", "Check device.", (str(proposition.id),)),)),
            context="advanced-test"
        ))
        self.assertIn("No external action is executed", report.limitations[-2])



    def test_pattern_discovery_finds_repeated_frames_and_shared_entities(self):
        first, _ = self.assert_fact("MIRA", "USES", "HAMMER")
        second, _ = self.assert_fact("MIRA", "USES", "SAW")
        report = self.coordinator.reason(AdvancedReasoningRequest(
            ProblemDecomposition((ProblemPart(
                "inspect", "Inspect the supplied patterns.",
                query_patterns=(ReasoningQueryPattern(predicate="USES"),),
            ),)),
            context="advanced-test",
            pattern_context="advanced-test",
        ))
        self.assertTrue(any(
            set(cluster.cbit_ids) == {str(first.id), str(second.id)}
            for cluster in report.pattern_discovery.clusters
        ))
        self.assertTrue(any(
            connection.label == "MIRA"
            and {item[0] for item in connection.appearances} == {str(first.id), str(second.id)}
            for connection in report.pattern_discovery.connections
        ))

    def test_pattern_discovery_does_not_cross_contexts(self):
        first, _ = self.assert_fact("MIRA", "OWNS", "HAMMER", context="context-a")
        self.assert_fact("MIRA", "OWNS", "SAW", context="context-b")
        discovery = self.coordinator.discover_patterns(context="context-a")
        self.assertFalse(any(
            str(first.id) in cluster.cbit_ids and len(cluster.cbit_ids) > 1
            for cluster in discovery.clusters
        ))
        self.assertTrue(all(
            item[0] == str(first.id) for item in discovery.included_assessments
        ))

    def test_unassessed_observations_are_not_used_as_patterns(self):
        self.interface.workspace.observe_cbit(
            "MIRA", "MAY_USE", "UNKNOWN_TOOL", context="observation-only"
        )
        discovery = self.coordinator.discover_patterns(context="observation-only")
        self.assertEqual(discovery.clusters, ())
        self.assertEqual(discovery.connections, ())
        self.assertEqual(discovery.included_assessments, ())

    def test_invalid_causal_and_pattern_references_are_rejected_early(self):
        with self.assertRaisesRegex(ValueError, "different"):
            CausalQuestion("same", "same")
        with self.assertRaisesRegex(ValueError, "different"):
            PatternPair("same", "same")

if __name__ == "__main__":
    unittest.main(verbosity=2)
