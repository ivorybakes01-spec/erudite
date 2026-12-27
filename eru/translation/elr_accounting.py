"""Loss-preserving accounting for ELR records at the CBit boundary.

The audit inventories normalized ELR records and explicitly declared analysis
coverage. It never interprets analyzer-specific values or changes formatting
status; it explains where each piece of information remains.
"""
from __future__ import annotations

from typing import Any, Mapping


_ID_KEYS = (
    "interpretation_id", "clause_id", "fragment_id", "predicate_id",
    "component_id", "argument_id", "feature_id", "mention_id",
    "relationship_id", "relationship_group_id", "ellipsis_id",
    "lexical_item_id", "block_id", "paragraph_id", "sentence_id",
    "attempt_id", "analyzer_id", "diagnostic_id", "binding_id", "scope_reading_id",
)



def _object_id(record: Mapping[str, Any]) -> str | None:
    for key in _ID_KEYS:
        value = record.get(key)
        if value is not None:
            return str(value)
    return None


def _issue_codes(object_id: str | None, issues: tuple[Any, ...]) -> tuple[str, ...]:
    if object_id is None:
        return ()
    return tuple(dict.fromkeys(
        issue.code for issue in issues
        if getattr(issue, "object_id", None) == object_id
    ))


def _issue_disposition(codes: tuple[str, ...]) -> str:
    if not codes:
        return "PRESERVED_IN_ELR"
    unresolved_prefixes = (
        "UNRESOLVED", "UNKNOWN", "MISSING", "INVALID", "DUPLICATE",
        "REQUIRED", "ARGUMENT_NOT_ENTITY", "EMPTY", "CLAUSE_COUNT",
        "EVENT_COUNT",
    )
    return (
        "UNRESOLVED"
        if any(code.startswith(unresolved_prefixes) for code in codes)
        else "UNSUPPORTED"
    )


