from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.dev import DeveloperInterface
from eru.knowledge.core.semantic_core import (
    Argument, EvidenceStance, Polarity, Quantification, Scope,
)
from eru.runtime.integrated_runtime import EruditeRuntime
from eru.runtime.message import ConversationMessage, MessageAct
from eru.knowledge.stores.memory_core import (
    LongTermMemoryStore, MemoryCore, MemoryOrigin, EpistemicStatus,
)
from eru.knowledge.stores.project_memory import ProjectMemory


class EruditeRuntimeIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.interface = DeveloperInterface()
        self.core = self.interface.workspace.reasoner.core
        self.directory = tempfile.TemporaryDirectory()
        self.database = Path(self.directory.name) / "integrated.sqlite"
        self.runtime = EruditeRuntime(
            self.interface, self.database, session_id="integration-session"
        )

    def tearDown(self):
        self.runtime.close()
        self.directory.cleanup()

    def _property(self, subject, predicate, polarity=Polarity.POSITIVE):
        proposition = self.core.create_proposition(
            predicate, (Argument("SUBJECT", subject.id),),
            polarity=polarity, scope=Scope.KIND,
            quantification=Quantification.GENERIC, context="materials-lab",
        )
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS,
            f"{subject.label}:{predicate}:{polarity.value}", 1.0,
        )
        return proposition, evidence

    def _make_question(self):
        for label in ("metal-a", "metal-b"):
            known = self.core.create_concept(label=label)
            self._property(known, "METALLIC")
            self._property(known, "CONDUCTIVE")
        unknown = self.core.create_concept(label="metal-unknown")
        self._property(unknown, "METALLIC")
        review, issued = self.runtime.review_and_issue()
        target = next(
            item for item in issued
            if item.question.subject_id == unknown.id
            and item.question.predicate == "conductive"
            and item.question.expected_polarity is Polarity.POSITIVE
        )
        return review, target, unknown

    def test_agency_ledger_is_connected_to_integrated_runtime(self):
        objective = self.runtime.agency.add_objective(
            "agency-core",
            "Develop persistent independent deliberation",
            priority=100,
            source="creator",
        )
        self.assertEqual(objective.objective_id, "agency-core")
        self.assertEqual(
            self.runtime.agency.prioritized_objectives()[0].objective_id,
            "agency-core",
        )
        self.assertEqual(
            self.runtime.agency.objective_history("agency-core")[0]["event_kind"],
            "CREATED",
        )

    def test_agency_coordinator_is_bound_to_runtime_interface_and_ledger(self):
        self.assertIs(self.runtime.agency_coordinator.interface, self.interface)
        self.assertIs(self.runtime.agency_coordinator.ledger, self.runtime.agency)
        proposition, evidence = self._property(
            self.core.create_concept(label="agency-runtime-subject"),
            "AGENCY_BASIS",
        )
        review = self.runtime.agency_coordinator.review_evidence(
            str(proposition.id), (str(evidence.id),)
        )
        self.assertTrue(review.accepted)

    def test_review_issues_questions_as_cbit_without_inventing_unary_triple(self):
        review, issued, _ = self._make_question()
        self.assertTrue(review.questions)
        self.assertTrue(issued.cbit.startswith("(ERU ASK USER FOURTH=QUESTION:"))
        self.assertEqual(issued.question.proposition_shape, "UNARY_PROPERTY_QUERY")
        self.assertEqual(len(issued.question.arguments), 1)
        self.assertEqual(
            self.runtime.open_learning_questions()[0].question_id,
            issued.question_id,
        )

    def test_repeated_review_reuses_existing_question_event(self):
        _, first, _ = self._make_question()
        _, second_batch = self.runtime.review_and_issue()
        second = next(
            item for item in second_batch
            if item.question_id == first.question_id
        )
        self.assertEqual(second.event_id, first.event_id)
        self.assertEqual(second.cbit, first.cbit)

    def test_answer_routes_through_durable_learning_stack(self):
        _, issued, unknown = self._make_question()
        proposition, evidence = self._property(unknown, "CONDUCTIVE")
        message = ConversationMessage(
            MessageAct.ANSWER,
            f"(USER ANSWER ERU FOURTH=ANSWERS:{issued.question_id})",
            speaker="USER",
        )
        result = self.runtime.handle(
            message,
            proposition_id=str(proposition.id),
            answer_event_id="AUTHENTICATED_EVENT_42",
        )
        self.assertIsNotNone(result.learning_answer)
        self.assertEqual(
            result.learning_answer.resolution.evidence_ids,
            (str(evidence.id),),
        )
        self.assertEqual(self.runtime.open_learning_questions(), ())
        self.assertEqual(self.runtime.pending_answers(), ())

    def test_answer_without_canonical_proposition_is_refused(self):
        _, issued, _ = self._make_question()
        message = ConversationMessage(
            MessageAct.ANSWER,
            f"(USER ANSWER ERU FOURTH=ANSWERS:{issued.question_id})",
        )
        with self.assertRaisesRegex(ValueError, "proposition_id"):
            self.runtime.handle(message)

    def test_non_answer_messages_use_existing_conversation_loop(self):
        message = ConversationMessage(
            MessageAct.ASSERTION, " (COPPER CONDUCTIVE METAL)", speaker="USER"
        )
        result = self.runtime.handle(message)
        self.assertIsNotNone(result.conversation_turn)
        self.assertIsNone(result.learning_answer)
        self.assertEqual(result.conversation_turn.status, "EVIDENCE_RECORDED")

    def test_memory_and_project_continuity_are_wired_through_integrated_runtime(self):
        store = LongTermMemoryStore(self.database)
        memory = MemoryCore(store)
        projects = ProjectMemory(store)
        project = projects.create_project(
            "runtime integration",
            source="test setup",
            origin=MemoryOrigin.USER_CONFIRMED,
            epistemic_status=EpistemicStatus.ADJUDICATED,
        )
        runtime = EruditeRuntime(
            self.interface,
            self.database,
            session_id="memory-enabled-session",
            memory_core=memory,
            project_memory=projects,
        )
        try:
            turn = runtime.handle(
                ConversationMessage(
                    MessageAct.GREETING, "HELLO", speaker="USER"
                ),
                project_id=project.id,
            )
            self.assertIsNotNone(turn.conversation_turn)
            captured = turn.conversation_turn
            self.assertIsNotNone(captured.memory_capture_id)
            self.assertIsNotNone(captured.episode_id)
            self.assertEqual(captured.project_context.project.id, project.id)
            self.assertEqual(captured.project_context.updates, ())
            record = memory.working.get(captured.memory_capture_id)
            self.assertEqual(record.draft.origin, MemoryOrigin.TOLD)
            self.assertEqual(record.draft.epistemic_status, EpistemicStatus.REPORTED)
            self.assertEqual(runtime.conversation.episodic_memory.count(), 1)
            episode = runtime.conversation.episodic_memory.get(captured.episode_id)
            self.assertEqual(episode.origin, MemoryOrigin.TOLD)
            self.assertEqual(len(runtime.conversation.episodic_memory.steps(episode.id)), 2)
            recalled = runtime.retrieve_memories("runtime integration")
            self.assertTrue(recalled)
            self.assertTrue(all(item.source_type in {"LONG_TERM", "EPISODIC"} for item in recalled))
            self.assertTrue(any(
                item.source_type == "LONG_TERM" and item.record.id == project.id
                for item in recalled
            ))
        finally:
            runtime.close()
            store.close()

    def test_memory_retrieval_requires_configuration_and_respects_close(self):
        with self.assertRaisesRegex(RuntimeError, "memory_core configuration"):
            self.runtime.retrieve_memories("anything")
        self.runtime.close()
        with self.assertRaisesRegex(RuntimeError, "runtime is closed"):
            self.runtime.retrieve_memories("anything")

    def test_integrated_runtime_rejects_ambiguous_memory_ownership(self):
        supplied_loop = self.runtime.conversation
        store = LongTermMemoryStore(self.database)
        memory = MemoryCore(store)
        try:
            with self.assertRaisesRegex(ValueError, "memory configuration"):
                EruditeRuntime(
                    self.interface,
                    self.database,
                    session_id="ambiguous-memory-owner",
                    conversation_loop=supplied_loop,
                    memory_core=memory,
                )
        finally:
            store.close()

    def test_session_isolation_is_preserved_by_integrated_runtime(self):
        _, issued, _ = self._make_question()
        other = EruditeRuntime(
            self.interface, self.database, session_id="other-session"
        )
        try:
            self.assertEqual(other.open_learning_questions(), ())
            self.assertEqual(issued.question_id, self.runtime.open_learning_questions()[0].question_id)
        finally:
            other.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
