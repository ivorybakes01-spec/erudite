from __future__ import annotations

import unittest

from eru.dev import (
    CBitInput,
    CapabilityStatus,
    DecisionAssessment,
    DeveloperInterface,
    MotivationKind,
)
from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.semantic_core import PropositionAssessment


class SelfReasoningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api = DeveloperInterface()
        self.claim, self.evidence = self.api.assert_cbit(
            CBitInput("ERU", "CAN", "EXPLAIN_PROOFS", context="runtime"),
            source="test:capability",
        )
        self.eru = self.claim.subject
        self.api.create_goal(
            "explain-claim",
            self._goal_pattern(),
            context="runtime",
            priority=3,
            description="Explain a claim",
        )

    @staticmethod
    def _goal_pattern():
        from eru.knowledge.core.planning import PlanningPattern

        return PlanningPattern("CAN", (("SUBJECT", "ERU"), ("OBJECT", "EXPLAIN_PROOFS")))

    def test_introspection_returns_explanation_and_conservative_evaluation(self) -> None:
        explanation, evaluation = self.api.introspect_proposition(self.claim.id)

        self.assertTrue(explanation.steps)
        self.assertTrue(evaluation.follows)
        self.assertEqual(evaluation.assessment, PropositionAssessment.SUPPORTED)

    def test_self_model_is_candidate_and_context_scoped(self) -> None:
        entry = self.api.record_self_model_candidate(
            self.eru,
            "reasoning_style",
            "I can explain directly supported claims.",
            source="self-review",
            evidence_ids=(str(self.evidence.id),),
            context="runtime",
        )
        hypothesis = self.api.workspace.hypotheses.get(entry.hypothesis_id)

        self.assertEqual(hypothesis.status, HypothesisStatus.CANDIDATE)
        self.assertEqual(self.api.self_model(context="runtime"), (entry,))
        self.assertEqual(self.api.self_model(context="other"), ())

    def test_capability_assessment_includes_limits_and_source(self) -> None:
        record = self.api.assess_capability(
            "proof explanation",
            CapabilityStatus.PARTIAL,
            limitations=("requires stored evidence or derivations",),
            source="test review",
            evidence_ids=(str(self.evidence.id),),
            context="runtime",
        )

        self.assertEqual(self.api.capability_assessments(context="runtime"), (record,))
        self.assertEqual(record.status, CapabilityStatus.PARTIAL)

    def test_motivation_and_decision_reflection_are_attributed_records(self) -> None:
        motivation = self.api.record_motivation(
            "decision-17",
            "explain-claim",
            ("improve inspectability",),
            source="review",
            evidence_ids=(str(self.evidence.id),),
            context="runtime",
        )
        reflection = self.api.evaluate_own_decision(
            "decision-17",
            DecisionAssessment.EFFECTIVE,
            "The explanation exposed its source.",
            source="review",
            evidence_ids=(str(self.evidence.id),),
            context="runtime",
        )

        self.assertIn(motivation, self.api.workspace.self_reasoning.motivations)
        self.assertIn(
            reflection, self.api.workspace.self_reasoning.decision_reflections
        )
        with self.assertRaises(KeyError):
            self.api.record_motivation(
                "decision-18",
                "not-a-goal",
                ("unknown goal",),
                source="review",
            )

    def test_belief_revisions_are_candidates_and_do_not_rewrite_old_claim(self) -> None:
        revision = self.api.revise_belief(
            self.claim.id,
            "The capability is limited to proof traces already in the workspace.",
            "The earlier description implied broader coverage.",
            source="human review",
            evidence_ids=(str(self.evidence.id),),
            context="runtime",
        )
        hypothesis = self.api.workspace.hypotheses.get(revision.hypothesis_id)

        self.assertEqual(hypothesis.target_kind, "BELIEF_REVISION")
        self.assertEqual(hypothesis.status, HypothesisStatus.CANDIDATE)
        self.assertEqual(self.api.inspect(self.claim.id).assessment, PropositionAssessment.SUPPORTED)

    def test_self_reflection_report_explains_decision_and_belief_revision_state(self) -> None:
        self.api.record_motivation(
            "decision-17",
            "explain-claim",
            ("improve inspectability",),
            source="review",
            evidence_ids=(str(self.evidence.id),),
            context="runtime",
        )
        self.api.evaluate_own_decision(
            "decision-17",
            DecisionAssessment.EFFECTIVE,
            "The explanation exposed its source.",
            source="review",
            evidence_ids=(str(self.evidence.id),),
            context="runtime",
        )
        revision = self.api.revise_belief(
            self.claim.id,
            "This capability is limited to registered proofs.",
            "The previous interpretation overstated coverage.",
            source="self-review",
            evidence_ids=(str(self.evidence.id),),
            context="runtime",
        )
        affective_motivation = self.api.record_motivation_state(
            self.eru,
            MotivationKind.AVERSION,
            "unreviewed changes",
            ("they can break saved reasoning",),
            source="explicit reflection",
            evidence_ids=(str(self.evidence.id),),
            context="runtime",
        )

        report = self.api.self_reflection_report(
            context="runtime",
            subject_id=self.eru,
            decision_id="decision-17",
            previous_proposition_id=self.claim.id,
        )

        self.assertEqual(len(report.motivations), 1)
        self.assertEqual(len(report.decision_reflections), 1)
        self.assertEqual(len(report.belief_revisions), 1)
        self.assertEqual(
            report.belief_revisions[0].candidate.id,
            revision.id,
        )
        self.assertEqual(
            report.belief_revisions[0].status,
            HypothesisStatus.CANDIDATE,
        )
        self.assertEqual(
            report.current_proposition_assessment,
            PropositionAssessment.SUPPORTED,
        )
        self.assertEqual(
            report.affective_motivations,
            (affective_motivation,),
        )
        self.assertIn("does not infer a motive", report.basis_note)

    def test_self_model_revision_uses_distinct_candidate_kind(self) -> None:
        revision = self.api.revise_self_model(
            self.claim.id,
            "I can explain only the currently registered semantic claims.",
            "The previous self-description was too broad.",
            source="self-review",
            context="runtime",
        )

        self.assertEqual(
            self.api.workspace.hypotheses.get(revision.hypothesis_id).target_kind,
            "SELF_BELIEF_REVISION",
        )

    def test_workspace_snapshot_round_trip_and_legacy_restore(self) -> None:
        self.api.record_self_model_candidate(
            self.eru, "style", "cautious", source="review",
            evidence_ids=(str(self.evidence.id),), context="runtime",
        )
        self.api.assess_capability(
            "explanation", CapabilityStatus.AVAILABLE, source="test"
        )
        restored = DeveloperInterface.restore(self.api.snapshot())

        self.assertEqual(
            restored.workspace.self_reasoning.to_dict(),
            self.api.workspace.self_reasoning.to_dict(),
        )
        old_snapshot = dict(self.api.snapshot())
        old_snapshot["version"] = 4
        old_workspace = dict(old_snapshot["workspace"])
        old_workspace["version"] = 4
        old_workspace.pop("self_reasoning")
        old_snapshot["workspace"] = old_workspace
        self.assertEqual(
            DeveloperInterface.restore(old_snapshot).workspace.self_reasoning.self_model(
                context="runtime"
            ),
            (),
        )

    def test_restore_rejects_dangling_evidence(self) -> None:
        self.api.assess_capability(
            "explanation", CapabilityStatus.AVAILABLE,
            source="review", evidence_ids=(str(self.evidence.id),),
        )
        snapshot = self.api.snapshot()
        workspace = dict(snapshot["workspace"])
        self_state = dict(workspace["self_reasoning"])
        capability = dict(self_state["capabilities"][0])
        capability["evidence_ids"] = ["missing-evidence"]
        self_state["capabilities"] = [capability]
        workspace["self_reasoning"] = self_state
        snapshot["workspace"] = workspace

        with self.assertRaisesRegex(ValueError, "unknown evidence"):
            DeveloperInterface.restore(snapshot)

    def test_restore_rejects_dangling_motivation_goal(self) -> None:
        self.api.record_motivation(
            "decision-17", "explain-claim", ("improve inspectability",),
            source="review", context="runtime",
        )
        snapshot = self.api.snapshot()
        snapshot["goals"] = {
            "format": "eru.goal-agenda",
            "version": 1,
            "goals": [],
        }

        with self.assertRaisesRegex(ValueError, "unknown goal"):
            DeveloperInterface.restore(snapshot)


if __name__ == "__main__":
    unittest.main()
