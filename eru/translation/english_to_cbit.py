#!/usr/bin/env python3
"""Conservative English -> CBit translator for Eru.

Requires Python 3.10+, PyDelphin, ACE, and a compiled DELPH-IN grammar
(e.g. the English Resource Grammar). The default paths match the local
ACE/ERG installation used during development; --grammar and --ace override
them.

This version translates a narrow class of single-event and structurally linked multi-event sentences, including explicit conditional, causal, and temporal links.
Anything outside that supported slice returns NEEDS_REVIEW rather than
silently guessing.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

PAD = "NOTAPPLICABLEPARTCBIT"
DEFAULT_GRAMMAR = Path.home() / "grammars" / "erg-2025-x86-64-0.9.34.dat"
DEFAULT_ACE = Path.home() / ".local" / "opt" / "ace-0.9.34" / "ace"


@dataclass
class CBit:
    subject: str
    predicate: str
    object: str = PAD
    fourth: str = PAD
    modifier: str = PAD
    frequency: str | None = None
    prevalence: str | None = None
    modality: str | None = None

    def validate(self) -> list[str]:
        errors: list[str] = []
        for name in ("subject", "predicate", "object", "fourth", "modifier"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value:
                errors.append(f"{name} must be a non-empty label")
            elif value != PAD and not re.fullmatch(r"[A-Z0-9_?<>:-]+", value):
                errors.append(f"{name} has invalid label spelling: {value!r}")
        if self.subject == PAD or self.predicate == PAD:
            errors.append("subject and predicate cannot be padding")
        if self.frequency is not None and self.prevalence is None:
            errors.append("if frequency is used, prevalence must be present/padded")
        if self.prevalence is not None and self.frequency is None:
            errors.append("if prevalence is used, frequency must be present/padded")
        if self.modality is not None and (not isinstance(self.modality, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]*", self.modality)):
            errors.append("modality must be a non-empty uppercase label")
        return errors

    def render(self) -> str:
        parts = [
            self.subject,
            self.predicate,
            self.object,
            f"FOURTH={self.fourth}",
            f"MODIFIER={self.modifier}",
        ]
        if self.frequency is not None:
            parts.append(f"FREQUENCY={self.frequency}")
        if self.prevalence is not None:
            parts.append(f"PREVALENCE={self.prevalence}")
        if self.modality is not None:
            parts.append(f"MODALITY={self.modality}")
        return "(" + " ".join(parts) + ")"


def unknown_predicate_parts(predicate: str) -> tuple[str, str] | None:
    """Return the surface form and POS tag from an ERG unknown-word predicate."""
    match = re.fullmatch(
        r'"?_?([^/"]+)/((?:NN|VB|JJ|RB)[A-Z]*)_u_unknown"?',
        str(predicate),
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    return match.group(1), match.group(2).upper()


def label_from_predicate(predicate: str) -> str:
    """Convert an ERG predicate to a lexical label without assigning meaning."""
    unknown = unknown_predicate_parts(predicate)
    if unknown:
        surface, _pos = unknown
        return re.sub(r"[^A-Za-z0-9]+", "_", surface).strip("_").upper() or "UNKNOWN"

    p = predicate.strip('"')
    p = re.sub(r"^_+", "", p)
    p = re.sub(r"_rel$", "", p)
    bits = p.split("_")
    # ERG predicates place the part-of-speech marker after the lexical
    # material. Everything after that marker is predicate-specific sense
    # metadata (which may be numeric or textual, e.g. _move_v_cause).
    pos_index = next(
        (index for index, bit in enumerate(bits) if bit in {"n", "v", "a", "r", "p", "x", "q"}),
        None,
    )
    if pos_index is not None and pos_index > 0:
        bits = bits[:pos_index]
    else:
        # Retain the older cleanup for nonstandard predicate spellings.
        if len(bits) >= 2 and bits[-1].isdigit():
            bits = bits[:-1]
        if len(bits) >= 2 and bits[-1] in {"n", "v", "a", "r", "p", "x", "q"}:
            bits = bits[:-1]
    word = "_".join(bits) if bits else p
    return re.sub(r"[^A-Za-z0-9]+", "_", word).strip("_").upper() or "UNKNOWN"


def is_quantifier_or_grammatical(ep: Any) -> bool:
    p = str(ep.predicate).lower()
    return (
        p.endswith("_q")
        or "_q_" in p
        or p in {
            "udef_q", "def_explicit_q", "proper_q", "pronoun_q",
            "generic_q", "which_q", "every_q",
        }
    )


def is_safe_ignored_quantifier(ep: Any, mrs: Any | None = None) -> bool:
    """
    Ignore only binders whose semantic contribution is represented elsewhere.

    Bare plural nouns are represented by NUMBER=PLURAL. Their ERG udef_q
    binder is grammatical and must not be mistaken for an indefinite article.
    Other udef_q uses remain unsupported and force review.
    """
    p = str(ep.predicate).lower()
    if p in {"def_implicit_q", "proper_q", "pronoun_q"}:
        return True
    if p == "udef_q" and mrs is not None:
        variable = ep.args.get("ARG0")
        return str(_variable_properties(mrs, variable).get("NUM", "")).lower() == "pl"
    return False


def _variable_properties(mrs: Any, variable: str | None) -> dict[str, Any]:
    """Return the parser's properties for a variable without guessing defaults."""
    if not variable:
        return {}
    variables = getattr(mrs, "variables", {}) or {}
    properties = variables.get(variable, {})
    return properties if isinstance(properties, dict) else {}


def _deictic_person_label(mrs: Any, variable: str) -> str | None:
    """Resolve first/second person to discourse roles, never real-world identities."""
    person = str(_variable_properties(mrs, variable).get("PERS", "")).strip()
    if person == "1":
        return "SPEAKER"
    if person == "2":
        return "HEARER"
    return None


def resolve_entity(mrs: Any, variable: str | None) -> tuple[str | None, list[str]]:
    """Resolve a variable to a lexical anchor or a first/second-person role."""
    if not variable:
        return None, ["No variable supplied for this argument."]

    matches: list[str] = []
    has_pronoun = False
    for ep in mrs.rels:
        if ep.args.get("ARG0") != variable or is_quantifier_or_grammatical(ep):
            continue
        pred = str(ep.predicate)
        low = pred.lower()
        if "named" in low:
            name = ep.args.get("CARG")
            if name:
                matches.append(str(name).upper().replace(" ", "_"))
            continue
        unknown = unknown_predicate_parts(pred)
        if ((unknown and unknown[1].startswith("NN")) or "_n_" in low
                or re.search(r"(?:^|_)n_\d+(?:_rel)?$", low)):
            matches.append(label_from_predicate(pred))
        elif "pron" in low:
            has_pronoun = True

    unique = list(dict.fromkeys(matches))
    if len(unique) == 1:
        return unique[0], []
    if len(unique) > 1:
        return None, [f"Multiple lexical anchors for {variable}: {', '.join(unique)}"]

    if has_pronoun:
        deictic = _deictic_person_label(mrs, variable)
        if deictic is not None:
            return deictic, []
        person = str(_variable_properties(mrs, variable).get("PERS", "")).strip()
        if person == "3":
            return None, ["Third-person reference requires a discourse antecedent or explicit resolution."]
        return None, ["Pronoun reference is unresolved; no supported discourse anchor is available."]
    deictic = _deictic_person_label(mrs, variable)
    if deictic is not None:
        return deictic, []
    return None, [f"Could not resolve lexical label for variable {variable}."]
