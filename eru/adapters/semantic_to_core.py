"""Promote parsed semantic interpretations into canonical SemanticCore records."""

from __future__ import annotations

from dataclasses import dataclass

from eru.semantics.semantic import (
    Entity,
    Proposition as InterpretedProposition,
    SemanticPolarity,
    SemanticQuantification,
    SemanticResult,
    SemanticScope,
    SemanticStatus,
    parse_semantic,
)
from eru.knowledge.core.semantic_core import (
    Argument,
    Concept,
    ConceptId,
    Evidence,
    EvidenceStance,
    Polarity,
    Proposition as CoreProposition,
    Quantification,
    Scope,
    SemanticCore,
)


@dataclass(frozen=True)
class ConceptPromotion:
    concept: Concept
    created: bool


@dataclass(frozen=True)
class SemanticPromotionResult:
    interpretation: SemanticResult
    concepts: tuple[ConceptPromotion, ...] = ()
    proposition: CoreProposition | None = None
    evidence: Evidence | None = None
    proposition_created: bool = False
    failure: str | None = None

    @property
    def promoted(self) -> bool:
        return self.failure is None and self.proposition is not None and self.evidence is not None


class SemanticCorePromoter:
    """Promote supported semantic interpretations into an in-memory core."""

    def __init__(self, core: SemanticCore) -> None:
        self.core = core
        self._concept_ids: dict[str, ConceptId] = {
            concept.label.strip().casefold(): concept.id
            for concept in core.concepts()
            if concept.label is not None
        }

    def promote_text(
        self,
        text: str,
        *,
        source: str = "user_input",
    ) -> SemanticPromotionResult:
        return self.promote(parse_semantic(text), source_text=text, source=source)

    def promote(
        self,
        interpretation: SemanticResult,
        *,
        source_text: str,
        source: str = "user_input",
    ) -> SemanticPromotionResult:
        proposition = interpretation.meaning
        failure = self._promotion_failure(interpretation, proposition)
        if failure is not None:
            return SemanticPromotionResult(interpretation, failure=failure)
        if (
            not isinstance(proposition, InterpretedProposition)
            or not isinstance(proposition.subject, Entity)
            or not isinstance(proposition.object, Entity)
        ):
            return SemanticPromotionResult(
                interpretation,
                failure="interpretation changed after promotion validation",
            )
        resolved = (
            self._resolve_concept(proposition.subject),
            self._resolve_concept(proposition.object),
        )
        additional: list[tuple[str, ConceptPromotion]] = []
        for role, value in proposition.additional_arguments:
            if not isinstance(value, Entity):
                return SemanticPromotionResult(
                    interpretation,
                    failure=f"additional argument {role!r} must resolve to a semantic value",
                )
            additional.append((role, self._resolve_concept(value)))
        arguments = (
            *self._arguments_for(
                proposition,
                resolved[0].concept.id,
                resolved[1].concept.id,
            ),
            *(
                Argument(role, concept.concept.id)
                for role, concept in additional
            ),
        )
        previous_proposition_count = len(self.core.propositions())
        canonical_proposition = self.core.create_proposition(
            proposition.relation,
            tuple(arguments),
            polarity=Polarity[proposition.polarity.value],
            scope=Scope[proposition.scope.value],
            quantification=Quantification[proposition.quantification.value],
        )
        evidence = self.core.create_evidence(
            canonical_proposition.id,
            EvidenceStance.SUPPORTS,
            source,
            1.0,
            content=source_text,
        )
        return SemanticPromotionResult(
            interpretation=interpretation,
            concepts=(*resolved, *(concept for _, concept in additional)),
            proposition=canonical_proposition,
            evidence=evidence,
            proposition_created=len(self.core.propositions()) > previous_proposition_count,
        )

    @staticmethod
    def _promotion_failure(
        interpretation: SemanticResult,
        meaning: object,
    ) -> str | None:
        if interpretation.status in {
            SemanticStatus.UNKNOWN,
            SemanticStatus.AMBIGUOUS,
            SemanticStatus.INCOMPLETE,
        }:
            return f"interpretation status is {interpretation.status.value}"
        if not isinstance(meaning, InterpretedProposition):
            return "interpretation does not contain a proposition"
        if meaning.status is not SemanticStatus.ASSERTED:
            return f"proposition status is {meaning.status.value}, not ASSERTED"
        if not isinstance(meaning.subject, Entity) or not isinstance(meaning.object, Entity):
            return "proposition arguments must be resolved entities"
        if any(
            not isinstance(value, Entity)
            for _, value in meaning.additional_arguments
        ):
            return "additional proposition arguments must be resolved semantic values"
        if any(
            not role.strip()
            for role, _ in meaning.additional_arguments
        ):
            return "additional proposition argument roles must not be empty"
        if not meaning.subject.name.strip() or not meaning.object.name.strip():
            return "proposition contains an empty entity name"
        if meaning.polarity is SemanticPolarity.UNRESOLVED:
            return "proposition polarity is unresolved"
        if meaning.scope is SemanticScope.UNRESOLVED:
            return "proposition scope is unresolved"
        if meaning.quantification is SemanticQuantification.UNRESOLVED:
            return "proposition quantification is unresolved"
        return None

    def _resolve_concept(self, referent: Entity) -> ConceptPromotion:
        label = referent.name.strip()
        key = label.casefold()
        existing_id = self._concept_ids.get(key)
        if existing_id is not None:
            concept = self.core.get_concept(existing_id)
            if concept is not None:
                return ConceptPromotion(concept, False)
        concept = self.core.create_concept(label=label)
        self._concept_ids[key] = concept.id
        return ConceptPromotion(concept, True)

    @staticmethod
    def _arguments_for(
        proposition: InterpretedProposition,
        subject_id: ConceptId,
        object_id: ConceptId,
    ) -> tuple[Argument, ...]:
        if proposition.relation == "IS_A" and proposition.scope is SemanticScope.INDIVIDUAL:
            return (
                Argument("INSTANCE", subject_id),
                Argument("KIND", object_id),
            )
        if proposition.relation == "CAN":
            return (
                Argument("SUBJECT", subject_id),
                Argument("ACTION", object_id),
            )
        if proposition.relation == "HAS_PROPERTY":
            return (
                Argument("SUBJECT", subject_id),
                Argument("PROPERTY", object_id),
            )
        return (
            Argument("SUBJECT", subject_id),
            Argument("OBJECT", object_id),
        )
