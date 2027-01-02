"""Integrated CBit conversation, learning, and evidence-backed agency runtime.

This is the composition boundary for the existing conversation loop, learning services, and agency coordinator. CBit remains the only message representation. Unary
learning properties remain unary SemanticCore propositions; they are never
padded into triples.

The ingress adapter must authenticate speakers and create canonical propositions
with direct evidence before calling handle_answer(). This class validates the
CBit question reference and semantic proposition binding, but is not an
authentication provider and does not manufacture evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4
from typing import TYPE_CHECKING

from eru.dev.interface import DeveloperInterface
from eru.contracts.cbit import CBitInput
from eru.runtime.cbit_conversation import parse_cbit_tuple
from eru.knowledge.core.agency import AgencyLedger
from eru.knowledge.core.agency_coordinator import AgencyCoordinator
from eru.knowledge.core.learning import LearningCoordinator, LearningQuestion, LearningReview
from eru.runtime.conversation_loop import ConversationLoop, ConversationTurn
from eru.knowledge.stores.memory_core import MemoryCore
from eru.knowledge.stores.episodic_memory import EpisodicMemoryStore
from eru.runtime.memory_runtime import MemoryRuntime
from eru.knowledge.core.self_model import SelfModelCoordinator, SelfModelLedger
from eru.knowledge.core.plan_lifecycle import PlanLifecycleCoordinator, PlanLifecycleLedger
from eru.knowledge.stores.project_memory import ProjectMemory
from eru.runtime.learning_dialogue import (
    LearningDialogueAnswer,
    LearningDialogueBridge,
    LearningDialogueQuestion,
)
from eru.runtime.learning_recovery import (
    LearningAnswerIntent,
    RecoverableLearningDialogue,
)
from eru.runtime.continuous_learning import ContinuousLearningCoordinator
from eru.runtime.message import ConversationMessage, MessageAct, parse_message

if TYPE_CHECKING:
    from eru.runtime.cognitive_runtime import CognitiveRuntimeResult


@dataclass(frozen=True)
class IntegratedLearningQuestion:
    """One learning question persisted and ready to send as a CBit envelope."""

    question: LearningQuestion
    question_id: str
    event_id: str
    cbit: str


@dataclass(frozen=True)
class AgencyCBitQueryResult:
    """Read-only result of a CBit-native agency query."""

    query: CBitInput
    status: str
    records: tuple[object, ...]
    message: str


@dataclass(frozen=True)
class IntegratedRuntimeTurn:
    """Result of dispatching a normal conversation message or learning answer."""

    message: ConversationMessage
    conversation_turn: ConversationTurn | None = None
    learning_answer: LearningDialogueAnswer | None = None
    cognitive_result: CognitiveRuntimeResult | None = None


class EruditeRuntime:
    """Connect CBit conversation, learning review, durable dialogue and recovery.

    Typical lifecycle:
      1. construct one DeveloperInterface and pass it here;
      2. call review_and_issue() to discover and issue scoped learning questions;
      3. send each returned CBit envelope to the user;
      4. trusted ingress records the answer as a canonical unary proposition
         with direct evidence, then calls handle() with that proposition ID;
      5. call recover_pending() on startup before accepting new answers.

    Ordinary ASSERTION and QUESTION messages are delegated unchanged to the
    existing ConversationLoop. ANSWER messages are routed through the durable
    learning journal. An ANSWER without a valid issued learning-question
    reference and a canonical proposition ID is rejected.
    """

    def __init__(
        self,
        interface: DeveloperInterface,
        database_path: str | Path,
        *,
        session_id: str,
        conversation_loop: ConversationLoop | None = None,
        memory_core: MemoryCore | None = None,
        project_memory: ProjectMemory | None = None,
        memory_recall_limit: int = 5,
        load_human_knowledge_catalog: bool = False,
    ) -> None:
        if not isinstance(interface, DeveloperInterface):
            raise TypeError("interface must be a DeveloperInterface")
        if conversation_loop is not None and conversation_loop.interface is not interface:
            raise ValueError("conversation_loop must use the same DeveloperInterface")
        if conversation_loop is not None and (memory_core is not None or project_memory is not None):
            raise ValueError("memory configuration must be supplied through either conversation_loop or runtime, not both")
        self.interface = interface
        self.human_knowledge_report = None
        self.human_knowledge_audit = None
        self.human_knowledge_reliability_ledger = None
        if load_human_knowledge_catalog:
            from eru.knowledge.core.human_knowledge import load_human_knowledge
            from eru.knowledge.core.human_knowledge_quality import (
                HumanKnowledgeSourceReliabilityLedger,
                audit_human_knowledge,
            )
            self.human_knowledge_report = load_human_knowledge(self.interface)
            self.human_knowledge_reliability_ledger = HumanKnowledgeSourceReliabilityLedger(
                str(database_path)
            )
            self.human_knowledge_audit = audit_human_knowledge(
                assessments=self.human_knowledge_reliability_ledger.assessments()
            )
        self.conversation = conversation_loop or ConversationLoop(
            interface,
            memory_core=memory_core,
            project_memory=project_memory,
            memory_recall_limit=memory_recall_limit,
        )
        self._owns_conversation = conversation_loop is None
        self._owns_memory_runtime = False
        self._owns_episodic_memory = False
        configured_memory_core = (
            memory_core
            if memory_core is not None
            else getattr(self.conversation, "memory_core", None)
            or getattr(
                getattr(self.conversation, "memory_runtime", None),
                "memory_core", None,
            )
        )
        self.memory_runtime = getattr(self.conversation, "memory_runtime", None)
        if configured_memory_core is not None:
            if getattr(self.conversation, "memory_core", None) is None:
                self.conversation.memory_core = configured_memory_core
            if getattr(self.conversation, "episodic_memory", None) is None:
                existing_episodic = getattr(self.memory_runtime, "episodic", None)
                if existing_episodic is not None:
                    self.conversation.episodic_memory = existing_episodic
                else:
                    self.conversation.episodic_memory = EpisodicMemoryStore(
                        configured_memory_core.long_term.path
                    )
                    self._owns_episodic_memory = True
            if self.memory_runtime is None:
                self.memory_runtime = MemoryRuntime(
                    configured_memory_core, episodic=self.conversation.episodic_memory
                )
                self.conversation.memory_runtime = self.memory_runtime
                self._owns_memory_runtime = True
            elif getattr(self.memory_runtime, "episodic", None) is None:
                self.memory_runtime.episodic = self.conversation.episodic_memory
        self.learning = LearningCoordinator(interface)
        self.dialogue = LearningDialogueBridge(
            self.learning, database_path, session_id=session_id
        )
        self.recovery = RecoverableLearningDialogue(self.dialogue, database_path)
        self.agency = AgencyLedger(database_path)
        self.agency_coordinator = AgencyCoordinator(interface, self.agency)
        self.plan_lifecycle_ledger = PlanLifecycleLedger(database_path)
        self.self_model_ledger = SelfModelLedger(database_path)
        self.self_model = SelfModelCoordinator(self.self_model_ledger, self.agency)
        self.continuous_learning = ContinuousLearningCoordinator(
            interface, database_path
        )
        self.planning = PlanLifecycleCoordinator(
            self.plan_lifecycle_ledger, self.agency_coordinator,
            continuous_learning=self.continuous_learning,
        )
        # Lazy import avoids a module cycle: CognitiveRuntime composes this runtime.
        from eru.runtime.cognitive_runtime import CognitiveRuntime
        self.cognitive = CognitiveRuntime(self)
        self._closed = False

    def query_agency_cbit(
        self, query: CBitInput | str
    ) -> AgencyCBitQueryResult:
        """Dispatch a small read-only agency query vocabulary using canonical CBit.

        Supported triples:
          (ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)
          (ERU REQUEST_AGENCY_RECORDS RECORD_KIND)
          (ERU REQUEST_MISTAKE_SIGNALS ALL)
          (PROPOSAL_ID REQUEST_CURIOSITY_HISTORY HISTORY)

        This is deliberately read-only. Mutating agency operations continue to
        require typed coordinator calls and explicit authorization; no text is
        translated into a command.
        """
        if self._closed:
            raise RuntimeError("runtime is closed")
        value = parse_cbit_tuple(query) if isinstance(query, str) else query
        if not isinstance(value, CBitInput):
            raise TypeError("agency query must be a CBitInput or canonical CBit tuple")
        if (
            value.extra_role is not None
            or value.extra_value is not None
            or value.modifier is not None
            or value.extra_proposition is not None
            or value.data is not None
            or value.context is not None
            or value.frequency is not None
            or value.prevalence is not None
        ):
            raise ValueError("agency query does not accept extra components or typed data")
        subject = value.subject.strip().upper()
        predicate = value.predicate.strip().upper()
        object_value = value.object.strip().upper()
        if subject == "ERU" and predicate == "REQUEST_AGENCY_OBJECTIVES":
            if object_value != "ACTIVE":
                raise ValueError("objective query currently requires ACTIVE")
            return AgencyCBitQueryResult(
                value, "OK", tuple(self.agency_coordinator.prioritized_objectives()),
                "Active objectives ordered by priority.",
            )
        if subject == "ERU" and predicate == "REQUEST_AGENCY_RECORDS":
            kind = object_value
            return AgencyCBitQueryResult(
                value, "OK", tuple(self.agency.records(kind=kind)),
                f"Agency records of kind {kind}.",
            )
        if subject == "ERU" and predicate == "REQUEST_MISTAKE_SIGNALS":
            if object_value != "ALL":
                raise ValueError("mistake-signal query requires ALL")
            return AgencyCBitQueryResult(
                value, "OK", tuple(self.agency_coordinator.mistake_signals()),
                "Recorded mistake signals with current evidence reviews.",
            )
        if predicate == "REQUEST_CURIOSITY_HISTORY" and object_value == "HISTORY":
            return AgencyCBitQueryResult(
                value, "OK", tuple(self.agency_coordinator.curiosity_history(subject)),
                f"Curiosity lifecycle for proposal {subject}.",
            )
        return AgencyCBitQueryResult(
            value, "UNKNOWN_QUERY", (),
            "The CBit agency query predicate or its arguments are not supported.",
        )

    def review_and_issue(
        self,
        *,
        minimum_examples: int = 2,
        minimum_validation_examples: int = 2,
        max_questions: int | None = None,
    ) -> tuple[LearningReview, tuple[IntegratedLearningQuestion, ...]]:
        """Run a learning review and durably issue its bounded question set."""
        if self._closed:
            raise RuntimeError("runtime is closed")
        if max_questions is not None and (
            isinstance(max_questions, bool)
            or not isinstance(max_questions, int)
            or max_questions < 0
        ):
            raise ValueError("max_questions must be a non-negative integer or None")
        review = self.learning.review(
            minimum_examples=minimum_examples,
            minimum_validation_examples=minimum_validation_examples,
        )
        selected = review.questions if max_questions is None else review.questions[:max_questions]
        issued = []
        outstanding = {
            item.question_id: item for item in self.dialogue.open_questions()
        }
        for question in selected:
            question_id = self.dialogue.question_id(question)
            record = outstanding.get(question_id)
            if record is None:
                try:
                    self.dialogue.answer_record(question_id)
                except KeyError:
                    event_id = f"ERU_EVENT_{uuid4().hex.upper()}"
                    record = self.dialogue.issue(question, event_id=event_id)
                else:
                    # A previously answered question is not silently re-issued.
                    continue
            issued.append(IntegratedLearningQuestion(
                question=record.question,
                question_id=record.question_id,
                event_id=record.event_id,
                cbit=record.envelope,
            ))
        return review, tuple(issued)

    def handle(
        self,
        message: ConversationMessage | str,
        *,
        proposition_id: str | None = None,
        answer_event_id: str | None = None,
        project_id: str | None = None,
    ) -> IntegratedRuntimeTurn:
        """Dispatch CBit conversation; ANSWER requires trusted canonical binding.

        The adapter calling this method is responsible for authenticating the
        speaker and ensuring proposition_id identifies the canonical unary
        proposition created from this answer with direct evidence. The message
        envelope itself is not accepted as proof or speaker authentication.
        """
        if self._closed:
            raise RuntimeError("runtime is closed")
        incoming = parse_message(message) if isinstance(message, str) else message
        if not isinstance(incoming, ConversationMessage):
            raise TypeError("message must be ConversationMessage or explicit CBit envelope")
        if incoming.act is MessageAct.REQUEST:
            if proposition_id is not None or answer_event_id is not None:
                raise ValueError("answer bindings are valid only for ANSWER messages")
            if project_id is not None:
                raise ValueError("project_id is not supported for CBit REQUEST messages")
            return IntegratedRuntimeTurn(
                incoming,
                cognitive_result=self.cognitive.handle(incoming),
            )
        if incoming.act is not MessageAct.ANSWER:
            if proposition_id is not None or answer_event_id is not None:
                raise ValueError("answer bindings are valid only for ANSWER messages")
            return IntegratedRuntimeTurn(
                incoming,
                conversation_turn=self.conversation.handle(incoming, project_id=project_id),
            )
        if project_id is not None:
            raise ValueError("project context is not applicable to a learning ANSWER")
        if not proposition_id or not proposition_id.strip():
            raise ValueError(
                "ANSWER requires proposition_id from trusted ingress after direct evidence is recorded"
            )
        stable_event_id = answer_event_id or f"USER_EVENT_{uuid4().hex.upper()}"
        result = self.recovery.handle_answer(
            incoming.content,
            answer_event_id=stable_event_id,
            proposition_id=proposition_id,
        )
        return IntegratedRuntimeTurn(incoming, learning_answer=result)

    def open_learning_questions(self) -> tuple[LearningDialogueQuestion, ...]:
        if self._closed:
            raise RuntimeError("runtime is closed")
        return self.dialogue.open_questions()

    def pending_answers(self) -> tuple[LearningAnswerIntent, ...]:
        if self._closed:
            raise RuntimeError("runtime is closed")
        return self.recovery.pending()

    def recover_pending(self) -> tuple[LearningDialogueAnswer, ...]:
        """Replay durable answer intents after the canonical workspace is restored."""
        if self._closed:
            raise RuntimeError("runtime is closed")
        return self.recovery.recover_pending()

    def record_human_knowledge_source_assessment(self, assessment: object) -> str:
        """Append an explicit publication-level review without mutating propositions."""
        if self._closed:
            raise RuntimeError("runtime is closed")
        if self.human_knowledge_reliability_ledger is None:
            raise RuntimeError("human knowledge catalog is not enabled")
        assessment_id = self.human_knowledge_reliability_ledger.record_assessment(
            assessment
        )
        from eru.knowledge.core.human_knowledge_quality import audit_human_knowledge
        self.human_knowledge_audit = audit_human_knowledge(
            assessments=self.human_knowledge_reliability_ledger.assessments()
        )
        return assessment_id

    def human_knowledge_source_reliability_history(
        self, publisher: str, publication: str
    ):
        if self._closed:
            raise RuntimeError("runtime is closed")
        if self.human_knowledge_reliability_ledger is None:
            raise RuntimeError("human knowledge catalog is not enabled")
        return self.human_knowledge_reliability_ledger.history(
            publisher, publication
        )

    def close(self) -> None:
        if self._closed:
            return
        self.cognitive.close()
        self.recovery.close()
        self.dialogue.close()
        self.continuous_learning.close()
        if self._owns_memory_runtime and self.memory_runtime is not None:
            self.memory_runtime.close()
        self.plan_lifecycle_ledger.close()
        self.agency.close()
        self.self_model_ledger.close()
        if self.human_knowledge_reliability_ledger is not None:
            self.human_knowledge_reliability_ledger.close()
        if self._owns_conversation:
            self.conversation.close()
        elif self._owns_episodic_memory and self.conversation.episodic_memory is not None:
            self.conversation.episodic_memory.close()
        self._closed = True

    def __enter__(self) -> "EruditeRuntime":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