def is_likely_event(ep: Any) -> bool:
    p = str(ep.predicate).lower()
    unknown = unknown_predicate_parts(p)
    return (unknown is not None and unknown[1].startswith("VB")) or "_v_" in p or p.endswith("_v_rel")
def is_entity_anchor(ep: Any, variable: str | None) -> bool:
    """Whether an EP is one of the noun/name anchors used by a frame argument."""
    if not variable or ep.args.get("ARG0") != variable:
        return False
    low = str(ep.predicate).lower()
    if "named" in low:
        return bool(ep.args.get("CARG"))
    unknown = unknown_predicate_parts(low)
    return (
        (unknown is not None and unknown[1].startswith("NN"))
        or "_n_" in low
        or bool(re.search(r"(?:^|_)n_\d+(?:_rel)?$", low))
    )

def _qeq_label(mrs: Any, handle: str) -> str | None:
    """Resolve an MRS handle through a qeq constraint to its target label."""
    for constraint in getattr(mrs, "hcons", ()) or ():
        hi = getattr(constraint, "hi", None)
        relation = getattr(constraint, "relation", None)
        lo = getattr(constraint, "lo", None)
        if str(hi) == handle and str(relation).lower() == "qeq" and lo:
            return str(lo)
    return None


def _embedded_event(mrs: Any, value: Any, events: list[Any]) -> Any | None:
    """Resolve an embedded event from a direct event variable or qeq handle."""
    if not isinstance(value, str):
        return None
    direct = [
        ep for ep in events
        if ep.args.get("ARG0") == value
    ]
    if direct:
        return direct[0] if len(direct) == 1 else None
    if not value.startswith("h"):
        return None
    label = _qeq_label(mrs, value)
    if label is None:
        return None
    matches = [ep for ep in events if str(getattr(ep, "label", ep.args.get("LBL", ""))) == label]
    return matches[0] if len(matches) == 1 else None


def _negation_operator(ep: Any) -> bool:
    """Recognize ERG negation EPs without assuming their ARG0 is the negated event."""
    return str(ep.predicate).lower() in {"neg", "neg_rel"}


def _negated_event_variables(mrs: Any, events: list[Any]) -> tuple[set[str], list[str]]:
    """Resolve negation through direct event arguments or qeq-scoped handles."""
    event_by_variable = {
        ep.args.get("ARG0"): ep for ep in events
        if isinstance(ep.args.get("ARG0"), str)
    }
    targets: set[str] = set()
    for negation in (ep for ep in mrs.rels if _negation_operator(ep)):
        resolved: set[str] = set()
        for role, value in negation.args.items():
            if not isinstance(value, str):
                continue
            if role == "ARG0":
                # Some normalized/synthetic MRS inputs encode the target event
                # directly in ARG0. Accept this only when no other argument
                # competes for target interpretation.
                if value in event_by_variable and len(negation.args) == 1:
                    resolved.add(value)
                continue
            if value in event_by_variable:
                resolved.add(value)
            elif value.startswith("h"):
                label = _qeq_label(mrs, value)
                if label is not None:
                    for event in events:
                        event_label = str(getattr(event, "label", event.args.get("LBL", "")))
                        if event_label == label and isinstance(event.args.get("ARG0"), str):
                            resolved.add(event.args["ARG0"])
        if len(resolved) != 1:
            return set(), [
                "Negation is not attached to exactly one event through the available "
                "MRS arguments and handle constraints; review required."
            ]
        target = next(iter(resolved))
        if target in targets:
            return set(), [f"Multiple negation relations target event {target!r}; review required."]
        targets.add(target)
    return targets, []


def event_polarity(mrs: Any, event: Any) -> tuple[str, list[str]]:
    """Transfer explicit negation as proposition metadata."""
    events = [ep for ep in mrs.rels if is_likely_event(ep)]
    targets, warnings = _negated_event_variables(mrs, events)
    if warnings:
        return "UNRESOLVED", warnings
    return ("NEGATIVE" if event.args.get("ARG0") in targets else "POSITIVE"), []


def event_modifier(mrs: Any, event: Any) -> tuple[str, list[str]]:
    """Transfer only modifiers representable by the single current modifier slot."""
    event_var = event.args.get("ARG0")
    properties = _variable_properties(mrs, event_var)
    tense = str(properties.get("TENSE", "")).lower()
    progressive = str(properties.get("PROG", "-")).lower()
    perfect = str(properties.get("PERF", "-")).lower()

    if progressive not in {"-", "+", "", "false", "true"}:
        return PAD, [f"Event progressive feature {progressive!r} is not mapped; review required."]
    if perfect not in {"-", "", "false"}:
        return PAD, ["Perfect aspect is not represented by the current CBit modifier transfer."]
    if progressive in {"+", "true"}:
        if tense in {"past", "fut", "future"}:
            return PAD, [
                "Progressive aspect combined with past/future tense cannot fit the single modifier slot; review required."
            ]
        if tense not in {"pres", "present", "untensed", "tensed", ""}:
            return PAD, [f"Event tense {tense!r} is not mapped; review required."]
        return "PROGRESSIVE", []
    if tense == "past":
        return "PAST", []
    if tense in {"fut", "future"}:
        return "FUTURE", []
    if tense in {"pres", "present", "untensed", "tensed", ""}:
        return PAD, []
    return PAD, [f"Event tense {tense!r} is not mapped; review required."]


# Only predicate/role pairs reviewed against the ERG argument structure belong here.
# Do not infer a role from argument position for predicates absent from this map.
PREDICATE_ARGUMENT_ROLES: dict[str, dict[str, str]] = {
    # Reviewed predicate-specific mappings; ARG3 is not a universal role.
    "GIVE": {"ARG3": "RECIPIENT"},
    "SEND": {"ARG3": "RECIPIENT"},
    "TELL": {"ARG3": "RECIPIENT"},
    "BORROW": {"ARG3": "SOURCE"},
}

def _predicate_argument_roles(event: Any) -> dict[str, str]:
    return PREDICATE_ARGUMENT_ROLES.get(
        label_from_predicate(str(event.predicate)), {}
    )

