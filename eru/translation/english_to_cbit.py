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


def is_safe_ignored_quantifier(ep: Any) -> bool:
    """
    Determiners tolerated by this narrow transfer slice.

    Quantifiers with scope/quantity meaning (e.g. every_q) are not ignored:
    they must be represented by CBit before a translation can be called complete.
    """
    p = str(ep.predicate).lower()
    # ERG versions may lexicalize ordinary articles as _the_q / _a_q
    # rather than the generic quantifier names.
    return p in {
        "udef_q", "def_explicit_q", "proper_q", "pronoun_q",
        "_the_q", "_a_q", "the_q", "a_q",
    }


def _variable_properties(mrs: Any, variable: str | None) -> dict[str, Any]:
    """Return the parser's properties for a variable without guessing defaults."""
    if not variable:
        return {}
    variables = getattr(mrs, "variables", {}) or {}
    properties = variables.get(variable, {})
    return properties if isinstance(properties, dict) else {}


def _deictic_person_label(mrs: Any, variable: str) -> str | None:
    """Resolve grammatical first/second person to discourse roles, not identities.

    SPEAKER and HEARER are local discourse roles. They must never be treated as
    real-world identities or as third-person coreference candidates.
    """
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

        if low.startswith("named") or "named" in low:
            name = ep.args.get("CARG")
            if name:
                matches.append(str(name).upper().replace(" ", "_"))
            continue

        unknown = unknown_predicate_parts(pred)
        if (unknown and unknown[1].startswith("NN")) or "_n_" in low or re.search(r"(?:^|_)n_\\d+(?:_rel)?$", low):
            matches.append(label_from_predicate(pred))
        elif "pron" in low:
            has_pronoun = True

    unique = list(dict.fromkeys(matches))
    if len(unique) == 1:
        return unique[0], []
    if len(unique) > 1:
        return None, [f"Multiple lexical anchors for {variable}: {', '.join(unique)}"]

    if has_pronoun:
        deictic = _deictic_person_label(mrs, variable)        if deictic is not None:
            return deictic, []
        person = str(_variable_properties(mrs, variable).get("PERS", "")).strip()
        if person == "3":
            return None, ["Third-person reference requires a discourse antecedent or explicit user resolution."]
        return None, ["Pronoun reference is unresolved; no supported discourse anchor is available."]

    # ERG may encode an implicit imperative subject as a variable with person
    # features even when the overt pronoun EP is absent.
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
    """Find an event selected by an event-valued handle argument."""
    if not isinstance(value, str) or not value.startswith("h"):
        return None
    label = _qeq_label(mrs, value)
    if label is None:
        return None
    matches = [ep for ep in events if str(getattr(ep, "label", ep.args.get("LBL", ""))) == label]
    return matches[0] if len(matches) == 1 else None

def _negation_operator(ep: Any) -> bool:
    """Recognize the narrow ERG event-scoped negation relation."""
    return str(ep.predicate).lower() in {"neg", "neg_rel"}


def event_polarity(mrs: Any, event: Any) -> tuple[str, list[str]]:
    """Transfer explicit negation as proposition metadata, never as a CBit slot."""
    event_var = event.args.get("ARG0")
    negations = [ep for ep in mrs.rels if _negation_operator(ep) and ep.args.get("ARG0") == event_var]
    if len(negations) > 1:
        return "UNRESOLVED", [f"Multiple negation relations target event {event_var!r}; review required."]
    return ("NEGATIVE" if negations else "POSITIVE"), []


def event_modifier(mrs: Any, event: Any) -> tuple[str, list[str]]:
    """Transfer past/future tense; present and untensed events remain unmarked."""
    event_var = event.args.get("ARG0")
    variables = getattr(mrs, "variables", {}) or {}
    properties = variables.get(event_var, {}) if event_var else {}
    tense = str(properties.get("TENSE", "")).lower() if isinstance(properties, dict) else ""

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
    # These are reviewed predicate-specific mappings, not a universal rule
    # that ARG3 always means recipient.
    "GIVE": {"ARG3": "RECIPIENT"},
    "SEND": {"ARG3": "RECIPIENT"},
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
    """Resolve an event endpoint directly or through ERG nominalization."""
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


def _is_supported_deictic_pronoun(ep: Any, mrs: Any, participant_vars: set[str]) -> bool:
    """Whether a first/second-person pronoun is already represented by discourse role."""
    if "pron" not in str(ep.predicate).lower():
        return False
    variable = ep.args.get("ARG0")
    if variable not in participant_vars:
        return False
    return str(_variable_properties(mrs, variable).get("PERS", "")).strip() in {"1", "2"}


def _audit_multi_event_semantics(
    mrs: Any, events: list[Any], participant_vars: set[str],
    relationship_operators: list[Any],
) -> list[str]:
    """Reject semantic relations not represented by a frame or its arguments."""
    unhandled: list[str] = []
    for ep in mrs.rels:
        if ep in events or ep in relationship_operators or is_safe_ignored_quantifier(ep):
            continue
        if _is_supported_deictic_pronoun(ep, mrs, participant_vars):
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