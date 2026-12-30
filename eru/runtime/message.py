"""Explicit conversational message envelopes, separate from proposition CBITs.

A message act describes what a speaker is doing. Its content carries the
meaning being communicated and may be a proposition, a question pattern, a
request, or non-propositional content such as a greeting.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re


class MessageAct(str, Enum):
    """Communicative acts supported by the runtime envelope."""

    ASSERTION = "ASSERTION"
    QUESTION = "QUESTION"
    GREETING = "GREETING"
    REQUEST = "REQUEST"
    DISAGREEMENT = "DISAGREEMENT"
    ACKNOWLEDGMENT = "ACKNOWLEDGMENT"
    THANKS = "THANKS"
    GOODBYE = "GOODBYE"
    CLARIFICATION = "CLARIFICATION"
    ANSWER = "ANSWER"
    INFORM = "INFORM"
    REPORT = "REPORT"
    EXPLAIN = "EXPLAIN"
    AGREE = "AGREE"
    APOLOGIZE = "APOLOGIZE"
    PROMISE = "PROMISE"
    OFFER = "OFFER"
    ACCEPT = "ACCEPT"
    REFUSE = "REFUSE"
    SUGGEST = "SUGGEST"
    INVITE = "INVITE"
    COMMAND = "COMMAND"
    JOKE = "JOKE"
    COMPLAIN = "COMPLAIN"
    PRAISE = "PRAISE"
    INTERRUPT = "INTERRUPT"
    REPEAT = "REPEAT"
    REPHRASE = "REPHRASE"
    CHANGE_TOPIC = "CHANGE_TOPIC"
    CORRECT = "CORRECT"


@dataclass(frozen=True)
class ConversationMessage:
    """One explicit message, not itself a truth-bearing proposition."""

    act: MessageAct
    content: str
    speaker: str = "USER"

    def __post_init__(self) -> None:
        if not self.speaker.strip():
            raise ValueError("message speaker must not be empty")
        if not self.content.strip() and self.act not in {
            MessageAct.GREETING,
            MessageAct.THANKS,
            MessageAct.GOODBYE,
            MessageAct.ACKNOWLEDGMENT,
            MessageAct.APOLOGIZE,
            MessageAct.INTERRUPT,
            MessageAct.ACCEPT,
            MessageAct.REFUSE,
            MessageAct.INVITE,
            MessageAct.CHANGE_TOPIC,
        }:
            raise ValueError(f"{self.act.value} message content must not be empty")


_SIMPLE_HEADER = re.compile(r"^([A-Z][A-Z_]*)\s*:\s*(.*)$", re.IGNORECASE | re.DOTALL)
_FIELD_HEADER = re.compile(r"^(SPEAKER|ACT|CONTENT)\s*:\s*(.*)$", re.IGNORECASE)


def parse_message(text: str, *, default_speaker: str = "USER") -> ConversationMessage:
    """Parse an explicit ACT: content envelope; punctuation never selects the act.

    Compact form: QUESTION: (DOG CAN FLY)

    Expanded form:
        MESSAGE:
        SPEAKER: USER
        ACT: QUESTION
        CONTENT:
        (DOG CAN FLY)
    """
    source = text.strip()
    if not source:
        raise ValueError("message must not be empty")

    lines = source.splitlines()
    if lines and lines[0].strip().upper() == "MESSAGE:":
        return _parse_expanded(lines[1:], default_speaker=default_speaker)

    match = _SIMPLE_HEADER.fullmatch(source)
    if match is None:
        raise ValueError("message needs an explicit act, for example QUESTION: (DOG CAN FLY)")
    act_text, content = match.groups()
    return ConversationMessage(
        act=_parse_act(act_text),
        content=content.strip(),
        speaker=default_speaker.strip().upper(),
    )


def _parse_expanded(lines: list[str], *, default_speaker: str) -> ConversationMessage:
    speaker = default_speaker
    act: MessageAct | None = None
    content_lines: list[str] = []
    reading_content = False

    for line in lines:
        if reading_content:
            content_lines.append(line)
            continue
        match = _FIELD_HEADER.fullmatch(line.strip())
        if match is None:
            if line.strip():
                raise ValueError(f"unexpected message-envelope line: {line.strip()}")
            continue
        field, value = match.groups()
        field = field.upper()
        if field == "SPEAKER":
            if not value.strip():
                raise ValueError("message speaker must not be empty")
            speaker = value.strip().upper()
        elif field == "ACT":
            if act is not None:
                raise ValueError("message envelope contains more than one ACT")
            act = _parse_act(value.strip())
        else:
            if act is None:
                raise ValueError("ACT must appear before CONTENT")
            reading_content = True
            if value:
                content_lines.append(value)

    if act is None:
        raise ValueError("message envelope is missing ACT")
    content = "\n".join(content_lines).strip()
    return ConversationMessage(act=act, content=content, speaker=speaker)


def _parse_act(value: str) -> MessageAct:
    try:
        return MessageAct(value.strip().upper())
    except ValueError as error:
        allowed = ", ".join(act.value for act in MessageAct)
        raise ValueError(f"unsupported message act {value!r}; expected one of: {allowed}") from error


def format_message(message: ConversationMessage, *, expanded: bool = False) -> str:
    """Serialize a message without converting or interpreting its content."""
    if not expanded:
        return f"{message.act.value}: {message.content}"
    return (
        "MESSAGE:\n"
        f"SPEAKER: {message.speaker.upper()}\n"
        f"ACT: {message.act.value}\n"
        "CONTENT:\n"
        f"{message.content}"
    )