def _event_cbit(mrs: Any, event: Any) -> tuple[CBit | None, list[str], str | None]:
    """Build one event CBit using only reviewed predicate-specific argument roles."""
    args = event.args
    subject_var = args.get("ARG1")
    object_value = args.get("ARG2")
    subject, warnings = resolve_entity(mrs, subject_var)
    object_var = object_value if isinstance(object_value, str) and object_value.startswith("x") else None
    if object_var:
        obj, object_warnings = resolve_entity(mrs, object_var)
        warnings.extend(object_warnings)
        if obj is None:
            return None, warnings + ["Object variable exists but could not be resolved; abstaining."], object_var
    else:
        obj = None
    if subject is None:
        return None, warnings + ["Subject could not be resolved; abstaining rather than inventing one."], object_var

    fourth = PAD
    for argument_name, role_name in _predicate_argument_roles(event).items():
        value = args.get(argument_name)
        if value is None:
            continue
        if not isinstance(value, str) or not value.startswith("x"):
            return None, warnings + [
                f"Mapped {argument_name} for {label_from_predicate(str(event.predicate))} "
                "is not a resolvable entity variable."
            ], object_var
        participant, participant_warnings = resolve_entity(mrs, value)
        warnings.extend(participant_warnings)
        if participant is None:
            return None, warnings + [
                f"Predicate-specific {role_name} participant could not be resolved; abstaining."
            ], object_var
        if fourth != PAD:
            return None, warnings + [
                "More than one predicate-specific argument is present, but the CBit has only one fourth component."
            ], object_var
        fourth = f"{role_name}:{participant}"

    modifier, modifier_warnings = event_modifier(mrs, event)
    warnings.extend(modifier_warnings)
    if modifier_warnings:
        return None, warnings, object_var
    polarity, polarity_warnings = event_polarity(mrs, event)
    warnings.extend(polarity_warnings)
    if polarity_warnings:
        return None, warnings, object_var
    if polarity == "NEGATIVE":
        if modifier != PAD:
            return None, warnings + [
                "Negation combined with tense/aspect cannot fit the single CBit modifier slot; review required."
            ], object_var
        modifier = "NEGATED"

    cbit = CBit(
        subject=subject,
        predicate=label_from_predicate(str(event.predicate)),
        object=obj or PAD,
        fourth=fourth,
        modifier=modifier,
    )
    errors = cbit.validate()
    if errors:
        return None, warnings + errors, object_var
    return cbit, warnings, object_var


def _coordination_operator(ep: Any) -> bool:
    """Recognize the binary ERG conjunction operator for event coordination."""
    return str(ep.predicate).lower() in {"and", "and_c", "_and_c"}


def _conditional_operator(ep: Any) -> bool:
    """Whether an EP is the ERG conditional operator handled by this transfer."""
    return str(ep.predicate).lower() == "_if_x_then"


def _causal_operator(ep: Any) -> bool:
    """Whether an EP is the ERG because operator handled by this transfer."""
    return str(ep.predicate).lower() == "_because_x"


def _temporal_operator(ep: Any) -> bool:
    """Whether an EP is a supported ERG before/after operator."""
    return str(ep.predicate).lower() in {
        "_before_p_state", "_after_p_state", "_before_p", "_after_p",
        "_before_x_h", "_after_x_h",
    }


def _event_by_label(label: str, events: list[Any]) -> Any | None:
    matches = [
        ep for ep in events
        if str(getattr(ep, "label", ep.args.get("LBL", ""))) == label
    ]
    return matches[0] if len(matches) == 1 else None

def _temporal_endpoint_event(mrs: Any, value: Any, events: list[Any]) -> Any | None:
    """Resolve an event endpoint directly, through qeq, or via nominalization."""
    direct = _embedded_event(mrs, value, events)
    if direct is not None:
        return direct
    if isinstance(value, str) and value.startswith("h"):
        label = _qeq_label(mrs, value)
        return _event_by_label(label, events) if label else None

    if isinstance(value, str) and value.startswith(("x", "i")):
        nominalizations = [
            ep for ep in mrs.rels
            if str(ep.predicate).lower() in {"nominalization", "nominalization_rel"}
            and ep.args.get("ARG0") == value
        ]
        if len(nominalizations) != 1:
            return None
        embedded = nominalizations[0].args.get("ARG1")
        if not isinstance(embedded, str) or not embedded.startswith("h"):
            return None
        label = _qeq_label(mrs, embedded)
        return _event_by_label(label, events) if label else None
    return None

def _time_operator(ep: Any) -> bool:
    """Whether an ERG non-spatial temporal adjunct relation is present."""
    return str(ep.predicate).lower() in {"loc_nonsp", "loc_nonsp_rel"}


def _time_value_for_variable(mrs: Any, variable: str) -> str | None:
    """Resolve only reviewed lexical time values attached to a time variable."""
    supported = {"NOW", "TODAY", "YESTERDAY", "TOMORROW", "SUNRISE"}
    labels = list(dict.fromkeys(
        label_from_predicate(str(ep.predicate))
        for ep in mrs.rels
        if ep.args.get("ARG1") == variable
        and label_from_predicate(str(ep.predicate)) in supported
    ))
    return labels[0] if len(labels) == 1 else None


def _is_supported_deictic_pronoun(ep: Any, mrs: Any, participant_vars: set[str]) -> bool:
    """Whether a first/second-person pronoun is represented by a discourse role."""
    if "pron" not in str(ep.predicate).lower():
        return False
    variable = ep.args.get("ARG0")
    return (
        variable in participant_vars
        and str(_variable_properties(mrs, variable).get("PERS", "")).strip() in {"1", "2"}
    )


def sentence_act(mrs: Any, events: list[Any]) -> tuple[str | None, list[str]]:
    """Map only sentence forces represented by the current ACT vocabulary."""
    variables = getattr(mrs, "variables", {}) or {}
    index = getattr(mrs, "index", None)
    properties = variables.get(index, {}) if isinstance(variables, dict) else {}
    if not properties and events:
        properties = variables.get(events[0].args.get("ARG0"), {}) if isinstance(variables, dict) else {}
    force = str(properties.get("SF", "")).lower() if isinstance(properties, dict) else ""
    if force in {"", "prop", "prop-or-ques"}:
        return "ASSERTION", []
    if force in {"ques", "question"}:
        return "QUESTION", []
    if force in {"comm", "command"}:
        return "UNSUPPORTED_COMMAND", [
            "The ERG parse marks this as a command/imperative, but COMMAND is not "
            "currently in the approved CBit ACT vocabulary; the semantic frames are retained "
            "for review and are not reported as a completed translation."
        ]
    return None, [f"Sentence force {force!r} is not mapped to the current CBit ACT vocabulary."]


ADJECTIVE_PROPERTY_MAP: dict[str, str] = {
    "RED": "COLOR", "BLUE": "COLOR", "GREEN": "COLOR", "YELLOW": "COLOR",
    "BLACK": "COLOR", "WHITE": "COLOR", "ORANGE": "COLOR", "PURPLE": "COLOR",
    "PINK": "COLOR", "BROWN": "COLOR", "GRAY": "COLOR", "GREY": "COLOR",
    "SMALL": "SIZE", "LARGE": "SIZE", "TINY": "SIZE", "BIG": "SIZE",
    "LITTLE": "SIZE", "TALL": "SIZE", "SHORT": "SIZE", "WIDE": "SIZE",
    "NARROW": "SIZE",
    "WOODEN": "MATERIAL", "COPPER": "MATERIAL", "BRASS": "MATERIAL",
    "IRON": "MATERIAL", "STEEL": "MATERIAL", "GLASS": "MATERIAL",
    "WOOL": "MATERIAL", "LEATHER": "MATERIAL", "STONE": "MATERIAL",
    "PLASTIC": "MATERIAL", "PAPER": "MATERIAL",
    "OPEN": "STATE", "CLOSED": "STATE", "FOLDED": "STATE", "BROKEN": "STATE",
    "CLEAN": "STATE", "DIRTY": "STATE", "FULL": "STATE", "EMPTY": "STATE",
    "YOUNG": "AGE", "OLD": "AGE", "NEW": "AGE", "ANCIENT": "AGE", "MODERN": "AGE",
    "WOVEN": "CONSTRUCTION", "CARVED": "CONSTRUCTION",
    "BEAUTIFUL": "QUALITY", "BRIGHT": "BRIGHTNESS", "HEAVY": "WEIGHT",
    "METAL": "MATERIAL", "WET": "STATE", "TIRED": "STATE",
}

