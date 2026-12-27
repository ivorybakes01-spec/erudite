"""Parser-independent ELR to current Reasoning CBitInput formatter.

This layer consumes normalized ELR roles and features only. It does not inspect
MRS/DMRS, create evidence, create derivations, or change knowledge status.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Mapping

from eru.contracts.cbit import CBitInput
from eru.knowledge.core.semantic_core import FrequencyQualifier, PrevalenceQualifier


@dataclass(frozen=True)
class FormattingIssue:
    code: str
    message: str
    object_id: str | None = None


@dataclass(frozen=True)
class InterpretationFormatting:
    interpretation_id: str
    status: str
    cbit_inputs: tuple[CBitInput, ...]
    issues: tuple[FormattingIssue, ...]


_SAFE_GRAMMATICAL_PREDICATES = {
    "udef_q", "def_explicit_q", "proper_q", "_the_q", "_a_q", "the_q", "a_q",
}
_SUPPORTED_EVENT_FEATURES = {"TENSE", "PROG", "PERF"}


def _name(value: Any) -> str | None:
    if isinstance(value, Mapping):
        item = value.get("name")
        return item if isinstance(item, str) else None
    return None


def _label(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    normalized = re.sub(r"[^A-Za-z0-9]+", "_", value.strip()).strip("_").upper()
    return normalized or None


def _is_positive(value: Any) -> bool:
    return value is True or str(value).strip().upper() in {"+", "TRUE", "YES", "1"}


def _is_negative(value: Any) -> bool:
    return value is False or str(value).strip().upper() in {"-", "FALSE", "NO", "0"}


def _issue(code: str, message: str, object_id: Any = None) -> FormattingIssue:
    return FormattingIssue(code, message, str(object_id) if object_id is not None else None)


def _resolve_mention_label(
    argument: Mapping[str, Any],
    mentions: Mapping[str, Mapping[str, Any]],
) -> tuple[str | None, FormattingIssue | None]:
    value = argument.get("value")
    if not isinstance(value, Mapping) or value.get("kind") != "ENTITY_MENTION":
        return None, _issue(
            "ARGUMENT_NOT_ENTITY",
            "CBit subject and object arguments must resolve to an ELR entity mention.",
            argument.get("argument_id"),
        )
    mention_id = value.get("mention_id")
    mention = mentions.get(mention_id) if isinstance(mention_id, str) else None
    if mention is None:
        return None, _issue(
            "UNKNOWN_ENTITY_MENTION",
            "Argument references an entity mention that is absent from this interpretation.",
            argument.get("argument_id"),
        )
    if mention.get("reference_status") != "RESOLVED":
        return None, _issue(
            "UNRESOLVED_ENTITY_REFERENCE",
            "The referenced mention has no resolved entity reference.",
            mention_id,
        )
    if argument.get("resolution_status") == "UNRESOLVED":
        return None, _issue(
            "UNRESOLVED_ARGUMENT",
            "The analyzer marked this argument reference unresolved.",
            argument.get("argument_id"),
        )
    raw_label = mention.get("normalized_form")
    if not isinstance(raw_label, str) or not raw_label.strip():
        raw_label = mention.get("surface_form")
    label = _label(raw_label)
    if label is None:
        return None, _issue(
            "EMPTY_ENTITY_LABEL",
            "The entity mention has no usable lexical label.",
            mention_id,
        )
    return label, None


def _resolve_role_label(
    argument: Mapping[str, Any],
    mentions: Mapping[str, Mapping[str, Any]],
) -> tuple[str | None, FormattingIssue | None]:
    """Resolve a qualifier or predicate-dependent role value without guessing."""
    value = argument.get("value")
    if isinstance(value, Mapping) and value.get("kind") == "ENTITY_MENTION":
        return _resolve_mention_label(argument, mentions)
    if isinstance(value, Mapping) and value.get("kind") == "LEXICAL_ITEM":
        raw = value.get("lemma") or value.get("surface_form")
        label = _label(raw)
        if label is not None:
            return label, None
    return None, _issue(
        "UNRESOLVED_ROLE_VALUE",
        "The optional CBit role value is not a resolved entity or lexical item.",
        argument.get("argument_id"),
    )


def _event_modifier(
    features: Any,
    event_id: Any,
) -> tuple[str | None, list[FormattingIssue]]:
    issues: list[FormattingIssue] = []
    if not isinstance(features, list):
        return None, [_issue("FEATURES_TYPE", "Predicate features must be an array.", event_id)]
    modifier = None
    for feature in features:
        if not isinstance(feature, Mapping):
            issues.append(_issue("FEATURE_TYPE", "Predicate feature must be an object.", event_id))
            continue
        name = feature.get("name")
        if not isinstance(name, str):
            issues.append(_issue("FEATURE_NAME", "Predicate feature has no name.", event_id))
            continue
        name = name.upper()
        value_status = feature.get("value_status")
        value = feature.get("value")
        if name not in _SUPPORTED_EVENT_FEATURES:
            issues.append(_issue(
                "UNSUPPORTED_EVENT_FEATURE",
                f"Event feature {name!r} is not represented by the current CBitInput contract.",
                event_id,
            ))
            continue
        if value_status != "KNOWN":
            issues.append(_issue(
                "UNKNOWN_EVENT_FEATURE",
                f"Event feature {name!r} is not known well enough to format.",
                event_id,
            ))
            continue
        if name == "TENSE":
            tense = str(value).strip().casefold()
            if tense == "past":
                modifier = "PAST"
            elif tense in {"fut", "future"}:
                modifier = "FUTURE"
            elif tense in {"pres", "present", "untensed", "none", ""}:
                pass
            else:
                issues.append(_issue(
                    "UNSUPPORTED_TENSE",
                    f"Tense value {value!r} has no current CBitInput mapping.",
                    event_id,
                ))
        elif _is_positive(value):
            aspect = "progressive" if name == "PROG" else "perfect"
            issues.append(_issue(
                "UNSUPPORTED_ASPECT",
                f"{aspect.title()} aspect is preserved in ELR but is not represented by CBitInput.",
                event_id,
            ))
        elif not _is_negative(value):
            issues.append(_issue(
                "UNKNOWN_ASPECT",
                f"Aspect feature {name!r} has an unrecognized value.",
                event_id,
            ))
    return modifier, issues


def format_sentence(
    sentence: Mapping[str, Any],
) -> tuple[InterpretationFormatting, ...]:
    """Format every supplied interpretation independently, without ranking or selection."""
    sentence_id = str(sentence.get("sentence_id", ""))
    interpretations = sentence.get("interpretations")
    if not isinstance(interpretations, list) or not interpretations:
        issue_value = _issue(
            "NO_INTERPRETATIONS",
            "The sentence has no analyzer interpretations to format.",
            sentence_id,
        )
        status = "FAILED" if sentence.get("analysis_status") == "FAILED" else "NEEDS_REVIEW"
        return (
            InterpretationFormatting(
                f"{sentence_id}.NO_INTERPRETATION",
                status,
                (),
                (issue_value,),
            ),
        )
    results = []
    for interpretation in interpretations:
        if not isinstance(interpretation, Mapping):
            results.append(InterpretationFormatting(
                sentence_id,
                "NEEDS_REVIEW",
                (),
                (_issue("INTERPRETATION_TYPE", "ELR interpretation must be an object.", sentence_id),),
            ))
        else:
            results.append(format_interpretation(interpretation))
    return tuple(results)


def format_interpretation(
    interpretation: Mapping[str, Any],
) -> InterpretationFormatting:
    """Format one ELR interpretation without selecting among alternatives.

    Only one-clause, one-event interpretations whose full relevant content maps
    to the current CBitInput contract are emitted. Unsupported material remains
    in ELR and causes NEEDS_REVIEW; no partial CBit is returned.
    """
    interpretation_id = str(interpretation.get("interpretation_id", ""))
    issues: list[FormattingIssue] = []

    if interpretation.get("analysis_status") != "COMPLETE":
        issues.append(_issue(
            "ANALYSIS_NOT_COMPLETE",
            "Only complete linguistic analyses can be formatted as complete CBit inputs.",
            interpretation_id,
        ))

    for field in ("relationships", "fragments", "features"):
        if interpretation.get(field):
            issues.append(_issue(
                "UNSUPPORTED_INTERPRETATION_STRUCTURE",
                f"Interpretation-level {field} are not represented by a single CBitInput.",
                interpretation_id,
            ))

    clauses = interpretation.get("clauses")
    if not isinstance(clauses, list) or len(clauses) != 1:
        issues.append(_issue(
            "CLAUSE_COUNT",
            "The current formatter requires exactly one clause per CBitInput.",
            interpretation_id,
        ))
        return InterpretationFormatting(interpretation_id, "NEEDS_REVIEW", (), tuple(issues))

    clause = clauses[0]
    if not isinstance(clause, Mapping):
        issues.append(_issue("CLAUSE_TYPE", "ELR clause must be an object.", interpretation_id))
        return InterpretationFormatting(interpretation_id, "NEEDS_REVIEW", (), tuple(issues))
    clause_id = clause.get("clause_id")
    if clause.get("analysis_status") != "COMPLETE":
        issues.append(_issue("CLAUSE_NOT_COMPLETE", "Clause analysis is not complete.", clause_id))
    if clause.get("interrogative_structure") is not None:
        issues.append(_issue(
            "UNSUPPORTED_INTERROGATIVE",
            "Question structure is preserved in ELR but is not represented by CBitInput.",
            clause_id,
        ))
    for field, code in (
        ("features", "UNSUPPORTED_CLAUSE_FEATURES"),
        ("ellipsis", "UNSUPPORTED_ELLIPSIS"),
        ("relationships", "UNSUPPORTED_CLAUSE_RELATIONSHIPS"),
    ):
        if clause.get(field):
            issues.append(_issue(
                code,
                f"Clause-level {field} are not represented by a single CBitInput.",
                clause_id,
            ))

    predicates = clause.get("predicates")
    if not isinstance(predicates, list):
        issues.append(_issue("PREDICATES_TYPE", "Clause predicates must be an array.", clause_id))
        return InterpretationFormatting(interpretation_id, "NEEDS_REVIEW", (), tuple(issues))

    event_predicates = [
        predicate for predicate in predicates
        if isinstance(predicate, Mapping) and predicate.get("analysis_category") == "EVENT"
    ]
    if len(event_predicates) != 1:
        issues.append(_issue(
            "EVENT_COUNT",
            "The current formatter requires exactly one explicitly classified event predicate.",
            clause_id,
        ))
        return InterpretationFormatting(interpretation_id, "NEEDS_REVIEW", (), tuple(issues))
    event = event_predicates[0]
    event_id = event.get("predicate_id")

    mentions_value = interpretation.get("entity_mentions", [])
    mentions = {
        mention["mention_id"]: mention
        for mention in mentions_value
        if isinstance(mention, Mapping) and isinstance(mention.get("mention_id"), str)
    } if isinstance(mentions_value, list) else {}

    mention_predicate_ids = {
        mention.get("source_predicate_id")
        for mention in mentions.values()
        if isinstance(mention.get("source_predicate_id"), str)
    }
    for predicate in predicates:
        if not isinstance(predicate, Mapping) or predicate.get("predicate_id") == event_id:
            continue
        category = predicate.get("analysis_category")
        predicate_id = predicate.get("predicate_id")
        if category == "ENTITY_ANCHOR" and predicate_id in mention_predicate_ids:
            continue
        identity = str(
            predicate.get("analyzer_lexical_identity", predicate.get("surface_form", ""))
        ).lower()
        if category == "GRAMMATICAL" and identity in _SAFE_GRAMMATICAL_PREDICATES:
            continue
        issues.append(_issue(
            "UNSUPPORTED_PREDICATE",
            "A non-event predicate carries information not represented by this CBitInput.",
            predicate_id,
        ))

    arguments = event.get("arguments")
    if not isinstance(arguments, list):
        issues.append(_issue("ARGUMENTS_TYPE", "Event arguments must be an array.", event_id))
        return InterpretationFormatting(interpretation_id, "NEEDS_REVIEW", (), tuple(issues))

    role_arguments: dict[str, Mapping[str, Any]] = {}
    qualifier_arguments: dict[str, Mapping[str, Any]] = {}
    predicate_arguments: list[tuple[str, Mapping[str, Any]]] = []
    for argument in arguments:
        if not isinstance(argument, Mapping):
            issues.append(_issue("ARGUMENT_TYPE", "Event argument must be an object.", event_id))
            continue
        role_record = argument.get("role")
        role = _name(role_record)
        namespace = role_record.get("namespace") if isinstance(role_record, Mapping) else None
        if not role:
            issues.append(_issue(
                "MISSING_SEMANTIC_ROLE",
                "Event argument has no normalized role.",
                argument.get("argument_id"),
            ))
            continue
        if role in {"SUBJECT", "OBJECT"}:
            if namespace != "ELR_CORE":
                issues.append(_issue(
                    "UNMAPPED_ANALYZER_ROLE",
                    f"{role} must be supplied as an explicit ELR semantic role, not inferred from analyzer position.",
                    argument.get("argument_id"),
                ))
            if role in role_arguments:
                issues.append(_issue("DUPLICATE_ARGUMENT_ROLE", f"More than one {role} argument.", event_id))
            role_arguments[role] = argument
        elif role in {"FREQUENCY", "PREVALENCE", "MODIFIER"}:
            if namespace != "ELR_CORE":
                issues.append(_issue(
                    "UNMAPPED_ANALYZER_ROLE",
                    f"{role} must be supplied as an explicit ELR semantic role.",
                    argument.get("argument_id"),
                ))
            if role in qualifier_arguments:
                issues.append(_issue("DUPLICATE_ARGUMENT_ROLE", f"More than one {role} qualifier.", event_id))
            qualifier_arguments[role] = argument
        elif role == "MODALITY":
            issues.append(_issue(
                "UNSUPPORTED_MODALITY",
                "Modality is preserved in ELR but is not represented by the current CBitInput contract.",
                argument.get("argument_id"),
            ))
        elif namespace == "ELR_CORE":
            predicate_arguments.append((role, argument))
        else:
            issues.append(_issue(
                "UNMAPPED_ANALYZER_ROLE",
                f"Analyzer position {role!r} has no reviewed semantic-role mapping.",
                argument.get("argument_id"),
            ))

    if len(predicate_arguments) > 1:
        issues.append(_issue(
            "TOO_MANY_PREDICATE_ROLES",
            "The current CBitInput supports at most one predicate-dependent argument role.",
            event_id,
        ))
    if set(role_arguments) != {"SUBJECT", "OBJECT"}:
        issues.append(_issue(
            "REQUIRED_ROLES",
            "A CBitInput requires exactly one explicitly mapped SUBJECT and OBJECT.",
            event_id,
        ))

    subject = object_label = None
    if "SUBJECT" in role_arguments:
        subject, problem = _resolve_mention_label(role_arguments["SUBJECT"], mentions)
        if problem:
            issues.append(problem)
    if "OBJECT" in role_arguments:
        object_label, problem = _resolve_mention_label(role_arguments["OBJECT"], mentions)
        if problem:
            issues.append(problem)

    extra_role = extra_value = None
    if predicate_arguments:
        extra_role, argument = predicate_arguments[0]
        extra_value, problem = _resolve_role_label(argument, mentions)
        if problem:
            issues.append(problem)

    frequency = prevalence = explicit_modifier = None
    for role, argument in qualifier_arguments.items():
        value, problem = _resolve_role_label(argument, mentions)
        if problem:
            issues.append(problem)
            continue
        if role == "FREQUENCY":
            try:
                frequency = FrequencyQualifier(value)
            except ValueError:
                issues.append(_issue(
                    "UNSUPPORTED_FREQUENCY",
                    f"Frequency value {value!r} is not supported.",
                    argument.get("argument_id"),
                ))
        elif role == "PREVALENCE":
            try:
                prevalence = PrevalenceQualifier(value)
            except ValueError:
                issues.append(_issue(
                    "UNSUPPORTED_PREVALENCE",
                    f"Prevalence value {value!r} is not supported.",
                    argument.get("argument_id"),
                ))
        else:
            explicit_modifier = value

    tense_modifier, feature_issues = _event_modifier(event.get("features", []), event_id)
    issues.extend(feature_issues)
    if explicit_modifier is not None and tense_modifier is not None:
        issues.append(_issue(
            "MODIFIER_COLLISION",
            "An explicit modifier and a tense modifier cannot both occupy the current CBitInput modifier field.",
            event_id,
        ))
    modifier = explicit_modifier or tense_modifier

    if issues:
        return InterpretationFormatting(interpretation_id, "NEEDS_REVIEW", (), tuple(issues))
    try:
        value = CBitInput(
            subject=subject or "",
            predicate=_label(event.get("lemma") or event.get("surface_form")) or "",
            object=object_label or "",
            extra_role=extra_role,
            extra_value=extra_value,
            modifier=modifier,
            frequency=frequency,
            prevalence=prevalence,
        )
    except (TypeError, ValueError) as error:
        issue_value = _issue("CBIT_INPUT_INVALID", str(error), event_id)
        return InterpretationFormatting(interpretation_id, "NEEDS_REVIEW", (), (issue_value,))
    return InterpretationFormatting(interpretation_id, "COMPLETE", (value,), ())


__all__ = [
    "FormattingIssue",
    "InterpretationFormatting",
    "format_interpretation",
    "format_sentence",
]
