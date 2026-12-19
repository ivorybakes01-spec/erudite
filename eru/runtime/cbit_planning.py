"""Strict command parsing for declarative CBIT action schemas and goals."""

from __future__ import annotations

import re

from eru.knowledge.core.planning import ActionSchema, PlanningPattern
from eru.knowledge.core.semantic_core import FrequencyQualifier, PrevalenceQualifier
from eru.runtime.cbit_conversation import parse_cbit_tuple


_LABEL = re.compile(r"^[A-Z][A-Z0-9_]*$")
_VARIABLE = re.compile(r"^\?[A-Z][A-Z0-9_]*$")
_FOURTH = re.compile(
    r"^FOURTH=(?:([A-Z][A-Z0-9_]*):)?(\?[A-Z][A-Z0-9_]*|[A-Z][A-Z0-9_]*)$"
)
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


def parse_action_schema(text: str) -> ActionSchema:
    """Parse an action schema with optional ``COST=n`` and ``DELETE`` clauses."""
    parts = text.strip().split(maxsplit=2)
    if len(parts) < 2:
        raise ValueError(
            "usage: action <name> (<precondition>) => (<effect>) "
            "[COST=<number>] [DELETE (<fact-to-remove>)]"
        )
    name = parts[0]
    cost = 1.0
    if parts[1].upper().startswith("COST="):
        try:
            cost = float(parts[1][5:])
        except ValueError as error:
            raise ValueError("action cost must be a finite non-negative number") from error
        if len(parts) < 3:
            raise ValueError("action cost must be followed by preconditions and effects")
        body = parts[2]
    else:
        body = text.strip().partition(" ")[2]
    sections = body.split("=>")
    if len(sections) != 2:
        raise ValueError("action needs exactly one `=>` between preconditions and effects")
    outcome_parts = re.split(
        r"\s+DELETE\s+", sections[1].strip(), maxsplit=1, flags=re.IGNORECASE
    )
    if len(outcome_parts) == 1:
        add_text, delete_text = outcome_parts[0], ""
    else:
        add_text, delete_text = outcome_parts
        if not delete_text.strip():
            raise ValueError("DELETE must be followed by at least one fact pattern")
    preconditions = _parse_pattern_list(
        sections[0], "preconditions"
    )
    effects = _parse_pattern_list(add_text, "effects")
    delete_effects = (
        _parse_pattern_list(delete_text, "delete effects")
        if delete_text
        else ()
    )
    return ActionSchema(name, preconditions, effects, delete_effects, cost)


def _parse_pattern_list(text: str, label: str) -> tuple[PlanningPattern, ...]:
    items = re.split(r"\s+AND\s+", text.strip(), flags=re.IGNORECASE)
    if not items or any(not item.strip() for item in items):
        raise ValueError(f"action {label} must not contain empty patterns")
    return tuple(_parse_pattern(item) for item in items)


def parse_goal(text: str) -> tuple[PlanningPattern, str | None]:
    """Parse a fully grounded CBIT goal and its optional context."""
    value = parse_cbit_tuple(text)
    if value.extra_value is None:
        arguments = (
            ("SUBJECT", value.subject),
            ("OBJECT", value.object),
        )
    else:
        arguments = (
            ("SUBJECT", value.subject),
            ("OBJECT", value.object),
            (value.extra_role or "PREDICATE_DEPENDENT", value.extra_value),
        )
    if value.modifier is not None:
        arguments = (*arguments, ("MODIFIER", value.modifier))
    if value.frequency is not None:
        arguments = (*arguments, ("FREQUENCY", value.frequency.value))
    if value.prevalence is not None:
        arguments = (*arguments, ("PREVALENCE", value.prevalence.value))
    return PlanningPattern(value.predicate, tuple(sorted(arguments))), value.context


def parse_goals(text: str) -> tuple[tuple[PlanningPattern, ...], str | None]:
    """Parse one or more grounded goals joined by ``AND`` in one context."""
    goal_texts = re.split(r"\s+AND\s+", text.strip(), flags=re.IGNORECASE)
    if not goal_texts or any(not item.strip() for item in goal_texts):
        raise ValueError("planning goals joined by AND must not be empty")
    parsed = tuple(parse_goal(item) for item in goal_texts)
    contexts = {context for _, context in parsed if context is not None}
    if len(contexts) > 1:
        raise ValueError("all planning goals must use the same context")
    context = next(iter(contexts), None)
    return tuple(goal for goal, _ in parsed), context


def _parse_pattern(text: str) -> PlanningPattern:
    statement = text.strip()
    if not statement.startswith("(") or not statement.endswith(")"):
        raise ValueError("action patterns must be parenthesized CBit tuples")
    fields = statement[1:-1].split()
    if len(fields) < 3 or len(fields) > 7:
        raise ValueError("action patterns need three core fields and at most four optional fields")
    subject, predicate, obj = fields[:3]
    if not _is_term(subject) or not _is_term(obj):
        raise ValueError("action subject/object must be uppercase labels or ?VARIABLES")
    if not _LABEL.fullmatch(predicate):
        raise ValueError("action predicates must be uppercase CBIT_LABELS")

    arguments: list[tuple[str, str]] = [
        ("SUBJECT", subject),
        ("OBJECT", obj),
    ]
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
            role, value = fourth_match.groups()
            role = role or "PREDICATE_DEPENDENT"
            if role in _RESERVED_ROLES:
                raise ValueError("FOURTH role must be non-reserved")
            arguments.append((role, value))
            fourth_seen = True
        elif modifier_match is not None and not modifier_seen:
            arguments.append(("MODIFIER", modifier_match.group(1)))
            modifier_seen = True
        elif frequency_match is not None and not frequency_seen:
            value = frequency_match.group(1)
            if not _VARIABLE.fullmatch(value):
                try:
                    FrequencyQualifier(value)
                except ValueError as error:
                    raise ValueError(f"unsupported FREQUENCY qualifier: {value}") from error
            arguments.append(("FREQUENCY", value))
            frequency_seen = True
        elif prevalence_match is not None and not prevalence_seen:
            value = prevalence_match.group(1)
            if not _VARIABLE.fullmatch(value):
                try:
                    PrevalenceQualifier(value)
                except ValueError as error:
                    raise ValueError(f"unsupported PREVALENCE qualifier: {value}") from error
            arguments.append(("PREVALENCE", value))
            prevalence_seen = True
        else:
            raise ValueError(f"invalid or repeated action component: {field}")
    return PlanningPattern(predicate, tuple(sorted(arguments)))


def _is_term(value: str) -> bool:
    return bool(_LABEL.fullmatch(value) or _VARIABLE.fullmatch(value))
