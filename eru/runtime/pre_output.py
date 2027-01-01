"""Universal, inspectable review performed immediately before Eru emits a reply.

This layer coordinates three distinct questions:
1. What answer is warranted by the upstream reasoning?
2. How should that answer be communicated?
3. What other constraints or consequences need attention?

It does not invent facts, generate probabilities, infer ethical impacts from prose,
or rewrite the answer. It records the review and leaves semantic conclusions with
the evidence/reasoning components that produced them.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from eru.runtime.output_intelligence import OutputPlan


class OutputDisposition(str, Enum):
    READY = "READY"
    READY_WITH_CAVEATS = "READY_WITH_CAVEATS"
    NO_DRAFT = "NO_DRAFT"


@dataclass(frozen=True)
class ContentDeliberation:
    question: str
    upstream_status: str
    answer_basis: str
    answerability: str
    unresolved_items: tuple[str, ...]


@dataclass(frozen=True)
class CommunicationDeliberation:
    style_id: str
    format_choice: str
    tone_choice: str
    checks: tuple[str, ...]
    concerns: tuple[str, ...]
    output_intent: str = "UNCLASSIFIED"
    output_scope: str = "STANDARD"
    output_format: str = "PROSE"


@dataclass(frozen=True)
class ContextDeliberation:
    incoming_act: str
    outgoing_act: str
    safeguards: tuple[str, ...]
    supplied_context_considerations: tuple[str, ...]
    supplied_ethical_findings: tuple[str, ...]
    ethical_review_required: bool
    ethical_findings_supplied: bool


@dataclass(frozen=True)
class PreOutputDeliberation:
    content: ContentDeliberation
    communication: CommunicationDeliberation
    context: ContextDeliberation
    disposition: OutputDisposition
    draft_preserved: bool = True

    def explain(self) -> str:
        """Return a deterministic, inspectable trace of all three stages."""
        lines = [
            "PRE-OUTPUT DELIBERATION",
            "1. CONTENT — what answer is warranted?",
            f"   Question: {self.content.question}",
            f"   Upstream status: {self.content.upstream_status}",
            f"   Answerability: {self.content.answerability}",
            f"   Basis supplied by upstream reasoning: {self.content.answer_basis or 'none supplied'}",
        ]
        if self.content.unresolved_items:
            lines.append("   Unresolved:")
            lines.extend(f"   - {item}" for item in self.content.unresolved_items)
        lines.extend([
            "2. COMMUNICATION — how should it be said?",
            f"   Style: {self.communication.style_id}",
            f"   Format: {self.communication.format_choice}",
            f"   Tone: {self.communication.tone_choice}",
            f"   Output intent: {self.communication.output_intent}",
            f"   Scope: {self.communication.output_scope}",
            f"   Requested format: {self.communication.output_format}",
            *[f"   Check: {item}" for item in self.communication.checks],
            *[f"   Concern: {item}" for item in self.communication.concerns],
            "3. CONTEXT — what else matters?",
            f"   Incoming act: {self.context.incoming_act}",
            f"   Outgoing act: {self.context.outgoing_act}",
            *[f"   Safeguard: {item}" for item in self.context.safeguards],
            *[f"   Context supplied: {item}" for item in self.context.supplied_context_considerations],
            *[f"   Ethical finding supplied: {item}" for item in self.context.supplied_ethical_findings],
            f"   Ethical review required: {self.context.ethical_review_required}",
            f"   Ethical findings supplied: {self.context.ethical_findings_supplied}",
            f"Disposition: {self.disposition.value}",
            f"Original draft preserved: {self.draft_preserved}",
        ])
        return "\n".join(lines)


class PreOutputDeliberator:
    """Run the universal three-stage review without changing the proposed draft."""

    UNCERTAIN_STATUSES = frozenset({
        "UNKNOWN", "UNSUPPORTED", "CONFLICT", "CONFLICTING",
        "NOT_ENTAILED", "NOT_ANSWERED", "NEEDS_REVIEW",
        "UNSUPPORTED_ACT", "ASSERTION_NEEDS_REVIEW", "QUESTION_NEEDS_REVIEW",
        "INFERRED_PROVISIONAL", "PROVISIONAL", "INTEGRITY_FAILURE",
        "UNRESOLVED", "BUDGET_EXHAUSTED", "UNKNOWN_TASK",
        "AMBIGUOUS_TASK_REFERENCE", "NOT_ESTABLISHED", "UNVERIFIED",
        "COMPOSITION_BACKEND_UNAVAILABLE",
    })

    def review(
        self,
        *,
        question: str,
        draft: str,
        upstream_status: str,
        answer_basis: str,
        incoming_act: str,
        outgoing_act: str,
        style_id: str = "dry_analytical",
        context_considerations: tuple[str, ...] = (),
        ethical_findings: tuple[str, ...] = (),
        ethical_review_required: bool = False,
        output_plan: OutputPlan | None = None,
    ) -> PreOutputDeliberation:
        values = {
            "question": question,
            "upstream_status": upstream_status,
            "incoming_act": incoming_act,
            "outgoing_act": outgoing_act,
            "style_id": style_id,
        }
        for name, value in values.items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty text")
        if not isinstance(draft, str):
            raise TypeError("draft must be text")
        if not isinstance(answer_basis, str):
            raise TypeError("answer_basis must be text")
        if not isinstance(ethical_review_required, bool):
            raise TypeError("ethical_review_required must be a bool")
        if output_plan is not None and not isinstance(output_plan, OutputPlan):
            raise TypeError("output_plan must be an OutputPlan or None")
        context_considerations = self._clean_items(
            context_considerations, "context_considerations"
        )
        ethical_findings = self._clean_items(ethical_findings, "ethical_findings")

        status = upstream_status.strip().upper()
        unresolved: list[str] = []
        if status in self.UNCERTAIN_STATUSES:
            unresolved.append(
                f"Upstream status {status} does not support an unqualified definite answer."
            )
        if not answer_basis.strip():
            unresolved.append("No upstream reasoning basis was supplied.")
        answerability = (
            "NO_DRAFT" if not draft.strip()
            else "LIMITED_OR_UNRESOLVED" if unresolved
            else "UPSTREAM_RESULT_AVAILABLE"
        )
        content = ContentDeliberation(
            question=question.strip(),
            upstream_status=status,
            answer_basis=answer_basis.strip(),
            answerability=answerability,
            unresolved_items=tuple(unresolved),
        )

        communication_checks = [
            "The draft is checked for presence and is not silently rewritten.",
            "The selected style affects presentation only, never evidence or truth status.",
        ]
        communication_concerns: list[str] = []
        if not draft.strip():
            communication_concerns.append("The proposed response is empty.")
        if status in self.UNCERTAIN_STATUSES:
            communication_concerns.append(
                "The wording must preserve the uncertainty or limitation represented by the upstream status."
            )
        communication = CommunicationDeliberation(
            style_id=style_id.strip(),
            format_choice=(output_plan.format.value if output_plan else "plain_direct_response"),
            tone_choice="clear, direct, and proportionate to the requested intent and scope",
            checks=tuple(communication_checks),
            concerns=tuple(communication_concerns),
            output_intent=(output_plan.intent.value if output_plan else "UNCLASSIFIED"),
            output_scope=(output_plan.scope.value if output_plan else "STANDARD"),
            output_format=(output_plan.format.value if output_plan else "PROSE"),
        )

        safeguards: list[str] = []
        if incoming_act.strip().upper() == "ASSERTION":
            safeguards.append(
                "A user assertion is testimony/evidence; this review does not promote it to established truth."
            )
        if status == "EVIDENCE_RECORDED":
            safeguards.append(
                "Evidence recording is distinct from establishing that the proposition is true."
            )
        if status in self.UNCERTAIN_STATUSES:
            safeguards.append(
                "Do not fill missing evidence or resolve conflicts by inventing facts."
            )
        if outgoing_act.strip().upper() == "CLARIFICATION":
            safeguards.append(
                "Keep the response focused on the missing information or unsupported input."
            )
        if ethical_findings:
            safeguards.append(
                "Supplied ethical findings are inputs for review, not proof that every ethical issue has been covered."
            )
        else:
            safeguards.append(
                "No explicit ethical-impact findings were supplied; this stage will not invent them from the message text."
            )
        if not context_considerations:
            safeguards.append(
                "No additional consequence/context assessment was supplied by an upstream component."
            )
        context = ContextDeliberation(
            incoming_act=incoming_act.strip().upper(),
            outgoing_act=outgoing_act.strip().upper(),
            safeguards=tuple(safeguards),
            supplied_context_considerations=context_considerations,
            supplied_ethical_findings=ethical_findings,
            ethical_review_required=ethical_review_required,
            ethical_findings_supplied=bool(ethical_findings),
        )

        if not draft.strip():
            disposition = OutputDisposition.NO_DRAFT
        elif unresolved or (ethical_review_required and not ethical_findings):
            disposition = OutputDisposition.READY_WITH_CAVEATS
        else:
            disposition = OutputDisposition.READY
        return PreOutputDeliberation(
            content=content,
            communication=communication,
            context=context,
            disposition=disposition,
            draft_preserved=True,
        )

    @staticmethod
    def _clean_items(values: tuple[str, ...], name: str) -> tuple[str, ...]:
        if not isinstance(values, tuple):
            raise TypeError(f"{name} must be a tuple of strings")
        cleaned = tuple(value.strip() for value in values)
        if any(not value for value in cleaned):
            raise ValueError(f"{name} must not contain empty strings")
        return cleaned