DETERMINER_MAP: dict[str, str] = {
    "_the_q": "DEFINITE", "the_q": "DEFINITE", "def_explicit_q": "DEFINITE",
    "_a_q": "INDEFINITE", "_an_q": "INDEFINITE", "a_q": "INDEFINITE",
}


def _determiner_value(ep: Any) -> str | None:
    return DETERMINER_MAP.get(str(ep.predicate).lower())


def _is_adjective_predicate(predicate: str) -> bool:
    """Require ERG adjective POS evidence before treating a lexical form as a property."""
    unknown = unknown_predicate_parts(predicate)
    if unknown is not None:
        return unknown[1].startswith("JJ")
    cleaned = str(predicate).strip('"').removesuffix("_rel")
    return bool(re.search(r"(?:^|_)a_(?:[A-Za-z0-9]+)$", cleaned))


def _adjective_property(ep: Any) -> tuple[str, str] | None:
    predicate = str(ep.predicate)
    if not _is_adjective_predicate(predicate):
        return None
    value = label_from_predicate(predicate)
    property_name = ADJECTIVE_PROPERTY_MAP.get(value)
    return (property_name, value) if property_name else None

def _audit_multi_event_semantics(
    mrs: Any, events: list[Any], participant_vars: set[str],
    relationship_operators: list[Any],
) -> list[str]:
    """Reject semantic relations not represented by a frame or its arguments."""
    unhandled: list[str] = []
    for ep in mrs.rels:
        if ep in events or ep in relationship_operators or is_safe_ignored_quantifier(ep, mrs):
            continue
        if _is_supported_deictic_pronoun(ep, mrs, participant_vars):
            continue
        if str(ep.predicate).lower() in {"time_n", "time_n_rel"}:
            continue
        if any(is_entity_anchor(ep, variable) for variable in participant_vars):
            continue
        unhandled.append(str(ep.predicate))
    if unhandled:
        unique = list(dict.fromkeys(unhandled))
        return [
            "Sentence contains semantic relations not represented by the frame transfer: "
            + ", ".join(unique)
        ]
    for event in events:
        extra = [
            str(role) for role, value in event.args.items()
            if re.fullmatch(r"ARG(\d+)", str(role))
            and int(re.fullmatch(r"ARG(\d+)", str(role)).group(1)) > 2
            and value is not None
        ]
        mapped = set(_predicate_argument_roles(event))
        unmapped = [role for role in extra if role not in mapped]
        if unmapped:
            return ["Event has additional argument role(s) not mapped yet: " + ", ".join(sorted(unmapped))]
    return []

def _predicative_property_draft(
    mrs: Any,
    property_eps: list[Any],
    determiner_eps: list[Any],
) -> tuple[dict[str, Any] | None, list[str]]:
    """Transfer an entity-centred adjective predication without inventing a verb."""
    if not property_eps:
        return None, ["No clear lexical event predicate or supported predicative adjective was found."]

    property_claims: list[tuple[str, str, str]] = []
    participant_vars: set[str] = set()
    property_values: dict[tuple[str, str], str] = {}
    for adjective in property_eps:
        variable = adjective.args.get("ARG1")
        if not isinstance(variable, str):
            return None, ["Predicative adjective has no resolvable entity argument; review required."]
        entity, entity_warnings = resolve_entity(mrs, variable)
        if entity is None:
            return None, entity_warnings + ["Predicative adjective target could not be resolved; review required."]
        property_name, property_value = _adjective_property(adjective) or ("", "")
        if not property_name or not property_value:
            return None, ["Predicative adjective mapping is incomplete; review required."]
        key = (variable, property_name)
        previous = property_values.get(key)
        if previous is not None and previous != property_value:
            return None, [
                f"Conflicting {property_name} values for predicated entity {entity}: "
                f"{previous} and {property_value}; review required."
            ]
        property_values[key] = property_value
        property_claims.append((variable, property_name, property_value))
        participant_vars.add(variable)

    entities = {resolve_entity(mrs, variable)[0] for variable in participant_vars}
    if len(entities) != 1:
        return None, ["Predicative adjective claims do not identify one shared entity; review required."]
    entity = next(iter(entities))
    if entity is None:
        return None, ["Predicative adjective entity is unresolved; review required."]

    # Reject unsupported semantic relations before constructing output.
    unhandled: list[str] = []
    for ep in mrs.rels:
        if ep in property_eps or ep in determiner_eps:
            continue
        if is_safe_ignored_quantifier(ep, mrs):
            continue
        if any(is_entity_anchor(ep, variable) for variable in participant_vars):
            continue
        unhandled.append(str(ep.predicate))
    if unhandled:
        return None, [
            "Predicative adjective sentence contains semantic relations not represented "
            "by the property transfer: " + ", ".join(dict.fromkeys(unhandled))
        ]

    act, act_warnings = sentence_act(mrs, [])
    if act is None or act_warnings:
        return None, act_warnings or ["Sentence force could not be resolved; review required."]
    if act == "UNSUPPORTED_COMMAND":
        return None, act_warnings

    frames: list[dict[str, Any]] = []
    connections: list[dict[str, Any]] = []
    seen_claims: set[tuple[str, str, str]] = set()
    for variable, property_name, property_value in property_claims:
        claim = (variable, property_name, property_value)
        if claim in seen_claims:
            continue
        seen_claims.add(claim)
        frame_id = len(frames) + 1
        property_cbit = CBit(entity, property_name, property_value)
        errors = property_cbit.validate()
        if errors:
            return None, errors
        frames.append({
            "frame": frame_id,
            "cbit": property_cbit,
            "proposition": {"polarity": "POSITIVE"},
        })
        if frame_id > 1:
            connections.append({
                "from": frame_id,
                "role": "PROPERTY_OF",
                "to": 1,
                "to_endpoint": "SUBJECT",
            })

    determiner_values: dict[str, str] = {}
    for determiner in determiner_eps:
        variable = determiner.args.get("ARG0")
        value = _determiner_value(determiner)
        if variable not in participant_vars or value is None:
            return None, ["A determiner cannot be safely attached to the predicated entity; review required."]
        previous = determiner_values.get(variable)
        if previous is not None and previous != value:
            return None, ["Conflicting determiner values for the predicated entity; review required."]
        determiner_values[variable] = value

    # The property frames are entity-centred; determiner/number claims attach
    # to the subject endpoint of the first property frame.
    for variable, value in determiner_values.items():
        frame_id = len(frames) + 1
        frames.append({
            "frame": frame_id,
            "cbit": CBit(entity, "DETERMINER", value),
        })
        connections.append({
            "from": frame_id, "role": "PROPERTY_OF", "to": 1, "to_endpoint": "SUBJECT",
        })

    for variable in participant_vars:
        number = str(_variable_properties(mrs, variable).get("NUM", "")).lower()
        if number == "pl":
            frame_id = len(frames) + 1
            frames.append({
                "frame": frame_id,
                "cbit": CBit(entity, "NUMBER", "PLURAL"),
            })
            connections.append({
                "from": frame_id, "role": "PROPERTY_OF", "to": 1, "to_endpoint": "SUBJECT",
            })

    frame_lines: list[str] = []
    for frame in frames:
        frame_lines.extend([f"FRAME {frame['frame']}", frame["cbit"].render()])
    connection_lines: list[str] = []
    for connection in connections:
        connection_lines.extend([
            f"FROM=FRAME {connection['from']}",
            f"ROLE={connection['role']}",
            f"TO=FRAME {connection['to']}.{connection['to_endpoint']}",
        ])
    rendered = "ACT:\n" + act + "\n\nFRAMES:\n" + "\n".join(frame_lines)
    rendered += "\n\nCONNECTIONS:\n" + "\n".join(connection_lines)
    return {
        "tuple": rendered,
        "act": act,
        "components": {
            "frames": [
                {
                    "frame": frame["frame"],
                    "cbit": asdict(frame["cbit"]),
                    **({"proposition": frame["proposition"]} if "proposition" in frame else {}),
                }
                for frame in frames
            ],
            "connections": connections,
        },
    }, []


