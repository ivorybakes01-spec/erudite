"""Terminal helpers for declaring and running rule-backed CBIT abduction."""

from __future__ import annotations

import re

from eru.contracts.cbit_runtime import CBitAbductionView
from eru.knowledge.core.abduction import AbductiveCandidate
from eru.knowledge.core.semantic_core import (
    FrequencyQualifier,
    PrevalenceQualifier,
    PropositionAssessment,
    PropositionId,
)
from eru.knowledge.core.triple_rules import (
    RuleSafety,
    TriplePattern,
    TripleRule,
    Variable,
)
from eru.runtime.cbit_conversation import find_matching_cbits, parse_cbit_tuple


_LABEL = re.compile(r"^[A-Z][A-Z0-9_]*$")
_VARIABLE = re.compile(r"^\?([A-Z][A-Z0-9_]*)$")
_FOURTH = re.compile(r"^FOURTH=(?:([A-Z][A-Z0-9_]*):)?(\?[A-Z][A-Z0-9_]*|[A-Z][A-Z0-9_]*)$")
_MODIFIER = re.compile(r"^MODIFIER=(\?[A-Z][A-Z0-9_]*|[A-Z][A-Z0-9_]*)$")
_FREQUENCY = re.compile(r"^FREQUENCY=(\?[A-Z][A-Z0-9_]*|[A-Z][A-Z0-9_]*)$")
_PREVALENCE = re.compile(r"^PREVALENCE=(\?[A-Z][A-Z0-9_]*|[A-Z][A-Z0-9_]*)$")
_RESERVED_ROLES = {
    "SUBJECT",
    "OBJECT",
    "MODIFIER",
    "FREQUENCY",
    "PREVALENCE",
    "PREDICATE",
}


def parse_abduction_rule(interface: CBitAbductionView, text: str) -> TripleRule:
    """Parse one explicitly declared single-premise explanation schema.

    Example: ``rain-flood (?RAIN HAS_PROPERTY HEAVY) => (?RAIN CAUSES FLOOD)``.
    """
    name, separator, body = text.strip().partition(" ")
    if not separator or not name:
        raise ValueError(
            "usage: causalrule <name> (<condition tuple>) => (<effect tuple>)"
        )
    pieces = body.split("=>")
    if len(pieces) != 2:
        raise ValueError("causalrule needs exactly one `=>` between two tuples")
    premise = _parse_pattern(interface, pieces[0].strip())
    conclusion = _parse_pattern(interface, pieces[1].strip())
    return TripleRule(
        name,
        (premise,),
        conclusion,
        safety=RuleSafety.DEFEASIBLE,
    )


def abduce_for_cbit(
    interface: CBitAbductionView,
    text: str,
) -> tuple[tuple[PropositionId, AbductiveCandidate], ...]:
    """Create explanation hypotheses only for directly supported exact outcomes."""
    value = parse_cbit_tuple(text)
    target_records = tuple(
        record
        for record in find_matching_cbits(interface, value)
        if record.assessment is PropositionAssessment.SUPPORTED
    )
    if not target_records:
        raise ValueError(
            "abduction needs an exact, directly supported CBIT; observe-only, "
            "inferred, challenged, and unknown propositions are not targets"
        )
    results: list[tuple[PropositionId, AbductiveCandidate]] = []
    for record in target_records:
        results.extend(
            (record.proposition.id, candidate)
            for candidate in interface.abduce(record.proposition.id)
        )
    return tuple(results)


def _parse_pattern(interface: CBitAbductionView, text: str) -> TriplePattern:
    statement = text.strip()
    if not statement.startswith("(") or not statement.endswith(")"):
        raise ValueError("rule patterns must be parenthesized CBit tuples")
    fields = statement[1:-1].split()
    if len(fields) < 3 or len(fields) > 7:
        raise ValueError("rule patterns need three core fields and at most four optional fields")
    subject, predicate, obj = fields[:3]
    if not _LABEL.fullmatch(predicate):
        raise ValueError("rule predicates must be uppercase CBIT labels, not variables")

    roles: list[tuple[str, Variable | str]] = []
    fourth_seen = False
    modifier_seen = False
    frequency_seen = False
    prevalence_seen = False
    for field in fields[3:]:
        fourth_match = _FOURTH.fullmatch(field)
        modifier_match = _MODIFIER.fullmatch(field)
        frequency_match = _FREQUENCY.fullmatch(field)
        prevalence_match = _PREVALENCE.fullmatch(field)
        if fourth_match is not None and not fourth_seen:
            role, raw_value = fourth_match.groups()
            role = role or "PREDICATE_DEPENDENT"
            if role in _RESERVED_ROLES:
                raise ValueError("FOURTH role must be non-reserved")
            roles.append((role, _pattern_term(interface, raw_value)))
            fourth_seen = True
        elif modifier_match is not None and not modifier_seen:
            roles.append(("MODIFIER", _pattern_term(interface, modifier_match.group(1))))
            modifier_seen = True
        elif frequency_match is not None and not frequency_seen:
            value = frequency_match.group(1)
            if not _VARIABLE.fullmatch(value):
                try:
                    FrequencyQualifier(value)
                except ValueError as error:
                    raise ValueError(f"unsupported FREQUENCY qualifier: {value}") from error
            roles.append(("FREQUENCY", _pattern_term(interface, value)))
            frequency_seen = True
        elif prevalence_match is not None and not prevalence_seen:
            value = prevalence_match.group(1)
            if not _VARIABLE.fullmatch(value):
                try:
                    PrevalenceQualifier(value)
                except ValueError as error:
                    raise ValueError(f"unsupported PREVALENCE qualifier: {value}") from error
            roles.append(("PREVALENCE", _pattern_term(interface, value)))
            prevalence_seen = True
        else:
            raise ValueError(f"invalid or repeated rule component: {field}")

    return TriplePattern(
        _pattern_term(interface, subject),
        predicate,
        _pattern_term(interface, obj),
        tuple(roles),
    )


def _pattern_term(interface: CBitAbductionView, value: str) -> Variable | str:
    variable = _VARIABLE.fullmatch(value)
    if variable is not None:
        return Variable(variable.group(1))
    if not _LABEL.fullmatch(value):
        raise ValueError(f"invalid rule term: {value}")
    return str(interface.workspace.reasoner.entity(value).id)
