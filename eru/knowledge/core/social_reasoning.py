"""Explicit, provenance-preserving social reasoning records and reports."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from eru.knowledge.core.hypotheses import HypothesisRegistry
from eru.knowledge.core.semantic_core import ConceptId, PropositionId
from eru.knowledge.core.triple_reasoner import TripleReasoner


@dataclass(frozen=True)
class IntentReading:
    id: str
    speaker_id: str
    utterance: str
    candidate_intents: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    context: str | None


@dataclass(frozen=True)
class PerspectiveRecord:
    id: str
    agent_id: str
    proposition_id: str
    source: str
    context: str | None


@dataclass(frozen=True)
class SocialInferenceCandidate:
    id: str
    subject_id: str
    interpretation: str
    premise_ids: tuple[str, ...]
    context: str | None
    hypothesis_id: str


@dataclass(frozen=True)
class RelationshipRecord:
    id: str
    first_id: str
    relation: str
    second_id: str
    source: str
    evidence_ids: tuple[str, ...]
    context: str | None


@dataclass(frozen=True)
class ConversationOption:
    strategy: str
    priority: int
    rationale: str


@dataclass(frozen=True)
class ConversationGuidance:
    recipient_id: str
    communication_goal: str
    context: str | None
    options: tuple[ConversationOption, ...]
    no_response_allowed: bool


@dataclass(frozen=True)
class EmotionReading:
    id: str
    person_id: str
    observed_signal: str
    candidate_emotions: tuple[tuple[str, float], ...]
    source: str
    context: str | None


@dataclass(frozen=True)
class SocialMemory:
    id: str
    participants: tuple[str, ...]
    description: str
    source: str
    evidence_ids: tuple[str, ...]
    context: str | None


@dataclass(frozen=True)
class NegotiationReport:
    parties: tuple[str, str]
    shared_terms: tuple[tuple[str, str], ...]
    disagreements: tuple[str, ...]
    candidate_offer: tuple[tuple[str, str], ...]
    committed: bool = False


@dataclass(frozen=True)
class ReputationRating:
    id: str
    target_id: str
    rater_id: str
    dimension: str
    rating: float
    source: str
    evidence_ids: tuple[str, ...]
    context: str | None


@dataclass(frozen=True)
class ReputationSummary:
    target_id: str
    dimension: str
    ratings: tuple[ReputationRating, ...]
    mean: float | None
    context: str | None


class SocialReasoningLedger:
    """Persist explicit social observations and bounded candidate reports."""

    FORMAT = "eru.social-reasoning-ledger"
    VERSION = 1

    def __init__(self) -> None:
        self._intents: dict[str, IntentReading] = {}
        self._perspectives: dict[str, PerspectiveRecord] = {}
        self._inferences: dict[str, SocialInferenceCandidate] = {}
        self._relationships: dict[str, RelationshipRecord] = {}
        self._emotions: dict[str, EmotionReading] = {}
        self._memories: dict[str, SocialMemory] = {}
        self._reputations: dict[str, ReputationRating] = {}

    def record_intent_candidates(
        self,
        speaker_id: str,
        utterance: str,
        candidate_intents: tuple[str, ...],
        *,
        evidence_ids: tuple[str, ...],
        context: str | None,
    ) -> IntentReading:
        _require_text(speaker_id, "speaker ID")
        _require_text(utterance, "utterance")
        intents = _unique_text(candidate_intents, "candidate intents")
        if not intents:
            raise ValueError("at least one candidate intent is required")
        record = IntentReading(
            str(uuid4()), speaker_id, utterance.strip(), intents,
            _unique_text(evidence_ids, "evidence IDs", allow_empty=True), context,
        )
        self._intents[record.id] = record
        return record

    def record_perspective(
        self,
        agent_id: str,
        proposition_id: str,
        *,
        source: str,
        context: str | None,
    ) -> PerspectiveRecord:
        _require_text(agent_id, "agent ID")
        _require_text(proposition_id, "proposition ID")
        _require_text(source, "source")
        record = PerspectiveRecord(
            str(uuid4()), agent_id, proposition_id, source.strip(), context
        )
        self._perspectives[record.id] = record
        return record

    def perspective(
        self, agent_id: str, *, context: str | None
    ) -> tuple[PerspectiveRecord, ...]:
        _require_text(agent_id, "agent ID")
        return tuple(
            item for item in self._perspectives.values()
            if item.agent_id == agent_id and item.context == context
        )

    def record_inference_candidate(
        self,
        subject_id: str,
        interpretation: str,
        premise_ids: tuple[str, ...],
        *,
        context: str | None,
        hypothesis_id: str,
    ) -> SocialInferenceCandidate:
        _require_text(subject_id, "subject ID")
        _require_text(interpretation, "interpretation")
        _require_text(hypothesis_id, "hypothesis ID")
        premises = _unique_text(premise_ids, "premise IDs")
        if not premises:
            raise ValueError("social inference candidates require premise IDs")
        record = SocialInferenceCandidate(
            str(uuid4()), subject_id, interpretation.strip(), premises,
            context, hypothesis_id,
        )
        self._inferences[record.id] = record
        return record

    def record_relationship(
        self,
        first_id: str,
        relation: str,
        second_id: str,
        *,
        source: str,
        evidence_ids: tuple[str, ...],
        context: str | None,
    ) -> RelationshipRecord:
        _require_text(first_id, "first participant ID")
        _require_text(relation, "relationship")
        _require_text(second_id, "second participant ID")
        _require_text(source, "source")
        record = RelationshipRecord(
            str(uuid4()), first_id, relation.strip().upper(), second_id,
            source.strip(), _unique_text(evidence_ids, "evidence IDs", allow_empty=True),
            context,
        )
        self._relationships[record.id] = record
        return record

    def relationships(
        self, person_id: str, *, context: str | None
    ) -> tuple[RelationshipRecord, ...]:
        _require_text(person_id, "person ID")
        return tuple(
            item for item in self._relationships.values()
            if item.context == context
            and person_id in (item.first_id, item.second_id)
        )

    def guide_conversation(
        self,
        recipient_id: str,
        communication_goal: str,
        options: tuple[ConversationOption, ...],
        *,
        context: str | None,
        no_response_allowed: bool,
        max_options: int = 20,
    ) -> ConversationGuidance:
        _require_text(recipient_id, "recipient ID")
        _require_text(communication_goal, "communication goal")
        if max_options < 1:
            raise ValueError("conversation option limit must be positive")
        if len(options) > max_options:
            raise ValueError("conversation options exceed the configured limit")
        for option in options:
            _require_text(option.strategy, "conversation strategy")
            _require_text(option.rationale, "conversation rationale")
            if isinstance(option.priority, bool) or not isinstance(option.priority, int):
                raise TypeError("conversation option priority must be an integer")
        ordered = tuple(sorted(options, key=lambda item: (-item.priority, item.strategy)))
        return ConversationGuidance(
            recipient_id, communication_goal.strip(), context, ordered,
            no_response_allowed,
        )

    def record_emotion_candidates(
        self,
        person_id: str,
        observed_signal: str,
        candidate_emotions: tuple[tuple[str, float], ...],
        *,
        source: str,
        context: str | None,
    ) -> EmotionReading:
        _require_text(person_id, "person ID")
        _require_text(observed_signal, "observed signal")
        _require_text(source, "source")
        if not candidate_emotions:
            raise ValueError("at least one candidate emotion is required")
        names = tuple(_require_text(name, "candidate emotion") for name, _ in candidate_emotions)
        if len(set(name.casefold() for name in names)) != len(names):
            raise ValueError("candidate emotion names must be unique")
        for _, confidence in candidate_emotions:
            _require_unit_interval(confidence, "emotion confidence")
        record = EmotionReading(
            str(uuid4()), person_id, observed_signal.strip(),
            tuple((name.strip(), confidence) for name, confidence in candidate_emotions),
            source.strip(), context,
        )
        self._emotions[record.id] = record
        return record

    def record_interaction(
        self,
        participants: tuple[str, ...],
        description: str,
        *,
        source: str,
        evidence_ids: tuple[str, ...],
        context: str | None,
    ) -> SocialMemory:
        people = _unique_text(participants, "participants")
        if len(people) < 2:
            raise ValueError("social memory requires at least two participants")
        _require_text(description, "interaction description")
        _require_text(source, "source")
        memory = SocialMemory(
            str(uuid4()), people, description.strip(), source.strip(),
            _unique_text(evidence_ids, "evidence IDs", allow_empty=True), context,
        )
        self._memories[memory.id] = memory
        return memory

    def negotiate(
        self,
        first_party: str,
        second_party: str,
        first_positions: tuple[tuple[str, str], ...],
        second_positions: tuple[tuple[str, str], ...],
    ) -> NegotiationReport:
        _require_text(first_party, "first party ID")
        _require_text(second_party, "second party ID")
        if first_party == second_party:
            raise ValueError("negotiation parties must be distinct")
        first = _position_map(first_positions, "first-party positions")
        second = _position_map(second_positions, "second-party positions")
        shared = tuple(sorted(
            (term, value) for term, value in first.items()
            if second.get(term) == value
        ))
        disagreements = tuple(sorted(
            term for term in first.keys() & second.keys()
            if first[term] != second[term]
        ))
        return NegotiationReport(
            (first_party, second_party), shared, disagreements, shared, False
        )

    def record_reputation_rating(
        self,
        target_id: str,
        rater_id: str,
        dimension: str,
        rating: float,
        *,
        source: str,
        evidence_ids: tuple[str, ...],
        context: str | None,
    ) -> ReputationRating:
        _require_text(target_id, "reputation target ID")
        _require_text(rater_id, "reputation rater ID")
        _require_text(dimension, "reputation dimension")
        _require_text(source, "source")
        if target_id == rater_id:
            raise ValueError("reputation rater and target must differ")
        _require_unit_interval(rating, "reputation rating")
        record = ReputationRating(
            str(uuid4()), target_id, rater_id, dimension.strip().upper(), rating,
            source.strip(), _unique_text(evidence_ids, "evidence IDs", allow_empty=True),
            context,
        )
        self._reputations[record.id] = record
        return record

    def reputation_summary(
        self, target_id: str, dimension: str, *, context: str | None
    ) -> ReputationSummary:
        _require_text(target_id, "reputation target ID")
        _require_text(dimension, "reputation dimension")
        ratings = tuple(
            item for item in self._reputations.values()
            if item.target_id == target_id
            and item.dimension.casefold() == dimension.casefold()
            and item.context == context
        )
        mean = None if not ratings else sum(item.rating for item in ratings) / len(ratings)
        return ReputationSummary(
            target_id, dimension.strip().upper(), ratings, mean, context
        )

    def validate_references(
        self, reasoner: TripleReasoner, hypotheses: HypothesisRegistry
    ) -> None:
        core = reasoner.core
        known_evidence = {
            str(evidence.id)
            for proposition in core.propositions()
            for evidence in core.evidence_for(proposition.id)
        }

        def require_concept(concept_id: str) -> None:
            if core.get_concept(ConceptId(concept_id)) is None:
                raise ValueError(f"social snapshot references unknown concept: {concept_id}")

        def require_evidence(evidence_ids: tuple[str, ...]) -> None:
            if any(item not in known_evidence for item in evidence_ids):
                raise ValueError("social snapshot references unknown evidence")

        for item in self._intents.values():
            require_concept(item.speaker_id)
            require_evidence(item.evidence_ids)
        for item in self._perspectives.values():
            require_concept(item.agent_id)
            if core.get_proposition(PropositionId(item.proposition_id)) is None:
                raise ValueError("social snapshot references an unknown perspective proposition")
        for item in self._inferences.values():
            require_concept(item.subject_id)
            if any(core.get_proposition(PropositionId(value)) is None for value in item.premise_ids):
                raise ValueError("social snapshot references an unknown inference premise")
            try:
                hypotheses.get(item.hypothesis_id)
            except KeyError:
                raise ValueError("social snapshot references an unknown hypothesis") from None
        for item in self._relationships.values():
            require_concept(item.first_id)
            require_concept(item.second_id)
            require_evidence(item.evidence_ids)
        for item in self._emotions.values():
            require_concept(item.person_id)
        for item in self._memories.values():
            for participant in item.participants:
                require_concept(participant)
            require_evidence(item.evidence_ids)
        for item in self._reputations.values():
            require_concept(item.target_id)
            require_concept(item.rater_id)
            require_evidence(item.evidence_ids)

    @property
    def intents(self) -> tuple[IntentReading, ...]:
        return tuple(self._intents.values())

    @property
    def inferences(self) -> tuple[SocialInferenceCandidate, ...]:
        return tuple(self._inferences.values())

    @property
    def emotion_readings(self) -> tuple[EmotionReading, ...]:
        return tuple(self._emotions.values())

    @property
    def memories(self) -> tuple[SocialMemory, ...]:
        return tuple(self._memories.values())

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "intents": [_record_dict(item) for item in self._intents.values()],
            "perspectives": [_record_dict(item) for item in self._perspectives.values()],
            "inferences": [_record_dict(item) for item in self._inferences.values()],
            "relationships": [_record_dict(item) for item in self._relationships.values()],
            "emotions": [_record_dict(item) for item in self._emotions.values()],
            "memories": [_record_dict(item) for item in self._memories.values()],
            "reputations": [_record_dict(item) for item in self._reputations.values()],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "SocialReasoningLedger":
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported social-reasoning snapshot")
        ledger = cls()
        collection_types = {
            "intents": IntentReading,
            "perspectives": PerspectiveRecord,
            "inferences": SocialInferenceCandidate,
            "relationships": RelationshipRecord,
            "emotions": EmotionReading,
            "memories": SocialMemory,
            "reputations": ReputationRating,
        }
        for name, record_type in collection_types.items():
            records = payload.get(name)
            if not isinstance(records, list):
                raise TypeError(f"social-reasoning {name} must be a list")
            target = getattr(ledger, f"_{name}")
            for raw in records:
                if not isinstance(raw, dict):
                    raise TypeError(f"social-reasoning {name} entries must be objects")
                fields = dict(raw)
                for field_name in (
                    "candidate_intents", "premise_ids", "evidence_ids", "participants"
                ):
                    if field_name in fields:
                        fields[field_name] = tuple(fields[field_name])
                if name == "emotions":
                    fields["candidate_emotions"] = tuple(
                        (str(item[0]), float(item[1]))
                        for item in fields["candidate_emotions"]
                    )
                item = record_type(**fields)
                if item.id in target:
                    raise ValueError(f"duplicate social-reasoning record ID: {item.id}")
                target[item.id] = item
        return ledger


def _record_dict(record: object) -> dict[str, object]:
    return {
        key: (list(value) if isinstance(value, tuple) else value)
        for key, value in vars(record).items()
    }


def _require_text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must not be empty")
    return value


def _unique_text(
    values: tuple[str, ...], name: str, *, allow_empty: bool = False
) -> tuple[str, ...]:
    if not isinstance(values, tuple):
        raise TypeError(f"{name} must be a tuple")
    normalized = tuple(_require_text(value, name).strip() for value in values)
    if not allow_empty and not normalized:
        raise ValueError(f"{name} must not be empty")
    if len(set(normalized)) != len(normalized):
        raise ValueError(f"{name} must be unique")
    return normalized


def _require_unit_interval(value: float, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be numeric")
    if not 0 <= value <= 1:
        raise ValueError(f"{name} must be between 0 and 1")


def _position_map(positions: tuple[tuple[str, str], ...], name: str) -> dict[str, str]:
    if not isinstance(positions, tuple):
        raise TypeError(f"{name} must be a tuple")
    result: dict[str, str] = {}
    for term, value in positions:
        term = _require_text(term, f"{name} term").strip()
        value = _require_text(value, f"{name} value").strip()
        if term in result:
            raise ValueError(f"{name} terms must be unique")
        result[term] = value
    return result
