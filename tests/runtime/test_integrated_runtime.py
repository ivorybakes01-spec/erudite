from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.dev import DeveloperInterface
from eru.knowledge.core.semantic_core import (
    Argument, EvidenceStance, Polarity, Quantification, Scope,
)
from eru.runtime.integrated_runtime import EruditeRuntime
from eru.runtime.conversation_loop import ConversationLoop
from eru.runtime.message import ConversationMessage, MessageAct
from eru.knowledge.stores.memory_core import (
    LongTermMemoryStore, MemoryCore, MemoryDraft, MemoryKind, MemoryOrigin, EpistemicStatus,
)
from eru.knowledge.stores.project_memory import ProjectMemory
from eru.knowledge.stores.memory_structure import MemoryRelationKind
from eru.knowledge.stores.memory_formation import RetentionRecommendation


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
            self.assertEqual(record.origin, MemoryOrigin.TOLD)
            self.assertEqual(record.epistemic_status, EpistemicStatus.REPORTED)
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

    def test_runtime_associative_retrieval_connects_project_episode_and_typed_links(self):
        store = LongTermMemoryStore(self.database)
        memory = MemoryCore(store)
        projects = ProjectMemory(store)
        project = projects.create_project(
            "Eru associative memory integration",
            source="confirmed project",
            origin=MemoryOrigin.USER_CONFIRMED,
            epistemic_status=EpistemicStatus.ADJUDICATED,
        )
        update = projects.add_update(
            project.id, "Associative traversal is being integrated",
            source="project update",
        )
        goal = store.add(MemoryDraft(
            MemoryKind.GOAL, "Finish the cross-store memory retrieval",
            MemoryOrigin.INFERRED, "agency proposal", EpistemicStatus.INFERRED,
            0.8, ("agency",),
        ))
        runtime = EruditeRuntime(
            self.interface, self.database, session_id="associative-runtime",
            memory_core=memory, project_memory=projects,
        )
        try:
            runtime.memory_structure.add_link(
                project.id, MemoryRelationKind.WORKS_TOWARD, goal.id,
                origin=MemoryOrigin.INFERRED,
                epistemic_status=EpistemicStatus.INFERRED,
                source="agency proposal",
            )
            turn = runtime.handle(
                ConversationMessage(MessageAct.GREETING, "HELLO", speaker="USER"),
                project_id=project.id,
            )
            episode = runtime.conversation.episodic_memory.get(turn.conversation_turn.episode_id)
            self.assertEqual(set(episode.related_memory_ids), {project.id, update.id})
            results = runtime.retrieve_associated_memories("Eru associative memory integration")
            by_id = {item.result.record.id: item for item in results}
            self.assertIn(goal.id, by_id)
            self.assertIn(episode.id, by_id)
            self.assertEqual(by_id[goal.id].links[0].relation, MemoryRelationKind.WORKS_TOWARD)
            self.assertEqual(by_id[goal.id].links[0].epistemic_status, EpistemicStatus.INFERRED)
            self.assertEqual(by_id[episode.id].result.record.epistemic_status, EpistemicStatus.REPORTED)
        finally:
            runtime.close()
            store.close()

    def test_runtime_memory_formation_requires_policy_and_explicit_approval(self):
        store = LongTermMemoryStore(self.database)
        memory = MemoryCore(store)
        runtime = EruditeRuntime(
            self.interface, self.database, session_id="formation-runtime",
            memory_core=memory,
        )
        draft = MemoryDraft(
            MemoryKind.EXPERIENCE, "A unique high-value learning event",
            MemoryOrigin.OBSERVED, "trusted sensor", EpistemicStatus.OBSERVED,
            0.9, ("learning",),
        )
        try:
            assessment = runtime.assess_memory_formation(
                draft, rehearsals=4, future_relevance=0.9,
                uniqueness=0.9, source_quality=0.95,
            )
            self.assertEqual(assessment.recommendation, RetentionRecommendation.PERSISTENT_CANDIDATE)
            with self.assertRaises(PermissionError):
                runtime.retain_memory(
                    draft, approved=False, rehearsals=4, future_relevance=0.9,
                    uniqueness=0.9, source_quality=0.95,
                )
            record = runtime.retain_memory(
                draft, approved=True, rehearsals=4, future_relevance=0.9,
                uniqueness=0.9, source_quality=0.95,
            )
            self.assertEqual(store.get(record.id).epistemic_status, EpistemicStatus.OBSERVED)
            self.assertEqual(store.events(record.id)[0].event_type, "CREATED")
        finally:
            runtime.close()
            store.close()

    def test_runtime_refuses_persistence_when_source_quality_is_insufficient(self):
        store = LongTermMemoryStore(self.database)
        memory = MemoryCore(store)
        runtime = EruditeRuntime(
            self.interface, self.database, session_id="weak-source-runtime",
            memory_core=memory,
        )
        draft = MemoryDraft(
            MemoryKind.EXPERIENCE, "Repeated but poorly sourced event",
            MemoryOrigin.INFERRED, "unverified inference", EpistemicStatus.INFERRED,
            0.9,
        )
        try:
            with self.assertRaises(ValueError):
                runtime.retain_memory(
                    draft, approved=True, rehearsals=8, future_relevance=0.95,
                    uniqueness=0.9, source_quality=0.1,
                )
            self.assertEqual(store.count(), 0)
        finally:
            runtime.close()
            store.close()


    def test_runtime_exposes_provenance_bearing_memory_revision_review(self):
        store = LongTermMemoryStore(self.database)
        memory = MemoryCore(store)
        old = store.add(MemoryDraft(
            MemoryKind.NOTE, "The service previously ran on port 8080",
            MemoryOrigin.TOLD, "old deployment note", EpistemicStatus.REPORTED,
        ))
        new = store.add(MemoryDraft(
            MemoryKind.NOTE, "The service currently runs on port 8081",
            MemoryOrigin.USER_CONFIRMED, "operator confirmation",
            EpistemicStatus.ADJUDICATED,
        ))
        runtime = EruditeRuntime(
            self.interface, self.database, session_id="revision-review-runtime",
            memory_core=memory,
        )
        try:
            reviews = runtime.review_memory_revisions(old.id, minimum_similarity=0.2)
            self.assertEqual(len(reviews), 1)
            self.assertEqual(reviews[0].proposed_supersession, (old.id, new.id))
            self.assertEqual(reviews[0].second_evidence.source, "operator confirmation")
        finally:
            runtime.close()
            store.close()

    def test_runtime_supersession_api_and_borrowed_store_survive_shutdown(self):
        store = LongTermMemoryStore(self.database)
        memory = MemoryCore(store)
        old = store.add(MemoryDraft(
            MemoryKind.NOTE, "Old project status", MemoryOrigin.TOLD,
            "user", EpistemicStatus.REPORTED,
        ))
        new = store.add(MemoryDraft(
            MemoryKind.NOTE, "Corrected project status", MemoryOrigin.USER_CONFIRMED,
            "user confirmation", EpistemicStatus.ADJUDICATED,
        ))
        runtime = EruditeRuntime(
            self.interface, self.database, session_id="supersession-runtime",
            memory_core=memory,
        )
        runtime.supersede_memory(
            old.id, new.id, adjudicator="user", source="explicit confirmation",
            note="The earlier status is outdated.", approved=True,
        )
        runtime.close()
        # Runtime owns its auxiliary structure/episode connections, not this store.
        self.assertEqual(store.get(old.id).content, "Old project status")
        self.assertEqual(store.supersession_for(new.id)[1].prior_memory_id, old.id)
        store.close()

    def test_runtime_closes_its_owned_conversation_loop(self):
        store = LongTermMemoryStore(self.database)
        memory = MemoryCore(store)
        runtime = EruditeRuntime(
            self.interface, self.database, session_id="owned-conversation",
            memory_core=memory,
        )
        runtime.close()
        runtime.close()
        with self.assertRaisesRegex(RuntimeError, "conversation loop is closed"):
            runtime.conversation.handle(ConversationMessage(
                MessageAct.GREETING, "Should be refused", speaker="USER"
            ))
        store.close()

    def test_runtime_does_not_close_borrowed_conversation_loop(self):
        store = LongTermMemoryStore(self.database)
        memory = MemoryCore(store)
        supplied_loop = ConversationLoop(self.interface, memory_core=memory)
        runtime = EruditeRuntime(
            self.interface, self.database, session_id="borrowed-conversation",
            conversation_loop=supplied_loop,
        )
        runtime.close()
        try:
            turn = supplied_loop.handle(ConversationMessage(
                MessageAct.GREETING, "Borrowed loop remains alive", speaker="USER"
            ))
            self.assertEqual(turn.status, "EVIDENCE_RECORDED")
            self.assertEqual(supplied_loop.episodic_memory.count(), 1)
        finally:
            supplied_loop.close()
            store.close()

    def test_approved_long_term_memory_survives_runtime_restart(self):
        store = LongTermMemoryStore(self.database)
        memory = MemoryCore(store)
        first_runtime = EruditeRuntime(
            self.interface, self.database, session_id="durable-memory-first",
            memory_core=memory,
        )
        draft = MemoryDraft(
            MemoryKind.EXPERIENCE, "Persistent milestone marker for restart recovery",
            MemoryOrigin.OBSERVED, "verified project event", EpistemicStatus.OBSERVED,
            0.95, ("persistent", "milestone"),
        )
        record = first_runtime.retain_memory(
            draft, approved=True, rehearsals=4, future_relevance=0.95,
            uniqueness=0.95, source_quality=0.95,
        )
        first_runtime.close()
        store.close()

        reopened_store = LongTermMemoryStore(self.database)
        reopened_memory = MemoryCore(reopened_store)
        reopened_runtime = EruditeRuntime(
            self.interface, self.database, session_id="durable-memory-second",
            memory_core=reopened_memory,
        )
        try:
            recalled = reopened_runtime.retrieve_memories("persistent milestone marker")
            self.assertTrue(any(item.record.id == record.id for item in recalled))
            self.assertEqual(reopened_store.get(record.id).epistemic_status,
                             EpistemicStatus.OBSERVED)
        finally:
            reopened_runtime.close()
            reopened_store.close()

    def test_runtime_reopens_memory_and_episode_history_after_restart(self):
        store = LongTermMemoryStore(self.database)
        memory = MemoryCore(store)
        runtime = EruditeRuntime(
            self.interface, self.database, session_id="lifecycle-first",
            memory_core=memory,
        )
        turn = runtime.handle(ConversationMessage(
            MessageAct.GREETING, "Persistent lifecycle marker", speaker="USER"
        ))
        episode_id = turn.conversation_turn.episode_id
        memory_id = turn.conversation_turn.memory_capture_id
        runtime.close()
        store.close()

        reopened_store = LongTermMemoryStore(self.database)
        reopened_memory = MemoryCore(reopened_store)
        reopened_runtime = EruditeRuntime(
            self.interface, self.database, session_id="lifecycle-second",
            memory_core=reopened_memory,
        )
        try:
            self.assertEqual(reopened_store.count(), 0)
            self.assertIsNotNone(reopened_runtime.conversation.episodic_memory.get(episode_id))
            # Conversation capture remains working-memory-first and is intentionally
            # not durable unless separately approved and retained.
            self.assertNotIn(memory_id, reopened_memory.working.ids())
        finally:
            reopened_runtime.close()
            reopened_store.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