def make_draft_cbit(mrs: Any) -> tuple[dict[str, Any] | None, list[str]]:
    """Translate supported event and conditional structures into CBit frames."""
    events = [ep for ep in mrs.rels if is_likely_event(ep)]
    conditional_ops = [ep for ep in mrs.rels if _conditional_operator(ep)]
    coordination_ops = [ep for ep in mrs.rels if _coordination_operator(ep)]
    causal_ops = [ep for ep in mrs.rels if _causal_operator(ep)]
    temporal_ops = [ep for ep in mrs.rels if _temporal_operator(ep)]
    time_ops = [ep for ep in mrs.rels if _time_operator(ep)]
    property_eps = [ep for ep in mrs.rels if _adjective_property(ep) is not None]
    determiner_eps = [ep for ep in mrs.rels if _determiner_value(ep) is not None]
    nominalization_eps = [
        ep for ep in mrs.rels
        if str(ep.predicate).lower() in {"nominalization", "nominalization_rel"}
    ]
    negation_eps = [ep for ep in mrs.rels if _negation_operator(ep)]
    relationship_ops = conditional_ops + coordination_ops + causal_ops + temporal_ops + time_ops + property_eps + determiner_eps + nominalization_eps + negation_eps
    if not events:
        return _predicative_property_draft(mrs, property_eps, determiner_eps)
    act, act_warnings = sentence_act(mrs, events)
    if len(events) > 4:
        return None, [f"Found {len(events)} event predicates; the current frame limit is four."]
    if len(conditional_ops) > 1:
        return None, ["Multiple conditional operators were found; nested/compound conditionals need review."]
    if len(coordination_ops) > 1:
        return None, ["Multiple coordination operators were found; nested/compound coordination needs review."]
    if len(causal_ops) > 1:
        return None, ["Multiple causal operators were found; nested/compound causal structures need review."]
    if len(temporal_ops) > 1:
        return None, ["Multiple temporal operators were found; compound temporal structures need review."]

    event_frames: list[dict[str, Any]] = []
    event_ids = {id(ep): index + 1 for index, ep in enumerate(events)}
    participant_vars: set[str] = set()
    warnings: list[str] = list(act_warnings)
    _negated_variables, negation_warnings = _negated_event_variables(mrs, events)
    if negation_warnings:
        return None, warnings + negation_warnings
    for event in events:
        object_value = event.args.get("ARG2")
        if isinstance(object_value, str) and object_value.startswith("h"):
            if _embedded_event(mrs, object_value, events) is None:
                return None, warnings + [
                    "An event-valued ARG2 could not be resolved to an embedded event; content would otherwise be lost."
                ]
        participant_roles = ("ARG1", "ARG2", *_predicate_argument_roles(event).keys())
        for role in participant_roles:
            value = event.args.get(role)
            if isinstance(value, str) and value.startswith("x"):
                participant_vars.add(value)
        cbit, frame_warnings, _object_var = _event_cbit(mrs, event)
        warnings.extend(frame_warnings)
        if cbit is None:
            return None, warnings
        polarity, polarity_warnings = event_polarity(mrs, event)
        warnings.extend(polarity_warnings)
        if polarity_warnings:
            return None, warnings
        event_frames.append({
            "frame": event_ids[id(event)],
            "cbit": cbit,
            "proposition": {"polarity": polarity},
        })

    connections: list[dict[str, Any]] = []
    for parent in events:
        child = _embedded_event(mrs, parent.args.get("ARG2"), events)
        if child is not None:
            connections.append({
                "from": event_ids[id(parent)],
                "role": "CONTENT",
                "to": event_ids[id(child)],
            })
    if coordination_ops:
        operator = coordination_ops[0]
        left_event = _embedded_event(mrs, operator.args.get("ARG1"), events)
        right_event = _embedded_event(mrs, operator.args.get("ARG2"), events)
        if left_event is None or right_event is None or left_event is right_event:
            return None, warnings + [
                "Conjunction arguments could not be resolved to two distinct event frames."
            ]
        connections.append({
            "from": event_ids[id(left_event)],
            "role": "COORDINATION",
            "to": event_ids[id(right_event)],
        })

    relationship_frames: list[dict[str, Any]] = []
    if conditional_ops:
        operator = conditional_ops[0]
        # ERG _if_x_then orders its arguments as RESULT first, CONDITION second.
        result_event = _embedded_event(mrs, operator.args.get("ARG1"), events)
        condition_event = _embedded_event(mrs, operator.args.get("ARG2"), events)
        if result_event is None or condition_event is None or result_event is condition_event:
            return None, warnings + [
                "Conditional operator arguments could not be resolved to two distinct event frames."
            ]
        conditional_id = len(events) + 1
        conditional_cbit = CBit("IF", "CONDITIONAL")
        relationship_frames.append({"frame": conditional_id, "cbit": conditional_cbit})
        connections.extend([
            {"from": conditional_id, "role": "CONDITION", "to": event_ids[id(condition_event)]},
            {"from": conditional_id, "role": "RESULT", "to": event_ids[id(result_event)]},
        ])

    if causal_ops:
        operator = causal_ops[0]
        # ERG _because_x orders its arguments as EFFECT first, CAUSE second.
        effect_event = _embedded_event(mrs, operator.args.get("ARG1"), events)
        cause_event = _embedded_event(mrs, operator.args.get("ARG2"), events)
        if effect_event is None or cause_event is None or effect_event is cause_event:
            return None, warnings + [
                "Causal operator arguments could not be resolved to two distinct event frames."
            ]
        connections.append({
            "from": event_ids[id(cause_event)],
            "role": "CAUSE",
            "to": event_ids[id(effect_event)],
        })

    if temporal_ops:
        operator = temporal_ops[0]
        # ERG temporal adjuncts use ARG1 for the matrix event and ARG2
        # for the event in the adjunct. Both "A before B" and "A after B"
        # place the adjunct event before/after the matrix event respectively:
        # for BEFORE, B precedes A; for AFTER, A follows B, so B also precedes A.
        matrix_event = _temporal_endpoint_event(mrs, operator.args.get("ARG1"), events)
        adjunct_event = _temporal_endpoint_event(mrs, operator.args.get("ARG2"), events)
        if matrix_event is None or adjunct_event is None or matrix_event is adjunct_event:
            return None, warnings + [
                "Temporal operator arguments could not be resolved to two distinct event frames."
            ]
        earlier_event, later_event = adjunct_event, matrix_event
        connections.append({
            "from": event_ids[id(earlier_event)],
            "role": "BEFORE",
            "to": event_ids[id(later_event)],
        })

    if time_ops:
        event_frame_by_variable = {
            event.args.get("ARG0"): event_ids[id(event)] for event in events
        }
        event_subject_by_variable = {
            event.args.get("ARG0"): frame["cbit"].subject
            for event in events
            for frame in event_frames
            if frame["frame"] == event_ids[id(event)]
        }
        for operator in time_ops:
            event_variable = operator.args.get("ARG1")
            time_variable = operator.args.get("ARG2")
            if event_variable not in event_frame_by_variable or not isinstance(time_variable, str):
                return None, warnings + [
                    "Temporal adjunct does not identify one supported event and time variable."
                ]
            time_label = _time_value_for_variable(mrs, time_variable)
            if time_label is None:
                return None, warnings + [
                    "Temporal adjunct value is missing, ambiguous, or outside the reviewed time vocabulary."
                ]
            frame_id = len(events) + len(relationship_frames) + 1
            time_cbit = CBit(event_subject_by_variable[event_variable], "TIME", time_label)
            relationship_frames.append({"frame": frame_id, "cbit": time_cbit})
            relationship_ops.extend(
                ep for ep in mrs.rels
                if ep.args.get("ARG1") == time_variable
                and label_from_predicate(str(ep.predicate)) == time_label
            )
            connections.append({
                "from": frame_id,
                "role": "TIME",
                "to": event_frame_by_variable[event_variable],
            })

    if property_eps or events:
        participant_locations: dict[str, list[tuple[int, str]]] = {}
        for event in events:
            frame_id = event_ids[id(event)]
            for argument_name, endpoint in (("ARG1", "SUBJECT"), ("ARG2", "OBJECT")):
                variable = event.args.get(argument_name)
                if isinstance(variable, str) and variable.startswith("x"):
                    participant_locations.setdefault(variable, []).append((frame_id, endpoint))
            for argument_name in _predicate_argument_roles(event):
                variable = event.args.get(argument_name)
                if isinstance(variable, str) and variable.startswith("x"):
                    participant_locations.setdefault(variable, []).append((frame_id, "FOURTH"))

        seen_property_claims: set[tuple[str, str, str]] = set()
        property_values: dict[tuple[str, str], str] = {}
        for adjective in property_eps:
            variable = adjective.args.get("ARG1")
            locations = list(dict.fromkeys(participant_locations.get(variable, [])))
            if not locations:
                return None, warnings + [
                    "A supported adjective does not attach to an event participant; review required."
                ]
            entity, entity_warnings = resolve_entity(mrs, variable)
            warnings.extend(entity_warnings)
            if entity is None:
                return None, warnings + [
                    "The participant of a property adjective could not be resolved; review required."
                ]
            property_name, property_value = _adjective_property(adjective) or ("", "")
            if not property_name or not property_value:
                return None, warnings + ["Property adjective mapping is incomplete; review required."]
            claim = (variable, property_name, property_value)
            property_key = (variable, property_name)
            previous_value = property_values.get(property_key)
            if previous_value is not None and previous_value != property_value:
                return None, warnings + [
                    f"Conflicting {property_name} values for entity {entity}: "
                    f"{previous_value} and {property_value}; review required."
                ]
            property_values[property_key] = property_value
            if claim in seen_property_claims:
                continue
            seen_property_claims.add(claim)
            frame_id = len(events) + len(relationship_frames) + 1
            property_cbit = CBit(entity, property_name, property_value)
            relationship_frames.append({"frame": frame_id, "cbit": property_cbit})
            for target_frame, target_endpoint in locations:
                connections.append({
                    "from": frame_id,
                    "role": "PROPERTY_OF",
                    "to": target_frame,
                    "to_endpoint": target_endpoint,
                })

        # Preserve one determiner claim per entity variable. ERG may emit
        # duplicate determiner EPs when a participant is shared across events.
        determiner_values: dict[str, str] = {}
        for determiner in determiner_eps:
            variable = determiner.args.get("ARG0")
            value = _determiner_value(determiner)
            if not isinstance(variable, str) or value is None:
                return None, warnings + ["Determiner mapping or entity variable is incomplete; review required."]
            previous = determiner_values.get(variable)
            if previous is not None and previous != value:
                return None, warnings + [
                    f"Conflicting determiner values for entity variable {variable}: "
                    f"{previous} and {value}; review required."
                ]
            determiner_values[variable] = value

        for variable, value in determiner_values.items():
            locations = list(dict.fromkeys(participant_locations.get(variable, [])))
            if not locations:
                return None, warnings + [
                    "A determiner does not attach to an event participant; review required."
                ]
            entity, entity_warnings = resolve_entity(mrs, variable)
            warnings.extend(entity_warnings)
            if entity is None:
                return None, warnings + [
                    "The entity modified by a determiner could not be resolved; review required."
                ]
            frame_id = len(events) + len(relationship_frames) + 1
            relationship_frames.append({
                "frame": frame_id,
                "cbit": CBit(entity, "DETERMINER", value),
            })
            for target_frame, target_endpoint in locations:
                connections.append({
                    "from": frame_id,
                    "role": "PROPERTY_OF",
                    "to": target_frame,
                    "to_endpoint": target_endpoint,
                })

        # Preserve overt plural marking on lexical nouns. Pronouns and names
        # are excluded because their grammatical number is not a noun-property claim.
        for variable, locations in participant_locations.items():
            number = str(_variable_properties(mrs, variable).get("NUM", "")).lower()
            if number != "pl":
                continue
            has_noun_anchor = any(
                ep.args.get("ARG0") == variable
                and "named" not in str(ep.predicate).lower()
                and is_entity_anchor(ep, variable)
                for ep in mrs.rels
            )
            if not has_noun_anchor:
                continue
            entity, entity_warnings = resolve_entity(mrs, variable)
            warnings.extend(entity_warnings)
            if entity is None:
                return None, warnings + [
                    "A plural noun participant could not be resolved; review required."
                ]
            frame_id = len(events) + len(relationship_frames) + 1
            relationship_frames.append({
                "frame": frame_id,
                "cbit": CBit(entity, "NUMBER", "PLURAL"),
            })
            for target_frame, target_endpoint in list(dict.fromkeys(locations)):
                connections.append({
                    "from": frame_id,
                    "role": "PROPERTY_OF",
                    "to": target_frame,
                    "to_endpoint": target_endpoint,
                })
    all_frames = event_frames + relationship_frames
    # Frames must form one connected acyclic graph. Multiple property frames
    # may independently point to the same event participant endpoint.
    if len(all_frames) > 1:
        frame_ids = {frame["frame"] for frame in all_frames}
        adjacency: dict[int, set[int]] = {frame_id: set() for frame_id in frame_ids}
        indegree: dict[int, int] = {frame_id: 0 for frame_id in frame_ids}
        for connection in connections:
            source_id = connection["from"]
            target_id = connection["to"]
            if source_id not in frame_ids or target_id not in frame_ids:
                return None, warnings + ["A frame connection references an unknown frame."]
            # Multiple endpoint links can connect the same pair of frames.
            # The graph edge is unique even when its endpoint metadata differs.
            if target_id not in adjacency[source_id]:
                adjacency[source_id].add(target_id)
                indegree[target_id] += 1

        if not connections:
            return None, warnings + [
                "Multiple frames were found without an explicit semantic connection."
            ]

        # Require one weakly connected graph, but allow multiple property frames
        # to point to the same participant and event frame.
        undirected: dict[int, set[int]] = {frame_id: set() for frame_id in frame_ids}
        for source_id, targets in adjacency.items():
            for target_id in targets:
                undirected[source_id].add(target_id)
                undirected[target_id].add(source_id)
        connected: set[int] = set()
        pending = [next(iter(frame_ids))]
        while pending:
            current_id = pending.pop()
            if current_id in connected:
                continue
            connected.add(current_id)
            pending.extend(undirected[current_id] - connected)

        # Kahn's algorithm rejects cycles without banning multiple incoming links.
        remaining_indegree = dict(indegree)
        roots = [frame_id for frame_id, count in remaining_indegree.items() if count == 0]
        ready = list(roots)
        visited_count = 0
        while ready:
            current_id = ready.pop()
            visited_count += 1
            for target_id in adjacency[current_id]:
                remaining_indegree[target_id] -= 1
                if remaining_indegree[target_id] == 0:
                    ready.append(target_id)

        if len(connected) != len(all_frames) or visited_count != len(all_frames):
            return None, warnings + [
                "Multiple frames do not form one connected, acyclic semantic structure."
            ]

    completeness_warnings = _audit_multi_event_semantics(
        mrs, events, participant_vars, relationship_ops
    )
    if completeness_warnings:
        return None, warnings + completeness_warnings
    frame_lines = []
    for frame in all_frames:
        frame_lines.extend([f"FRAME {frame['frame']}", frame["cbit"].render()])
    connection_lines = []
    for connection in connections:
        target_endpoint = connection.get("to_endpoint")
        target = f"FRAME {connection['to']}" + (f".{target_endpoint}" if target_endpoint else "")
        connection_lines.extend([
            f"FROM=FRAME {connection['from']}",
            f"ROLE={connection['role']}",
            f"TO={target}",
        ])
    output = "ACT:\n" + act + "\n\nFRAMES:\n" + "\n".join(frame_lines)
    output += "\n\nCONNECTIONS:\n" + "\n".join(connection_lines)

    if len(all_frames) == 1:
        cbit = all_frames[0]["cbit"]
        warnings.append(
            "LIMITED TRANSFER: one event and its resolved noun/name arguments only; "
            "quantifier scope is not represented yet."
        )
        return {
            "tuple": cbit.render(),
            "act": act,
            "components": asdict(cbit),
            "proposition": all_frames[0].get("proposition", {"polarity": "POSITIVE"}),
        }, warnings

    return {
        "tuple": output,
        "act": act,
        "components": {
            "frames": [
                {
                    "frame": frame["frame"],
                    "cbit": asdict(frame["cbit"]),
                    **({"proposition": frame["proposition"]} if "proposition" in frame else {}),
                }
                for frame in all_frames
            ],
            "connections": connections,
        },
    }, warnings

