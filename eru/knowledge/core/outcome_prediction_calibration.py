"""Review-gated calibration of outcome predictions.

Calibration adjusts predictive estimates only. It never changes an
OutcomeValuationPolicy, goal, preferred direction, or criterion weight.
Every proposed adjustment requires explicit approval and retains provenance.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
import math
from statistics import median
from uuid import uuid4

from eru.knowledge.core.outcome_valuation import (
    OutcomePredictionError,
    ValuationPredictionStatus,
)


CALIBRATION_FORMAT = "eru.outcome-prediction-calibration"
CALIBRATION_VERSION = 1


class CalibrationProposalStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


@dataclass(frozen=True, order=True)
class CalibrationScope:
    environment_id: str
    goal_id: str | None
    policy_id: str
    criterion_id: str

    def __post_init__(self) -> None:
        for name in ("environment_id", "policy_id", "criterion_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")
        if self.goal_id is not None and (
            not isinstance(self.goal_id, str) or not self.goal_id.strip()
        ):
            raise ValueError("goal_id must be non-empty when supplied")


@dataclass(frozen=True)
class CalibrationSample:
    id: str
    scope: CalibrationScope
    action_id: str
    predicted_evaluation_id: str
    observed_evaluation_id: str
    predicted_contribution: float
    observed_contribution: float
    error: float
    evidence_ids: tuple[str, ...]
    source: str

    def __post_init__(self) -> None:
        for name in (
            "id", "action_id", "predicted_evaluation_id",
            "observed_evaluation_id", "source",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"calibration sample {name} must be non-empty")
        for name in ("predicted_contribution", "observed_contribution", "error"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number")
        if not math.isclose(
            self.observed_contribution - self.predicted_contribution,
            self.error,
            rel_tol=0.0,
            abs_tol=1e-9,
        ):
            raise ValueError("calibration sample error does not match its contributions")
        evidence = tuple(self.evidence_ids)
        if not evidence or any(not isinstance(item, str) or not item.strip() for item in evidence):
            raise ValueError("calibration samples require non-empty evidence provenance")
        if len(evidence) != len(set(evidence)):
            raise ValueError("calibration sample evidence IDs must be unique")
        object.__setattr__(self, "evidence_ids", evidence)


@dataclass(frozen=True)
class CalibrationAnalysis:
    scope: CalibrationScope
    sample_ids: tuple[str, ...]
    sample_count: int
    median_error: float | None
    median_absolute_deviation: float | None
    consistency_ratio: float
    direction: int
    eligible: bool
    explanation: str


@dataclass(frozen=True)
class CalibrationProposal:
    id: str
    scope: CalibrationScope
    proposed_offset: float
    sample_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    scope_revision: int
    status: CalibrationProposalStatus
    rationale: str


@dataclass(frozen=True)
class CalibrationAdjustment:
    scope: CalibrationScope
    offset: float
    version: int
    proposal_id: str
    sample_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    approved_by: str


@dataclass(frozen=True)
class CalibrationAuditEvent:
    id: str
    proposal_id: str
    event: str
    reviewer: str
    previous_offset: float | None
    resulting_offset: float | None
    rationale: str


class OutcomePredictionCalibration:
    """Append-only prediction history plus explicitly approved calibration.

    Positive error means the observed value was better than predicted.
    Negative error means it was worse. A robust median summarizes repeated
    errors; a consistency gate blocks unstable or contradictory samples.
    Calibration is scoped to one environment, exact goal, policy, and
    criterion so unrelated experiences cannot silently contaminate each other.
    """

    FORMAT = CALIBRATION_FORMAT
    VERSION = CALIBRATION_VERSION

    def __init__(self, *, minimum_samples: int = 3, minimum_consistency: float = 0.67) -> None:
        if isinstance(minimum_samples, bool) or not isinstance(minimum_samples, int) or minimum_samples < 3:
            raise ValueError("minimum_samples must be an integer of at least three")
        if (
            isinstance(minimum_consistency, bool)
            or not isinstance(minimum_consistency, (int, float))
            or not math.isfinite(minimum_consistency)
            or not 0.5 < minimum_consistency <= 1.0
        ):
            raise ValueError("minimum_consistency must be greater than 0.5 and at most 1")
        self.minimum_samples = minimum_samples
        self.minimum_consistency = float(minimum_consistency)
        self._samples: dict[str, CalibrationSample] = {}
        self._proposals: dict[str, CalibrationProposal] = {}
        self._adjustments: dict[CalibrationScope, CalibrationAdjustment] = {}
        self._scope_revisions: dict[CalibrationScope, int] = {}
        self._audit: list[CalibrationAuditEvent] = []

    def record_prediction_error(
        self,
        error: OutcomePredictionError,
        *,
        evidence_ids: tuple[str, ...],
        source: str,
    ) -> tuple[CalibrationSample, ...]:
        """Append usable criterion-level errors; mixed/unknown values are skipped."""
        if not isinstance(error, OutcomePredictionError):
            raise TypeError("error must be an OutcomePredictionError")
        if not isinstance(source, str) or not source.strip():
            raise ValueError("source must be non-empty")
        if not isinstance(evidence_ids, (tuple, list)):
            raise TypeError("evidence_ids must be a tuple or list of identifiers")
        evidence = tuple(evidence_ids)
        if not evidence or any(not isinstance(item, str) or not item.strip() for item in evidence):
            raise ValueError("recorded prediction errors require evidence provenance")
        if len(evidence) != len(set(evidence)):
            raise ValueError("evidence IDs must be unique")
        recorded = []
        for item in error.criteria:
            if (
                item.error is None
                or item.predicted_contribution is None
                or item.observed_contribution is None
                or item.status not in {
                    ValuationPredictionStatus.MATCH,
                    ValuationPredictionStatus.POSITIVE_SURPRISE,
                    ValuationPredictionStatus.NEGATIVE_SURPRISE,
                }
            ):
                continue
            scope = CalibrationScope(
                error.environment_id, error.goal_id, error.policy_id, item.criterion_id
            )
            duplicate = next((
                existing for existing in self._samples.values()
                if existing.scope == scope
                and existing.predicted_evaluation_id == error.predicted_evaluation_id
                and existing.observed_evaluation_id == error.observed_evaluation_id
            ), None)
            if duplicate is not None:
                raise ValueError("prediction comparison was already recorded for this calibration scope")
            sample = CalibrationSample(
                str(uuid4()), scope, error.action_id,
                error.predicted_evaluation_id, error.observed_evaluation_id,
                float(item.predicted_contribution),
                float(item.observed_contribution), float(item.error),
                evidence, source,
            )
            self._samples[sample.id] = sample
            self._scope_revisions[scope] = self._scope_revisions.get(scope, 0) + 1
            recorded.append(sample)
        return tuple(recorded)

    def samples(self, scope: CalibrationScope | None = None) -> tuple[CalibrationSample, ...]:
        values = tuple(self._samples.values())
        if scope is not None:
            values = tuple(item for item in values if item.scope == scope)
        return values

    def analyze(self, scope: CalibrationScope) -> CalibrationAnalysis:
        if not isinstance(scope, CalibrationScope):
            raise TypeError("scope must be a CalibrationScope")
        samples = self.samples(scope)
        errors = [item.error for item in samples]
        center = median(errors) if errors else None
        deviations = [abs(item - center) for item in errors] if center is not None else []
        mad = median(deviations) if deviations else None
        signs = [1 if item > 1e-12 else -1 if item < -1e-12 else 0 for item in errors]
        nonzero = [item for item in signs if item]
        direction = 0
        if nonzero:
            positives = sum(item > 0 for item in nonzero)
            negatives = sum(item < 0 for item in nonzero)
            direction = 1 if positives > negatives else -1 if negatives > positives else 0
        consistency = (
            max(sum(item > 0 for item in signs), sum(item < 0 for item in signs), sum(item == 0 for item in signs))
            / len(signs)
            if signs else 0.0
        )
        eligible = (
            len(samples) >= self.minimum_samples
            and direction != 0
            and consistency >= self.minimum_consistency
            and center is not None
            and abs(center) > 1e-12
        )
        if len(samples) < self.minimum_samples:
            reason = f"Insufficient samples: {len(samples)} of {self.minimum_samples} required."
        elif direction == 0 or consistency < self.minimum_consistency:
            reason = "Prediction errors are mixed or inconsistent; no calibration proposal is justified."
        elif center is None or abs(center) <= 1e-12:
            reason = "The median error is effectively zero; no adjustment is justified."
        else:
            reason = (
                f"Repeated errors have a consistent {'positive' if direction > 0 else 'negative'} "
                f"bias (median {center:.6g}, consistency {consistency:.3f}). "
                "This is a proposal signal, not an automatic update."
            )
        return CalibrationAnalysis(
            scope, tuple(item.id for item in samples), len(samples),
            center, mad, consistency, direction, eligible, reason,
        )

    def propose_adjustment(
        self,
        scope: CalibrationScope,
        *,
        rationale: str,
    ) -> CalibrationProposal:
        """Create a pending median-bias proposal; does not change active calibration."""
        if not isinstance(rationale, str) or not rationale.strip():
            raise ValueError("proposal rationale must be non-empty")
        if any(
            item.scope == scope and item.status is CalibrationProposalStatus.PENDING
            for item in self._proposals.values()
        ):
            raise ValueError("a pending calibration proposal already exists for this scope")
        analysis = self.analyze(scope)
        previous = self._adjustments.get(scope)
        if previous is not None and previous.sample_ids == analysis.sample_ids:
            raise ValueError("no new calibration samples have arrived since the last approval")
        if not analysis.eligible or analysis.median_error is None:
            raise ValueError("calibration evidence is insufficient or inconsistent: " + analysis.explanation)
        proposal = CalibrationProposal(
            str(uuid4()), scope, analysis.median_error, analysis.sample_ids,
            tuple(sorted({e for item in self.samples(scope) for e in item.evidence_ids})),
            self._scope_revisions.get(scope, 0),
            CalibrationProposalStatus.PENDING,
            rationale,
        )
        self._proposals[proposal.id] = proposal
        return proposal

    def approve(self, proposal_id: str, *, reviewer: str, rationale: str) -> CalibrationAdjustment:
        """Apply a pending estimate correction only after explicit review."""
        proposal = self._proposal(proposal_id)
        if proposal.status is not CalibrationProposalStatus.PENDING:
            raise ValueError("only pending calibration proposals can be approved")
        if not isinstance(reviewer, str) or not reviewer.strip() or not isinstance(rationale, str) or not rationale.strip():
            raise ValueError("approval reviewer and rationale must be non-empty")
        if self._scope_revisions.get(proposal.scope, 0) != proposal.scope_revision:
            raise ValueError("calibration proposal is stale because new samples were recorded")
        current = self.analyze(proposal.scope)
        if not current.eligible or current.sample_ids != proposal.sample_ids or not math.isclose(
            current.median_error or 0.0, proposal.proposed_offset, rel_tol=0.0, abs_tol=1e-12
        ):
            raise ValueError("calibration evidence changed since proposal")
        previous = self._adjustments.get(proposal.scope)
        version = 1 if previous is None else previous.version + 1
        adjustment = CalibrationAdjustment(
            proposal.scope, proposal.proposed_offset, version, proposal.id,
            proposal.sample_ids, proposal.evidence_ids, reviewer,
        )
        self._adjustments[proposal.scope] = adjustment
        self._proposals[proposal.id] = replace(proposal, status=CalibrationProposalStatus.APPROVED)
        self._audit.append(CalibrationAuditEvent(
            str(uuid4()), proposal.id, "APPROVED", reviewer,
            None if previous is None else previous.offset, adjustment.offset, rationale,
        ))
        return adjustment

    def reject(self, proposal_id: str, *, reviewer: str, rationale: str) -> CalibrationProposal:
        """Reject a pending proposal without changing active calibration."""
        proposal = self._proposal(proposal_id)
        if proposal.status is not CalibrationProposalStatus.PENDING:
            raise ValueError("only pending calibration proposals can be rejected")
        if not isinstance(reviewer, str) or not reviewer.strip() or not isinstance(rationale, str) or not rationale.strip():
            raise ValueError("reviewer and rationale must be non-empty")
        rejected = replace(proposal, status=CalibrationProposalStatus.REJECTED)
        self._proposals[proposal_id] = rejected
        current = self._adjustments.get(proposal.scope)
        self._audit.append(CalibrationAuditEvent(
            str(uuid4()), proposal.id, "REJECTED", reviewer,
            None if current is None else current.offset,
            None if current is None else current.offset, rationale,
        ))
        return rejected

    def adjustment_for(self, scope: CalibrationScope) -> CalibrationAdjustment | None:
        return self._adjustments.get(scope)

    def calibrate_prediction(self, scope: CalibrationScope, raw_prediction: float) -> float:
        """Apply an approved estimate offset; never modifies the value policy."""
        if isinstance(raw_prediction, bool) or not isinstance(raw_prediction, (int, float)) or not math.isfinite(raw_prediction):
            raise ValueError("raw_prediction must be a finite number")
        adjustment = self._adjustments.get(scope)
        return float(raw_prediction) + (0.0 if adjustment is None else adjustment.offset)

    def proposals(self) -> tuple[CalibrationProposal, ...]:
        return tuple(self._proposals.values())

    def audit_history(self) -> tuple[CalibrationAuditEvent, ...]:
        return tuple(self._audit)

    def _proposal(self, proposal_id: str) -> CalibrationProposal:
        try:
            return self._proposals[proposal_id]
        except KeyError as error:
            raise KeyError(f"unknown calibration proposal: {proposal_id}") from error

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "minimum_samples": self.minimum_samples,
            "minimum_consistency": self.minimum_consistency,
            "samples": [
                {
                    "id": s.id, "scope": _scope_to_dict(s.scope), "action_id": s.action_id,
                    "predicted_evaluation_id": s.predicted_evaluation_id,
                    "observed_evaluation_id": s.observed_evaluation_id,
                    "predicted_contribution": s.predicted_contribution,
                    "observed_contribution": s.observed_contribution, "error": s.error,
                    "evidence_ids": list(s.evidence_ids), "source": s.source,
                } for s in self._samples.values()
            ],
            "proposals": [
                {
                    "id": p.id, "scope": _scope_to_dict(p.scope),
                    "proposed_offset": p.proposed_offset, "sample_ids": list(p.sample_ids),
                    "evidence_ids": list(p.evidence_ids), "scope_revision": p.scope_revision,
                    "status": p.status.value, "rationale": p.rationale,
                } for p in self._proposals.values()
            ],
            "adjustments": [
                {
                    "scope": _scope_to_dict(a.scope), "offset": a.offset,
                    "version": a.version, "proposal_id": a.proposal_id,
                    "sample_ids": list(a.sample_ids), "evidence_ids": list(a.evidence_ids),
                    "approved_by": a.approved_by,
                } for a in self._adjustments.values()
            ],
            "scope_revisions": [
                {"scope": _scope_to_dict(scope), "revision": revision}
                for scope, revision in self._scope_revisions.items()
            ],
            "audit": [
                {
                    "id": e.id, "proposal_id": e.proposal_id, "event": e.event,
                    "reviewer": e.reviewer, "previous_offset": e.previous_offset,
                    "resulting_offset": e.resulting_offset, "rationale": e.rationale,
                } for e in self._audit
            ],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "OutcomePredictionCalibration":
        if not isinstance(payload, dict) or payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported outcome-prediction calibration snapshot")
        result = cls(
            minimum_samples=payload.get("minimum_samples", 3),
            minimum_consistency=payload.get("minimum_consistency", 0.67),
        )
        raw_samples = payload.get("samples", [])
        raw_proposals = payload.get("proposals", [])
        raw_adjustments = payload.get("adjustments", [])
        raw_revisions = payload.get("scope_revisions", [])
        raw_audit = payload.get("audit", [])
        if any(not isinstance(v, list) for v in (raw_samples, raw_proposals, raw_adjustments, raw_revisions, raw_audit)):
            raise TypeError("calibration snapshot collections must be lists")
        for raw in raw_samples:
            if not isinstance(raw, dict):
                raise TypeError("calibration sample snapshot must be an object")
            sample = CalibrationSample(
                raw["id"], _scope_from_dict(raw["scope"]), raw["action_id"],
                raw["predicted_evaluation_id"], raw["observed_evaluation_id"],
                raw["predicted_contribution"], raw["observed_contribution"], raw["error"],
                tuple(raw["evidence_ids"]), raw["source"],
            )
            if sample.id in result._samples:
                raise ValueError("duplicate calibration sample ID")
            result._samples[sample.id] = sample
            result._scope_revisions[sample.scope] = result._scope_revisions.get(sample.scope, 0) + 1
        for raw in raw_proposals:
            if not isinstance(raw, dict):
                raise TypeError("calibration proposal snapshot must be an object")
            proposal = CalibrationProposal(
                raw["id"], _scope_from_dict(raw["scope"]), raw["proposed_offset"],
                tuple(raw["sample_ids"]), tuple(raw["evidence_ids"]), raw["scope_revision"],
                CalibrationProposalStatus(raw["status"]), raw["rationale"],
            )
            if proposal.id in result._proposals or set(proposal.sample_ids) - set(result._samples):
                raise ValueError("duplicate proposal ID or missing proposal samples")
            if any(result._samples[item].scope != proposal.scope for item in proposal.sample_ids):
                raise ValueError("proposal references samples from another calibration scope")
            result._proposals[proposal.id] = proposal
        for raw in raw_revisions:
            if not isinstance(raw, dict):
                raise TypeError("calibration revision snapshot must be an object")
            scope = _scope_from_dict(raw["scope"])
            revision = raw["revision"]
            if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
                raise ValueError("calibration scope revision must be a non-negative integer")
            if revision != result._scope_revisions.get(scope, 0):
                raise ValueError("calibration scope revision does not match its samples")
        for raw in raw_adjustments:
            if not isinstance(raw, dict):
                raise TypeError("calibration adjustment snapshot must be an object")
            scope = _scope_from_dict(raw["scope"])
            adjustment = CalibrationAdjustment(
                scope, raw["offset"], raw["version"], raw["proposal_id"],
                tuple(raw["sample_ids"]), tuple(raw["evidence_ids"]), raw["approved_by"],
            )
            proposal = result._proposals.get(adjustment.proposal_id)
            if proposal is None or proposal.status is not CalibrationProposalStatus.APPROVED or proposal.scope != scope:
                raise ValueError("active adjustment must reference an approved matching proposal")
            if scope in result._adjustments:
                raise ValueError("duplicate active calibration scope")
            result._adjustments[scope] = adjustment
        for raw in raw_audit:
            if not isinstance(raw, dict):
                raise TypeError("calibration audit snapshot must be an object")
            event = CalibrationAuditEvent(
                raw["id"], raw["proposal_id"], raw["event"], raw["reviewer"],
                raw.get("previous_offset"), raw.get("resulting_offset"), raw["rationale"],
            )
            if event.proposal_id not in result._proposals:
                raise ValueError("calibration audit references an unknown proposal")
            result._audit.append(event)
        return result


def _scope_to_dict(scope: CalibrationScope) -> dict[str, object]:
    return {
        "environment_id": scope.environment_id, "goal_id": scope.goal_id,
        "policy_id": scope.policy_id, "criterion_id": scope.criterion_id,
    }


def _scope_from_dict(payload: object) -> CalibrationScope:
    if not isinstance(payload, dict):
        raise TypeError("calibration scope snapshot must be an object")
    return CalibrationScope(
        payload["environment_id"], payload.get("goal_id"),
        payload["policy_id"], payload["criterion_id"],
    )
