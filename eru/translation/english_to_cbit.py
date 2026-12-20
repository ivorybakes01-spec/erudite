#!/usr/bin/env python3
"""Conservative English -> CBit translator for Eru.

Requires Python 3.10+, PyDelphin, ACE, and a compiled DELPH-IN grammar
(e.g. the English Resource Grammar). The default paths match the local
ACE/ERG installation used during development; --grammar and --ace override
them.

This version only translates a narrow class of clear, single-event sentences.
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
        "udef_q", "def_explicit_q", "proper_q",
        "_the_q", "_a_q", "the_q", "a_q",
    }


def resolve_entity(mrs: Any, variable: str | None) -> tuple[str | None, list[str]]:
    """Resolve an individual variable to one unambiguous noun/name anchor."""
    if not variable:
        return None, ["No variable supplied for this argument."]

    matches: list[str] = []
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

        # Unknown nouns are still lexical anchors: preserve their surface form.
        unknown = unknown_predicate_parts(pred)
        if (unknown and unknown[1].startswith("NN")) or "_n_" in low or re.search(r"(?:^|_)n_\d+(?:_rel)?$", low):
            matches.append(label_from_predicate(pred))
        elif "pron" in low:
            matches.append("PRONOUN")

    unique = list(dict.fromkeys(matches))
    if len(unique) == 1:
        if unique[0] == "PRONOUN":
            return None, ["Pronoun antecedent is unresolved."]
        return unique[0], []
    if len(unique) > 1:
        return None, [f"Multiple lexical anchors for {variable}: {', '.join(unique)}"]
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


def audit_supported_semantics(
    mrs: Any, event: Any, subject_var: str | None, object_var: str | None
) -> list[str]:
    """
    Reject semantic relations that the current one-frame transfer does not encode.

    Only basic articles/determiners are temporarily tolerated. Every other
    non-frame relation must be accounted for before a CBit is emitted.
    """
    unsupported: list[str] = []
    allowed_anchor_vars = {v for v in (subject_var, object_var) if v}
    unhandled: list[str] = []

    for ep in mrs.rels:
        if ep is event or is_safe_ignored_quantifier(ep):
            continue
        if any(is_entity_anchor(ep, variable) for variable in allowed_anchor_vars):
            continue
        unhandled.append(str(ep.predicate))

    if unhandled:
        unique = list(dict.fromkeys(unhandled))
        unsupported.append(
            "Sentence contains semantic relations not represented by the current "
            "CBit transfer: " + ", ".join(unique)
        )

    # ARG1 and ARG2 are the only event roles this first transfer slice maps.
    extra_roles = []
    for role, value in event.args.items():
        match = re.fullmatch(r"ARG(\d+)", str(role))
        if match and int(match.group(1)) > 2 and value is not None:
            extra_roles.append(str(role))
    if extra_roles:
        unsupported.append(
            "Event has additional argument role(s) not mapped yet: "
            + ", ".join(sorted(extra_roles))
        )

    return unsupported


def event_modifier(mrs: Any, event: Any) -> tuple[str, list[str]]:
    """Transfer only past tense for now; present tense remains unmarked."""
    event_var = event.args.get("ARG0")
    variables = getattr(mrs, "variables", {}) or {}
    properties = variables.get(event_var, {}) if event_var else {}
    tense = str(properties.get("TENSE", "")).lower() if isinstance(properties, dict) else ""

    if tense == "past":
        return "PAST", []
    if tense in {"pres", "present", ""}:
        return PAD, []

    return PAD, [f"Event tense {tense!r} is not mapped; review required."]


def make_draft_cbit(mrs: Any) -> tuple[dict[str, Any] | None, list[str]]:
    """Translate one simple event frame only when the whole MRS is accounted for."""
    events = [ep for ep in mrs.rels if is_likely_event(ep)]

    if len(events) != 1:
        return None, [
            f"Expected one clear lexical event predicate; found {len(events)}."
        ]

    event = events[0]
    event_predicate = str(event.predicate)
    args = event.args
    subject_var = args.get("ARG1")
    object_var = args.get("ARG2")
    subject, subject_warnings = resolve_entity(mrs, subject_var)
    if object_var:
        obj, object_warnings = resolve_entity(mrs, object_var)
    else:
        obj, object_warnings = None, []
    warnings = subject_warnings + object_warnings

    if subject is None:
        return None, warnings + [
            "Subject could not be resolved; abstaining rather than inventing one."
        ]
    if object_var and obj is None:
        return None, warnings + [
            "Object variable exists but could not be resolved; abstaining."
        ]

    # Do not silently discard negation, subordinate clauses, adjectives,
    # pronouns, causal links, adverbs, or any other untransferred relation.
    completeness_warnings = audit_supported_semantics(
        mrs, event, subject_var, object_var
    )
    if completeness_warnings:
        return None, warnings + completeness_warnings

    predicate = label_from_predicate(event_predicate)
    if predicate == "UNKNOWN":
        return None, warnings + ["Could not derive a usable event label."]

    modifier, modifier_warnings = event_modifier(mrs, event)
    warnings.extend(modifier_warnings)
    if modifier_warnings:
        return None, warnings

    cbit = CBit(
        subject=subject,
        predicate=predicate,
        object=obj or PAD,
        modifier=modifier,
    )
    errors = cbit.validate()
    if errors:
        return None, warnings + errors

    warnings.append(
        "LIMITED TRANSFER: one event and its resolved noun/name arguments only; "
        "quantifier scope is not represented yet."
    )
    return {"tuple": cbit.render(), "components": asdict(cbit)}, warnings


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
    if not results:
        return {
            "input": sentence,
            "translation_status": "NEEDS_REVIEW",
            "cbit": None,
            "warnings": ["ACE/ERG returned no parse for this sentence."],
        }
    draft, warnings = make_draft_cbit(results[0].mrs())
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
        "selected_parse_rank": 1,
        "parse_count": len(results),
        "translation_status": "TRANSLATED" if draft else "NEEDS_REVIEW",
        "cbit": draft,
        "candidates": [
            candidate_debug_record(result, rank, True)
            for rank, result in enumerate(results[:top], start=1)
        ],
        "warnings": warnings,
        "limitations": [
            "Only the highest-ranked ACE parse is considered for default translation.",
            "The translator supports one clear lexical event and resolvable noun/name arguments.",
            "Past tense is transferred as MODIFIER=PAST; present tense is unmarked.",
            "Aspect, polarity, quantifiers, fourth-role arguments, adjuncts, and links are not transferred.",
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

    # Do not silently choose a lower-ranked interpretation if ACE's best parse
    # cannot be transferred. The user can inspect alternatives with --debug.
    best_result = results[0]
    best_mrs = best_result.mrs()
    draft, warnings = make_draft_cbit(best_mrs)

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
        "selected_parse_rank": 1,
        "parse_count": len(results),
        "translation_status": "TRANSLATED" if draft else "NEEDS_REVIEW",
        "cbit": draft,
        "candidates": candidates,
        "limitations": [
            "Only the highest-ranked ACE parse is considered for default translation.",
            "The translator supports one clear lexical event and resolvable noun/name arguments.",
            "Past tense is transferred as MODIFIER=PAST; present tense is unmarked.",
            "Aspect, polarity, quantifiers, fourth-role arguments, adjuncts, and links are not transferred.",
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