def select_parse_candidate(results: list[Any]) -> tuple[dict[str, Any] | None, list[str], int | None]:
    """Reject conflicting successful parses instead of silently choosing one."""
    if not results:
        return None, ["ACE/ERG returned no parse for this sentence."], None
    evaluated: list[tuple[int, dict[str, Any] | None, list[str]]] = []
    for rank, result in enumerate(results, start=1):
        draft, warnings = make_draft_cbit(result.mrs())
        evaluated.append((rank, draft, warnings))
    best_rank, best_draft, best_warnings = evaluated[0]
    if best_draft is None or best_draft.get("act") == "UNSUPPORTED_COMMAND":
        return None, best_warnings, None
    signature = json.dumps(best_draft, sort_keys=True, ensure_ascii=False, default=str)
    conflicting = [
        rank for rank, draft, _warnings in evaluated[1:]
        if draft is not None
        and json.dumps(draft, sort_keys=True, ensure_ascii=False, default=str) != signature
    ]
    if conflicting:
        return None, [
            "Multiple successful ERG parses produce different CBit meanings "
            f"(preferred parse {best_rank}; conflicting parse(s) {', '.join(map(str, conflicting))}). "
            "Translation requires review."
        ], None
    return best_draft, best_warnings, best_rank


def dmrs_summary(mrs: Any) -> dict[str, Any] | None:
    try:
        from delphin import dmrs
        graph = dmrs.from_mrs(mrs)
        return {
            "top": getattr(graph, "top", None),
            "index": getattr(graph, "index", None),
            "nodes": [
                {
                    "id": n.id,
                    "predicate": str(n.predicate),
                    "type": getattr(n, "type", None),
                    "sortinfo": getattr(n, "sortinfo", None),
                }
                for n in graph.nodes
            ],
            "links": [
                {
                    "from": link.start,
                    "to": link.end,
                    "role": link.role,
                    "post": link.post,
                }
                for link in graph.links
            ],
        }
    except Exception as exc:
        return {"error": f"DMRS conversion unavailable: {exc}"}


