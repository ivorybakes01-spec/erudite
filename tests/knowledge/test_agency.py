from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.knowledge.core.agency import (
    AgencyLedger, AgencyRecordStatus, ObjectiveStatus,
)
from eru.knowledge.core.planning import PlanningPattern
from eru.knowledge.core.uncertain_decisions import (
    DecisionContext, DecisionOutcome, UncertainAction, UncertainDecisionPolicy,
)


class AgencyLedgerTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.database = Path(self.directory.name) / "agency.sqlite"
        self.ledger = AgencyLedger(self.database)

    def tearDown(self):
        self.ledger.close()
        self.directory.cleanup()

    def test_objectives_persist_and_prioritize_by_explicit_priority(self):
        pattern = PlanningPattern("BUILD", (("SUBJECT", "ERU"), ("OBJECT", "WORKBENCH")))
        self.ledger.add_objective(
            "learn-cbit", "Improve CBit reasoning", priority=40,
            source="creator", pattern=pattern,
        )
        self.ledger.add_objective(
            "test-safety", "Test decision safeguards", priority=90,
            source="creator",
        )
        self.assertEqual(
            [item.objective_id for item in self.ledger.prioritized_objectives()],
            ["test-safety", "learn-cbit"],
        )
        self.ledger.close()
        self.ledger = AgencyLedger(self.database)
        restored = self.ledger.get_objective("learn-cbit")
        self.assertEqual(restored.pattern, pattern)
        self.assertEqual(restored.status, ObjectiveStatus.ACTIVE)

    def test_objective_id_cannot_be_reused_for_different_content(self):
        self.ledger.add_objective("one", "First", priority=1, source="user")
        with self.assertRaises(ValueError):
            self.ledger.add_objective("one", "Changed", priority=1, source="user")

    def test_objective_status_removes_it_from_active_priority_queue(self):
        self.ledger.add_objective("one", "First", priority=10, source="user")
        self.ledger.update_objective("one", status=ObjectiveStatus.PAUSED)
        self.assertEqual(self.ledger.prioritized_objectives(), ())
        self.assertEqual(self.ledger.get_objective("one").status, ObjectiveStatus.PAUSED)

    def test_curiosity_is_a_proposal_not_an_executed_search(self):
        item = self.ledger.propose_curiosity(
            "Which premise is unsupported?",
            "The current derivation contains a gap.",
            priority=70, evidence_ids=("EVIDENCE_1",),
        )
        self.assertEqual(item.status, AgencyRecordStatus.PROPOSED)
        record = self.ledger.records(kind="CURIOSITY")[0]
        self.assertEqual(record["payload"]["question"], item.question)

    def test_assumption_challenge_requires_evidence_references(self):
        with self.assertRaises(ValueError):
            self.ledger.question_assumption("A1", "uncertain", evidence_ids=())
        item = self.ledger.question_assumption(
            "A1", "The premise may not apply in this context.",
            evidence_ids=("E1",), context="lab",
        )
        self.assertEqual(item.status, AgencyRecordStatus.OPEN)

    def test_self_evaluation_detects_mismatch_without_claiming_cause(self):
        item = self.ledger.evaluate_self(
            "D1", "success", "blocked",
            evidence_ids=("OUTCOME_EVIDENCE_1",), source="environment",
        )
        self.assertEqual(item.assessment, AgencyRecordStatus.MISMATCH)
        self.assertIn("candidate mistake signal", item.explanation)

    def test_self_evaluation_requires_outcome_evidence(self):
        with self.assertRaises(ValueError):
            self.ledger.evaluate_self(
                "D1", "success", "blocked", evidence_ids=(), source="environment",
            )

    def test_creator_disagreement_is_recorded_for_review_not_auto_override(self):
        item = self.ledger.record_disagreement(
            "creator", "INSTRUCTION_12",
            contrary_proposition_ids=("PROP_1",),
            evidence_ids=("EVIDENCE_1",),
            explanation="The instruction appears inconsistent with the cited evidence.",
        )
        self.assertEqual(item.status, AgencyRecordStatus.REVIEW_REQUIRED)
        record = self.ledger.records(kind="AUTHORITY_DISAGREEMENT")[0]
        self.assertEqual(record["payload"]["authority"], "creator")

    def test_action_decision_abstains_when_policy_rejects_all_options(self):
        action = UncertainAction(
            "risky-operation",
            (DecisionOutcome("harm", 1.0, -5.0),),
            "explicit test estimate",
        )
        decision = self.ledger.evaluate_action(
            "D2", (action,), context=DecisionContext.REAL_WORLD,
            policy=UncertainDecisionPolicy(maximum_loss_probability=0.0),
        )
        self.assertEqual(decision.assessment.decision_kind, "ABSTAIN")
        self.assertFalse(decision.executed)
        self.assertEqual(
            self.ledger.records(kind="ACTION_DECISION")[0]["payload"]["executed"],
            False,
        )

    def test_action_evaluation_can_select_but_never_executes(self):
        action = UncertainAction(
            "inspect-state",
            (DecisionOutcome("useful", 1.0, 2.0),),
            "explicit test estimate",
        )
        decision = self.ledger.evaluate_action(
            "D3", (action,), context=DecisionContext.GAME,
            policy=UncertainDecisionPolicy(),
        )
        self.assertEqual(decision.assessment.selected_action, "inspect-state")
        self.assertFalse(decision.executed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
