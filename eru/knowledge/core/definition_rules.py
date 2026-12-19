"""Compile explicit conjunctive concept definitions into inspectable rules."""

from __future__ import annotations

from dataclasses import dataclass

from eru.knowledge.core.semantic_core import EvidenceStance
from eru.knowledge.core.triple_reasoner import TripleReasoner
from eru.knowledge.core.triple_rules import RuleSafety, TriplePattern, TripleRule, Variable


@dataclass(frozen=True)
class DefinitionCondition:
    """One necessary condition represented as a relation and a target concept."""

    relation: str
    value: str

    def __post_init__(self) -> None:
        if not self.relation.strip() or not self.value.strip():
            raise ValueError("definition condition relation and value must not be empty")


@dataclass(frozen=True)
class ConceptDefinition:
    """A necessary-and-sufficient conjunctive definition.

    Every listed condition must hold of an individual for the conclusion
    ``individual IS_A concept`` to be derived. This intentionally models a
    narrow, inspectable definition form rather than natural-language glosses.
    """

    concept: str
    conditions: tuple[DefinitionCondition, ...]
    membership_predicate: str = "IS_A"

    def __post_init__(self) -> None:
        if not self.concept.strip() or not self.membership_predicate.strip():
            raise ValueError("definition concept and membership predicate must not be empty")
        if not self.conditions:
            raise ValueError("a concept definition needs at least one condition")


@dataclass(frozen=True)
class CompiledConceptDefinition:
    definition: ConceptDefinition
    definition_cbites: tuple[object, ...]
    rule: TripleRule


def compile_concept_definition(
    reasoner: TripleReasoner,
    definition: ConceptDefinition,
    *,
    source: str,
) -> CompiledConceptDefinition:
    """Store definition conditions as QUAD CBits and compile their rule.

    The rule is safe only under the caller's declaration that the conditions
    are jointly sufficient. Each stored definition CBit receives direct source
    evidence; compilation itself does not assert the definition's truth.
    """
    if not source.strip():
        raise ValueError("definition source must not be empty")
    concept = reasoner.entity(definition.concept)
    cbits = []
    premises = []
    individual = Variable("individual")
    for index, condition in enumerate(definition.conditions, start=1):
        relation_concept = reasoner.entity(condition.relation)
        value_concept = reasoner.entity(condition.value)
        cbit = reasoner.create_cbit(
            concept,
            "DEFINITION_REQUIRES",
            value_concept,
            fourth_component=relation_concept,
            fourth_role="REQUIREMENT_RELATION",
        )
        reasoner.add_evidence(
            cbit.id,
            EvidenceStance.SUPPORTS,
            source,
            1.0,
            content=(
                f"Definition condition {index}: {definition.concept} "
                f"requires {condition.relation} {condition.value}."
            ),
        )
        cbits.append(cbit)
        premises.append(TriplePattern(individual, condition.relation, value_concept.id))

    rule = TripleRule(
        name=f"definition application: {definition.concept}",
        premises=tuple(premises),
        conclusion=TriplePattern(individual, definition.membership_predicate, concept.id),
        safety=RuleSafety.DEDUCTIVE,
    )
    return CompiledConceptDefinition(definition, tuple(cbits), rule)
