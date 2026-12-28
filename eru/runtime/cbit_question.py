"""Structured, isolated questions over CBIT assumptions and query patterns."""

from __future__ import annotations

import re
from dataclasses import dataclass

from eru.contracts.cbit import CBitInput, PropositionRecord
from eru.contracts.cbit_runtime import CBitQuestionView
from eru.knowledge.core.semantic_core import (
    EvidenceStance,
    Polarity,
    PropositionAssessment,
    PropositionId,
    SemanticCore,
)
from eru.runtime.cbit_conversation import (
    CBitQueryPattern,
    find_matching_cbit_patterns,
    find_matching_cbits,
    parse_cbit_query_pattern,
    parse_cbit_tuple,
)


_QUESTION_COMMAND = re.compile(r"^QUESTION\s*\[(.*)\]$", re.IGNORECASE | re.DOTALL)
_ASSUMPTION = re.compile(
    r"^ASSUME\s+(TRUE|FALSE)\s+(.+)$",
    re.IGNORECASE | re.DOTALL,
)
_ASK = re.compile(r"^ASK\s+(.+)$", re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True)
class CBitQuestion:
    assumptions: tuple[tuple[CBitInput, bool], ...]
    query: CBitInput | CBitQueryPattern


@dataclass(frozen=True)
class CBitQuestionAnswer:
    status: str
    message: str
    matches: tuple[PropositionRecord, ...]
    answer: str | None
    assumptions: tuple[str, ...]
    branch: CBitQuestionView


def parse_cbit_question(text: str) -> CBitQuestion | None:
    """Parse a QUESTION list, returning None when this is not that command."""
    command = _QUESTION_COMMAND.fullmatch(text.strip())
    if command is None:
        return None
    clauses = _split_clauses(command.group(1))
    if not clauses:
        raise ValueError("QUESTION needs at least one ASSUME or ASK clause")
    assumptions: list[tuple[CBitInput, bool]] = []
    query: CBitInput | CBitQueryPattern | None = None
    for clause in clauses:
        assumption = _ASSUMPTION.fullmatch(clause)
        if assumption is not None:
            if query is not None:
                raise ValueError("QUESTION clauses must put ASK after all ASSUME clauses")
            value = parse_cbit_tuple(assumption.group(2))
            assumptions.append((value, assumption.group(1).upper() == "TRUE"))
            continue
        ask = _ASK.fullmatch(clause)
        if ask is not None:
            if query is not None:
                raise ValueError("QUESTION accepts exactly one ASK clause")
            query_text = ask.group(1).strip()
            try:
                query = parse_cbit_tuple(query_text)
            except ValueError as closed_error:
                try:
                    query = parse_cbit_query_pattern(query_text)
                except ValueError:
                    raise closed_error
            continue
        raise ValueError(
            "QUESTION clauses must use ASSUME TRUE/FALSE (CBIT) or ASK (CBIT pattern)"
        )
    if query is None:
        raise ValueError("QUESTION needs one ASK clause")
    return CBitQuestion(tuple(assumptions), query)


