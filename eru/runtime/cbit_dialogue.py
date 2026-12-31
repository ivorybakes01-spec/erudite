"""Strict CBit-only dialogue protocol for Eru.

Messages are explicit communication CBits. Proposition content is carried as
a nested shared-proposition component; event references use predicate-specific
fourth roles. No free-form English is parsed or translated.
"""
from __future__ import annotations

from dataclasses import dataclass

from eru.dev.interface import DeveloperInterface
from eru.runtime.cbit_conversation import format_cbit, parse_cbit_tuple
from eru.runtime.cbit_question import CBitQuestion, answer_cbit_question
from eru.runtime.communication import ActorAttribution, CommunicationEvent, EvidenceOrigin
from eru.runtime.communication_ledger import CommunicationLedger
from eru.runtime.conversation_state import ConversationStateModel, ConversationStateSnapshot


@dataclass(frozen=True)
class CBitDialogueFrame:
    actor: str
    act: str
    recipient: str
    content_cbit: tuple[str, str, str] | None = None
    related_event_id: str | None = None


@dataclass(frozen=True)
class CBitDialogueTurn:
    incoming_event: CommunicationEvent
    outgoing_event: CommunicationEvent
    response_cbit: str | None
    response_envelope: str
    status_cbit: str
    status: str
    state: ConversationStateSnapshot


def parse_cbit_dialogue_frame(text: str) -> CBitDialogueFrame:
    """Parse exactly one CBit communication envelope."""
    value = parse_cbit_tuple(text)
    if value.context is not None or value.modifier is not None or value.data is not None:
        raise ValueError("dialogue envelopes do not accept context, modifier, or DATA")
    if value.frequency is not None or value.prevalence is not None:
        raise ValueError("dialogue envelopes do not accept frequency or prevalence")
    if value.subject not in {"USER", "ERU"}:
        raise ValueError("dialogue actor must be USER or ERU")
    if value.object not in {"USER", "ERU"} or value.subject == value.object:
        raise ValueError("dialogue recipient must be the other endpoint")
    allowed = {
        "ASSERT", "INFORM", "REPORT", "ASK", "ANSWER", "ACKNOWLEDGE",
        "REQUEST", "PROMISE", "OFFER", "ACCEPT", "REFUSE", "SUGGEST",
        "AGREE", "DISAGREE", "CORRECT", "RETRACT", "CHANGE_TOPIC",
        "GREET", "THANK", "FAREWELL", "REGISTER_REFERENCE",
        "ADD_REFERENCE_CANDIDATE", "SELECT_REFERENCE",
    }
    if value.predicate not in allowed:
        raise ValueError("unsupported CBit dialogue predicate")
    content = value.extra_proposition
    related = value.extra_value
    content_roles = {
        "ASSERT": "CONTENT", "INFORM": "CONTENT",
        "REPORT": "REPORTED_CONTENT", "ASK": "QUESTION",
        "CORRECT": "CORRECTION", "DISAGREE": "POSITION",
        "PROMISE": "PROMISED_ACTION", "OFFER": "OFFERED_ACTION",
        "REQUEST": "REQUESTED_ACTION", "SUGGEST": "SUGGESTION",
        "CHANGE_TOPIC": "NEW_TOPIC",
        "REGISTER_REFERENCE": "REFERENCE",
        "ADD_REFERENCE_CANDIDATE": "CANDIDATE",
        "SELECT_REFERENCE": "SELECTION",
        "REGISTER_REFERENCE": "REFERENCE",
        "ADD_REFERENCE_CANDIDATE": "CANDIDATE",
        "SELECT_REFERENCE": "SELECTION",
    }
    if value.predicate in content_roles:
        expected_role = content_roles[value.predicate]
        if value.extra_role != expected_role or content is None:
            raise ValueError(f"{value.predicate} requires FOURTH={expected_role}:(CBIT)")
    elif value.predicate == "ANSWER":
        if value.extra_role != "ANSWERS" or not related or content is not None:
            raise ValueError("ANSWER requires FOURTH=ANSWERS:COMMUNICATION_EVENT_ID")
    elif value.extra_role is not None:
        raise ValueError("this dialogue act does not accept a fourth component")
    return CBitDialogueFrame(
        value.subject, value.predicate, value.object, content,
        related if content is None else None,
    )


