"""Bounded abductive candidate generation from explicitly registered rules."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from eru.knowledge.core.hypotheses import HypothesisRegistry, SemanticHypothesis
from eru.knowledge.core.semantic_core import (
    PropositionAssessment,
    PropositionId,
    ReferentId,
    SemanticCore,
)
from eru.knowledge.core.triple_reasoner import TripleReasoner
from eru.knowledge.core.triple_rules import (
    Bindings,
    PatternTerm,
    TriplePattern,
    TripleRule,
    TripleRuleEngine,
    Variable,
)


@dataclass(frozen=True)
class AbductiveCandidate:
    """A rule-backed explanation candidate kept separate from proposition truth."""

    hypothesis: SemanticHypothesis
    rule_name: str
    conditions: tuple[str, ...]
    missing_conditions: tuple[str, ...]


def abduce_supported_proposition(
    reasoner: TripleReasoner,
    hypotheses: HypothesisRegistry,
    proposition_id: PropositionId,
    rules: tuple[TripleRule, ...],
) -> tuple[AbductiveCandidate, ...]:
    """Propose missing antecedent conditions for a directly supported outcome.

    Every candidate is grounded by matching the rule conclusion to the exact
    target proposition. Candidate generation is read-only with respect to the
    SemanticCore and never inserts candidate conditions as facts.
    """
    core = reasoner.core
    target = core.get_proposition(proposition_id)
    if target is None:
        raise KeyError(f"unknown proposition ID: {proposition_id}")
    if core.assessment_for(proposition_id) is not PropositionAssessment.SUPPORTED:
        raise ValueError("abduction requires a directly supported target proposition")

    engine = TripleRuleEngine(reasoner)
    candidates: list[AbductiveCandidate] = []
    for rule in rules:
        conclusion_matches = (
            match
            for match in engine.match(rule.conclusion, supported_only=True)
            if match.triple_id == proposition_id
        )
        for conclusion_match in conclusion_matches:
            bindings: Bindings = dict(conclusion_match.bindings)
            premise_variable_sets = [
                TripleRule._variables(premise) for premise in rule.premises
            ]
            if any(not names.issubset(bindings) for names in premise_variable_sets):
                continue

            rendered = tuple(
                _render_pattern(reasoner, premise, bindings)
                for premise in rule.premises
            )
            supported_conditions = tuple(
                _render_pattern(reasoner, premise, bindings)
                for premise, variables in zip(
                    rule.premises, premise_variable_sets, strict=True
                )
                if _premise_is_supported(
                    engine, core, premise, variables, bindings, target.context
                )
            )
            missing = tuple(
                text for text in rendered if text not in supported_conditions
            )
            if not missing:
                continue

            body = " AND ".join(rendered)
            interpretation = (
                f"Candidate explanation under rule {rule.name!r}: {body}"
            )
            existing = next(
                (
                    item
                    for item in hypotheses.all()
                    if item.target_kind == "PROPOSITION"
                    and item.target_id == str(proposition_id)
                    and item.context == target.context
                    and item.interpretation == interpretation
                    and item.status.value not in {"REJECTED", "SUPERSEDED"}
                ),
                None,
            )
            hypothesis = existing or hypotheses.propose(
                "PROPOSITION",
                str(proposition_id),
                interpretation,
                context=target.context,
            )
            candidates.append(
                AbductiveCandidate(hypothesis, rule.name, rendered, missing)
            )
    return tuple(candidates)


def _premise_is_supported(
    engine: TripleRuleEngine,
    core: SemanticCore,
    premise: TriplePattern,
    variables: set[str],
    bindings: Mapping[str, ReferentId],
    context: str | None,
) -> bool:
    expected = {name: bindings[name] for name in variables}
    for match in engine.match(premise, supported_only=True):
        proposition = core.get_proposition(match.triple_id)
        if proposition is None or proposition.context != context:
            continue
        if dict(match.bindings) == expected:
            return True
    return False


def _render_pattern(
    reasoner: TripleReasoner,
    pattern: TriplePattern,
    bindings: Mapping[str, ReferentId],
) -> str:
    def render_term(term: PatternTerm) -> str:
        if isinstance(term, TriplePattern):
            return _render_pattern(reasoner, term, bindings)
        referent_id = bindings[term.name] if isinstance(term, Variable) else term
        referent = reasoner.core.resolve_referent(referent_id)
        return getattr(referent, "label", None) or str(referent_id)

    arguments = [
        ("SUBJECT", render_term(pattern.subject)),
        ("OBJECT", render_term(pattern.object)),
        *((role, render_term(term)) for role, term in pattern.roles),
    ]
    values = {role: value for role, value in arguments}
    rendered = f"({values['SUBJECT']} {pattern.predicate} {values['OBJECT']}"
    for role, value in arguments[2:]:
        if role == "MODIFIER":
            rendered += f" MODIFIER={value}"
        else:
            rendered += f" FOURTH={role}:{value}"
    return rendered + ")"