def answer_cbit_question(
    interface: CBitQuestionView,
    question: CBitQuestion,
    *,
    max_inferences: int = 1_000,
) -> CBitQuestionAnswer:
    """Run a question in a snapshot branch; neither assumptions nor deductions persist."""
    if max_inferences < 1:
        raise ValueError("max_inferences must be at least 1")
    hypothetical = interface.restore(interface.snapshot())
    assumption_texts: list[str] = []
    assumption_propositions: list[str] = []
    opposing_proposition_ids: set[str] = set()
    for value, is_true in question.assumptions:
        observation = hypothetical.observe(value)
        source_proposition = observation.cbit.proposition
        assumed_polarity = Polarity.POSITIVE if is_true else Polarity.NEGATIVE
        opposing_polarity = Polarity.NEGATIVE if is_true else Polarity.POSITIVE
        proposition = hypothetical.workspace.reasoner.core.create_proposition(
            source_proposition.predicate,
            source_proposition.arguments,
            polarity=assumed_polarity,
            scope=source_proposition.scope,
            quantification=source_proposition.quantification,
            context=source_proposition.context,
            data=source_proposition.data,
        )
        opposing = hypothetical.workspace.reasoner.core.create_proposition(
            source_proposition.predicate,
            source_proposition.arguments,
            polarity=opposing_polarity,
            scope=source_proposition.scope,
            quantification=source_proposition.quantification,
            context=source_proposition.context,
            data=source_proposition.data,
        )
        opposing_proposition_ids.add(str(opposing.id))
        assumption_propositions.append(str(proposition.id))
        assumption_texts.append(
            f"{'TRUE' if is_true else 'FALSE'} {value.subject} "
            f"{value.predicate} {value.object}"
        )

    if opposing_proposition_ids:
        branch_snapshot = _suppress_opposing_evidence(
            hypothetical.snapshot(),
            opposing_proposition_ids,
        )
        hypothetical = hypothetical.restore(branch_snapshot)

    for proposition_id in assumption_propositions:
        hypothetical.add_evidence(
            proposition_id,
            EvidenceStance.SUPPORTS,
            "question:hypothetical-assumption",
            1.0,
            content="Temporary assumption for this QUESTION only.",
        )

    inference = hypothetical.infer(max_inferences=max_inferences)
    if isinstance(question.query, CBitQueryPattern):
        matches = tuple(
            record
            for record in find_matching_cbit_patterns(hypothetical, question.query)
            if record.assessment
            in (
                PropositionAssessment.SUPPORTED,
                PropositionAssessment.INFERRED,
                PropositionAssessment.CONFLICTING,
            )
        )
        conflicting_ids = {
            record.proposition.id
            for record in matches
            if record.assessment is PropositionAssessment.CONFLICTING
        }
        polarities_by_statement: dict[tuple[object, ...], set[Polarity]] = {}
        records_by_statement: dict[
            tuple[object, ...], list[PropositionRecord]
        ] = {}
        for record in matches:
            proposition = record.proposition
            signature = (
                proposition.predicate.casefold(),
                proposition.arguments,
                proposition.scope,
                proposition.quantification,
                proposition.context,
                proposition.data,
            )
            polarities_by_statement.setdefault(signature, set()).add(
                proposition.polarity
            )
            records_by_statement.setdefault(signature, []).append(record)
        for signature, polarities in polarities_by_statement.items():
            if Polarity.POSITIVE in polarities and Polarity.NEGATIVE in polarities:
                conflicting_ids.update(
                    record.proposition.id
                    for record in records_by_statement[signature]
                )
        if conflicting_ids:
            conflicting_matches = tuple(
                record
                for record in matches
                if record.proposition.id in conflicting_ids
            )
            return CBitQuestionAnswer(
                "CONFLICTING",
                "The isolated question branch found conflicting support for "
                "the same CBit statement. Assumptions and derived CBITs were "
                "not saved."
                + _completion_message(inference.converged),
                conflicting_matches,
                "CONFLICTING",
                tuple(assumption_texts),
                hypothetical,
            )
        if matches:
            return CBitQuestionAnswer(
                "ANSWERED",
                f"The isolated question branch found {len(matches)} matching "
                "supported or inferred CBIT(s). Assumptions and derived CBITs "
                "were not saved."
                + _completion_message(inference.converged),
                matches,
                None,
                tuple(assumption_texts),
                hypothetical,
            )
        return CBitQuestionAnswer(
            "UNKNOWN",
            "No matching supported or inferred CBIT was found in the isolated "
            "question branch. This does not mean the query is false. "
            "Assumptions and derived CBITs were not saved."
            + _completion_message(inference.converged),
            (),
            "UNKNOWN",
            tuple(assumption_texts),
            hypothetical,
        )

    matches = find_matching_cbits(hypothetical, question.query)
    supported = tuple(
        record
        for record in matches
        if record.assessment
        in (PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED)
    )
    positive = tuple(
        record for record in supported
        if record.proposition.polarity is Polarity.POSITIVE
    )
    negative = tuple(
        record for record in supported
        if record.proposition.polarity is Polarity.NEGATIVE
    )
    conflicting = tuple(
        record
        for record in matches
        if record.assessment is PropositionAssessment.CONFLICTING
    )
    if conflicting or (positive and negative):
        status, answer = "CONFLICTING", "CONFLICTING"
        message = "The isolated branch has conflicting support for both polarities."
        output = conflicting or (*positive, *negative)
    elif positive:
        status, answer = "ANSWERED", "TRUE"
        message = "The query is supported as TRUE in the isolated branch."
        output = positive
    elif negative:
        status, answer = "ANSWERED", "FALSE"
        message = "The query is supported as FALSE in the isolated branch."
        output = negative
    else:
        status, answer = "UNKNOWN", "UNKNOWN"
        message = "The query is unknown in the isolated branch; it is not established as false."
        output = matches
    message += " Assumptions and derived CBITs were not saved."
    message += _completion_message(inference.converged)
    return CBitQuestionAnswer(
        status,
        message,
        tuple(output),
        answer,
        tuple(assumption_texts),
        hypothetical,
    )


