"""Inspectable reasoning over relationships between communication events.

This analysis is deliberately limited to what event structure and explicit links
warrant. It tracks dialogue obligations and communicative positions; it does
not infer proposition truth, hidden intent, or delivery from generation alone.
"""
from __future__ import annotations

from dataclasses import dataclass

from eru.runtime.communication import CommunicationEvent
from eru.runtime.conversation_state import (
    CommitmentStatus,
    ConversationStateSnapshot,
    QuestionStatus,
    ReferenceStatus,
)


@dataclass(frozen=True)
class DialogueEdge:
    source_event_id: str
    target_event_id: str
    relation: str
    basis: str


@dataclass(frozen=True)
class DialogueFinding:
    code: str
    event_ids: tuple[str, ...]
    explanation: str


@dataclass(frozen=True)
class InterActAnalysis:
    event_count: int
    edges: tuple[DialogueEdge, ...]
    findings: tuple[DialogueFinding, ...]
    active_topic_event_id: str | None

    @property
    def open_question_ids(self) -> tuple[str, ...]:
        return tuple(
            finding.event_ids[0]
            for finding in self.findings
            if finding.code == "OPEN_QUESTION" and finding.event_ids
        )

    @property
    def pending_commitment_ids(self) -> tuple[str, ...]:
        return tuple(
            finding.event_ids[0]
            for finding in self.findings
            if finding.code == "PENDING_COMMITMENT" and finding.event_ids
        )

    @property
    def unresolved_reference_ids(self) -> tuple[str, ...]:
        return tuple(
            finding.event_ids[0]
            for finding in self.findings
            if finding.code in {"UNRESOLVED_REFERENCE", "AMBIGUOUS_REFERENCE"}
            and finding.event_ids
        )

    def explain(self) -> str:
        lines = [
            "INTER-ACT COMMUNICATION ANALYSIS",
            f"Events examined: {self.event_count}",
            f"Explicit event relationships: {len(self.edges)}",
        ]
        for edge in self.edges:
            lines.append(
                f"- {edge.source_event_id} --{edge.relation}--> "
                f"{edge.target_event_id} ({edge.basis})"
            )
        if self.active_topic_event_id is not None:
            lines.append(f"Active declared topic source: {self.active_topic_event_id}")
        if self.findings:
            lines.append("Current dialogue findings:")
            for finding in self.findings:
                ids = ", ".join(finding.event_ids) or "NONE"
                lines.append(f"- {finding.code} [{ids}]: {finding.explanation}")
        else:
            lines.append("No open dialogue obligations or unresolved references were found.")
        lines.append(
            "Boundary: these findings describe dialogue structure and recorded "
            "positions only. They do not establish the truth of communicated "
            "propositions, prove an actor's identity, or imply delivery/receipt."
        )
        return "\n".join(lines)


