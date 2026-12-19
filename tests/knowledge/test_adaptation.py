from __future__ import annotations

import unittest
from decimal import Decimal

from eru.dev import CBitInput, DeveloperInterface, EvidenceOrigin
from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.semantic_core import (
    EvidenceStance,
    PropositionAssessment,
)


class AdaptationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api = DeveloperInterface()

    def asserted(self, subject: str, predicate: str, obj: str, *, context: str | None = None):
        return self.api.assert_cbit(
            CBitInput(subject, predicate, obj, context=context),
            source=f"review:{subject}:{predicate}:{obj}",
            origin=EvidenceOrigin.HUMAN_REVIEW,
        )

    def test_feedback_challenges_wrong_claim_and_supports_explicit_correction(self) -> None:
        wrong, _ = self.asserted("MIRA", "OWNS", "BOAT")
        corrected, _ = self.asserted("MIRA", "OWNS", "KAYAK")

        result = self.api.record_feedback(
            wrong.id,
            corrected.id,
            source="reviewer-1",
            notes="The source identifies the kayak, not a boat.",
        )

        self.assertEqual(self.api.inspect(wrong.id).assessment, PropositionAssessment.CONFLICTING)
        self.assertEqual(self.api.inspect(corrected.id).assessment, PropositionAssessment.SUPPORTED)
        self.assertEqual(result.challenging_evidence_id, str(
            self.api.inspect(wrong.id).evidence[-1].id
        ))
        self.assertEqual(
            self.api.inspect(wrong.id).evidence[-1].origin,
            EvidenceOrigin.HUMAN_REVIEW,
        )
        self.assertEqual(len(self.api.workspace.adaptation.feedback), 1)

    def test_feedback_without_answer_marks_claim_challenged_only(self) -> None:
        wrong = self.api.observe(CBitInput("MIRA", "OWNS", "BOAT")).cbit

        self.api.record_feedback(
            wrong.id,
            None,
            source="reviewer-1",
            notes="Unsupported by the cited source.",
        )

        self.assertEqual(self.api.inspect(wrong.id).assessment, PropositionAssessment.CHALLENGED)
        self.assertEqual(self.api.inspect(wrong.id).evidence[-1].stance, EvidenceStance.CHALLENGES)

    def test_outcome_learning_is_context_scoped_and_reward_bounded(self) -> None:
        self.api.record_decision_outcome("d1", "lab", "measure", 1, source="review")
        self.api.record_decision_outcome("d2", "lab", "guess", -0.5, source="review")
        self.api.record_decision_outcome("d3", "field", "guess", 1, source="review")

        self.assertEqual(self.api.recommend_action(context="lab").action, "measure")
        self.assertEqual(
            {item.action for item in self.api.action_values(context="lab")},
            {"measure", "guess"},
        )
        with self.assertRaisesRegex(ValueError, "between -1 and 1"):
            self.api.record_decision_outcome("bad", "lab", "measure", 2, source="review")
        with self.assertRaisesRegex(ValueError, "already recorded"):
            self.api.record_decision_outcome("d1", "lab", "guess", 1, source="review")

    def test_reasoning_feedback_is_exact_first_and_generalizes_after_three_reviews(self) -> None:
        ledger = self.api.workspace.adaptation
        for index in range(3):
            self.api.record_decision_outcome(
                f"same-rule-{index}",
                "duplicate-lab",
                "reasoning-rule:repeated-rule",
                1,
                source="human review",
                strategy="relationship-chain",
            )
        self.assertEqual(
            ledger.reasoning_feedback_value(
                context="duplicate-lab",
                action="reasoning-rule:unseen-rule",
                strategy="relationship-chain",
            ),
            (0, Decimal(0), "none"),
        )

        for index, reward in enumerate((0.5, 1, -0.5), start=1):
            self.api.record_decision_outcome(
                f"strategy-{index}",
                "lab",
                f"reasoning-rule:rule-{index}",
                reward,
                source="human review",
                notes=f"Review {index}",
                strategy="relationship-chain",
            )

        count, score, scope = ledger.reasoning_feedback_value(
            context="lab",
            action="reasoning-rule:unseen-rule",
            strategy="relationship-chain",
        )
        self.assertEqual((count, scope), (3, "strategy"))
        self.assertEqual(score, Decimal(1) / Decimal(3))
        self.api.record_decision_outcome(
            "exact-negative",
            "lab",
            "reasoning-rule:unseen-rule",
            -1,
            source="human review",
            strategy="relationship-chain",
        )
        self.assertEqual(
            ledger.reasoning_feedback_value(
                context="lab",
                action="reasoning-rule:unseen-rule",
                strategy="relationship-chain",
            ),
            (1, -1, "exact rule"),
        )

    def test_experience_outcomes_round_trip_and_recommendation_is_derived(self) -> None:
        self.api.record_decision_outcome(
            "d1", "game-1", "wait", 0.25, source="outcome log",
            notes="The wait action was useful.", strategy="planning",
        )
        self.api.record_decision_outcome("d2", "game-1", "move", 0.75, source="outcome log")

        restored = DeveloperInterface.restore(self.api.snapshot())

        self.assertEqual(restored.recommend_action(context="game-1").action, "move")
        self.assertEqual(restored.workspace.adaptation.outcomes,
                         self.api.workspace.adaptation.outcomes)

    def test_rule_learning_requires_repeated_supported_examples_and_never_installs_rule(self) -> None:
        first_premise, _ = self.asserted("MIRA", "HAS_KEY", "BRASS_KEY")
        first_result, _ = self.asserted("MIRA", "CAN_OPEN", "GATE_A")
        first = self.api.learn_rule_candidate(
            (first_premise.id,), first_result.id
        )
        self.assertIsNone(first)

        second_premise, _ = self.asserted("NOOR", "HAS_KEY", "IRON_KEY")
        second_result, _ = self.asserted("NOOR", "CAN_OPEN", "GATE_B")
        candidate = self.api.learn_rule_candidate(
            (second_premise.id,), second_result.id
        )

        self.assertIsNotNone(candidate)
        self.assertEqual(len(candidate.demonstrations), 2)
        hypothesis = next(
            item for item in self.api.workspace.hypotheses.all()
            if item.target_kind == "LEARNED_RULE"
        )
        self.assertEqual(hypothesis.status, HypothesisStatus.CANDIDATE)
        self.assertEqual(self.api.rules(), ())

    def test_rule_learning_rejects_unsupported_and_cross_context_examples(self) -> None:
        unsupported = self.api.observe(CBitInput("MIRA", "HAS_KEY", "KEY")).cbit
        result, _ = self.asserted("MIRA", "CAN_OPEN", "GATE")
        with self.assertRaisesRegex(ValueError, "directly supported"):
            self.api.learn_rule_candidate((unsupported.id,), result.id)

        premise, _ = self.asserted("MIRA", "HAS_KEY", "KEY", context="one")
        conclusion, _ = self.asserted("MIRA", "CAN_OPEN", "GATE", context="two")
        with self.assertRaisesRegex(ValueError, "cannot mix contexts"):
            self.api.learn_rule_candidate((premise.id,), conclusion.id)

    def test_error_analysis_and_gaps_recommend_review_without_changing_facts(self) -> None:
        unsupported = self.api.observe(CBitInput("MIRA", "OWNS", "BOAT")).cbit
        analysis = self.api.analyze_error(unsupported.id)
        gaps = self.api.learning_gaps()

        self.assertFalse(analysis.follows)
        self.assertTrue(any("UNKNOWN" in cause for cause in analysis.causes))
        self.assertTrue(any(gap.target_id == str(unsupported.id) for gap in gaps))
        self.assertEqual(self.api.inspect(unsupported.id).assessment, PropositionAssessment.UNKNOWN)

    def test_transfer_is_candidate_only_and_workspace_v1_restore_is_backward_compatible(self) -> None:
        source, _ = self.asserted("MIRA", "LIKES", "TEA", context="home")

        candidate = self.api.propose_transfer(source.id, target_context="work")

        self.assertEqual(candidate.target_kind, "KNOWLEDGE_TRANSFER")
        self.assertEqual(candidate.status, HypothesisStatus.CANDIDATE)
        self.assertEqual(
            sum(item.predicate == "LIKES" and item.context == "work"
                for item in self.api.workspace.reasoner.core.propositions()),
            0,
        )
        snapshot = self.api.snapshot()
        workspace = snapshot["workspace"]
        workspace["version"] = 1
        workspace.pop("adaptation")
        restored = DeveloperInterface.restore(snapshot)
        self.assertEqual(restored.workspace.adaptation.outcomes, ())


if __name__ == "__main__":
    unittest.main()
