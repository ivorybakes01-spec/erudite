"""
relations.py
------------
Layer 2 (the "relationship / implication" layer), minus the graph storage
itself (that lives in graph.py). This module defines metadata and inference behavior for *known predicate
semantics* -- independent of any specific subject/object pair. It is not an
exhaustive vocabulary: CBit predicates are open-ended strings, and a predicate
does not need an entry here to be structurally valid or storable.

Two different kinds of structure live here, and they are kept distinct on
purpose because they answer different questions:

1. MODAL_IMPLICATIONS
   "If X WILL do something, does that let me conclude X CAN do it?"
   This is about relations of the *same shape* (same subject, same
   object) implying each other. It is directional:
       WILL -> CAN   (a fact)
       CAN -> WILL   (NOT a fact -- explicitly absent)

2. INHERITABLE relations (see the `inheritable` field)
   "If X IS_A Y, and Y NEEDS Z, can I conclude X NEEDS Z?"
   This is about a *different* mechanism: property inheritance along
   IS_A chains. It's handled by marking a relation as inheritable, and
   the graph does the chaining (see graph.py: infer_inheritance).

Both mechanisms produce *inferred* edges, never silently overwrite
directly-taught (evidenced) edges, and both must be inspectable: every
inferred edge should be traceable back to the rule + source edge(s) that
produced it (see Edge.derivation in graph.py).
"""

from __future__ import annotations
from dataclasses import dataclass


@dataclass(frozen=True)
class RelationType:
    name: str                 # canonical symbol, e.g. "CAN"
    category: str             # ontology category
    inheritable: bool = False  # can this relation flow down an IS_A chain?
    description: str = ""
    symmetric: bool = False
    transitive: bool = False
    inverse: str | None = None
    implication: tuple[str, ...] = ()


# --- Optional known-predicate metadata ------------------------------------
# This registry is deliberately non-exhaustive. CBit predicates are open
# vocabulary: any non-empty predicate string may be stored in a structurally
# valid proposition. Entries here add inspectable semantic metadata and
# opt-in inference behavior (symmetry, transitivity, inverses, inheritance,
# implications); absence from this mapping must never be treated as invalid CBit.

RELATIONS: dict[str, RelationType] = {
    "IS_A": RelationType(
        "IS_A", category="taxonomic", inheritable=False,
        transitive=True,
        description="Class membership / subtype. Transitive by definition.",
    ),
    "INSTANCE_OF": RelationType(
        "INSTANCE_OF", category="taxonomic",
        description="Individual membership in a class.",
    ),
    "PART_OF": RelationType(
        "PART_OF", category="hierarchy", inverse="HAS_PART",
        description="Component-to-whole relation.",
    ),
    "HAS_PART": RelationType(
        "HAS_PART", category="hierarchy", inverse="PART_OF",
        description="Whole-to-component relation.",
    ),
    "MEMBER_OF": RelationType(
        "MEMBER_OF", category="membership", inverse="HAS_MEMBER",
        description="Member-to-group relation.",
    ),
    "HAS_MEMBER": RelationType(
        "HAS_MEMBER", category="membership", inverse="MEMBER_OF",
        description="Group-to-member relation.",
    ),
    "CAN": RelationType(
        "CAN", category="modal", inheritable=True,
        implication=("WILL",),
        description="Capability / possibility.",
    ),
    "CANNOT": RelationType(
        "CANNOT", category="modal",
        description="Compatibility name for negative CAN polarity; stored as negation.",
    ),
    "WILL": RelationType(
        "WILL", category="modal", inheritable=True,
        description="Future certainty / disposition.",
    ),
    "MIGHT": RelationType(
        "MIGHT", category="modal", inheritable=True,
        description="Epistemic possibility, weaker than CAN.",
    ),
    "MUST": RelationType(
        "MUST", category="modal", inheritable=True,
        description="Necessity / obligation.",
    ),
    "NEEDS": RelationType(
        "NEEDS", category="property", inheritable=True,
        description="Requirement relation.",
    ),
    "HAS_PROPERTY": RelationType(
        "HAS_PROPERTY", category="attribute", inheritable=True,
        description="General property assignment.",
    ),
    "HAS_COLOR": RelationType(
        "HAS_COLOR", category="attribute",
        description="Color attribute.",
    ),
    "HAS_SIZE": RelationType(
        "HAS_SIZE", category="attribute",
        description="Size attribute.",
    ),
    "HAS_AGE_STATE": RelationType(
        "HAS_AGE_STATE", category="attribute",
        description="Age-state attribute.",
    ),
    "HAS_QUANTITY": RelationType(
        "HAS_QUANTITY", category="attribute",
        description="Numeric quantity or value.",
    ),
    "LOCATED_IN": RelationType(
        "LOCATED_IN", category="spatial", inverse="CONTAINS",
        description="Location inside a place or container.",
    ),
    "CONTAINS": RelationType(
        "CONTAINS", category="spatial", inverse="LOCATED_IN",
        description="Container-to-contained-location inverse.",
    ),
    "NEAR": RelationType(
        "NEAR", category="spatial", symmetric=True,
        description="Symmetric proximity; not transitive.",
    ),
    "OWNS": RelationType(
        "OWNS", category="social", inverse="OWNED_BY",
        description="Ownership relation.",
    ),
    "OWNED_BY": RelationType(
        "OWNED_BY", category="social", inverse="OWNS",
        description="Ownership inverse.",
    ),
    "RELATED_TO": RelationType(
        "RELATED_TO", category="social", symmetric=True,
        description="Generic symmetric relationship.",
    ),
    "WORKS_FOR": RelationType(
        "WORKS_FOR", category="social", inverse="EMPLOYS",
        description="Worker-to-employer relation.",
    ),
    "EMPLOYS": RelationType(
        "EMPLOYS", category="social", inverse="WORKS_FOR",
        description="Employer-to-worker inverse.",
    ),
    "MEMBER_OF_ORG": RelationType(
        "MEMBER_OF_ORG", category="social",
        description="Organizational membership relation.",
    ),
    "CAUSES": RelationType(
        "CAUSES", category="causal",
        description="Causal relation.",
    ),
    "REQUIRES": RelationType(
        "REQUIRES", category="causal",
        description="Precondition or dependency relation.",
    ),
    "BEFORE": RelationType(
        "BEFORE", category="temporal", transitive=True, inverse="AFTER",
        description="Temporal ordering.",
    ),
    "AFTER": RelationType(
        "AFTER", category="temporal", transitive=True, inverse="BEFORE",
        description="Inverse temporal ordering.",
    ),
    "ENABLES": RelationType(
        "ENABLES", category="causal",
        description="Makes another event or action possible.",
    ),
    "SAME_AS": RelationType(
        "SAME_AS", category="lexical", symmetric=True, transitive=True,
        description="Formal equivalence or alternate-name relation.",
    ),
    "OPPOSITE_OF": RelationType(
        "OPPOSITE_OF", category="lexical", symmetric=True,
        description="Symmetric opposition; not transitive.",
    ),
    "INCOMPATIBLE_WITH": RelationType(
        "INCOMPATIBLE_WITH", category="constraint", symmetric=True,
        description="Explicitly registered incompatibility between semantic values.",
    ),
    "SIMILAR_TO": RelationType(
        "SIMILAR_TO", category="lexical", symmetric=True,
        description="Loose similarity; not transitive.",
    ),
    "DOES": RelationType(
        "DOES", category="action", inheritable=False,
        description=(
            "Bare, non-modal action -- 'the dog chased the cat', no can/"
            "will/must involved. Added in the grammar-learning iteration "
            "because no relation previously existed for a plain verb with "
            "no auxiliary; parser.py's seed grammar has no pattern for "
            "this shape at all (see structure.py). Tense is NOT modeled: "
            "'chased', 'chases', and 'chase' all normalize to the same "
            "DOES relation -- a documented limitation, not an oversight."
        ),
    ),
}

