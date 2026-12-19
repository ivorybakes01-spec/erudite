"""Small append-only registry for uncertain semantic interpretations."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from uuid import uuid4


class HypothesisStatus(str, Enum):
    CANDIDATE = "CANDIDATE"
    SUPPORTED = "SUPPORTED"
    CHALLENGED = "CHALLENGED"
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"
    SUPERSEDED = "SUPERSEDED"


class HypothesisRelation(str, Enum):
    SAME_CANDIDATE = "SAME_CANDIDATE"
    ALTERNATIVE = "ALTERNATIVE"
    UNRELATED = "UNRELATED"


@dataclass(frozen=True)
class HypothesisComparison:
    relation: HypothesisRelation
    same_target: bool
    same_context: bool
    explanation: str


@dataclass(frozen=True)
class HypothesisEvidence:
    evidence_id: str
    stance: str


@dataclass(frozen=True)
class HypothesisRevision:
    previous: HypothesisStatus | None
    current: HypothesisStatus
    reason: str


@dataclass(frozen=True)
class SemanticHypothesis:
    id: str
    target_kind: str
    target_id: str
    interpretation: str
    context: str | None
    status: HypothesisStatus
    evidence: tuple[HypothesisEvidence, ...]
    history: tuple[HypothesisRevision, ...]
    superseded_by: str | None = None


class HypothesisRegistry:
    """Store interpretations without inserting them into proposition truth state.

    Confirmation/rejection are explicit adjudications. Evidence counts and
    confidence values never trigger status changes automatically.
    """

    FORMAT = "eru.semantic-hypotheses"
    VERSION = 1

    def __init__(self) -> None:
        self._hypotheses: dict[str, SemanticHypothesis] = {}

    def propose(
        self,
        target_kind: str,
        target_id: str,
        interpretation: str,
        *,
        context: str | None = None,
    ) -> SemanticHypothesis:
        if not target_kind.strip() or not target_id.strip() or not interpretation.strip():
            raise ValueError("hypothesis target and interpretation must not be empty")
        item = SemanticHypothesis(
            str(uuid4()), target_kind, target_id, interpretation, context,
            HypothesisStatus.CANDIDATE, (), (),
        )
        self._hypotheses[item.id] = item
        return item

    def get(self, hypothesis_id: str) -> SemanticHypothesis:
        return self._hypotheses[hypothesis_id]

    def all(self) -> tuple[SemanticHypothesis, ...]:
        return tuple(self._hypotheses.values())

    def compare(self, first_id: str, second_id: str) -> HypothesisComparison:
        """Compare candidate scope without pretending text similarity proves truth."""
        first, second = self.get(first_id), self.get(second_id)
        same_target = (
            first.target_kind.casefold() == second.target_kind.casefold()
            and first.target_id.casefold() == second.target_id.casefold()
        )
        same_context = first.context == second.context
        same_interpretation = (
            " ".join(first.interpretation.casefold().split())
            == " ".join(second.interpretation.casefold().split())
        )
        if same_target and same_context and same_interpretation:
            relation = HypothesisRelation.SAME_CANDIDATE
            explanation = "same target, context, and normalized interpretation text"
        elif same_target and same_context:
            relation = HypothesisRelation.ALTERNATIVE
            explanation = "different candidate interpretations for the same target and context"
        else:
            relation = HypothesisRelation.UNRELATED
            explanation = "targets or contexts differ; semantic compatibility is not evaluated"
        return HypothesisComparison(relation, same_target, same_context, explanation)

    def attach_evidence(
        self,
        hypothesis_id: str,
        evidence_id: str,
        *,
        supports: bool,
    ) -> SemanticHypothesis:
        if not evidence_id.strip():
            raise ValueError("evidence_id must not be empty")
        item = self.get(hypothesis_id)
        if item.status in {HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED}:
            raise ValueError("terminal hypotheses cannot receive new evidence")
        stance = "SUPPORTS" if supports else "CHALLENGES"
        record = HypothesisEvidence(evidence_id, stance)
        if record in item.evidence:
            return item
        evidence = (*item.evidence, record)
        has_support = any(entry.stance == "SUPPORTS" for entry in evidence)
        has_challenge = any(entry.stance == "CHALLENGES" for entry in evidence)
        next_status = (
            HypothesisStatus.CHALLENGED if has_support and has_challenge
            else HypothesisStatus.SUPPORTED if has_support
            else HypothesisStatus.CANDIDATE
        )
        return self._replace(item, evidence=evidence, status=next_status,
                             reason=f"attached {stance.lower()} evidence {evidence_id}")

    def adjudicate(
        self,
        hypothesis_id: str,
        status: HypothesisStatus,
        *,
        reason: str,
    ) -> SemanticHypothesis:
        if status not in {HypothesisStatus.CONFIRMED, HypothesisStatus.REJECTED}:
            raise ValueError("adjudication status must be CONFIRMED or REJECTED")
        if not reason.strip():
            raise ValueError("adjudication reason must not be empty")
        item = self.get(hypothesis_id)
        if item.status in {HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED}:
            raise ValueError("terminal hypotheses cannot be adjudicated")
        return self._replace(item, status=status, reason=reason)

    def supersede(self, old_id: str, new_id: str, *, reason: str) -> SemanticHypothesis:
        if old_id == new_id or new_id not in self._hypotheses:
            raise ValueError("superseding hypothesis must be a different stored hypothesis")
        if not reason.strip():
            raise ValueError("supersession reason must not be empty")
        old = self.get(old_id)
        new = self.get(new_id)
        if old.status in {HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED}:
            raise ValueError("terminal hypotheses cannot be superseded")
        if (
            old.target_kind.casefold() != new.target_kind.casefold()
            or old.target_id.casefold() != new.target_id.casefold()
            or old.context != new.context
        ):
            raise ValueError("replacement hypothesis must have the same target and context")
        if new.status in {HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED}:
            raise ValueError("replacement hypothesis must be active")
        return self._replace(old, status=HypothesisStatus.SUPERSEDED,
                             superseded_by=new_id, reason=reason)

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "hypotheses": [
                {
                    "id": item.id, "target_kind": item.target_kind,
                    "target_id": item.target_id, "interpretation": item.interpretation,
                    "context": item.context, "status": item.status.value,
                    "evidence": [vars(evidence) for evidence in item.evidence],
                    "history": [
                        {"previous": None if revision.previous is None else revision.previous.value,
                         "current": revision.current.value, "reason": revision.reason}
                        for revision in item.history
                    ],
                    "superseded_by": item.superseded_by,
                }
                for item in self._hypotheses.values()
            ],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "HypothesisRegistry":
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported hypothesis snapshot")
        raw_items = payload.get("hypotheses")
        if not isinstance(raw_items, list):
            raise TypeError("hypotheses must be a list")
        registry = cls()
        for raw in raw_items:
            if not isinstance(raw, dict):
                raise TypeError("hypothesis entry must be an object")
            history = tuple(HypothesisRevision(
                None if event["previous"] is None else HypothesisStatus(event["previous"]),
                HypothesisStatus(event["current"]), str(event["reason"]),
            ) for event in raw["history"])
            evidence = tuple(HypothesisEvidence(str(entry["evidence_id"]), str(entry["stance"]))
                             for entry in raw["evidence"])
            item = SemanticHypothesis(
                str(raw["id"]), str(raw["target_kind"]), str(raw["target_id"]),
                str(raw["interpretation"]), raw.get("context"),
                HypothesisStatus(raw["status"]), evidence, history,
                raw.get("superseded_by"),
            )
            if item.id in registry._hypotheses:
                raise ValueError(f"duplicate hypothesis ID: {item.id}")
            registry._hypotheses[item.id] = item
        return registry

    def _replace(self, item: SemanticHypothesis, **changes) -> SemanticHypothesis:
        from dataclasses import replace

        status = changes.get("status", item.status)
        history = (*item.history, HypothesisRevision(item.status, status, changes.pop("reason")))
        updated = replace(item, history=history, **changes)
        self._hypotheses[item.id] = updated
        return updated
