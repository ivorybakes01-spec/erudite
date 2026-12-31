"""Immutable, time-scoped situation snapshots and conservative comparison.

Snapshots preserve the state visible at capture time. They never mutate
SemanticCore and never treat an unrecorded proposition as false or absent.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from datetime import datetime, timezone
from typing import Iterable, Mapping

from eru.knowledge.core.semantic_core import (
    KnowledgeStatus,
    PropositionAssessment,
    SemanticCore,
)
from eru.knowledge.core.semantic_core_models import (
    EvidenceId,
    Proposition,
    PropositionId,
)


def _aware(value: datetime, label: str) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError(f"{label} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True)
class SituationObservation:
    """One proposition's recorded state at an observation time.

    event_at and valid-time bounds are separate from observed_at. Evidence IDs
    point back to the canonical source records; they are not copied or promoted.
    """

    proposition: Proposition
    observed_at: datetime
    event_at: datetime | None
    valid_from: datetime | None
    valid_until: datetime | None
    status: KnowledgeStatus
    assessment: PropositionAssessment
    active_evidence_ids: tuple[EvidenceId, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "observed_at", _aware(self.observed_at, "observed_at"))
        for name in ("event_at", "valid_from", "valid_until"):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, _aware(value, name))
        if (
            self.valid_from is not None
            and self.valid_until is not None
            and self.valid_from > self.valid_until
        ):
            raise ValueError("valid_from must not be later than valid_until")


@dataclass(frozen=True)
class SituationSnapshot:
    """A frozen, explicitly scoped collection of proposition observations."""

    captured_at: datetime
    observations: tuple[SituationObservation, ...]
    scope: str = "EXPLICIT_PROPOSITION_SET"

    def __post_init__(self) -> None:
        object.__setattr__(self, "captured_at", _aware(self.captured_at, "captured_at"))
        if not self.scope.strip():
            raise ValueError("snapshot scope must not be empty")
        ids = [item.proposition.id for item in self.observations]
        if len(ids) != len(set(ids)):
            raise ValueError("a snapshot cannot contain duplicate proposition IDs")
        keys = [_semantic_key(item) for item in self.observations]
        if len(keys) != len(set(keys)):
            raise ValueError("a snapshot cannot contain multiple competing values for the same proposition signature")
        if any(item.observed_at > self.captured_at for item in self.observations):
            raise ValueError("observation time cannot be later than snapshot capture time")

    @classmethod
    def capture(
        cls,
        core: SemanticCore,
        proposition_ids: Iterable[PropositionId],
        *,
        captured_at: datetime,
        observed_at: datetime | None = None,
        event_times: Mapping[PropositionId, datetime] | None = None,
        valid_intervals: Mapping[
            PropositionId, tuple[datetime | None, datetime | None]
        ] | None = None,
        scope: str = "EXPLICIT_PROPOSITION_SET",
    ) -> "SituationSnapshot":
        """Capture selected propositions and their current evidence assessment.

        The caller chooses the proposition set. Omitted propositions are
        UNOBSERVED, not false, negated, or evidence of disappearance.
        """
        captured = _aware(captured_at, "captured_at")
        observed_default = _aware(observed_at or captured, "observed_at")
        events = event_times or {}
        intervals = valid_intervals or {}
        observations: list[SituationObservation] = []
        seen: set[PropositionId] = set()
        for proposition_id in proposition_ids:
            if proposition_id in seen:
                raise ValueError(f"duplicate proposition ID: {proposition_id}")
            seen.add(proposition_id)
            proposition = core.get_proposition(proposition_id)
            if proposition is None:
                raise KeyError(f"unknown proposition: {proposition_id}")
            valid_from, valid_until = intervals.get(proposition_id, (None, None))
            observations.append(
                SituationObservation(
                    proposition=proposition,
                    observed_at=observed_default,
                    event_at=events.get(proposition_id),
                    valid_from=valid_from,
                    valid_until=valid_until,
                    status=core.status_for(proposition_id),
                    assessment=core.assessment_for(proposition_id),
                    active_evidence_ids=tuple(
                        evidence.id for evidence in core.active_evidence_for(proposition_id)
                    ),
                )
            )
        return cls(captured, tuple(observations), scope)


class ChangeKind(str, Enum):
    """Stable string constants for situation comparison outcomes."""

    NEWLY_SUPPORTED = "NEWLY_SUPPORTED"
    NO_LONGER_SUPPORTED = "NO_LONGER_SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    VALUE_CHANGED = "VALUE_CHANGED"
    RELATION_CHANGED = "RELATION_CHANGED"
    UNRESOLVED = "UNRESOLVED"
    NOT_COMPARABLE = "NOT_COMPARABLE"
    UNCHANGED = "UNCHANGED"


@dataclass(frozen=True)
class SituationChange:
    kind: str
    earlier: SituationObservation | None
    later: SituationObservation | None
    explanation: str


@dataclass(frozen=True)
class SituationComparison:
    earlier_captured_at: datetime
    later_captured_at: datetime
    changes: tuple[SituationChange, ...]
    unobserved_earlier_ids: tuple[PropositionId, ...]
    unobserved_later_ids: tuple[PropositionId, ...]


def _semantic_key(item: SituationObservation) -> tuple[object, ...]:
    proposition = item.proposition
    return (
        proposition.predicate,
        proposition.arguments,
        proposition.scope,
        proposition.quantification,
        proposition.context,
    )


def _participant_key(item: SituationObservation) -> tuple[object, ...]:
    proposition = item.proposition
    return (
        proposition.predicate,
        tuple(sorted(str(argument.referent) for argument in proposition.arguments)),
        proposition.scope,
        proposition.quantification,
        proposition.context,
    )


def _supported(item: SituationObservation) -> bool:
    return item.assessment is PropositionAssessment.SUPPORTED


def compare_situations(
    earlier: SituationSnapshot,
    later: SituationSnapshot,
) -> SituationComparison:
    """Compare explicit observations without treating omissions as negation."""
    if later.captured_at <= earlier.captured_at:
        raise ValueError("later snapshot must be captured after earlier snapshot")
    if earlier.scope != later.scope:
        changes = (
            SituationChange(
                ChangeKind.NOT_COMPARABLE, None, None,
                "Snapshot scopes differ; no state-change conclusion is warranted.",
            ),
        )
        return SituationComparison(
            earlier.captured_at, later.captured_at, changes, (), ()
        )

    old_by_key = {_semantic_key(item): item for item in earlier.observations}
    new_by_key = {_semantic_key(item): item for item in later.observations}
    changes: list[SituationChange] = []
    old_keys, new_keys = set(old_by_key), set(new_by_key)

    for key in sorted(old_keys & new_keys, key=repr):
        old, new = old_by_key[key], new_by_key[key]
        if old.proposition.polarity != new.proposition.polarity:
            changes.append(SituationChange(
                ChangeKind.RELATION_CHANGED, old, new,
                "The proposition polarity differs between snapshots.",
            ))
        elif old.proposition.data != new.proposition.data:
            changes.append(SituationChange(
                ChangeKind.VALUE_CHANGED, old, new,
                "The proposition's structured value differs between snapshots.",
            ))
        elif new.status is KnowledgeStatus.CONTRADICTED:
            changes.append(SituationChange(
                ChangeKind.CONTRADICTED, old, new,
                "The later record carries an explicit CONTRADICTED status.",
            ))
        elif _supported(old) and not _supported(new):
            changes.append(SituationChange(
                ChangeKind.NO_LONGER_SUPPORTED, old, new,
                "The proposition is not currently assessed as supported. This does not prove it became false or ceased to hold.",
            ))
        elif not _supported(old) and _supported(new):
            changes.append(SituationChange(
                ChangeKind.NEWLY_SUPPORTED, old, new,
                "The later snapshot has active supporting evidence; this is not automatic promotion.",
            ))
        elif new.assessment in {
            PropositionAssessment.UNKNOWN,
            PropositionAssessment.CHALLENGED,
            PropositionAssessment.CONFLICTING,
            PropositionAssessment.INFERRED,
        }:
            changes.append(SituationChange(
                ChangeKind.UNRESOLVED, old, new,
                "The later evidence state does not establish a supported change.",
            ))
        else:
            changes.append(SituationChange(
                ChangeKind.UNCHANGED, old, new,
                "The proposition's structured content and support assessment are unchanged.",
            ))

    # Same participants and predicate with changed argument-role bindings is
    # a changed relationship, not an unrelated new fact.
    old_unmatched = {key: old_by_key[key] for key in old_keys - new_keys}
    new_unmatched = {key: new_by_key[key] for key in new_keys - old_keys}
    old_by_participants: dict[tuple[object, ...], list[tuple[object, ...]]] = {}
    new_by_participants: dict[tuple[object, ...], list[tuple[object, ...]]] = {}
    for key, item in old_unmatched.items():
        old_by_participants.setdefault(_participant_key(item), []).append(key)
    for key, item in new_unmatched.items():
        new_by_participants.setdefault(_participant_key(item), []).append(key)
    paired_old: set[tuple[object, ...]] = set()
    paired_new: set[tuple[object, ...]] = set()
    for participant_key in set(old_by_participants) & set(new_by_participants):
        old_keys_for_pair = old_by_participants[participant_key]
        new_keys_for_pair = new_by_participants[participant_key]
        if len(old_keys_for_pair) == len(new_keys_for_pair) == 1:
            old_key, new_key = old_keys_for_pair[0], new_keys_for_pair[0]
            old, new = old_unmatched[old_key], new_unmatched[new_key]
            changes.append(SituationChange(
                ChangeKind.RELATION_CHANGED, old, new,
                "The predicate and participants match, but argument-role bindings differ.",
            ))
            paired_old.add(old_key)
            paired_new.add(new_key)

    for key in sorted((new_keys - old_keys) - paired_new, key=repr):
        item = new_by_key[key]
        kind = ChangeKind.NEWLY_SUPPORTED if _supported(item) else ChangeKind.UNRESOLVED
        changes.append(SituationChange(
            kind, None, item,
            "This proposition appears in the later explicit observation set; absence from the earlier set is not evidence it was false then.",
        ))
    for key in sorted((old_keys - new_keys) - paired_old, key=repr):
        item = old_by_key[key]
        changes.append(SituationChange(
            ChangeKind.NOT_COMPARABLE, item, None,
            "This proposition was not included in the later observation set; its current state is unknown.",
        ))

    return SituationComparison(
        earlier.captured_at,
        later.captured_at,
        tuple(changes),
        tuple(item.proposition.id for item in earlier.observations
              if _semantic_key(item) not in new_keys
              and _semantic_key(item) not in paired_old),
        tuple(item.proposition.id for item in later.observations
              if _semantic_key(item) not in old_keys
              and _semantic_key(item) not in paired_new),
    )