class InterActReasoner:
    """Build a conservative event-link graph and surface outstanding obligations."""

    _TRANSPORT = {
        "TRANSPORT_HANDOFF",
        "DELIVERY_CONFIRMED",
        "RECEIPT_CONFIRMED",
        "DELIVERY_FAILED",
    }

    def analyze(
        self,
        events: tuple[CommunicationEvent, ...],
        state: ConversationStateSnapshot,
    ) -> InterActAnalysis:
        if not isinstance(events, tuple):
            raise TypeError("events must be an ordered tuple")
        if not isinstance(state, ConversationStateSnapshot):
            raise TypeError("state must be a ConversationStateSnapshot")

        by_id: dict[str, CommunicationEvent] = {}
        order: dict[str, int] = {}
        for index, event in enumerate(events):
            if not isinstance(event, CommunicationEvent):
                raise TypeError("events must contain CommunicationEvent values")
            if not event.event_id:
                raise ValueError("inter-act analysis requires event IDs")
            if event.event_id in by_id:
                raise ValueError("event IDs must be unique")
            by_id[event.event_id] = event
            order[event.event_id] = index

        edges: list[DialogueEdge] = []
        findings: list[DialogueFinding] = []
        for event in events:
            target_id = event.related_event_id
            if target_id is None:
                continue
            target = by_id.get(target_id)
            if target is None:
                findings.append(DialogueFinding(
                    "UNRESOLVED_EVENT_LINK", (event.event_id, target_id),
                    "The event contains an explicit link whose target is absent "
                    "from the supplied history.",
                ))
                continue
            if order[target_id] >= order[event.event_id]:
                findings.append(DialogueFinding(
                    "NON_PRIOR_EVENT_LINK", (event.event_id, target_id),
                    "The explicit link does not point to an earlier event.",
                ))
                continue
            if event.predicate == "ANSWER":
                if target.predicate != "ASK":
                    findings.append(DialogueFinding(
                        "INVALID_ANSWER_TARGET", (event.event_id, target_id),
                        "An ANSWER link targets an event that is not ASK.",
                    ))
                    continue
                if target.actor != event.recipient or target.recipient != event.actor:
                    findings.append(DialogueFinding(
                        "INVALID_ANSWER_PARTICIPANTS", (event.event_id, target_id),
                        "The answer endpoints do not match the original question's "
                        "actor and recipient.",
                    ))
                    continue
                relation = "ANSWERS"
            elif event.predicate in self._TRANSPORT:
                if target.predicate != "GENERATE_RESPONSE":
                    findings.append(DialogueFinding(
                        "INVALID_TRANSPORT_TARGET", (event.event_id, target_id),
                        "A transport event targets something other than a generated response.",
                    ))
                    continue
                relation = "TRANSPORT_STATUS_OF"
            elif event.predicate == "GENERATE_RESPONSE":
                relation = "GENERATED_IN_RESPONSE_TO"
            else:
                relation = "EXPLICITLY_RELATED_TO"
            edges.append(DialogueEdge(
                event.event_id, target_id, relation,
                "related_event_id explicitly recorded on the source event",
            ))

        for question in state.questions:
            if question.status is QuestionStatus.OPEN:
                findings.append(DialogueFinding(
                    "OPEN_QUESTION", (question.source_event_id,),
                    f"Question from {question.asker} remains open; no linked answer "
                    "event has closed it.",
                ))

        for commitment in state.commitments:
            if commitment.status is CommitmentStatus.PENDING:
                findings.append(DialogueFinding(
                    "PENDING_COMMITMENT", (commitment.source_event_id,),
                    f"{commitment.kind} remains pending; no later outcome evidence "
                    "has been recorded.",
                ))

        for reference in state.references:
            if reference.status is ReferenceStatus.UNRESOLVED:
                findings.append(DialogueFinding(
                    "UNRESOLVED_REFERENCE", (reference.reference_id,),
                    "No candidate event has been explicitly selected.",
                ))
            elif reference.status is ReferenceStatus.AMBIGUOUS:
                findings.append(DialogueFinding(
                    "AMBIGUOUS_REFERENCE", (reference.reference_id, *reference.candidate_event_ids),
                    "Multiple candidate events remain; no candidate was selected.",
                ))

        positions: dict[str, dict[str, list[str]]] = {}
        for event in events:
            if event.predicate not in {"AGREE", "DISAGREE"} or not event.content:
                continue
            content_key = " ".join(event.content.split())
            positions.setdefault(content_key, {"AGREE": [], "DISAGREE": []})[
                event.predicate
            ].append(event.event_id)
        for content_key, kinds in positions.items():
            if kinds["AGREE"] and kinds["DISAGREE"]:
                findings.append(DialogueFinding(
                    "DISPUTED_COMMUNICATIVE_POSITION",
                    tuple((*kinds["AGREE"], *kinds["DISAGREE"])),
                    "The same recorded content has both AGREE and DISAGREE "
                    "communication events. This is a disagreement in expressed "
                    "positions, not a determination that either proposition is true.",
                ))

        transport_by_generation: dict[str, list[str]] = {}
        for event in events:
            if event.predicate in self._TRANSPORT and event.related_event_id:
                transport_by_generation.setdefault(event.related_event_id, []).append(
                    event.predicate
                )
        for event in events:
            if event.predicate != "GENERATE_RESPONSE" or not event.event_id:
                continue
            statuses = transport_by_generation.get(event.event_id, [])
            valid_lifecycle_prefixes = {
                ("TRANSPORT_HANDOFF",),
                ("TRANSPORT_HANDOFF", "DELIVERY_CONFIRMED"),
                ("TRANSPORT_HANDOFF", "DELIVERY_FAILED"),
                ("TRANSPORT_HANDOFF", "DELIVERY_CONFIRMED", "RECEIPT_CONFIRMED"),
            }
            if statuses and tuple(statuses) not in valid_lifecycle_prefixes:
                findings.append(DialogueFinding(
                    "INVALID_TRANSPORT_SEQUENCE", (event.event_id,),
                    "Recorded transport events do not follow the required "
                    "handoff, delivery outcome, and optional receipt sequence.",
                ))
            if not statuses:
                findings.append(DialogueFinding(
                    "GENERATED_NOT_HANDED_OFF", (event.event_id,),
                    "A response was generated, but no transport handoff is recorded.",
                ))
            elif "DELIVERY_FAILED" in statuses:
                findings.append(DialogueFinding(
                    "DELIVERY_FAILED", (event.event_id,),
                    "A transport failure was explicitly recorded; delivery did not succeed.",
                ))
            elif "DELIVERY_CONFIRMED" not in statuses:
                findings.append(DialogueFinding(
                    "DELIVERY_UNCONFIRMED", (event.event_id,),
                    "A transport handoff is recorded, but delivery has no terminal outcome.",
                ))
            elif "RECEIPT_CONFIRMED" not in statuses:
                findings.append(DialogueFinding(
                    "RECEIPT_UNCONFIRMED", (event.event_id,),
                    "Delivery is confirmed, but receipt is not.",
                ))

        active_topic = state.active_topic
        return InterActAnalysis(
            len(events),
            tuple(edges),
            tuple(findings),
            active_topic.source_event_id if active_topic else None,
        )
