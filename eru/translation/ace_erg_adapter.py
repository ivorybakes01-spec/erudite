"""ACE/ERG MRS to parser-independent ELR adapter.

This adapter preserves analyzer structure and alternatives. It does not choose a
winning interpretation, resolve discourse references, infer truth, or format CBits.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Iterable, Mapping

from eru.translation.elr import SourceSpan
from eru.translation.scope_resolution import resolve_quantifier_scope_readings


ADAPTER_ID = "eru.translation.ace_erg"
DEFAULT_ANALYZER_ID = "ace_erg"

# These mappings are intentionally lexical-frame-specific. No ARG position is
# treated as a universal subject/object/recipient rule.
DEFAULT_ERG_ARGUMENT_ROLE_MAPPINGS: dict[str, dict[str, str]] = {
    "_chase_v_1": {"ARG1": "SUBJECT", "ARG2": "OBJECT"},
    "_give_v_1": {
        "ARG1": "SUBJECT",
        "ARG2": "OBJECT",
        "ARG3": "RECIPIENT",
    },
}


@dataclass(frozen=True)
class AnalyzerAlternative:
    """One analyzer-produced MRS and its optional parser preference metadata."""

    mrs: Any
    rank: int | None = None
    score: float | None = None
    score_scale: str | None = None
    native_reference: str | None = None


def _span_dict(span: SourceSpan) -> dict[str, Any]:
    return span.to_dict()


def _typed(name: str, namespace: str = "ACE_ERG", value: Any = None) -> dict[str, Any]:
    result: dict[str, Any] = {"name": name, "namespace": namespace}
    if value is not None:
        result["value"] = value
    return result


def _normalized_erg_lemma(predicate: str) -> str:
    """Strip ERG lexical/sense metadata without assigning a lexical meaning."""
    value = str(predicate).strip().strip('"')
    unknown = re.fullmatch(
        r"_?([^/]+)/((?:NN|VB|JJ|RB)[A-Z]*)_u_unknown",
        value,
        flags=re.IGNORECASE,
    )
    if unknown:
        return unknown.group(1).lower()
    value = value.lstrip("_")
    if value.endswith("_rel"):
        value = value[:-4]
    parts = value.split("_")
    pos_index = next(
        (index for index, part in enumerate(parts)
         if part.lower() in {"n", "v", "a", "r", "p", "x", "q"}),
        None,
    )
    if pos_index is not None and pos_index > 0:
        parts = parts[:pos_index]
    elif len(parts) > 1 and parts[-1].isdigit():
        parts = parts[:-1]
    return "_".join(parts).lower() or value.lower()


def _is_quantifier_or_grammatical(predicate: str) -> bool:
    low = predicate.lower()
    return (
        low.endswith("_q")
        or "_q_" in low
        or low in {
            "udef_q", "def_explicit_q", "proper_q", "pronoun_q",
            "generic_q", "which_q", "every_q",
        }
    )


def _erg_part_of_speech(predicate: str) -> str | None:
    """Return a coarse lexical POS label from ERG morphology, when present."""
    value = str(predicate).strip().strip('"')
    unknown = re.fullmatch(
        r"_?([^/]+)/((?:NN|VB|JJ|RB)[A-Z]*)_u_unknown",
        value,
        flags=re.IGNORECASE,
    )
    if unknown:
        tag = unknown.group(2).upper()
        return {
            "NN": "NOUN",
            "VB": "VERB",
            "JJ": "ADJECTIVE",
            "RB": "ADVERB",
        }.get(tag[:2])
    parts = value.lstrip("_").removesuffix("_rel").split("_")
    pos = next(
        (part.lower() for part in parts
         if part.lower() in {"n", "v", "a", "r", "p", "q", "x"}),
        None,
    )
    return {
        "n": "NOUN",
        "v": "VERB",
        "a": "ADJECTIVE",
        "r": "ADVERB",
        "p": "PREPOSITION",
        "q": "GRAMMATICAL",
        "x": "LOGICAL",
    }.get(pos)


def _is_grammatical_predicate(predicate: str) -> bool:
    low = predicate.lower()
    return _is_quantifier_or_grammatical(low) or low in {"neg", "_neg_a_1"}


_MODALITY_OPERATOR_PREDICATES = {
    "_probable_a_1", "_possible_a_1", "_necessary_a_1",
    "_likely_a_1", "_certain_a_1",
}


def _predicate_analysis_category(predicate: str, arg0: Any) -> str:
    low = predicate.lower()
    if _is_entity_mention_predicate(predicate, arg0):
        return "ENTITY_ANCHOR"
    if low in _MODALITY_OPERATOR_PREDICATES or low in {"neg", "_neg_a_1"}:
        return "SCOPAL_OPERATOR"
    if _is_grammatical_predicate(predicate):
        return "GRAMMATICAL"
    if _erg_part_of_speech(predicate) == "VERB":
        return "EVENT"
    return "OTHER"


def _is_entity_mention_predicate(predicate: str, arg0: Any) -> bool:
    if not isinstance(arg0, str) or not arg0.startswith("x"):
        return False
    low = predicate.lower()
    if _is_quantifier_or_grammatical(low):
        return False
    return (
        "named" in low or "_n_" in low or low.endswith("_n_rel")
        or "pron" in low or "/nn" in low
    )


def _native_scalar(value: Any) -> Any:
    """Keep primitive native values JSON-compatible in analyzer extensions."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _mrs_extension(mrs: Any, rels: list[Any],
                   predicate_ids: Mapping[int, str]) -> dict[str, Any]:
    """Retain scope handles and native predication identity without interpreting them."""
    extension: dict[str, Any] = {}
    top = getattr(mrs, "top", None)
    index = getattr(mrs, "index", None)
    if top is not None:
        extension["top_handle"] = str(top)
    if index is not None:
        extension["index_variable"] = str(index)

    constraints = []
    for constraint in getattr(mrs, "hcons", ()) or ():
        record = {}
        for field in ("hi", "relation", "lo"):
            value = getattr(constraint, field, None)
            if value is not None:
                record[field] = str(value)
        if record:
            constraints.append(record)
        else:
            constraints.append({"native_value": str(constraint)})
    extension["handle_constraints"] = constraints

    predications = []
    for ep in rels:
        args = getattr(ep, "args", {}) or {}
        record = {
            "predicate_id": predicate_ids[id(ep)],
            "predicate": str(getattr(ep, "predicate", "")),
            "native_arguments": {
                str(key): _native_scalar(value) for key, value in args.items()
            },
        }
        label = getattr(ep, "label", None) or args.get("LBL")
        if label is not None:
            record["label"] = str(label)
        predications.append(record)
    extension["predications"] = predications
    return {"ACE_ERG_MRS": extension}


