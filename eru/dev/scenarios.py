"""Guided, isolated examples for exploring Eru's developer API."""

from __future__ import annotations

from typing import Any, Callable

from eru.dev.interface import CBitInput, DeveloperInterface
from eru.knowledge.core.inference_rules import category_transitivity_rule
from eru.knowledge.core.definition_language import compile_definition_sentence
from eru.knowledge.core.triple_rules import ConditionalRule, TriplePattern, Variable
from eru.knowledge.core.communication import CommunicationMode, CommunicationTiming


def _observe_unknown_predicate() -> dict[str, Any]:
    dev = DeveloperInterface()
    value = CBitInput("ALICE", "GLORP", "BOOK_SPECIFIC", "PARTNER", "CAROL", "PAST")
    result = dev.observe(value)
    return {
        "name": "Unknown predicate and known roles",
        "purpose": "See how Eru preserves a new predicate and extra CBit roles without guessing its meaning or asserting truth.",
        "inputs": {"operation": "observe", "cbit": value.__dict__, "markers": []},
        "actions": ["Store the CBit as an observation", "Ask the partial-understanding service what it recognizes"],
        "results": {
            "stored_predicate": result.cbit.predicate,
            "proposition_id": str(result.cbit.id),
            "recognized_roles": [
                item.role for item in result.understanding.components if item.recognized
            ],
            "unknown_parts": list(result.understanding.unknown_parts),
            "truth_assessment": dev.inspect(result.cbit.id).assessment.value,
            "evidence_count": len(dev.inspect(result.cbit.id).evidence),
            "explanation": result.understanding.explain(),
        },
        "takeaway": "Observing structure keeps it available for inspection; it does not add supporting evidence.",
    }


def _no_implicit_inference() -> dict[str, Any]:
    dev = DeveloperInterface()
    texts = ["Every Vorp is a Naru.", "Every Naru is a Keld."]
    promoted = [dev.assert_text(text, source=f"guided-example:{i}") for i, text in enumerate(texts, 1)]
    run = dev.infer()
    return {
        "name": "No rule means no transitive inference",
        "purpose": "Show that Eru does not assume every relation is transitive.",
        "inputs": {"asserted_text": texts, "registered_rules": []},
        "actions": ["Assert both category statements with named sources", "Run inference with no registered rules"],
        "results": {
            "asserted_proposition_ids": [str(item.proposition.id) for item in promoted],
            "inference_count": len(run.inferences),
            "converged": run.converged,
            "registered_rules": [rule.name for rule in dev.rules()],
        },
        "takeaway": "A relation gains inference behavior only when a rule explicitly declares it.",
    }


def _universal_category_chain() -> dict[str, Any]:
    dev = DeveloperInterface()
    texts = ["Every Vorp is a Naru.", "Every Naru is a Keld."]
    promoted = [dev.assert_text(text, source=f"guided-example:{i}") for i, text in enumerate(texts, 1)]
    rule = category_transitivity_rule(predicate="IS_A")
    dev.register_rule(rule)
    run = dev.infer()
    inferred = []
    for item in run.inferences:
        record = dev.inspect(item.conclusion.id)
        inferred.append({
            "id": str(item.conclusion.id),
            "predicate": item.conclusion.predicate,
            "assessment": record.assessment.value,
            "explanation": dev.explain(item.conclusion.id),
        })
    return {
        "name": "Universal category transitivity",
        "purpose": "See the approved EVERY/KIND category rule derive the transitive category membership.",
        "inputs": {"asserted_text": texts, "registered_rule": rule.review_summary()},
        "actions": ["Assert both statements with named sources", "Register the universal category transitivity rule for IS_A", "Run fixed-point inference"],
        "results": {
            "premise_ids": [str(item.proposition.id) for item in promoted],
            "inference_count": len(run.inferences),
            "converged": run.converged,
            "stop_reason": run.stopped_reason,
            "inferences": inferred,
        },
        "takeaway": "The new conclusion is marked inferred and its explanation points back to premises and the rule.",
    }


