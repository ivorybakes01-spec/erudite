"""Predicate-specific communicative actions; events are not truth claims."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import Mapping
from eru.runtime.message import ConversationMessage, MessageAct

class EvidenceOrigin(str, Enum):
    OBSERVED = "OBSERVED"
    GENERATED = "GENERATED"
    REPORTED = "REPORTED"
    INFERRED = "INFERRED"

class ActorAttribution(str, Enum):
    """Confidence in who performed an observed communication action."""
    DECLARED = "DECLARED"
    VERIFIED = "VERIFIED"
    INTERNAL = "INTERNAL"
    UNKNOWN = "UNKNOWN"


class ContentRequirement(str, Enum):
    NONE = "NONE"
    OPTIONAL = "OPTIONAL"
    REQUIRED = "REQUIRED"

@dataclass(frozen=True)
class ActionSpec:
    predicate: str
    content: ContentRequirement
    fourth_role: str | None = None
    fourth_required: bool = False

ACTION_SPECS: Mapping[MessageAct, ActionSpec] = {
    MessageAct.ASSERTION: ActionSpec("ASSERT", ContentRequirement.REQUIRED, "CONTENT", True),
    MessageAct.QUESTION: ActionSpec("ASK", ContentRequirement.REQUIRED, "QUESTION", True),
    MessageAct.GREETING: ActionSpec("GREET", ContentRequirement.OPTIONAL),
    MessageAct.REQUEST: ActionSpec("REQUEST", ContentRequirement.REQUIRED, "REQUESTED_ACTION", True),
    MessageAct.DISAGREEMENT: ActionSpec("DISAGREE", ContentRequirement.REQUIRED, "POSITION", True),
    MessageAct.ACKNOWLEDGMENT: ActionSpec("ACKNOWLEDGE", ContentRequirement.OPTIONAL, "ACKNOWLEDGED_EVENT"),
    MessageAct.THANKS: ActionSpec("THANK", ContentRequirement.OPTIONAL),
    MessageAct.GOODBYE: ActionSpec("FAREWELL", ContentRequirement.OPTIONAL),
    MessageAct.CLARIFICATION: ActionSpec("CLARIFY", ContentRequirement.REQUIRED, "CLARIFIES", True),
    MessageAct.ANSWER: ActionSpec("ANSWER", ContentRequirement.REQUIRED, "ANSWERS"),
    MessageAct.INFORM: ActionSpec("INFORM", ContentRequirement.REQUIRED, "CONTENT", True),
    MessageAct.REPORT: ActionSpec("REPORT", ContentRequirement.REQUIRED, "REPORTED_CONTENT", True),
    MessageAct.EXPLAIN: ActionSpec("EXPLAIN", ContentRequirement.REQUIRED, "EXPLANATION", True),
    MessageAct.AGREE: ActionSpec("AGREE", ContentRequirement.REQUIRED, "POSITION", True),
    MessageAct.APOLOGIZE: ActionSpec("APOLOGIZE", ContentRequirement.OPTIONAL),
    MessageAct.PROMISE: ActionSpec("PROMISE", ContentRequirement.REQUIRED, "PROMISED_ACTION", True),
    MessageAct.OFFER: ActionSpec("OFFER", ContentRequirement.REQUIRED, "OFFERED_ACTION", True),
    MessageAct.ACCEPT: ActionSpec("ACCEPT", ContentRequirement.OPTIONAL, "ACCEPTED_ITEM"),
    MessageAct.REFUSE: ActionSpec("REFUSE", ContentRequirement.OPTIONAL, "REFUSED_ITEM"),
    MessageAct.SUGGEST: ActionSpec("SUGGEST", ContentRequirement.REQUIRED, "SUGGESTION", True),
    MessageAct.INVITE: ActionSpec("INVITE", ContentRequirement.OPTIONAL, "INVITATION"),
    MessageAct.COMMAND: ActionSpec("COMMAND", ContentRequirement.REQUIRED, "COMMANDED_ACTION", True),
    MessageAct.JOKE: ActionSpec("JOKE", ContentRequirement.REQUIRED, "JOKE_CONTENT", True),
    MessageAct.COMPLAIN: ActionSpec("COMPLAIN", ContentRequirement.REQUIRED, "COMPLAINT", True),
    MessageAct.PRAISE: ActionSpec("PRAISE", ContentRequirement.REQUIRED, "PRAISE_CONTENT", True),
    MessageAct.INTERRUPT: ActionSpec("INTERRUPT", ContentRequirement.OPTIONAL),
    MessageAct.REPEAT: ActionSpec("REPEAT", ContentRequirement.REQUIRED, "REPEATED_CONTENT", True),
    MessageAct.REPHRASE: ActionSpec("REPHRASE", ContentRequirement.REQUIRED, "REPHRASED_CONTENT", True),
    MessageAct.CHANGE_TOPIC: ActionSpec("CHANGE_TOPIC", ContentRequirement.OPTIONAL, "NEW_TOPIC"),
    MessageAct.CORRECT: ActionSpec("CORRECT", ContentRequirement.REQUIRED, "CORRECTION", True),
}

@dataclass(frozen=True)
class CommunicationEvent:
    predicate: str
    actor: str
    recipient: str
    content: str | None = None
    fourth_role: str | None = None
    fourth_value: str | None = None
    origin: EvidenceOrigin = EvidenceOrigin.REPORTED
    event_id: str | None = None
    related_event_id: str | None = None
    actor_attribution: ActorAttribution = ActorAttribution.DECLARED
    attribution_evidence_ref: str | None = None

    def __post_init__(self) -> None:
        for name in ("predicate", "actor", "recipient"):
            value = getattr(self, name)
            if not value or not value.replace("_", "").isalnum():
                raise ValueError(f"{name} must be a non-empty CBit token")
        if (self.fourth_role is None) != (self.fourth_value is None):
            raise ValueError("fourth role and value must both be present or both absent")
        if not isinstance(self.actor_attribution, ActorAttribution):
            raise TypeError("actor_attribution must be an ActorAttribution")
        if self.actor_attribution is ActorAttribution.VERIFIED and not self.attribution_evidence_ref:
            raise ValueError("verified actor attribution requires an evidence reference")
        if self.actor_attribution is not ActorAttribution.VERIFIED and self.attribution_evidence_ref:
            raise ValueError("attribution evidence reference is only valid for VERIFIED attribution")

    @classmethod
    def from_message(cls, message: ConversationMessage, *, recipient: str = "ERU",
                     origin: EvidenceOrigin = EvidenceOrigin.REPORTED,
                     event_id: str | None = None,
                     related_event_id: str | None = None,
                     actor_attribution: ActorAttribution = ActorAttribution.DECLARED,
                     attribution_evidence_ref: str | None = None) -> "CommunicationEvent":
        spec = ACTION_SPECS[message.act]
        content = message.content.strip() or None
        if spec.content is ContentRequirement.REQUIRED and content is None:
            raise ValueError(f"{message.act.value} requires content")
        if spec.content is ContentRequirement.NONE and content is not None:
            raise ValueError(f"{message.act.value} does not accept content")
        fourth = related_event_id if spec.fourth_role == "ANSWERS" else (
            _content_reference(message, content)
            if spec.fourth_role and content else None)
        if spec.fourth_required and fourth is None:
            raise ValueError(f"{message.act.value} requires {spec.fourth_role}")
        return cls(spec.predicate, message.speaker.upper(), recipient.upper(), content,
                   spec.fourth_role if fourth is not None else None, fourth,
                   origin, event_id, related_event_id, actor_attribution, attribution_evidence_ref)

    @classmethod
    def generated_response(cls, message: ConversationMessage, *, recipient: str,
                           event_id: str, related_event_id: str | None = None
                           ) -> "CommunicationEvent":
        """Record Eru composing a response without claiming it was delivered."""
        return cls(
            predicate="GENERATE_RESPONSE",
            actor="ERU",
            recipient=recipient.upper(),
            content=message.content.strip() or None,
            fourth_role="INTENDED_ACT",
            fourth_value=ACTION_SPECS[message.act].predicate,
            origin=EvidenceOrigin.GENERATED,
            event_id=event_id,
            related_event_id=related_event_id,
            actor_attribution=ActorAttribution.INTERNAL,
        )

    @classmethod
    def transport_event(cls, predicate: str, *, related_event_id: str,
                        recipient: str, event_id: str,
                        content: str | None = None) -> "CommunicationEvent":
        """Represent an explicit transport lifecycle observation."""
        allowed = {
            "TRANSPORT_HANDOFF", "DELIVERY_CONFIRMED",
            "RECEIPT_CONFIRMED", "DELIVERY_FAILED",
        }
        if predicate not in allowed:
            raise ValueError("unsupported transport lifecycle predicate")
        if not related_event_id:
            raise ValueError("transport event must reference a generated event")
        return cls(
            predicate=predicate, actor="ERU", recipient=recipient.upper(),
            content=content, fourth_role="RELATED_GENERATION",
            fourth_value=related_event_id, origin=EvidenceOrigin.OBSERVED,
            event_id=event_id, related_event_id=related_event_id,
            actor_attribution=ActorAttribution.INTERNAL,
        )

    def to_cbit(self) -> str:
        fourth = ""
        if self.fourth_role is not None:
            fourth = f" FOURTH={self.fourth_role}:{self.fourth_value}"
        return f"({self.actor} {self.predicate} {self.recipient}{fourth})"

    @property
    def occurrence_established(self) -> bool:
        """Whether this action was directly observed or generated by Eru."""
        return self.origin in {EvidenceOrigin.OBSERVED, EvidenceOrigin.GENERATED}

    def explain(self) -> str:
        event_id = self.event_id or "UNASSIGNED"
        if self.origin is EvidenceOrigin.OBSERVED:
            occurrence = (
                "OCCURRENCE: ESTABLISHED. This communicative action itself "
                "occurred in the directly observed interaction."
            )
        elif self.origin is EvidenceOrigin.GENERATED:
            occurrence = (
                "OCCURRENCE: ESTABLISHED AS GENERATED. Eru generated this "
                "response representation. The intended communicative act was not "
                "thereby performed; external delivery or receipt is not established."
            )
        elif self.origin is EvidenceOrigin.REPORTED:
            occurrence = (
                "OCCURRENCE: REPORTED, not directly observed. The report that "
                "this communicative action occurred may be mistaken or false."
            )
        else:
            occurrence = (
                "OCCURRENCE: INFERRED, not directly observed. The inference "
                "that this communicative action occurred may be mistaken."
            )
        return (f"COMMUNICATION EVENT: {self.to_cbit()}\n"
                f"EVENT_ID: {event_id}\n"
                f"ACTOR ATTRIBUTION: {self.actor_attribution.value}"
                + (f" (evidence={self.attribution_evidence_ref})"
                   if self.attribution_evidence_ref else "")
                + f"\n{occurrence}\n"
                f"CONTENT: {self.content or 'NONE'}\n"
                "CONTENT STATUS: The occurrence of the communicative action "
                "does not establish the truth of a proposition it communicates. "
                "Evaluate communicated content separately."
                + (f"\nRELATED_EVENT: {self.related_event_id}"
                   if self.related_event_id else ""))

def _content_reference(message: ConversationMessage, content: str) -> str:
    """Preserve a simple nested CBit as structure; tokenize ordinary text only."""
    candidate = content.strip()
    # The message envelope uses an explicit ASK prefix before question CBit content.
    if message.act is MessageAct.QUESTION and candidate.upper().startswith("ASK "):
        candidate = candidate[4:].strip()
    if candidate.startswith("(") and candidate.endswith(")"):
        # Import locally to keep the communication schema independent at module load.
        from eru.runtime.cbit_conversation import parse_cbit_tuple

        try:
            parsed = parse_cbit_tuple(candidate)
        except ValueError:
            # Parenthesized content is not necessarily a proposition CBit:
            # it may be an action phrase or an open-slot query pattern.
            # Preserve it as an explicit content reference without weakening
            # the canonical CBit parser or inventing missing components.
            return _token(candidate)
        if (
            parsed.extra_value is not None
            or parsed.extra_proposition is not None
            or parsed.modifier is not None
            or parsed.frequency is not None
            or parsed.prevalence is not None
            or parsed.data is not None
        ):
            raise ValueError("communication content references must be simple CBit triples")
        return candidate
    return _token(content)

def _token(value: str) -> str:
    raw = value.strip().upper()
    if raw.startswith("(") and raw.endswith(")"):
        raw = "CBIT_" + "_".join(raw[1:-1].split())
    else:
        raw = "_".join(raw.split())
    # Preserve an open query slot instead of silently deleting its marker.
    raw = raw.replace("?", "_QUESTION_MARK_")
    token = "".join(c for c in raw if c.isalnum() or c == "_")
    token = "_".join(part for part in token.split("_") if part)
    if not token:
        raise ValueError("content cannot be represented as a CBit reference")
    return token
