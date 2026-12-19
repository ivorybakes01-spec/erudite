"""Bounded creative candidates kept separate from asserted knowledge."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations
from uuid import uuid4

from eru.knowledge.core.hypotheses import HypothesisRegistry
from eru.knowledge.core.semantic_core import (
    ConceptId,
    PropositionAssessment,
    PropositionId,
    SemanticCore,
)


@dataclass(frozen=True)
class ConceptAssociation:
    source_concept_id: str
    related_concept_id: str
    relation: str
    proposition_id: str
    evidence_ids: tuple[str, ...]
    context: str | None


@dataclass(frozen=True)
class CreativeIdea:
    id: str
    hypothesis_id: str
    concept_ids: tuple[str, ...]
    prompt: str
    context: str | None


@dataclass(frozen=True)
class HypotheticalScenario:
    id: str
    premise_ids: tuple[str, ...]
    assumptions: tuple[str, ...]
    possibilities: tuple[str, ...]
    context: str | None


@dataclass(frozen=True)
class DesignCandidate:
    id: str
    component_ids: tuple[str, ...]
    source_design_id: str | None
    context: str | None
    hypothesis_id: str


@dataclass(frozen=True)
class DesignEvaluation:
    design_id: str
    satisfied_requirements: tuple[str, ...]
    missing_requirements: tuple[str, ...]
    forbidden_components: tuple[str, ...]
    aesthetic_ratings: tuple[tuple[str, float], ...]
    aesthetic_score: float | None
    viable: bool


@dataclass(frozen=True)
class InnovationAssessment:
    design_id: str
    structurally_novel: bool
    similar_design_ids: tuple[str, ...]
    note: str


class CreativityLedger:
    """Keep generated ideas, scenarios, and designs as reviewable candidates."""

    FORMAT = "eru.creativity-ledger"
    VERSION = 1

    def __init__(self) -> None:
        self._ideas: dict[str, CreativeIdea] = {}
        self._idea_keys: dict[tuple[tuple[str, ...], str, str | None], str] = {}
        self._scenarios: dict[str, HypotheticalScenario] = {}
        self._designs: dict[str, DesignCandidate] = {}

    def associations(
        self,
        core: SemanticCore,
        concept_id: ConceptId,
        *,
        context: str | None = None,
        limit: int = 50,
    ) -> tuple[ConceptAssociation, ...]:
        if core.get_concept(concept_id) is None:
            raise KeyError(f"unknown concept ID: {concept_id}")
        if limit < 1:
            raise ValueError("association limit must be positive")
        found: list[ConceptAssociation] = []
        for proposition in core.propositions():
            if proposition.context != context:
                continue
            if core.assessment_for(proposition.id) is not PropositionAssessment.SUPPORTED:
                continue
            if not any(item.referent == concept_id for item in proposition.arguments):
                continue
            evidence_ids = tuple(str(item.id) for item in core.evidence_for(proposition.id))
            for argument in proposition.arguments:
                if (
                    argument.referent == concept_id
                    or core.get_concept(ConceptId(str(argument.referent))) is None
                ):
                    continue
                found.append(ConceptAssociation(
                    str(concept_id),
                    str(argument.referent),
                    proposition.predicate,
                    str(proposition.id),
                    evidence_ids,
                    proposition.context,
                ))
        found.sort(
            key=lambda item: (
                item.relation.casefold(),
                item.related_concept_id,
                item.proposition_id,
            )
        )
        return tuple(found[:limit])

    def generate_ideas(
        self,
        core: SemanticCore,
        hypotheses: HypothesisRegistry,
        concept_ids: tuple[ConceptId, ...],
        *,
        prompt: str,
        context: str | None = None,
        max_ideas: int = 20,
    ) -> tuple[CreativeIdea, ...]:
        if len(concept_ids) < 2:
            raise ValueError("creative combination requires at least two concepts")
        if not prompt.strip():
            raise ValueError("idea prompt must not be empty")
        if max_ideas < 1:
            raise ValueError("idea limit must be positive")
        normalized_ids = tuple(dict.fromkeys(str(item) for item in concept_ids))
        if len(normalized_ids) < 2:
            raise ValueError("creative combination requires two distinct concepts")
        labels_by_id: dict[str, str] = {}
        for concept_id in normalized_ids:
            concept = core.get_concept(ConceptId(concept_id))
            if concept is None:
                raise KeyError(f"unknown concept ID: {concept_id}")
            labels_by_id[concept_id] = concept.label or concept_id
        generated: list[CreativeIdea] = []
        for pair in combinations(normalized_ids, 2):
            key = (tuple(sorted(pair)), " ".join(prompt.split()), context)
            existing_id = self._idea_keys.get(key)
            if existing_id is not None:
                generated.append(self._ideas[existing_id])
                if len(generated) >= max_ideas:
                    break
                continue
            labels = tuple(labels_by_id[item] for item in pair)
            text = f"{prompt.strip()} - combine {labels[0]} with {labels[1]}"
            hypothesis = hypotheses.propose(
                "CREATIVE_IDEA",
                sha256("\0".join((*key[0], key[1], context or "")).encode()).hexdigest()[:20],
                text,
                context=context,
            )
            idea = CreativeIdea(str(uuid4()), hypothesis.id, pair, prompt.strip(), context)
            self._ideas[idea.id] = idea
            self._idea_keys[key] = idea.id
            generated.append(idea)
            if len(generated) >= max_ideas:
                break
        return tuple(generated)

    def imagine(
        self,
        premise_ids: tuple[PropositionId, ...],
        *,
        assumptions: tuple[str, ...],
        possibilities: tuple[str, ...],
        context: str | None,
        max_items: int = 20,
    ) -> HypotheticalScenario:
        if not premise_ids:
            raise ValueError("an imagined scenario needs at least one referenced premise")
        if not assumptions or any(not item.strip() for item in assumptions):
            raise ValueError("scenario assumptions must be non-empty")
        if not possibilities or any(not item.strip() for item in possibilities):
            raise ValueError("scenario possibilities must be non-empty")
        if len(assumptions) + len(possibilities) > max_items:
            raise ValueError("scenario exceeds the configured item limit")
        scenario = HypotheticalScenario(
            str(uuid4()),
            tuple(str(item) for item in premise_ids),
            tuple(item.strip() for item in assumptions),
            tuple(item.strip() for item in possibilities),
            context,
        )
        self._scenarios[scenario.id] = scenario
        return scenario

    def create_design(
        self,
        core: SemanticCore,
        hypotheses: HypothesisRegistry,
        component_ids: tuple[ConceptId, ...],
        *,
        context: str | None,
        source_design_id: str | None = None,
    ) -> DesignCandidate:
        if not component_ids:
            raise ValueError("a design requires at least one component")
        ids = tuple(dict.fromkeys(str(item) for item in component_ids))
        for concept_id in ids:
            if core.get_concept(ConceptId(concept_id)) is None:
                raise KeyError(f"unknown design component concept: {concept_id}")
        fingerprint = sha256(
            "\0".join((*sorted(ids), context or "")).encode()
        ).hexdigest()[:20]
        hypothesis = hypotheses.propose(
            "DESIGN_CANDIDATE",
            fingerprint,
            f"Hypothetical design using component IDs: {', '.join(ids)}",
            context=context,
        )
        design = DesignCandidate(
            str(uuid4()), ids, source_design_id, context, hypothesis.id
        )
        self._designs[design.id] = design
        return design

    def alternatives(
        self,
        core: SemanticCore,
        hypotheses: HypothesisRegistry,
        design_id: str,
        substitute_ids: tuple[ConceptId, ...],
        *,
        max_alternatives: int = 20,
    ) -> tuple[DesignCandidate, ...]:
        if max_alternatives < 1:
            raise ValueError("alternative limit must be positive")
        try:
            base = self._designs[design_id]
        except KeyError:
            raise KeyError(f"unknown design candidate: {design_id}") from None
        substitutions = tuple(dict.fromkeys(str(item) for item in substitute_ids))
        for concept_id in substitutions:
            if core.get_concept(ConceptId(concept_id)) is None:
                raise KeyError(f"unknown substitute concept: {concept_id}")
        result: list[DesignCandidate] = []
        seen: set[tuple[str, ...]] = {base.component_ids}
        for index, old_id in enumerate(base.component_ids):
            for replacement in substitutions:
                if replacement == old_id:
                    continue
                candidate_ids = list(base.component_ids)
                candidate_ids[index] = replacement
                signature = tuple(candidate_ids)
                if signature in seen:
                    continue
                seen.add(signature)
                result.append(self.create_design(
                    core,
                    hypotheses,
                    tuple(ConceptId(item) for item in signature),
                    context=base.context,
                    source_design_id=base.id,
                ))
                if len(result) >= max_alternatives:
                    return tuple(result)
        return tuple(result)

    def evaluate_design(
        self,
        design_id: str,
        *,
        required_components: tuple[str, ...] = (),
        forbidden_components: tuple[str, ...] = (),
        aesthetic_ratings: tuple[tuple[str, float], ...] = (),
    ) -> DesignEvaluation:
        try:
            design = self._designs[design_id]
        except KeyError:
            raise KeyError(f"unknown design candidate: {design_id}") from None
        if len({name for name, _ in aesthetic_ratings}) != len(aesthetic_ratings):
            raise ValueError("aesthetic rating criteria must have unique names")
        if any(not name.strip() for name, _ in aesthetic_ratings):
            raise ValueError("aesthetic rating names must not be empty")
        for _, rating in aesthetic_ratings:
            if isinstance(rating, bool) or not isinstance(rating, (int, float)) or not 0 <= rating <= 1:
                raise ValueError("aesthetic ratings must be between 0 and 1")
        components = set(design.component_ids)
        required = set(required_components)
        forbidden = set(forbidden_components)
        satisfied = tuple(sorted(components & required))
        missing = tuple(sorted(required - components))
        present_forbidden = tuple(sorted(components & forbidden))
        score = (
            None
            if not aesthetic_ratings
            else sum(value for _, value in aesthetic_ratings) / len(aesthetic_ratings)
        )
        return DesignEvaluation(
            design.id,
            satisfied,
            missing,
            present_forbidden,
            aesthetic_ratings,
            score,
            not missing and not present_forbidden,
        )

    def assess_innovation(self, design_id: str) -> InnovationAssessment:
        try:
            design = self._designs[design_id]
        except KeyError:
            raise KeyError(f"unknown design candidate: {design_id}") from None
        signature = frozenset(design.component_ids)
        similar = tuple(
            item.id
            for item in self._designs.values()
            if item.id != design.id
            and frozenset(item.component_ids) == signature
        )
        return InnovationAssessment(
            design.id,
            not similar,
            similar,
            "Structural novelty only; it does not measure usefulness, quality, or world truth.",
        )

    @property
    def ideas(self) -> tuple[CreativeIdea, ...]:
        return tuple(self._ideas.values())

    @property
    def scenarios(self) -> tuple[HypotheticalScenario, ...]:
        return tuple(self._scenarios.values())

    @property
    def designs(self) -> tuple[DesignCandidate, ...]:
        return tuple(self._designs.values())

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "ideas": [
                {
                    "id": item.id,
                    "hypothesis_id": item.hypothesis_id,
                    "concept_ids": list(item.concept_ids),
                    "prompt": item.prompt,
                    "context": item.context,
                }
                for item in self._ideas.values()
            ],
            "scenarios": [
                {
                    "id": item.id,
                    "premise_ids": list(item.premise_ids),
                    "assumptions": list(item.assumptions),
                    "possibilities": list(item.possibilities),
                    "context": item.context,
                }
                for item in self._scenarios.values()
            ],
            "designs": [
                {
                    "id": item.id,
                    "component_ids": list(item.component_ids),
                    "source_design_id": item.source_design_id,
                    "context": item.context,
                    "hypothesis_id": item.hypothesis_id,
                }
                for item in self._designs.values()
            ],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "CreativityLedger":
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported creativity ledger snapshot")
        result = cls()
        for key in ("ideas", "scenarios", "designs"):
            if not isinstance(payload.get(key), list):
                raise TypeError(f"creativity {key} must be a list")
        for raw in payload["ideas"]:
            if not isinstance(raw, dict):
                raise TypeError("creative idea entries must be objects")
            item = CreativeIdea(
                str(raw["id"]), str(raw["hypothesis_id"]),
                tuple(str(value) for value in raw["concept_ids"]),
                str(raw["prompt"]),
                None if raw.get("context") is None else str(raw["context"]),
            )
            result._ideas[item.id] = item
            result._idea_keys[(
                tuple(sorted(item.concept_ids)),
                " ".join(item.prompt.split()),
                item.context,
            )] = item.id
        for raw in payload["scenarios"]:
            if not isinstance(raw, dict):
                raise TypeError("hypothetical scenario entries must be objects")
            item = HypotheticalScenario(
                str(raw["id"]),
                tuple(str(value) for value in raw["premise_ids"]),
                tuple(str(value) for value in raw["assumptions"]),
                tuple(str(value) for value in raw["possibilities"]),
                None if raw.get("context") is None else str(raw["context"]),
            )
            result._scenarios[item.id] = item
        for raw in payload["designs"]:
            if not isinstance(raw, dict):
                raise TypeError("design entries must be objects")
            item = DesignCandidate(
                str(raw["id"]),
                tuple(str(value) for value in raw["component_ids"]),
                None if raw.get("source_design_id") is None else str(raw["source_design_id"]),
                None if raw.get("context") is None else str(raw["context"]),
                str(raw["hypothesis_id"]),
            )
            result._designs[item.id] = item
        return result
