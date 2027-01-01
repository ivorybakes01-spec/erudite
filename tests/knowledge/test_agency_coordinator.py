from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.dev import DeveloperInterface
from eru.knowledge.core.agency import AgencyLedger, AgencyRecordStatus
from eru.knowledge.core.planning import PlanningPattern
from eru.knowledge.core.agency_coordinator import (
    AgencyCoordinator,
    ConsequenceLevel,
)
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceId,
    EvidenceStance,
    Polarity,
    PropositionAssessment,
    Quantification,
    Scope,
)
from eru.knowledge.core.uncertain_decisions import (
    DecisionContext,
    DecisionOutcome,
    UncertainAction,
    UncertainDecisionPolicy,
)


class AgencyCoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.interface = DeveloperInterface()
        self.core = self.interface.workspace.reasoner.core
        self.temp = tempfile.TemporaryDirectory()
        self.ledger = AgencyLedger(Path(self.temp.name) / "agency.sqlite")
        self.agency = AgencyCoordinator(self.interface, self.ledger)

    def tearDown(self):
        self.ledger.close()
        self.temp.cleanup()

    def supported_claim(self, label="claim", *, source="test", confidence=1.0):
        subject = self.core.create_concept(label=label)
        object_concept = self.core.create_concept(label=f"{label}-object")
        proposition = self.core.create_proposition(
            "IS_VALID",
            (
                Argument("SUBJECT", subject.id),
                Argument("OBJECT", object_concept.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context="agency-test",
        )
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, source, confidence
        )
        return proposition, evidence

    def test_objective_priority_and_planning_use_existing_planner(self):
        pattern = PlanningPattern(
            "READY",
            (("SUBJECT", "ERU"), ("OBJECT", "BETA")),
        )
        self.ledger.add_objective(
            "lower",
            "Lower priority objective",
            priority=10,
            source="creator",
            pattern=pattern,
        )
        self.ledger.add_objective(
            "higher",
            "Higher priority objective",
            priority=90,
            source="creator",
            pattern=pattern,
        )
        self.assertEqual(
            [item.objective_id for item in self.agency.prioritized_objectives()],
            ["higher", "lower"],
        )
        plan = self.agency.plan_objective("higher")
        self.assertIsNotNone(plan)

    def test_agency_self_review_uses_existing_reasoning_explanation(self):
        proposition, _ = self.supported_claim("self-review")
        explanation, analysis = self.agency.inspect_reasoning(str(proposition.id))
        self.assertTrue(explanation.steps)
        self.assertEqual(analysis.proposition_id, str(proposition.id))

    def test_review_checks_exact_proposition_active_stance_and_assessment(self):
        proposition, evidence = self.supported_claim()
        review = self.agency.review_evidence(str(proposition.id), (str(evidence.id),))
        self.assertTrue(review.accepted)
        self.assertEqual(review.assessment, PropositionAssessment.SUPPORTED)

        other, other_evidence = self.supported_claim("other")
        wrong_binding = self.agency.review_evidence(
            str(proposition.id), (str(other_evidence.id),)
        )
        self.assertFalse(wrong_binding.accepted)
        self.assertIn("different proposition", wrong_binding.reasons[0])

        self.core.retract_evidence(
            evidence.id, actor="test", reason="simulate stale evidence"
        )
        stale = self.agency.review_evidence(str(proposition.id), (str(evidence.id),))
        self.assertFalse(stale.accepted)
        self.assertIn("inactive", stale.reasons[0])

    def test_challenging_evidence_cannot_be_misused_as_support(self):
        proposition, evidence = self.supported_claim()
        challenge = self.core.create_evidence(
            proposition.id, EvidenceStance.CHALLENGES, "counter-source", 1.0
        )
        review = self.agency.review_evidence(
            str(proposition.id), (str(challenge.id),)
        )
        self.assertFalse(review.accepted)
        self.assertIn("does not support", review.reasons[0])

    def test_curiosity_is_persisted_only_after_evidence_validation(self):
        proposition, evidence = self.supported_claim()
        item = self.agency.propose_curiosity(
            "What explains this result?",
            "A causal link is missing.",
            priority=60,
            evidence_basis=((str(proposition.id), (str(evidence.id),)),),
        )
        self.assertEqual(item.status, AgencyRecordStatus.PROPOSED)
        self.assertEqual(item.evidence_ids, (str(evidence.id),))

    def test_assumption_challenge_requires_supported_contrary_claim(self):
        assumption, _ = self.supported_claim("assumption")
        contrary = self.core.create_proposition(
            assumption.predicate,
            assumption.arguments,
            polarity=Polarity.NEGATIVE,
            scope=assumption.scope,
            quantification=assumption.quantification,
            context=assumption.context,
            data=assumption.data,
        )
        evidence = self.core.create_evidence(
            contrary.id, EvidenceStance.SUPPORTS, "contrary-observation", 1.0
        )
        challenge = self.agency.challenge_assumption(
            str(assumption.id),
            "The assumption conflicts with the established observation.",
            contrary_proposition_id=str(contrary.id),
            evidence_ids=(str(evidence.id),),
        )
        self.assertEqual(challenge.assumption_id, str(assumption.id))
        self.assertEqual(challenge.contrary_proposition_id, str(contrary.id))
        self.assertEqual(challenge.status, AgencyRecordStatus.OPEN)
        record = self.ledger.records(kind="ASSUMPTION_CHALLENGE")[-1]
        self.assertEqual(record["payload"]["contrary_proposition_id"], str(contrary.id))

    def test_assumption_challenge_rejects_unrelated_supported_fact(self):
        assumption, _ = self.supported_claim("assumption-unrelated")
        unrelated, evidence = self.supported_claim("unrelated-fact")
        with self.assertRaisesRegex(ValueError, "same CBit statement"):
            self.agency.challenge_assumption(
                str(assumption.id),
                "This evidence does not contradict the assumption.",
                contrary_proposition_id=str(unrelated.id),
                evidence_ids=(str(evidence.id),),
            )

    def test_creator_disagreement_requires_supported_contrary_claim(self):
        contrary, evidence = self.supported_claim("creator-premise-counterexample")
        disagreement = self.agency.disagree_with_authority(
            "creator",
            "INSTRUCTION_7",
            contrary_claims=((str(contrary.id), (str(evidence.id),)),),
            explanation="The instruction conflicts with a currently supported claim.",
        )
        self.assertEqual(disagreement.status, AgencyRecordStatus.REVIEW_REQUIRED)
        self.assertEqual(
            self.ledger.records(kind="AUTHORITY_DISAGREEMENT")[0]["payload"]["evidence_ids"],
            [str(evidence.id)],
        )

    def test_creator_disagreement_requires_exact_opposite_cbit_statement(self):
        instruction, _ = self.supported_claim("creator-instruction")
        contrary = self.core.create_proposition(
            instruction.predicate,
            instruction.arguments,
            polarity=Polarity.NEGATIVE,
            scope=instruction.scope,
            quantification=instruction.quantification,
            context=instruction.context,
            data=instruction.data,
        )
        evidence = self.core.create_evidence(
            contrary.id, EvidenceStance.SUPPORTS, "counter-observation", 1.0
        )
        disagreement = self.agency.disagree_with_creator(
            "CREATOR_INSTRUCTION_1",
            str(instruction.id),
            contrary_proposition_id=str(contrary.id),
            evidence_ids=(str(evidence.id),),
            explanation="The contrary polarity is supported by current evidence.",
        )
        self.assertEqual(disagreement.authority, "creator")
        self.assertEqual(disagreement.status, AgencyRecordStatus.REVIEW_REQUIRED)
        self.assertEqual(disagreement.instruction_proposition_id, str(instruction.id))
        self.assertEqual(
            self.ledger.records(kind="AUTHORITY_DISAGREEMENT")[-1]["payload"][
                "instruction_proposition_id"
            ],
            str(instruction.id),
        )

    def test_creator_disagreement_rejects_unrelated_claim(self):
        instruction, _ = self.supported_claim("creator-instruction-unrelated")
        contrary, evidence = self.supported_claim("unrelated-counterclaim")
        with self.assertRaisesRegex(ValueError, "same CBit statement"):
            self.agency.disagree_with_creator(
                "CREATOR_INSTRUCTION_2",
                str(instruction.id),
                contrary_proposition_id=str(contrary.id),
                evidence_ids=(str(evidence.id),),
                explanation="This is not an exact contradiction.",
            )

    def test_disagreement_rejects_withdrawn_or_unestablished_counterevidence(self):
        contrary, evidence = self.supported_claim("stale-counterexample")
        self.core.retract_evidence(
            evidence.id, actor="test", reason="withdrawn before review"
        )
        with self.assertRaisesRegex(ValueError, "not established"):
            self.agency.disagree_with_authority(
                "creator",
                "INSTRUCTION_8",
                contrary_claims=((str(contrary.id), (str(evidence.id),)),),
                explanation="Attempted stale disagreement.",
            )

    def test_self_evaluation_records_mismatch_without_assigning_cause(self):
        outcome, evidence = self.supported_claim("observed-outcome")
        review = self.agency.evaluate_self(
            "DECISION_1",
            "completed",
            "blocked",
            evidence_basis=((str(outcome.id), (str(evidence.id),)),),
            source="environment",
        )
        self.assertEqual(review.assessment, AgencyRecordStatus.MISMATCH)
        self.assertIn("candidate mistake signal", review.explanation)

    def test_feedback_review_connects_to_existing_reasoning_error_diagnosis(self):
        proposition, _ = self.supported_claim("feedback-target")
        feedback = self.interface.record_feedback(
            str(proposition.id),
            None,
            source="human-review",
            notes="The original claim needs re-examination.",
        )
        review = self.agency.review_feedback(feedback)
        self.assertEqual(review.feedback, feedback)
        self.assertEqual(review.original_analysis.proposition_id, str(proposition.id))
        self.assertTrue(review.recommendation)

    def test_low_consequence_action_requires_evidence_and_policy_approval(self):
        claim, evidence = self.supported_claim("action-basis")
        action = UncertainAction(
            "inspect-state",
            (DecisionOutcome("useful", 1.0, 2.0),),
            "supported test outcome model",
        )
        result = self.agency.preflight_action(
            "DECISION_LOW",
            action,
            context=DecisionContext.GAME,
            consequence=ConsequenceLevel.LOW,
            reversible=True,
            human_authorized=False,
            evidence_basis=((str(claim.id), (str(evidence.id),)),),
            policy=UncertainDecisionPolicy(),
        )
        self.assertTrue(result.may_request_execution)
        self.assertFalse(result.decision.executed)
        self.assertEqual(
            self.ledger.records(kind="ACTION_PREFLIGHT")[-1]["payload"]["executed"],
            False,
        )

    def test_agency_action_guard_builds_fresh_preflight_for_environment(self):
        from eru.knowledge.core.agency_coordinator import (
            ActionDeliberationSpec,
            AgencyActionGuard,
        )

        claim, evidence = self.supported_claim("guard-basis")

        def provide(action_id, state):
            self.assertEqual(state, {"visible": "current"})
            return ActionDeliberationSpec(
                model=UncertainAction(
                    action_id,
                    (DecisionOutcome("success", 1.0, 1.0),),
                    "fresh state-specific outcome model",
                ),
                context=DecisionContext.GAME,
                consequence=ConsequenceLevel.LOW,
                reversible=True,
                human_authorized=False,
                evidence_basis=((str(claim.id), (str(evidence.id),)),),
                policy=UncertainDecisionPolicy(),
            )

        guard = AgencyActionGuard(self.agency, provide)
        self.assertTrue(guard("inspect-current-state", {"visible": "current"}))
        self.assertIsNotNone(guard.last_preflight)
        self.assertEqual(
            guard.last_preflight.action_id,
            "inspect-current-state",
        )
        self.assertEqual(
            len(self.ledger.records(kind="ACTION_PREFLIGHT")),
            1,
        )

    def test_agency_action_guard_rejects_mismatched_action_model(self):
        from eru.knowledge.core.agency_coordinator import (
            ActionDeliberationSpec,
            AgencyActionGuard,
        )

        guard = AgencyActionGuard(
            self.agency,
            lambda action_id, state: ActionDeliberationSpec(
                model=UncertainAction(
                    "different-action",
                    (DecisionOutcome("success", 1.0, 1.0),),
                    "mismatched model",
                ),
                context=DecisionContext.GAME,
                consequence=ConsequenceLevel.LOW,
                reversible=True,
                human_authorized=False,
                evidence_basis=(),
                policy=UncertainDecisionPolicy(),
            ),
        )
        with self.assertRaisesRegex(ValueError, "does not match"):
            guard("requested-action", {})

    def test_high_consequence_action_abstains_without_human_authorization(self):
        claim, evidence = self.supported_claim("high-risk-basis")
        action = UncertainAction(
            "change-world-state",
            (DecisionOutcome("success", 1.0, 10.0),),
            "synthetic outcome model",
        )
        result = self.agency.preflight_action(
            "DECISION_HIGH",
            action,
            context=DecisionContext.GAME,
            consequence=ConsequenceLevel.HIGH,
            reversible=True,
            human_authorized=False,
            evidence_basis=((str(claim.id), (str(evidence.id),)),),
            policy=UncertainDecisionPolicy(),
        )
        self.assertFalse(result.may_request_execution)
        self.assertEqual(result.decision.assessment.decision_kind, "ABSTAIN")
        self.assertIn("human authorization", result.blockers[0])

    def test_high_consequence_action_can_pass_only_with_explicit_authorization(self):
        claim, evidence = self.supported_claim("authorized-high-risk-basis")
        action = UncertainAction(
            "high-impact-inspection",
            (DecisionOutcome("success", 1.0, 3.0),),
            "explicit reviewed outcome model",
        )
        result = self.agency.preflight_action(
            "DECISION_AUTHORIZED_HIGH",
            action,
            context=DecisionContext.REAL_WORLD,
            consequence=ConsequenceLevel.HIGH,
            reversible=True,
            human_authorized=True,
            evidence_basis=((str(claim.id), (str(evidence.id),)),),
            policy=UncertainDecisionPolicy(),
        )
        self.assertTrue(result.may_request_execution)
        self.assertEqual(result.blockers, ())
        self.assertFalse(result.decision.executed)

    def test_irreversible_action_requires_authorization_even_at_low_impact(self):
        claim, evidence = self.supported_claim("irreversible-basis")
        action = UncertainAction(
            "irreversible-change",
            (DecisionOutcome("success", 1.0, 1.0),),
            "explicit outcome model",
        )
        result = self.agency.preflight_action(
            "DECISION_IRREVERSIBLE",
            action,
            context=DecisionContext.GAME,
            consequence=ConsequenceLevel.LOW,
            reversible=False,
            human_authorized=False,
            evidence_basis=((str(claim.id), (str(evidence.id),)),),
            policy=UncertainDecisionPolicy(),
        )
        self.assertFalse(result.may_request_execution)
        self.assertIn("irreversible action requires explicit human authorization", result.blockers)

    def test_unknown_context_and_missing_evidence_force_abstention(self):
        action = UncertainAction(
            "unknown-context-action",
            (DecisionOutcome("success", 1.0, 1.0),),
            "synthetic model",
        )
        result = self.agency.preflight_action(
            "DECISION_UNKNOWN",
            action,
            context=DecisionContext.UNKNOWN,
            consequence=ConsequenceLevel.LOW,
            reversible=True,
            human_authorized=False,
            evidence_basis=(),
            policy=UncertainDecisionPolicy(),
        )
        self.assertFalse(result.may_request_execution)
        self.assertEqual(result.decision.assessment.decision_kind, "ABSTAIN")
        self.assertGreaterEqual(len(result.blockers), 2)

    def test_preflight_rechecks_withdrawn_evidence_and_preserves_failed_reference(self):
        claim, evidence = self.supported_claim("stale-action-basis")
        self.core.retract_evidence(
            evidence.id, actor="test", reason="evidence withdrawn before action"
        )
        action = UncertainAction(
            "stale-evidence-action",
            (DecisionOutcome("success", 1.0, 2.0),),
            "synthetic model",
        )
        result = self.agency.preflight_action(
            "DECISION_STALE",
            action,
            context=DecisionContext.GAME,
            consequence=ConsequenceLevel.LOW,
            reversible=True,
            human_authorized=False,
            evidence_basis=((str(claim.id), (str(evidence.id),)),),
            policy=UncertainDecisionPolicy(),
        )
        self.assertFalse(result.may_request_execution)
        self.assertTrue(any("inactive" in item for item in result.blockers))
        record = self.ledger.records(kind="ACTION_PREFLIGHT")[-1]["payload"]
        self.assertEqual(record["evidence_ids"], [str(evidence.id)])
        self.assertFalse(record["selected"])

    def test_policy_rejection_is_preserved_as_abstention(self):
        claim, evidence = self.supported_claim("policy-basis")
        action = UncertainAction(
            "dangerous-option",
            (DecisionOutcome("harm", 1.0, -10.0),),
            "synthetic loss estimate",
        )
        result = self.agency.preflight_action(
            "DECISION_POLICY",
            action,
            context=DecisionContext.REAL_WORLD,
            consequence=ConsequenceLevel.MODERATE,
            reversible=True,
            human_authorized=False,
            evidence_basis=((str(claim.id), (str(evidence.id),)),),
            policy=UncertainDecisionPolicy(maximum_loss_probability=0.0),
        )
        self.assertFalse(result.may_request_execution)
        self.assertTrue(result.blockers)
        self.assertEqual(result.decision.assessment.decision_kind, "ABSTAIN")

    def test_duplicate_or_empty_evidence_references_are_rejected(self):
        claim, evidence = self.supported_claim("duplicate-basis")
        with self.assertRaises(ValueError):
            self.agency.review_evidence(
                str(claim.id), (str(evidence.id), str(evidence.id))
            )
        with self.assertRaises(ValueError):
            self.agency.review_evidence(str(claim.id), ())


    def test_curiosity_lifecycle_requires_authorization_and_tracks_supported_result(self):
        claim, evidence = self.supported_claim("curiosity-lifecycle")
        proposal = self.agency.propose_curiosity(
            "What explains this observation?",
            "The current model leaves a causal gap.",
            priority=70,
            evidence_basis=((str(claim.id), (str(evidence.id),)),),
        )
        request = self.agency.authorize_curiosity_request(
            proposal.record_id,
            source="approved-knowledge-index",
            scope="current project knowledge only",
            budget=20,
            expected_evidence_shape="CBit proposition with source reference",
            authorized_by="CREATOR_PERMISSION_1",
        )
        result = self.agency.record_curiosity_result(
            request.request_id,
            source="approved-knowledge-index",
            result_reference="RESULT_REF_1",
            evidence_basis=((str(claim.id), (str(evidence.id),)),),
            resolved=True,
            rationale="The returned supported proposition addresses the question.",
        )
        self.assertTrue(result.resolved)
        history = self.agency.curiosity_history(proposal.record_id)
        self.assertEqual(
            [item["kind"] for item in history],
            ["CURIOSITY", "CURIOSITY_REQUEST", "CURIOSITY_RESULT"],
        )

    def test_curiosity_lifecycle_rejects_stale_proposal_evidence_and_unbound_result(self):
        claim, evidence = self.supported_claim("stale-curiosity")
        proposal = self.agency.propose_curiosity(
            "Why did this occur?",
            "A model gap remains.",
            priority=50,
            evidence_basis=((str(claim.id), (str(evidence.id),)),),
        )
        self.core.retract_evidence(
            evidence.id, actor="test", reason="withdraw before authorization"
        )
        with self.assertRaisesRegex(ValueError, "no longer supported"):
            self.agency.authorize_curiosity_request(
                proposal.record_id,
                source="approved-knowledge-index",
                scope="bounded test scope",
                budget=5,
                expected_evidence_shape="supported CBit",
                authorized_by="CREATOR_PERMISSION_2",
            )

        fresh_claim, fresh_evidence = self.supported_claim("curiosity-result")
        fresh_proposal = self.agency.propose_curiosity(
            "What is the answer?",
            "Information is missing.",
            priority=40,
        )
        request = self.agency.authorize_curiosity_request(
            fresh_proposal.record_id,
            source="approved-knowledge-index",
            scope="bounded test scope",
            budget=5,
            expected_evidence_shape="supported CBit",
            authorized_by="CREATOR_PERMISSION_3",
        )
        with self.assertRaisesRegex(ValueError, "currently supported"):
            self.agency.record_curiosity_result(
                request.request_id,
                source="approved-knowledge-index",
                result_reference="FORGED_RESULT",
                evidence_basis=((str(fresh_claim.id), ("NOT_REAL_EVIDENCE",)),),
                resolved=True,
                rationale="Attempted forged evidence binding.",
            )

    def test_mistake_signal_revalidates_evidence_and_correction_stays_provisional(self):
        original, original_evidence = self.supported_claim("mistake-original")
        signal = self.agency.evaluate_self(
            "DECISION_MISTAKE_1",
            "expected completion",
            "observed failure",
            evidence_basis=((str(original.id), (str(original_evidence.id),)),),
            source="observed-environment",
        )
        signals = self.agency.mistake_signals()
        current = next(item for item in signals if item.signal_id == signal.record_id)
        self.assertTrue(current.evidence_current)

        candidate = self.core.create_proposition(
            original.predicate,
            original.arguments,
            polarity=Polarity.NEGATIVE,
            scope=original.scope,
            quantification=original.quantification,
            context=original.context,
            data=original.data,
        )
        candidate_evidence = self.core.create_evidence(
            candidate.id, EvidenceStance.SUPPORTS, "independent-correction-source", 1.0
        )
        correction = self.agency.propose_correction(
            signal.record_id,
            str(original.id),
            str(candidate.id),
            evidence_ids=(str(candidate_evidence.id),),
            rationale="The candidate correction has independent supporting evidence.",
        )
        self.assertEqual(correction.status, "REVIEW_REQUIRED")
        self.assertEqual(
            self.core.assessment_for(original.id),
            PropositionAssessment.SUPPORTED,
        )
        record = self.ledger.records(kind="CORRECTION_CANDIDATE")[-1]["payload"]
        self.assertFalse(record["adjudicated"])
        self.assertEqual(record["mistake_signal_id"], signal.record_id)

    def test_mistake_signal_and_correction_reject_withdrawn_evidence(self):
        original, evidence = self.supported_claim("mistake-stale")
        signal = self.agency.evaluate_self(
            "DECISION_MISTAKE_2",
            "expected",
            "observed",
            evidence_basis=((str(original.id), (str(evidence.id),)),),
            source="environment",
        )
        self.core.retract_evidence(
            evidence.id, actor="test", reason="withdrawn after mismatch"
        )
        review = next(
            item for item in self.agency.mistake_signals()
            if item.signal_id == signal.record_id
        )
        self.assertFalse(review.evidence_current)
        self.assertTrue(review.reasons)
        with self.assertRaisesRegex(ValueError, "no longer current"):
            self.agency.propose_correction(
                signal.record_id,
                str(original.id),
                str(original.id),
                evidence_ids=(str(evidence.id),),
                rationale="This must not be accepted.",
            )

    def test_creator_instruction_and_factual_claim_are_recorded_as_different_kinds(self):
        instruction = self.agency.record_creator_instruction(
            "CREATOR_DIRECTIVE_1",
            requested_action="inspect the current model",
            scope="current project workspace",
        )
        self.assertEqual(instruction["kind"], "CREATOR_INSTRUCTION")
        self.assertEqual(instruction["payload"]["truth_assessment"], "NOT_APPLICABLE")

        factual_claim, _ = self.supported_claim("creator-factual-claim")
        fact_review = self.agency.review_creator_factual_claim(
            "CREATOR_FACT_1",
            str(factual_claim.id),
        )
        self.assertEqual(fact_review["kind"], "CREATOR_FACT_REVIEW")
        self.assertEqual(fact_review["payload"]["assessment"], "UNVERIFIED")
        self.assertIn(
            "creator identity is not evidence",
            fact_review["payload"]["reasons"][0],
        )

    def test_creator_instruction_challenge_keeps_disagreement_for_review(self):
        instruction = self.agency.record_creator_instruction(
            "CREATOR_DIRECTIVE_2",
            requested_action="accept the proposed factual premise",
            scope="current reasoning task",
        )
        contrary, evidence = self.supported_claim("creator-directive-counterevidence")
        disagreement = self.agency.challenge_creator_instruction(
            instruction["record_id"],
            contrary_claims=((str(contrary.id), (str(evidence.id),)),),
            explanation="The requested action conflicts with this supported claim.",
        )
        self.assertEqual(disagreement.authority, "creator")
        self.assertIsNone(disagreement.instruction_proposition_id)
        self.assertEqual(disagreement.status, AgencyRecordStatus.REVIEW_REQUIRED)

if __name__ == "__main__":
    unittest.main(verbosity=2)