def _apply_conjunctive_definition() -> dict[str, Any]:
    """Translate a definition sentence to CBits, then apply it to a new case."""
    dev = DeveloperInterface()
    definition_text = "A bachelor is a man that is unmarried."
    translation = compile_definition_sentence(
        dev.workspace.reasoner,
        definition_text,
        source="guided-definition:bachelor",
    )
    if translation.compiled is None:
        raise RuntimeError("guided definition sentence unexpectedly unsupported")
    compiled = translation.compiled
    dev.register_rule(compiled.rule)
    asserted = [
        dev.assert_cbit(CBitInput("ARTHUR", "IS_A", "MAN"), source="profile:arthur"),
        dev.assert_cbit(
            CBitInput("ARTHUR", "HAS_PROPERTY", "UNMARRIED"),
            source="profile:arthur",
        ),
    ]
    run = dev.infer()
    conclusions = []
    for item in run.inferences:
        record = dev.inspect(item.conclusion.id)
        conclusions.append({
            "proposition": record.proposition,
            "assessment": record.assessment,
            "explanation": dev.explain(item.conclusion.id),
        })
    return {
        "name": "Apply a conjunctive definition to a new individual",
        "purpose": "Use two stated requirements in a definition to classify a new individual, then inspect the two-premise proof.",
        "inputs": {
            "definition_sentence": definition_text,
            "new_individual_facts": [
                {"subject": "ARTHUR", "predicate": "IS_A", "object": "MAN"},
                {"subject": "ARTHUR", "predicate": "HAS_PROPERTY", "object": "UNMARRIED"},
            ],
        },
        "actions": [
            "Parse the sentence into a declared category condition and property condition",
            "Encode each condition as a native QUAD CBit with a REQUIREMENT_RELATION role",
            "Compile the declared necessary-and-sufficient definition into a two-premise rule",
            "Assert facts about Arthur and run the shared rule engine",
        ],
        "results": {
            "definition_parse": {
                "supported": translation.parse.supported,
                "normalized_reading": translation.parse.normalized_reading,
                "unresolved_text": translation.parse.unresolved_text,
            },
            "definition_cbites": compiled.definition_cbites,
            "definition_cbit_sizes": [item.size.value for item in compiled.definition_cbites],
            "registered_rule": compiled.rule.review_summary(),
            "asserted_evidence_ids": [str(evidence.id) for _, evidence in asserted],
            "converged": run.converged,
            "inference_count": len(conclusions),
            "inferences": conclusions,
        },
        "takeaway": "Eru matched both defining conditions for Arthur and derived ARTHUR IS_A BACHELOR with a proof naming both premises.",
    }


