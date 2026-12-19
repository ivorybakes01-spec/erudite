"""Explicit communication plans; no text generation or message delivery."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from enum import Enum
from uuid import uuid4

from eru.knowledge.core.semantic_core import (
    Concept,
    Polarity,
    PropositionAssessment,
    PropositionId,
)
from eru.knowledge.core.triple_reasoner import ExplanationReport, TripleReasoner
from eru.knowledge.core.triple_rules import TriplePattern, TripleRuleEngine


class CommunicationMode(str, Enum):
    FACTUAL = "FACTUAL"
    FICTION = "FICTION"
    HUMOR = "HUMOR"
    DECEPTIVE = "DECEPTIVE"


class CommunicationTiming(str, Enum):
    RESPOND_NOW = "RESPOND_NOW"
    DEFER = "DEFER"
    WAIT_FOR_INPUT = "WAIT_FOR_INPUT"
    NO_RESPONSE = "NO_RESPONSE"


class CommunicationStatus(str, Enum):
    PLANNED = "PLANNED"
    BLOCKED = "BLOCKED"


@dataclass(frozen=True)
class CommunicationPlan:
    id: str
    recipient_id: str
    intended_goal: str
    context: str | None
    tone: str
    voice_profile: str
    timing: CommunicationTiming
    mode: CommunicationMode
    selected_proposition_ids: tuple[str, ...]
    disclose_uncertainty: bool
    draft_text: str | None
    framing_label: str | None
    status: CommunicationStatus
    note: str


@dataclass(frozen=True)
class FactualDraft:
    """A transparent, non-persisted rendering of selected proposition records."""

    text: str
    selected_proposition_ids: tuple[str, ...]
    context: str | None
    disclose_uncertainty: bool
    basis: tuple[ExplanationReport, ...]


@dataclass(frozen=True)
class FactualResponse:
    """A bounded answer attempt with explicit query and omission reporting."""

    draft: FactualDraft | None
    query_predicate: str
    context: str | None
    matching_count: int
    omitted_proposition_ids: tuple[str, ...]
    withheld_inferred_ids: tuple[str, ...]
    reason: str | None


class CommunicationLedger:
    """Persist explicit communication choices while preserving claim provenance."""

    FORMAT = "eru.communication-ledger"
    VERSION = 1

    def __init__(self) -> None:
        self._plans: dict[str, CommunicationPlan] = {}

    @staticmethod
    def answer_factual_query(
        reasoner: TripleReasoner,
        rule_engine: TripleRuleEngine,
        query: TriplePattern,
        *,
        context: str | None,
        disclose_uncertainty: bool,
        max_claims: int = 10,
    ) -> FactualResponse:
        """Select exact supported query matches and draft only cited propositions."""
        if not isinstance(query, TriplePattern):
            raise TypeError("query must be a TriplePattern")
        if not isinstance(disclose_uncertainty, bool):
            raise TypeError("disclose_uncertainty must be a bool")
        if (
            isinstance(max_claims, bool)
            or not isinstance(max_claims, int)
            or max_claims < 1
        ):
            raise ValueError("max_claims must be positive")
        if (
            (query.context_is_set or query.context is not None)
            and query.context != context
        ):
            raise ValueError("query context must match the requested context")

        bounded_query = replace(query, context=context, context_is_set=True)
        matches = rule_engine.match(bounded_query, supported_only=True)
        matching_ids = tuple(item.triple_id for item in matches)
        inferred_ids = tuple(
            item
            for item in matching_ids
            if reasoner.core.assessment_for(item) is PropositionAssessment.INFERRED
        )
        withheld_inferred = (
            ()
            if disclose_uncertainty
            else tuple(str(item) for item in inferred_ids)
        )
        eligible_ids = tuple(
            item
            for item in matching_ids
            if disclose_uncertainty
            or reasoner.core.assessment_for(item) is PropositionAssessment.SUPPORTED
        )
        chosen_ids = eligible_ids[:max_claims]
        omitted_ids = tuple(str(item) for item in eligible_ids[max_claims:])
        draft = (
            CommunicationLedger.draft_factual_response(
                reasoner,
                chosen_ids,
                context=context,
                disclose_uncertainty=disclose_uncertainty,
                max_claims=max_claims,
            )
            if chosen_ids
            else None
        )
        reason = None
        if draft is None:
            reason = (
                "Only inferred matches were found; enable uncertainty disclosure "
                "to include them."
                if withheld_inferred
                else "No supported proposition matches this query in the requested context."
            )
        return FactualResponse(
            draft,
            query.predicate,
            context,
            len(matching_ids),
            omitted_ids,
            withheld_inferred,
            reason,
        )

    @staticmethod
    def draft_factual_response(
        reasoner: TripleReasoner,
        selected_proposition_ids: tuple[PropositionId, ...],
        *,
        context: str | None,
        disclose_uncertainty: bool,
        max_claims: int = 20,
    ) -> FactualDraft:
        """Render selected supported records without interpreting their predicates."""
        if not selected_proposition_ids:
            raise ValueError("factual drafts must select at least one proposition")
        if (
            isinstance(max_claims, bool)
            or not isinstance(max_claims, int)
            or max_claims < 1
        ):
            raise ValueError("max_claims must be positive")
        if len(selected_proposition_ids) > max_claims:
            raise ValueError("selected propositions exceed the factual-draft claim limit")
        if not isinstance(disclose_uncertainty, bool):
            raise TypeError("disclose_uncertainty must be a bool")
        selected_ids = tuple(dict.fromkeys(str(item) for item in selected_proposition_ids))
        if len(selected_ids) != len(selected_proposition_ids):
            raise ValueError("selected proposition IDs must be unique")

        _validate_selected_sources(
            reasoner,
            selected_ids,
            context=context,
            disclose_uncertainty=disclose_uncertainty,
        )
        lines: list[str] = []
        for value in selected_ids:
            proposition_id = PropositionId(value)
            proposition = reasoner.core.get_proposition(proposition_id)
            if proposition is None:
                raise RuntimeError("validated communication proposition disappeared")
            if (
                len(proposition.arguments) != 2
                or proposition.subject is None
                or proposition.object is None
                or proposition.data is not None
                or proposition.polarity is Polarity.UNRESOLVED
            ):
                raise ValueError(
                    "factual drafting currently supports only resolved, two-argument propositions"
                )
            subject = reasoner.core.resolve_referent(proposition.subject)
            obj = reasoner.core.resolve_referent(proposition.object)
            if not isinstance(subject, Concept) or not isinstance(obj, Concept):
                raise ValueError(
                    "factual drafting currently supports concept-valued subject and object"
                )
            subject_label = subject.label or str(subject.id)
            object_label = obj.label or str(obj.id)
            relation = proposition.predicate.strip()
            statement = (
                f"[{proposition.scope.value}/{proposition.quantification.value}] "
                f"{json.dumps(subject_label, ensure_ascii=True)} "
                f"[{json.dumps(relation, ensure_ascii=True)}] "
                f"{json.dumps(object_label, ensure_ascii=True)}"
            )
            if proposition.polarity is Polarity.NEGATIVE:
                statement = f"NOT ({statement})"
            assessment = reasoner.core.assessment_for(proposition_id)
            if assessment is PropositionAssessment.INFERRED:
                prefix = "Inferred, not directly asserted: "
            else:
                prefix = "Supported record: "
            lines.append(f"{prefix}{statement}.")

        explanations = tuple(
            reasoner.explainability(PropositionId(value))
            for value in selected_ids
        )
        return FactualDraft(
            "\n".join(lines),
            selected_ids,
            context,
            disclose_uncertainty,
            explanations,
        )

    def plan(
        self,
        reasoner: TripleReasoner,
        recipient_id: str,
        intended_goal: str,
        *,
        context: str | None,
        tone: str,
        voice_profile: str,
        timing: CommunicationTiming,
        mode: CommunicationMode,
        selected_proposition_ids: tuple[PropositionId, ...],
        disclose_uncertainty: bool,
        draft_text: str | None,
        framing_label: str | None,
    ) -> CommunicationPlan:
        _require_text(recipient_id, "recipient ID")
        _require_text(intended_goal, "communication goal")
        _require_text(tone, "tone")
        _require_text(voice_profile, "voice profile")
        if not isinstance(timing, CommunicationTiming):
            raise TypeError("timing must be a CommunicationTiming")
        if not isinstance(mode, CommunicationMode):
            raise TypeError("mode must be a CommunicationMode")
        if not isinstance(disclose_uncertainty, bool):
            raise TypeError("disclose_uncertainty must be a bool")
        selected_ids = tuple(dict.fromkeys(str(item) for item in selected_proposition_ids))
        if len(selected_ids) != len(selected_proposition_ids):
            raise ValueError("selected proposition IDs must be unique")
        if draft_text is not None and not isinstance(draft_text, str):
            raise TypeError("draft text must be a string or None")
        if framing_label is not None and not isinstance(framing_label, str):
            raise TypeError("framing label must be a string or None")

        if timing is CommunicationTiming.NO_RESPONSE:
            if selected_ids or (draft_text is not None and draft_text.strip()):
                raise ValueError("no-response plans cannot select information or include draft text")
        elif mode is not CommunicationMode.DECEPTIVE:
            if draft_text is None or not draft_text.strip():
                raise ValueError("a response plan requires caller-provided draft text")

        if mode in {CommunicationMode.FICTION, CommunicationMode.HUMOR}:
            _require_text(framing_label or "", "explicit fiction/humor framing label")

        status = CommunicationStatus.PLANNED
        note = "Caller-authored plan only; no message was generated or sent."
        stored_draft = None if draft_text is None else draft_text.strip()
        if mode is CommunicationMode.DECEPTIVE:
            status = CommunicationStatus.BLOCKED
            note = "Deceptive framing is blocked; use honest or explicitly labeled fiction/humor."
            stored_draft = None
        elif mode is CommunicationMode.FACTUAL and timing is not CommunicationTiming.NO_RESPONSE:
            if not selected_ids:
                raise ValueError("factual plans must select source propositions")
        if mode is not CommunicationMode.DECEPTIVE:
            _validate_selected_sources(
                reasoner, selected_ids, context=context,
                disclose_uncertainty=disclose_uncertainty,
            )

        plan = CommunicationPlan(
            str(uuid4()), recipient_id, intended_goal.strip(), context,
            tone.strip(), voice_profile.strip(), timing, mode,
            () if mode is CommunicationMode.DECEPTIVE else selected_ids,
            disclose_uncertainty, stored_draft,
            None if framing_label is None else framing_label.strip(),
            status, note,
        )
        self._plans[plan.id] = plan
        return plan

    def get(self, plan_id: str) -> CommunicationPlan:
        try:
            return self._plans[plan_id]
        except KeyError:
            raise KeyError(f"unknown communication plan: {plan_id}") from None

    @property
    def plans(self) -> tuple[CommunicationPlan, ...]:
        return tuple(self._plans.values())

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "plans": [
                {
                    "id": item.id,
                    "recipient_id": item.recipient_id,
                    "intended_goal": item.intended_goal,
                    "context": item.context,
                    "tone": item.tone,
                    "voice_profile": item.voice_profile,
                    "timing": item.timing.value,
                    "mode": item.mode.value,
                    "selected_proposition_ids": list(item.selected_proposition_ids),
                    "disclose_uncertainty": item.disclose_uncertainty,
                    "draft_text": item.draft_text,
                    "framing_label": item.framing_label,
                    "status": item.status.value,
                    "note": item.note,
                }
                for item in self._plans.values()
            ],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "CommunicationLedger":
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported communication snapshot")
        raw_plans = payload.get("plans")
        if not isinstance(raw_plans, list):
            raise TypeError("communication plans must be a list")
        ledger = cls()
        for raw in raw_plans:
            if not isinstance(raw, dict):
                raise TypeError("communication plan entries must be objects")
            if not isinstance(raw.get("disclose_uncertainty"), bool):
                raise TypeError("communication disclosure flag must be a bool")
            selected = raw.get("selected_proposition_ids")
            if not isinstance(selected, list):
                raise TypeError("communication selected proposition IDs must be a list")
            item = CommunicationPlan(
                str(raw["id"]),
                str(raw["recipient_id"]),
                str(raw["intended_goal"]),
                None if raw.get("context") is None else str(raw["context"]),
                str(raw["tone"]),
                str(raw["voice_profile"]),
                CommunicationTiming(raw["timing"]),
                CommunicationMode(raw["mode"]),
                tuple(str(value) for value in selected),
                raw["disclose_uncertainty"],
                None if raw.get("draft_text") is None else str(raw["draft_text"]),
                None if raw.get("framing_label") is None else str(raw["framing_label"]),
                CommunicationStatus(raw["status"]),
                str(raw["note"]),
            )
            if item.id in ledger._plans:
                raise ValueError(f"duplicate communication plan ID: {item.id}")
            _validate_plan_shape(item)
            ledger._plans[item.id] = item
        return ledger

    def validate_references(self, reasoner: TripleReasoner) -> None:
        core = reasoner.core
        for item in self._plans.values():
            for value in item.selected_proposition_ids:
                proposition_id = PropositionId(value)
                proposition = core.get_proposition(proposition_id)
                if proposition is None:
                    raise ValueError("communication snapshot references unknown proposition")
                if proposition.context != item.context:
                    raise ValueError("communication snapshot proposition context mismatch")
                if core.assessment_for(proposition_id) not in {
                    PropositionAssessment.SUPPORTED,
                    PropositionAssessment.INFERRED,
                }:
                    raise ValueError("communication snapshot references unsupported proposition")
                if (
                    core.assessment_for(proposition_id) is PropositionAssessment.INFERRED
                    and not item.disclose_uncertainty
                ):
                    raise ValueError("communication snapshot omits inferred-claim disclosure")


def _require_text(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must not be empty")


def _validate_selected_sources(
    reasoner: TripleReasoner,
    proposition_ids: tuple[str, ...],
    *,
    context: str | None,
    disclose_uncertainty: bool,
) -> None:
    for value in proposition_ids:
        proposition_id = PropositionId(value)
        proposition = reasoner.core.get_proposition(proposition_id)
        if proposition is None:
            raise KeyError(f"unknown selected proposition: {value}")
        if proposition.context != context:
            raise ValueError("selected proposition context must match communication context")
        assessment = reasoner.core.assessment_for(proposition_id)
        if assessment not in {
            PropositionAssessment.SUPPORTED,
            PropositionAssessment.INFERRED,
        }:
            raise ValueError("communication sources must be supported or inferred propositions")
        if assessment is PropositionAssessment.INFERRED and not disclose_uncertainty:
            raise ValueError("inferred claims require uncertainty disclosure")


def _validate_plan_shape(plan: CommunicationPlan) -> None:
    _require_text(plan.recipient_id, "recipient ID")
    _require_text(plan.intended_goal, "communication goal")
    _require_text(plan.tone, "tone")
    _require_text(plan.voice_profile, "voice profile")
    _require_text(plan.note, "plan note")
    if not isinstance(plan.disclose_uncertainty, bool):
        raise TypeError("disclose_uncertainty must be a bool")
    if plan.mode is CommunicationMode.DECEPTIVE:
        if (
            plan.status is not CommunicationStatus.BLOCKED
            or plan.draft_text is not None
            or plan.selected_proposition_ids
        ):
            raise ValueError("deceptive communication snapshots must be blocked and redact content")
        return
    if plan.status is not CommunicationStatus.PLANNED:
        raise ValueError("non-deceptive communication snapshots must be PLANNED")
    if plan.timing is CommunicationTiming.NO_RESPONSE:
        if plan.draft_text is not None or plan.selected_proposition_ids:
            raise ValueError("no-response snapshots cannot include a draft or source claims")
    elif plan.draft_text is None or not plan.draft_text.strip():
        raise ValueError("response snapshots require caller-provided draft text")
    if plan.mode in {CommunicationMode.FICTION, CommunicationMode.HUMOR}:
        _require_text(plan.framing_label or "", "explicit fiction/humor framing label")