# --- Modal implication ladder -----------------------------------------------
# Directed edges between relation TYPES (not concept instances).
# Read as: key --implies--> each value, for the SAME (subject, object) pair.
#
#   MUST_X  -> WILL_X -> CAN_X
#   MIGHT_X -> CAN_X
#
# Note CAN implies nothing (it's the weakest claim), and none of these
# arrows go backwards. This directly encodes the example from the prompt:
# "will bark" implies "can bark", but not vice versa.
MODAL_IMPLICATIONS: dict[str, list[str]] = {
    "MUST": ["WILL", "CAN"],
    "WILL": ["CAN"],
    "MIGHT": ["CAN"],
    "CAN": [],
}

# Confidence multiplier applied each time we cross one implication step.
# Kept as a single tunable constant rather than hardcoded inline so it's
# easy to find and change.
IMPLICATION_CONFIDENCE_DECAY = 0.85

# "Closeness" used purely by the SIMILARITY layer (similarity.py) to say
# two modal relations are related-but-not-identical. This is NOT used for
# inference/implication -- it's a separate, softer notion of "these two
# ideas are in the same neighborhood," used only for the vector-similarity
# score. Symmetric, unlike MODAL_IMPLICATIONS.
MODAL_CLOSENESS: dict[frozenset, float] = {
    frozenset({"WILL", "CAN"}): 0.6,
    frozenset({"MUST", "WILL"}): 0.7,
    frozenset({"MUST", "CAN"}): 0.5,
    frozenset({"MIGHT", "CAN"}): 0.6,
    frozenset({"MIGHT", "WILL"}): 0.3,
    frozenset({"MIGHT", "MUST"}): 0.2,
}


def relation_closeness(r1: str, r2: str) -> float:
    """Symmetric [0,1] closeness score between two relation types, used
    only by the similarity layer."""
    if r1 == r2:
        return 1.0
    return MODAL_CLOSENESS.get(frozenset({r1, r2}), 0.0)


def implied_relations(relation: str) -> list[str]:
    """What relation types does `relation` directionally imply, for a
    fixed (subject, object) pair? Empty list if relation isn't modal or
    implies nothing further."""
    return MODAL_IMPLICATIONS.get(relation, [])


def is_inheritable(relation: str) -> bool:
    rt = RELATIONS.get(relation)
    return bool(rt and rt.inheritable)


def relation_metadata(relation: str) -> RelationType | None:
    """Return inspectable metadata for a canonical relation name."""
    return RELATIONS.get(relation)
