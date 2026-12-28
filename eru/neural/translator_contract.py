"""Typed validation boundary for neural English-to-Eru translations."""

from __future__ import annotations

from dataclasses import dataclass
import re

from eru.neural.representation import EruRepresentation


_EDGE = re.compile(r"^\(([^()\n]+)\)-\[:([^\]\n]+)\]->\(([^()\n]+)\)$")
_FOURTH_ROLE = re.compile(r"^FOURTH=([A-Z][A-Z0-9_]*):([A-Z][A-Z0-9_]*)$")
_FOURTH_UNKNOWN = re.compile(r"^FOURTH=([A-Z][A-Z0-9_]*)$")
_MODIFIER = re.compile(r"^MODIFIER=([A-Z][A-Z0-9_]*)$")
_MODALITY = re.compile(r"^MODALITY=([A-Z][A-Z0-9_]*)$")
_LABEL = re.compile(r"^[A-Z][A-Z0-9_]*$")
_ACTS = {"ASSERTION", "QUESTION", "CORRECTION", "EXPLANATION"}
_NOT_APPLICABLE = "NOTAPPLICABLEPARTCBIT"


@dataclass(frozen=True)
class TranslatorEdge:
    subject: str
    predicate: str
    object: str


@dataclass(frozen=True)
class TranslatorCBit:
    subject: str
    predicate: str
    object: str
    fourth_component: str | None = None
    fourth_role: str | None = None
    modifier: str | None = None
    modality: str | None = None

    @property
    def fourth_role_ambiguous(self) -> bool:
        return (
            self.fourth_component is not None
            and self.fourth_role == "PREDICATE_DEPENDENT"
        )

    def to_representation(self) -> EruRepresentation:
        return EruRepresentation.from_cbit_components(
            self.subject,
            self.predicate,
            self.object,
            fourth_component=self.fourth_component,
            fourth_role=self.fourth_role,
            modifier=self.modifier,
            modality=self.modality,
        )


@dataclass(frozen=True)
class TranslatorOutput:
    source: str
    act: str
    edges: tuple[TranslatorEdge, ...]
    raw: str
    cbits: tuple[TranslatorCBit, ...] = ()


@dataclass(frozen=True)
class TranslatorValidation:
    output: TranslatorOutput | None
    issues: tuple[str, ...]

    @property
    def accepted(self) -> bool:
        return self.output is not None


def parse_translator_output(source: str, raw: str) -> TranslatorValidation:
    """Parse model output without guessing around malformed symbolic structure."""
    issues: list[str] = []
    if not source.strip():
        issues.append("source must be non-empty")
    if not raw.strip():
        return TranslatorValidation(None, tuple(issues + ["translation must be non-empty"]))

    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in raw.strip().splitlines():
        stripped = line.strip()
        if stripped in {"ACT:", "GRAPH:", "CBITS:", "REIFIED:"}:
            current = stripped[:-1]
            sections.setdefault(current, [])
            continue
        if stripped:
            if current is None:
                issues.append("content appears before a declared section")
            else:
                sections[current].append(stripped)

    act_lines = sections.get("ACT", [])
    if len(act_lines) != 1:
        issues.append("ACT must contain exactly one act")
    act = act_lines[0].strip().upper() if len(act_lines) == 1 else ""
    if act and act not in _ACTS:
        issues.append(f"unsupported act: {act}")

    edges: list[TranslatorEdge] = []
    graph_lines = sections.get("GRAPH", [])
    for line in graph_lines:
        match = _EDGE.fullmatch(line)
        if match is None:
            issues.append(f"malformed graph edge: {line}")
            continue
        subject, predicate, obj = match.groups()
        if not subject.strip() or not predicate.strip() or not obj.strip():
            issues.append(f"graph edge contains an empty label: {line}")
            continue
        edges.append(TranslatorEdge(subject.strip(), predicate.strip(), obj.strip()))

    cbits: list[TranslatorCBit] = []
    cbit_lines = sections.get("CBITS", [])
    # Neural targets use five independent, named slots for each CBit. Accept
    # the original compact notation too so existing reviewed datasets remain
    # loadable during migration.
    if cbit_lines and cbit_lines[0].startswith("SUBJECT="):
        cbit = _parse_five_slot_cbit(cbit_lines)
        if cbit is None:
            issues.append("malformed five-slot CBit")
        else:
            cbits.append(cbit)
    else:
        for line in cbit_lines:
            cbit = _parse_cbit(line)
            if cbit is None:
                issues.append(f"malformed CBit: {line}")
            else:
                cbits.append(cbit)

    if not edges and not cbits:
        issues.append("GRAPH or CBITS must contain at least one statement")
    if "ACT" not in sections:
        issues.append("missing ACT section")
    if "GRAPH" not in sections and "CBITS" not in sections:
        issues.append("missing GRAPH or CBITS section")

    if issues:
        return TranslatorValidation(None, tuple(dict.fromkeys(issues)))
    return TranslatorValidation(
        TranslatorOutput(source.strip(), act, tuple(edges), raw.strip(), tuple(cbits)),
        (),
    )


