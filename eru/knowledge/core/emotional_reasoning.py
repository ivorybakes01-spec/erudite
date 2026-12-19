"""Explicit affect, preference, and motivation records with review boundaries."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from uuid import uuid4

from eru.knowledge.core.semantic_core import ConceptId
from eru.knowledge.core.triple_reasoner import TripleReasoner


class AffectValence(str, Enum):
    POSITIVE = "POSITIVE"
    NEGATIVE = "NEGATIVE"
    MIXED = "MIXED"
    NEUTRAL = "NEUTRAL"
    UNKNOWN = "UNKNOWN"


class MotivationKind(str, Enum):
    DESIRE = "DESIRE"
    INTEREST = "INTEREST"
    ATTACHMENT = "ATTACHMENT"
    AVERSION = "AVERSION"


@dataclass(frozen=True)
class EmotionalStateRecord:
    id: str
    subject_id: str
    label: str
    valence: AffectValence
    intensity: float
    source: str
    evidence_ids: tuple[str, ...]
    context: str | None
    observed_at: str | None


@dataclass(frozen=True)
class EmotionalInterpretation:
    id: str
    subject_id: str
    signal: str
    candidate_labels: tuple[str, ...]
    source: str
    evidence_ids: tuple[str, ...]
    context: str | None


@dataclass(frozen=True)
class PreferenceRecord:
    id: str
    subject_id: str
    target: str
    direction: str
    strength: float
    source: str
    evidence_ids: tuple[str, ...]
    context: str | None


@dataclass(frozen=True)
class MotivationRecord:
    id: str
    subject_id: str
    kind: MotivationKind
    target: str
    reasons: tuple[str, ...]
    source: str
    evidence_ids: tuple[str, ...]
    context: str | None


@dataclass(frozen=True)
class MotivationConflict:
    first_record_id: str
    second_record_id: str
    target: str
    explanation: str
    context: str | None


@dataclass(frozen=True)
class RegulationSuggestion:
    id: str
    record_id: str
    strategy: str
    rationale: str
    source: str
    context: str | None
    applied: bool = False


class EmotionalReasoningLedger:
    """Store explicit affective records; nothing here changes decisions by itself."""

    FORMAT = "eru.emotional-reasoning-ledger"
    VERSION = 1

    def __init__(self) -> None:
        self._states: dict[str, EmotionalStateRecord] = {}
        self._interpretations: dict[str, EmotionalInterpretation] = {}
        self._preferences: dict[str, PreferenceRecord] = {}
        self._motivations: dict[str, MotivationRecord] = {}
        self._regulation_suggestions: dict[str, RegulationSuggestion] = {}

    def record_state(
        self,
        subject_id: str,
        label: str,
        valence: AffectValence,
        intensity: float,
        *,
        source: str,
        evidence_ids: tuple[str, ...],
        context: str | None,
        observed_at: str | None,
    ) -> EmotionalStateRecord:
        _require_text(subject_id, "subject ID")
        _require_text(label, "emotion label")
        _require_text(source, "source")
        if not isinstance(valence, AffectValence):
            raise TypeError("valence must be an AffectValence")
        _require_unit_interval(intensity, "intensity")
        if observed_at is not None:
            _require_text(observed_at, "observed_at")
        record = EmotionalStateRecord(
            str(uuid4()), subject_id, label.strip(), valence, intensity,
            source.strip(), _unique_text(evidence_ids, "evidence IDs", allow_empty=True),
            context, observed_at,
        )
        self._states[record.id] = record
        return record

    def state_history(
        self, subject_id: str, *, context: str | None
    ) -> tuple[EmotionalStateRecord, ...]:
        _require_text(subject_id, "subject ID")
        return tuple(
            item for item in self._states.values()
            if item.subject_id == subject_id and item.context == context
        )

    def interpret_signal(
        self,
        subject_id: str,
        signal: str,
        candidate_labels: tuple[str, ...],
        *,
        source: str,
        evidence_ids: tuple[str, ...],
        context: str | None,
    ) -> EmotionalInterpretation:
        _require_text(subject_id, "subject ID")
        _require_text(signal, "signal")
        _require_text(source, "source")
        candidates = _unique_text(candidate_labels, "candidate emotion labels")
        record = EmotionalInterpretation(
            str(uuid4()), subject_id, signal.strip(), candidates, source.strip(),
            _unique_text(evidence_ids, "evidence IDs", allow_empty=True), context,
        )
        self._interpretations[record.id] = record
        return record

    def record_preference(
        self,
        subject_id: str,
        target: str,
        direction: str,
        strength: float,
        *,
        source: str,
        evidence_ids: tuple[str, ...],
        context: str | None,
    ) -> PreferenceRecord:
        _require_text(subject_id, "subject ID")
        _require_text(target, "preference target")
        _require_text(direction, "preference direction")
        _require_text(source, "source")
        _require_unit_interval(strength, "preference strength")
        record = PreferenceRecord(
            str(uuid4()), subject_id, target.strip(), direction.strip().upper(),
            strength, source.strip(),
            _unique_text(evidence_ids, "evidence IDs", allow_empty=True), context,
        )
        self._preferences[record.id] = record
        return record

    def record_motivation(
        self,
        subject_id: str,
        kind: MotivationKind,
        target: str,
        reasons: tuple[str, ...],
        *,
        source: str,
        evidence_ids: tuple[str, ...],
        context: str | None,
    ) -> MotivationRecord:
        _require_text(subject_id, "subject ID")
        _require_text(target, "motivation target")
        _require_text(source, "source")
        if not isinstance(kind, MotivationKind):
            raise TypeError("kind must be a MotivationKind")
        record = MotivationRecord(
            str(uuid4()), subject_id, kind, target.strip(),
            _unique_text(reasons, "motivation reasons"), source.strip(),
            _unique_text(evidence_ids, "evidence IDs", allow_empty=True), context,
        )
        self._motivations[record.id] = record
        return record

    def develop_interest(
        self,
        subject_id: str,
        topic: str,
        reasons: tuple[str, ...],
        *,
        source: str,
        evidence_ids: tuple[str, ...],
        context: str | None,
    ) -> MotivationRecord:
        return self.record_motivation(
            subject_id, MotivationKind.INTEREST, topic, reasons,
            source=source, evidence_ids=evidence_ids, context=context,
        )

    def assess_conflicts(self, *, context: str | None) -> tuple[MotivationConflict, ...]:
        conflicts: list[MotivationConflict] = []
        records = tuple(
            item for item in self._motivations.values() if item.context == context
        )
        opposed = {
            frozenset((MotivationKind.DESIRE, MotivationKind.AVERSION)),
            frozenset((MotivationKind.ATTACHMENT, MotivationKind.AVERSION)),
        }
        for index, first in enumerate(records):
            for second in records[index + 1:]:
                if (
                    first.subject_id == second.subject_id
                    and first.target.casefold() == second.target.casefold()
                    and frozenset((first.kind, second.kind)) in opposed
                ):
                    conflicts.append(MotivationConflict(
                        first.id, second.id, first.target,
                        f"simultaneous {first.kind.value} and {second.kind.value} records",
                        context,
                    ))
        return tuple(conflicts)

    def suggest_regulation(
        self,
        record_id: str,
        strategy: str,
        rationale: str,
        *,
        source: str,
        context: str | None,
    ) -> RegulationSuggestion:
        _require_text(strategy, "regulation strategy")
        _require_text(rationale, "regulation rationale")
        _require_text(source, "source")
        record = self._states.get(record_id)
        if record is None:
            raise KeyError(f"unknown emotional-state record: {record_id}")
        if record.context != context:
            raise ValueError("regulation context must match the emotional-state record")
        suggestion = RegulationSuggestion(
            str(uuid4()), record_id, strategy.strip(), rationale.strip(),
            source.strip(), context,
        )
        self._regulation_suggestions[suggestion.id] = suggestion
        return suggestion

    @property
    def emotional_states(self) -> tuple[EmotionalStateRecord, ...]:
        return tuple(self._states.values())

    @property
    def interpretations(self) -> tuple[EmotionalInterpretation, ...]:
        return tuple(self._interpretations.values())

    @property
    def preferences(self) -> tuple[PreferenceRecord, ...]:
        return tuple(self._preferences.values())

    @property
    def motivations(self) -> tuple[MotivationRecord, ...]:
        return tuple(self._motivations.values())

    @property
    def regulation_suggestions(self) -> tuple[RegulationSuggestion, ...]:
        return tuple(self._regulation_suggestions.values())

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "emotional_states": [
                {**_record_dict(item), "valence": item.valence.value}
                for item in self._states.values()
            ],
            "interpretations": [
                _record_dict(item) for item in self._interpretations.values()
            ],
            "preferences": [
                _record_dict(item) for item in self._preferences.values()
            ],
            "motivations": [
                {**_record_dict(item), "kind": item.kind.value}
                for item in self._motivations.values()
            ],
            "regulation_suggestions": [
                _record_dict(item) for item in self._regulation_suggestions.values()
            ],
        }

    def validate_references(self, reasoner: TripleReasoner) -> None:
        core = reasoner.core
        known_evidence = {
            str(evidence.id)
            for proposition in core.propositions()
            for evidence in core.evidence_for(proposition.id)
        }

        def validate_subject(subject_id: str) -> None:
            if core.get_concept(ConceptId(subject_id)) is None:
                raise ValueError("emotional-reasoning snapshot references unknown subject")

        def validate_evidence(evidence_ids: tuple[str, ...]) -> None:
            if any(item not in known_evidence for item in evidence_ids):
                raise ValueError("emotional-reasoning snapshot references unknown evidence")

        for item in self._states.values():
            validate_subject(item.subject_id)
            validate_evidence(item.evidence_ids)
        for item in self._interpretations.values():
            validate_subject(item.subject_id)
            validate_evidence(item.evidence_ids)
        for item in self._preferences.values():
            validate_subject(item.subject_id)
            validate_evidence(item.evidence_ids)
        for item in self._motivations.values():
            validate_subject(item.subject_id)
            validate_evidence(item.evidence_ids)
        for item in self._regulation_suggestions.values():
            if item.record_id not in self._states:
                raise ValueError("emotional regulation suggestion references unknown state")

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "EmotionalReasoningLedger":
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported emotional-reasoning snapshot")
        ledger = cls()
        specs: tuple[tuple[str, type, dict], ...] = (
            ("emotional_states", EmotionalStateRecord, ledger._states),
            ("interpretations", EmotionalInterpretation, ledger._interpretations),
            ("preferences", PreferenceRecord, ledger._preferences),
            ("motivations", MotivationRecord, ledger._motivations),
            ("regulation_suggestions", RegulationSuggestion, ledger._regulation_suggestions),
        )
        for name, record_type, target in specs:
            records = payload.get(name)
            if not isinstance(records, list):
                raise TypeError(f"emotional-reasoning {name} must be a list")
            for raw in records:
                if not isinstance(raw, dict):
                    raise TypeError(f"emotional-reasoning {name} entries must be objects")
                fields = dict(raw)
                for key in ("evidence_ids", "candidate_labels"):
                    if key in fields:
                        fields[key] = tuple(fields[key])
                if name == "emotional_states":
                    fields["valence"] = AffectValence(fields["valence"])
                elif name == "motivations":
                    fields["kind"] = MotivationKind(fields["kind"])
                item = record_type(**fields)
                if item.id in target:
                    raise ValueError(f"duplicate emotional-reasoning record ID: {item.id}")
                target[item.id] = item
        return ledger


def _record_dict(record: object) -> dict[str, object]:
    return {
        key: (list(value) if isinstance(value, tuple) else value)
        for key, value in vars(record).items()
    }


def _require_text(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must not be empty")


def _unique_text(
    values: tuple[str, ...], name: str, *, allow_empty: bool = False
) -> tuple[str, ...]:
    if not isinstance(values, tuple):
        raise TypeError(f"{name} must be a tuple")
    result: list[str] = []
    seen: set[str] = set()
    for item in values:
        _require_text(item, name)
        normalized = item.strip()
        key = normalized.casefold()
        if key in seen:
            raise ValueError(f"{name} must be unique")
        seen.add(key)
        result.append(normalized)
    if not allow_empty and not result:
        raise ValueError(f"{name} must not be empty")
    return tuple(result)


def _require_unit_interval(value: float, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be numeric")
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"{name} must be between 0 and 1")