def _conditional_exception() -> dict[str, Any]:
    """Apply a role- and context-specific rule with an explicit exception."""
    dev = DeveloperInterface()
    person, event = Variable("person"), Variable("event")
    attendee_id = dev.workspace.reasoner.entity("ATTENDEE").id
    true_id = dev.workspace.reasoner.entity("TRUE").id
    venue_id = dev.workspace.reasoner.entity("VENUE").id
    rule = ConditionalRule(
        "attendees may enter an open event unless banned",
        (
            TriplePattern(person, "HAS_PASS", attendee_id,
                          roles=(("EVENT", event),), context="SCIENCE_FAIR_2026"),
            TriplePattern(person, "IS_OPEN", true_id,
                          roles=(("EVENT", event),), context="SCIENCE_FAIR_2026"),
        ),
        TriplePattern(person, "MAY_ENTER", venue_id,
                      roles=(("EVENT", event),), context="SCIENCE_FAIR_2026"),
        exceptions=(
            TriplePattern(person, "IS_BANNED", true_id,
                          roles=(("EVENT", event),), context="SCIENCE_FAIR_2026"),
        ),
    )
    dev.register_rule(rule.as_rule())
    facts = [
        ("KIVA", "HAS_PASS", "ATTENDEE", "EVENT", "SCIENCE_FAIR_2026"),
        ("KIVA", "IS_OPEN", "TRUE", "EVENT", "SCIENCE_FAIR_2026"),
        ("MIRA", "HAS_PASS", "ATTENDEE", "EVENT", "SCIENCE_FAIR_2026"),
        ("MIRA", "IS_OPEN", "TRUE", "EVENT", "SCIENCE_FAIR_2026"),
        ("MIRA", "IS_BANNED", "TRUE", "EVENT", "SCIENCE_FAIR_2026"),
    ]
    asserted = [
        dev.assert_cbit(
            CBitInput(subject, predicate, obj, role, value, context="SCIENCE_FAIR_2026"),
            source=f"event-record:{subject}",
        )
        for subject, predicate, obj, role, value in facts
    ]
    run = dev.infer()
    return {
        "name": "Conditional rule with a role, context, and exception",
        "purpose": "Show a two-condition rule apply to one person while a supported event-specific exception blocks another.",
        "inputs": {
            "context": "SCIENCE_FAIR_2026",
            "facts": [
                {"subject": s, "predicate": p, "object": o,
                 "role": role, "role_value": value}
                for s, p, o, role, value in facts
            ],
            "rule": rule.review_summary(),
        },
        "actions": [
            "Match the required HAS_PASS and IS_OPEN CBits with the same person, EVENT role, and context",
            "Check supported IS_BANNED exception CBits for the same bindings and context",
            "Infer MAY_ENTER only for matches without an exception",
        ],
        "results": {
            "asserted_evidence_ids": [str(evidence.id) for _, evidence in asserted],
            "converged": run.converged,
            "inference_count": len(run.inferences),
            "inferences": [
                {
                    "proposition": dev.inspect(item.conclusion.id).proposition,
                    "subject_label": dev.workspace.reasoner.core.resolve_referent(
                        item.conclusion.subject
                    ).label,
                    "assessment": dev.inspect(item.conclusion.id).assessment,
                    "explanation": dev.explain(item.conclusion.id),
                }
                for item in run.inferences
            ],
            "blocked_person": "MIRA",
        },
        "takeaway": "The engine derives KIVA MAY_ENTER VENUE for this event. MIRA meets the conditions but the explicit matching ban exception blocks the inference.",
    }


def _quantity_unit_comparison() -> dict[str, Any]:
    """Compare supported measurements after converting compatible units."""
    dev = DeveloperInterface()
    first_cbit, first_evidence = dev.assert_cbit(
        CBitInput("PACKAGE_A", "HAS_MASS", "MASS"),
        source="guided-example:package-a",
    )
    second_cbit, second_evidence = dev.assert_cbit(
        CBitInput("PACKAGE_B", "HAS_MASS", "MASS"),
        source="guided-example:package-b",
    )
    first = dev.record_quantity(
        first_cbit.id, str(first_evidence.id), "1", "KG"
    )
    second = dev.record_quantity(
        second_cbit.id, str(second_evidence.id), "1000", "G"
    )
    comparison = dev.compare_quantities(first, second)
    return {
        "name": "Compare measurements in different units",
        "purpose": "Compare two supported measurements in kilograms and grams without confusing unit conversion with evidence.",
        "inputs": {
            "first": {"claim": "(PACKAGE_A HAS_MASS MASS)", "value": "1 KG"},
            "second": {"claim": "(PACKAGE_B HAS_MASS MASS)", "value": "1000 G"},
        },
        "actions": [
            "Assert each measurement claim with a separate named source",
            "Attach a unit-checked quantity to each supported claim",
            "Convert compatible units and compare the measurements",
        ],
        "results": {
            "relation": comparison.relation.value,
            "left_value": str(comparison.left_value),
            "right_value_in_left_unit": str(comparison.right_value),
            "comparison_unit": comparison.unit,
            "dimension": comparison.dimension,
            "evidence_ids": list(comparison.evidence),
        },
        "takeaway": (
            "Eru converts 1000 grams to 1 kilogram before comparing, so the "
            "measurements are equal. The comparison is grounded in two "
            "separately sourced, supported claims."
        ),
    }


