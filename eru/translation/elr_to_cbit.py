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
class FormattedRelationship:
    """A validated linguistic link between two formatted event frames."""

    relationship_id: str
    relationship_type: str
    source_predicate_id: str
    target_predicate_id: str
    analyzer_reference: str | None = None
    source_record: Mapping[str, Any] | None = None
    source_clause_id: str | None = None
    target_clause_id: str | None = None


@dataclass(frozen=True)
class FormattingAccountingEntry:
    """Disposition of one extracted ELR record at the CBit formatting boundary."""

    path: str
    element_type: str
    object_id: str | None
    disposition: str
    reason: str
    issue_codes: tuple[str, ...] = ()


@dataclass(frozen=True)
class InterpretationFormatting:
    interpretation_id: str
    status: str
    cbit_inputs: tuple[CBitInput, ...]
    issues: tuple[FormattingIssue, ...]
    relationships: tuple[FormattedRelationship, ...] = ()
    event_predicate_ids: tuple[str, ...] = ()
    accounting: tuple[FormattingAccountingEntry, ...] = ()
    event_clause_ids: tuple[str, ...] = ()

@dataclass(frozen=True)
class SentenceFormatting:
    """Independent analysis and CBit-formatting outcomes for one sentence."""

    sentence_id: str
    analysis_status: str
    formatting_status: str
    interpretations: tuple[InterpretationFormatting, ...]
    issues: tuple[FormattingIssue, ...] = ()


@dataclass(frozen=True)
class DocumentFormatting:
    """Document-level translation report without merging sentence analyses."""

    document_id: str
    analysis_status: str
    formatting_status: str
    sentences: tuple[SentenceFormatting, ...]
    document_relationships: tuple[Any, ...] = ()
    accounting: tuple[FormattingAccountingEntry, ...] = ()
    issues: tuple[FormattingIssue, ...] = ()