def _parse_cbit(line: str) -> TranslatorCBit | None:
    if not line.startswith("(") or not line.endswith(")"):
        return None
    fields = line[1:-1].split()
    if len(fields) < 3 or len(fields) > 6:
        return None
    subject, predicate, obj = fields[:3]
    if not all(_LABEL.fullmatch(item) for item in (subject, predicate, obj)):
        return None

    fourth_component: str | None = None
    fourth_role: str | None = None
    modifier: str | None = None
    modality: str | None = None
    last_optional_order = -1
    for field in fields[3:]:
        # CBit components have a canonical order: predicate-dependent
        # component, then modifier, then modality. Reject reordered fields
        # instead of accepting multiple wire encodings for the same shape.
        if _FOURTH_ROLE.fullmatch(field) or _FOURTH_UNKNOWN.fullmatch(field):
            optional_order = 0
        elif _MODIFIER.fullmatch(field):
            optional_order = 1
        elif _MODALITY.fullmatch(field):
            optional_order = 2
        else:
            return None
        if optional_order <= last_optional_order:
            return None
        last_optional_order = optional_order

        fourth_match = _FOURTH_ROLE.fullmatch(field)
        unknown_match = _FOURTH_UNKNOWN.fullmatch(field)
        modifier_match = _MODIFIER.fullmatch(field)
        modality_match = _MODALITY.fullmatch(field)
        if fourth_match is not None and fourth_component is None:
            fourth_role, fourth_component = fourth_match.groups()
            if fourth_role in {"SUBJECT", "OBJECT", "MODIFIER", "PREDICATE"}:
                return None
        elif unknown_match is not None and fourth_component is None:
            fourth_role = "PREDICATE_DEPENDENT"
            fourth_component = unknown_match.group(1)
        elif modifier_match is not None and modifier is None:
            modifier = modifier_match.group(1)
        elif modality_match is not None and modality is None:
            modality = modality_match.group(1)
        else:
            return None

    return TranslatorCBit(
        subject,
        predicate,
        obj,
        fourth_component,
        fourth_role,
        modifier,
        modality,
    )


def _parse_five_slot_cbit(lines: list[str]) -> TranslatorCBit | None:
    base_slots = ("SUBJECT", "PREDICATE", "OBJECT", "FOURTH", "MODIFIER")
    expected = base_slots + (("MODALITY",) if len(lines) == 6 else ())
    if len(lines) != len(expected):
        return None
    slots: dict[str, str] = {}
    for line, name in zip(lines, expected):
        key, sep, value = line.partition("=")
        if not sep or key != name or not value or name in slots:
            return None
        slots[name] = value
    subject, predicate, obj = slots["SUBJECT"], slots["PREDICATE"], slots["OBJECT"]
    if not all(_LABEL.fullmatch(value) for value in (subject, predicate, obj)):
        return None
    fourth = slots["FOURTH"]
    role = None
    component = None
    if fourth != _NOT_APPLICABLE:
        match = _FOURTH_ROLE.fullmatch("FOURTH=" + fourth)
        unknown = _FOURTH_UNKNOWN.fullmatch("FOURTH=" + fourth)
        if match:
            role, component = match.groups()
            if role in {"SUBJECT", "OBJECT", "MODIFIER", "PREDICATE"}:
                return None
        elif unknown:
            role, component = "PREDICATE_DEPENDENT", unknown.group(1)
        else:
            return None
    modifier = slots["MODIFIER"]
    if modifier == _NOT_APPLICABLE:
        modifier = None
    elif not _MODIFIER.fullmatch("MODIFIER=" + modifier):
        return None
    modality = slots.get("MODALITY")
    if modality is not None and not _MODALITY.fullmatch("MODALITY=" + modality):
        return None
    return TranslatorCBit(subject, predicate, obj, component, role, modifier, modality)


def serialize_five_slot_cbit(cbit: TranslatorCBit) -> str:
    """Serialize a typed CBit as five legacy slots plus optional MODALITY."""
    fourth = _NOT_APPLICABLE
    if cbit.fourth_component is not None:
        if cbit.fourth_role == "PREDICATE_DEPENDENT":
            fourth = cbit.fourth_component
        else:
            fourth = f"{cbit.fourth_role}:{cbit.fourth_component}"
    slots = [
        f"SUBJECT={cbit.subject}",
        f"PREDICATE={cbit.predicate}",
        f"OBJECT={cbit.object}",
        f"FOURTH={fourth}",
        f"MODIFIER={cbit.modifier or _NOT_APPLICABLE}",
    ]
    if cbit.modality is not None:
        slots.append(f"MODALITY={cbit.modality}")
    return "\n".join(slots)