def _source_span_for_ep(ep: Any, sentence_span: SourceSpan) -> tuple[dict[str, Any], str]:
    """Use sentence-relative ACE token alignment; otherwise retain sentence scope.

    The adapter contract supplies sentence-relative analyzer offsets. It deliberately
    does not guess whether an out-of-range offset is document-relative.
    """
    link = getattr(ep, "lnk", None)
    start = getattr(link, "cfrom", None)
    end = getattr(link, "cto", None)
    sentence_length = sentence_span.end - sentence_span.start
    if (
        isinstance(start, int) and not isinstance(start, bool)
        and isinstance(end, int) and not isinstance(end, bool)
        and 0 <= start <= end <= sentence_length
    ):
        return _span_dict(SourceSpan(sentence_span.start + start,
                                     sentence_span.start + end)), "TOKEN_ALIGNED"
    return _span_dict(sentence_span), "SENTENCE_CONTAINMENT_ONLY"


def _json_value(value: Any) -> tuple[str, Any]:
    if isinstance(value, bool):
        return "BOOLEAN", value
    if isinstance(value, int):
        return "INTEGER", value
    if isinstance(value, float):
        return "NUMBER", value
    if isinstance(value, (dict, list, str)) or value is None:
        if isinstance(value, dict):
            return "OBJECT", value
        if isinstance(value, list):
            return "ARRAY", value
        return "STRING", value
    return "STRING", str(value)


def _variable_features(mrs: Any, variable: str, owner: dict[str, str],
                       span: dict[str, Any], analyzer_id: str) -> list[dict[str, Any]]:
    variables = getattr(mrs, "variables", {}) or {}
    properties = variables.get(variable, {}) if isinstance(variables, Mapping) else {}
    if not isinstance(properties, Mapping):
        return []
    features = []
    for name, value in properties.items():
        value_type, normalized = _json_value(value)
        features.append({
            "name": str(name).upper(),
            "namespace": "ACE_ERG",
            "value_type": value_type,
            "value": normalized,
            "value_status": "KNOWN",
            "owner": dict(owner),
            "source_spans": [dict(span)],
            "provenance": [{"analyzer_id": analyzer_id, "adapter_id": ADAPTER_ID}],
        })
    return features


