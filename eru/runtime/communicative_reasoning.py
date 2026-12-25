"""Inspectable first-pass symbolic reasoning about communicative responses.

This module is deliberately bounded: its initial greeting model uses explicit
communicative hypotheses and evaluated response criteria. Scores are rule-based
utility points, not probabilities or evidence of human-like understanding.
"""

from __future__ import annotations

from dataclasses import dataclass

from eru.runtime.message import ConversationMessage, MessageAct


@dataclass(frozen=True)
class CommunicativeIntent:
    label: str
    rationale: str
    weight: int


@dataclass(frozen=True)
class ResponseCandidate:
    label: str
    english: str
    message_act: MessageAct
    cbit_content: str
    rationale: str


@dataclass(frozen=True)
class CriterionResult:
    criterion: str
    value: int
    explanation: str


@dataclass(frozen=True)
class EvaluatedResponse:
    candidate: ResponseCandidate
    criteria: tuple[CriterionResult, ...]
    score: int


@dataclass(frozen=True)
class CommunicativeDecision:
    observed_act: MessageAct
    intent_candidates: tuple[CommunicativeIntent, ...]
    evaluations: tuple[EvaluatedResponse, ...]
    selected: EvaluatedResponse | None
    reasoning: str
    model_limitations: tuple[str, ...]


class CommunicativeReasoner:
    """Evaluate response options against candidate conversational purposes."""

    MODEL_LIMITATIONS = (
        "Intent candidates and evaluation criteria are hand-authored symbolic knowledge.",
        "Scores are ordinal utility points, not calibrated probabilities.",
        "The first version handles greetings only and has no learned social model.",
        "The message act is supplied by the explicit envelope; it is not inferred from text.",
    )

    def reason(self, message: ConversationMessage) -> CommunicativeDecision:
        if message.act is not MessageAct.GREETING:
            raise NotImplementedError("initial communicative reasoning supports GREETING only")

        intents = (
            CommunicativeIntent(
                "INITIATE_OR_CONTINUE_INTERACTION",
                "A greeting conventionally opens or maintains a social exchange.",
                2,
            ),
            CommunicativeIntent(
                "ACKNOWLEDGE_THE_OTHER_PARTICIPANT",
                "The sender may be acknowledging the recipient's presence.",
                1,
            ),
            CommunicativeIntent(
                "POLITE_SOCIAL_CONTACT",
                "The sender may be making a brief polite social contact.",
                1,
            ),
        )
        candidates = (
            ResponseCandidate(
                "ACKNOWLEDGE_INITIATION",
                "Hello.",
                MessageAct.GREETING,
                "(ERU ACKNOWLEDGE_GREETING USER)",
                "Directly acknowledges the greeting without assuming a further topic.",
            ),
            ResponseCandidate(
                "ASK_FOR_TOPIC",
                "What would you like to talk about?",
                MessageAct.ACKNOWLEDGMENT,
                "(ERU INVITE_TOPIC USER)",
                "Acknowledges contact and invites the sender to specify a topic.",
            ),
            ResponseCandidate(
                "IGNORE",
                "",
                MessageAct.ACKNOWLEDGMENT,
                "(ERU CHOOSE_NO_RESPONSE USER)",
                "Leaves the greeting unacknowledged.",
            ),
            ResponseCandidate(
                "CHANGE_TOPIC",
                "Would you like to discuss something else?",
                MessageAct.REQUEST,
                "(ERU SUGGEST_TOPIC_CHANGE USER)",
                "Introduces a topic direction not indicated by the greeting.",
            ),
        )

        # Each criterion evaluates an observable relationship between the
        # candidate and the hypothesized communicative purpose. These are
        # explicit initial model rules, not learned social facts.
        evaluations: list[EvaluatedResponse] = []
        for candidate in candidates:
            criteria: list[CriterionResult] = []
            score = 0
            for intent in intents:
                if intent.label == "INITIATE_OR_CONTINUE_INTERACTION":
                    value, explanation = {
                        "ACKNOWLEDGE_INITIATION": (3, "Acknowledges and reciprocates the interaction opening."),
                        "ASK_FOR_TOPIC": (2, "Acknowledges contact while moving toward a topic."),
                        "IGNORE": (-3, "Does not acknowledge the interaction opening."),
                        "CHANGE_TOPIC": (0, "Continues interaction but adds an unsupported topic direction."),
                    }[candidate.label]
                elif intent.label == "ACKNOWLEDGE_THE_OTHER_PARTICIPANT":
                    value, explanation = {
                        "ACKNOWLEDGE_INITIATION": (2, "Directly acknowledges the sender."),
                        "ASK_FOR_TOPIC": (1, "Acknowledges the sender indirectly while asking for direction."),
                        "IGNORE": (-2, "Provides no acknowledgment."),
                        "CHANGE_TOPIC": (0, "Responds, but does not directly acknowledge the sender."),
                    }[candidate.label]
                else:
                    value, explanation = {
                        "ACKNOWLEDGE_INITIATION": (2, "A brief reciprocal greeting fits polite contact."),
                        "ASK_FOR_TOPIC": (1, "A topic invitation is polite but goes beyond a simple greeting."),
                        "IGNORE": (-2, "A lack of response does not reciprocate the polite contact."),
                        "CHANGE_TOPIC": (-1, "An unsolicited topic change is a poor fit for a simple greeting."),
                    }[candidate.label]
                weighted = value * intent.weight
                score += weighted
                criteria.append(CriterionResult(
                    f"{intent.label} (weight {intent.weight})",
                    weighted,
                    f"{explanation} Raw fit: {value}; weighted contribution: {weighted}.",
                ))
            evaluations.append(EvaluatedResponse(candidate, tuple(criteria), score))

        ranked = tuple(sorted(
            evaluations,
            key=lambda item: (-item.score, item.candidate.label),
        ))
        selected = ranked[0] if ranked else None
        if selected is None:
            reasoning = "No response candidate was available, so no response was selected."
        else:
            lines = [
                "Observed communicative act: GREETING (provided explicitly by the message envelope).",
                "Possible purposes were retained as candidates, not treated as certain facts:",
            ]
            lines.extend(
                f"- {intent.label}: {intent.rationale} (model weight {intent.weight})"
                for intent in intents
            )
            lines.append("Response candidates were evaluated against each possible purpose:")
            for item in ranked:
                lines.append(f"- {item.candidate.label}: total {item.score}.")
                lines.append(f"  - Candidate purpose: {item.candidate.rationale}")
                lines.extend(
                    f"  - {criterion.criterion}: {criterion.explanation}"
                    for criterion in item.criteria
                )
            lines.append(
                f"Selected {selected.candidate.label} because it received the highest "
                f"total ({selected.score}) under these explicit criteria."
            )
            reasoning = "\n".join(lines)
        return CommunicativeDecision(
            message.act, intents, ranked, selected, reasoning, self.MODEL_LIMITATIONS
        )
