"""Discover evidence-backed associations between unary properties.

This first general-discovery slice compares explicitly observed properties of
individual concepts. Missing propositions are treated as unknown, never as
negative observations. Results are descriptive associations, not causal rules.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import permutations

from eru.knowledge.core.hypotheses import (
    HypothesisRegistry,
    HypothesisStatus,
    SemanticHypothesis,
)
from eru.knowledge.core.semantic_core import (
    ConceptId,
    EvidenceStance,
    Polarity,
    PropositionAssessment,
    PropositionId,
    Quantification,
    Scope,
    SemanticCore,
)


@dataclass(frozen=True)
class PropertySignature:
    """The explicitly represented property and its semantic scope."""

    predicate: str
    scope: Scope
    quantification: Quantification
    context: str | None


@dataclass(frozen=True)
class PropertyObservation:
    """One subject's evidence-backed observation of a unary property."""

    subject_id: ConceptId
    signature: PropertySignature
    polarity: Polarity
    proposition_ids: tuple[PropositionId, ...]
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class ExcludedPropertyProposition:
    proposition_id: PropositionId
    reason: str
    subject_id: ConceptId | None = None
    signature: PropertySignature | None = None


@dataclass(frozen=True)
class RelationshipPattern:
    """A repeated, directional property association with inspectable examples."""

    antecedent: PropertySignature
    consequent: PropertySignature
    expected_polarity: Polarity
    supporting_subject_ids: tuple[ConceptId, ...]
    challenging_subject_ids: tuple[ConceptId, ...]
    ambiguous_subject_ids: tuple[ConceptId, ...]
    hypotheses: tuple[SemanticHypothesis, ...]
    # Frozen boundary of the population and evidence considered at discovery time.
    # Validation must not reuse these subjects or evidence records.
    discovery_subject_ids: tuple[ConceptId, ...] = ()
    discovery_evidence_ids: tuple[str, ...] = ()

    @property
    def independent_support_count(self) -> int:
        return len(self.supporting_subject_ids)

    @property
    def independent_challenge_count(self) -> int:
        return len(self.challenging_subject_ids)


@dataclass(frozen=True)
class RelationshipPatternDiscovery:
    observations: tuple[PropertyObservation, ...]
    patterns: tuple[RelationshipPattern, ...]
    excluded_propositions: tuple[ExcludedPropertyProposition, ...]


