"""Reusable, conservative rule builders for canonical semantic propositions."""

from __future__ import annotations

from eru.knowledge.core.semantic_core import (
    Polarity,
    Quantification,
    Scope,
)
from eru.knowledge.core.triple_rules import (
    RuleSafety,
    TriplePattern,
    TripleRule,
    Variable,
)


def category_transitivity_rule(
    *,
    predicate: str = "BE",
    name: str = "universal category transitivity",
) -> TripleRule:
    """Build the general rule ``X BE Y; Y BE Z => X BE Z``.

    This rule uses the project's approved category reading: EVERY over KIND
    scope means every member of the subject category is a member of the object
    category. It deliberately does not treat individual, generic, unresolved,
    negative, or differently scoped propositions as category premises.
    """
    return transitivity_rule(
        predicate=predicate,
        name=name,
        scope=Scope.KIND,
        quantification=Quantification.EVERY,
        polarity=Polarity.POSITIVE,
    )


def transitivity_rule(
    *,
    predicate: str,
    name: str,
    scope: Scope | None = None,
    quantification: Quantification | None = None,
    polarity: Polarity | None = None,
) -> TripleRule:
    """Build a transitivity rule for a relation explicitly declared transitive.

    Calling this builder is the declaration. It is never enabled for all
    predicates automatically.
    """
    if not predicate.strip() or not name.strip():
        raise ValueError("predicate and rule name must not be empty")
    member, intermediate, category = Variable("member"), Variable("intermediate"), Variable("category")
    qualifier = {"scope": scope, "quantification": quantification, "polarity": polarity}
    return TripleRule(
        name,
        (
            TriplePattern(member, predicate, intermediate, **qualifier),
            TriplePattern(intermediate, predicate, category, **qualifier),
        ),
        TriplePattern(member, predicate, category, **qualifier),
    )


def temporal_before_transitivity_rule() -> TripleRule:
    """Build the explicit strict-precedence rule A BEFORE B; B BEFORE C => A BEFORE C.

    The rule applies only to positive individual event-order propositions.
    The rule engine also requires all premises to share the same context.
    """
    first, middle, last = Variable("first"), Variable("middle"), Variable("last")
    qualifiers = {
        "scope": Scope.INDIVIDUAL,
        "quantification": Quantification.NONE,
        "polarity": Polarity.POSITIVE,
    }
    return TripleRule(
        "temporal precedence transitivity",
        (
            TriplePattern(first, "BEFORE", middle, **qualifiers),
            TriplePattern(middle, "BEFORE", last, **qualifiers),
        ),
        TriplePattern(first, "BEFORE", last, **qualifiers),
        safety=RuleSafety.DEDUCTIVE,
    )


def property_inheritance_rule(
    *,
    classification_predicate: str,
    property_predicate: str,
    name: str,
    classification_scope: Scope | None = None,
    classification_quantification: Quantification | None = None,
    property_scope: Scope | None = None,
    property_quantification: Quantification | None = None,
) -> TripleRule:
    """Build one explicitly authorized inheritance rule.

    No property predicate is treated as inheritable unless the caller installs
    a rule returned by this builder. Qualification constraints can narrow both
    premises to the intended logical reading.
    """
    if not classification_predicate.strip() or not property_predicate.strip() or not name.strip():
        raise ValueError("predicates and rule name must not be empty")
    instance, kind, value = Variable("instance"), Variable("kind"), Variable("value")
    return TripleRule(
        name,
        (
            TriplePattern(
                instance, classification_predicate, kind,
                scope=classification_scope,
                quantification=classification_quantification,
            ),
            TriplePattern(
                kind, property_predicate, value,
                scope=property_scope,
                quantification=property_quantification,
            ),
        ),
        TriplePattern(
            instance, property_predicate, value,
            scope=property_scope,
            quantification=property_quantification,
        ),
    )
