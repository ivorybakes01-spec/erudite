"""Conservative consistency checks over explicit semantic representations."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from eru.knowledge.graph.graph import KnowledgeGraph
from eru.knowledge.graph.relations import relation_metadata
from eru.semantics.semantic_comparison import (
    ReadingMatch,
    SemanticComparator,
    SemanticComparison,
    NormalizedNode,
)


class ConsistencyState(str, Enum):
    CONSISTENT = "CONSISTENT"
    CONTRADICTORY = "CONTRADICTORY"
    UNKNOWN = "UNKNOWN"


class EntityAlignment(str, Enum):
    MATCHED = "MATCHED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class ConsistencyPairing:
    left_index: int
    right_index: int
    state: ConsistencyState
    subject_alignment: EntityAlignment
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class ConsistencyResult:
    state: ConsistencyState
    pairings: tuple[ConsistencyPairing, ...]
    comparison: SemanticComparison
    evidence: tuple[str, ...]

    def explain(self) -> str:
        lines = [f"Consistency: {self.state.value}"]
        lines.extend(f"  - {item}" for item in self.evidence)
        if self.pairings:
            lines.append("Reading pairings:")
            for pairing in self.pairings:
                lines.append(
                    f"  left[{pairing.left_index}] / right[{pairing.right_index}]: "
                    f"{pairing.state.value} "
                    f"(subject alignment: {pairing.subject_alignment.value})"
                )
                lines.extend(f"    - {item}" for item in pairing.evidence)
        lines.append("Semantic comparison:")
        lines.extend("  " + line for line in self.comparison.explain().splitlines())
        return "\n".join(lines)


@dataclass(frozen=True)
class _Atom:
    subject: NormalizedNode
    relation: str
    object: NormalizedNode
    negative: bool


class SemanticConsistency:
    """Check compatibility without asserting facts or modifying memory."""

    def __init__(self, comparator: SemanticComparator | None = None) -> None:
        self.comparator = comparator or SemanticComparator()

    def check(
        self,
        left: Any,
        right: Any,
        *,
        graph: KnowledgeGraph | None = None,
        memory: Any | None = None,
        alignments=(),
    ) -> ConsistencyResult:
        comparison = self.comparator.compare(left, right, alignments=alignments)
        if not comparison.matches:
            return ConsistencyResult(
                ConsistencyState.UNKNOWN,
                (),
                comparison,
                ("no comparable semantic readings are available",),
            )

        pairings = tuple(
            self._compare_readings(match, comparison, graph, memory)
            for match in comparison.matches
        )
        states = {pairing.state for pairing in pairings}
        if states == {ConsistencyState.CONTRADICTORY}:
            state = ConsistencyState.CONTRADICTORY
            evidence = ("every available reading pairing establishes the same contradiction",)
        elif states == {ConsistencyState.CONSISTENT}:
            state = ConsistencyState.CONSISTENT
            evidence = ("every available reading pairing is compatible under known constraints",)
        else:
            state = ConsistencyState.UNKNOWN
            evidence = (
                "reading pairings disagree or contain unresolved alignment/knowledge",
                "ambiguity is preserved rather than choosing a favorable reading",
            )
        return ConsistencyResult(state, pairings, comparison, evidence)

    def _compare_readings(
        self,
        match: ReadingMatch,
        comparison: SemanticComparison,
        graph: KnowledgeGraph | None,
        memory: Any | None,
    ) -> ConsistencyPairing:
        evidence: list[str] = []
        if comparison.left_status in {"UNKNOWN", "INCOMPLETE"} or comparison.right_status in {
            "UNKNOWN",
            "INCOMPLETE",
        }:
            return ConsistencyPairing(
                match.left_index,
                match.right_index,
                ConsistencyState.UNKNOWN,
                EntityAlignment.UNKNOWN,
                ("one or both input analyses are unknown or incomplete",),
            )
        left_atom = _as_atom(match.left)
        right_atom = _as_atom(match.right)
        if left_atom is None or right_atom is None:
            return ConsistencyPairing(
                match.left_index,
                match.right_index,
                ConsistencyState.UNKNOWN,
                EntityAlignment.UNKNOWN,
                ("a reading does not reduce to an explicit proposition or its negation",),
            )
        if not _supported_proposition(match.left) or not _supported_proposition(match.right):
            return ConsistencyPairing(
                match.left_index,
                match.right_index,
                ConsistencyState.UNKNOWN,
                EntityAlignment.UNKNOWN,
                ("a proposition has no sufficiently supported semantic status",),
            )

        alignment = _align_entities(left_atom.subject, right_atom.subject, graph, memory)
        if alignment == EntityAlignment.UNKNOWN:
            return ConsistencyPairing(
                match.left_index,
                match.right_index,
                ConsistencyState.UNKNOWN,
                alignment,
                ("subject identity is not established",),
            )
        evidence.append("same normalized subject")

        if left_atom.relation != right_atom.relation:
            return ConsistencyPairing(
                match.left_index,
                match.right_index,
                ConsistencyState.CONSISTENT,
                alignment,
                ("different explicit relations can coexist",),
            )
        evidence.append(f"same explicit relation: {left_atom.relation}")

        same_object = _same_value(left_atom.object, right_atom.object, graph, memory)
        if same_object is None:
            return ConsistencyPairing(
                match.left_index,
                match.right_index,
                ConsistencyState.UNKNOWN,
                alignment,
                tuple(evidence + ["object identity is unresolved"]),
            )
        if same_object:
            evidence.append("same normalized object/value")
            if left_atom.negative == right_atom.negative:
                evidence.append("both propositions have the same polarity")
                return ConsistencyPairing(
                    match.left_index,
                    match.right_index,
                    ConsistencyState.CONSISTENT,
                    alignment,
                    tuple(evidence),
                )
            evidence.append("one proposition explicitly negates the other")
            return ConsistencyPairing(
                match.left_index,
                match.right_index,
                ConsistencyState.CONTRADICTORY,
                alignment,
                tuple(evidence),
            )

        evidence.append("different values occupy the same subject/relation slot")
        if left_atom.negative != right_atom.negative:
            if _known_incompatible(
                graph,
                left_atom.object,
                right_atom.object,
                memory,
            ):
                evidence.append(
                    "different values have an explicit incompatibility registration"
                )
                return ConsistencyPairing(
                    match.left_index,
                    match.right_index,
                    ConsistencyState.CONSISTENT,
                    alignment,
                    tuple(evidence + [
                        "a positive value and explicit negation of a distinct incompatible value can coexist"
                    ]),
                )
        elif _known_incompatible(graph, left_atom.object, right_atom.object, memory):
            evidence.append(
                "the knowledge graph explicitly registers these values as incompatible"
            )
            return ConsistencyPairing(
                match.left_index,
                match.right_index,
                ConsistencyState.CONTRADICTORY,
                alignment,
                tuple(evidence),
            )
        evidence.append(
            "no explicit incompatibility is known for these different values"
        )
        return ConsistencyPairing(
            match.left_index,
            match.right_index,
            ConsistencyState.UNKNOWN,
            alignment,
            tuple(evidence),
        )


def _as_atom(node: NormalizedNode) -> _Atom | None:
    negative = False
    if node.kind == "NEGATION":
        content = next((child for role, child in node.children if role == "content"), None)
        if content is None:
            return None
        node = content
        negative = True
    if node.kind != "PROPOSITION" or node.relation is None:
        return None
    subject = next((child for role, child in node.children if role == "subject"), None)
    obj = next((child for role, child in node.children if role == "object"), None)
    if subject is None or obj is None:
        return None
    return _Atom(subject, node.relation, obj, negative)


def _supported_proposition(node: NormalizedNode) -> bool:
    if node.kind == "NEGATION":
        node = next(
            (child for role, child in node.children if role == "content"),
            NormalizedNode("UNKNOWN"),
        )
    return node.kind == "PROPOSITION" and node.support_status in {
        "ASSERTED",
        "INFERRED",
        "UNDERSTOOD",
    }


def _identity_key(node: NormalizedNode):
    if node.kind == "ENTITY":
        return ("ENTITY", node.symbol)
    if node.kind == "MODIFIER":
        value = next((child for role, child in node.children if role == "value"), None)
        value_key = _identity_key(value) if value is not None else None
        return ("MODIFIER", value_key) if value_key is not None else None
    if node.kind == "RELATION":
        target = next((child for role, child in node.children if role == "target"), None)
        target_key = _identity_key(target) if target is not None else None
        return ("RELATION", node.relation, target_key) if target_key is not None else None
    if node.kind == "ENTITY_COMPOSITION":
        head = next((child for role, child in node.children if role == "head"), None)
        if head is None:
            return None
        head_key = _identity_key(head)
        modifiers = tuple(
            _identity_key(child)
            for role, child in node.children
            if role == "modifier"
        )
        relations = tuple(
            (
                child.relation,
                _identity_key(
                    next((target for role, target in child.children if role == "target"), child)
                ),
            )
            for role, child in node.children
            if role == "relation"
        )
        if not modifiers and not relations:
            return head_key
        return ("ENTITY_COMPOSITION", head_key, modifiers, relations)
    return None


def _align_entities(
    left: NormalizedNode,
    right: NormalizedNode,
    graph: KnowledgeGraph | None,
    memory: Any | None,
) -> EntityAlignment:
    left_key, right_key = _identity_key(left), _identity_key(right)
    if left_key is None or right_key is None:
        return EntityAlignment.UNKNOWN
    if left_key == right_key:
        return EntityAlignment.MATCHED
    left_symbol = _head_symbol(left)
    right_symbol = _head_symbol(right)
    if left_symbol and right_symbol and _registered_relation(
        graph, left_symbol, "SAME_AS", right_symbol, memory
    ):
        return EntityAlignment.MATCHED
    return EntityAlignment.UNKNOWN


def _head_symbol(node: NormalizedNode) -> str | None:
    if node.kind == "ENTITY":
        return node.symbol
    if node.kind == "ENTITY_COMPOSITION":
        head = next((child for role, child in node.children if role == "head"), None)
        return _head_symbol(head) if head is not None else None
    return None


def _same_value(
    left: NormalizedNode,
    right: NormalizedNode,
    graph: KnowledgeGraph | None,
    memory: Any | None,
) -> bool | None:
    left_key, right_key = _identity_key(left), _identity_key(right)
    if left_key is None or right_key is None:
        return None
    if left_key == right_key:
        return True
    left_symbol, right_symbol = _head_symbol(left), _head_symbol(right)
    if left_symbol and right_symbol and _registered_relation(
        graph, left_symbol, "SAME_AS", right_symbol, memory
    ):
        return True
    return False


def _known_incompatible(
    graph: KnowledgeGraph | None,
    left: NormalizedNode,
    right: NormalizedNode,
    memory: Any | None,
) -> bool:
    left_symbol, right_symbol = _head_symbol(left), _head_symbol(right)
    return bool(
        left_symbol
        and right_symbol
        and _registered_relation(
            graph,
            left_symbol,
            "INCOMPATIBLE_WITH",
            right_symbol,
            memory,
        )
    )


def _registered_relation(
    graph: KnowledgeGraph | None,
    subject: str,
    relation: str,
    obj: str,
    memory: Any | None = None,
) -> bool:
    if memory is not None:
        from eru.knowledge.stores.memory import STATUS_DIRECT

        direct_records = memory.query(subject, relation, obj)
        if any(record.status == STATUS_DIRECT for record in direct_records):
            return True
        metadata = relation_metadata(relation.upper())
        if metadata is not None and metadata.symmetric:
            reverse_records = memory.query(obj, relation, subject)
            return any(record.status == STATUS_DIRECT for record in reverse_records)
        return False
    if graph is None:
        return False
    edge = graph.query(subject.upper(), relation.upper(), obj.upper())
    if edge is not None and not edge.inferred:
        return True
    metadata = relation_metadata(relation.upper())
    if metadata is not None and metadata.symmetric:
        reverse = graph.query(obj.upper(), relation.upper(), subject.upper())
        return reverse is not None and not reverse.inferred
    return False
