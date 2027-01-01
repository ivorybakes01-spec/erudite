"""Conservative, explicit review policy for ConceptNet-to-Eru relations.

This module classifies whether an assertion can be represented without
changing direction or strengthening its semantics. It never approves beliefs.
"""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping

class ReviewDecision(str, Enum):
    CANDIDATE_ELIGIBLE = "CANDIDATE_ELIGIBLE"
    HOLD_FOR_SCHEMA_REVIEW = "HOLD_FOR_SCHEMA_REVIEW"
    EXCLUDE = "EXCLUDE"

@dataclass(frozen=True)
class RelationPolicy:
    relation: str
    decision: ReviewDecision
    eru_predicate: str | None
    direction: str
    scope: str | None
    quantification: str | None
    rationale: str

_POLICIES = {
    "IS_A": RelationPolicy("IsA", ReviewDecision.CANDIDATE_ELIGIBLE, "IS_A", "PRESERVE", "KIND", "EVERY", "ConceptNet defines IsA as subtype or instance membership: every A is a B."),
    "PART_OF": RelationPolicy("PartOf", ReviewDecision.HOLD_FOR_SCHEMA_REVIEW, None, "REVIEW", None, None, "Source direction is part-to-whole; Eru HAS_PART convention and inverse handling require an explicit verified transform."),
    "HAS_A": RelationPolicy("HasA", ReviewDecision.HOLD_FOR_SCHEMA_REVIEW, None, "REVIEW", None, None, "ConceptNet combines inherent parts and socially constructed possession; these meanings must not be collapsed."),
    "USED_FOR": RelationPolicy("UsedFor", ReviewDecision.HOLD_FOR_SCHEMA_REVIEW, None, "PRESERVE", None, None, "Purpose/function semantics need a documented Eru predicate and scope representation."),
    "CAPABLE_OF": RelationPolicy("CapableOf", ReviewDecision.HOLD_FOR_SCHEMA_REVIEW, None, "PRESERVE", "KIND", "GENERIC", "ConceptNet defines this as what A can typically do; it is generic capability, not actual occurrence or universal ability."),
    "AT_LOCATION": RelationPolicy("AtLocation", ReviewDecision.HOLD_FOR_SCHEMA_REVIEW, None, "REVIEW", "KIND", "GENERIC", "The source definition mixes typical location and inherent location, with direction depending on interpretation."),
    "CAUSES": RelationPolicy("Causes", ReviewDecision.HOLD_FOR_SCHEMA_REVIEW, "CAUSES", "PRESERVE", "KIND", "GENERIC", "ConceptNet describes typical causation; it must not be strengthened to an exceptionless causal law."),
    "HAS_PROPERTY": RelationPolicy("HasProperty", ReviewDecision.HOLD_FOR_SCHEMA_REVIEW, None, "PRESERVE", "KIND", "GENERIC", "Property attribution can be typical or context-dependent; preserve generic scope and exceptions."),
    "HAS_PREREQUISITE": RelationPolicy("HasPrerequisite", ReviewDecision.HOLD_FOR_SCHEMA_REVIEW, None, "PRESERVE", "KIND", "GENERIC", "Prerequisite direction and necessity semantics need an explicit Eru relation contract."),
    "HAS_SUBEVENT": RelationPolicy("HasSubevent", ReviewDecision.HOLD_FOR_SCHEMA_REVIEW, None, "REVIEW", "KIND", "GENERIC", "Event-part structure requires a documented event relation and direction contract."),
    "HAS_FIRST_SUBEVENT": RelationPolicy("HasFirstSubevent", ReviewDecision.HOLD_FOR_SCHEMA_REVIEW, None, "REVIEW", "KIND", "GENERIC", "Ordered event decomposition is not represented by a verified current predicate mapping."),
    "HAS_LAST_SUBEVENT": RelationPolicy("HasLastSubevent", ReviewDecision.HOLD_FOR_SCHEMA_REVIEW, None, "REVIEW", "KIND", "GENERIC", "Ordered event decomposition is not represented by a verified current predicate mapping."),
    "CREATED_BY": RelationPolicy("CreatedBy", ReviewDecision.HOLD_FOR_SCHEMA_REVIEW, None, "REVIEW", "KIND", "GENERIC", "Creator/process/agent distinctions and inverse direction require separate modelling."),
}

def _normalize_relation(value: str) -> str:
    name = value.rsplit("/", 1)[-1]
    if "_" in name:
        return name.upper()
    out = []
    for char in name:
        if char.isupper() and out:
            out.append("_")
        out.append(char.upper())
    return "".join(out).lstrip("_")

def relation_policy(relation: str) -> RelationPolicy:
    """Return a reviewed policy; unknown relations are held, never auto-mapped."""
    normalized = _normalize_relation(relation)
    return _POLICIES.get(normalized, RelationPolicy(
        normalized, ReviewDecision.HOLD_FOR_SCHEMA_REVIEW, None, "REVIEW",
        None, None, "No reviewed ConceptNet-to-Eru mapping exists for this relation."
    ))

def review_assertion(assertion: Mapping[str, Any]) -> dict[str, Any]:
    """Create a non-belief audit record and preserve source metadata."""
    policy = relation_policy(str(assertion.get("predicate", "")))
    metadata = assertion.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    sources = metadata.get("sources")
    has_source = (isinstance(sources, list) and bool(sources)) or bool(metadata.get("dataset"))
    eligible = (
        policy.decision is ReviewDecision.CANDIDATE_ELIGIBLE
        and bool(assertion.get("assertion_uri"))
        and bool(assertion.get("start_uri"))
        and bool(assertion.get("end_uri"))
        and has_source
    )
    decision = (
        ReviewDecision.CANDIDATE_ELIGIBLE if eligible
        else ReviewDecision.HOLD_FOR_SCHEMA_REVIEW
        if policy.decision is ReviewDecision.CANDIDATE_ELIGIBLE
        else policy.decision
    )
    return {
        "record_type": "conceptnet_assertion_review",
        "assertion_uri": assertion.get("assertion_uri"),
        "source_relation": policy.relation,
        "source_relation_uri": assertion.get("relation_uri"),
        "start_uri": assertion.get("start_uri"),
        "start_term": assertion.get("start_term"),
        "end_uri": assertion.get("end_uri"),
        "end_term": assertion.get("end_term"),
        "source_weight": assertion.get("weight"),
        "source_metadata": metadata,
        "decision": decision.value,
        "eru_predicate": policy.eru_predicate if eligible else None,
        "direction": policy.direction,
        "scope": policy.scope if eligible else None,
        "quantification": policy.quantification if eligible else None,
        "rationale": policy.rationale if eligible or policy.decision is not ReviewDecision.CANDIDATE_ELIGIBLE else "Required assertion identifiers or source metadata are missing.",
        "truth_status": "NOT_ADJUDICATED",
    }
