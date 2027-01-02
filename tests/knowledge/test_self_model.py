from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

from eru.knowledge.core.agency import AgencyLedger, ObjectiveStatus
from eru.knowledge.core.self_model import (
    CapabilityStatus, InternalSignal, SelfModelActionGuard,
    SelfModelCoordinator, SelfModelLedger,
)
from eru.knowledge.stores.episodic_memory import ActionAttribution
from eru.dev import DeveloperInterface
from eru.runtime.integrated_runtime import EruditeRuntime


class SelfModelLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "self-model.sqlite3"
        self.ledger = SelfModelLedger(self.path)
        self.agency = AgencyLedger(self.path)
        self.model = SelfModelCoordinator(self.ledger, self.agency)

    def tearDown(self):
        self.ledger.close()
        self.agency.close()
        self.temp.cleanup()

    def test_capability_assessments_are_provenance_backed_and_append_only(self):
        first = self.ledger.record_capability(
            "CBit parsing", CapabilityStatus.AVAILABLE,
            "Parses supported CBit tuples",
            source="automated-test-suite",
            evidence_refs=("test:cbit-parser",),
        )
        second = self.ledger.record_capability(
            "CBit parsing", CapabilityStatus.LIMITED,
            "Parses supported CBit tuples",
            source="regression-review",
            evidence_refs=("test:cbit-parser-edge",),
            limitation="Unsupported optional components are refused",
        )
        self.assertLess(first.event_id, second.event_id)
        self.assertEqual(self.ledger.capability("CBit parsing"), second)
        self.assertEqual(len(self.ledger.capability_history("CBit parsing")), 2)
        self.assertEqual(self.ledger.capabilities(), (second,))

    def test_unverified_capability_may_be_recorded_without_evidence(self):
        capability = self.ledger.record_capability(
            "robotics", CapabilityStatus.UNVERIFIED,
            "No supported robotics integration has been assessed",
            source="beta-scope-review",
        )
        self.assertEqual(capability.evidence_refs, ())
        self.assertEqual(capability.status, CapabilityStatus.UNVERIFIED)

    def test_verified_capability_requires_evidence_and_limitation_requires_reason(self):
        with self.assertRaises(ValueError):
            self.ledger.record_capability(
                "planning", CapabilityStatus.AVAILABLE,
                "Plans tasks", source="review",
            )
        with self.assertRaises(ValueError):
            self.ledger.record_capability(
                "planning", CapabilityStatus.LIMITED,
                "Plans tasks", source="review",
                evidence_refs=("test:planning",),
            )

    def test_capability_rejects_duplicate_evidence_references(self):
        with self.assertRaisesRegex(ValueError, "duplicates"):
            self.ledger.record_capability(
                "planning", CapabilityStatus.AVAILABLE,
                "Plans tasks", source="review",
                evidence_refs=("test:one", "test:one"),
            )

    def test_internal_state_is_typed_bounded_and_provenance_backed(self):
        state = self.ledger.record_internal_state(
            "conversation-1",
            {
                InternalSignal.UNCERTAINTY: 0.8,
                InternalSignal.CONFIDENCE: 0.2,
                InternalSignal.CURIOSITY: 0.9,
            },
            source="reasoning-cycle",
            evidence_refs=("trace:cycle-1",),
        )
        self.assertEqual(dict(state.signals)[InternalSignal.UNCERTAINTY], 0.8)
        self.assertEqual(
            self.ledger.latest_internal_state(context="conversation-1"), state
        )

    def test_internal_state_rejects_unknown_signal_keys_and_invalid_values(self):
        with self.assertRaises(TypeError):
            self.ledger.record_internal_state(
                "task", {"UNCERTAINTY": 0.5},
                source="reasoner", evidence_refs=("trace:1",),
            )
        for value in (-0.1, 1.1, math.nan, math.inf, True):
            with self.subTest(value=value):
                with self.assertRaises((TypeError, ValueError)):
                    self.ledger.record_internal_state(
                        "task", {InternalSignal.UNCERTAINTY: value},
                        source="reasoner", evidence_refs=("trace:1",),
                    )

    def test_internal_state_requires_evidence_reference(self):
        with self.assertRaises(ValueError):
            self.ledger.record_internal_state(
                "task", {InternalSignal.CONFIDENCE: 0.5},
                source="reasoner", evidence_refs=(),
            )

    def test_deliberation_guidance_is_explicit_and_does_not_execute_actions(self):
        state = self.ledger.record_internal_state(
            "planning",
            {
                InternalSignal.UNCERTAINTY: 0.9,
                InternalSignal.CONFIDENCE: 0.2,
                InternalSignal.CURIOSITY: 0.8,
                InternalSignal.GOAL_CONFLICT: 0.75,
                InternalSignal.COGNITIVE_LOAD: 0.85,
                InternalSignal.URGENCY: 0.9,
                InternalSignal.RISK: 0.95,
            },
            source="reasoning-cycle",
            evidence_refs=("trace:planning-7",),
        )
        guidance = self.model.deliberation_guidance(context="planning")
        self.assertIn("REQUEST_ADDITIONAL_INFORMATION", guidance.directives)
        self.assertIn("QUALIFY_CONCLUSIONS", guidance.directives)
        self.assertIn("PROPOSE_INFORMATION_ACQUISITION", guidance.directives)
        self.assertIn("REVIEW_OBJECTIVE_PRIORITY", guidance.directives)
        self.assertIn("REDUCE_TASK_SCOPE", guidance.directives)
        self.assertIn("CHECK_TIME_CONSTRAINTS", guidance.directives)
        self.assertIn("REQUIRE_STRICTER_ACTION_PREFLIGHT", guidance.directives)
        self.assertEqual(guidance.evidence_refs, state.evidence_refs)

    def test_self_model_action_guard_blocks_high_risk_state_and_persists_gate(self):
        self.ledger.record_internal_state(
            "planning", {InternalSignal.RISK: 0.95},
            source="risk-assessor", evidence_refs=("trace:risk-1",),
        )
        base_calls = []
        guard = SelfModelActionGuard(
            lambda action_id, state: base_calls.append((action_id, dict(state))) or True,
            self.model,
        )
        self.assertFalse(guard("move-forward", {"context": "planning"}))
        self.assertEqual(base_calls[0][0], "move-forward")
        self.assertEqual(guard.last_gate.blockers, ("REQUIRE_STRICTER_ACTION_PREFLIGHT",))
        self.assertFalse(guard.last_gate.allowed)
        history = self.ledger.action_gate_history("move-forward")
        self.assertEqual(len(history), 1)
        self.assertTrue(history[0].state_available)
        self.assertEqual(history[0].evidence_refs, ("trace:risk-1",))

    def test_missing_internal_state_does_not_override_existing_action_policy(self):
        guard = SelfModelActionGuard(lambda action_id, state: True, self.model)
        self.assertTrue(guard("inspect", {"context": "unmeasured"}))
        self.assertFalse(guard.last_gate.state_available)
        self.assertEqual(guard.last_gate.blockers, ())
        self.assertEqual(
            self.ledger.action_gate_history("inspect")[0].directives,
            ("REQUEST_INTERNAL_STATE_ASSESSMENT",),
        )

    def test_base_action_policy_rejection_is_preserved(self):
        guard = SelfModelActionGuard(lambda action_id, state: False, self.model)
        self.assertFalse(guard("unsafe", {}))
        self.assertFalse(guard.last_gate.allowed)

    def test_action_guard_never_reuses_state_from_another_context(self):
        self.ledger.record_internal_state(
            "task-a", {InternalSignal.RISK: 0.95},
            source="risk-assessor", evidence_refs=("trace:task-a-risk",),
        )
        guard = SelfModelActionGuard(lambda action_id, state: True, self.model)
        self.assertTrue(guard("inspect", {}))
        self.assertFalse(guard.last_gate.state_available)
        self.assertEqual(
            guard.last_guidance.directives,
            ("REQUEST_INTERNAL_STATE_ASSESSMENT",),
        )
        self.assertTrue(guard("inspect", {"context": "task-b"}))
        self.assertFalse(guard.last_gate.state_available)
        self.assertFalse(guard("inspect", {"context": "task-a"}))
        self.assertTrue(guard.last_gate.state_available)
        self.assertEqual(
            guard.last_gate.blockers, ("REQUIRE_STRICTER_ACTION_PREFLIGHT",)
        )

    def test_missing_internal_state_requests_assessment(self):
        guidance = self.model.deliberation_guidance(context="missing")
        self.assertEqual(guidance.directives, ("REQUEST_INTERNAL_STATE_ASSESSMENT",))

    def test_action_attribution_requires_evidence_unless_unknown(self):
        with self.assertRaises(ValueError):
            self.ledger.record_action_attribution(
                "move-1", ActionAttribution.SELF, source="action-controller"
            )
        unknown = self.ledger.record_action_attribution(
            "move-1", ActionAttribution.UNKNOWN, source="observation-adapter"
        )
        self.assertEqual(unknown.attribution, ActionAttribution.UNKNOWN)
        known = self.ledger.record_action_attribution(
            "move-1", ActionAttribution.SELF, source="action-controller",
            evidence_refs=("action-log:move-1",), episode_id="episode-1",
        )
        self.assertEqual(known.attribution, ActionAttribution.SELF)
        history = self.ledger.action_attribution_history("move-1")
        self.assertEqual([item.attribution for item in history], [
            ActionAttribution.UNKNOWN, ActionAttribution.SELF,
        ])

    def test_snapshot_composes_capabilities_internal_state_and_agency_commitments(self):
        self.agency.add_objective(
            "beta-memory", "Complete memory runtime", priority=90, source="creator"
        )
        self.agency.add_objective(
            "beta-world", "Improve world model", priority=70, source="creator"
        )
        capability = self.ledger.record_capability(
            "memory", CapabilityStatus.AVAILABLE,
            "Stores and retrieves memory", source="ci",
            evidence_refs=("workflow:memory-tests",),
        )
        self.ledger.record_internal_state(
            "beta", {InternalSignal.CONFIDENCE: 0.8},
            source="reasoner", evidence_refs=("trace:beta",),
        )
        snapshot = self.model.snapshot()
        self.assertEqual(snapshot.capabilities, (capability,))
        self.assertEqual(len(snapshot.commitments), 2)
        self.assertEqual(snapshot.commitments[0].objective_id, "beta-memory")
        self.assertEqual(len(self.model.active_commitments()), 2)

    def test_capabilities_and_state_survive_reopening(self):
        self.ledger.record_capability(
            "dialogue", CapabilityStatus.LIMITED,
            "Maintains supported CBit dialogue",
            source="test-suite", evidence_refs=("test:dialogue",),
            limitation="Memory commands are not yet exposed through CBit",
        )
        self.ledger.record_internal_state(
            "session", {InternalSignal.CURIOSITY: 0.7},
            source="reasoner", evidence_refs=("trace:session",),
        )
        self.ledger.close()
        self.ledger = SelfModelLedger(self.path)
        self.model = SelfModelCoordinator(self.ledger, self.agency)
        self.assertEqual(self.ledger.capability("dialogue").status, CapabilityStatus.LIMITED)
        self.assertIsNotNone(self.ledger.latest_internal_state())

    def test_integrated_runtime_and_cognitive_runtime_expose_self_model(self):
        runtime = EruditeRuntime(
            DeveloperInterface(), self.path, session_id="self-model-integration"
        )
        try:
            self.assertIs(runtime.self_model.ledger, runtime.self_model_ledger)
            self.assertIs(runtime.self_model.agency, runtime.agency)
            runtime.agency.add_objective(
                "self-model-goal", "Maintain a capability inventory",
                priority=50, source="creator",
            )
            runtime.self_model_ledger.record_capability(
                "CBit dialogue", CapabilityStatus.AVAILABLE,
                "Handles supported CBit dialogue",
                source="ci", evidence_refs=("workflow:dialogue",),
            )
            snapshot = runtime.cognitive.inspect_self_model()
            self.assertEqual(snapshot.capabilities[0].name, "CBIT DIALOGUE")
            self.assertEqual(snapshot.commitments[0].objective_id, "self-model-goal")
            guidance = runtime.cognitive.self_model_guidance()
            self.assertEqual(
                guidance.directives, ("REQUEST_INTERNAL_STATE_ASSESSMENT",)
            )
        finally:
            runtime.close()
        with self.assertRaisesRegex(RuntimeError, "closed"):
            runtime.self_model_ledger.capabilities()

    def test_closed_ledger_rejects_operations(self):
        self.ledger.close()
        self.ledger.close()
        with self.assertRaisesRegex(RuntimeError, "closed"):
            self.ledger.capabilities()

    def test_snapshot_rejects_invalid_limit(self):
        with self.assertRaises(ValueError):
            self.model.snapshot(action_limit=0)


if __name__ == "__main__":
    unittest.main()