def _mrs_semantic_structures(
    mrs: Any,
    rels: list[Any],
    predicate_ids: Mapping[int, str],
    *,
    clause_id: str,
    provenance: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Preserve grounded MRS scope constraints and quantifier-variable bindings.

    These records describe the analyzer's underspecified structure. They do not
    resolve a complete scope tree or assign a truth-conditional reading.
    """
    labels: dict[str, list[str]] = {}
    owners: dict[str, list[tuple[Any, str, str]]] = {}
    by_variable: dict[str, list[Any]] = {}
    for ep in rels:
        args = getattr(ep, "args", {}) or {}
        pred_id = predicate_ids[id(ep)]
        label = getattr(ep, "label", None) or args.get("LBL")
        if label is not None:
            labels.setdefault(str(label), []).append(pred_id)
        arg0 = args.get("ARG0")
        if isinstance(arg0, str):
            by_variable.setdefault(arg0, []).append(ep)
        for role, value in args.items():
            if role in {"ARG0", "LBL", "CARG"} or not isinstance(value, str):
                continue
            if value.startswith("h"):
                owners.setdefault(value, []).append((ep, pred_id, str(role)))

    def is_quantifier(ep: Any) -> bool:
        args = getattr(ep, "args", {}) or {}
        pred = str(getattr(ep, "predicate", "")).lower()
        return (
            _is_quantifier_or_grammatical(pred)
            and isinstance(args.get("ARG0"), str)
            and "RSTR" in args
            and "BODY" in args
        )

    def is_negation(ep: Any) -> bool:
        pred = str(getattr(ep, "predicate", "")).lower()
        return pred in {"neg", "_neg_a_1", "neg_a_1"}

    relationships: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    top = getattr(mrs, "top", None)
    hcons = list(getattr(mrs, "hcons", ()) or ())
    for index, constraint in enumerate(hcons, start=1):
        relation = str(getattr(constraint, "relation", "")).lower()
        hi = getattr(constraint, "hi", None)
        lo = getattr(constraint, "lo", None)
        if relation != "qeq" or hi is None or lo is None:
            continue
        hi_text, lo_text = str(hi), str(lo)
        targets = labels.get(lo_text, [])
        if len(targets) != 1:
            if targets:
                diagnostics.append({
                    "code": "AMBIGUOUS_SCOPE_TARGET",
                    "message": f"MRS qeq low handle {lo_text!r} matches multiple predicate labels; the constraint remains in the raw analyzer extension.",
                    "severity": "REVIEW_NEEDED",
                    "dimension": "ADAPTER",
                })
            continue

        if top is not None and hi_text == str(top):
            source_records = [(None, clause_id, "TOP")]
        else:
            source_records = owners.get(hi_text, [])

        for source_ep, source_id, source_role in source_records:
            if source_ep is None:
                relationship_type = "SCOPE_QEQ"
                interpretation = "HANDLE_SCOPE_CONSTRAINT_ONLY"
                operator_type = "CLAUSE_TOP"
                source_type = "CLAUSE"
            else:
                source_pred = str(getattr(source_ep, "predicate", "")).lower()
                if is_negation(source_ep) and source_role == "ARG1":
                    relationship_type = "NEGATION_SCOPE"
                    interpretation = "UNDERSPECIFIED_OPERATOR_SCOPE_ONLY"
                    operator_type = "NEGATION"
                elif source_pred in _MODALITY_OPERATOR_PREDICATES:
                    relationship_type = "MODALITY_SCOPE"
                    interpretation = "UNDERSPECIFIED_OPERATOR_SCOPE_ONLY"
                    operator_type = "MODALITY"
                elif is_quantifier(source_ep) and source_role in {"RSTR", "BODY"}:
                    relationship_type = "SCOPE_QEQ"
                    interpretation = "QUANTIFIER_HANDLE_CONSTRAINT_ONLY"
                    operator_type = "QUANTIFIER"
                else:
                    relationship_type = "SCOPAL_ARGUMENT_SCOPE"
                    interpretation = "UNDERSPECIFIED_OPERATOR_SCOPE_ONLY"
                    operator_type = "UNCLASSIFIED"
                source_type = "PREDICATE"

            relationships.append({
                "relationship_id": f"{clause_id}.SCOPE{index}.{len(relationships) + 1}",
                "type": _typed(relationship_type, "ELR_LINGUISTIC"),
                "directionality": "DIRECTED",
                "endpoints": {
                    "source": {"object_type": source_type, "object_id": source_id},
                    "target": {"object_type": "PREDICATE", "object_id": targets[0]},
                },
                "evidence": [{"analyzer_reference": f"{hi_text} qeq {lo_text}"}],
                "extraction_status": "IDENTIFIED",
                "provenance": provenance,
                "scope_constraint": {
                    "relation": "qeq",
                    "high_handle": hi_text,
                    "low_handle": lo_text,
                    "source_argument_role": source_role,
                    "operator_type": operator_type,
                    "interpretation": interpretation,
                },
            })

    quantifier_bindings: list[dict[str, Any]] = []
    for index, ep in enumerate(rels, start=1):
        if not is_quantifier(ep):
            continue
        args = getattr(ep, "args", {}) or {}
        variable = args.get("ARG0")
        bound = [
            predicate_ids[id(candidate)]
            for candidate in by_variable.get(variable, [])
            if candidate is not ep and not is_quantifier(candidate)
        ]
        quantifier_bindings.append({
            "binding_id": f"{clause_id}.QB{index}",
            "quantifier_predicate_id": predicate_ids[id(ep)],
            "bound_variable": str(variable),
            "bound_predicate_ids": bound,
            "quantifier_lexical_identity": str(getattr(ep, "predicate", "")),
            "restriction_handle": str(args.get("RSTR")),
            "body_handle": str(args.get("BODY")),
            "binding_status": "IDENTIFIED" if bound else "UNRESOLVED",
            "provenance": provenance,
        })

    return relationships, quantifier_bindings, diagnostics


def _interrogative_structure(
    mrs: Any,
    clause_id: str,
    source_text: str,
    sentence_span: SourceSpan,
) -> dict[str, Any] | None:
    """Recognize direct question force and preserve wh candidates without guessing links."""
    index = getattr(mrs, "index", None)
    variables = getattr(mrs, "variables", {}) or {}
    properties = variables.get(index, {}) if isinstance(variables, Mapping) else {}
    if not isinstance(properties, Mapping):
        return None
    force = str(properties.get("SF", "")).strip().casefold()
    if force != "ques":
        return None

    elements = []
    for ep in getattr(mrs, "rels", ()) or ():
        predicate = str(getattr(ep, "predicate", "")).strip().lower()
        if "which_q" not in predicate:
            continue
        span, precision = _source_span_for_ep(ep, sentence_span)
        surface = getattr(ep, "surface", None)
        if not isinstance(surface, str) or not surface:
            if precision == "TOKEN_ALIGNED":
                surface = source_text[span["start"]:span["end"]]
            else:
                surface = predicate
        elements.append({
            "surface_form": surface,
            "role": _typed("WH_QUANTIFIER"),
            "source_spans": [span],
            "answer_slot": None,
            "resolution_status": "UNRESOLVED",
            "span_precision": precision,
        })

    return {
        "question_type": "UNKNOWN",
        "scope": {"object_type": "CLAUSE", "object_id": clause_id},
        "interrogative_elements": elements,
        "embedded": False,
        "sentence_force": force,
        "extraction_status": "IDENTIFIED",
    }



def _event_for_label(label: str, events: list[Any]) -> Any | None:
    matches = [
        ep for ep in events
        if str(getattr(ep, "label", None) or (getattr(ep, "args", {}) or {}).get("LBL", "")) == label
    ]
    return matches[0] if len(matches) == 1 else None


def _event_for_handle(mrs: Any, value: Any, events: list[Any]) -> Any | None:
    """Resolve an event variable or one unambiguous qeq handle to an event EP."""
    if not isinstance(value, str):
        return None
    if value.startswith("e"):
        matches = [
            ep for ep in events
            if (getattr(ep, "args", {}) or {}).get("ARG0") == value
        ]
        return matches[0] if len(matches) == 1 else None
    if value.startswith("h"):
        constraints = [
            item for item in (getattr(mrs, "hcons", ()) or ())
            if str(getattr(item, "hi", "")) == value
            and str(getattr(item, "relation", "")).lower() == "qeq"
            and getattr(item, "lo", None) is not None
        ]
        labels = {str(item.lo) for item in constraints}
        if len(labels) != 1:
            return None
        return _event_for_label(next(iter(labels)), events)
    if value.startswith(("x", "i")):
        nominalizations = [
            ep for ep in (getattr(mrs, "rels", ()) or ())
            if str(getattr(ep, "predicate", "")).lower()
            in {"nominalization", "nominalization_rel"}
            and (getattr(ep, "args", {}) or {}).get("ARG0") == value
        ]
        if len(nominalizations) != 1:
            return None
        embedded = (getattr(nominalizations[0], "args", {}) or {}).get("ARG1")
        return _event_for_handle(mrs, embedded, events)
    return None


def _mrs_event_relationships(
    mrs: Any,
    rels: list[Any],
    predicate_ids: Mapping[int, str],
    *,
    provenance: list[dict[str, Any]],
    sentence_span: SourceSpan,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Normalize only explicitly encoded event links and reviewed ERG operators.

    The relation endpoints are event predicate IDs, not assertions that events
    occurred. Unresolved or ambiguous handles remain in the native MRS extension
    and produce a review diagnostic instead of a guessed relationship.
    """
    events = [
        ep for ep in rels
        if _erg_part_of_speech(str(getattr(ep, "predicate", ""))) == "VERB"
    ]
    relationships: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []

    def add(
        relation_id: str,
        relation_type: str,
        source: Any,
        target: Any,
        evidence: str,
        **extra: Any,
    ) -> None:
        if source is None or target is None or source is target:
            diagnostics.append({
                "code": "UNRESOLVED_EVENT_RELATIONSHIP",
                "message": (
                    f"The analyzer expressed {relation_type}, but its two distinct "
                    "event endpoints could not be resolved unambiguously."
                ),
                "severity": "REVIEW_NEEDED",
                "dimension": "RELATIONSHIP",
                "source_spans": [_span_dict(sentence_span)],
                "analyzer_reference": evidence,
            })
            return
        relationships.append({
            "relationship_id": relation_id,
            "type": _typed(relation_type, "ELR_LINGUISTIC"),
            "directionality": "DIRECTED",
            "endpoints": {
                "source": {
                    "object_type": "PREDICATE",
                    "object_id": predicate_ids[id(source)],
                },
                "target": {
                    "object_type": "PREDICATE",
                    "object_id": predicate_ids[id(target)],
                },
            },
            "evidence": [{"analyzer_reference": evidence}],
            "extraction_status": "IDENTIFIED",
            "provenance": provenance,
            **extra,
        })

    # Preserve event-valued arguments as explicit structural links. Their
    # analyzer argument position is retained; no universal semantic role is
    # assigned to ARG1/ARG2/etc.
    for parent in events:
        parent_args = getattr(parent, "args", {}) or {}
        for arg_name, raw_value in parent_args.items():
            if not str(arg_name).startswith("ARG") or not (
                isinstance(raw_value, str) and raw_value.startswith("h")
            ):
                continue
            child = _event_for_handle(mrs, raw_value, events)
            if child is not None:
                add(
                    f"{predicate_ids[id(parent)]}.EMBED{arg_name}",
                    "EMBEDDED_EVENT_ARGUMENT",
                    parent,
                    child,
                    f"{getattr(parent, 'predicate', '')} {arg_name}={raw_value}",
                    analyzer_argument_position=str(arg_name),
                )

    for operator in rels:
        predicate = str(getattr(operator, "predicate", "")).lower()
        args = getattr(operator, "args", {}) or {}
        operator_id = predicate_ids[id(operator)]

        if predicate == "_if_x_then":
            # ERG conditional operator: ARG1 is result; ARG2 is condition.
            result_event = _event_for_handle(mrs, args.get("ARG1"), events)
            condition_event = _event_for_handle(mrs, args.get("ARG2"), events)
            add(
                f"{operator_id}.CONDITION_RESULT",
                "CONDITION_RESULT",
                condition_event,
                result_event,
                f"_if_x_then ARG2={args.get('ARG2')} ARG1={args.get('ARG1')}",
                analyzer_operator=predicate,
            )
        elif predicate == "_because_x":
            # ERG because operator: ARG1 is effect; ARG2 is cause.
            effect_event = _event_for_handle(mrs, args.get("ARG1"), events)
            cause_event = _event_for_handle(mrs, args.get("ARG2"), events)
            add(
                f"{operator_id}.CAUSES",
                "CAUSES",
                cause_event,
                effect_event,
                f"_because_x ARG2={args.get('ARG2')} ARG1={args.get('ARG1')}",
                analyzer_operator=predicate,
            )
        elif predicate in {
            "_before_p_state", "_after_p_state", "_before_p", "_after_p",
            "_before_x_h", "_after_x_h",
        }:
            # ARG1 is the matrix event; ARG2 is the temporal adjunct event.
            matrix_event = _event_for_handle(mrs, args.get("ARG1"), events)
            adjunct_event = _event_for_handle(mrs, args.get("ARG2"), events)
            if predicate.startswith("_before_"):
                earlier_event, later_event = matrix_event, adjunct_event
            else:
                earlier_event, later_event = adjunct_event, matrix_event
            add(
                f"{operator_id}.BEFORE",
                "BEFORE",
                earlier_event,
                later_event,
                f"{predicate} ARG1={args.get('ARG1')} ARG2={args.get('ARG2')}",
                analyzer_operator=predicate,
            )

    return relationships, diagnostics

def adapt_mrs_alternatives(
    *,
    sentence_id: str,
    source_text: str,
    sentence_span: SourceSpan,
    alternatives: Iterable[AnalyzerAlternative | Any],
    language: str = "en",
    analyzer_id: str = DEFAULT_ANALYZER_ID,
    analyzer_version: str | None = None,
    configuration_reference: str | None = None,
    argument_role_mappings: Mapping[str, Mapping[str, str]] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Normalize all supplied MRS alternatives into one ELR sentence.

    The caller supplies sentence-relative analyzer results and the sentence's
    absolute Unicode-code-point span in the original document. If an EP lacks
    reliable token alignment, its span conservatively covers the sentence and
    is marked SENTENCE_CONTAINMENT_ONLY.
    """
    if not isinstance(sentence_id, str) or not sentence_id.strip():
        raise ValueError("sentence_id must be non-empty text")
    if not isinstance(source_text, str):
        raise TypeError("source_text must be text")
    if sentence_span.end > len(source_text):
        raise ValueError("sentence span exceeds the supplied source text")
    if sentence_span.coordinate_system != "UNICODE_CODE_POINTS":
        raise ValueError("ACE/ERG adapter requires Unicode code-point offsets")

    role_mappings = {
        predicate: dict(roles)
        for predicate, roles in DEFAULT_ERG_ARGUMENT_ROLE_MAPPINGS.items()
    }
    if argument_role_mappings is not None:
        for predicate, roles in argument_role_mappings.items():
            if not isinstance(predicate, str) or not predicate.strip():
                raise ValueError("argument-role mapping predicates must be non-empty strings")
            if not isinstance(roles, Mapping):
                raise TypeError("each argument-role mapping must be a mapping")
            normalized_roles = {}
            for position, role in roles.items():
                if not isinstance(position, str) or not position.strip():
                    raise ValueError("analyzer argument positions must be non-empty strings")
                if not isinstance(role, str) or not role.strip():
                    raise ValueError("semantic argument roles must be non-empty strings")
                normalized_roles[position] = role
            role_mappings.setdefault(predicate, {}).update(normalized_roles)

    normalized_alternatives = [
        item if isinstance(item, AnalyzerAlternative) else AnalyzerAlternative(item)
        for item in alternatives
    ]
    interpretations: list[dict[str, Any]] = []
    metadata: list[dict[str, Any]] = []

    for index, alternative in enumerate(normalized_alternatives, start=1):
        mrs = alternative.mrs
        rels = list(getattr(mrs, "rels", ()) or ())
        interpretation_id = f"{sentence_id}.I{index}"
        clause_id = f"{interpretation_id}.C1"
        provenance = [{
            "analyzer_id": analyzer_id,
            "adapter_id": ADAPTER_ID,
            "analyzer_version": analyzer_version,
            "configuration_reference": configuration_reference,
            "native_reference": alternative.native_reference,
        }]

        # Build stable IDs for every EP before linking arguments.
        predicate_ids = {id(ep): f"{interpretation_id}.P{position}"
                         for position, ep in enumerate(rels, start=1)}
        variable_predicates: dict[str, list[str]] = {}
        for ep in rels:
            args = getattr(ep, "args", {}) or {}
            arg0 = args.get("ARG0")
            if isinstance(arg0, str) and arg0.startswith("e"):
                variable_predicates.setdefault(arg0, []).append(predicate_ids[id(ep)])

        entity_mentions: list[dict[str, Any]] = []
        mention_by_variable: dict[str, list[str]] = {}
        lexical_items: list[dict[str, Any]] = []
        predicates: list[dict[str, Any]] = []
        clause_features: list[dict[str, Any]] = []
        diagnostics: list[dict[str, Any]] = []

        # Record lexical material and source-grounded entity mentions without
        # assigning meanings to unknown words.
        for position, ep in enumerate(rels, start=1):
            pred = str(getattr(ep, "predicate", ""))
            args = getattr(ep, "args", {}) or {}
            span, span_precision = _source_span_for_ep(ep, sentence_span)
            lexical_items.append({
                "lexical_item_id": f"{interpretation_id}.L{position}",
                "surface_form": pred,
                "lemma": _normalized_erg_lemma(pred),
                "source_spans": [dict(span)],
                "part_of_speech": _typed(
                    _erg_part_of_speech(pred) or "ANALYZER_PREDICATE"
                ),
                "analyzer_lexical_identity": pred,
                "extraction_status": "IDENTIFIED",
                "provenance": provenance,
                "span_precision": span_precision,
            })
            arg0 = args.get("ARG0")
            low = pred.lower()
            is_entity = _is_entity_mention_predicate(pred, arg0)
            if is_entity:
                mention_id = f"{interpretation_id}.E{position}"
                mention_by_variable.setdefault(arg0, []).append(mention_id)
                is_pronoun = "pron" in low
                carg = args.get("CARG")
                normalized = str(carg) if carg is not None else (
                    None if is_pronoun else _normalized_erg_lemma(pred)
                )
                if carg is not None:
                    surface = str(carg)
                elif span_precision == "TOKEN_ALIGNED":
                    surface = source_text[span["start"]:span["end"]]
                else:
                    surface = normalized or pred
                mention = {
                    "mention_id": mention_id,
                    "source_predicate_id": predicate_ids[id(ep)],
                    "surface_form": surface,
                    "normalized_form": normalized,
                    "source_spans": [dict(span)],
                    "reference_status": "UNRESOLVED" if is_pronoun else "RESOLVED",
                    "mention_type": _typed("PRONOUN" if is_pronoun else "LEXICAL_ENTITY"),
                    "features": [],
                    "extraction_status": "IDENTIFIED",
                    "provenance": provenance,
                    "span_precision": span_precision,
                }
                if not is_pronoun:
                    mention["entity_reference_id"] = f"{interpretation_id}.R.{arg0}"
                entity_mentions.append(mention)

        # Preserve every EP and all non-intrinsic arguments. Argument positions
        # remain analyzer positions, never universal semantic roles.
        for position, ep in enumerate(rels, start=1):
            pred_id = predicate_ids[id(ep)]
            pred = str(getattr(ep, "predicate", ""))
            args = getattr(ep, "args", {}) or {}
            span, span_precision = _source_span_for_ep(ep, sentence_span)
            arg_records = []
            for arg_name, raw_value in args.items():
                if arg_name in {"ARG0", "LBL", "CARG"} or raw_value is None:
                    continue
                argument_id = f"{pred_id}.A{len(arg_records) + 1}"
                value: dict[str, Any]
                resolution_status = "NOT_APPLICABLE"
                if isinstance(raw_value, str) and raw_value in variable_predicates:
                    targets = variable_predicates[raw_value]
                    if len(targets) == 1:
                        value = {"kind": "PREDICATE", "predicate_id": targets[0]}
                        resolution_status = "RESOLVED"
                    else:
                        value = {"kind": "UNRESOLVED", "surface_form": raw_value,
                                 "resolution_status": "UNRESOLVED"}
                        resolution_status = "UNRESOLVED"
                elif isinstance(raw_value, str) and raw_value in mention_by_variable:
                    mentions = mention_by_variable[raw_value]
                    # The MRS variable supplies a local identity link. Multiple
                    # lexical mentions may share it without choosing a lexical head.
                    value = {"kind": "ENTITY_MENTION", "mention_id": mentions[0]}
                    resolution_status = "RESOLVED"
                elif isinstance(raw_value, str) and raw_value.startswith(("x", "e", "h", "i")):
                    value = {"kind": "UNRESOLVED", "surface_form": raw_value,
                             "resolution_status": "UNRESOLVED",
                             "source_spans": [dict(span)]}
                    resolution_status = "UNRESOLVED"
                else:
                    value = {"kind": "LEXICAL_ITEM", "surface_form": str(raw_value),
                             "lemma": None, "source_spans": [dict(span)]}
                arg_records.append({
                    "argument_id": argument_id,
                    "predicate_id": pred_id,
                    "role": _typed(
                        role_mappings.get(pred, {}).get(arg_name, arg_name),
                        namespace=(
                            "ELR_CORE" if arg_name in role_mappings.get(pred, {})
                            else "ACE_ERG"
                        ),
                    ),
                    "grammatical_role": _typed("UNSPECIFIED"),
                    "analyzer_position": arg_name,
                    "value": value,
                    "source_spans": [dict(span)],
                    "features": [],
                    "extraction_status": "IDENTIFIED",
                    "resolution_status": resolution_status,
                    "provenance": provenance,
                    "span_precision": span_precision,
                })

            arg0 = args.get("ARG0")
            features = []
            if isinstance(arg0, str):
                features = _variable_features(
                    mrs, arg0, {"object_type": "PREDICATE", "object_id": pred_id},
                    span, analyzer_id
                )
            predicates.append({
                "predicate_id": pred_id,
                "surface_form": pred,
                "lemma": _normalized_erg_lemma(pred),
                "source_spans": [dict(span)],
                "construction_id": f"{interpretation_id}.K{position}",
                "construction_type": _typed("SINGLE_EP"),
                "components": [{
                    "component_id": f"{pred_id}.PART1",
                    "surface_form": pred,
                    "source_spans": [dict(span)],
                    "component_role": _typed("LEXICAL_HEAD"),
                }],
                "analyzer_lexical_identity": pred,
                "analysis_category": _predicate_analysis_category(pred, arg0),
                "arguments": arg_records,
                "features": features,
                "extraction_status": "IDENTIFIED",
                "resolution_status": (
                    "UNRESOLVED" if any(a["resolution_status"] == "UNRESOLVED" for a in arg_records)
                    else "NOT_APPLICABLE"
                ),
                "provenance": provenance,
                "span_precision": span_precision,
            })

        clause_span = _span_dict(sentence_span)
        clause = {
            "clause_id": clause_id,
            "source_span": clause_span,
            "predicates": predicates,
            "features": clause_features,
            "clause_type": _typed("UNCLASSIFIED"),
            "interrogative_structure": _interrogative_structure(mrs, clause_id, source_text, sentence_span),
            "ellipsis": [],
            "analysis_status": "COMPLETE" if predicates else "PARTIAL",
        }
        scope_relationships, quantifier_bindings, scope_diagnostics = _mrs_semantic_structures(
            mrs, rels, predicate_ids, clause_id=clause_id, provenance=provenance
        )
        diagnostics.extend(scope_diagnostics)
        scope_resolution_result = resolve_quantifier_scope_readings(mrs, predicate_ids, clause_id)
        diagnostics.extend(scope_resolution_result["diagnostics"])
        event_relationships, relationship_diagnostics = _mrs_event_relationships(
            mrs, rels, predicate_ids, provenance=provenance,
            sentence_span=sentence_span,
        )
        diagnostics.extend(relationship_diagnostics)
        interpretation = {
            "interpretation_id": interpretation_id,
            "clauses": [clause] if predicates else [],
            "lexical_items": lexical_items,
            "entity_mentions": entity_mentions,
            "relationships": scope_relationships + event_relationships,
            "quantifier_bindings": quantifier_bindings,
            "scope_resolution": scope_resolution_result["scope_resolution"],
            "scope_readings": scope_resolution_result["scope_readings"],
            "fragments": [],
            "features": [],
            "analysis_coverage": [
                {
                    "dimension": "DISCOURSE_REFERENCE_RESOLUTION",
                    "status": "NOT_PROVIDED",
                    "reason": "Pronoun mentions are preserved, but this sentence-scoped adapter does not assign discourse antecedents.",
                },
                {
                    "dimension": "FULL_QUANTIFIER_SCOPE",
                    "status": "PARTIAL",
                    "reason": "A bounded qeq resolver enumerates recursively nested quantifier trees, including quantifiers inside restriction gaps, only when every handle and variable binding is grounded; other scopal structures remain explicitly unresolved.",
                },
                {
                    "dimension": "QUANTIFIER_VARIABLE_BINDINGS",
                    "status": "AVAILABLE",
                    "reason": "MRS quantifier ARG0 variables are associated with every predication sharing that variable; this does not resolve a complete quantifier scope tree.",
                },
                {
                    "dimension": "INTERROGATIVE_FORCE",
                    "status": "PARTIAL",
                    "reason": "Direct SF=ques is preserved and which_q candidates are retained, but the adapter does not infer a question subtype or link WH quantifiers to a specific event.",
                },
                {
                    "dimension": "TENSE_ASPECT_FEATURES",
                    "status": "PARTIAL",
                    "reason": "ERG event-variable features such as TENSE, PROG, PERF, SF, and MOOD are preserved when supplied; the CBit formatter supports only a narrow subset.",
                },
                {
                    "dimension": "NEGATION_AND_MODAL_SCOPE",
                    "status": "PARTIAL",
                    "reason": "Grounded scopal qeq links for recognized negation and selected modal operators are preserved as underspecified operator-scope relationships; unresolved or unrecognized operators remain in raw MRS data.",
                },
                {
                    "dimension": "CROSS_SENTENCE_RELATIONSHIPS",
                    "status": "NOT_PROVIDED",
                    "reason": "ACE/ERG analyses are adapted sentence by sentence; this adapter does not extract document-level relationships.",
                },
                {
                    "dimension": "FRAGMENT_AND_ELLIPSIS_ANALYSIS",
                    "status": "NOT_PROVIDED",
                    "reason": "The current adapter does not emit ELR fragment or ellipsis records.",
                },
            ],
            "analysis_status": "COMPLETE" if predicates else "PARTIAL",
            "parser_preference": (
                {"rank": alternative.rank or index, "score": alternative.score,
                 "score_scale": alternative.score_scale, "analyzer_id": analyzer_id}
                if alternative.rank is not None or alternative.score is not None else None
            ),
            "provenance": provenance,
            # Raw ERG handles/labels remain available in the analyzer extension.
            # Only explicitly grounded scope constraints and reviewed event links
            # are normalized separately, with their limited semantics documented.
            "analyzer_extensions": _mrs_extension(mrs, rels, predicate_ids),
        }
        if not predicates:
            diagnostics.append({
                "code": "EMPTY_MRS",
                "message": "The analyzer supplied an MRS with no elementary predications.",
                "severity": "REVIEW_NEEDED",
                "dimension": "ADAPTER",
                "source_spans": [_span_dict(sentence_span)],
            })
        interpretation["diagnostics"] = diagnostics
        interpretations.append(interpretation)
        metadata.append({
            "analyzer_id": analyzer_id,
            "adapter_id": ADAPTER_ID,
            "language": language,
            "version": analyzer_version,
            "configuration_reference": configuration_reference,
            "attempt_order": index,
            "outcome": "SUCCEEDED" if rels else "PARTIAL",
            "diagnostics": diagnostics,
            "raw_analysis_reference": (
                {"storage_kind": "EXTERNAL_ID", "reference": alternative.native_reference}
                if alternative.native_reference else None
            ),
            "input_context": {"scope": "SENTENCE_ONLY", "available_sentence_ids": []},
        })

    status = (
        "COMPLETE" if interpretations and all(bool(getattr(item.mrs, "rels", ()) or ())
                                              for item in normalized_alternatives)
        else "PARTIAL" if interpretations else "FAILED"
    )
    sentence = {
        "sentence_id": sentence_id,
        "source_span": _span_dict(sentence_span),
        "interpretations": interpretations,
        "analysis_status": status,
        "diagnostics": [] if interpretations else [{
            "code": "NO_ANALYZER_ALTERNATIVES",
            "message": "No ACE/ERG analyses were supplied for this sentence.",
            "severity": "ERROR",
            "dimension": "ADAPTER",
            "source_spans": [_span_dict(sentence_span)],
        }],
    }
    return sentence, metadata