def build_interpretation_accounting(
    interpretation: Mapping[str, Any],
    result: Any,
) -> tuple[dict[str, Any], ...]:
    """Return a unique-path inventory of normalized ELR information."""
    issues = tuple(getattr(result, "issues", ()))
    formatted_events = (
        set(getattr(result, "event_predicate_ids", ()))
        if getattr(result, "status", None) == "COMPLETE" else set()
    )
    formatted_relationships = {
        item.relationship_id for item in getattr(result, "relationships", ())
    }
    mentions_value = interpretation.get("entity_mentions")
    mentions = mentions_value if isinstance(mentions_value, list) else []
    used_mentions: set[str] = set()

    clauses = interpretation.get("clauses")
    if isinstance(clauses, list):
        for clause in clauses:
            if not isinstance(clause, Mapping):
                continue
            predicates = clause.get("predicates")
            if not isinstance(predicates, list):
                continue
            for predicate in predicates:
                if not isinstance(predicate, Mapping):
                    continue
                if predicate.get("predicate_id") not in formatted_events:
                    continue
                arguments = predicate.get("arguments")
                if not isinstance(arguments, list):
                    continue
                for argument in arguments:
                    if not isinstance(argument, Mapping):
                        continue
                    value = argument.get("value")
                    if isinstance(value, Mapping) and value.get("kind") == "ENTITY_MENTION":
                        mention_id = value.get("mention_id")
                        if isinstance(mention_id, str):
                            used_mentions.add(mention_id)

    entries: list[dict[str, Any]] = []
    seen_paths: set[str] = set()

    def add(
        path: str,
        element_type: str,
        record: Any,
        *,
        owner_event_id: str | None = None,
    ) -> None:
        if path in seen_paths:
            return
        seen_paths.add(path)
        mapping = record if isinstance(record, Mapping) else {}
        object_id = _object_id(mapping)
        codes = _issue_codes(object_id, issues)
        disposition = _issue_disposition(codes)
        reason = "The record remains available in the source ELR."

        if mapping.get("extraction_status") == "UNAVAILABLE":
            disposition = "NOT_PROVIDED_BY_ANALYSIS"
            codes = codes or ("EXTRACTION_UNAVAILABLE",)
            reason = "The ELR explicitly records that this information was unavailable from the analysis."
        elif element_type == "ANALYSIS_COVERAGE":
            status = str(mapping.get("status", "")).upper()
            if status in {"NOT_PROVIDED", "UNAVAILABLE"}:
                disposition = "NOT_PROVIDED_BY_ANALYSIS"
                reason = str(mapping.get("reason") or "The analysis path declares this dimension unavailable.")
            elif status in {"PARTIAL", "PARTIALLY_AVAILABLE"}:
                disposition = "PARTIALLY_AVAILABLE_FROM_ANALYSIS"
                reason = str(mapping.get("reason") or "The analysis path declares partial coverage for this dimension.")
            elif status in {"AVAILABLE", "PROVIDED"}:
                disposition = "AVAILABLE_FROM_ANALYSIS"
                reason = str(mapping.get("reason") or "The analysis path declares this dimension available.")
        elif element_type == "PREDICATE":
            if object_id in formatted_events:
                disposition = "FORMATTED"
                reason = "This event frame produced a CBitInput draft."
            elif any(rel_id.startswith(f"{object_id}.") for rel_id in formatted_relationships):
                disposition = "REPRESENTED_AS_RELATIONSHIP"
                reason = "This operator predicate is accounted for by an explicit formatted relationship."
            elif any(
                mention.get("source_predicate_id") == object_id
                and mention.get("mention_id") in used_mentions
                for mention in mentions if isinstance(mention, Mapping)
            ):
                disposition = "FORMATTED"
                reason = "This entity anchor supplies a mention used by a CBitInput argument."
        elif element_type == "ARGUMENT" and owner_event_id in formatted_events:
            disposition = "FORMATTED"
            reason = "This argument was mapped or explicitly accounted for while formatting its event frame."
            role = mapping.get("role")
            role_name = role.get("name") if isinstance(role, Mapping) else None
            namespace = role.get("namespace") if isinstance(role, Mapping) else None
            if namespace == "ACE_ERG" and any(
                item.relationship_type == "EMBEDDED_EVENT_ARGUMENT"
                and item.source_predicate_id == owner_event_id
                and item.relationship_id.endswith(f".EMBED{role_name}")
                for item in getattr(result, "relationships", ())
            ):
                disposition = "REPRESENTED_AS_RELATIONSHIP"
                reason = "This event-valued argument is represented by an explicit embedded-event relationship."
        elif element_type == "FEATURE":
            feature_name = str(mapping.get("name", "")).upper()
            owner_issues = tuple(
                issue for issue in issues
                if owner_event_id is not None
                and getattr(issue, "object_id", None) == owner_event_id
            )
            feature_codes = []
            for issue in owner_issues:
                code = issue.code
                if code in {"UNSUPPORTED_TENSE", "UNKNOWN_EVENT_FEATURE"} and feature_name == "TENSE":
                    feature_codes.append(code)
                elif code in {"UNSUPPORTED_ASPECT", "UNKNOWN_ASPECT"} and feature_name in {"PROG", "PERF", "ASPECT"}:
                    feature_codes.append(code)
                elif code == "UNSUPPORTED_EVENT_FEATURE" and feature_name in issue.message.upper():
                    feature_codes.append(code)
                elif code == "UNSUPPORTED_SENTENCE_FORCE" and feature_name == "SF":
                    feature_codes.append(code)
                elif code == "UNSUPPORTED_MOOD" and feature_name == "MOOD":
                    feature_codes.append(code)
            if feature_codes:
                codes = tuple(dict.fromkeys(feature_codes))
                disposition = "UNSUPPORTED"
                reason = "This grammatical feature is retained in ELR but is not represented by the current CBitInput contract."
            elif owner_event_id in formatted_events and feature_name in {"SF", "MOOD"}:
                disposition = "PRESERVED_IN_ELR"
                reason = "This recognized default grammatical feature is intentionally not transferred to CBitInput."
            elif owner_event_id in formatted_events:
                disposition = "FORMATTED"
                reason = "This feature was explicitly considered while formatting its owning event frame."
        elif element_type == "FRAGMENT":
            disposition = "UNSUPPORTED"
            codes = codes or ("UNSUPPORTED_FRAGMENT",)
            reason = "Fragment content is preserved in ELR but is not emitted as a CBitInput by the current formatter."
        elif element_type == "ELLIPSIS":
            disposition = "UNSUPPORTED"
            codes = codes or ("UNSUPPORTED_ELLIPSIS",)
            reason = "Ellipsis structure is preserved in ELR but has no current CBitInput representation."
        elif element_type == "INTERROGATIVE_STRUCTURE":
            disposition = "UNSUPPORTED"
            codes = codes or ("UNSUPPORTED_INTERROGATIVE",)
            reason = "Interrogative structure is preserved in ELR but is not emitted as a declarative CBitInput."
        elif element_type == "ENTITY_MENTION":
            if object_id in used_mentions:
                disposition = "FORMATTED"
                reason = "This mention supplies an entity label used by a CBitInput argument."
            elif mapping.get("reference_status") == "UNRESOLVED":
                disposition = "UNRESOLVED"
                codes = codes or ("UNRESOLVED_ENTITY_REFERENCE",)
                reason = "This mention has no resolved reference and was not used in a CBitInput."
        elif element_type == "RELATIONSHIP":
            if object_id in formatted_relationships:
                disposition = "REPRESENTED_AS_RELATIONSHIP"
                reason = "This explicit ELR relationship is retained in the formatted handoff."
        elif element_type == "RELATIONSHIP_GROUP":
            disposition = "UNSUPPORTED"
            codes = codes or ("UNSUPPORTED_RELATIONSHIP_GROUP",)
            reason = "Relationship groups remain in ELR but are not yet represented by the current CBit relationship handoff."
        elif element_type == "QUANTIFIER_BINDING":
            if mapping.get("binding_status") != "IDENTIFIED":
                disposition = "UNRESOLVED"
                codes = codes or ("UNRESOLVED_QUANTIFIER_BINDING",)
                reason = "The quantifier's bound variable did not resolve to a predicate record in this MRS."
            else:
                disposition = "PRESERVED_IN_ELR"
                reason = "The MRS variable binding is recorded, but quantifier meaning and a complete scope reading are not inferred."

        if codes and element_type != "ANALYSIS_COVERAGE":
            reason = "A formatting issue is attached to this record: " + ", ".join(codes)
        entries.append({
            "path": path,
            "element_type": element_type,
            "object_id": object_id,
            "disposition": disposition,
            "reason": reason,
            "issue_codes": codes,
        })

    def add_spans(record: Mapping[str, Any], path: str) -> None:
        span = record.get("source_span")
        if isinstance(span, Mapping):
            add(path + ".source_span", "SOURCE_SPAN", span)
        spans = record.get("source_spans")
        if isinstance(spans, list):
            for index, item in enumerate(spans):
                if isinstance(item, Mapping):
                    add(f"{path}.source_spans[{index}]", "SOURCE_SPAN", item)

    def walk(record: Any, path: str, element_type: str, owner_event_id: str | None = None) -> None:
        if not isinstance(record, Mapping):
            return
        current_owner = owner_event_id
        if element_type == "PREDICATE" and record.get("analysis_category") == "EVENT":
            candidate = record.get("predicate_id")
            current_owner = candidate if isinstance(candidate, str) else None
        add(path, element_type, record, owner_event_id=owner_event_id)
        add_spans(record, path)

        if element_type == "PREDICATE":
            for key, child_type in (
                ("components", "PREDICATE_COMPONENT"),
                ("arguments", "ARGUMENT"),
                ("features", "FEATURE"),
                ("provenance", "PROVENANCE"),
            ):
                values = record.get(key)
                if isinstance(values, list):
                    for index, child in enumerate(values):
                        walk(child, f"{path}.{key}[{index}]", child_type, current_owner)
        elif element_type == "ARGUMENT":
            for key, child_type in (
                ("features", "FEATURE"),
                ("provenance", "PROVENANCE"),
            ):
                values = record.get(key)
                if isinstance(values, list):
                    for index, child in enumerate(values):
                        walk(child, f"{path}.{key}[{index}]", child_type, owner_event_id)
            for key, child_type in (
                ("role", "TYPED_ROLE"),
                ("grammatical_role", "TYPED_ROLE"),
                ("value", "ARGUMENT_VALUE"),
            ):
                child = record.get(key)
                if isinstance(child, Mapping):
                    walk(child, f"{path}.{key}", child_type, owner_event_id)
        elif element_type in {"CLAUSE", "FRAGMENT"}:
            for key, child_type in (
                ("predicates", "PREDICATE"),
                ("entity_mentions", "ENTITY_MENTION"),
                ("features", "FEATURE"),
                ("relationships", "RELATIONSHIP"),
                ("ellipsis", "ELLIPSIS"),
            ):
                values = record.get(key)
                if isinstance(values, list):
                    for index, child in enumerate(values):
                        actual_type = child_type
                        if key == "relationships" and isinstance(child, Mapping) and "relationship_group_id" in child:
                            actual_type = "RELATIONSHIP_GROUP"
                        walk(child, f"{path}.{key}[{index}]", actual_type, owner_event_id)
            for key, child_type in (
                ("clause_type", "TYPED_VALUE"),
                ("fragment_type", "TYPED_VALUE"),
                ("interrogative_structure", "INTERROGATIVE_STRUCTURE"),
            ):
                child = record.get(key)
                if isinstance(child, Mapping):
                    walk(child, f"{path}.{key}", child_type, owner_event_id)
        elif element_type == "INTERPRETATION":
            for key, child_type in (
                ("clauses", "CLAUSE"),
                ("entity_mentions", "ENTITY_MENTION"),
                ("relationships", "RELATIONSHIP"),
                ("fragments", "FRAGMENT"),
                ("features", "FEATURE"),
                ("lexical_items", "LEXICAL_ITEM"),
                ("diagnostics", "DIAGNOSTIC"),
                ("provenance", "PROVENANCE"),
                ("analysis_coverage", "ANALYSIS_COVERAGE"),
                ("quantifier_bindings", "QUANTIFIER_BINDING"),
                ("scope_readings", "SCOPE_READING"),
            ):
                values = record.get(key)
                if isinstance(values, list):
                    for index, child in enumerate(values):
                        actual_type = child_type
                        if key == "relationships" and isinstance(child, Mapping) and "relationship_group_id" in child:
                            actual_type = "RELATIONSHIP_GROUP"
                        walk(child, f"{path}.{key}[{index}]", actual_type, None)
            scope_resolution = record.get("scope_resolution")
            if isinstance(scope_resolution, Mapping):
                walk(scope_resolution, path + ".scope_resolution", "SCOPE_RESOLUTION")
            preference = record.get("parser_preference")
            if isinstance(preference, Mapping):
                walk(preference, path + ".parser_preference", "PARSER_PREFERENCE")
            extensions = record.get("analyzer_extensions")
            if isinstance(extensions, Mapping):
                for namespace, extension in extensions.items():
                    ext_path = f"{path}.analyzer_extensions.{namespace}"
                    add(ext_path, "ANALYZER_EXTENSION", extension)
                    if isinstance(extension, Mapping):
                        for key, child_type in (
                            ("predications", "ANALYZER_PREDICATION"),
                            ("handle_constraints", "ANALYZER_HANDLE_CONSTRAINT"),
                        ):
                            values = extension.get(key)
                            if isinstance(values, list):
                                for index, child in enumerate(values):
                                    add(f"{ext_path}.{key}[{index}]", child_type, child)
        elif element_type == "ENTITY_MENTION":
            for key, child_type in (("features", "FEATURE"), ("provenance", "PROVENANCE")):
                values = record.get(key)
                if isinstance(values, list):
                    for index, child in enumerate(values):
                        walk(child, f"{path}.{key}[{index}]", child_type, owner_event_id)
        elif element_type == "RELATIONSHIP":
            for key, child_type in (
                ("type", "TYPED_VALUE"),
                ("endpoints", "RELATIONSHIP_ENDPOINTS"),
                ("evidence", "EVIDENCE"),
                ("provenance", "PROVENANCE"),
            ):
                child = record.get(key)
                if isinstance(child, list):
                    for index, item in enumerate(child):
                        walk(item, f"{path}.{key}[{index}]", child_type)
                elif isinstance(child, Mapping):
                    walk(child, f"{path}.{key}", child_type)
        elif element_type == "RELATIONSHIP_GROUP":
            for key, child_type in (
                ("type", "TYPED_VALUE"),
                ("members", "OBJECT_REFERENCE"),
                ("evidence", "EVIDENCE"),
                ("provenance", "PROVENANCE"),
            ):
                values = record.get(key)
                if isinstance(values, list):
                    for index, child in enumerate(values):
                        walk(child, f"{path}.{key}[{index}]", child_type)
        elif element_type == "QUANTIFIER_BINDING":
            provenance = record.get("provenance")
            if isinstance(provenance, list):
                for index, child in enumerate(provenance):
                    walk(child, f"{path}.provenance[{index}]", "PROVENANCE")
        elif element_type == "LEXICAL_ITEM":
            pos = record.get("part_of_speech")
            if isinstance(pos, Mapping):
                walk(pos, path + ".part_of_speech", "TYPED_VALUE")
            provenance = record.get("provenance")
            if isinstance(provenance, list):
                for index, child in enumerate(provenance):
                    walk(child, f"{path}.provenance[{index}]", "PROVENANCE")
        elif element_type == "ELLIPSIS":
            for key, child_type in (
                ("omitted_slot", "TYPED_VALUE"),
                ("licensing_reference", "OBJECT_REFERENCE"),
                ("recovered_content_reference", "OBJECT_REFERENCE"),
                ("provenance", "PROVENANCE"),
            ):
                child = record.get(key)
                if isinstance(child, list):
                    for index, item in enumerate(child):
                        walk(item, f"{path}.{key}[{index}]", child_type)
                elif isinstance(child, Mapping):
                    walk(child, f"{path}.{key}", child_type)
        elif element_type == "INTERROGATIVE_STRUCTURE":
            scope = record.get("scope")
            if isinstance(scope, Mapping):
                walk(scope, path + ".scope", "OBJECT_REFERENCE")
            elements = record.get("interrogative_elements")
            if isinstance(elements, list):
                for index, child in enumerate(elements):
                    walk(child, f"{path}.interrogative_elements[{index}]", "INTERROGATIVE_ELEMENT")
        elif element_type == "INTERROGATIVE_ELEMENT":
            role = record.get("role")
            if isinstance(role, Mapping):
                walk(role, path + ".role", "TYPED_VALUE")
            add_spans(record, path)
        elif element_type == "FEATURE":
            owner = record.get("owner")
            if isinstance(owner, Mapping):
                walk(owner, path + ".owner", "OBJECT_REFERENCE")
            provenance = record.get("provenance")
            if isinstance(provenance, list):
                for index, child in enumerate(provenance):
                    walk(child, f"{path}.provenance[{index}]", "PROVENANCE")
        elif element_type in {"TYPED_ROLE", "TYPED_VALUE", "OBJECT_REFERENCE", "RELATIONSHIP_ENDPOINTS", "ARGUMENT_VALUE", "PROVENANCE", "EVIDENCE", "DIAGNOSTIC", "PREDICATE_COMPONENT", "ANALYSIS_COVERAGE", "ANALYZER_PREDICATION", "ANALYZER_HANDLE_CONSTRAINT", "PARSER_PREFERENCE"}:
            # These are leaf records for the current audit. Their complete payload
            # remains available in ELR; unknown optional fields are not interpreted.
            if element_type == "PREDICATE_COMPONENT":
                add_spans(record, path)
            if element_type == "ANALYSIS_COVERAGE":
                return

    walk(interpretation, "$", "INTERPRETATION")
    return tuple(entries)