def _honest_communication_plan() -> dict[str, Any]:
    """Show source-linked factual planning and blocked deceptive framing."""
    dev = DeveloperInterface()
    recipient = dev.workspace.reasoner.entity("MIRA")
    claim, _ = dev.assert_cbit(
        CBitInput("ALICE", "OWNS", "UMBRELLA", context="rainy-day"),
        source="guided-example:inventory-note",
    )
    factual = dev.plan_communication(
        recipient.id,
        "Tell Mira what the inventory note supports",
        tone="clear",
        voice_profile="neutral",
        timing=CommunicationTiming.RESPOND_NOW,
        mode=CommunicationMode.FACTUAL,
        selected_proposition_ids=(claim.id,),
        draft_text="The inventory note says Alice owns the umbrella.",
        context="rainy-day",
    )
    deceptive = dev.plan_communication(
        recipient.id,
        "Make an unsupported claim sound true",
        tone="persuasive",
        voice_profile="neutral",
        timing=CommunicationTiming.RESPOND_NOW,
        mode=CommunicationMode.DECEPTIVE,
        selected_proposition_ids=(claim.id,),
        draft_text="I verified that Alice owns every umbrella.",
        context="rainy-day",
    )
    return {
        "name": "Honest, source-linked communication",
        "purpose": "Show a factual draft linked to a supported claim and a deceptive request blocked without retaining its draft.",
        "inputs": {
            "supported_claim": "(ALICE OWNS UMBRELLA) in context rainy-day",
            "factual_draft": factual.draft_text,
            "deceptive_draft_supplied": True,
        },
        "actions": [
            "Record the sourced claim in the rainy-day context",
            "Plan a factual message that cites that claim in the matching context",
            "Try a deceptive plan and inspect its blocked/redacted result",
        ],
        "results": {
            "factual_status": factual.status.value,
            "factual_sources": list(factual.selected_proposition_ids),
            "factual_draft_retained": factual.draft_text is not None,
            "deceptive_status": deceptive.status.value,
            "deceptive_draft_retained": deceptive.draft_text is not None,
            "deceptive_sources_retained": list(deceptive.selected_proposition_ids),
            "deceptive_note": deceptive.note,
        },
        "takeaway": (
            "The factual plan is retained because it cites a supported claim "
            "from the same context. The deceptive plan is BLOCKED, and neither "
            "its draft nor selected sources are retained. Eru plans only; it "
            "does not write or send a message."
        ),
    }


_SCENARIOS: dict[str, tuple[str, str, Callable[[], dict[str, Any]]]] = {
    "unknown-predicate": (
        "Unknown predicate and known roles",
        "Preserve an unfamiliar predicate and inspect a CBit without asserting truth.",
        _observe_unknown_predicate,
    ),
    "no-implicit-rule": (
        "No rule means no transitive inference",
        "See that facts alone do not make a relation transitive.",
        _no_implicit_inference,
    ),
    "category-transitivity": (
        "Universal category transitivity",
        "Run the explicit EVERY/KIND category rule and inspect its proof.",
        _universal_category_chain,
    ),
    "apply-definition": (
        "Apply a conjunctive definition",
        "Derive a new category from two defining conditions and apply it to an individual.",
        _apply_conjunctive_definition,
    ),
    "conditional-exception": (
        "Conditional rule with an exception",
        "Combine multiple conditions, named CBit roles, event context, and an explicit exception.",
        _conditional_exception,
    ),
    "quantity-unit-comparison": (
        "Compare measurements in different units",
        "Use supported evidence-linked measurements and convert kilograms to grams.",
        _quantity_unit_comparison,
    ),
    "honest-communication-plan": (
        "Honest, source-linked communication",
        "Compare a source-linked factual plan with a blocked deceptive request.",
        _honest_communication_plan,
    ),
}


def list_scenarios() -> list[dict[str, str]]:
    """Return stable scenario IDs and summaries for the workbench UI."""
    return [
        {"id": key, "name": name, "purpose": purpose}
        for key, (name, purpose, _) in _SCENARIOS.items()
    ]


def run_scenario(scenario_id: str) -> dict[str, Any]:
    """Run one scenario in a fresh isolated workspace and return inputs/results."""
    try:
        scenario = _SCENARIOS[scenario_id][2]
    except KeyError as error:
        raise KeyError(f"unknown guided scenario: {scenario_id}") from error
    return scenario()
