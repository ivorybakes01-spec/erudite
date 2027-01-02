"""Integrated CBit conversation and evidence-backed learning runtime.

This is the composition boundary for the existing conversation loop and the
learning v1-v5 services. CBit remains the only message representation. Unary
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

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.agency import AgencyLedger
from eru.knowledge.core.agency_coordinator import AgencyCoordinator
from eru.knowledge.stores.memory_core import (
    MemoryCore, MemoryDraft, MemoryRecord, MemorySupersession,
)
from eru.knowledge.stores.project_memory import ProjectMemory
from eru.knowledge.stores.memory_intelligence import MemoryIntelligence, RevisionReview, UnifiedMemoryResult
from eru.knowledge.stores.memory_formation import MemoryFormationAssessment, MemoryFormationPolicy, RetentionRecommendation
from eru.knowledge.stores.memory_structure import MemoryRelationKind, MemoryStructureStore
from eru.knowledge.stores.memory_association import AssociativeMemoryRetriever, AssociatedMemoryResult
from eru.knowledge.core.learning import LearningCoordinator, LearningQuestion, LearningReview
from eru.runtime.conversation_loop import ConversationLoop, ConversationTurn
from eru.runtime.learning_dialogue import (
    LearningDialogueAnswer,
    LearningDialogueBridge,
    LearningDialogueQuestion,
)
from eru.runtime.learning_recovery import (
    LearningAnswerIntent,
    RecoverableLearningDialogue,
)
from eru.runtime.message import ConversationMessage, MessageAct, parse_message


@dataclass(frozen=True)
class IntegratedLearningQuestion:
    """One learning question persisted and ready to send as a CBit envelope."""

    question: LearningQuestion
    question_id: str
    event_id: str
    cbit: str


@dataclass(frozen=True)
class IntegratedRuntimeTurn:
    """Result of dispatching a normal conversation message or learning answer."""

    message: ConversationMessage
    conversation_turn: ConversationTurn | None = None
    learning_answer: LearningDialogueAnswer | None = None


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
    ) -> None:
        if not isinstance(interface, DeveloperInterface):
            raise TypeError("interface must be a DeveloperInterface")
        if conversation_loop is not None and conversation_loop.interface is not interface:
            raise ValueError("conversation_loop must use the same DeveloperInterface")
        if conversation_loop is not None and (memory_core is not None or project_memory is not None):
            raise ValueError(
                "memory configuration must be supplied through the provided conversation_loop"
            )
        if memory_core is not None and not isinstance(memory_core, MemoryCore):
            raise TypeError("memory_core must be a MemoryCore or None")
        if project_memory is not None and not isinstance(project_memory, ProjectMemory):
            raise TypeError("project_memory must be a ProjectMemory or None")
        if memory_core is not None and project_memory is not None:
            if project_memory.store is not memory_core.long_term:
                raise ValueError("project_memory and memory_core must share one long-term store")
        self.interface = interface
        self.conversation = conversation_loop or ConversationLoop(
            interface, memory_core=memory_core, project_memory=project_memory
        )
        self._owns_conversation = conversation_loop is None
        self.learning = LearningCoordinator(interface)
        self.dialogue = LearningDialogueBridge(
            self.learning, database_path, session_id=session_id
        )
        self.recovery = RecoverableLearningDialogue(self.dialogue, database_path)
        configured_memory = memory_core or self.conversation.memory_core
        self.memory_formation = MemoryFormationPolicy()
        self.memory_structure = (
            MemoryStructureStore(configured_memory.long_term)
            if configured_memory is not None else None
        )
        self.memory_intelligence = (
            MemoryIntelligence(
                configured_memory.long_term,
                episodic=self.conversation.episodic_memory,
                formation_policy=self.memory_formation,
            )
            if configured_memory is not None else None
        )
        self.associative_memory = (
            AssociativeMemoryRetriever(
                self.memory_intelligence, self.memory_structure,
                configured_memory.long_term, self.conversation.episodic_memory,
            )
            if configured_memory is not None and self.conversation.episodic_memory is not None
            else None
        )
        self.agency = AgencyLedger(database_path)
        self.agency_coordinator = AgencyCoordinator(interface, self.agency)
        self._closed = False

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

    def retrieve_memories(
        self, query: str, *, limit: int = 10
    ) -> tuple[UnifiedMemoryResult, ...]:
        """Retrieve long-term and episodic memories without merging their provenance."""
        if self._closed:
            raise RuntimeError("runtime is closed")
        if self.memory_intelligence is None:
            raise RuntimeError("memory retrieval requires memory_core configuration")
        return self.memory_intelligence.retrieve(query, limit=limit)

    def assess_memory_formation(
        self,
        draft: MemoryDraft,
        *,
        rehearsals: int = 0,
        explicitly_keep: bool = False,
        future_relevance: float = 0.0,
        consequence: float = 0.0,
        uniqueness: float = 0.5,
        source_quality: float = 0.5,
    ) -> MemoryFormationAssessment:
        """Assess durable-memory value without writing or changing epistemic status."""
        if self._closed:
            raise RuntimeError("runtime is closed")
        if self.memory_intelligence is None:
            raise RuntimeError("memory formation requires memory_core configuration")
        return self.memory_formation.assess(
            draft, rehearsals=rehearsals, explicitly_keep=explicitly_keep,
            future_relevance=future_relevance, consequence=consequence,
            uniqueness=uniqueness, source_quality=source_quality,
        )

    def retain_memory(
        self,
        draft: MemoryDraft,
        *,
        approved: bool,
        rehearsals: int = 0,
        explicitly_keep: bool = False,
        future_relevance: float = 0.0,
        consequence: float = 0.0,
        uniqueness: float = 0.5,
        source_quality: float = 0.5,
    ) -> MemoryRecord:
        """Persist only an approved persistent candidate; never infer approval."""
        if self._closed:
            raise RuntimeError("runtime is closed")
        if self.memory_intelligence is None:
            raise RuntimeError("memory formation requires memory_core configuration")
        if not isinstance(approved, bool) or not approved:
            raise PermissionError("durable memory requires explicit approved=True")
        assessment = self.assess_memory_formation(
            draft, rehearsals=rehearsals, explicitly_keep=explicitly_keep,
            future_relevance=future_relevance, consequence=consequence,
            uniqueness=uniqueness, source_quality=source_quality,
        )
        if assessment.recommendation is not RetentionRecommendation.PERSISTENT_CANDIDATE:
            raise ValueError("memory does not meet the persistent-candidate policy")
        return self.memory_intelligence.long_term.add(draft)

    def review_memory_revisions(
        self, memory_id: str, *, minimum_similarity: float = 0.45,
        limit: int = 10,
    ) -> tuple[RevisionReview, ...]:
        """Return provenance-bearing contradiction/update candidates for review."""
        if self._closed:
            raise RuntimeError("runtime is closed")
        if self.memory_intelligence is None:
            raise RuntimeError("memory review requires memory_core configuration")
        return self.memory_intelligence.review_revisions(
            memory_id, minimum_similarity=minimum_similarity, limit=limit,
        )

    def supersede_memory(
        self, prior_memory_id: str, successor_memory_id: str, *,
        adjudicator: str, source: str, note: str, approved: bool,
    ) -> MemorySupersession:
        """Record explicit supersession without deleting either memory."""
        if self._closed:
            raise RuntimeError("runtime is closed")
        if self.memory_intelligence is None:
            raise RuntimeError("memory supersession requires memory_core configuration")
        return self.memory_intelligence.long_term.supersede(
            prior_memory_id, successor_memory_id, adjudicator=adjudicator,
            source=source, note=note, approved=approved,
        )

    def memory_supersession(self, memory_id: str):
        """Inspect predecessor and successor adjudications for a memory."""
        if self._closed:
            raise RuntimeError("runtime is closed")
        if self.memory_intelligence is None:
            raise RuntimeError("memory supersession requires memory_core configuration")
        return self.memory_intelligence.long_term.supersession_for(memory_id)

    def retrieve_associated_memories(
        self,
        query: str,
        *,
        limit: int = 20,
        max_depth: int = 2,
        relation: MemoryRelationKind | None = None,
    ) -> tuple[AssociatedMemoryResult, ...]:
        """Follow explicit typed links and episode references across memory layers."""
        if self._closed:
            raise RuntimeError("runtime is closed")
        if self.associative_memory is None:
            raise RuntimeError("associative retrieval requires memory_core configuration")
        return self.associative_memory.retrieve(
            query, limit=limit, max_depth=max_depth, relation=relation
        )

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

    def close(self) -> None:
        if self._closed:
            return
        self.recovery.close()
        self.dialogue.close()
        self.agency.close()
        if self.memory_structure is not None:
            self.memory_structure.close()
        if self._owns_conversation:
            self.conversation.close()
        self._closed = True

    def __enter__(self) -> "EruditeRuntime":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