class CBitDialogueProtocol:
    """CBit-only ingress/egress with explicit communication-event state."""

    def __init__(
        self, interface: DeveloperInterface, *,
        ledger: CommunicationLedger | None = None,
        session_id: str | None = None,
    ) -> None:
        if not isinstance(interface, DeveloperInterface):
            raise TypeError("interface must be a DeveloperInterface")
        if ledger is not None and (not isinstance(session_id, str) or not session_id.strip()):
            raise ValueError("a non-empty session_id is required with a ledger")
        if ledger is None and session_id is not None:
            raise ValueError("session_id requires a ledger")
        self.interface = interface
        self.ledger = ledger
        self.session_id = session_id.strip() if session_id else None
        self.state = ConversationStateModel()
        self._events: dict[str, CommunicationEvent] = {}
        self._counter = 0
        self._question_counter = 0
        if ledger is not None and self.session_id is not None:
            for record in ledger.events(self.session_id):
                self._events[record.event.event_id] = record.event
                self.state.apply(record.event)
                event_id = record.event.event_id or ""
                if event_id.startswith("ERU_QUESTION_"):
                    suffix = event_id.removeprefix("ERU_QUESTION_")
                    if suffix.isdigit():
                        self._question_counter = max(self._question_counter, int(suffix))
            self._counter = ledger.next_event_number(self.session_id) - 1

    @property
    def event_counter(self) -> int:
        return self._counter

    def ask_user(
        self, question_cbit: str, *, related_event_id: str | None = None
    ) -> tuple[CommunicationEvent, str]:
        """Generate an explicit CBit question for the user."""
        value = parse_cbit_tuple(question_cbit)
        if (
            value.extra_role is not None or value.modifier is not None
            or value.data is not None or value.frequency is not None
            or value.prevalence is not None
        ):
            raise ValueError("outgoing question must be one simple CBit triple")
        self._question_counter += 1
        event_id = f"ERU_QUESTION_{self._question_counter}"
        nested = _format_nested((value.subject, value.predicate, value.object))
        event = CommunicationEvent(
            predicate="ASK", actor="ERU", recipient="USER",
            content=nested, fourth_role="QUESTION", fourth_value=nested,
            origin=EvidenceOrigin.GENERATED, event_id=event_id,
            related_event_id=related_event_id,
            actor_attribution=ActorAttribution.INTERNAL,
        )
        self._append(event)
        envelope = f"(ERU ASK USER FOURTH=QUESTION:{nested})"
        return event, envelope

    def handle(self, text: str) -> CBitDialogueTurn:
        frame = parse_cbit_dialogue_frame(text)
        if frame.actor != "USER":
            raise ValueError("Eru ingress accepts USER-originated CBits only")
        if frame.act == "ANSWER":
            target = self._events.get(frame.related_event_id or "")
            if (
                target is None or target.predicate != "ASK"
                or target.actor != "ERU"
            ):
                raise ValueError("ANSWER must reference a prior ERU ASK event")
        self._counter += 1
        incoming_id = f"COMMUNICATION_{self._counter}"
        role = "ANSWERS" if frame.related_event_id else (
            _role_for(frame.act) if frame.content_cbit else None
        )
        fourth_value = frame.related_event_id or _format_nested(frame.content_cbit)
        incoming = CommunicationEvent(
            predicate=frame.act, actor="USER", recipient="ERU",
            content=_format_nested(frame.content_cbit),
            fourth_role=role, fourth_value=fourth_value,
            origin=EvidenceOrigin.OBSERVED, event_id=incoming_id,
            related_event_id=frame.related_event_id,
            actor_attribution=ActorAttribution.DECLARED,
        )
        self._append(incoming)
        response_cbit: str | None = None
        status = "COMMUNICATIVE_ACT_RECORDED"

        if frame.act in {"ASSERT", "INFORM", "REPORT"}:
            assert frame.content_cbit is not None
            subject, predicate, obj = frame.content_cbit
            observed, _ = self.interface.assert_cbit(
                parse_cbit_tuple(f"({subject} {predicate} {obj})"),
                source=f"cbit-dialogue:{incoming_id}", confidence=1.0,
            )
            response_cbit = format_cbit(
                self.interface.workspace.reasoner.core, observed.proposition
            )
            status = "EVIDENCE_RECORDED"
        elif frame.act == "ASK":
            assert frame.content_cbit is not None
            subject, predicate, obj = frame.content_cbit
            query = parse_cbit_tuple(f"({subject} {predicate} {obj})")
            answer = answer_cbit_question(self.interface, CBitQuestion((), query))
            status = answer.status
            if answer.status == "ANSWERED":
                supported = next(
                    (record for record in answer.matches
                     if record.assessment.value in {"SUPPORTED", "INFERRED"}),
                    None,
                )
                if supported is not None:
                    response_cbit = format_cbit(
                        self.interface.workspace.reasoner.core,
                        supported.proposition,
                    )
        elif frame.act == "ANSWER":
            status = "ANSWER_REFERENCE_RECORDED"
        elif frame.act in {"REGISTER_REFERENCE", "ADD_REFERENCE_CANDIDATE", "SELECT_REFERENCE"}:
            status = {
                "REGISTER_REFERENCE": "REFERENCE_REGISTERED",
                "ADD_REFERENCE_CANDIDATE": "REFERENCE_CANDIDATE_ADDED",
                "SELECT_REFERENCE": "REFERENCE_RESOLVED",
            }[frame.act]
            record = self.state.snapshot().references[-1]
            if frame.act == "ADD_REFERENCE_CANDIDATE" and record.status.value == "AMBIGUOUS":
                clarification = (
                    f"({record.reference_id} REQUIRES_SELECTION USER)"
                )
                self.ask_user(clarification, related_event_id=incoming_id)

        outgoing = CommunicationEvent(
            predicate="GENERATE_RESPONSE", actor="ERU", recipient="USER",
            content=response_cbit, fourth_role="RESPONDS_TO",
            fourth_value=incoming_id, origin=EvidenceOrigin.GENERATED,
            event_id=f"ERU_GENERATION_{self._counter}",
            related_event_id=incoming_id,
            actor_attribution=ActorAttribution.INTERNAL,
        )
        self._append(outgoing)
        envelope = f"(ERU GENERATE_RESPONSE USER FOURTH=RESPONDS_TO:{incoming_id})"
        status_cbit = f"(ERU DIALOGUE_STATUS {status})"
        return CBitDialogueTurn(
            incoming, outgoing, response_cbit, envelope, status_cbit,
            status, self.state.snapshot(),
        )

    def _append(self, event: CommunicationEvent) -> None:
        # Validate the reducer transition before durable append. A malformed
        # operation must never poison the ledger and make future replay fail.
        preview = ConversationStateModel()
        for prior in self._events.values():
            preview.apply(prior)
        preview.apply(event)
        if self.ledger is not None and self.session_id is not None:
            self.ledger.append_many(self.session_id, (event,))
        self._events[event.event_id] = event
        self.state.apply(event)


def _role_for(predicate: str) -> str:
    return {
        "ASSERT": "CONTENT", "INFORM": "CONTENT",
        "REPORT": "REPORTED_CONTENT", "ASK": "QUESTION",
        "CORRECT": "CORRECTION", "DISAGREE": "POSITION",
        "PROMISE": "PROMISED_ACTION", "OFFER": "OFFERED_ACTION",
        "REQUEST": "REQUESTED_ACTION", "SUGGEST": "SUGGESTION",
        "CHANGE_TOPIC": "NEW_TOPIC",
        "REGISTER_REFERENCE": "REFERENCE",
        "ADD_REFERENCE_CANDIDATE": "CANDIDATE",
        "SELECT_REFERENCE": "SELECTION",
    }[predicate]


def _format_nested(value: tuple[str, str, str] | None) -> str | None:
    return f"({' '.join(value)})" if value is not None else None