def candidate_debug_record(result: Any, rank: int, include_dmrs: bool) -> dict[str, Any]:
    mrs = result.mrs()
    draft, warnings = make_draft_cbit(mrs)
    candidate: dict[str, Any] = {
        "parse_rank": rank,
        "mrs": result["mrs"],
        "mrs_predicates": [str(ep.predicate) for ep in mrs.rels],
        "cbit": draft,
        "warnings": warnings,
    }
    if include_dmrs:
        candidate["dmrs"] = dmrs_summary(mrs)
    return candidate



def translate_sentence(
    sentence: str,
    *,
    grammar: str | Path = DEFAULT_GRAMMAR,
    ace_executable: str | Path = DEFAULT_ACE,
    include_debug: bool = False,
    top: int = 5,
) -> dict[str, Any]:
    """Translate one sentence through ACE/ERG without invoking the CLI."""
    if not isinstance(sentence, str) or not sentence.strip():
        raise ValueError("enter an English sentence")
    if top < 1:
        raise ValueError("top must be at least 1")
    grammar_path = Path(grammar).expanduser()
    ace_path = Path(ace_executable).expanduser()
    if not grammar_path.is_file():
        raise FileNotFoundError(f"ERG grammar file not found: {grammar_path}")
    if not ace_path.is_file():
        raise FileNotFoundError(f"ACE executable not found: {ace_path}")
    try:
        from delphin import ace
    except ImportError as error:
        raise RuntimeError("PyDelphin is missing; install pydelphin in this environment") from error
    response = ace.parse(str(grammar_path), sentence, executable=str(ace_path))
    results = response.results()
    draft, warnings, selected_rank = select_parse_candidate(results)
    if not include_debug:
        return {
            "input": sentence,
            "translation_status": "TRANSLATED" if draft else "NEEDS_REVIEW",
            "cbit": draft,
            "warnings": warnings if draft is None else [],
        }
    return {
        "input": sentence,
        "parser": "ACE + ERG via PyDelphin",
        "selected_parse_rank": selected_rank,
        "parse_count": len(results),
        "translation_status": "TRANSLATED" if draft else "NEEDS_REVIEW",
        "cbit": draft,
        "candidates": [
            candidate_debug_record(result, rank, True)
            for rank, result in enumerate(results[:top], start=1)
        ],
        "warnings": warnings,
        "limitations": [
            "First- and second-person pronouns map to SPEAKER and HEARER; third-person references require context.",
            "Conflicting successful ERG parses cause NEEDS_REVIEW.",
            "Explicit supported time adjuncts are represented as linked TIME frames.",
            "Reviewed adjectives, definite/indefinite determiners, and overt plural noun number are represented as linked property frames; unsupported quantifiers cause NEEDS_REVIEW.",
            "Binary event conjunction is represented with a COORDINATION link.",
            "Sentence force is read from MRS; unsupported commands cause NEEDS_REVIEW rather than being labelled assertions.",
            "The translator supports one event or a structurally linked set of up to four events.",
            "Past/future tense and standalone progressive aspect are transferred; perfect and incompatible tense/aspect combinations cause NEEDS_REVIEW.",
            "Negation is encoded as MODIFIER=NEGATED when no other modifier is required; quantifier scope and perfect aspect remain unsupported.",
            "Predicate-specific fourth-role transfer is limited to reviewed mappings (GIVE/SEND/TELL recipients and BORROW source).",
            "Only supported adjunct and relationship operators are transferred; unhandled semantic relations cause NEEDS_REVIEW.",
            "A NEEDS_REVIEW result is an intentional abstention, not a claim that the sentence is invalid.",
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Translate a supported English sentence into a conservative CBit draft."
    )
    ap.add_argument("sentence", nargs="?", help="English sentence to translate")
    ap.add_argument(
        "--grammar",
        default=str(DEFAULT_GRAMMAR),
        help=f"Compiled ERG grammar (.dat); default: {DEFAULT_GRAMMAR}",
    )
    ap.add_argument(
        "--ace",
        default=str(DEFAULT_ACE),
        help=f"ACE executable; default: {DEFAULT_ACE}",
    )
    ap.add_argument(
        "--top", type=int, default=5,
        help="Number of parse candidates to include in debug output (default: 5)",
    )
    ap.add_argument(
        "--debug", action="store_true",
        help="Show MRS, DMRS, candidate parses, and transfer warnings",
    )
    ap.add_argument(
        "--json", dest="json_path",
        help="Write complete debug information to this JSON file",
    )
    ap.add_argument(
        "--no-dmrs", action="store_true",
        help="Skip DMRS conversion in debug mode",
    )
    args = ap.parse_args()

    if not args.sentence:
        ap.error("provide an English sentence")
    if args.top < 1:
        ap.error("--top must be at least 1")

    grammar_path = Path(args.grammar).expanduser()
    ace_path = Path(args.ace).expanduser()
    if not grammar_path.is_file():
        print(f"NEEDS_REVIEW: ERG grammar file not found: {grammar_path}", file=sys.stderr)
        return 2
    if not ace_path.is_file():
        print(f"NEEDS_REVIEW: ACE executable not found: {ace_path}", file=sys.stderr)
        return 2

    try:
        from delphin import ace
    except ImportError:
        print(
            "NEEDS_REVIEW: PyDelphin is missing. Install it with: "
            "python3 -m pip install pydelphin",
            file=sys.stderr,
        )
        return 2

    try:
        response = ace.parse(
            str(grammar_path),
            args.sentence,
            executable=str(ace_path),
        )
        results = response.results()
    except Exception as exc:
        if args.debug:
            print(f"ACE/ERG parse failed: {exc}", file=sys.stderr)
        print("NEEDS_REVIEW: the parser could not process this sentence.")
        return 3

    if not results:
        print("NEEDS_REVIEW: ACE/ERG returned no parse for this sentence.")
        return 1

    draft, warnings, selected_rank = select_parse_candidate(results)

    if not args.debug:
        if draft is None:
            reason = warnings[0] if warnings else "The sentence is outside the supported transfer rules."
            print(f"NEEDS_REVIEW: {reason}")
            return 1
        print(draft["tuple"])
        return 0

    candidates = [
        candidate_debug_record(result, rank, not args.no_dmrs)
        for rank, result in enumerate(results[:args.top], start=1)
    ]
    output: dict[str, Any] = {
        "input": args.sentence,
        "parser": "ACE + ERG via PyDelphin",
        "selected_parse_rank": selected_rank,
        "parse_count": len(results),
        "translation_status": "TRANSLATED" if draft else "NEEDS_REVIEW",
        "cbit": draft,
        "candidates": candidates,
        "limitations": [
            "First- and second-person pronouns map to SPEAKER and HEARER; third-person references require context.",
            "Conflicting successful ERG parses cause NEEDS_REVIEW.",
            "Explicit supported time adjuncts are represented as linked TIME frames.",
            "Reviewed adjectives are represented as linked property frames; unmapped adjectives cause NEEDS_REVIEW.",
            "Binary event conjunction is represented with a COORDINATION link.",
            "Unsupported sentence forces cause NEEDS_REVIEW rather than being mislabelled.",
            "The translator supports one event or a structurally linked set of up to four events, with resolvable noun/name arguments.",
            "Past/future tense and standalone progressive aspect are transferred; perfect and incompatible tense/aspect combinations cause NEEDS_REVIEW.",
            "Negation is encoded as MODIFIER=NEGATED when no other modifier is required; quantifier scope and perfect aspect remain unsupported.",
            "Predicate-specific fourth-role transfer is limited to reviewed mappings (GIVE/SEND/TELL recipients and BORROW source).",
            "Only supported adjunct and relationship operators are transferred; unhandled semantic relations cause NEEDS_REVIEW.",
            "A NEEDS_REVIEW result is an intentional abstention, not a claim that the sentence is invalid.",
            "Hold-out dataset rows must not be used to create or tune transfer rules.",
        ],
    }
    rendered = json.dumps(output, indent=2, ensure_ascii=False, default=str)
    if args.json_path:
        Path(args.json_path).expanduser().write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if draft else 1


if __name__ == "__main__":
    raise SystemExit(main())

