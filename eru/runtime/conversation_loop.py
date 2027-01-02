"""First explicit message loop over the canonical CBIT reasoning interface."""

from __future__ import annotations

from dataclasses import dataclass, replace

from eru.dev.interface import DeveloperInterface
from eru.knowledge.stores.project_memory import ProjectContext, ProjectMemory
from eru.knowledge.stores.episodic_memory import (
    ActionAttribution, EpisodeDraft, EpisodeSearchResult, EpisodeStepDraft, EpisodicMemoryStore,
)
from eru.knowledge.stores.memory_formation import MemoryFormationAssessment
from eru.knowledge.stores.memory_core import (
    EpistemicStatus,
    MemoryCore,
    MemoryDraft,
    MemoryKind,
    MemoryOrigin,
    MemorySearchResult,
)
from eru.runtime.cbit_conversation import format_cbit, parse_cbit_tuple
from eru.runtime.cbit_question import answer_cbit_question, parse_cbit_question
from eru.runtime.cbit_response import plan_cbit_response, realize_simple_english
from eru.runtime.communicative_reasoning import CommunicativeDecision, CommunicativeReasoner
from eru.runtime.message import ConversationMessage, MessageAct, parse_message
from eru.runtime.output_intelligence import (
    CompositionBackendUnavailable,
    CompositionDraft,
    OutputComposer,
    OutputPlan,
    OutputPlanner,
    OutputRequest,
)
from eru.runtime.pre_output import PreOutputDeliberation
from eru.runtime.reasoning_cycle import ReasoningCycle, ReasoningCycleReport, ReasoningCycleRequest
from eru.runtime.memory_runtime import MemoryRetentionSignals, MemoryRuntime


@dataclass(frozen=True)
class ConversationTurn:
    """A structured reply plus its English realization and decision trace."""

    incoming: ConversationMessage
    outgoing: ConversationMessage
    english: str
    reasoning: str
    cbit_output: str | None
    status: str
    polarity: str | None = None
    communicative_decision: CommunicativeDecision | None = None
    pre_output_deliberation: PreOutputDeliberation | None = None
    reasoning_cycle: ReasoningCycleReport | None = None
    output_plan: OutputPlan | None = None
    composition_draft: CompositionDraft | None = None
    memory_capture_id: str | None = None
    episode_id: str | None = None
    recalled_episodes: tuple[EpisodeSearchResult, ...] = ()
    recalled_memories: tuple[MemorySearchResult, ...] = ()
    project_candidates: tuple[MemorySearchResult, ...] = ()
    project_context: ProjectContext | None = None
    memory_assessment: MemoryFormationAssessment | None = None
    memory_rehearsals: int = 0


