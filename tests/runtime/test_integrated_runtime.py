from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.dev import DeveloperInterface
from eru.knowledge.core.semantic_core import (
    Argument, EvidenceStance, Polarity, Quantification, Scope,
)
from eru.runtime.integrated_runtime import EruditeRuntime
from eru.knowledge.stores.memory_core import MemoryCore, LongTermMemoryStore
from eru.runtime.message import ConversationMessage, MessageAct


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


    def test_runtime_exposes_agency_coordinator_bound_to_shared_interface_and_ledger(self):
        self.assertIs(self.runtime.agency_coordinator.interface, self.interface)
        self.assertIs(self.runtime.agency_coordinator.ledger, self.runtime.agency)
        self.assertIs(self.runtime.agency_coordinator.core, self.core)

    def test_runtime_dispatches_read_only_agency_queries_as_cbit(self):
        self.runtime.agency.add_objective(
            "cbit-objective",
            "Inspect the current agency state",
            priority=80,
            source="creator",
        )
        result = self.runtime.query_agency_cbit(
            "(ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)"
        )
        self.assertEqual(result.status, "OK")
        self.assertEqual(result.records[0].objective_id, "cbit-objective")

        records = self.runtime.query_agency_cbit(
            "(ERU REQUEST_AGENCY_RECORDS OBJECTIVE_EVENT)"
        )
        self.assertEqual(records.status, "OK")
        self.assertIsInstance(records.records, tuple)

    def test_runtime_composes_optional_memory_into_conversation_dispatch(self):
        memory_store = LongTermMemoryStore(Path(self.directory.name) / "memory.sqlite")
        memory = MemoryCore(memory_store)
        runtime = EruditeRuntime(
            self.interface,
            Path(self.directory.name) / "memory-runtime.sqlite",
            session_id="memory-session",
            memory_core=memory,
        )
        try:
            result = runtime.handle("ASSERTION: (DOG CAN BARK)")
            self.assertIsNotNone(result.conversation_turn.memory_capture_id)
            recalled = memory.recall("DOG CAN BARK")
            self.assertTrue(recalled)
            self.assertEqual(recalled[0].record.epistemic_status.value, "REPORTED")
        finally:
            runtime.close()
            memory_store.close()

    def test_primary_runtime_handle_routes_cbit_requests_through_cognitive_runtime(self):
        self.runtime.agency.add_objective(
            "primary-dispatch", "Verify primary dispatch", priority=60, source="test"
        )
        result = self.runtime.handle(
            "REQUEST: (ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)"
        )
        self.assertIsNotNone(result.cognitive_result)
        self.assertEqual(result.cognitive_result.operation, "agency_query")
        self.assertEqual(result.cognitive_result.agency.records[0].objective_id, "primary-dispatch")
        self.assertIsNotNone(result.cognitive_result.outgoing)
        self.assertEqual(result.cognitive_result.outgoing.act, MessageAct.ANSWER)
        self.assertIn("STATUS: OK", result.cognitive_result.outgoing.content)

    def test_runtime_loads_source_backed_human_knowledge_for_cbit_questions(self):
        interface = DeveloperInterface()
        database = Path(self.directory.name) / "human-knowledge.sqlite"
        runtime = EruditeRuntime(
            interface, database, session_id="human-knowledge-session",
            load_human_knowledge_catalog=True,
        )
        try:
            self.assertIsNotNone(runtime.human_knowledge_report)
            self.assertEqual(runtime.human_knowledge_report.total_entries, 188)
            self.assertIsNotNone(runtime.human_knowledge_audit)
            self.assertEqual(runtime.human_knowledge_audit.publication_count, 13)
            self.assertEqual(runtime.human_knowledge_audit.assessed_publication_count, 0)
            self.assertEqual(len(runtime.human_knowledge_audit.unassessed_publications), 13)
            self.assertTrue(runtime.human_knowledge_audit.structurally_clean)
            from dataclasses import replace
            from eru.knowledge.core.human_knowledge_quality import (
                SourceReliabilityLevel, SourceReliabilityStatus,
                source_reliability_assessments,
            )
            source_review = replace(
                source_reliability_assessments()[0],
                status=SourceReliabilityStatus.REVIEWED,
                level=SourceReliabilityLevel.MODERATE_CONFIDENCE_FOR_SCOPE,
                scope=("INTRODUCTORY_TEXTBOOK_CONTENT",),
                basis="Test review limited to introductory textbook definitions.",
                reviewed_by="TEST_REVIEWER",
                reviewed_on="2027-01-01",
                review_evidence_source_ids=(
                    source_reliability_assessments()[0].source_ids[0],
                ),
            )
            workspace_before_review = interface.snapshot()
            review_id = runtime.record_human_knowledge_source_assessment(source_review)
            self.assertTrue(review_id)
            self.assertEqual(interface.snapshot(), workspace_before_review)
            self.assertEqual(runtime.human_knowledge_audit.assessed_publication_count, 1)
            self.assertEqual(
                len(runtime.human_knowledge_source_reliability_history(
                    source_review.publisher, source_review.publication
                )),
                1,
            )
            unscoped = runtime.handle(
                "QUESTION: ASK "
                "(FIVE_FACTOR_MODEL CONTAINS_DIMENSION OPENNESS_TO_EXPERIENCE)"
            )
            self.assertEqual(
                unscoped.conversation_turn.outgoing.content.splitlines()[0],
                "STATUS: UNKNOWN",
            )
            scoped = runtime.handle(
                'QUESTION: ASK context="PSYCHOLOGY:PERSONALITY" '
                "(FIVE_FACTOR_MODEL CONTAINS_DIMENSION OPENNESS_TO_EXPERIENCE)"
            )
            self.assertIsNotNone(scoped.conversation_turn)
            self.assertIn("STATUS: ANSWERED", scoped.conversation_turn.outgoing.content)
            self.assertIn(
                "FIVE_FACTOR_MODEL CONTAINS_DIMENSION OPENNESS_TO_EXPERIENCE",
                scoped.conversation_turn.outgoing.content,
            )
            culture = runtime.handle(
                'QUESTION: ASK context="HUMAN:CULTURE" '
                "(CULTURE INCLUDES SHARED_PRACTICES_AND_MEANINGS)"
            )
            self.assertIn(
                "STATUS: ANSWERED",
                culture.conversation_turn.outgoing.content,
            )
            self.assertIn(
                "CULTURE INCLUDES SHARED_PRACTICES_AND_MEANINGS",
                culture.conversation_turn.outgoing.content,
            )
            listening = runtime.handle(
                'QUESTION: ASK context="PSYCHOLOGY:LISTENING" '
                "(HEARING IS_NOT_IDENTICAL_TO LISTENING)"
            )
            self.assertIn(
                "STATUS: ANSWERED",
                listening.conversation_turn.outgoing.content,
            )
        finally:
            runtime.close()

    def test_request_rejects_ignored_project_context(self):
        with self.assertRaisesRegex(ValueError, "project_id is not supported"):
            self.runtime.handle(
                "REQUEST: (ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)",
                project_id="project-1",
            )

    def test_runtime_rejects_ambiguous_cbit_agency_query_components(self):
        from eru.contracts.cbit import CBitInput

        with self.assertRaisesRegex(ValueError, "extra components"):
            self.runtime.query_agency_cbit(
                CBitInput(
                    subject="ERU",
                    predicate="REQUEST_AGENCY_OBJECTIVES",
                    object="ACTIVE",
                    extra_role="CAUSE",
                    extra_value="UNKNOWN",
                )
            )

if __name__ == "__main__":
    unittest.main(verbosity=2)