class RelationshipPatternDiscoverer:
    """Find recurring associations between explicitly observed unary properties.

    Each concept is one independent example. Multiple propositions or evidence
    records about the same concept do not increase the independent-example count.
    Both sides of a comparison must be explicitly observed and supported.
    """

    def __init__(
        self,
        core: SemanticCore,
        hypotheses: HypothesisRegistry,
        *,
        minimum_examples: int = 2,
    ) -> None:
        if (
            isinstance(minimum_examples, bool)
            or not isinstance(minimum_examples, int)
            or minimum_examples < 2
        ):
            raise ValueError("minimum_examples must be an integer of at least 2")
        self.core = core
        self.hypotheses = hypotheses
        self.minimum_examples = minimum_examples

    def discover(self) -> RelationshipPatternDiscovery:
        observations, excluded = self._collect_observations()
        by_subject: dict[
            ConceptId, dict[PropertySignature, PropertyObservation]
        ] = {}
        for observation in observations:
            by_subject.setdefault(observation.subject_id, {})[
                observation.signature
            ] = observation

        signatures = sorted(
            {item.signature for item in observations},
            key=self._signature_key,
        )
        patterns: list[RelationshipPattern] = []

        for antecedent, consequent in permutations(signatures, 2):
            if not self._same_comparison_scope(antecedent, consequent):
                continue

            examples: list[
                tuple[ConceptId, Polarity, tuple[str, ...], tuple[str, ...]]
            ] = []
            antecedent_subjects = {
                subject_id for subject_id, properties in by_subject.items()
                if (item := properties.get(antecedent)) is not None
                and item.polarity is Polarity.POSITIVE
            }
            ambiguous_subjects = sorted(
                {
                    item.subject_id
                    for item in excluded
                    if item.subject_id in antecedent_subjects
                    and item.signature == consequent
                    and "opposing supported polarities" in item.reason
                },
                key=str,
            )
            for subject_id, properties in by_subject.items():
                first = properties.get(antecedent)
                second = properties.get(consequent)
                if first is None or second is None:
                    continue
                if first.polarity is not Polarity.POSITIVE:
                    continue
                if second.polarity not in (Polarity.POSITIVE, Polarity.NEGATIVE):
                    continue
                examples.append((
                    subject_id,
                    second.polarity,
                    first.evidence_ids,
                    second.evidence_ids,
                ))

            for expected in (Polarity.POSITIVE, Polarity.NEGATIVE):
                supporting = tuple(sorted(
                    (subject for subject, polarity, _, _ in examples if polarity is expected),
                    key=str,
                ))
                challenging = tuple(sorted(
                    (subject for subject, polarity, _, _ in examples if polarity is not expected),
                    key=str,
                ))
                if len(supporting) < self.minimum_examples:
                    continue

                target_id = self._target_id(antecedent, consequent)
                context = self._context(antecedent)
                interpretation = (
                    f"Among observed concepts with property {antecedent.predicate!r}, "
                    f"property {consequent.predicate!r} was explicitly observed as "
                    f"{expected.value.lower()}."
                )
                existing = next(
                    (
                        item for item in self.hypotheses.all()
                        if item.target_kind == "PROPERTY_ASSOCIATION"
                        and item.target_id == target_id
                        and item.context == context
                        and item.interpretation == interpretation
                        and item.status not in {
                            HypothesisStatus.REJECTED,
                            HypothesisStatus.SUPERSEDED,
                        }
                    ),
                    None,
                )
                hypothesis = existing or self.hypotheses.propose(
                    "PROPERTY_ASSOCIATION",
                    target_id,
                    interpretation,
                    context=context,
                )

                example_by_subject = {
                    subject: (antecedent_evidence_ids, consequent_evidence_ids)
                    for subject, _, antecedent_evidence_ids, consequent_evidence_ids
                    in examples
                }
                for subject_id in (*supporting, *challenging):
                    antecedent_evidence_ids, consequent_evidence_ids = (
                        example_by_subject[subject_id]
                    )
                    # Evidence for the antecedent establishes that the sample
                    # meets the condition; consequent evidence supports or
                    # challenges the proposed association.
                    for evidence_id in antecedent_evidence_ids:
                        self.hypotheses.attach_evidence(
                            hypothesis.id, evidence_id, supports=True
                        )
                    for evidence_id in consequent_evidence_ids:
                        self.hypotheses.attach_evidence(
                            hypothesis.id,
                            evidence_id,
                            supports=subject_id in supporting,
                        )

                patterns.append(
                    RelationshipPattern(
                        antecedent,
                        consequent,
                        expected,
                        supporting,
                        challenging,
                        tuple(sorted(ambiguous_subjects, key=str)),
                        (self.hypotheses.get(hypothesis.id),),
                        tuple(sorted(antecedent_subjects, key=str)),
                        tuple(sorted({
                            evidence_id
                            for subject_id in antecedent_subjects
                            for signature in (antecedent, consequent)
                            for observation in (by_subject[subject_id].get(signature),)
                            if observation is not None
                            for evidence_id in observation.evidence_ids
                        })),
                    )
                )

        return RelationshipPatternDiscovery(
            observations,
            tuple(patterns),
            tuple(excluded),
        )

    def _collect_observations(
        self,
    ) -> tuple[
        tuple[PropertyObservation, ...],
        tuple[ExcludedPropertyProposition, ...],
    ]:
        grouped: dict[
            tuple[ConceptId, PropertySignature, Polarity],
            tuple[list[PropositionId], set[str]],
        ] = {}
        excluded: list[ExcludedPropertyProposition] = []

        for proposition in self.core.propositions():
            if len(proposition.arguments) != 1 or proposition.arguments[0].role != "SUBJECT":
                continue
            subject_id = proposition.arguments[0].referent
            if not self.core.has_concept(ConceptId(str(subject_id))):
                continue
            signature = PropertySignature(
                " ".join(proposition.predicate.casefold().split()),
                proposition.scope,
                proposition.quantification,
                proposition.context,
            )
            if proposition.polarity not in (Polarity.POSITIVE, Polarity.NEGATIVE):
                excluded.append(ExcludedPropertyProposition(
                    proposition.id, "property polarity is unresolved",
                    ConceptId(str(subject_id)), signature,
                ))
                continue

            evidence = self.core.evidence_for(proposition.id)
            supporting = tuple(
                item for item in evidence if item.stance is EvidenceStance.SUPPORTS
            )
            challenging = tuple(
                item for item in evidence if item.stance is EvidenceStance.CHALLENGES
            )
            if not supporting:
                excluded.append(ExcludedPropertyProposition(
                    proposition.id, "no direct supporting evidence",
                    ConceptId(str(subject_id)), signature,
                ))
                continue
            if challenging or self.core.assessment_for(proposition.id) is not PropositionAssessment.SUPPORTED:
                excluded.append(ExcludedPropertyProposition(
                    proposition.id, "proposition is challenged or not supported",
                    ConceptId(str(subject_id)), signature,
                ))
                continue

            key = (ConceptId(str(subject_id)), signature, proposition.polarity)
            proposition_ids, evidence_ids = grouped.setdefault(key, ([], set()))
            proposition_ids.append(proposition.id)
            evidence_ids.update(str(item.id) for item in supporting)

        observations = tuple(
            PropertyObservation(
                subject,
                signature,
                polarity,
                tuple(sorted(proposition_ids, key=str)),
                tuple(sorted(evidence_ids)),
            )
            for (subject, signature, polarity), (proposition_ids, evidence_ids)
            in grouped.items()
        )

        # Opposing explicit observations for the same subject/property are
        # ambiguous. Exclude both sides rather than selecting one by insertion order.
        polarities: dict[tuple[ConceptId, PropertySignature], set[Polarity]] = {}
        for item in observations:
            polarities.setdefault((item.subject_id, item.signature), set()).add(item.polarity)
        conflicted = {
            key for key, values in polarities.items()
            if len(values) > 1
        }
        filtered = tuple(
            item for item in observations
            if (item.subject_id, item.signature) not in conflicted
        )
        for subject, signature in conflicted:
            proposition_ids = [
                proposition_id
                for item in observations
                if item.subject_id == subject and item.signature == signature
                for proposition_id in item.proposition_ids
            ]
            excluded.extend(
                ExcludedPropertyProposition(
                    proposition_id,
                    "opposing supported polarities exist for this subject/property",
                    subject,
                    signature,
                )
                for proposition_id in proposition_ids
            )
        return filtered, tuple(excluded)

    @staticmethod
    def _same_comparison_scope(
        first: PropertySignature,
        second: PropertySignature,
    ) -> bool:
        return (
            first.scope is second.scope
            and first.quantification is second.quantification
            and first.context == second.context
        )

    @staticmethod
    def _signature_key(signature: PropertySignature) -> tuple[str, str, str, str]:
        return (
            signature.predicate,
            signature.scope.value,
            signature.quantification.value,
            signature.context or "",
        )

    @classmethod
    def _target_id(
        cls,
        antecedent: PropertySignature,
        consequent: PropertySignature,
    ) -> str:
        return (
            f"{cls._signature_key(antecedent)!r}"
            f"->"
            f"{cls._signature_key(consequent)!r}"
        )

    @staticmethod
    def _context(signature: PropertySignature) -> str:
        return (
            f"scope={signature.scope.value}; "
            f"quantification={signature.quantification.value}; "
            f"context={signature.context!r}"
        )