def build_document_accounting(
    document: Mapping[str, Any],
    relationships: tuple[Any, ...] = (),
) -> tuple[dict[str, Any], ...]:
    """Inventory document-level records not covered by per-interpretation audits."""
    entries: list[dict[str, Any]] = []

    def add(path: str, kind: str, record: Any, disposition: str, reason: str) -> None:
        mapping = record if isinstance(record, Mapping) else {}
        entries.append({
            "path": path,
            "element_type": kind,
            "object_id": _object_id(mapping),
            "disposition": disposition,
            "reason": reason,
            "issue_codes": (),
        })

    def add_source_spans(path: str, record: Mapping[str, Any]) -> None:
        span = record.get("source_span")
        if isinstance(span, Mapping):
            add(path + ".source_span", "SOURCE_SPAN", span, "PRESERVED_IN_ELR", "The original source alignment remains available in ELR.")
        spans = record.get("source_spans")
        if isinstance(spans, list):
            for span_index, item in enumerate(spans):
                if isinstance(item, Mapping):
                    add(f"{path}.source_spans[{span_index}]", "SOURCE_SPAN", item, "PRESERVED_IN_ELR", "The original source alignment remains available in ELR.")

    def add_relationship_children(path: str, record: Mapping[str, Any]) -> None:
        relation_type = record.get("type")
        if isinstance(relation_type, Mapping):
            add(path + ".type", "TYPED_VALUE", relation_type, "PRESERVED_IN_ELR", "The typed relationship label remains in ELR.")
        endpoints = record.get("endpoints")
        if isinstance(endpoints, Mapping):
            for endpoint_name, endpoint in endpoints.items():
                if isinstance(endpoint, Mapping):
                    add(path + f".endpoints.{endpoint_name}", "OBJECT_REFERENCE", endpoint, "PRESERVED_IN_ELR", "The relationship endpoint remains in ELR.")
        for field, kind in (("evidence", "EVIDENCE"), ("provenance", "PROVENANCE"), ("members", "OBJECT_REFERENCE")):
            values = record.get(field)
            if isinstance(values, list):
                for child_index, child in enumerate(values):
                    if isinstance(child, Mapping):
                        add(f"{path}.{field}[{child_index}]", kind, child, "PRESERVED_IN_ELR", "Relationship supporting structure remains in ELR.")
                        add_source_spans(f"{path}.{field}[{child_index}]", child)

    source = document.get("source")
    if isinstance(source, Mapping):
        add("$.source", "SOURCE", source, "PRESERVED_IN_ELR", "Original document text and language metadata remain in ELR.")
    raw_ref = document.get("raw_analysis_reference")
    if isinstance(raw_ref, Mapping):
        add("$.raw_analysis_reference", "RAW_ANALYSIS_REFERENCE", raw_ref, "PRESERVED_IN_ELR", "The raw analyzer output reference remains available in ELR.")
    for key, kind, id_key in (
        ("paragraphs", "PARAGRAPH", "paragraph_id"),
        ("document_blocks", "DOCUMENT_BLOCK", "block_id"),
        ("sentences", "SENTENCE", "sentence_id"),
        ("analyzer_metadata", "ANALYZER_ATTEMPT", "analyzer_id"),
        ("diagnostics", "DIAGNOSTIC", "code"),
    ):
        values = document.get(key)
        if key == "analyzer_metadata" and isinstance(values, Mapping):
            attempts = values.get("analyzer_attempts")
            if isinstance(attempts, list):
                values = attempts
                path_prefix = "$.analyzer_metadata.analyzer_attempts"
            else:
                values = []
                path_prefix = "$.analyzer_metadata.analyzer_attempts"
        else:
            path_prefix = f"$.{key}"
        if not isinstance(values, list):
            continue
        for index, record in enumerate(values):
            if not isinstance(record, Mapping):
                continue
            path = f"{path_prefix}[{index}]"
            add(path, kind, record, "PRESERVED_IN_ELR", "This document-level record remains available in ELR and is not merged into CBit drafts.")
            add_source_spans(path, record)
            if key == "sentences":
                sentence_diagnostics = record.get("diagnostics")
                if isinstance(sentence_diagnostics, list):
                    for diagnostic_index, diagnostic in enumerate(sentence_diagnostics):
                        if isinstance(diagnostic, Mapping):
                            add(f"{path}.diagnostics[{diagnostic_index}]", "DIAGNOSTIC", diagnostic, "PRESERVED_IN_ELR", "Sentence diagnostics remain available in ELR.")
                            add_source_spans(f"{path}.diagnostics[{diagnostic_index}]", diagnostic)
            if key == "analyzer_metadata":
                raw_attempt_ref = record.get("raw_analysis_reference")
                if isinstance(raw_attempt_ref, Mapping):
                    add(path + ".raw_analysis_reference", "RAW_ANALYSIS_REFERENCE", raw_attempt_ref, "PRESERVED_IN_ELR", "The analyzer attempt's raw-output reference remains available in ELR.")
                attempt_diagnostics = record.get("diagnostics")
                if isinstance(attempt_diagnostics, list):
                    for diagnostic_index, diagnostic in enumerate(attempt_diagnostics):
                        if isinstance(diagnostic, Mapping):
                            diagnostic_path = f"{path}.diagnostics[{diagnostic_index}]"
                            add(diagnostic_path, "DIAGNOSTIC", diagnostic, "PRESERVED_IN_ELR", "Analyzer diagnostics remain available in ELR.")
                            add_source_spans(diagnostic_path, diagnostic)
                input_context = record.get("input_context")
                if isinstance(input_context, Mapping):
                    add(path + ".input_context", "ANALYZER_INPUT_CONTEXT", input_context, "PRESERVED_IN_ELR", "The analyzer's supplied context boundary remains available in ELR.")
    for index, relation in enumerate(relationships):
        kind = "RELATIONSHIP_GROUP" if isinstance(relation, Mapping) and "relationship_group_id" in relation else "DOCUMENT_RELATIONSHIP"
        if not isinstance(relation, Mapping):
            entries.append({
                "path": f"$.document_relationships[{index}]",
                "element_type": kind,
                "object_id": None,
                "disposition": "UNRESOLVED",
                "reason": "This document relationship is not a valid object and remains unformatted in ELR.",
                "issue_codes": ("DOCUMENT_RELATIONSHIP_TYPE",),
            })
        else:
            relation_path = f"$.document_relationships[{index}]"
            entries.append({
                "path": relation_path,
                "element_type": kind,
                "object_id": _object_id(relation),
                "disposition": "UNSUPPORTED",
                "reason": "Cross-sentence relationships remain in ELR but are not yet emitted as formatted CBit handoff relationships.",
                "issue_codes": ("UNSUPPORTED_DOCUMENT_RELATIONSHIP",),
            })
            add_relationship_children(relation_path, relation)
    return tuple(entries)