def _suppress_opposing_evidence(
    snapshot: dict[str, object],
    proposition_ids: set[str],
) -> dict[str, object]:
    workspace = snapshot.get("workspace")
    if not isinstance(workspace, dict):
        raise TypeError("interface snapshot workspace must be an object")
    reasoner = workspace.get("reasoner")
    if not isinstance(reasoner, dict):
        raise TypeError("workspace snapshot reasoner must be an object")
    core = reasoner.get("core")
    if not isinstance(core, dict):
        raise TypeError("reasoner snapshot core must be an object")

    evidence = core.get("evidence")
    if not isinstance(evidence, list) or not all(
        isinstance(item, dict) for item in evidence
    ):
        raise TypeError("core snapshot evidence must be a list of objects")
    removed_evidence_ids = {
        str(item["id"])
        for item in evidence
        if item.get("proposition_id") in proposition_ids
        and isinstance(item.get("id"), str)
    }
    core["evidence"] = [
        item
        for item in evidence
        if item.get("proposition_id") not in proposition_ids
    ]

    provenance_relations = core.get("provenance_relations")
    if not isinstance(provenance_relations, list) or not all(
        isinstance(item, dict) for item in provenance_relations
    ):
        raise TypeError("core snapshot provenance_relations must be a list of objects")
    core["provenance_relations"] = [
        item
        for item in provenance_relations
        if not (
            item.get("subject_type") == "EVIDENCE"
            and item.get("subject_id") in removed_evidence_ids
        )
        and not (
            item.get("object_type") == "EVIDENCE"
            and item.get("object_id") in removed_evidence_ids
        )
    ]

    for key in ("quantity_measurements", "spatial_positions", "spatial_regions"):
        records = core.get(key)
        if not isinstance(records, list) or not all(
            isinstance(item, dict) for item in records
        ):
            raise TypeError(f"core snapshot {key} must be a list of objects")
        core[key] = [
            item
            for item in records
            if item.get("proposition_id") not in proposition_ids
            and item.get("evidence_id") not in removed_evidence_ids
        ]

    derivations = core.get("derivations")
    if not isinstance(derivations, list) or not all(
        isinstance(item, dict) for item in derivations
    ):
        raise TypeError("core snapshot derivations must be a list of objects")

    # Recompute grounded support from active direct evidence plus derivations
    # whose every premise is itself grounded. This is a least fixed point:
    # unsupported cycles cannot bootstrap themselves into support, while an
    # alternate independent proof keeps a conclusion grounded.
    lifecycle = core.get("evidence_lifecycle")
    if not isinstance(lifecycle, list) or not all(
        isinstance(item, dict) for item in lifecycle
    ):
        raise TypeError("core snapshot evidence_lifecycle must be a list of objects")
    core["evidence_lifecycle"] = [
        item
        for item in lifecycle
        if item.get("evidence_id") not in removed_evidence_ids
        and item.get("replacement_evidence_id") not in removed_evidence_ids
    ]
    restored_core = SemanticCore.from_dict(core)
    grounded_proposition_ids = {
        str(proposition.id)
        for proposition in restored_core.propositions()
        if restored_core.assessment_for(proposition.id)
        is PropositionAssessment.SUPPORTED
    }

    normalized_derivations: list[tuple[dict[str, object], tuple[str, ...], str]] = []
    for item in derivations:
        conclusion_id = item.get("conclusion")
        premises = item.get("premises")
        derivation_id = item.get("id")
        if (
            not isinstance(conclusion_id, str)
            or not isinstance(derivation_id, str)
            or not isinstance(premises, list)
            or not all(isinstance(value, str) for value in premises)
        ):
            raise TypeError("snapshot derivations need string IDs and premise lists")
        normalized_derivations.append(
            (item, tuple(premises), conclusion_id)
        )

    changed = True
    while changed:
        changed = False
        for _, premises, conclusion_id in normalized_derivations:
            if (
                conclusion_id not in grounded_proposition_ids
                and all(premise_id in grounded_proposition_ids for premise_id in premises)
            ):
                grounded_proposition_ids.add(conclusion_id)
                changed = True

    retained_derivations = [
        item
        for item, premises, _ in normalized_derivations
        if all(premise_id in grounded_proposition_ids for premise_id in premises)
    ]
    removed_derivation_ids = {
        str(item["id"])
        for item, premises, _ in normalized_derivations
        if not all(premise_id in grounded_proposition_ids for premise_id in premises)
    }
    core["derivations"] = retained_derivations

    derived_quantity_states = core.get("derived_quantity_states")
    if not isinstance(derived_quantity_states, list) or not all(
        isinstance(item, dict) for item in derived_quantity_states
    ):
        raise TypeError("core snapshot derived_quantity_states must be a list of objects")
    removed_derived_state_ids = {
        str(item["id"])
        for item in derived_quantity_states
        if isinstance(item.get("id"), str)
        and (
            item.get("derivation_id") in removed_derivation_ids
            or any(
                item.get(key) in removed_evidence_ids
                for key in (
                    "starting_evidence_id",
                    "occurrence_evidence_id",
                    "success_evidence_id",
                    "amount_evidence_id",
                )
            )
        )
    }
    changed = True
    while changed:
        changed = False
        for item in derived_quantity_states:
            state_id = item.get("id")
            if (
                isinstance(state_id, str)
                and state_id not in removed_derived_state_ids
                and item.get("starting_derived_state_id") in removed_derived_state_ids
            ):
                removed_derived_state_ids.add(state_id)
                changed = True
    core["derived_quantity_states"] = [
        item for item in derived_quantity_states
        if item.get("id") not in removed_derived_state_ids
    ]

    quantity_states = core.get("quantity_states")
    if not isinstance(quantity_states, list) or not all(
        isinstance(item, dict) for item in quantity_states
    ):
        raise TypeError("core snapshot quantity_states must be a list of objects")
    core["quantity_states"] = [
        item for item in quantity_states
        if item.get("evidence_id") not in removed_evidence_ids
    ]

    quantity_change_observations = core.get("quantity_change_observations")
    if not isinstance(quantity_change_observations, list) or not all(
        isinstance(item, dict) for item in quantity_change_observations
    ):
        raise TypeError(
            "core snapshot quantity_change_observations must be a list of objects"
        )
    core["quantity_change_observations"] = [
        item for item in quantity_change_observations
        if not any(
            item.get(key) in removed_evidence_ids
            for key in (
                "before_evidence_id",
                "after_evidence_id",
                "occurrence_evidence_id",
            )
        )
    ]

    quantity_transitions = core.get("quantity_transitions")
    if not isinstance(quantity_transitions, list) or not all(
        isinstance(item, dict) for item in quantity_transitions
    ):
        raise TypeError("core snapshot quantity_transitions must be a list of objects")
    core["quantity_transitions"] = [
        item for item in quantity_transitions
        if item.get("starting_derived_state_id") not in removed_derived_state_ids
        and not any(
            item.get(key) in removed_evidence_ids
            for key in (
                "starting_evidence_id",
                "occurrence_evidence_id",
                "success_evidence_id",
                "amount_evidence_id",
            )
        )
    ]
    return snapshot


def _completion_message(converged: bool) -> str:
    if converged:
        return " Registered rules reached a fixed point in the isolated branch."
    return " The isolated rule search reached its inference budget and may be incomplete."


def _split_clauses(body: str) -> tuple[str, ...]:
    clauses: list[str] = []
    current: list[str] = []
    depth = 0
    quote: str | None = None
    escaped = False
    for character in body:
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
        elif character == "(":
            depth += 1
            current.append(character)
        elif character == ")":
            depth -= 1
            if depth < 0:
                raise ValueError("unbalanced parentheses in QUESTION")
            current.append(character)
        elif character in {",", ";"} and depth == 0:
            clause = "".join(current).strip()
            if clause:
                clauses.append(clause)
            current.clear()
        else:
            current.append(character)
    if quote is not None or depth != 0:
        raise ValueError("unbalanced quotes or parentheses in QUESTION")
    clause = "".join(current).strip()
    if clause:
        clauses.append(clause)
    return tuple(clauses)
