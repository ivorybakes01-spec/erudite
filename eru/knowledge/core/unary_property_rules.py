"""Review-gated, executable rules for unary-property associations.

These rules are intentionally separate from TripleRule: a unary property has
one SUBJECT argument and must never be padded into a subject-predicate-object
triple. They are defeasible observational generalizations, not causal laws.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from eru.knowledge.core.relationship_pattern_discoverer import PropertySignature
from eru.knowledge.core.semantic_core import (
    Argument,
    ConceptId,
    Polarity,
    Proposition,
    PropositionAssessment,
    PropositionId,
    Quantification,
    Scope,
    SemanticCore,
)


@dataclass(frozen=True)
class UnaryPropertyRule:
    hypothesis_id: str
    discovery_hypothesis_id: str
    antecedent: PropertySignature
    consequent: PropertySignature
    expected_polarity: Polarity
    discovery_evidence_ids: tuple[str, ...]
    validation_evidence_ids: tuple[str, ...]
    validation_subject_ids: tuple[ConceptId, ...]
    discovery_subject_ids: tuple[ConceptId, ...]
    supporting_subject_ids: tuple[ConceptId, ...]
    challenging_subject_ids: tuple[ConceptId, ...]
    ambiguous_subject_ids: tuple[ConceptId, ...]

    def __post_init__(self) -> None:
        if not self.hypothesis_id.strip() or not self.discovery_hypothesis_id.strip():
            raise ValueError("unary rule hypothesis IDs must not be empty")
        if self.antecedent.context != self.consequent.context:
            raise ValueError("unary rule properties must share an exact context")
        if self.antecedent.scope is not self.consequent.scope:
            raise ValueError("unary rule properties must share scope")
        if self.antecedent.quantification is not self.consequent.quantification:
            raise ValueError("unary rule properties must share quantification")
        if self.antecedent.predicate == self.consequent.predicate:
            raise ValueError("unary rule cannot imply a property from itself")
        if self.expected_polarity not in (Polarity.POSITIVE, Polarity.NEGATIVE):
            raise ValueError("unary rule requires an explicit expected polarity")
        if len(self.validation_subject_ids) < 2:
            raise ValueError("unary rule requires at least two independent validation subjects")
        if not self.validation_evidence_ids:
            raise ValueError("unary rule requires validation evidence")
        if len(set(self.validation_subject_ids)) != len(self.validation_subject_ids):
            raise ValueError("validation subject IDs must be unique")
        for name, values in (
            ("discovery", self.discovery_subject_ids),
            ("supporting", self.supporting_subject_ids),
            ("challenging", self.challenging_subject_ids),
            ("ambiguous", self.ambiguous_subject_ids),
        ):
            if len(set(values)) != len(values):
                raise ValueError(f"{name} subject IDs must be unique")
        discovery = set(self.discovery_subject_ids)
        if not set(self.supporting_subject_ids).issubset(discovery):
            raise ValueError("supporting discovery subjects must belong to discovery population")
        if not set(self.challenging_subject_ids).issubset(discovery):
            raise ValueError("challenging discovery subjects must belong to discovery population")
        if set(self.supporting_subject_ids) & set(self.challenging_subject_ids):
            raise ValueError("a discovery subject cannot both support and challenge")
        if self.challenging_subject_ids:
            raise ValueError("executable unary rule cannot retain discovery counterexamples")
        if not set(self.ambiguous_subject_ids).issubset(discovery):
            raise ValueError("ambiguous subjects must belong to discovery population")
        if set(self.validation_subject_ids) & discovery:
            raise ValueError("held-out validation subjects cannot overlap discovery subjects")
        if any(not item.strip() for item in (*self.discovery_evidence_ids, *self.validation_evidence_ids)):
            raise ValueError("unary rule evidence IDs must be non-empty")
        if len(set(self.discovery_evidence_ids)) != len(self.discovery_evidence_ids):
            raise ValueError("discovery evidence IDs must be unique")
        if len(set(self.validation_evidence_ids)) != len(self.validation_evidence_ids):
            raise ValueError("validation evidence IDs must be unique")
        if set(self.discovery_evidence_ids) & set(self.validation_evidence_ids):
            raise ValueError("discovery and validation evidence must be independent")

    @property
    def name(self) -> str:
        return f"unary-property:{self.hypothesis_id}"

    def to_dict(self) -> dict[str, object]:
        def signature(value: PropertySignature) -> dict[str, object]:
            return {
                "predicate": value.predicate,
                "scope": value.scope.value,
                "quantification": value.quantification.value,
                "context": value.context,
            }
        return {
            "hypothesis_id": self.hypothesis_id,
            "discovery_hypothesis_id": self.discovery_hypothesis_id,
            "antecedent": signature(self.antecedent),
            "consequent": signature(self.consequent),
            "expected_polarity": self.expected_polarity.value,
            "discovery_evidence_ids": list(self.discovery_evidence_ids),
            "validation_evidence_ids": list(self.validation_evidence_ids),
            "validation_subject_ids": [str(item) for item in self.validation_subject_ids],
            "discovery_subject_ids": [str(item) for item in self.discovery_subject_ids],
            "supporting_subject_ids": [str(item) for item in self.supporting_subject_ids],
            "challenging_subject_ids": [str(item) for item in self.challenging_subject_ids],
            "ambiguous_subject_ids": [str(item) for item in self.ambiguous_subject_ids],
        }

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> "UnaryPropertyRule":
        def signature(key: str) -> PropertySignature:
            item = raw.get(key)
            if not isinstance(item, dict):
                raise TypeError(f"unary rule {key} must be an object")
            return PropertySignature(
                str(item["predicate"]),
                Scope(str(item["scope"])),
                Quantification(str(item["quantification"])),
                None if item.get("context") is None else str(item["context"]),
            )
        discovery = raw.get("discovery_evidence_ids")
        validation = raw.get("validation_evidence_ids")
        subjects = raw.get("validation_subject_ids")
        discovery_subjects = raw.get("discovery_subject_ids")
        supporting_subjects = raw.get("supporting_subject_ids")
        challenging_subjects = raw.get("challenging_subject_ids")
        ambiguous_subjects = raw.get("ambiguous_subject_ids")
        lists = (discovery, validation, subjects, discovery_subjects,
                 supporting_subjects, challenging_subjects, ambiguous_subjects)
        if any(not isinstance(item, list) for item in lists):
            raise TypeError("unary rule evidence and subject IDs must be lists")
        if any(not isinstance(item, str) for values in lists for item in values):
            raise TypeError("unary rule IDs must be strings")
        return cls(
            str(raw["hypothesis_id"]),
            str(raw["discovery_hypothesis_id"]),
            signature("antecedent"),
            signature("consequent"),
            Polarity(str(raw["expected_polarity"])),
            tuple(discovery),
            tuple(validation),
            tuple(ConceptId(item) for item in subjects),
            tuple(ConceptId(item) for item in discovery_subjects),
            tuple(ConceptId(item) for item in supporting_subjects),
            tuple(ConceptId(item) for item in challenging_subjects),
            tuple(ConceptId(item) for item in ambiguous_subjects),
        )


@dataclass(frozen=True)
class UnaryPropertyInference:
    rule_id: str
    subject_id: ConceptId
    premise_id: PropositionId
    conclusion: Proposition
    derivation_id: str


@dataclass(frozen=True)
class UnaryPropertyInferenceRun:
    inferences: tuple[UnaryPropertyInference, ...]
    skipped_counterexamples: tuple[ConceptId, ...]


class UnaryPropertyRuleEngine:
    """Apply explicitly approved unary association rules to supported properties."""

    def __init__(self, core: SemanticCore) -> None:
        self.core = core

    @staticmethod
    def _owner_id(rule: UnaryPropertyRule) -> str:
        return f"eru.unary-property-rule-engine:{rule.hypothesis_id}"

    def run(
        self,
        rules: Iterable[UnaryPropertyRule],
        *,
        context_scope: tuple[str | None, ...] | None = None,
        max_inferences: int = 10_000,
    ) -> UnaryPropertyInferenceRun:
        if max_inferences < 1:
            raise ValueError("max_inferences must be at least one")
        selected = tuple(rules)
        if len({item.hypothesis_id for item in selected}) != len(selected):
            raise ValueError("unary rule set contains duplicate hypothesis IDs")
        inferences: list[UnaryPropertyInference] = []
        skipped: set[ConceptId] = set()
        for rule in selected:
            if context_scope is not None and rule.antecedent.context not in context_scope:
                continue
            owner_id = self._owner_id(rule)
            self.core.remove_rule_engine_derivations(
                context_scope=(rule.consequent.context,),
                engine_owner_id=owner_id,
            )
            supported = tuple(
                item for item in self.core.propositions()
                if self.core.assessment_for(item.id) in (
                    PropositionAssessment.SUPPORTED,
                    PropositionAssessment.INFERRED,
                )
            )
            premises = [
                item for item in supported
                if len(item.arguments) == 1
                and item.arguments[0].role == "SUBJECT"
                and " ".join(item.predicate.casefold().split()) == rule.antecedent.predicate
                and item.polarity is Polarity.POSITIVE
                and item.scope is rule.antecedent.scope
                and item.quantification is rule.antecedent.quantification
                and item.context == rule.antecedent.context
            ]
            for premise in premises:
                subject_id = ConceptId(str(premise.arguments[0].referent))
                existing_outcomes = [
                    item for item in self.core.propositions()
                    if len(item.arguments) == 1
                    and item.arguments[0].role == "SUBJECT"
                    and item.arguments[0].referent == premise.arguments[0].referent
                    and " ".join(item.predicate.casefold().split()) == rule.consequent.predicate
                    and item.scope is rule.consequent.scope
                    and item.quantification is rule.consequent.quantification
                    and item.context == rule.consequent.context
                    and self.core.assessment_for(item.id) in (
                        PropositionAssessment.SUPPORTED,
                        PropositionAssessment.INFERRED,
                        PropositionAssessment.CHALLENGED,
                        PropositionAssessment.CONFLICTING,
                    )
                ]
                if any(
                    item.polarity is not rule.expected_polarity
                    and self.core.assessment_for(item.id) in (
                        PropositionAssessment.SUPPORTED,
                        PropositionAssessment.CONFLICTING,
                    )
                    for item in existing_outcomes
                ):
                    skipped.add(subject_id)
                    continue
                if any(
                    item.polarity is rule.expected_polarity
                    and self.core.assessment_for(item.id) in (
                        PropositionAssessment.CHALLENGED,
                        PropositionAssessment.CONFLICTING,
                    )
                    for item in existing_outcomes
                ):
                    skipped.add(subject_id)
                    continue
                if any(
                    item.polarity is rule.expected_polarity
                    and self.core.assessment_for(item.id) is PropositionAssessment.SUPPORTED
                    for item in existing_outcomes
                ):
                    continue
                conclusion = self.core.create_proposition(
                    rule.consequent.predicate,
                    (Argument("SUBJECT", premise.arguments[0].referent),),
                    polarity=rule.expected_polarity,
                    scope=rule.consequent.scope,
                    quantification=rule.consequent.quantification,
                    context=rule.consequent.context,
                )
                existing_derivation = next(
                    (
                        item for item in self.core.derivations_for(conclusion.id)
                        if item.rule == rule.name and item.premises == (premise.id,)
                    ),
                    None,
                )
                derivation = existing_derivation or self.core.create_derivation(
                    conclusion.id,
                    rule.name,
                    (premise.id,),
                    confidence=None,
                    engine_managed=True,
                    engine_owner_id=owner_id,
                )
                if existing_derivation is None:
                    inferences.append(UnaryPropertyInference(
                        rule.hypothesis_id, subject_id, premise.id,
                        conclusion, str(derivation.id),
                    ))
                    if len(inferences) >= max_inferences:
                        return UnaryPropertyInferenceRun(tuple(inferences), tuple(sorted(skipped, key=str)))
        return UnaryPropertyInferenceRun(tuple(inferences), tuple(sorted(skipped, key=str)))
