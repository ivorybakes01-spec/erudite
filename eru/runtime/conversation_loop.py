"""First explicit message loop over the canonical CBIT reasoning interface."""

from __future__ import annotations

from dataclasses import dataclass

from eru.dev.interface import DeveloperInterface
from eru.runtime.cbit_conversation import format_cbit, parse_cbit_tuple
from eru.runtime.cbit_question import answer_cbit_question, parse_cbit_question
from eru.runtime.cbit_response import plan_cbit_response, realize_simple_english
from eru.runtime.message import ConversationMessage, MessageAct, parse_message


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


class ConversationLoop:
    """Dispatch explicit communicative acts without using English punctuation."""

    def __init__(self, interface: DeveloperInterface) -> None:
        self.interface = interface

    def handle(self, message: ConversationMessage | str) -> ConversationTurn:
        incoming = parse_message(message) if isinstance(message, str) else message

        if incoming.act is MessageAct.GREETING:
            return self._simple_reply(
                incoming,
                MessageAct.GREETING,
                "HELLO",
                "Hello.",
                "The incoming message explicitly identifies a greeting. "
                "A greeting response is appropriate; no factual claim was evaluated.",
                "SOCIAL_RESPONSE",
            )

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
