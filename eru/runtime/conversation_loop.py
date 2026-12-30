"""First explicit message loop over the canonical CBIT reasoning interface."""

from __future__ import annotations

from dataclasses import dataclass, replace

from eru.dev.interface import DeveloperInterface
from eru.knowledge.stores.project_memory import ProjectContext, ProjectMemory
from eru.knowledge.stores.memory_core import (
    EpistemicStatus,
    MemoryCore,
    MemoryDraft,
    MemoryKind,
    MemoryOrigin,
    MemorySearchResult,
)
from eru.runtime.cbit_conversation import format_cbit, parse_cbit_tuple
from eru.runtime.cbit_dialogue import CBitDialogueProtocol, CBitDialogueTurn
from eru.runtime.cbit_question import answer_cbit_question, parse_cbit_question
from eru.runtime.cbit_response import plan_cbit_response, realize_simple_english
from eru.runtime.communicative_reasoning import CommunicativeDecision, CommunicativeReasoner
from eru.runtime.communication import ActorAttribution, CommunicationEvent, EvidenceOrigin
from eru.runtime.communication_ledger import CommunicationLedger
from eru.runtime.conversation_state import ConversationStateModel, ConversationStateSnapshot
from eru.runtime.message import ConversationMessage, MessageAct, parse_message
from eru.runtime.inter_act_reasoning import InterActAnalysis, InterActReasoner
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
    recalled_memories: tuple[MemorySearchResult, ...] = ()
    project_candidates: tuple[MemorySearchResult, ...] = ()
    project_context: ProjectContext | None = None
    communication_event: CommunicationEvent | None = None
    outgoing_generation_event: CommunicationEvent | None = None
    response_to_event_id: str | None = None
    conversation_state: ConversationStateSnapshot | None = None
    inter_act_analysis: InterActAnalysis | None = None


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
        communication_ledger: CommunicationLedger | None = None,
        communication_session_id: str | None = None,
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
        self.memory_recall_limit = memory_recall_limit
        self.project_memory = project_memory
        if communication_ledger is not None and not isinstance(communication_ledger, CommunicationLedger):
            raise TypeError("communication_ledger must be a CommunicationLedger or None")
        if communication_ledger is not None and not communication_session_id:
            raise ValueError("communication_session_id is required with a durable ledger")
        if communication_ledger is None and communication_session_id is not None:
            raise ValueError("communication_session_id requires a durable ledger")
        self.communication_ledger = communication_ledger
        self.communication_session_id = communication_session_id
        self.communicative_reasoner = CommunicativeReasoner()
        self.output_planner = OutputPlanner()
        self.output_composer = output_composer or OutputComposer()
        self.reasoning_cycle = ReasoningCycle(interface, style_id=style_id)
        self._communication_event_counter = (
            communication_ledger.next_event_number(communication_session_id) - 1
            if communication_ledger is not None and communication_session_id is not None
            else 0
        )
        self._communication_events: dict[str, CommunicationEvent] = {}
        self.conversation_state = ConversationStateModel()
        self.inter_act_reasoner = InterActReasoner()
        if communication_ledger is not None and communication_session_id is not None:
            for record in communication_ledger.events(communication_session_id):
                self._communication_events[record.event.event_id] = record.event
                self.conversation_state.apply(record.event)
        self.cbit_dialogue = CBitDialogueProtocol(
            interface,
            ledger=communication_ledger,
            session_id=communication_session_id,
        )
        self.last_inter_act_analysis = self.inter_act_reasoner.analyze(
            self.communication_history, self.conversation_state.snapshot()
        )

    def ask_user_cbit(self, question_cbit: str) -> tuple[CommunicationEvent, str]:
        """Generate one CBit question; return its event and CBit envelope."""
        event, envelope = self.cbit_dialogue.ask_user(question_cbit)
        self._communication_events[event.event_id] = event
        self.conversation_state.apply(event)
        self.last_inter_act_analysis = self.inter_act_reasoner.analyze(
            self.communication_history, self.conversation_state.snapshot()
        )
        return event, envelope

    def handle_cbit(self, cbit_text: str) -> CBitDialogueTurn:
        """Handle one strict CBit envelope; no natural-language parsing occurs."""
        turn = self.cbit_dialogue.handle(cbit_text)
        self._communication_event_counter = self.cbit_dialogue.event_counter
        for event in (turn.incoming_event, turn.outgoing_event):
            self._communication_events[event.event_id] = event
            self.conversation_state.apply(event)
        self.last_inter_act_analysis = self.inter_act_reasoner.analyze(
            self.communication_history, self.conversation_state.snapshot()
        )
        return turn

    @property
    def communication_history(self) -> tuple[CommunicationEvent, ...]:
        """Return this loop's ordered communication-event history."""
        return tuple(self._communication_events.values())

    def record_transport_status(
        self, generated_event_id: str, status: str, *, transport: str
    ) -> CommunicationEvent:
        """Record a transport observation for a previously generated response."""
        if self.communication_ledger is None or self.communication_session_id is None:
            raise RuntimeError("transport tracking requires a durable communication ledger")
        record = self.communication_ledger.record_transport_status(
            self.communication_session_id, generated_event_id, status,
            transport=transport,
        )
        self._communication_events[record.event.event_id] = record.event
        self.last_inter_act_analysis = self.inter_act_reasoner.analyze(
            self.communication_history, self.conversation_state.snapshot()
        )
        return record.event

    def handle(
        self,
        message: ConversationMessage | str,
        *,
        project_id: str | None = None,
        reply_to_event_id: str | None = None,
        actor_attribution: ActorAttribution = ActorAttribution.DECLARED,
        attribution_evidence_ref: str | None = None,
    ) -> ConversationTurn:
        """Handle a message; project context is attached only by explicit ID."""
        incoming = parse_message(message) if isinstance(message, str) else message
        communication_input = incoming.content or f"[{incoming.act.value}]"
        if reply_to_event_id is not None:
            if incoming.act is not MessageAct.ANSWER:
                raise ValueError("reply_to_event_id is only valid for ANSWER messages")
            referenced_event = self._communication_events.get(reply_to_event_id)
            if referenced_event is None:
                raise ValueError("reply_to_event_id does not identify an event in this conversation")
            if referenced_event.predicate != "ASK":
                raise ValueError("ANSWER must reference a prior ASK event")
        self._communication_event_counter += 1
        communication_event_id = f"COMMUNICATION_{self._communication_event_counter}"
        communication_event = CommunicationEvent.from_message(
            incoming,
            origin=EvidenceOrigin.OBSERVED,
            event_id=communication_event_id,
            related_event_id=reply_to_event_id,
            actor_attribution=actor_attribution,
            attribution_evidence_ref=attribution_evidence_ref,
        )
        ledger_records = ()
        if self.communication_ledger is not None:
            ledger_records = self.communication_ledger.append_many(
                self.communication_session_id, (communication_event,)
            )
        if communication_event.event_id is not None:
            self._communication_events[communication_event.event_id] = communication_event
        self.conversation_state.apply(communication_event)
        recalled: tuple[MemorySearchResult, ...] = ()
        project_candidates: tuple[MemorySearchResult, ...] = ()
        project_context: ProjectContext | None = None
        if project_id is not None:
            if self.project_memory is None:
                raise ValueError("project_id requires project_memory configuration")
            project_context = self.project_memory.context(project_id)
        elif self.project_memory is not None:
            project_candidates = self.project_memory.suggest_projects(
                communication_input, limit=self.memory_recall_limit
            )
        capture_id: str | None = None
        if self.memory_core is not None:
            # Recall precedes capture so the current message cannot recall itself.
            recalled = self.memory_core.recall(
                communication_input, limit=self.memory_recall_limit
            )
            capture_id = self.memory_core.remember_now(MemoryDraft(
                kind=MemoryKind.EXPERIENCE,
                content=communication_input,
                origin=MemoryOrigin.TOLD,
                source=f"conversation:{incoming.speaker}",
                epistemic_status=EpistemicStatus.REPORTED,
                importance=0.25,
                tags=(f"ACT:{incoming.act.value}", f"SPEAKER:{incoming.speaker}"),
            ))

        turn = self._handle_message(incoming)
        response_to_event_id = (
            communication_event.event_id
            if communication_event.predicate == "ASK"
            and turn.outgoing.act is MessageAct.ANSWER
            else None
        )
        outgoing_generation_event = CommunicationEvent.generated_response(
            turn.outgoing,
            recipient=incoming.speaker,
            event_id=f"ERU_GENERATION_{self._communication_event_counter}",
            related_event_id=response_to_event_id,
        )
        if outgoing_generation_event.event_id is not None:
            self._communication_events[outgoing_generation_event.event_id] = (
                outgoing_generation_event
            )
        if self.communication_ledger is not None:
            ledger_records = ledger_records + self.communication_ledger.append_many(
                self.communication_session_id, (outgoing_generation_event,)
            )
        self.conversation_state.apply(outgoing_generation_event)
        inter_act_analysis = self.inter_act_reasoner.analyze(
            self.communication_history, self.conversation_state.snapshot()
        )
        self.last_inter_act_analysis = inter_act_analysis
        output_plan = self.output_planner.plan(OutputRequest(
            communication_input, incoming.act.value
        ))
        cycle = self.reasoning_cycle.run(ReasoningCycleRequest(
            question=communication_input,
            draft=turn.english,
            upstream_status=turn.status,
            answer_basis=turn.reasoning,
            incoming_act=incoming.act.value,
            outgoing_act=turn.outgoing.act.value,
            output_plan=output_plan,
        ))
        traced_reasoning = (
            turn.reasoning
            + "\n\n" + communication_event.explain()
            + "\n\n" + outgoing_generation_event.explain()
            + "\n\n" + cycle.explain()
        )
        traced_reasoning += "\n\n" + inter_act_analysis.explain()
        if ledger_records:
            traced_reasoning += (
                f"\n\nDURABLE COMMUNICATION LEDGER: appended "
                f"{len(ledger_records)} events (sequence "
                f"{ledger_records[0].sequence}–{ledger_records[-1].sequence}); "
                "message content remains separate from world-knowledge truth."
            )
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
        if capture_id is not None:
            traced_reasoning += (
                f"\n\nMEMORY CAPTURE: {capture_id} stored in working memory "
                "as user-reported experience. It was not automatically "
                "consolidated into persistent memory."
            )
        return replace(
            turn,
            reasoning=traced_reasoning,
            pre_output_deliberation=cycle.pre_output,
            reasoning_cycle=cycle,
            output_plan=output_plan,
            memory_capture_id=capture_id,
            recalled_memories=recalled,
            project_candidates=project_candidates,
            project_context=project_context,
            communication_event=communication_event,
            outgoing_generation_event=outgoing_generation_event,
            response_to_event_id=response_to_event_id,
            conversation_state=self.conversation_state.snapshot(),
            inter_act_analysis=inter_act_analysis,
        )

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

        if incoming.act in (MessageAct.ASSERTION, MessageAct.INFORM, MessageAct.REPORT):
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
            MessageAct.ACKNOWLEDGMENT,
            f"COMMUNICATIVE_ACT_{incoming.act.value}",
            f"I recognize this as {incoming.act.value.lower().replace('_', ' ')} communication.",
            f"The incoming act is {incoming.act.value}. It was recorded as a "
            "communication event. Its content was not automatically treated as "
            "verified fact, and any requested, promised, or commanded action "
            "was not assumed to have occurred. I did not reinterpret the act "
            "as an assertion or question.",
            "COMMUNICATIVE_ACT_RECORDED",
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
            incoming.content or incoming.act.value,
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
            f"The message act was {incoming.act.value}. I parsed its content as a CBit and "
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
