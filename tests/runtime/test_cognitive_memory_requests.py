from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.dev import DeveloperInterface
from eru.knowledge.core.agency import ObjectiveStatus
from eru.knowledge.core.self_model import CapabilityStatus, InternalSignal
from eru.knowledge.stores.episodic_memory import (
    ActionAttribution, EpisodeDraft, EpisodeStepDraft,
)
from eru.knowledge.stores.memory_core import (
    EpistemicStatus, LongTermMemoryStore, MemoryCore, MemoryDraft,
    MemoryKind, MemoryOrigin,
)
from eru.runtime.cognitive_runtime import CognitiveRuntime
from eru.runtime.integrated_runtime import EruditeRuntime
from eru.runtime.message import ConversationMessage, MessageAct
from eru.runtime.cbit_conversation import parse_cbit_tuple


class CognitiveMemoryRequestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "cognitive-memory.sqlite3"
        self.store = LongTermMemoryStore(self.path)
        self.core = MemoryCore(self.store)
        self.runtime = EruditeRuntime(
            DeveloperInterface(), self.path, session_id="cbit-memory",
            memory_core=self.core,
        )
        self.cognitive = self.runtime.cognitive
        self.assertIs(
            self.runtime.memory_runtime, self.runtime.conversation.memory_runtime
        )

    def tearDown(self):
        self.runtime.close()
        self.store.close()
        self.temp.cleanup()

    @staticmethod
    def request(predicate: str, object_value: str, *, subject: str = "ERU"):
        return ConversationMessage(
            MessageAct.REQUEST,
            f"({subject} {predicate} {object_value})",
            speaker="USER",
        )

    def add_persistent_memory(self, memory_id="memory-1"):
        captured = self.runtime.memory_runtime.capture(
            MemoryDraft(
                kind=MemoryKind.PROJECT,
                content="Eru observatory project and memory continuity",
                origin=MemoryOrigin.USER_CONFIRMED,
                source="project planning",
                epistemic_status=EpistemicStatus.REPORTED,
                importance=0.9,
                tags=("eru", "observatory", "project"),
            ),
            memory_id=memory_id,
        )
        return self.runtime.memory_runtime.promote(
            captured.memory_id, adjudicator="USER",
            rationale="Retain the project context", accepted=True,
        )

    def test_cbit_memory_search_returns_reference_tokens_and_provenance(self):
        self.add_persistent_memory()
        self.runtime.memory_runtime.record_episode(
            EpisodeDraft(
                title="Observatory session",
                summary="Eru inspected the observatory project",
                source="test simulator",
                origin=MemoryOrigin.OBSERVED,
                epistemic_status=EpistemicStatus.OBSERVED,
            ),
            (EpisodeStepDraft(
                actor="ERU", action="inspected", target="observatory",
                attribution=ActionAttribution.SELF,
                origin=MemoryOrigin.SELF_RECORDED,
            ),),
        )
        token = CognitiveRuntime.encode_reference("QUERY_", "observatory project")
        result = self.cognitive.handle(
            self.request("REQUEST_MEMORY_SEARCH", token)
        )
        self.assertEqual(result.operation, "memory_query")
        self.assertEqual(result.status, "COMPLETED")
        self.assertEqual(
            {item.source_type for item in result.memory_results},
            {"LONG_TERM", "EPISODIC"},
        )
        self.assertIn("RETURN_MEMORY_MATCH", result.cbit_output)
        self.assertIn("RETURN_EPISODE_MATCH", result.cbit_output)
        for cbit in result.cbit_output.splitlines():
            self.assertIsNotNone(parse_cbit_tuple(cbit))
        self.assertIn("not proof of current truth", result.english_readback)
        self.assertEqual(result.outgoing.act, MessageAct.ANSWER)

    def test_cbit_memory_review_is_read_only(self):
        record = self.add_persistent_memory()
        before = self.store.events(record.id)
        token = CognitiveRuntime.encode_reference("MEMORY_", record.id)
        result = self.cognitive.handle(
            self.request("REQUEST_MEMORY_REVIEW", token)
        )
        self.assertEqual(result.operation, "memory_review")
        self.assertEqual(result.status, "REVIEW_READY")
        self.assertIn("RETURN_MEMORY_REVIEW", result.cbit_output)
        self.assertEqual(self.store.events(record.id), before)

    def test_cbit_memory_decisions_returns_adjudication_history(self):
        record = self.add_persistent_memory()
        token = CognitiveRuntime.encode_reference("MEMORY_", record.id)
        result = self.cognitive.handle(
            self.request("REQUEST_MEMORY_DECISIONS", token)
        )
        self.assertEqual(result.status, "COMPLETED")
        self.assertEqual(len(result.memory_decisions), 1)
        self.assertIn("RETURN_MEMORY_DECISION", result.cbit_output)
        self.assertIn("USER", result.english_readback)

    def test_memory_request_refuses_unencoded_query_and_wrong_subject(self):
        malformed = self.cognitive.handle(
            self.request("REQUEST_MEMORY_SEARCH", "observatory")
        )
        self.assertEqual(malformed.status, "MALFORMED_REQUEST")
        wrong_subject = self.cognitive.handle(
            self.request(
                "REQUEST_MEMORY_SEARCH",
                CognitiveRuntime.encode_reference("QUERY_", "observatory"),
                subject="CREATOR",
            )
        )
        self.assertEqual(wrong_subject.status, "REFUSED")

    def test_memory_request_reports_unconfigured_store(self):
        other_temp = tempfile.TemporaryDirectory()
        other_path = Path(other_temp.name) / "no-memory.sqlite3"
        runtime = EruditeRuntime(
            DeveloperInterface(), other_path, session_id="no-memory",
        )
        try:
            result = runtime.cognitive.handle(
                self.request(
                    "REQUEST_MEMORY_SEARCH",
                    CognitiveRuntime.encode_reference("QUERY_", "observatory"),
                )
            )
            self.assertEqual(result.status, "MEMORY_UNAVAILABLE")
        finally:
            runtime.close()
            other_temp.cleanup()

    def test_self_model_snapshot_returns_capabilities_commitments_state_and_actions(self):
        self.runtime.self_model_ledger.record_capability(
            "CBit communication", CapabilityStatus.AVAILABLE,
            "Handles supported CBit request envelopes",
            source="ci", evidence_refs=("workflow:cognitive-tests",),
        )
        self.runtime.agency.add_objective(
            "beta-communication", "Complete CBit communication",
            priority=80, source="creator",
        )
        self.runtime.self_model_ledger.record_internal_state(
            "beta-session",
            {InternalSignal.UNCERTAINTY: 0.8},
            source="reasoning-cycle",
            evidence_refs=("trace:beta-session",),
        )
        self.runtime.self_model_ledger.record_action_attribution(
            "inspect-memory", ActionAttribution.SELF,
            source="runtime", evidence_refs=("action-log:inspect-memory",),
        )
        self.runtime.self_model_ledger.record_action_gate(
            "inspect-memory", context="beta-session",
            state_available=True, allowed=False,
            directives=("REQUEST_ADDITIONAL_INFORMATION",),
            blockers=("REQUEST_ADDITIONAL_INFORMATION",),
            evidence_refs=("trace:beta-session",),
        )
        result = self.cognitive.handle(
            self.request("REQUEST_SELF_MODEL_SNAPSHOT", "LATEST")
        )
        self.assertEqual(result.operation, "self_model_snapshot")
        self.assertEqual(len(result.self_model_snapshot.capabilities), 1)
        self.assertEqual(len(result.self_model_snapshot.commitments), 1)
        self.assertIsNotNone(result.self_model_snapshot.internal_state)
        self.assertEqual(len(result.self_model_snapshot.action_attributions), 1)
        self.assertEqual(len(result.self_model_snapshot.action_gates), 1)
        for cbit in result.cbit_output.splitlines():
            self.assertIsNotNone(parse_cbit_tuple(cbit))
        for predicate in (
            "RETURN_SELF_MODEL_CAPABILITY",
            "RETURN_SELF_MODEL_COMMITMENT",
            "RETURN_SELF_MODEL_STATE",
            "RETURN_SELF_MODEL_ACTION",
            "RETURN_SELF_MODEL_ACTION_GATE",
        ):
            self.assertIn(predicate, result.cbit_output)

    def test_self_model_guidance_accepts_context_reference(self):
        self.runtime.self_model_ledger.record_internal_state(
            "planning-context",
            {InternalSignal.UNCERTAINTY: 0.9},
            source="reasoning-cycle",
            evidence_refs=("trace:uncertainty",),
        )
        context = CognitiveRuntime.encode_reference("CONTEXT_", "planning-context")
        result = self.cognitive.handle(
            self.request("REQUEST_SELF_MODEL_GUIDANCE", context)
        )
        self.assertEqual(result.operation, "self_model_guidance")
        self.assertIn(
            "REQUEST_ADDITIONAL_INFORMATION",
            result.self_model_guidance_result.directives,
        )
        self.assertIn("RETURN_SELF_MODEL_DIRECTIVE", result.cbit_output)
        for cbit in result.cbit_output.splitlines():
            self.assertIsNotNone(parse_cbit_tuple(cbit))

    def test_self_model_guidance_latest_reports_missing_state(self):
        result = self.cognitive.handle(
            self.request("REQUEST_SELF_MODEL_GUIDANCE", "LATEST")
        )
        self.assertEqual(
            result.self_model_guidance_result.directives,
            ("REQUEST_INTERNAL_STATE_ASSESSMENT",),
        )

    def test_self_model_request_refuses_malformed_context_reference(self):
        result = self.cognitive.handle(
            self.request("REQUEST_SELF_MODEL_GUIDANCE", "CONTEXT_NOTHEX")
        )
        self.assertEqual(result.status, "REFUSED")

    def test_unknown_memory_and_self_model_operations_remain_unknown(self):
        memory = self.cognitive.handle(self.request("REQUEST_MEMORY_SEARCH", "QUERY_"))
        self.assertEqual(memory.status, "REFUSED")
        unknown = self.cognitive.handle(self.request("REQUEST_SELF_MODEL_UNKNOWN", "LATEST"))
        self.assertEqual(unknown.status, "UNKNOWN_OPERATION")


if __name__ == "__main__":
    unittest.main()