_SAFE_GRAMMATICAL_PREDICATES = {
    "def_explicit_q", "proper_q", "_the_q", "the_q",
}
_SUPPORTED_EVENT_FEATURES = {"TENSE", "PROG", "PERF"}
# ERG's ordinary declarative/indicative values are grammatical defaults, not
# CBit content. They may be omitted from the draft only because ELR retains them.
# Non-default sentence force or mood changes the utterance's force/meaning and
# must remain a review condition until Reasoning has a matching input field.
_DEFAULT_ERG_EVENT_FEATURES = {"SF": "prop", "MOOD": "indicative"}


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
        if value_status != "KNOWN":
            issues.append(_issue(
                "UNKNOWN_EVENT_FEATURE",
                f"Event feature {name!r} is not known well enough to format.",
                event_id,
            ))
            continue
        if name in _DEFAULT_ERG_EVENT_FEATURES:
            expected = _DEFAULT_ERG_EVENT_FEATURES[name]
            actual = str(value).strip().casefold()
            if actual != expected:
                code = "UNSUPPORTED_SENTENCE_FORCE" if name == "SF" else "UNSUPPORTED_MOOD"
                description = "sentence force" if name == "SF" else "grammatical mood"
                issues.append(_issue(
                    code,
                    f"ERG {description} value {value!r} is not represented by the current CBitInput contract.",
                    event_id,
                ))
            # The recognized default is deliberately not transferred. Its
            # source feature remains visible in ELR and formatting accounting.
            continue
        if name not in _SUPPORTED_EVENT_FEATURES:
            issues.append(_issue(
                "UNSUPPORTED_EVENT_FEATURE",
                f"Event feature {name!r} is not represented by the current CBitInput contract.",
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


def _sentence_formatting_status(
    interpretations: tuple[InterpretationFormatting, ...],
) -> str:
    if interpretations and all(item.status == "COMPLETE" for item in interpretations):
        return "COMPLETE"
    if any(item.status == "COMPLETE" for item in interpretations):
        return "PARTIAL"
    return "UNREPRESENTABLE"


def _document_accounting(
    document: Mapping[str, Any],
    relationships: tuple[Any, ...],
) -> tuple[FormattingAccountingEntry, ...]:
    entries: list[FormattingAccountingEntry] = []

    def inventory(key: str, element_type: str, id_key: str) -> None:
        values = document.get(key)
        if not isinstance(values, list):
            return
        for index, record in enumerate(values):
            if isinstance(record, Mapping):
                raw_id = record.get(id_key)
                entries.append(FormattingAccountingEntry(
                    f"$.{key}[{index}]", element_type,
                    str(raw_id) if raw_id is not None else None,
                    "PRESERVED_IN_ELR",
                    "This document-level record remains in ELR and is not merged into sentence CBit drafts.",
                    (),
                ))

    inventory("paragraphs", "PARAGRAPH", "paragraph_id")
    inventory("document_blocks", "DOCUMENT_BLOCK", "block_id")
    sentences = document.get("sentences")
    if isinstance(sentences, list):
        for index, record in enumerate(sentences):
            if isinstance(record, Mapping):
                raw_id = record.get("sentence_id")
                entries.append(FormattingAccountingEntry(
                    f"$.sentences[{index}]", "SENTENCE",
                    str(raw_id) if raw_id is not None else None,
                    "PRESERVED_IN_ELR",
                    "The sentence remains an independently identifiable linguistic analysis unit.",
                    (),
                ))

    for index, relation in enumerate(relationships):
        if not isinstance(relation, Mapping):
            entries.append(FormattingAccountingEntry(
                f"$.document_relationships[{index}]", "DOCUMENT_RELATIONSHIP",
                None, "UNRESOLVED",
                "This document relationship is not a valid object and remains unformatted in ELR.",
                ("DOCUMENT_RELATIONSHIP_TYPE",),
            ))
        else:
            raw_id = relation.get("relationship_id")
            entries.append(FormattingAccountingEntry(
                f"$.document_relationships[{index}]", "DOCUMENT_RELATIONSHIP",
                str(raw_id) if raw_id is not None else None,
                "UNSUPPORTED",
                "Cross-sentence relationships are preserved in ELR but are not yet emitted as formatted CBit handoff relationships.",
                ("UNSUPPORTED_DOCUMENT_RELATIONSHIP",),
            ))

    metadata = document.get("analyzer_metadata")
    if isinstance(metadata, list):
        attempts = metadata
        attempts_path = "$.analyzer_metadata"
    elif isinstance(metadata, Mapping):
        attempts = metadata.get("analyzer_attempts")
        attempts_path = "$.analyzer_metadata.analyzer_attempts"
    else:
        attempts = None
        attempts_path = "$.analyzer_metadata"
    if isinstance(attempts, list):
        for index, attempt in enumerate(attempts):
            if isinstance(attempt, Mapping):
                raw_id = attempt.get("attempt_id") or attempt.get("analyzer_id")
                entries.append(FormattingAccountingEntry(
                    f"{attempts_path}[{index}]",
                    "ANALYZER_ATTEMPT",
                    str(raw_id) if raw_id is not None else None,
                    "PRESERVED_IN_ELR",
                    "Analyzer identity and outcome are provenance, not CBit content.",
                    (),
                ))
    return tuple(entries)


def format_document(document: Mapping[str, Any]) -> DocumentFormatting:
    """Format sentences independently and report document-level limitations.

    This does not merge sentence interpretations or resolve cross-sentence
    references. Document relationships remain available in the report and are
    explicitly marked unsupported until a cross-sentence handoff contract exists.
    """
    document_id = str(document.get("document_id", ""))
    issues: list[FormattingIssue] = []
    raw_sentences = document.get("sentences")
    if not isinstance(raw_sentences, list):
        issues.append(_issue(
            "SENTENCES_TYPE", "ELR document sentences must be an array.", document_id
        ))
        raw_sentences = []

    sentence_results: list[SentenceFormatting] = []
    for index, sentence in enumerate(raw_sentences):
        if not isinstance(sentence, Mapping):
            issue_value = _issue(
                "SENTENCE_TYPE", "ELR sentence must be an object.",
                f"{document_id}.sentences[{index}]",
            )
            sentence_results.append(SentenceFormatting(
                f"UNKNOWN_{index}", "UNKNOWN", "UNREPRESENTABLE", (), (issue_value,)
            ))
            issues.append(issue_value)
            continue

        sentence_id = str(sentence.get("sentence_id", f"UNKNOWN_{index}"))
        raw_status = sentence.get("analysis_status")
        analysis_status = (
            raw_status
            if isinstance(raw_status, str) and raw_status in {"COMPLETE", "PARTIAL", "FAILED"}
            else "UNKNOWN"
        )
        interpretations = format_sentence(sentence)
        sentence_issues = tuple(
            issue for interpretation in interpretations for issue in interpretation.issues
        )
        sentence_results.append(SentenceFormatting(
            sentence_id, analysis_status,
            _sentence_formatting_status(interpretations),
            interpretations, sentence_issues,
        ))

    analysis_values = [item.analysis_status for item in sentence_results]
    if analysis_values and all(value == "COMPLETE" for value in analysis_values):
        analysis_status = "COMPLETE"
    elif analysis_values and all(value == "FAILED" for value in analysis_values):
        analysis_status = "FAILED"
    elif analysis_values:
        analysis_status = "PARTIAL"
    else:
        analysis_status = "UNKNOWN"

    raw_relationships = document.get("document_relationships", [])
    if not isinstance(raw_relationships, list):
        issues.append(_issue(
            "DOCUMENT_RELATIONSHIPS_TYPE",
            "document_relationships must be an array.",
            document_id,
        ))
        raw_relationships = []
    document_relationships = tuple(raw_relationships)
    for index, relation in enumerate(document_relationships):
        if not isinstance(relation, Mapping):
            issues.append(_issue(
                "DOCUMENT_RELATIONSHIP_TYPE",
                "Each document relationship must be an object.",
                f"{document_id}.document_relationships[{index}]",
            ))

    statuses = [item.formatting_status for item in sentence_results]
    has_formatted_content = any(value in {"COMPLETE", "PARTIAL"} for value in statuses)
    has_document_limitations = bool(document_relationships) or any(
        issue.code == "DOCUMENT_RELATIONSHIPS_TYPE" for issue in issues
    )
    if sentence_results and all(value == "COMPLETE" for value in statuses) and not has_document_limitations:
        formatting_status = "COMPLETE"
    elif has_formatted_content:
        formatting_status = "PARTIAL"
    else:
        formatting_status = "UNREPRESENTABLE"

    for relation in document_relationships:
        if isinstance(relation, Mapping):
            issues.append(_issue(
                "UNSUPPORTED_DOCUMENT_RELATIONSHIP",
                "The cross-sentence relationship is retained in ELR but has no current CBit handoff representation.",
                relation.get("relationship_id"),
            ))

    return DocumentFormatting(
        document_id, analysis_status, formatting_status,
        tuple(sentence_results), document_relationships,
        _document_accounting(document, document_relationships), tuple(issues),
    )


def _format_single_event_interpretation(
    interpretation: Mapping[str, Any],
) -> InterpretationFormatting:
    """Format one ELR interpretation without selecting among alternatives.

    One event frame is formatted per call. Unsupported material remains in ELR
    and causes NEEDS_REVIEW; no partial CBit is returned.
    """
    interpretation_id = str(interpretation.get("interpretation_id", ""))
    issues: list[FormattingIssue] = []

    if interpretation.get("analysis_status") != "COMPLETE":
        issues.append(_issue(
            "ANALYSIS_NOT_COMPLETE",
            "Only complete linguistic analyses can be formatted as complete CBit inputs.",
            interpretation_id,
        ))

    for field in ("fragments", "features"):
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

    predicate_ids = {
        predicate.get("predicate_id")
        for predicate in predicates
        if isinstance(predicate, Mapping) and isinstance(predicate.get("predicate_id"), str)
    }
    scope_clause_ids = {clause_id} if isinstance(clause_id, str) else set()
    for owner, field_name, issue_code in (
        (interpretation, "relationships", "UNSUPPORTED_INTERPRETATION_STRUCTURE"),
        (clause, "relationships", "UNSUPPORTED_CLAUSE_RELATIONSHIPS"),
    ):
        scope_records = owner.get(field_name, [])
        if not isinstance(scope_records, list):
            if scope_records:
                issues.append(_issue(
                    issue_code,
                    f"{field_name} must be an array of explicitly supported scope-only records.",
                    clause_id,
                ))
            continue
        if any(
            not _is_scope_qeq_constraint(item, scope_clause_ids, predicate_ids)
            for item in scope_records
        ):
            issues.append(_issue(
                issue_code,
                f"{field_name} contains a relationship other than a validated scope-only qeq constraint.",
                clause_id,
            ))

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
    return InterpretationFormatting(
        interpretation_id,
        "COMPLETE",
        (value,),
        (),
        (),
        (str(event_id),) if event_id is not None else (),
    )


_SUPPORTED_EVENT_RELATIONSHIPS = {
    "CONDITION_RESULT",
    "CAUSES",
    "BEFORE",
    "EMBEDDED_EVENT_ARGUMENT",
}


def _relationship_name(value: Any) -> str | None:
    return _name(value)


def _is_scope_qeq_constraint(
    relation: Any,
    clause_ids: set[str],
    predicate_ids: set[str],
) -> bool:
    """Recognize only the adapter's explicitly limited, non-semantic scope record."""
    if not isinstance(relation, Mapping):
        return False
    type_record = relation.get("type")
    scope = relation.get("scope_constraint")
    endpoints = relation.get("endpoints")
    source = endpoints.get("source") if isinstance(endpoints, Mapping) else None
    target = endpoints.get("target") if isinstance(endpoints, Mapping) else None
    source_id = source.get("object_id") if isinstance(source, Mapping) else None
    target_id = target.get("object_id") if isinstance(target, Mapping) else None
    if not isinstance(type_record, Mapping) or not isinstance(scope, Mapping):
        return False
    if (
        type_record.get("name") != "SCOPE_QEQ"
        or type_record.get("namespace") != "ELR_LINGUISTIC"
        or relation.get("directionality") != "DIRECTED"
        or not isinstance(source, Mapping)
        or not isinstance(target, Mapping)
        or source.get("object_type") != "CLAUSE"
        or target.get("object_type") != "PREDICATE"
        or not isinstance(source_id, str)
        or not isinstance(target_id, str)
        or source_id not in clause_ids
        or target_id not in predicate_ids
        or not isinstance(relation.get("relationship_id"), str)
        or not relation.get("relationship_id")
        or str(scope.get("relation", "")).lower() != "qeq"
        or scope.get("interpretation") != "HANDLE_SCOPE_CONSTRAINT_ONLY"
        or not isinstance(scope.get("high_handle"), str)
        or not isinstance(scope.get("low_handle"), str)
    ):
        return False
    return True


def _format_interpretation_impl(
    interpretation: Mapping[str, Any],
) -> InterpretationFormatting:
    """Format supported event frames across flat clauses without merging them.

    Each CBitInput remains paired by position with its source predicate and clause
    IDs. Explicit supported predicate-to-predicate relationships may connect
    events across clauses. No clause relationship is inferred from source order.
    """
    interpretation_id = str(interpretation.get("interpretation_id", ""))
    clauses = interpretation.get("clauses")
    if not isinstance(clauses, list) or not clauses:
        return _format_single_event_interpretation(interpretation)

    clause_records: list[Mapping[str, Any]] = []
    seen_clause_ids: set[str] = set()
    for index, clause in enumerate(clauses):
        if not isinstance(clause, Mapping):
            return InterpretationFormatting(
                interpretation_id, "NEEDS_REVIEW", (),
                (_issue("CLAUSE_TYPE", "Every ELR clause must be an object.", f"{interpretation_id}.clauses[{index}]"),),
            )
        clause_id = clause.get("clause_id")
        if not isinstance(clause_id, str) or not clause_id:
            return InterpretationFormatting(
                interpretation_id, "NEEDS_REVIEW", (),
                (_issue("CLAUSE_ID", "Every clause requires a non-empty clause_id.", interpretation_id),),
            )
        if clause_id in seen_clause_ids:
            return InterpretationFormatting(
                interpretation_id, "NEEDS_REVIEW", (),
                (_issue("DUPLICATE_CLAUSE_ID", "Clause IDs must be unique within an interpretation.", clause_id),),
            )
        seen_clause_ids.add(clause_id)
        clause_records.append(clause)

    clause_by_event: dict[str, Mapping[str, Any]] = {}
    events: list[Mapping[str, Any]] = []
    for clause in clause_records:
        predicates = clause.get("predicates")
        if not isinstance(predicates, list):
            return InterpretationFormatting(
                interpretation_id, "NEEDS_REVIEW", (),
                (_issue("PREDICATES_TYPE", "Clause predicates must be an array.", clause.get("clause_id")),),
            )
        clause_events = [
            item for item in predicates
            if isinstance(item, Mapping) and item.get("analysis_category") == "EVENT"
        ]
        if not clause_events:
            return InterpretationFormatting(
                interpretation_id, "NEEDS_REVIEW", (),
                (_issue(
                    "CLAUSE_WITHOUT_EVENT",
                    "The current CBit formatter cannot emit a clause with no explicitly classified event frame.",
                    clause.get("clause_id"),
                ),),
            )
        for event in clause_events:
            event_id = event.get("predicate_id")
            if not isinstance(event_id, str) or not event_id:
                return InterpretationFormatting(
                    interpretation_id, "NEEDS_REVIEW", (),
                    (_issue("EVENT_ID", "Every formatted event requires a non-empty predicate_id.", clause.get("clause_id")),),
                )
            if event_id in clause_by_event:
                return InterpretationFormatting(
                    interpretation_id, "NEEDS_REVIEW", (),
                    (_issue("DUPLICATE_EVENT_ID", "Event predicate IDs must be unique within an interpretation.", event_id),),
                )
            clause_by_event[event_id] = clause
            events.append(event)

    if len(clause_records) == 1 and len(events) == 1:
        return _format_single_event_interpretation(interpretation)

    all_predicate_ids = {
        str(predicate.get("predicate_id"))
        for clause in clause_records
        for predicate in clause.get("predicates", [])
        if isinstance(predicate, Mapping) and isinstance(predicate.get("predicate_id"), str)
    }
    raw_relationships: list[Mapping[str, Any]] = []
    issues: list[FormattingIssue] = []
    for owner in (interpretation, *clause_records):
        value = owner.get("relationships", [])
        if not isinstance(value, list):
            if value is not None:
                issues.append(_issue(
                    "RELATIONSHIPS_TYPE",
                    "Relationships must be an array.",
                    owner.get("clause_id", interpretation_id),
                ))
            continue
        for relation_index, item in enumerate(value):
            if not isinstance(item, Mapping):
                issues.append(_issue(
                    "RELATIONSHIP_TYPE",
                    "Each relationship must be an object.",
                    f"{owner.get('clause_id', interpretation_id)}.relationships[{relation_index}]",
                ))
                continue
            if _relationship_name(item.get("type")) == "SCOPE_QEQ":
                if _is_scope_qeq_constraint(item, seen_clause_ids, all_predicate_ids):
                    continue
                issues.append(_issue(
                    "INVALID_SCOPE_QEQ_CONSTRAINT",
                    "A SCOPE_QEQ record must retain the adapter's explicit handle-only marker and grounded clause/predicate endpoints.",
                    item.get("relationship_id"),
                ))
                continue
            raw_relationships.append(item)

    for owner in (interpretation, *clause_records):
        if owner.get("relationship_groups"):
            issues.append(_issue(
                "UNSUPPORTED_RELATIONSHIP_GROUPS",
                "Multi-part relationship groups are preserved in ELR but are not yet represented by the CBit relationship handoff.",
                interpretation_id,
            ))
    if issues:
        return InterpretationFormatting(interpretation_id, "NEEDS_REVIEW", (), tuple(issues))

    event_ids = set(clause_by_event)
    formatted_relationships: list[FormattedRelationship] = []
    seen_relationship_ids: set[str] = set()
    for relation in raw_relationships:
        relation_id = relation.get("relationship_id")
        if isinstance(relation_id, str):
            if relation_id in seen_relationship_ids:
                issues.append(_issue(
                    "DUPLICATE_RELATIONSHIP_ID",
                    "A relationship may be declared only once in an interpretation.",
                    relation_id,
                ))
                continue
            seen_relationship_ids.add(relation_id)
        relation_type = _relationship_name(relation.get("type"))
        endpoints = relation.get("endpoints")
        source = endpoints.get("source") if isinstance(endpoints, Mapping) else None
        target = endpoints.get("target") if isinstance(endpoints, Mapping) else None
        source_id = source.get("object_id") if isinstance(source, Mapping) else None
        target_id = target.get("object_id") if isinstance(target, Mapping) else None
        if relation_type not in _SUPPORTED_EVENT_RELATIONSHIPS:
            issues.append(_issue(
                "UNSUPPORTED_RELATIONSHIP_TYPE",
                f"Relationship type {relation_type!r} is preserved in ELR but is not supported by the current event formatter.",
                relation_id,
            ))
            continue
        if (
            relation.get("directionality") != "DIRECTED"
            or not isinstance(source, Mapping)
            or not isinstance(target, Mapping)
            or source.get("object_type") != "PREDICATE"
            or target.get("object_type") != "PREDICATE"
            or source_id not in event_ids
            or target_id not in event_ids
            or source_id == target_id
        ):
            issues.append(_issue(
                "INVALID_EVENT_RELATIONSHIP_ENDPOINTS",
                "A supported event relationship must connect two distinct event predicates in this interpretation, including when they belong to different clauses.",
                relation_id,
            ))
            continue
        evidence = relation.get("evidence")
        analyzer_reference = None
        if isinstance(evidence, list) and evidence and isinstance(evidence[0], Mapping):
            raw_reference = evidence[0].get("analyzer_reference")
            analyzer_reference = raw_reference if isinstance(raw_reference, str) else None
        formatted_relationships.append(FormattedRelationship(
            relationship_id=str(relation_id or ""),
            relationship_type=relation_type,
            source_predicate_id=source_id,
            target_predicate_id=target_id,
            analyzer_reference=analyzer_reference,
            source_record=relation,
            source_clause_id=str(clause_by_event[source_id]["clause_id"]),
            target_clause_id=str(clause_by_event[target_id]["clause_id"]),
        ))

    formatted_inputs: list[CBitInput] = []
    formatted_event_ids: list[str] = []
    formatted_clause_ids: list[str] = []
    for event in events:
        event_id = str(event["predicate_id"])
        clause = clause_by_event[event_id]
        predicates = clause.get("predicates", [])
        event_copy = dict(event)
        event_arguments = event.get("arguments")
        if isinstance(event_arguments, list):
            retained_arguments = []
            for argument in event_arguments:
                role_record = argument.get("role") if isinstance(argument, Mapping) else None
                role_name = _name(role_record)
                namespace = role_record.get("namespace") if isinstance(role_record, Mapping) else None
                represented_by_link = any(
                    relation.relationship_type == "EMBEDDED_EVENT_ARGUMENT"
                    and relation.source_predicate_id == event_id
                    and relation.relationship_id.endswith(f".EMBED{role_name}")
                    for relation in formatted_relationships
                )
                if namespace == "ACE_ERG" and represented_by_link:
                    continue
                retained_arguments.append(argument)
            event_copy["arguments"] = retained_arguments

        represented_operator_ids = {
            relation.relationship_id.rsplit(".", 1)[0]
            for relation in formatted_relationships
            if relation.relationship_type in {"CONDITION_RESULT", "CAUSES", "BEFORE"}
        }
        clause_copy = dict(clause)
        clause_copy["predicates"] = [
            event_copy if item is event else item
            for item in predicates
            if not (
                isinstance(item, Mapping)
                and (
                    (item.get("analysis_category") == "EVENT" and item is not event)
                    or (
                        item.get("analysis_category") == "OTHER"
                        and item.get("predicate_id") in represented_operator_ids
                    )
                )
            )
        ]
        clause_copy["relationships"] = []
        interpretation_copy = dict(interpretation)
        interpretation_copy["clauses"] = [clause_copy]
        interpretation_copy["relationships"] = []
        interpretation_copy["relationship_groups"] = []
        result = _format_single_event_interpretation(interpretation_copy)
        issues.extend(result.issues)
        if result.status != "COMPLETE":
            continue
        formatted_inputs.extend(result.cbit_inputs)
        formatted_event_ids.extend(result.event_predicate_ids)
        formatted_clause_ids.extend([str(clause["clause_id"])] * len(result.cbit_inputs))

    if issues or len(formatted_inputs) != len(events):
        if len(formatted_inputs) != len(events) and not issues:
            issues.append(_issue(
                "EVENT_FORMAT_COUNT",
                "Not every event frame produced a CBitInput.",
                interpretation_id,
            ))
        return InterpretationFormatting(interpretation_id, "NEEDS_REVIEW", (), tuple(issues))

    return InterpretationFormatting(
        interpretation_id, "COMPLETE", tuple(formatted_inputs), (),
        tuple(formatted_relationships), tuple(formatted_event_ids), (),
        tuple(formatted_clause_ids),
    )


def _accounting_disposition(
    object_id: Any,
    issues: tuple[FormattingIssue, ...],
) -> tuple[str, tuple[str, ...]]:
    matching = tuple(
        issue.code for issue in issues
        if object_id is not None and issue.object_id == str(object_id)
    )
    if not matching:
        return "PRESERVED_IN_ELR", ()
    unresolved_prefixes = (
        "UNRESOLVED", "UNKNOWN", "MISSING", "INVALID", "DUPLICATE",
        "REQUIRED", "ARGUMENT_NOT_ENTITY", "EMPTY", "CLAUSE_COUNT",
        "EVENT_COUNT",
    )
    disposition = (
        "UNRESOLVED"
        if any(code.startswith(unresolved_prefixes) for code in matching)
        else "UNSUPPORTED"
    )
    return disposition, matching


def _build_formatting_accounting(
    interpretation: Mapping[str, Any],
    result: InterpretationFormatting,
) -> tuple[FormattingAccountingEntry, ...]:
    """Inventory known ELR records without interpreting unknown extensions."""
    entries: list[FormattingAccountingEntry] = []
    formatted_events = set(result.event_predicate_ids) if result.status == "COMPLETE" else set()
    formatted_relationships = {
        item.relationship_id for item in result.relationships
    }
    used_mentions: set[str] = set()
    clauses_value = interpretation.get("clauses")
    mentions_value = interpretation.get("entity_mentions")
    if not isinstance(mentions_value, list):
        mentions_value = []
    if isinstance(clauses_value, list):
        for clause in clauses_value:
            if not isinstance(clause, Mapping):
                continue
            predicates_value = clause.get("predicates")
            if not isinstance(predicates_value, list):
                continue
            for predicate in predicates_value:
                if not isinstance(predicate, Mapping) or predicate.get("predicate_id") not in formatted_events:
                    continue
                arguments_value = predicate.get("arguments")
                if not isinstance(arguments_value, list):
                    continue
                for argument in arguments_value:
                    if not isinstance(argument, Mapping):
                        continue
                    value = argument.get("value")
                    if isinstance(value, Mapping) and value.get("kind") == "ENTITY_MENTION":
                        mention_id = value.get("mention_id")
                        if isinstance(mention_id, str):
                            used_mentions.add(mention_id)

    def add(
        path: str,
        element_type: str,
        record: Any,
        *,
        owner_event_id: str | None = None,
    ) -> None:
        if not isinstance(record, Mapping):
            return
        raw_id = next(
            (record.get(key) for key in (
                "interpretation_id", "clause_id", "fragment_id", "predicate_id",
                "argument_id", "feature_id", "mention_id", "relationship_id",
                "ellipsis_id",
            ) if record.get(key) is not None),
            None,
        )
        object_id = str(raw_id) if raw_id is not None else None
        issue_disposition, issue_codes = _accounting_disposition(object_id, result.issues)
        if element_type == "FEATURE" and owner_event_id is not None and not issue_codes:
            feature_name = str(record.get("name", "")).upper()
            owner_issues = [
                issue for issue in result.issues
                if issue.object_id == owner_event_id
            ]
            feature_issues = []
            for issue in owner_issues:
                if issue.code in {"UNSUPPORTED_TENSE", "UNKNOWN_EVENT_FEATURE"} and feature_name == "TENSE":
                    feature_issues.append(issue.code)
                elif issue.code in {"UNSUPPORTED_ASPECT", "UNKNOWN_ASPECT"} and feature_name in {"PROG", "PERF", "ASPECT"}:
                    feature_issues.append(issue.code)
                elif issue.code == "UNSUPPORTED_EVENT_FEATURE" and feature_name in issue.message.upper():
                    feature_issues.append(issue.code)
                elif issue.code == "UNSUPPORTED_SENTENCE_FORCE" and feature_name == "SF":
                    feature_issues.append(issue.code)
                elif issue.code == "UNSUPPORTED_MOOD" and feature_name == "MOOD":
                    feature_issues.append(issue.code)
                elif issue.code == "UNSUPPORTED_SENTENCE_FORCE" and feature_name == "SF":
                    feature_issues.append(issue.code)
                elif issue.code == "UNSUPPORTED_MOOD" and feature_name == "MOOD":
                    feature_issues.append(issue.code)
            if feature_issues:
                issue_codes = tuple(dict.fromkeys(feature_issues))
                issue_disposition = "UNSUPPORTED"
        disposition = issue_disposition
        reason = "This record remains available in the source ELR."
        if element_type == "PREDICATE":
            if object_id in formatted_events:
                disposition = "FORMATTED"
                reason = "This event frame produced a CBitInput draft."
            elif any(
                rel_id.startswith(f"{object_id}.")
                for rel_id in formatted_relationships
            ):
                disposition = "REPRESENTED_AS_RELATIONSHIP"
                reason = "This operator predicate is accounted for by an explicit formatted relationship."
            elif object_id in {
                mention.get("source_predicate_id")
                for mention in mentions_value
                if isinstance(mention, Mapping)
            } and any(
                mention.get("mention_id") in used_mentions
                and mention.get("source_predicate_id") == object_id
                for mention in mentions_value
                if isinstance(mention, Mapping)
            ):
                disposition = "FORMATTED"
                reason = "This entity anchor supplies a mention used by a CBitInput argument."
        elif element_type == "FEATURE" and owner_event_id in formatted_events and not issue_codes and str(record.get("name", "")).upper() in _DEFAULT_ERG_EVENT_FEATURES:
            disposition = "PRESERVED_IN_ELR"
            reason = (
                "This recognized default ERG grammatical feature is intentionally "
                "not transferred to CBitInput; its original value remains in ELR."
            )
        elif element_type in {"ARGUMENT", "FEATURE"} and owner_event_id in formatted_events:
            disposition = "FORMATTED"
            reason = (
                "This argument or feature was mapped or explicitly accounted for "
                "while formatting its event frame."
            )
            role = record.get("role")
            role_name = _name(role)
            namespace = role.get("namespace") if isinstance(role, Mapping) else None
            if (
                element_type == "ARGUMENT"
                and namespace == "ACE_ERG"
                and any(
                    item.relationship_type == "EMBEDDED_EVENT_ARGUMENT"
                    and item.source_predicate_id == owner_event_id
                    and item.relationship_id.endswith(f".EMBED{role_name}")
                    for item in result.relationships
                )
            ):
                disposition = "REPRESENTED_AS_RELATIONSHIP"
                reason = "This event-valued argument is accounted for by an explicit embedded-event relationship."
        elif element_type == "ENTITY_MENTION":
            if object_id in used_mentions:
                disposition = "FORMATTED"
                reason = "This mention supplies an entity label used by a CBitInput argument."
            elif record.get("reference_status") != "RESOLVED":
                disposition = "UNRESOLVED"
                issue_codes = issue_codes or ("UNRESOLVED_ENTITY_REFERENCE",)
                reason = "This mention has no resolved reference and was not used in a CBitInput."
        elif element_type == "RELATIONSHIP":
            if object_id in formatted_relationships:
                disposition = "REPRESENTED_AS_RELATIONSHIP"
                reason = "This explicit ELR relationship was retained in the formatted handoff."
        if issue_codes:
            reason = "A formatting issue is attached to this record: " + ", ".join(issue_codes)
        entries.append(FormattingAccountingEntry(
            path, element_type, object_id, disposition, reason, issue_codes
        ))

    def visit_record(
        record: Any,
        path: str,
        element_type: str,
        *,
        owner_event_id: str | None = None,
    ) -> None:
        if not isinstance(record, Mapping):
            return
        current_owner = owner_event_id
        if element_type == "PREDICATE" and record.get("analysis_category") == "EVENT":
            candidate = record.get("predicate_id")
            current_owner = candidate if isinstance(candidate, str) else None
        add(path, element_type, record, owner_event_id=owner_event_id)
        nested_arrays = (
            ("predicates", "PREDICATE"),
            ("arguments", "ARGUMENT"),
            ("features", "FEATURE"),
            ("entity_mentions", "ENTITY_MENTION"),
            ("relationships", "RELATIONSHIP"),
            ("ellipsis", "ELLIPSIS"),
            ("fragments", "FRAGMENT"),
        )
        for key, child_type in nested_arrays:
            children = record.get(key)
            if isinstance(children, list):
                for index, child in enumerate(children):
                    visit_record(
                        child, f"{path}.{key}[{index}]", child_type,
                        owner_event_id=current_owner,
                    )

    visit_record(interpretation, "$", "INTERPRETATION")
    clauses = interpretation.get("clauses")
    if isinstance(clauses, list):
        for index, clause in enumerate(clauses):
            visit_record(clause, f"$.clauses[{index}]", "CLAUSE")
            if isinstance(clause, Mapping) and clause.get("interrogative_structure") is not None:
                entries.append(FormattingAccountingEntry(
                    f"$.clauses[{index}].interrogative_structure",
                    "INTERROGATIVE_STRUCTURE",
                    str(clause.get("clause_id")) if clause.get("clause_id") is not None else None,
                    "UNSUPPORTED",
                    "Question structure is preserved in ELR and is not emitted as a declarative CBitInput.",
                    ("UNSUPPORTED_INTERROGATIVE",),
                ))
    return tuple(entries)


def format_interpretation(
    interpretation: Mapping[str, Any],
) -> InterpretationFormatting:
    """Format ELR and attach an auditable disposition for each known ELR record."""
    result = _format_interpretation_impl(interpretation)
    event_clause_ids = result.event_clause_ids
    if result.status == "COMPLETE" and result.event_predicate_ids and not event_clause_ids:
        clauses = interpretation.get("clauses")
        clause_by_event = {}
        if isinstance(clauses, list):
            for clause in clauses:
                if not isinstance(clause, Mapping):
                    continue
                predicates = clause.get("predicates")
                if not isinstance(predicates, list):
                    continue
                for predicate in predicates:
                    if isinstance(predicate, Mapping):
                        predicate_id = predicate.get("predicate_id")
                        if isinstance(predicate_id, str):
                            clause_by_event[predicate_id] = str(clause.get("clause_id", ""))
        event_clause_ids = tuple(
            clause_by_event.get(event_id, "") for event_id in result.event_predicate_ids
        )
    return InterpretationFormatting(
        interpretation_id=result.interpretation_id,
        status=result.status,
        cbit_inputs=result.cbit_inputs,
        issues=result.issues,
        relationships=result.relationships,
        event_predicate_ids=result.event_predicate_ids,
        accounting=_build_formatting_accounting(interpretation, result),
        event_clause_ids=event_clause_ids,
    )


__all__ = [
    "FormattingIssue",
    "FormattingAccountingEntry",
    "FormattedRelationship",
    "InterpretationFormatting",
    "SentenceFormatting",
    "DocumentFormatting",
    "format_interpretation",
    "format_sentence",
    "format_document",
]
