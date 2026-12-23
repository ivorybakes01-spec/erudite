"""Direct, explicit CBIT operations over Eru's canonical reasoning workspace."""

from __future__ import annotations

import json
import re
from collections import deque
from dataclasses import dataclass

from eru.contracts.cbit import CBitInput, PropositionRecord
from eru.contracts.cbit_runtime import CBitInspectionView
from eru.knowledge.core.semantic_core import (
    EvidenceStance,
    FrequencyQualifier,
    Polarity,
    PrevalenceQualifier,
    Proposition,
    PropositionAssessment,
    PropositionId,
    ReferentId,
    SemanticCore,
)
from eru.knowledge.core.structured_data import parse_structured_data


_LABEL = re.compile(r"^[A-Z][A-Z0-9_]*$")
_FOURTH = re.compile(r"^FOURTH=(?:([A-Z][A-Z0-9_]*):)?([A-Z][A-Z0-9_]*)$")
_FOURTH_PROPOSITION = re.compile(
    r"^FOURTH=([A-Z][A-Z0-9_]*):(\([A-Z][A-Z0-9_]* [A-Z][A-Z0-9_]* [A-Z][A-Z0-9_]*\))$"
)
_MODIFIER = re.compile(r"^MODIFIER=([A-Z][A-Z0-9_]*)$")
_FREQUENCY = re.compile(r"^FREQUENCY=([A-Z][A-Z0-9_]*)$")
_PREVALENCE = re.compile(r"^PREVALENCE=([A-Z][A-Z0-9_]*)$")
_DATA = re.compile(r"^DATA=([A-Z][A-Z0-9_]*):(.+)$", re.DOTALL)
_RESERVED_ROLES = {
    "SUBJECT",
    "OBJECT",
    "MODIFIER",
    "FREQUENCY",
    "PREVALENCE",
    "PREDICATE",
    "SHARED_PROPOSITION",
}
_CONTEXT_PREFIX = re.compile(
    r'^context=(?:"([^"]+)"|\'([^\']+)\'|([^\s]+))(?:\s+|$)',
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CBitQueryPattern:
    """A CBit triple pattern with one or more slots left open for matching."""

    subject: str | None
    predicate: str | None
    object: str | None
    context: str | None = None


@dataclass(frozen=True)
class CausalPathSearch:
    """Bounded paths of individually supported causal links."""

    paths: tuple[tuple[PropositionRecord, ...], ...]
    explored_states: int
    truncated: bool


@dataclass(frozen=True)
class TemporalCycleSearch:
    """Bounded cycles formed by individually supported strict BEFORE links."""

    cycles: tuple[tuple[PropositionRecord, ...], ...]
    explored_states: int
    truncated: bool


def parse_cbit_tuple(text: str) -> CBitInput:
    """Parse one strict rulebook-style tuple without inferring an act or meaning."""
    context, statement = _parse_context_prefix(text)
    if not statement.startswith("(") or not statement.endswith(")"):
        raise ValueError("enter one parenthesized CBit, for example (ALICE READ BOOK)")

    fields = _split_tuple_fields(statement[1:-1])
    if len(fields) < 3 or len(fields) > 8:
        raise ValueError(
            "a CBit needs three required components, at most four optional slots, "
            "and one optional DATA annotation"
        )
    subject, predicate, obj = fields[:3]
    if not all(_LABEL.fullmatch(item) for item in (subject, predicate, obj)):
        raise ValueError("subject, predicate, and object must be uppercase CBIT_LABELS")

    fourth_role = None
    fourth_value = None
    fourth_proposition = None
    modifier = None
    frequency = None
    prevalence = None
    data = None
    for field in fields[3:]:
        fourth_match = _FOURTH.fullmatch(field)
        proposition_match = _FOURTH_PROPOSITION.fullmatch(field)
        modifier_match = _MODIFIER.fullmatch(field)
        frequency_match = _FREQUENCY.fullmatch(field)
        prevalence_match = _PREVALENCE.fullmatch(field)
        data_match = _DATA.fullmatch(field)
        if data_match is not None and data is None:
            data_kind, data_value = data_match.groups()
            if data_value.startswith('"') and data_value.endswith('"'):
                decoded = json.loads(data_value)
                if not isinstance(decoded, str):
                    raise ValueError("quoted DATA payloads must be strings")
                data_value = decoded
            data = parse_structured_data(data_kind, data_value)
        elif proposition_match is not None and fourth_value is None:
            if fourth_proposition is not None:
                raise ValueError("a CBit can contain only one proposition fourth component")
            fourth_role, nested_text = proposition_match.groups()
            if fourth_role in _RESERVED_ROLES - {"SHARED_PROPOSITION"}:
                raise ValueError("FOURTH role must be non-reserved")
            nested = parse_cbit_tuple(nested_text)
            if (
                nested.extra_value is not None
                or nested.extra_proposition is not None
                or nested.modifier is not None
                or nested.frequency is not None
                or nested.prevalence is not None
                or nested.data is not None
            ):
                raise ValueError("a nested shared proposition must be a simple triple")
            fourth_proposition = (
                nested.subject,
                nested.predicate,
                nested.object,
            )
        elif fourth_match is not None and fourth_value is None:
            fourth_role, fourth_value = fourth_match.groups()
            if fourth_role in _RESERVED_ROLES:
                raise ValueError("FOURTH role must be a non-reserved semantic role")
            fourth_role = fourth_role or "PREDICATE_DEPENDENT"
        elif modifier_match is not None and modifier is None:
            modifier = modifier_match.group(1)
        elif frequency_match is not None and frequency is None:
            try:
                frequency = FrequencyQualifier(frequency_match.group(1))
            except ValueError as error:
                raise ValueError(
                    f"unsupported FREQUENCY qualifier: {frequency_match.group(1)}"
                ) from error
        elif prevalence_match is not None and prevalence is None:
            try:
                prevalence = PrevalenceQualifier(prevalence_match.group(1))
            except ValueError as error:
                raise ValueError(
                    f"unsupported PREVALENCE qualifier: {prevalence_match.group(1)}"
                ) from error
        else:
            raise ValueError(f"invalid or repeated optional component: {field}")
        if fourth_proposition is not None and fourth_value is not None:
            raise ValueError("a CBit cannot contain two fourth components")

    return CBitInput(
        subject,
        predicate,
        obj,
        fourth_role,
        fourth_value,
        modifier,
        context,
        fourth_proposition,
        data,
        frequency,
        prevalence,
    )


def _split_tuple_fields(text: str) -> list[str]:
    """Split CBIT fields while preserving parenthesized proposition arguments."""
    fields: list[str] = []
    current: list[str] = []
    delimiters: list[str] = []
    quote: str | None = None
    escaped = False
    matching = {")": "(", "]": "[", "}": "{"}
    for character in text:
        if quote is not None:
            current.append(character)
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            continue
        if character in {"'", '"'}:
            quote = character
            current.append(character)
            continue
        if character.isspace() and not delimiters:
            if current:
                fields.append("".join(current))
                current.clear()
            continue
        if character in {"(", "[", "{"}:
            delimiters.append(character)
        elif character in matching:
            if not delimiters or delimiters.pop() != matching[character]:
                raise ValueError("unbalanced delimiters in CBit")
        current.append(character)
    if delimiters or quote is not None:
        raise ValueError("unbalanced delimiters or quotes in CBit")
    if current:
        fields.append("".join(current))
    return fields


def parse_cbit_query_pattern(text: str) -> CBitQueryPattern:
    """Parse a three-slot CBit query with one or more open ``?`` slots."""
    context, statement = _parse_context_prefix(text)
    if not statement.startswith("(") or not statement.endswith(")"):
        raise ValueError("enter one parenthesized CBIT question, for example (DOG IS_A ?)")
    fields = statement[1:-1].split()
    if len(fields) != 3:
        raise ValueError("a CBIT question needs exactly three slots")
    if not 1 <= fields.count("?") <= 3:
        raise ValueError("a CBIT question must contain at least one ? slot")
    for field in fields:
        if field != "?" and not _LABEL.fullmatch(field):
            raise ValueError("known query slots must be uppercase CBIT_LABELS")
    return CBitQueryPattern(
        None if fields[0] == "?" else fields[0],
        None if fields[1] == "?" else fields[1],
        None if fields[2] == "?" else fields[2],
        context,
    )


def find_matching_cbit_patterns(
    interface: CBitInspectionView,
    pattern: CBitQueryPattern,
) -> tuple[PropositionRecord, ...]:
    """Return stored CBits matching a query without creating a proposition."""
    core = interface.workspace.reasoner.core
    matches = []
    for cbit in core.cbits():
        proposition = cbit.proposition
        if proposition.context != pattern.context:
            continue
        if (
            pattern.predicate is not None
            and proposition.predicate.casefold() != pattern.predicate.casefold()
        ):
            continue
        arguments = {
            argument.role: argument.referent
            for argument in proposition.arguments
        }
        expected = {
            "SUBJECT": pattern.subject,
            "OBJECT": pattern.object,
        }
        if any(
            label is not None
            and (
                getattr(core.resolve_referent(arguments[role]), "label", None)
                or str(arguments[role])
            ).casefold() != label.casefold()
            for role, label in expected.items()
        ):
            continue
        matches.append(interface.inspect(cbit.id))
    return tuple(matches)


def parse_contextual_label(text: str) -> tuple[str | None, str]:
    """Parse an optional context prefix and one direct-CBIT concept label."""
    context, label = _parse_context_prefix(text)
    if not _LABEL.fullmatch(label):
        raise ValueError("enter one uppercase CBIT_LABEL after the optional context")
    return context, label


def parse_context_prefix(text: str) -> tuple[str | None, str]:
    """Parse an optional context prefix and return the remaining text."""
    return _parse_context_prefix(text)


def _parse_context_prefix(text: str) -> tuple[str | None, str]:
    statement = text.strip()
    context_match = _CONTEXT_PREFIX.match(statement)
    if context_match is None:
        return None, statement
    context = next(value for value in context_match.groups() if value is not None)
    if not context.strip():
        raise ValueError("context must not be empty")
    return context, statement[context_match.end():].strip()


def find_matching_cbits(
    interface: CBitInspectionView,
    value: CBitInput,
) -> tuple[PropositionRecord, ...]:
    """Find stored CBits with the exact tuple shape, without creating concepts."""
    core = interface.workspace.reasoner.core
    expected = {
        "SUBJECT": value.subject,
        "OBJECT": value.object,
    }
    if value.extra_value is not None:
        expected[value.extra_role or "PREDICATE_DEPENDENT"] = value.extra_value
    elif value.extra_proposition is not None:
        expected[value.extra_role or "PREDICATE_DEPENDENT"] = None
    if value.modifier is not None:
        expected["MODIFIER"] = value.modifier
    if value.frequency is not None:
        expected["FREQUENCY"] = value.frequency.value
    if value.prevalence is not None:
        expected["PREVALENCE"] = value.prevalence.value

    matches = []
    for cbit in core.cbits():
        proposition = cbit.proposition
        if proposition.predicate.casefold() != value.predicate.casefold():
            continue
        if proposition.context != value.context:
            continue
        if proposition.data != value.data:
            continue
        arguments = {
            argument.role: argument.referent
            for argument in proposition.arguments
        }
        if arguments.keys() != expected.keys():
            continue
        if any(
            (
                getattr(core.resolve_referent(referent), "label", None)
                or str(referent)
            ).casefold()
            != label.casefold()
            for role, referent in arguments.items()
            if (label := expected.get(role)) is not None
        ):
            continue
        if value.extra_proposition is not None:
            referent = arguments[value.extra_role or "PREDICATE_DEPENDENT"]
            if not _matches_nested_proposition(
                core,
                referent,
                value.extra_proposition,
                value.context,
            ):
                continue
        elif value.extra_value is not None:
            referent = arguments[value.extra_role or "PREDICATE_DEPENDENT"]
            label = getattr(core.resolve_referent(referent), "label", None) or str(referent)
            if label.casefold() != value.extra_value.casefold():
                continue
        elif len(arguments) != len(expected):
            continue
        matches.append(interface.inspect(cbit.id))
    return tuple(matches)


def format_cbit(core: SemanticCore, proposition: Proposition) -> str:
    """Render a stored proposition as a CBIT tuple."""
    cbit = core.get_cbit(proposition.id)
    if cbit is None:
        raise ValueError(f"proposition {proposition.id} is not a representable CBIT")

    def label(referent: ReferentId) -> str:
        resolved = core.resolve_referent(referent)
        nested = core.get_proposition(PropositionId(str(referent)))
        if nested is not None:
            nested_cbit = core.get_cbit(nested.id)
            if nested_cbit is not None:
                nested_fields = [
                    label(nested_cbit.subject),
                    nested_cbit.predicate,
                    label(nested_cbit.object),
                ]
                if nested_cbit.fourth_component is not None:
                    component = nested_cbit.fourth_component
                    nested_fields.append(
                        f"FOURTH={component.role}:{label(component.value)}"
                    )
                if nested_cbit.modifier is not None:
                    nested_fields.append(f"MODIFIER={label(nested_cbit.modifier.value)}")
                if nested_cbit.frequency is not None:
                    nested_fields.append(f"FREQUENCY={label(nested_cbit.frequency.value)}")
                if nested_cbit.prevalence is not None:
                    nested_fields.append(f"PREVALENCE={label(nested_cbit.prevalence.value)}")
                return f"({' '.join(nested_fields)})"
        value = getattr(resolved, "label", None) or str(referent)
        return str(value).strip().replace(" ", "_").upper()

    fields = [label(cbit.subject), cbit.predicate, label(cbit.object)]
    if cbit.fourth_component is not None:
        component = cbit.fourth_component
        fields.append(f"FOURTH={component.role}:{label(component.value)}")
    if cbit.modifier is not None:
        fields.append(f"MODIFIER={label(cbit.modifier.value)}")
    if cbit.frequency is not None:
        fields.append(f"FREQUENCY={label(cbit.frequency.value)}")
    if cbit.prevalence is not None:
        fields.append(f"PREVALENCE={label(cbit.prevalence.value)}")
    if proposition.data is not None:
        fields.append(
            f"DATA={proposition.data.kind}:{json.dumps(proposition.data.value)}"
        )
    statement = f"({' '.join(fields)})"
    if proposition.context is not None:
        return f"context={json.dumps(proposition.context)} {statement}"
    return statement


def _matches_nested_proposition(
    core: SemanticCore,
    referent: object,
    expected: tuple[str, str, str],
    context: str | None,
) -> bool:
    expected_subject, expected_predicate, expected_object = expected
    proposition = core.get_proposition(PropositionId(str(referent)))
    if proposition is None or proposition.predicate.casefold() != expected_predicate.casefold():
        return False
    if proposition.context != context:
        return False
    arguments = {item.role: item.referent for item in proposition.arguments}
    if set(arguments) != {"SUBJECT", "OBJECT"}:
        return False
    for role, label in (
        ("SUBJECT", expected_subject),
        ("OBJECT", expected_object),
    ):
        referent_id = arguments[role]
        resolved = core.resolve_referent(referent_id)
        actual_label = getattr(resolved, "label", None) or str(referent_id)
        if actual_label.casefold() != label.casefold():
            return False
    return True


def find_explicit_causal_links(
    interface: CBitInspectionView,
    concept: str,
    *,
    direction: str,
    context: str | None = None,
) -> tuple[PropositionRecord, ...]:
    """Find directly supported positive CAUSES links without inferring any."""
    if direction not in {"causes", "effects"}:
        raise ValueError("direction must be 'causes' or 'effects'")
    core = interface.workspace.reasoner.core
    matching = []
    for cbit in core.cbits():
        proposition = cbit.proposition
        if proposition.predicate.casefold() != "causes":
            continue
        if proposition.polarity is not Polarity.POSITIVE:
            continue
        if proposition.context != context:
            continue
        referent = proposition.object if direction == "causes" else proposition.subject
        resolved = core.resolve_referent(referent)
        label = getattr(resolved, "label", None) or str(referent)
        if label.casefold() != concept.casefold():
            continue
        record = interface.inspect(cbit.id)
        if any(evidence.stance is EvidenceStance.SUPPORTS for evidence in record.evidence):
            matching.append(record)
    return tuple(matching)


def find_explicit_causal_paths(
    interface: CBitInspectionView,
    start: str,
    target: str,
    *,
    context: str | None = None,
    max_depth: int = 5,
    max_paths: int = 20,
    max_expansions: int = 10_000,
) -> CausalPathSearch:
    """Find bounded paths of direct supported CAUSES links without composing them."""
    if not start.strip() or not target.strip():
        raise ValueError("causal path endpoints must not be empty")
    if max_depth < 1:
        raise ValueError("max_depth must be at least 1")
    if max_paths < 1:
        raise ValueError("max_paths must be at least 1")
    if max_expansions < 1:
        raise ValueError("max_expansions must be at least 1")

    core = interface.workspace.reasoner.core
    outgoing: dict[str, list[tuple[str, PropositionRecord]]] = {}
    for cbit in core.cbits():
        proposition = cbit.proposition
        if (
            proposition.predicate.casefold() != "causes"
            or proposition.polarity is not Polarity.POSITIVE
            or proposition.context != context
        ):
            continue
        record = interface.inspect(cbit.id)
        if record.assessment is not PropositionAssessment.SUPPORTED or not any(
            evidence.stance is EvidenceStance.SUPPORTS for evidence in record.evidence
        ):
            continue
        subject = core.resolve_referent(cbit.subject)
        obj = core.resolve_referent(cbit.object)
        subject_label = getattr(subject, "label", None) or str(cbit.subject)
        object_label = getattr(obj, "label", None) or str(cbit.object)
        outgoing.setdefault(subject_label.casefold(), []).append(
            (object_label, record)
        )

    start_key = start.casefold()
    target_key = target.casefold()
    paths: list[tuple[PropositionRecord, ...]] = []
    pending = deque([(start, (), frozenset({start_key}))])
    explored_states = 0
    truncated = False
    while pending and len(paths) < max_paths:
        if explored_states >= max_expansions:
            truncated = True
            break
        current, path, visited = pending.popleft()
        explored_states += 1
        if len(path) >= max_depth:
            continue
        neighbors = outgoing.get(current.casefold(), ())
        for neighbor_index, (next_label, record) in enumerate(neighbors):
            next_key = next_label.casefold()
            if next_key in visited:
                continue
            extended = (*path, record)
            if next_key == target_key:
                paths.append(extended)
                if len(paths) >= max_paths:
                    truncated = bool(pending) or neighbor_index < len(neighbors) - 1
                    break
                continue
            pending.append((next_label, extended, visited | {next_key}))
    return CausalPathSearch(tuple(paths), explored_states, truncated)


def find_supported_temporal_cycles(
    interface: CBitInspectionView,
    *,
    context: str | None = None,
    all_contexts: bool = False,
    max_depth: int = 20,
    max_cycles: int = 20,
    max_expansions: int = 10_000,
) -> TemporalCycleSearch:
    """Find supported BEFORE cycles, never combining edges across contexts."""
    if max_depth < 1:
        raise ValueError("max_depth must be at least 1")
    if max_cycles < 1:
        raise ValueError("max_cycles must be at least 1")
    if max_expansions < 1:
        raise ValueError("max_expansions must be at least 1")
    if context is not None and all_contexts:
        raise ValueError("context and all_contexts cannot both be selected")

    core = interface.workspace.reasoner.core
    outgoing: dict[
        str | None,
        dict[str, list[tuple[str, PropositionRecord]]],
    ] = {}
    for cbit in core.cbits():
        proposition = cbit.proposition
        if (
            proposition.predicate.casefold() != "before"
            or proposition.polarity is not Polarity.POSITIVE
            or (not all_contexts and proposition.context != context)
        ):
            continue
        record = interface.inspect(cbit.id)
        if record.assessment is not PropositionAssessment.SUPPORTED or not any(
            evidence.stance is EvidenceStance.SUPPORTS for evidence in record.evidence
        ):
            continue
        subject_id = str(cbit.subject)
        object_id = str(cbit.object)
        outgoing.setdefault(proposition.context, {}).setdefault(subject_id, []).append(
            (object_id, record)
        )

    cycles: list[tuple[PropositionRecord, ...]] = []
    seen_cycles: set[tuple[str, ...]] = set()
    explored_states = 0
    truncated = False
    for graph in outgoing.values():
        for start in graph:
            pending = deque([(start, (), frozenset({start}))])
            while pending:
                if explored_states >= max_expansions:
                    truncated = True
                    break
                current, path, visited = pending.popleft()
                explored_states += 1
                if len(path) >= max_depth:
                    if graph.get(current):
                        truncated = True
                        break
                    continue
                for next_id, record in graph.get(current, ()):
                    if next_id == start:
                        cycle = (*path, record)
                        proposition_ids = tuple(
                            str(item.proposition.id) for item in cycle
                        )
                        canonical = min(
                            proposition_ids[index:] + proposition_ids[:index]
                            for index in range(len(proposition_ids))
                        )
                        if canonical not in seen_cycles:
                            seen_cycles.add(canonical)
                            cycles.append(cycle)
                            if len(cycles) >= max_cycles:
                                truncated = True
                                break
                    elif next_id not in visited:
                        pending.append(
                            (next_id, (*path, record), visited | {next_id})
                        )
                if len(cycles) >= max_cycles or truncated:
                    break
            if len(cycles) >= max_cycles or truncated:
                break
        if len(cycles) >= max_cycles or truncated:
            break

    return TemporalCycleSearch(tuple(cycles), explored_states, truncated)