class ConversationLoop:
    """Dispatch explicit communicative acts and optionally maintain memory."""

    def __init__(
        self,
        interface: DeveloperInterface,
        *,
        style_id: str = "dry_analytical",
        output_composer: OutputComposer | None = None,
        memory_core: MemoryCore | None = None,
        memory_recall_limit: int = 5,
        project_memory: ProjectMemory | None = None,
    ) -> None:
        if memory_core is not None and not isinstance(memory_core, MemoryCore):
            raise TypeError("memory_core must be a MemoryCore or None")
        if memory_recall_limit < 1:
            raise ValueError("memory_recall_limit must be positive")
        if project_memory is not None and not isinstance(project_memory, ProjectMemory):
            raise TypeError("project_memory must be a ProjectMemory or None")
        if project_memory is not None and memory_core is not None:
            if project_memory.store is not memory_core.long_term:
                raise ValueError("project_memory and memory_core must share one long-term store")
        self.interface = interface
        self.style_id = style_id
        self.memory_core = memory_core
        self.episodic_memory = (
            EpisodicMemoryStore(memory_core.long_term.path)
            if memory_core is not None else None
        )
        self.memory_runtime = (
            MemoryRuntime(memory_core, episodic=self.episodic_memory)
            if memory_core is not None else None
        )
        self.memory_recall_limit = memory_recall_limit
        self.project_memory = project_memory
        self.communicative_reasoner = CommunicativeReasoner()
        self.output_planner = OutputPlanner()
        self.output_composer = output_composer or OutputComposer()
        self.reasoning_cycle = ReasoningCycle(interface, style_id=style_id)

    def handle(
        self, message: ConversationMessage | str, *, project_id: str | None = None
    ) -> ConversationTurn:
        """Handle a message; project context is attached only by explicit ID."""
        incoming = parse_message(message) if isinstance(message, str) else message
        recalled: tuple[MemorySearchResult, ...] = ()
        recalled_episodes: tuple[EpisodeSearchResult, ...] = ()
        project_candidates: tuple[MemorySearchResult, ...] = ()
        project_context: ProjectContext | None = None
        if project_id is not None:
            if self.project_memory is None:
                raise ValueError("project_id requires project_memory configuration")
            project_context = self.project_memory.context(project_id)
        elif self.project_memory is not None:
            project_candidates = self.project_memory.suggest_projects(
                incoming.content, limit=self.memory_recall_limit
            )
        capture_id: str | None = None
        memory_assessment: MemoryFormationAssessment | None = None
        memory_rehearsals = 0
        episode_id: str | None = None
        if self.episodic_memory is not None:
            # Episodic recall precedes writing this turn, preventing self-recall.
            recalled_episodes = self.episodic_memory.search(
                incoming.content, limit=self.memory_recall_limit
            )
        if self.memory_core is not None:
            # Recall precedes capture so the current message cannot recall itself.
            recalled = self.memory_core.recall(
                incoming.content, limit=self.memory_recall_limit
            )
            importance, future_relevance, consequence = self._message_retention_profile(
                incoming.act
            )
            draft = MemoryDraft(
                kind=MemoryKind.EXPERIENCE,
                content=incoming.content,
                origin=MemoryOrigin.TOLD,
                source=f"conversation:{incoming.speaker}",
                epistemic_status=EpistemicStatus.REPORTED,
                importance=importance,
                tags=(f"ACT:{incoming.act.value}", f"SPEAKER:{incoming.speaker}"),
            )
            if self.memory_runtime is not None:
                matching = next(
                    (
                        item.record for item in recalled
                        if item.record.id in self.memory_core.working.ids()
                        and item.record.content.strip().casefold()
                            == incoming.content.strip().casefold()
                        and item.record.source == f"conversation:{incoming.speaker}"
                    ),
                    None,
                )
                if matching is not None and future_relevance >= 0.5:
                    capture_id = matching.id
                    memory_rehearsals = self.memory_runtime.rehearse(capture_id)
                    reviewed = self.memory_runtime.review(
                        capture_id,
                        signals=MemoryRetentionSignals(
                            rehearsals=memory_rehearsals,
                            future_relevance=future_relevance,
                            consequence=consequence,
                            basis="CONVERSATION_ACT_REHEARSAL",
                        ),
                    )
                    memory_assessment = reviewed.assessment
                else:
                    captured = self.memory_runtime.capture(
                        draft,
                        signals=MemoryRetentionSignals(
                            future_relevance=future_relevance,
                            consequence=consequence,
                            basis="CONVERSATION_ACT_HEURISTIC",
                        ),
                    )
                    capture_id = captured.memory_id
                    memory_assessment = captured.assessment
            else:
                capture_id = self.memory_core.remember_now(draft)

        turn = self._handle_message(incoming)
        output_plan = self.output_planner.plan(OutputRequest(
            incoming.content, incoming.act.value
        ))
        cycle = self.reasoning_cycle.run(ReasoningCycleRequest(
            question=incoming.content,
            draft=turn.english,
            upstream_status=turn.status,
            answer_basis=turn.reasoning,
            incoming_act=incoming.act.value,
            outgoing_act=turn.outgoing.act.value,
            output_plan=output_plan,
        ))
        traced_reasoning = turn.reasoning + "\n\n" + cycle.explain()
        if recalled:
            traced_reasoning += "\n\nRECALLED MEMORY (context, not proof)"
            for item in recalled:
                record = item.record
                traced_reasoning += (
                    f"\n- [{record.id}] {record.content} "
                    f"(origin={record.origin.value}, "
                    f"status={record.epistemic_status.value}, "
                    f"source={record.source}, score={item.score:.3f})"
                )
            traced_reasoning += (
                "\nThese records are historical context only. They were not "
                "promoted to facts or used to override current evidence."
            )
        if recalled_episodes:
            traced_reasoning += "\n\nRECALLED EPISODES (historical context, not proof)"
            for item in recalled_episodes:
                episode = item.episode
                traced_reasoning += (
                    f"\n- [{episode.id}] {episode.title}: {episode.summary} "
                    f"(origin={episode.origin.value}, "
                    f"status={episode.epistemic_status.value}, "
                    f"source={episode.source}, score={item.score:.3f})"
                )
            traced_reasoning += (
                "\nEpisode steps preserve their own actors, attribution and provenance. "
                "Recall does not establish that the recorded account is true."
            )
        if project_candidates:
            traced_reasoning += "\n\nPROJECT CANDIDATES (not selected):"
            for candidate in project_candidates:
                traced_reasoning += (
                    f"\n- [{candidate.record.id}] {candidate.record.content} "
                    f"(score={candidate.score:.3f})"
                )
            traced_reasoning += (
                "\nNo project was attached. Candidate matches are suggestions, "
                "not a decision about conversational topic."
            )
        if project_context is not None:
            traced_reasoning += (
                f"\n\nEXPLICIT PROJECT CONTEXT: {project_context.project.id} "
                f"({project_context.project.content})"
            )
            for heading, records in (
                ("UPDATES", project_context.updates),
                ("OPEN QUESTIONS", project_context.open_questions),
                ("NEXT STEPS", project_context.next_steps),
                ("CORRECTIONS", project_context.corrections),
            ):
                traced_reasoning += f"\n{heading}:"
                for record in records:
                    display_content = record.content
                    if heading == "CORRECTIONS" and display_content.lower().startswith("correction:"):
                        display_content = display_content[len("correction:"):].lstrip()
                        if display_content:
                            display_content = display_content[0].upper() + display_content[1:]
                    traced_reasoning += (
                        f"\n- [{record.id}] {display_content} "
                        f"(origin={record.origin.value}, "
                        f"status={record.epistemic_status.value}, source={record.source})"
                    )
            traced_reasoning += (
                "\nThis context was attached by explicit project ID. "
                "Its records remain historical memory, not proof of current claims."
            )
        if self.episodic_memory is not None:
            episode = self.episodic_memory.record(
                EpisodeDraft(
                    title=f"Conversation turn with {incoming.speaker}",
                    summary=f"{incoming.speaker} sent: {incoming.content}. "
                            f"Eru replied: {turn.english}",
                    source="conversation_loop",
                    origin=MemoryOrigin.TOLD,
                    epistemic_status=EpistemicStatus.REPORTED,
                    importance=0.3,
                    tags=("conversation", f"ACT:{incoming.act.value}"),
                    participants=(incoming.speaker, "ERU"),
                ),
                (
                    EpisodeStepDraft(
                        actor=incoming.speaker,
                        action=f"sent {incoming.act.value.lower()} message",
                        result=incoming.content,
                        source=f"conversation:{incoming.speaker}",
                        origin=MemoryOrigin.TOLD,
                        epistemic_status=EpistemicStatus.REPORTED,
                        attribution=ActionAttribution.EXTERNAL,
                    ),
                    EpisodeStepDraft(
                        actor="ERU",
                        action=f"produced {turn.outgoing.act.value.lower()} response",
                        result=turn.english,
                        source="conversation_loop",
                        origin=MemoryOrigin.SELF_RECORDED,
                        epistemic_status=EpistemicStatus.UNKNOWN,
                        attribution=ActionAttribution.SELF,
                    ),
                ),
            )
            episode_id = episode.id
            traced_reasoning += (
                f"\\n\\nEPISODIC RECORD: {episode_id}; incoming and outgoing "
                "steps were stored separately with their own provenance. "
                "The generated reply is recorded as Eru's output, not as verified truth."
            )
        if capture_id is not None:
            traced_reasoning += (
                f"\n\nMEMORY CAPTURE: {capture_id} stored in working memory "
                "as user-reported experience. It was not automatically "
                "consolidated into persistent memory."
            )
        if memory_assessment is not None:
            traced_reasoning += (
                f"\nMEMORY FORMATION REVIEW: "
                f"{memory_assessment.recommendation.value} "
                f"(basis=CONVERSATION_ACT_HEURISTIC). "
                + " ".join(memory_assessment.reasons)
                + f" Rehearsals={memory_rehearsals}."
                + " This is a retention recommendation, not a truth assessment."
            )
        return replace(
            turn,
            reasoning=traced_reasoning,
            pre_output_deliberation=cycle.pre_output,
            reasoning_cycle=cycle,
            output_plan=output_plan,
            memory_capture_id=capture_id,
            episode_id=episode_id,
            recalled_episodes=recalled_episodes,
            recalled_memories=recalled,
            project_candidates=project_candidates,
            project_context=project_context,
            memory_assessment=memory_assessment,
            memory_rehearsals=memory_rehearsals,
        )

    @staticmethod
    def _message_retention_profile(act: MessageAct) -> tuple[float, float, float]:
        """Return importance, future relevance, and consequence from the typed act."""
        profiles = {
            MessageAct.DISAGREEMENT: (0.85, 0.85, 0.85),
            MessageAct.CLARIFICATION: (0.70, 0.70, 0.70),
            MessageAct.ANSWER: (0.65, 0.65, 0.60),
            MessageAct.REQUEST: (0.55, 0.60, 0.55),
            MessageAct.ASSERTION: (0.50, 0.55, 0.50),
            MessageAct.QUESTION: (0.25, 0.30, 0.20),
            MessageAct.GREETING: (0.10, 0.10, 0.10),
            MessageAct.ACKNOWLEDGMENT: (0.10, 0.10, 0.10),
            MessageAct.THANKS: (0.10, 0.10, 0.10),
            MessageAct.GOODBYE: (0.10, 0.10, 0.10),
        }
        if not isinstance(act, MessageAct):
            raise TypeError("act must be a MessageAct")
        return profiles[act]

    def close(self) -> None:
        """Release memory and episodic database connections owned by this loop."""
        if self.memory_runtime is not None:
            self.memory_runtime.close()
            self.memory_runtime = None
        if self.episodic_memory is not None:
            self.episodic_memory.close()
            self.episodic_memory = None

    def __enter__(self) -> "ConversationLoop":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _handle_message(self, message: ConversationMessage) -> ConversationTurn:
        incoming = message

        if incoming.act is MessageAct.GREETING:
            return self._handle_greeting(incoming)

        if incoming.act is MessageAct.THANKS:
            return self._simple_reply(
                incoming,
                MessageAct.ACKNOWLEDGMENT,
                "YOU_ARE_WELCOME",
                "You're welcome.",
                "The incoming message explicitly expresses thanks. "
                "An acknowledgment is appropriate; no factual claim was evaluated.",
                "SOCIAL_RESPONSE",
            )

        if incoming.act is MessageAct.GOODBYE:
            return self._simple_reply(
                incoming,
                MessageAct.GOODBYE,
                "GOODBYE",
                "Goodbye.",
                "The incoming message explicitly signals a conversational closing.",
                "SOCIAL_RESPONSE",
            )

        if incoming.act is MessageAct.ASSERTION:
            return self._handle_assertion(incoming)

        if incoming.act is MessageAct.QUESTION:
            return self._handle_question(incoming)

        if incoming.act is MessageAct.REQUEST:
            plan = self.output_planner.plan(OutputRequest(
                incoming.content, incoming.act.value
            ))
            if plan.composition_required:
                try:
                    composition = self.output_composer.compose(
                        OutputRequest(incoming.content, incoming.act.value),
                        plan,
                    )
                except CompositionBackendUnavailable:
                    return self._simple_reply(
                        incoming,
                        MessageAct.CLARIFICATION,
                        "COMPOSITION_BACKEND_UNAVAILABLE",
                        "I identified this as a " + plan.intent.value.lower().replace("_", " ")
                        + " request, but no language-generation backend is configured.",
                        plan.explain() + "\nNo composition was generated and no factual knowledge was changed.",
                        "COMPOSITION_BACKEND_UNAVAILABLE",
                    )
                text = "\n".join(segment.text for segment in composition.segments)
                return replace(
                    self._simple_reply(
                        incoming,
                        MessageAct.ANSWER,
                        text,
                        text,
                        plan.explain() + "\nA configured composition backend returned typed segments. "
                        "The draft was validated and no factual knowledge was changed.",
                        "COMPOSED",
                    ),
                    composition_draft=composition,
                )

        return self._simple_reply(
            incoming,
            MessageAct.CLARIFICATION,
            f"UNHANDLED_ACT_{incoming.act.value}",
            f"I can't handle {incoming.act.value} messages yet.",
            f"The message act is explicitly {incoming.act.value}, but this loop "
            "does not yet have a handler for that act. I did not reinterpret it "
            "as an assertion or question.",
            "UNSUPPORTED_ACT",
        )

    def _handle_greeting(self, incoming: ConversationMessage) -> ConversationTurn:
        decision = self.communicative_reasoner.reason(incoming)
        selected = decision.selected
        if selected is None:
            return self._simple_reply(
                incoming,
                MessageAct.CLARIFICATION,
                "NO_RESPONSE_CANDIDATE",
                "I don't have a justified response available.",
                decision.reasoning,
                "NEEDS_REVIEW",
            )

        # Preserve candidate intent interpretations without promoting any to fact.
        speaker = self.interface.workspace.reasoner.entity(incoming.speaker)
        intent_record = self.interface.recognize_intent_candidates(
            speaker.id,
            incoming.content,
            tuple(item.label for item in decision.intent_candidates),
            context=None,
        )
        reasoning = (
            decision.reasoning
            + f"\nIntent alternatives were recorded as social interpretation "
            f"{intent_record.id}; none was promoted to established truth."
            + "\nModel limitations: "
            + " ".join(decision.model_limitations)
        )
        return ConversationTurn(
            incoming=incoming,
            outgoing=ConversationMessage(
                act=selected.candidate.message_act,
                content=selected.candidate.cbit_content,
                speaker="ERU",
            ),
            english=selected.candidate.english,
            reasoning=reasoning,
            cbit_output=selected.candidate.cbit_content,
            status="COMMUNICATIVE_DECISION",
            communicative_decision=decision,
        )

    def _handle_assertion(self, incoming: ConversationMessage) -> ConversationTurn:
        try:
            cbit = parse_cbit_tuple(incoming.content)
            observed, evidence = self.interface.assert_cbit(
                cbit,
                source="conversation:user-report",
                confidence=1.0,
            )
        except (TypeError, ValueError, AttributeError) as error:
            return self._simple_reply(
                incoming,
                MessageAct.CLARIFICATION,
                "ASSERTION_NEEDS_REVIEW",
                "I couldn't record that assertion as a supported CBit. "
                "Please provide one valid CBit tuple.",
                f"The assertion was not recorded because parsing or observation "
                f"failed: {error}",
                "NEEDS_REVIEW",
            )

        canonical = format_cbit(
            self.interface.workspace.reasoner.core,
            observed.proposition,
        )
        return self._simple_reply(
            incoming,
            MessageAct.ACKNOWLEDGMENT,
            canonical,
            "I recorded that as user-reported evidence. It is not automatically "
            "promoted to established truth.",
            f"The message act was ASSERTION. I parsed its content as a CBit and "
            f"attached supporting evidence {evidence.id} from "
            "conversation:user-report. Evidence was recorded; truth status was "
            "not promoted.",
            "EVIDENCE_RECORDED",
            cbit_output=canonical,
        )

    def _handle_question(self, incoming: ConversationMessage) -> ConversationTurn:
        command = incoming.content.strip()
        if not command.upper().startswith("QUESTION["):
            command = f"QUESTION[{command}]"
        try:
            question = parse_cbit_question(command)
            if question is None:
                raise ValueError("question content must use ASK (CBIT) syntax")
            answer = answer_cbit_question(self.interface, question)
        except (TypeError, ValueError, KeyError) as error:
            return self._simple_reply(
                incoming,
                MessageAct.CLARIFICATION,
                "QUESTION_NEEDS_REVIEW",
                "I couldn't interpret that as a supported CBIT question. "
                "Use ASK (SUBJECT PREDICATE OBJECT).",
                f"The message act was QUESTION, but its content could not be "
                f"parsed as a CBit question: {error}",
                "NEEDS_REVIEW",
            )

        plan = plan_cbit_response(
            incoming.content,
            status=answer.status,
            answer=answer.answer,
            matches=answer.matches,
            fallback=answer.message,
        )
        realized = realize_simple_english(
            plan,
            question=incoming.content,
            interface=self.interface,
        )
        cbit_output = None
        polarity = None
        if answer.status == "ANSWERED":
            supported = next(
                (
                    record
                    for record in answer.matches
                    if record.assessment.value in {"SUPPORTED", "INFERRED"}
                ),
                None,
            )
            if supported is not None:
                cbit_output = format_cbit(
                    self.interface.workspace.reasoner.core,
                    supported.proposition,
                )
                polarity = supported.proposition.polarity.value
        response_content = (
            f"STATUS: {answer.status}\n"
            f"POLARITY: {polarity if polarity is not None else 'NONE'}\n"
            f"CBIT: {cbit_output if cbit_output is not None else 'NONE'}"
        )
        outgoing = ConversationMessage(
            act=MessageAct.ANSWER,
            content=response_content,
            speaker="ERU",
        )
        return ConversationTurn(
            incoming=incoming,
            outgoing=outgoing,
            english=realized.response,
            reasoning=realized.reasoning,
            cbit_output=cbit_output,
            status=answer.status,
            polarity=polarity,
        )

    @staticmethod
    def _simple_reply(
        incoming: ConversationMessage,
        act: MessageAct,
        content: str,
        english: str,
        reasoning: str,
        status: str,
        *,
        cbit_output: str | None = None,
    ) -> ConversationTurn:
        return ConversationTurn(
            incoming=incoming,
            outgoing=ConversationMessage(act=act, content=content, speaker="ERU"),
            english=english,
            reasoning=reasoning,
            cbit_output=cbit_output,
            status=status,
        )
