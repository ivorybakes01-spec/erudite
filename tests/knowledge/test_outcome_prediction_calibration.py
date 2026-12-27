"""Tests for review-gated outcome prediction calibration."""
from __future__ import annotations

import unittest

from eru.knowledge.core.outcome_valuation import (
    CriterionPredictionError,
    OutcomePredictionError,
    ValuationPredictionStatus,
    ValueJudgment,
)
from eru.knowledge.core.outcome_prediction_calibration import (
    CalibrationProposalStatus,
    CalibrationScope,
    OutcomePredictionCalibration,
)


class OutcomePredictionCalibrationTests(unittest.TestCase):
    def setUp(self):
        self.scope = CalibrationScope("toy-world", "reach-door", "goal-policy-v1", "progress")

    def error(self, number: int, value: float, *, status=None):
        status = status or (
            ValuationPredictionStatus.POSITIVE_SURPRISE if value > 0
            else ValuationPredictionStatus.NEGATIVE_SURPRISE if value < 0
            else ValuationPredictionStatus.MATCH
        )
        predicted = 0.2
        observed = predicted + value
        criterion = CriterionPredictionError(
            "progress",
            ValueJudgment.NEUTRAL,
            ValueJudgment.FAVORABLE if value > 0 else ValueJudgment.UNFAVORABLE,
            predicted,
            observed,
            value,
            status,
        )
        return OutcomePredictionError(
            "goal-policy-v1", f"pred-{number}", f"obs-{number}",
            f"action-{number}", "toy-world", "reach-door",
            (criterion,), status, value, 1.0, True,
            "test prediction comparison",
        )

    def record(self, ledger, values=(0.2, 0.3, 0.4)):
        recorded = []
        for index, value in enumerate(values):
            recorded.extend(ledger.record_prediction_error(
                self.error(index, value),
                evidence_ids=(f"evidence:{index}",),
                source="controlled-test",
            ))
        return tuple(recorded)

    def test_insufficient_samples_do_not_produce_a_proposal(self):
        ledger = OutcomePredictionCalibration()
        self.record(ledger, (0.2, 0.3))
        analysis = ledger.analyze(self.scope)
        self.assertFalse(analysis.eligible)
        self.assertEqual(analysis.sample_count, 2)
        with self.assertRaisesRegex(ValueError, "Insufficient samples"):
            ledger.propose_adjustment(self.scope, rationale="not enough trials")

    def test_consistent_repeated_bias_produces_pending_median_proposal(self):
        ledger = OutcomePredictionCalibration()
        self.record(ledger, (0.2, 0.3, 0.9, 0.4))
        analysis = ledger.analyze(self.scope)
        self.assertTrue(analysis.eligible)
        self.assertEqual(analysis.direction, 1)
        self.assertAlmostEqual(analysis.median_error, 0.35)
        self.assertAlmostEqual(analysis.consistency_ratio, 1.0)
        proposal = ledger.propose_adjustment(self.scope, rationale="repeated underprediction")
        self.assertEqual(proposal.status, CalibrationProposalStatus.PENDING)
        self.assertAlmostEqual(proposal.proposed_offset, 0.35)
        self.assertIsNone(ledger.adjustment_for(self.scope))

    def test_no_calibration_is_applied_before_approval(self):
        ledger = OutcomePredictionCalibration()
        self.record(ledger)
        proposal = ledger.propose_adjustment(self.scope, rationale="bias")
        self.assertEqual(ledger.calibrate_prediction(self.scope, 0.5), 0.5)
        self.assertEqual(proposal.status, CalibrationProposalStatus.PENDING)

    def test_approval_applies_separate_estimate_offset_and_audit(self):
        ledger = OutcomePredictionCalibration()
        self.record(ledger, (0.2, 0.3, 0.4))
        proposal = ledger.propose_adjustment(self.scope, rationale="repeated low estimate")
        adjustment = ledger.approve(
            proposal.id, reviewer="human-reviewer", rationale="reviewed evidence"
        )
        self.assertAlmostEqual(adjustment.offset, 0.3)
        self.assertEqual(adjustment.version, 1)
        self.assertEqual(ledger.calibrate_prediction(self.scope, 0.5), 0.8)
        self.assertEqual(ledger.proposals()[0].status, CalibrationProposalStatus.APPROVED)
        self.assertEqual(ledger.audit_history()[0].event, "APPROVED")
        self.assertEqual(ledger.audit_history()[0].reviewer, "human-reviewer")

    def test_negative_bias_proposes_negative_offset(self):
        ledger = OutcomePredictionCalibration()
        self.record(ledger, (-0.2, -0.3, -0.4))
        proposal = ledger.propose_adjustment(self.scope, rationale="repeated overprediction")
        self.assertAlmostEqual(proposal.proposed_offset, -0.3)
        approved = ledger.approve(proposal.id, reviewer="reviewer", rationale="confirmed")
        self.assertAlmostEqual(ledger.calibrate_prediction(self.scope, 0.8), 0.5)

    def test_mixed_or_conflicting_errors_block_proposal(self):
        ledger = OutcomePredictionCalibration()
        self.record(ledger, (0.2, -0.3, 0.0))
        analysis = ledger.analyze(self.scope)
        self.assertFalse(analysis.eligible)
        self.assertEqual(analysis.direction, 0)
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            ledger.propose_adjustment(self.scope, rationale="unstable")

    def test_unknown_and_mixed_criteria_are_not_recorded(self):
        ledger = OutcomePredictionCalibration()
        unknown = self.error(
            1, 0.0, status=ValuationPredictionStatus.UNKNOWN
        )
        mixed = self.error(
            2, 0.0, status=ValuationPredictionStatus.MIXED
        )
        self.assertEqual(ledger.record_prediction_error(
            unknown, evidence_ids=("e1",), source="test"
        ), ())
        self.assertEqual(ledger.record_prediction_error(
            mixed, evidence_ids=("e2",), source="test"
        ), ())
        self.assertEqual(ledger.samples(), ())

    def test_scope_separates_environment_goal_policy_and_criterion(self):
        ledger = OutcomePredictionCalibration()
        self.record(ledger)
        other = CalibrationScope("toy-world", "different-goal", "goal-policy-v1", "progress")
        self.assertEqual(ledger.analyze(other).sample_count, 0)
        self.assertEqual(ledger.calibrate_prediction(other, 0.4), 0.4)

    def test_new_samples_make_existing_proposal_stale(self):
        ledger = OutcomePredictionCalibration()
        self.record(ledger)
        proposal = ledger.propose_adjustment(self.scope, rationale="first batch")
        ledger.record_prediction_error(
            self.error(4, 0.5), evidence_ids=("evidence:4",), source="new trial"
        )
        with self.assertRaisesRegex(ValueError, "stale"):
            ledger.approve(proposal.id, reviewer="reviewer", rationale="approve")

    def test_rejection_preserves_no_active_adjustment_and_is_audited(self):
        ledger = OutcomePredictionCalibration()
        self.record(ledger)
        proposal = ledger.propose_adjustment(self.scope, rationale="candidate")
        rejected = ledger.reject(
            proposal.id, reviewer="reviewer", rationale="not enough context"
        )
        self.assertEqual(rejected.status, CalibrationProposalStatus.REJECTED)
        self.assertIsNone(ledger.adjustment_for(self.scope))
        self.assertEqual(ledger.audit_history()[0].event, "REJECTED")

    def test_only_pending_proposals_can_be_reviewed(self):
        ledger = OutcomePredictionCalibration()
        self.record(ledger)
        proposal = ledger.propose_adjustment(self.scope, rationale="candidate")
        ledger.reject(proposal.id, reviewer="reviewer", rationale="reject")
        with self.assertRaisesRegex(ValueError, "only pending"):
            ledger.approve(proposal.id, reviewer="reviewer", rationale="approve")

    def test_policy_identity_is_part_of_calibration_scope(self):
        ledger = OutcomePredictionCalibration()
        self.record(ledger)
        different_policy = CalibrationScope(
            "toy-world", "reach-door", "different-policy", "progress"
        )
        self.assertEqual(ledger.analyze(different_policy).sample_count, 0)

    def test_snapshot_round_trip_preserves_samples_proposals_and_audit(self):
        ledger = OutcomePredictionCalibration()
        self.record(ledger, (0.2, 0.3, 0.4))
        proposal = ledger.propose_adjustment(self.scope, rationale="bias")
        ledger.approve(proposal.id, reviewer="reviewer", rationale="approved")
        restored = OutcomePredictionCalibration.from_dict(ledger.to_dict())
        self.assertEqual(restored.samples(), ledger.samples())
        self.assertEqual(restored.proposals(), ledger.proposals())
        self.assertEqual(restored.adjustment_for(self.scope), ledger.adjustment_for(self.scope))
        self.assertEqual(restored.audit_history(), ledger.audit_history())
        self.assertEqual(restored.calibrate_prediction(self.scope, 1.0), 1.3)

    def test_snapshot_rejects_unsupported_version(self):
        payload = OutcomePredictionCalibration().to_dict()
        payload["version"] = 999
        with self.assertRaisesRegex(ValueError, "unsupported"):
            OutcomePredictionCalibration.from_dict(payload)

    def test_sample_rejects_non_finite_or_inconsistent_error(self):
        ledger = OutcomePredictionCalibration()
        malformed = self.error(1, 0.2)
        bad = OutcomePredictionError(
            malformed.policy_id, malformed.predicted_evaluation_id,
            malformed.observed_evaluation_id, malformed.action_id,
            malformed.environment_id, malformed.goal_id,
            (CriterionPredictionError(
                "progress", ValueJudgment.NEUTRAL, ValueJudgment.FAVORABLE,
                0.2, 0.4, 0.5, ValuationPredictionStatus.POSITIVE_SURPRISE,
            ),),
            ValuationPredictionStatus.POSITIVE_SURPRISE, 0.5, 1.0, True, "bad",
        )
        with self.assertRaisesRegex(ValueError, "does not match"):
            ledger.record_prediction_error(bad, evidence_ids=("e",), source="test")

    def test_recording_requires_provenance(self):
        ledger = OutcomePredictionCalibration()
        with self.assertRaisesRegex(ValueError, "provenance"):
            ledger.record_prediction_error(self.error(1, 0.2), evidence_ids=(), source="test")

    def test_constructor_rejects_unsafe_thresholds(self):
        with self.assertRaises(ValueError):
            OutcomePredictionCalibration(minimum_samples=2)
        with self.assertRaises(ValueError):
            OutcomePredictionCalibration(minimum_consistency=0.5)

    def test_duplicate_prediction_comparison_cannot_inflate_sample_count(self):
        ledger = OutcomePredictionCalibration()
        comparison = self.error(1, 0.2)
        ledger.record_prediction_error(
            comparison, evidence_ids=("evidence:1",), source="first record"
        )
        with self.assertRaisesRegex(ValueError, "already recorded"):
            ledger.record_prediction_error(
                comparison, evidence_ids=("evidence:1",), source="duplicate"
            )
        self.assertEqual(len(ledger.samples(self.scope)), 1)

    def test_only_one_pending_proposal_per_scope(self):
        ledger = OutcomePredictionCalibration()
        self.record(ledger)
        ledger.propose_adjustment(self.scope, rationale="first proposal")
        with self.assertRaisesRegex(ValueError, "already exists"):
            ledger.propose_adjustment(self.scope, rationale="duplicate proposal")

    def test_new_revision_requires_new_samples_after_prior_approval(self):
        ledger = OutcomePredictionCalibration()
        self.record(ledger)
        proposal = ledger.propose_adjustment(self.scope, rationale="first revision")
        ledger.approve(proposal.id, reviewer="reviewer", rationale="approved")
        with self.assertRaisesRegex(ValueError, "no new calibration samples"):
            ledger.propose_adjustment(self.scope, rationale="repeat same evidence")
        ledger.record_prediction_error(
            self.error(5, 0.5), evidence_ids=("evidence:5",), source="new trial"
        )
        next_proposal = ledger.propose_adjustment(
            self.scope, rationale="updated sample set"
        )
        self.assertNotEqual(next_proposal.sample_ids, proposal.sample_ids)


if __name__ == "__main__":
    unittest.main(verbosity=2)
