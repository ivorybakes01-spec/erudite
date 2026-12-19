"""Phase 1 dataset schema and canonical grading primitives for Eru.

This module intentionally mirrors the design requirements in the Erudite AI
specification: a dataset record carries a single communicative act, a canonical
property graph, and a reified statement. The core goal is deterministic
canonicalization so that equivalent structures can be compared without relying on
surface-string equality.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import hashlib
import math
import re
from typing import Any, Iterable, Mapping


class CommunicativeAct(str, Enum):
    ASSERTION = "ASSERTION"
    QUESTION = "QUESTION"
    COMMAND = "COMMAND"
    OTHER = "OTHER"


SUPPORTED_OPERATORS = frozenset({
    "AFTER",
    "AMBIGUOUS",
    "AND",
    "BEFORE",
    "BELIEVES",
    "CAN",
    "CAUSES",
    "CHALLENGES",
    "CLAIMS",
    "SAYS",
    "CONTRADICTS",
    "DISLIKES",
    "EQUALS",
    "GREET",
    "HATES",
    "HAS",
    "HAS_PROPERTY",
    "HELPS",
    "INSIDE",
    "IS_A",
    "IS_NOT",
    "KNOWS",
    "LIKES",
    "LOVES",
    "LOCATED_IN",
    "MAY",
    "MIGHT",
    "MUST",
    "NEAR",
    "NEEDS",
    "NOT",
    "OR",
    "OWNS",
    "PART_OF",
    "PREFERS",
    "SHOULD",
    "SUPPORTS",
    "TEACHES",
    "TRUSTS",
    "VISITS",
    "WANTS",
    "WILL",
    "BORROWS",
    "BUILD",
    "CARRY",
    "CLOSE",
    "COOK",
    "CANNOT",
    "DANCES",
    "DANCE",
    "ABOVE",
    "BELOW",
    "FLIES",
    "FLY",
    "GIVES",
    "HIDE",
    "LIFTS",
    "LIFT",
    "LISTEN",
    "MOVES",
    "MOVE",
    "OPENS",
    "OPEN",
    "CLOSES",
    "REPAIR",
    "REST",
    "STUDY",
    "SING",
    "TOUCH",
    "TRAVEL",
    "PLACE",
    "PAINT",
    "READS",
    "READ",
    "RUNS",
    "RUN",
    "SWIM",
    "SEES",
    "SWIMS",
    "WRITE",
    "OBSERVE",
    "INSPECT",
    "CLOSE",
    "TEACH",
    "TOUCHES",
    "OVER",
    "PAST",
    "PRESENT",
    "FUTURE",
    "PROGRESSIVE",
    "PERFECT",
    "HABITUAL",
    "IMPERATIVE",
    "OUTSIDE",
})

_COMMUTATIVE_OPERATORS = frozenset({"AMBIGUOUS", "AND", "OR"})
_TEMPORAL_INVERSES = {"AFTER": "BEFORE"}
_PROPOSITION_UNARY_OPERATORS = frozenset({
    "NOT",
    "PAST",
    "PRESENT",
    "FUTURE",
    "PROGRESSIVE",
    "PERFECT",
    "HABITUAL",
    "IMPERATIVE",
})
_OVERLOADED_MODAL_OPERATORS = frozenset({"CAN", "MAY", "MIGHT", "MUST", "SHOULD", "WILL"})
_METADATA_KEYS = frozenset({
    "confidence",
    "context",
    "contradiction",
    "derivation",
    "evidence",
    "provenance",
    "source",
    "status",
    "timestamp",
})
MAX_EXPRESSION_DEPTH = 64


def _expression_depth(expression: SemanticExpression, depth: int = 1) -> int:
    if depth > MAX_EXPRESSION_DEPTH:
        return depth
    return max(
        (
            _expression_depth(argument, depth + 1)
            for argument in expression.arguments
            if isinstance(argument, SemanticExpression)
        ),
        default=depth,
    )


@dataclass(frozen=True)
class SemanticExpression:
    """A compositional semantic operator with ordered, possibly nested operands.

    Predicate argument order is significant. AND, OR, and AMBIGUOUS are
    commutative. Relations accept two or more ordered arguments; proposition
    operators have explicit unary arity. AFTER is normalized to BEFORE with its
    arguments reversed.
    """

    operator: str
    arguments: tuple[str | SemanticExpression, ...]

    def __post_init__(self) -> None:
        operator = normalize_relation(self.operator)
        if operator not in SUPPORTED_OPERATORS:
            raise ValueError(f"unsupported semantic operator: {operator}")
        if not isinstance(self.arguments, (tuple, list)):
            raise TypeError("semantic expression arguments must be a sequence")
        unary_application = (
            operator in _PROPOSITION_UNARY_OPERATORS
            or (
                operator in _OVERLOADED_MODAL_OPERATORS
                and len(self.arguments) == 1
            )
        )
        if unary_application and len(self.arguments) != 1:
            raise ValueError(f"{operator} requires exactly one argument")
        if operator in {"AMBIGUOUS", "AND", "OR"} and len(self.arguments) < 2:
            raise ValueError(f"{operator} requires at least two arguments")
        if not unary_application and operator not in {"AMBIGUOUS", "AND", "OR"} and len(self.arguments) < 2:
            raise ValueError(f"{operator} requires at least two arguments")
        if unary_application and not isinstance(self.arguments[0], SemanticExpression):
            raise TypeError(f"{operator} requires a proposition expression")
        if operator in {"AMBIGUOUS", "AND", "OR"} and any(
            not isinstance(argument, SemanticExpression)
            for argument in self.arguments
        ):
            raise TypeError(f"{operator} arguments must be proposition expressions")
        normalized: list[str | SemanticExpression] = []
        for argument in self.arguments:
            if isinstance(argument, SemanticExpression):
                normalized.append(argument)
            elif isinstance(argument, str):
                normalized.append(canonical_entity_id(argument))
            else:
                raise TypeError("semantic expression arguments must be entity IDs or expressions")
        if operator in _TEMPORAL_INVERSES:
            operator = _TEMPORAL_INVERSES[operator]
            normalized.reverse()
        object.__setattr__(self, "operator", operator)
        object.__setattr__(self, "arguments", tuple(normalized))
        if _expression_depth(self) > MAX_EXPRESSION_DEPTH:
            raise ValueError(
                f"semantic expression exceeds maximum depth {MAX_EXPRESSION_DEPTH}"
            )

    def canonical_key(self) -> tuple[Any, ...]:
        operator = self.operator
        arguments = tuple(
            argument.canonical_key()
            if isinstance(argument, SemanticExpression)
            else ("ENTITY", argument)
            for argument in self.arguments
        )
        if operator in _COMMUTATIVE_OPERATORS:
            arguments = tuple(sorted(arguments, key=repr))
        return operator, arguments

    def as_dict(self) -> dict[str, Any]:
        return {
            "operator": self.operator,
            "arguments": [
                argument.as_dict()
                if isinstance(argument, SemanticExpression)
                else {"entity": argument}
                for argument in self.arguments
            ],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> SemanticExpression:
        if set(payload) != {"operator", "arguments"}:
            raise ValueError("semantic expression requires only operator and arguments")
        raw_arguments = payload["arguments"]
        if not isinstance(raw_arguments, list):
            raise TypeError("semantic expression arguments must be a list")
        arguments: list[str | SemanticExpression] = []
        for item in raw_arguments:
            if not isinstance(item, Mapping):
                raise TypeError("semantic expression arguments must be objects")
            if set(item) == {"entity"} and isinstance(item["entity"], str):
                arguments.append(item["entity"])
            elif set(item) == {"expression"} and isinstance(item["expression"], Mapping):
                arguments.append(cls.from_dict(item["expression"]))
            elif "operator" in item and "arguments" in item:
                arguments.append(cls.from_dict(item))
            else:
                raise ValueError("expression argument must contain an entity or nested expression")
        return cls(str(payload["operator"]), tuple(arguments))


def canonicalize_text(value: str | None) -> str:
    """Normalize whitespace and punctuation for canonically comparable text."""
    if value is None:
        return ""
    cleaned = value.strip().casefold()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


def _canonical_property_value(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("graph and provenance properties must use finite numbers")
        return value
    if isinstance(value, str):
        return canonicalize_text(value)
    if isinstance(value, Mapping):
        return tuple(sorted(
            (str(key), _canonical_property_value(item))
            for key, item in value.items()
        ))
    if isinstance(value, (tuple, list)):
        return tuple(_canonical_property_value(item) for item in value)
    raise TypeError(f"unsupported canonical property value: {type(value).__name__}")


def canonical_entity_id(value: str | None) -> str:
    """Normalize spelling and articles without erasing semantic distinctions.

    This creates a dataset-local lexical identity, not a global real-world entity
    identity. Case and leading English articles are normalized. Number, names,
    possessives, demonstratives, and pronouns remain explicit because collapsing
    them would lose potentially meaningful distinctions. Question variables keep
    their ``?`` marker and role label.
    """
    text = canonicalize_text(value)
    if not text:
        raise ValueError("entity text must not be empty")

    if text.startswith("?"):
        text = text.lstrip("?")
        if not text:
            return "?unknown"
        tokens = re.findall(r"[a-z0-9']+", text)
        if not tokens:
            return "?unknown"
        normalized = "_".join(token.replace("'", "") for token in tokens if token.replace("'", "") not in {"a", "an", "the"})
        return f"?{normalized or 'unknown'}"

    tokens = re.findall(r"[a-z0-9']+", text)
    if not tokens:
        raise ValueError("entity text must not be empty")

    cleaned_tokens = [token.replace("'", "") for token in tokens]
    while cleaned_tokens and cleaned_tokens[0] in {"a", "an", "the"}:
        cleaned_tokens.pop(0)

    if not cleaned_tokens:
        raise ValueError("entity text must not be empty after normalization")

    return "_".join(cleaned_tokens)


_RELATION_ALIASES: tuple[tuple[str, str], ...] = (
    ("is able to", "CAN"),
    ("is capable of", "CAN"),
    ("has the ability to", "CAN"),
    ("has ability to", "CAN"),
    ("can", "CAN"),
    ("cannot", "CANNOT"),
    ("can't", "CANNOT"),
    ("is unable to", "CANNOT"),
    ("is not able to", "CANNOT"),
    ("is a", "IS_A"),
    ("is an", "IS_A"),
    ("is", "IS_A"),
    ("is not", "IS_NOT"),
    ("part of", "PART_OF"),
    ("has", "HAS"),
    ("has property", "HAS_PROPERTY"),
    ("likes", "LIKES"),
    ("dislikes", "DISLIKES"),
    ("sees", "SEES"),
    ("knows", "KNOWS"),
    ("needs", "NEEDS"),
    ("wants", "WANTS"),
    ("causes", "CAUSES"),
    ("located in", "LOCATED_IN"),
    ("inside", "INSIDE"),
    ("outside", "OUTSIDE"),
    ("near", "NEAR"),
    ("before", "BEFORE"),
    ("after", "AFTER"),
    ("above", "ABOVE"),
    ("below", "BELOW"),
    ("owns", "OWNS"),
    ("loves", "LOVES"),
    ("hates", "HATES"),
    ("prefers", "PREFERS"),
    ("trusts", "TRUSTS"),
    ("visits", "VISITS"),
    ("teaches", "TEACHES"),
    ("supports", "SUPPORTS"),
    ("helps", "HELPS"),
    ("moves", "MOVES"),
    ("opens", "OPENS"),
    ("closes", "CLOSES"),
)


def normalize_relation(value: str | None) -> str:
    """Map lexical relation phrasing onto the canonical relation vocabulary.

    The normalization is intentionally conservative: it only collapses relation
    phrases that the specification explicitly treats as equivalent, while keeping
    genuinely different relations distinct. This avoids a large regex pile-up and
    makes the mapping deterministic and reviewable.
    """
    if value is None:
        raise ValueError("relation must not be None")
    relation = str(value).strip()
    if not relation:
        raise ValueError("relation must not be empty")

    lowered = canonicalize_text(relation)
    if lowered in {"can", "is able to", "is capable of", "has the ability to", "has ability to"}:
        return "CAN"
    if lowered in {"cannot", "can't", "is unable to", "is not able to"}:
        return "CANNOT"
    if lowered in {"is a", "is an", "is"}:
        return "IS_A"
    if lowered == "is not":
        return "IS_NOT"
    if lowered in {"will", "would", "may", "might", "must", "should"}:
        return lowered.upper()

    for key, normalized in sorted(_RELATION_ALIASES, key=lambda item: len(item[0]), reverse=True):
        if lowered == key or lowered.startswith(f"{key} "):
            return normalized
    return relation.upper().replace("-", "_")


@dataclass(frozen=True)
class CanonicalNode:
    """A canonical concept node in a graph structure."""

    id: str
    label: str | None = None
    kind: str = "CONCEPT"
    properties: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("node id must not be empty")
        object.__setattr__(self, "kind", str(self.kind).upper())
        object.__setattr__(self, "properties", dict(self.properties))

    def as_dict(self) -> dict[str, Any]:
        payload = {"id": self.id, "kind": self.kind}
        if self.label is not None:
            payload["label"] = self.label
        if self.properties:
            payload["properties"] = dict(self.properties)
        return payload


@dataclass(frozen=True)
class CanonicalEdge:
    """A directed relation from one canonical concept to another."""

    subject: str
    relation: str
    object: str
    properties: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.subject.strip() or not self.object.strip():
            raise ValueError("edge subject and object must not be empty")
        object.__setattr__(self, "subject", canonical_entity_id(self.subject))
        object.__setattr__(self, "object", canonical_entity_id(self.object))
        object.__setattr__(self, "relation", normalize_relation(self.relation))
        object.__setattr__(self, "properties", dict(self.properties))

    def canonical_key(self) -> tuple[str, str, str, tuple[tuple[str, Any], ...]]:
        normalized_properties = tuple(
            sorted(
                (
                    str(key),
                    _canonical_property_value(value),
                )
                for key, value in self.properties.items()
            )
        )
        return (self.subject, self.relation, self.object, normalized_properties)

    def as_dict(self) -> dict[str, Any]:
        payload = {
            "subject": self.subject,
            "relation": self.relation,
            "object": self.object,
        }
        if self.properties:
            payload["properties"] = dict(self.properties)
        return payload


@dataclass(frozen=True)
class CanonicalGraph:
    """A assumption-light graph form for semantic evaluation."""

    nodes: tuple[CanonicalNode, ...] = ()
    edges: tuple[CanonicalEdge, ...] = ()
    properties: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "nodes", tuple(self.nodes))
        object.__setattr__(self, "edges", tuple(self.edges))
        object.__setattr__(self, "properties", dict(self.properties))

    @classmethod
    def from_edges(
        cls,
        edges: Iterable[tuple[str, str, str] | CanonicalEdge | Mapping[str, Any]],
        *,
        node_map: Mapping[str, str] | None = None,
        graph_properties: Mapping[str, Any] | None = None,
    ) -> "CanonicalGraph":
        normalized_edges: list[CanonicalEdge] = []
        node_ids: set[str] = set()
        node_labels: dict[str, str] = {} if node_map is None else dict(node_map)
        for edge in edges:
            if isinstance(edge, CanonicalEdge):
                candidate = edge
            elif isinstance(edge, Mapping):
                edge_data = dict(edge)
                subject = str(edge_data["subject"])
                relation = str(edge_data["relation"])
                obj = str(edge_data["object"])
                properties = dict(edge_data.get("properties", {}))
                candidate = CanonicalEdge(subject, relation, obj, properties=properties)
            else:
                subject, relation, obj = edge
                candidate = CanonicalEdge(subject, relation, obj)
            normalized_edges.append(candidate)
            node_ids.add(candidate.subject)
            node_ids.add(candidate.object)
            if candidate.subject not in node_labels:
                node_labels[candidate.subject] = candidate.subject
            if candidate.object not in node_labels:
                node_labels[candidate.object] = candidate.object
        nodes = tuple(
            CanonicalNode(node_id, label=node_labels.get(node_id), properties={})
            for node_id in sorted(node_ids)
        )
        return cls(
            nodes=nodes,
            edges=tuple(sorted(normalized_edges, key=lambda edge: repr(edge.canonical_key()))),
            properties=dict(graph_properties or {}),
        )

    def canonical_key(self) -> tuple[Any, ...]:
        node_key = tuple(sorted((
            (
                node.id,
                node.kind,
                _canonical_property_value(node.properties),
            )
            for node in self.nodes
        ), key=repr))
        edge_key = tuple(sorted((
            CanonicalEdge(edge.object, "BEFORE", edge.subject, edge.properties).canonical_key()
            if edge.relation == "AFTER"
            else edge.canonical_key()
            for edge in self.edges
        ), key=repr))
        return node_key, edge_key, _canonical_property_value(self.properties)

    def add_edge(self, edge: CanonicalEdge | tuple[str, str, str] | Mapping[str, Any]) -> "CanonicalGraph":
        if isinstance(edge, CanonicalEdge):
            new_edge = edge
        elif isinstance(edge, Mapping):
            new_edge = CanonicalEdge(
                str(edge["subject"]),
                str(edge["relation"]),
                str(edge["object"]),
                properties=dict(edge.get("properties", {})),
            )
        else:
            subject, relation, obj = edge
            new_edge = CanonicalEdge(subject, relation, obj)

        node_ids = {node.id for node in self.nodes}
        node_ids.update({new_edge.subject, new_edge.object})
        nodes = tuple(
            CanonicalNode(node_id, label=node_id, properties={})
            for node_id in sorted(node_ids)
        )
        return CanonicalGraph(
            nodes=nodes,
            edges=tuple(sorted(
                self.edges + (new_edge,),
                key=lambda item: repr(item.canonical_key()),
            )),
            properties=dict(self.properties),
        )

    def as_dict(self) -> dict[str, Any]:
        payload = {
            "nodes": [node.as_dict() for node in sorted(self.nodes, key=lambda item: item.id)],
            "edges": [edge.as_dict() for edge in sorted(self.edges, key=lambda item: item.canonical_key())],
        }
        if self.properties:
            payload["properties"] = dict(self.properties)
        return payload


def _expression_term_id(value: str | SemanticExpression) -> str:
    if isinstance(value, SemanticExpression):
        digest = hashlib.sha256(repr(value.canonical_key()).encode("utf-8")).hexdigest()
        return f"expression_{digest}"
    return canonical_entity_id(value)


def graph_from_expression(expression: SemanticExpression) -> CanonicalGraph:
    """Create a deterministic graph projection, including proposition structure."""
    edges: list[CanonicalEdge] = []
    proposition_nodes: dict[str, CanonicalNode] = {}
    expression_ids: set[str] = set()
    entity_ids: set[str] = set()

    def collect_references(current: SemanticExpression) -> None:
        expression_ids.add(_expression_term_id(current))
        for argument in current.arguments:
            if isinstance(argument, SemanticExpression):
                collect_references(argument)
            else:
                entity_ids.add(canonical_entity_id(argument))

    collect_references(expression)
    if expression_ids & entity_ids:
        raise ValueError(
            "entity ID collides with a reserved nested-proposition reference"
        )

    def visit(current: SemanticExpression, *, as_argument: bool = False) -> str:
        nested_ids = {
            id(argument): visit(argument, as_argument=True)
            for argument in current.arguments
            if isinstance(argument, SemanticExpression)
        }
        refs = tuple(
            nested_ids[id(argument)]
            if isinstance(argument, SemanticExpression)
            else canonical_entity_id(argument)
            for argument in current.arguments
        )
        owner = _expression_term_id(current)
        unary_application = (
            current.operator in _PROPOSITION_UNARY_OPERATORS
            or current.operator in _OVERLOADED_MODAL_OPERATORS
            and len(current.arguments) == 1
        )
        if current.operator in {"AMBIGUOUS", "AND", "OR"} or len(refs) > 2 or unary_application:
            proposition_nodes[owner] = CanonicalNode(
                owner,
                kind="PROPOSITION",
                properties={"operator": current.operator},
            )
            ordered_refs = (
                tuple(sorted(refs))
                if current.operator in _COMMUTATIVE_OPERATORS
                else refs
            )
            edges.extend(
                CanonicalEdge(owner, "ARGUMENT", ref, {"position": index})
                for index, ref in enumerate(ordered_refs)
            )
            if unary_application:
                edges.append(CanonicalEdge(owner, current.operator, refs[0]))
        else:
            edges.append(CanonicalEdge(refs[0], current.operator, refs[1]))
            if as_argument:
                proposition_nodes[owner] = CanonicalNode(
                    owner,
                    kind="PROPOSITION",
                    properties={"operator": current.operator},
                )
                edges.extend(
                    CanonicalEdge(owner, "ARGUMENT", ref, {"position": index})
                    for index, ref in enumerate(refs)
                )
        return owner

    visit(expression)
    graph = CanonicalGraph.from_edges(edges)
    return CanonicalGraph(
        nodes=tuple(
            proposition_nodes.get(node.id, node)
            for node in graph.nodes
        ),
        edges=graph.edges,
        properties=graph.properties,
    )


def expression_reified_fields(expression: SemanticExpression) -> tuple[str, str, str]:
    """Return the deterministic root triple used by the reified projection."""
    unary_application = (
        expression.operator in _PROPOSITION_UNARY_OPERATORS
        or expression.operator in _OVERLOADED_MODAL_OPERATORS
        and len(expression.arguments) == 1
    )
    if unary_application:
        return (
            _expression_term_id(expression),
            expression.operator,
            _expression_term_id(expression.arguments[0]),
        )
    if expression.operator in {"AMBIGUOUS", "AND", "OR"} or len(expression.arguments) > 2:
        expression_id = _expression_term_id(expression)
        return expression_id, expression.operator, expression_id
    return (
        _expression_term_id(expression.arguments[0]),
        expression.operator,
        _expression_term_id(expression.arguments[1]),
    )


@dataclass(frozen=True)
class ReifiedStatement:
    """One canonical subject/predicate/object fact with optional metadata."""

    subject: str
    predicate: str
    object: str
    confidence: float | None = None
    source: str | None = None
    context: str | None = None
    negation: str | None = None
    modality: str | None = None
    temporality: str | None = None
    provenance: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.subject.strip() or not self.object.strip():
            raise ValueError("reified statement subject and object must not be empty")
        object.__setattr__(self, "subject", canonical_entity_id(self.subject))
        object.__setattr__(self, "object", canonical_entity_id(self.object))
        object.__setattr__(self, "predicate", normalize_relation(self.predicate))
        if self.confidence is not None:
            confidence = float(self.confidence)
            if not math.isfinite(confidence) or not 0.0 <= confidence <= 1.0:
                raise ValueError("confidence must be between 0 and 1")
            object.__setattr__(self, "confidence", confidence)
        object.__setattr__(self, "provenance", dict(self.provenance))

    def canonical_key(self) -> tuple[str, str, str, str | None, str | None, str | None, str | None, str | None, float | None, tuple[tuple[str, Any], ...]]:
        return (
            canonicalize_text(self.subject),
            canonicalize_text(self.predicate),
            canonicalize_text(self.object),
            canonicalize_text(self.negation) if self.negation is not None else None,
            canonicalize_text(self.modality) if self.modality is not None else None,
            canonicalize_text(self.temporality) if self.temporality is not None else None,
            canonicalize_text(self.context) if self.context is not None else None,
            canonicalize_text(self.source) if self.source is not None else None,
            float(self.confidence) if self.confidence is not None else None,
            _canonical_property_value(self.provenance),
        )

    def as_dict(self) -> dict[str, Any]:
        payload = {
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.object,
        }
        if self.confidence is not None:
            payload["confidence"] = float(self.confidence)
        if self.source is not None:
            payload["source"] = self.source
        if self.context is not None:
            payload["context"] = self.context
        if self.negation is not None:
            payload["negation"] = self.negation
        if self.modality is not None:
            payload["modality"] = self.modality
        if self.temporality is not None:
            payload["temporality"] = self.temporality
        if self.provenance:
            payload["provenance"] = dict(self.provenance)
        return payload


@dataclass(frozen=True)
class DatasetRecord:
    """The canonical record format described by the Phase 1 specification."""

    id: str
    english: str
    communicative_act: str | CommunicativeAct
    graph: CanonicalGraph
    reified: ReifiedStatement
    context: str | None = None
    negation: str | None = None
    modality: str | None = None
    temporality: str | None = None
    ambiguity: str | None = None
    entity_references: tuple[str, ...] = ()
    notes: str | None = None
    expression: SemanticExpression | None = None
    alternatives: tuple[SemanticExpression, ...] = ()
    paraphrase_group: str | None = None

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("record id must not be empty")
        object.__setattr__(self, "communicative_act", CommunicativeAct(self.communicative_act))
        if self.negation is not None:
            object.__setattr__(self, "negation", str(self.negation).upper())
        if self.modality is not None:
            object.__setattr__(self, "modality", str(self.modality).upper())
        if self.temporality is not None:
            object.__setattr__(self, "temporality", str(self.temporality).upper())
        if self.context is not None:
            object.__setattr__(self, "context", canonicalize_text(str(self.context)))
        if self.ambiguity is not None:
            allowed = {"UNKNOWN", "PROVISIONAL", "HYPOTHESIS", "CONFLICTED"}
            value = str(self.ambiguity).upper()
            if value not in allowed:
                raise ValueError(f"unsupported ambiguity label: {value}")
            object.__setattr__(self, "ambiguity", value)
        if self.expression is not None and not isinstance(self.expression, SemanticExpression):
            raise TypeError("expression must be a SemanticExpression")
        object.__setattr__(
            self,
            "entity_references",
            tuple(canonical_entity_id(item) for item in self.entity_references),
        )
        object.__setattr__(self, "alternatives", tuple(self.alternatives))
        if any(not isinstance(item, SemanticExpression) for item in self.alternatives):
            raise TypeError("alternatives must contain SemanticExpression values")
        if self.paraphrase_group is not None and not self.paraphrase_group.strip():
            raise ValueError("paraphrase_group must not be empty")

    def canonical_signature(self) -> tuple[Any, ...]:
        return (
            self.id,
            canonicalize_text(self.english),
            self.communicative_act.value,
            self.graph.canonical_key(),
            self.reified.canonical_key(),
            self.ambiguity or "NONE",
            SemanticCanonicalizer.expression_key(self),
            tuple(sorted((item.canonical_key() for item in self.alternatives), key=repr)),
        )

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DatasetRecord":
        """Parse a canonical dataset record from a mapping.

        The accepted format matches `as_dict()`: required keys are `ID`,
        `ENGLISH`, `COMMUNICATIVE_ACT`, `GRAPH`, and `REIFIED`. Semantic
        expression, alternatives, metadata, and paraphrase-group keys are
        optional.
        """
        if not isinstance(payload, Mapping):
            raise TypeError("payload must be a mapping")
        required = ("ID", "ENGLISH", "COMMUNICATIVE_ACT", "GRAPH", "REIFIED")
        missing = [key for key in required if key not in payload]
        if missing:
            raise ValueError(f"missing required record fields: {', '.join(missing)}")

        raw_graph = payload["GRAPH"]
        if isinstance(raw_graph, CanonicalGraph):
            graph = raw_graph
        elif isinstance(raw_graph, Mapping):
            raw_edges = raw_graph.get("edges", ())
            if not isinstance(raw_edges, (list, tuple)):
                raise TypeError("GRAPH.edges must be a list")
            if any(not isinstance(edge, Mapping) for edge in raw_edges):
                raise TypeError("GRAPH.edges entries must be objects")
            graph = CanonicalGraph.from_edges(
                tuple(
                    CanonicalEdge(
                        str(edge["subject"]),
                        str(edge["relation"]),
                        str(edge["object"]),
                        properties=dict(edge.get("properties", {})),
                    )
                    for edge in raw_edges
                ),
                graph_properties=dict(raw_graph.get("properties", {})),
            )
            raw_nodes = raw_graph.get("nodes")
            if raw_nodes is not None:
                if not isinstance(raw_nodes, (list, tuple)):
                    raise TypeError("GRAPH.nodes must be a list")
                if any(not isinstance(node, Mapping) for node in raw_nodes):
                    raise TypeError("GRAPH.nodes entries must be objects")
                graph = CanonicalGraph(
                    nodes=tuple(
                        CanonicalNode(
                            id=str(node["id"]),
                            label=None if node.get("label") is None else str(node["label"]),
                            kind=str(node.get("kind", "CONCEPT")),
                            properties=dict(node.get("properties", {})),
                        )
                        for node in raw_nodes
                    ),
                    edges=graph.edges,
                    properties=graph.properties,
                )
        else:
            raise TypeError("GRAPH must be a CanonicalGraph or a mapping representation")

        raw_reified = payload["REIFIED"]
        if not isinstance(raw_reified, Mapping):
            raise TypeError("REIFIED must be a mapping")
        reified = ReifiedStatement(
            subject=str(raw_reified["subject"]),
            predicate=str(raw_reified["predicate"]),
            object=str(raw_reified["object"]),
            confidence=raw_reified.get("confidence"),
            source=raw_reified.get("source"),
            context=raw_reified.get("context"),
            negation=raw_reified.get("negation"),
            modality=raw_reified.get("modality"),
            temporality=raw_reified.get("temporality"),
            provenance=dict(raw_reified.get("provenance", {})),
        )
        raw_expression = payload.get("SEMANTIC_EXPRESSION")
        if raw_expression is not None and not isinstance(raw_expression, Mapping):
            raise TypeError("SEMANTIC_EXPRESSION must be an object")
        raw_alternatives = payload.get("ALTERNATIVE_EXPRESSIONS", ())
        if not isinstance(raw_alternatives, (list, tuple)):
            raise TypeError("ALTERNATIVE_EXPRESSIONS must be a list")
        if any(not isinstance(item, Mapping) for item in raw_alternatives):
            raise TypeError("ALTERNATIVE_EXPRESSIONS entries must be objects")

        record = cls(
            id=str(payload["ID"]),
            english=str(payload["ENGLISH"]),
            communicative_act=payload["COMMUNICATIVE_ACT"],
            graph=graph,
            reified=reified,
            context=payload.get("CONTEXT"),
            negation=payload.get("NEGATION"),
            modality=payload.get("MODALITY"),
            temporality=payload.get("TEMPORALITY"),
            ambiguity=payload.get("AMBIGUITY"),
            entity_references=tuple(str(item) for item in payload.get("ENTITY_REFERENCES", ())),
            notes=payload.get("NOTES"),
            expression=(
                SemanticExpression.from_dict(raw_expression)
                if raw_expression is not None
                else None
            ),
            alternatives=tuple(
                SemanticExpression.from_dict(item) for item in raw_alternatives
            ),
            paraphrase_group=payload.get("PARAPHRASE_GROUP"),
        )
        validate_dataset_record(record)
        return record

    def as_dict(self) -> dict[str, Any]:
        payload = {
            "ID": self.id,
            "ENGLISH": self.english,
            "COMMUNICATIVE_ACT": self.communicative_act.value,
            "GRAPH": self.graph.as_dict(),
            "REIFIED": self.reified.as_dict(),
        }
        if self.context is not None:
            payload["CONTEXT"] = self.context
        if self.negation is not None:
            payload["NEGATION"] = self.negation
        if self.modality is not None:
            payload["MODALITY"] = self.modality
        if self.temporality is not None:
            payload["TEMPORALITY"] = self.temporality
        if self.ambiguity is not None:
            payload["AMBIGUITY"] = self.ambiguity
        if self.entity_references:
            payload["ENTITY_REFERENCES"] = list(self.entity_references)
        if self.notes is not None:
            payload["NOTES"] = self.notes
        if self.expression is not None:
            payload["SEMANTIC_EXPRESSION"] = self.expression.as_dict()
        if self.alternatives:
            payload["ALTERNATIVE_EXPRESSIONS"] = [item.as_dict() for item in self.alternatives]
        if self.paraphrase_group is not None:
            payload["PARAPHRASE_GROUP"] = self.paraphrase_group
        return payload

    def to_semantic_core(
        self,
        core: Any | None = None,
    ) -> tuple[Any, Any, tuple[Any, ...]]:
        """Adapt the canonical dataset record into Eru's semantic-core registry.

        This is intentionally a thin adapter: the dataset remains the canonical
        source of meaning and Eru's core objects receive the normalized semantic
        content, not a second competing interpretation. Metadata such as modality,
        temporality, and ambiguity are preserved as evidence content instead of
        being duplicated into a separate dataset-specific model.
        """
        from eru.knowledge.core.semantic_core import (
            Argument,
            EvidenceStance,
            Polarity,
            Quantification,
            Scope,
            SemanticCore,
        )

        semantic_core = core if core is not None else SemanticCore()
        concept_cache_name = "_dataset_record_concept_cache"
        concept_cache: dict[str, Any] = getattr(semantic_core, concept_cache_name, None)
        if concept_cache is None:
            concept_cache = {}
            setattr(semantic_core, concept_cache_name, concept_cache)

        def resolve_concept(label: str) -> Any:
            if label not in concept_cache:
                concept_cache[label] = semantic_core.create_concept(label=label)
            return concept_cache[label]

        def contains_question_variable(value: str | SemanticExpression) -> bool:
            if isinstance(value, SemanticExpression):
                return any(contains_question_variable(item) for item in value.arguments)
            return value.startswith("?")

        def as_referent(value: str | SemanticExpression) -> Any:
            if isinstance(value, SemanticExpression):
                return create_proposition(value).id
            return resolve_concept(value).id

        def create_proposition(
            expression: SemanticExpression,
            *,
            is_root: bool = False,
        ) -> Any:
            relation = expression.operator
            if len(expression.arguments) == 1:
                roles = (
                    Argument("PROPOSITION", as_referent(expression.arguments[0])),
                )
            elif relation in {"AMBIGUOUS", "AND", "OR"} or len(expression.arguments) > 2:
                roles = tuple(
                    Argument(f"ARGUMENT_{index:04d}", as_referent(argument))
                    for index, argument in enumerate(expression.arguments)
                )
            else:
                roles = (
                    Argument("SUBJECT", as_referent(expression.arguments[0])),
                    Argument("OBJECT", as_referent(expression.arguments[1])),
                )
            if relation == "IS_A":
                scope = Scope.KIND
            elif is_root and self.communicative_act == CommunicativeAct.QUESTION:
                scope = Scope.UNRESOLVED
            else:
                scope = Scope.INDIVIDUAL
            negated = relation in {"CANNOT", "IS_NOT"} or (
                is_root
                and relation != "NOT"
                and bool(self.reified.negation or self.negation)
            )
            if relation == "NOT":
                negated = False
            polarity = Polarity.NEGATIVE if negated else Polarity.POSITIVE
            has_variable = any(
                contains_question_variable(argument)
                for argument in expression.arguments
            )
            quantification = (
                Quantification.UNRESOLVED
                if has_variable
                or (
                    is_root
                    and self.communicative_act == CommunicativeAct.QUESTION
                )
                else Quantification.NONE
            )
            return semantic_core.create_proposition(
                relation,
                roles,
                polarity=polarity,
                scope=scope,
                quantification=quantification,
            )

        expression = self.expression or SemanticExpression(
            self.reified.predicate,
            (self.reified.subject, self.reified.object),
        )
        proposition = create_proposition(expression, is_root=True)

        evidence = []
        if self.communicative_act == CommunicativeAct.ASSERTION:
            evidence.append(semantic_core.create_evidence(
                proposition.id,
                EvidenceStance.SUPPORTS,
                "canonical_dataset_record",
                1.0,
                content=self.english,
            ))
        metadata_parts = []
        if self.modality is not None:
            metadata_parts.append(f"modality={self.modality}")
        if self.temporality is not None:
            metadata_parts.append(f"temporality={self.temporality}")
        if self.ambiguity is not None:
            metadata_parts.append(f"ambiguity={self.ambiguity}")
        if metadata_parts and self.communicative_act == CommunicativeAct.ASSERTION:
            evidence.append(
                semantic_core.create_evidence(
                    proposition.id,
                    EvidenceStance.SUPPORTS,
                    "canonical_dataset_metadata",
                    1.0,
                    content="; ".join(metadata_parts),
                )
            )
        return semantic_core, proposition, tuple(evidence)


def validate_dataset_record(record: DatasetRecord) -> None:
    """Validate a canonical record against the dataset schema.

    The check ensures the record is structurally coherent: a valid act label,
    non-empty text, a graph that contains a matching canonical edge, and a
    reified statement whose subject/predicate/object align with the graph.
    """
    if not isinstance(record, DatasetRecord):
        raise TypeError("record must be a DatasetRecord")
    if not record.english.strip():
        raise ValueError("record english text must not be empty")
    if record.communicative_act not in CommunicativeAct:
        raise ValueError(f"unsupported communicative act: {record.communicative_act}")
    if not isinstance(record.graph, CanonicalGraph):
        raise TypeError("record graph must be a CanonicalGraph")
    if not isinstance(record.reified, ReifiedStatement):
        raise TypeError("record reified statement must be a ReifiedStatement")
    record.graph.canonical_key()
    record.reified.canonical_key()
    for field_name in ("negation", "modality", "temporality"):
        record_value = getattr(record, field_name)
        statement_value = getattr(record.reified, field_name)
        if (
            record_value is not None
            and statement_value is not None
            and str(record_value).upper() != str(statement_value).upper()
        ):
            raise ValueError(f"record and reified {field_name} values disagree")
    if (
        record.context is not None
        and record.reified.context is not None
        and canonicalize_text(record.context) != canonicalize_text(record.reified.context)
    ):
        raise ValueError("record and reified context values disagree")
    node_ids = [node.id for node in record.graph.nodes]
    if len(node_ids) != len(set(node_ids)):
        raise ValueError("graph contains duplicate node IDs")
    node_id_set = set(node_ids)
    if any(edge.subject not in node_id_set or edge.object not in node_id_set for edge in record.graph.edges):
        raise ValueError("graph contains an edge with an undeclared endpoint")
    unsupported_relations = sorted({
        edge.relation
        for edge in record.graph.edges
        if edge.relation not in SUPPORTED_OPERATORS
        and edge.relation != "ARGUMENT"
    })
    if unsupported_relations:
        raise ValueError(
            "graph contains unsupported semantic relations: "
            + ", ".join(unsupported_relations)
        )
    if record.expression is None:
        if record.reified.predicate in _PROPOSITION_UNARY_OPERATORS | {
            "AMBIGUOUS", "AND", "OR"
        }:
            raise ValueError(
                f"{record.reified.predicate} requires a compositional semantic expression"
            )
        graph_edges = {
            (edge.subject, edge.relation, edge.object)
            for edge in record.graph.edges
        }
        expected_edge = (
            record.reified.subject,
            record.reified.predicate,
            record.reified.object,
        )
        if len(record.graph.edges) != 1 or graph_edges != {expected_edge}:
            raise ValueError(
                "a flat reified statement must match the graph's single edge: "
                f"{record.reified.subject} {record.reified.predicate} {record.reified.object}"
            )
        endpoint_ids = {
            endpoint
            for edge in record.graph.edges
            for endpoint in (edge.subject, edge.object)
        }
        if node_id_set != endpoint_ids:
            raise ValueError("flat graph contains undeclared or isolated nodes")
        edge_properties = record.graph.edges[0].properties
        metadata_pairs = (
            ("confidence", record.reified.confidence),
            ("source", record.reified.source),
            ("context", record.reified.context or record.context),
            ("negation", record.reified.negation or record.negation),
            ("modality", record.reified.modality or record.modality),
            ("temporality", record.reified.temporality or record.temporality),
        )
        for key, statement_value in metadata_pairs:
            if key in edge_properties and edge_properties[key] != statement_value:
                raise ValueError(
                    f"graph edge and reified {key} metadata disagree"
                )
        metadata_containers = (
            *(node.properties for node in record.graph.nodes),
            *(edge.properties for edge in record.graph.edges),
            record.graph.properties,
        )
        reified_metadata = {
            "confidence": record.reified.confidence,
            "source": record.reified.source,
            "context": record.reified.context or record.context,
            "negation": record.reified.negation or record.negation,
            "modality": record.reified.modality or record.modality,
            "temporality": record.reified.temporality or record.temporality,
        }
        for properties in metadata_containers:
            for key, graph_value in properties.items():
                normalized_key = str(key).casefold()
                if normalized_key not in _METADATA_KEYS:
                    continue
                if normalized_key in reified_metadata:
                    statement_value = reified_metadata[normalized_key]
                elif normalized_key == "provenance":
                    statement_value = record.reified.provenance
                else:
                    statement_value = record.reified.provenance.get(normalized_key)
                if statement_value is None or (
                    _canonical_property_value(graph_value)
                    != _canonical_property_value(statement_value)
                ):
                    raise ValueError(
                        f"graph and reified {normalized_key} metadata disagree"
                    )
    else:
        nested_expression_ids: set[str] = set()

        def collect_expression_ids(expression: SemanticExpression) -> None:
            nested_expression_ids.add(_expression_term_id(expression))
            for argument in expression.arguments:
                if isinstance(argument, SemanticExpression):
                    collect_expression_ids(argument)

        collect_expression_ids(record.expression)
        if nested_expression_ids & set(record.entity_references):
            raise ValueError(
                "entity references cannot alias nested-proposition IDs"
            )
        expected_fields = expression_reified_fields(record.expression)
        actual_fields = (
            record.reified.subject,
            record.reified.predicate,
            record.reified.object,
        )
        if actual_fields != expected_fields:
            raise ValueError(
                f"reified root {actual_fields!r} does not match semantic expression {expected_fields!r}"
            )
        if record.graph.canonical_key() != graph_from_expression(record.expression).canonical_key():
            raise ValueError("property graph does not match semantic expression projection")
    if record.ambiguity == "CONFLICTED" and len(record.alternatives) < 2:
        raise ValueError("CONFLICTED records require at least two semantic alternatives")
    if record.alternatives and record.ambiguity is None:
        raise ValueError("semantic alternatives require an explicit ambiguity label")
    if record.alternatives and (
        record.expression is None or record.expression.operator != "AMBIGUOUS"
    ):
        raise ValueError("multiple readings must be represented by an AMBIGUOUS expression")
    if record.expression is not None and record.expression.operator == "AMBIGUOUS":
        if record.ambiguity is None or not record.alternatives:
            raise ValueError("AMBIGUOUS expressions require an ambiguity label and alternatives")
        expression_readings = tuple(sorted(
            (argument.canonical_key() for argument in record.expression.arguments
             if isinstance(argument, SemanticExpression)),
            key=repr,
        ))
        alternative_readings = tuple(sorted(
            (item.canonical_key() for item in record.alternatives),
            key=repr,
        ))
        if expression_readings != alternative_readings:
            raise ValueError("AMBIGUOUS expression operands must match its alternatives")
    alternative_keys = [alternative.canonical_key() for alternative in record.alternatives]
    if len(alternative_keys) != len(set(alternative_keys)):
        raise ValueError("semantic alternatives must be distinct")


CanonicalRecord = DatasetRecord
GraphRecord = CanonicalGraph
Statement = ReifiedStatement


def _record_expression(record: DatasetRecord) -> SemanticExpression:
    if record.expression is not None:
        return record.expression
    if record.reified.predicate in _PROPOSITION_UNARY_OPERATORS | {
        "AMBIGUOUS", "AND", "OR"
    }:
        raise ValueError(
            f"{record.reified.predicate} requires a compositional semantic expression"
        )
    return SemanticExpression(
        record.reified.predicate,
        (record.reified.subject, record.reified.object),
    )


def _semantic_graph_properties(properties: Mapping[str, Any]) -> tuple[tuple[str, Any], ...]:
    return tuple(sorted(
        (
            (str(key), _canonical_property_value(value))
            for key, value in properties.items()
            if str(key).casefold() not in _METADATA_KEYS
        ),
        key=repr,
    ))


def _graph_structure_key(graph: CanonicalGraph) -> tuple[Any, ...]:
    nodes = tuple(sorted(
        (
            (
                node.id,
                node.kind,
                _semantic_graph_properties(node.properties),
            )
            for node in graph.nodes
        ),
        key=repr,
    ))
    edges = []
    for edge in graph.edges:
        normalized = (
            CanonicalEdge(edge.object, "BEFORE", edge.subject, edge.properties)
            if edge.relation == "AFTER"
            else edge
        )
        edges.append((
            normalized.subject,
            normalized.relation,
            normalized.object,
            _semantic_graph_properties(normalized.properties),
        ))
    return nodes, tuple(sorted(edges, key=repr)), _semantic_graph_properties(graph.properties)


def _graph_metadata_matches(expected: CanonicalGraph, predicted: CanonicalGraph) -> bool:
    expected_nodes = {node.id: node for node in expected.nodes}
    predicted_nodes = {node.id: node for node in predicted.nodes}
    for node_id, expected_node in expected_nodes.items():
        expected_metadata = {
            key: value
            for key, value in expected_node.properties.items()
            if str(key).casefold() in _METADATA_KEYS
        }
        actual_node = predicted_nodes.get(node_id)
        if expected_metadata and (
            actual_node is None
            or any(
                key not in actual_node.properties
                or _canonical_property_value(actual_node.properties[key])
                != _canonical_property_value(value)
                for key, value in expected_metadata.items()
            )
        ):
            return False

    def edge_identity(edge: CanonicalEdge) -> tuple[Any, ...]:
        normalized = (
            CanonicalEdge(edge.object, "BEFORE", edge.subject, edge.properties)
            if edge.relation == "AFTER"
            else edge
        )
        return (
            normalized.subject,
            normalized.relation,
            normalized.object,
            _semantic_graph_properties(normalized.properties),
        )

    predicted_by_identity: dict[tuple[Any, ...], list[CanonicalEdge]] = {}
    for edge in predicted.edges:
        predicted_by_identity.setdefault(edge_identity(edge), []).append(edge)
    for expected_edge in expected.edges:
        metadata = {
            key: value
            for key, value in expected_edge.properties.items()
            if str(key).casefold() in _METADATA_KEYS
        }
        if not metadata:
            continue
        candidates = predicted_by_identity.get(edge_identity(expected_edge), ())
        if not any(all(
            key in candidate.properties
            and _canonical_property_value(candidate.properties[key])
            == _canonical_property_value(value)
            for key, value in metadata.items()
        ) for candidate in candidates):
            return False

    expected_graph_metadata = {
        key: value
        for key, value in expected.properties.items()
        if str(key).casefold() in _METADATA_KEYS
    }
    return all(
        key in predicted.properties
        and _canonical_property_value(predicted.properties[key])
        == _canonical_property_value(value)
        for key, value in expected_graph_metadata.items()
    )


def _expression_entities(expression: SemanticExpression) -> set[str]:
    entities: set[str] = set()
    for argument in expression.arguments:
        if isinstance(argument, SemanticExpression):
            entities.update(_expression_entities(argument))
        else:
            entities.add(argument)
    return entities


def _expression_relations(expression: SemanticExpression) -> set[str]:
    relations = {expression.operator}
    for argument in expression.arguments:
        if isinstance(argument, SemanticExpression):
            relations.update(_expression_relations(argument))
    return relations


def _question_variables(
    expression: SemanticExpression,
) -> tuple[tuple[tuple[int, ...], str], ...]:
    variables: list[tuple[tuple[int, ...], str]] = []

    def visit(current: SemanticExpression, path: tuple[int, ...] = ()) -> None:
        for index, argument in enumerate(current.arguments):
            argument_path = path + (index,)
            if isinstance(argument, SemanticExpression):
                visit(argument, argument_path)
            elif argument.startswith("?"):
                variables.append((argument_path, argument))

    visit(expression)
    return tuple(sorted(variables))


def _is_partial_expression(
    expected: SemanticExpression,
    predicted: SemanticExpression,
) -> bool:
    if expected.operator != predicted.operator or len(expected.arguments) != len(predicted.arguments):
        return False
    found_unbound = False
    for expected_argument, predicted_argument in zip(expected.arguments, predicted.arguments):
        if isinstance(expected_argument, SemanticExpression):
            if not isinstance(predicted_argument, SemanticExpression):
                return False
            partial = _is_partial_expression(expected_argument, predicted_argument)
            if not partial and expected_argument.canonical_key() != predicted_argument.canonical_key():
                return False
            found_unbound = found_unbound or partial
        elif isinstance(predicted_argument, SemanticExpression):
            return False
        elif predicted_argument.startswith("?") and not expected_argument.startswith("?"):
            found_unbound = True
        elif expected_argument != predicted_argument:
            return False
    return found_unbound


def _compare_expressions(
    expected: SemanticExpression,
    predicted: SemanticExpression,
) -> str:
    if expected.canonical_key() == predicted.canonical_key():
        return "MATCH"

    if expected.operator == "AMBIGUOUS":
        if predicted.operator == "AMBIGUOUS":
            expected_alternatives = {
                argument.canonical_key()
                for argument in expected.arguments
                if isinstance(argument, SemanticExpression)
            }
            predicted_alternatives = {
                argument.canonical_key()
                for argument in predicted.arguments
                if isinstance(argument, SemanticExpression)
            }
            if predicted_alternatives < expected_alternatives:
                return "INCOMPLETE"
            for expected_alternative in expected.arguments:
                if not isinstance(expected_alternative, SemanticExpression):
                    continue
                if any(
                    _compare_expressions(expected_alternative, predicted_alternative)
                    == "INCOMPLETE"
                    for predicted_alternative in predicted.arguments
                    if isinstance(predicted_alternative, SemanticExpression)
                ):
                    return "INCOMPLETE"
            return "MISMATCH"

        comparisons = (
            _compare_expressions(alternative, predicted)
            for alternative in expected.arguments
            if isinstance(alternative, SemanticExpression)
        )
        results = tuple(comparisons)
        if "MATCH" in results or "ALTERNATIVE" in results:
            return "ALTERNATIVE"
        if "INCOMPLETE" in results:
            return "INCOMPLETE"
        return "MISMATCH"

    if (
        expected.operator != predicted.operator
        or len(expected.arguments) != len(predicted.arguments)
    ):
        return (
            "INCOMPLETE"
            if _is_partial_expression(expected, predicted)
            else "MISMATCH"
        )

    if expected.operator in _COMMUTATIVE_OPERATORS:
        expected_arguments = tuple(
            argument for argument in expected.arguments
            if isinstance(argument, SemanticExpression)
        )
        predicted_arguments = tuple(
            argument for argument in predicted.arguments
            if isinstance(argument, SemanticExpression)
        )
        comparisons = tuple(
            tuple(
                _compare_expressions(left, right)
                for right in predicted_arguments
            )
            for left in expected_arguments
        )
        assigned: dict[int, tuple[int, str]] = {}
        for tier, accepted_status in enumerate(("MATCH", "ALTERNATIVE", "INCOMPLETE")):
            owner_tier: dict[int, int] = {}

            def assign(expected_index: int, visited: set[int]) -> bool:
                for predicted_index, status in enumerate(comparisons[expected_index]):
                    if status != accepted_status or predicted_index in visited:
                        continue
                    visited.add(predicted_index)
                    current = assigned.get(predicted_index)
                    if current is None or (
                        owner_tier.get(predicted_index) == tier
                        and assign(current[0], visited)
                    ):
                        assigned[predicted_index] = (
                            expected_index,
                            accepted_status,
                        )
                        owner_tier[predicted_index] = tier
                        return True
                return False

            expected_order = sorted(
                range(len(expected_arguments)),
                key=lambda index: sum(
                    status == accepted_status
                    for status in comparisons[index]
                ),
            )
            for expected_index in expected_order:
                if any(
                    current_expected == expected_index
                    for current_expected, _ in assigned.values()
                ):
                    continue
                assign(expected_index, set())

        if len(assigned) != len(expected_arguments):
            return "MISMATCH"
        statuses = tuple(status for _, status in assigned.values())
        if "INCOMPLETE" in statuses:
            return "INCOMPLETE"
        if "ALTERNATIVE" in statuses:
            return "ALTERNATIVE"
        return "MATCH"

    argument_results: list[str] = []
    for expected_argument, predicted_argument in zip(
        expected.arguments,
        predicted.arguments,
    ):
        if isinstance(expected_argument, SemanticExpression):
            if not isinstance(predicted_argument, SemanticExpression):
                return "MISMATCH"
            argument_results.append(
                _compare_expressions(expected_argument, predicted_argument)
            )
        elif isinstance(predicted_argument, SemanticExpression):
            return "MISMATCH"
        elif predicted_argument.startswith("?") and not expected_argument.startswith("?"):
            argument_results.append("INCOMPLETE")
        elif expected_argument != predicted_argument:
            return "MISMATCH"
        else:
            argument_results.append("MATCH")

    if "MISMATCH" in argument_results:
        return "MISMATCH"
    if "INCOMPLETE" in argument_results:
        return "INCOMPLETE"
    if "ALTERNATIVE" in argument_results:
        return "ALTERNATIVE"
    return "MATCH"


class SemanticCanonicalizer:
    """Helpers for deterministic canonicalization and comparison."""

    @staticmethod
    def normalize_relation(value: str | None) -> str:
        return normalize_relation(value)

    @staticmethod
    def entity_id(value: str | None) -> str:
        return canonical_entity_id(value)

    @staticmethod
    def canonical_graph(graph: CanonicalGraph | Iterable[tuple[str, str, str]]) -> CanonicalGraph:
        if isinstance(graph, CanonicalGraph):
            return graph
        return CanonicalGraph.from_edges(graph)

    @staticmethod
    def canonical_record(record: DatasetRecord) -> DatasetRecord:
        return record

    @staticmethod
    def expression_key(record: DatasetRecord) -> tuple[Any, ...]:
        return _record_expression(record).canonical_key()

    @staticmethod
    def semantic_equivalence_key(record: DatasetRecord) -> tuple[Any, ...]:
        """Return the meaning key, excluding record IDs and provenance metadata.

        IDs, display labels, known provenance metadata, and graph ordering are
        excluded. Semantic expressions and flat binary records share the same
        operator/argument key. Argument order is retained except for logical
        commutative operators; AFTER is normalized to inverse BEFORE.
        """
        return (
            record.communicative_act.value,
            SemanticCanonicalizer.content_key(record),
        )

    @staticmethod
    def content_key(record: DatasetRecord) -> tuple[Any, ...]:
        """Return semantic content independent of the communicative act and IDs."""
        return (
            SemanticCanonicalizer.expression_key(record),
            canonicalize_text(record.context or record.reified.context),
            (record.negation or record.reified.negation or "AFFIRMATIVE").upper(),
            (record.modality or record.reified.modality or "NONE").upper(),
            (record.temporality or record.reified.temporality or "PRESENT").upper(),
            record.ambiguity or "NONE",
            tuple(sorted((item.canonical_key() for item in record.alternatives), key=repr)),
        )


@dataclass(frozen=True)
class GradeBreakdown:
    communicative_act: bool
    entities: bool
    relations: bool
    graph_structure: bool
    reification: bool
    negation: bool
    modality: bool
    temporality: bool
    question_variable: bool = False
    ambiguity: bool = False
    overall: bool = False
    errors: tuple[str, ...] = ()
    valid_structure: bool = False
    semantic_correspondence: bool = False
    status: str = "MISMATCH"

    def summary(self) -> str:
        lines = [
            f"STRUCTURE: {'PASS' if self.valid_structure else 'FAIL'}",
            f"SEMANTIC_CORRESPONDENCE: {'PASS' if self.semantic_correspondence else 'FAIL'}",
            f"ACT: {'PASS' if self.communicative_act else 'FAIL'}",
            f"ENTITIES: {'PASS' if self.entities else 'FAIL'}",
            f"RELATIONS: {'PASS' if self.relations else 'FAIL'}",
            f"GRAPH: {'PASS' if self.graph_structure else 'FAIL'}",
            f"REIFICATION: {'PASS' if self.reification else 'FAIL'}",
            f"NEGATION: {'PASS' if self.negation else 'FAIL'}",
            f"MODALITY: {'PASS' if self.modality else 'FAIL'}",
            f"TEMPORALITY: {'PASS' if self.temporality else 'FAIL'}",
            f"QUESTION_VARIABLE: {'PASS' if self.question_variable else 'FAIL'}",
            f"AMBIGUITY: {'PASS' if self.ambiguity else 'FAIL'}",
            f"STATUS: {self.status}",
        ]
        if self.errors:
            lines.append("Errors:")
            lines.extend(f"  - {item}" for item in self.errors)
        return "\n".join(lines)


class SemanticGrader:
    """Deterministic, structure-aware grader for Phase 1 dataset records."""

    @staticmethod
    def _entity_ids(record: DatasetRecord) -> set[str]:
        body = _expression_entities(_record_expression(record))
        for entity in record.entity_references:
            body.add(canonical_entity_id(entity))
        return body

    @staticmethod
    def _relation_set(record: DatasetRecord) -> set[str]:
        return _expression_relations(_record_expression(record))

    @staticmethod
    def _graph_key(record: DatasetRecord) -> tuple[Any, ...]:
        return _graph_structure_key(record.graph)

    @staticmethod
    def _metadata_matches(expected: DatasetRecord, predicted: DatasetRecord) -> bool:
        expected_statement = expected.reified
        predicted_statement = predicted.reified
        statement_metadata_matches = all((
            expected_statement.confidence is None
            or expected_statement.confidence == predicted_statement.confidence,
            expected_statement.source is None
            or expected_statement.source == predicted_statement.source,
            expected_statement.context is None
            or expected_statement.context == predicted_statement.context,
            expected_statement.negation is None
            or expected_statement.negation == predicted_statement.negation,
            expected_statement.modality is None
            or expected_statement.modality == predicted_statement.modality,
            expected_statement.temporality is None
            or expected_statement.temporality == predicted_statement.temporality,
            all(
                key in predicted_statement.provenance
                and _canonical_property_value(predicted_statement.provenance[key])
                == _canonical_property_value(value)
                for key, value in expected_statement.provenance.items()
            ),
        ))
        return statement_metadata_matches and _graph_metadata_matches(
            expected.graph,
            predicted.graph,
        )

    def grade(self, expected: DatasetRecord, predicted: DatasetRecord) -> GradeBreakdown:
        errors: list[str] = []
        valid_structure = True
        for label, record in (("expected", expected), ("predicted", predicted)):
            try:
                validate_dataset_record(record)
            except (TypeError, ValueError, KeyError) as exc:
                valid_structure = False
                errors.append(f"{label} record is invalid: {exc}")

        if not valid_structure:
            status = (
                "UNSUPPORTED"
                if any("unsupported" in error.casefold() for error in errors)
                else "INVALID"
            )
            return GradeBreakdown(
                communicative_act=False,
                entities=False,
                relations=False,
                graph_structure=False,
                reification=False,
                negation=False,
                modality=False,
                temporality=False,
                question_variable=False,
                ambiguity=False,
                overall=False,
                errors=tuple(errors),
                valid_structure=False,
                semantic_correspondence=False,
                status=status,
            )

        expected_acts = expected.communicative_act.value
        predicted_acts = predicted.communicative_act.value
        act_match = expected_acts == predicted_acts
        entities_match = self._entity_ids(expected) == self._entity_ids(predicted)
        relations_match = self._relation_set(expected) == self._relation_set(predicted)
        graph_match = self._graph_key(expected) == self._graph_key(predicted)
        expected_expression = _record_expression(expected)
        predicted_expression = _record_expression(predicted)
        question_variable_match = (
            _question_variables(expected_expression)
            == _question_variables(predicted_expression)
        )
        negation_match = (
            (expected.negation or expected.reified.negation or "AFFIRMATIVE").upper()
            == (predicted.negation or predicted.reified.negation or "AFFIRMATIVE").upper()
        )
        modality_match = (
            (expected.modality or expected.reified.modality or "NONE").upper()
            == (predicted.modality or predicted.reified.modality or "NONE").upper()
        )
        temporality_match = (
            (expected.temporality or expected.reified.temporality or "PRESENT").upper()
            == (predicted.temporality or predicted.reified.temporality or "PRESENT").upper()
        )
        ambiguity_match = (expected.ambiguity or "NONE") == (predicted.ambiguity or "NONE")
        ambiguity_match = ambiguity_match and tuple(
            sorted((item.canonical_key() for item in expected.alternatives), key=repr)
        ) == tuple(sorted((item.canonical_key() for item in predicted.alternatives), key=repr))
        metadata_match = self._metadata_matches(expected, predicted)
        exact_fields_match = (
            expected_expression.canonical_key()
            == predicted_expression.canonical_key()
        )
        reification_match = exact_fields_match and metadata_match
        expression_comparison = _compare_expressions(
            expected_expression,
            predicted_expression,
        )
        semantic_correspondence = (
            SemanticCanonicalizer.semantic_equivalence_key(expected)
            == SemanticCanonicalizer.semantic_equivalence_key(predicted)
        )

        same_scope = (
            SemanticCanonicalizer.content_key(expected)[1:5]
            == SemanticCanonicalizer.content_key(predicted)[1:5]
        )
        alternative_match = (
            expression_comparison == "ALTERNATIVE"
            and act_match
            and metadata_match
            and same_scope
        )
        incomplete_match = (
            expression_comparison == "INCOMPLETE"
            and act_match
            and same_scope
        )

        if alternative_match:
            semantic_correspondence = True
            graph_match = True
            reification_match = True
            ambiguity_match = True
            entities_match = True
            relations_match = True
            question_variable_match = True

        if incomplete_match:
            errors.append(
                "predicted interpretation is incomplete or leaves an expected alternative unresolved"
            )
        overall = (
            valid_structure
            and semantic_correspondence
            and graph_match
            and reification_match
            and question_variable_match
        )
        if not act_match:
            errors.append(f"communicative act mismatch: expected {expected_acts} but got {predicted_acts}")
        if not entities_match:
            errors.append("entity set mismatch")
        if not relations_match:
            errors.append(
                f"relation mismatch: expected {sorted(self._relation_set(expected))}, got {sorted(self._relation_set(predicted))}"
            )
        if not graph_match:
            errors.append("graph topology mismatch")
        if not reification_match:
            errors.append(
                f"reified statement mismatch: expected {expected.reified.subject} {expected.reified.predicate} {expected.reified.object}, "
                f"got {predicted.reified.subject} {predicted.reified.predicate} {predicted.reified.object}"
            )
        if not question_variable_match:
            errors.append("question variable mismatch")
        if not negation_match:
            errors.append(
                f"negation mismatch: expected {expected.reified.negation or 'AFFIRMATIVE'}, got {predicted.reified.negation or 'AFFIRMATIVE'}"
            )
        if not modality_match:
            errors.append(
                f"modality mismatch: expected {expected.reified.modality or 'NONE'}, got {predicted.reified.modality or 'NONE'}"
            )
        if not temporality_match:
            errors.append(
                f"temporality mismatch: expected {expected.reified.temporality or 'PRESENT'}, got {predicted.reified.temporality or 'PRESENT'}"
            )
        if not ambiguity_match:
            errors.append(
                f"ambiguity mismatch: expected {expected.ambiguity or 'NONE'}, got {predicted.ambiguity or 'NONE'}"
            )
        if not metadata_match:
            errors.append("expected provenance or graph metadata is missing or disagrees")
        status = (
            "ALTERNATIVE"
            if alternative_match
            else "MATCH"
            if overall
            else "INCOMPLETE"
            if incomplete_match
            else "MISMATCH"
        )
        if alternative_match:
            errors.append("predicted interpretation matches an explicitly listed alternative")
        return GradeBreakdown(
            communicative_act=act_match,
            entities=entities_match,
            relations=relations_match,
            graph_structure=graph_match,
            reification=reification_match,
            negation=negation_match,
            modality=modality_match,
            temporality=temporality_match,
            question_variable=question_variable_match,
            ambiguity=ambiguity_match,
            overall=overall,
            errors=tuple(errors),
            valid_structure=valid_structure,
            semantic_correspondence=semantic_correspondence,
            status=status,
        )

    @staticmethod
    def semantic_equivalent(expected: DatasetRecord, predicted: DatasetRecord) -> bool:
        """Return strict canonical equivalence, not acceptance of an ambiguity."""
        validate_dataset_record(expected)
        validate_dataset_record(predicted)
        return (
            SemanticCanonicalizer.semantic_equivalence_key(expected)
            == SemanticCanonicalizer.semantic_equivalence_key(predicted)
        )

    @staticmethod
    def minimal_pair_key(record: DatasetRecord) -> tuple[Any, ...]:
        """Key semantic minimal pairs independent of act and surface wording."""
        return SemanticCanonicalizer.content_key(record)


def split_dataset(
    records: Iterable[DatasetRecord],
    *,
    validation_ratio: float = 0.2,
    test_ratio: float = 0.2,
    seed: int = 0,
) -> dict[str, list[DatasetRecord]]:
    """Deterministic, leakage-safe split for Phase 1 dataset generation.

    The grouping heuristic keeps near-template families together so a semantic
    minimal pair stays in a single split. The split is deterministic because it is
    based on a hash of the canonical record and a fixed RNG seed.
    """

    if not 0.0 < validation_ratio < 1.0 or not 0.0 < test_ratio < 1.0:
        raise ValueError("validation_ratio and test_ratio must be strictly between 0 and 1")
    if validation_ratio + test_ratio >= 1.0:
        raise ValueError("validation_ratio + test_ratio must be below 1.0")

    records = tuple(records)
    for record in records:
        validate_dataset_record(record)
    record_ids = [record.id for record in records]
    if len(record_ids) != len(set(record_ids)):
        raise ValueError("dataset record IDs must be unique before splitting")
    parents = list(range(len(records)))

    def find(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    def union(first: int, second: int) -> None:
        first_root = find(first)
        second_root = find(second)
        if first_root != second_root:
            parents[max(first_root, second_root)] = min(first_root, second_root)

    semantic_owner: dict[tuple[Any, ...], int] = {}
    paraphrase_owner: dict[str, int] = {}
    for index, record in enumerate(records):
        semantic_key = SemanticCanonicalizer.content_key(record)
        if semantic_key in semantic_owner:
            union(index, semantic_owner[semantic_key])
        else:
            semantic_owner[semantic_key] = index
        if record.paraphrase_group is not None:
            normalized_group = canonicalize_text(record.paraphrase_group)
            if normalized_group in paraphrase_owner:
                union(index, paraphrase_owner[normalized_group])
            else:
                paraphrase_owner[normalized_group] = index

    grouped: dict[int, list[DatasetRecord]] = {}
    for index, record in enumerate(records):
        grouped.setdefault(find(index), []).append(record)

    families = list(grouped.values())
    family_hash = lambda family: hashlib.sha256(
        (str(seed) + repr(sorted(record.id for record in family))).encode("utf-8")
    ).hexdigest()
    families.sort(key=family_hash)
    total = len(records)
    targets = {
        "train": total * (1.0 - validation_ratio - test_ratio),
        "validation": total * validation_ratio,
        "test": total * test_ratio,
    }
    split_map: dict[str, list[DatasetRecord]] = {"train": [], "validation": [], "test": []}
    for family in families:
        deficits = {
            name: targets[name] - len(split_map[name])
            for name in split_map
        }
        selected = max(
            split_map,
            key=lambda name: (deficits[name], -("train", "validation", "test").index(name)),
        )
        split_map[selected].extend(family)

    for split_name in split_map:
        split_map[split_name].sort(key=lambda record: record.id)
    return split_map


def _make_record(
    *,
    record_id: str,
    english: str,
    communicative_act: str,
    subject: str,
    relation: str,
    obj: str,
    negation: str | None = None,
    modality: str | None = None,
    temporality: str | None = None,
    context: str | None = None,
    notes: str | None = None,
) -> DatasetRecord:
    subject_id = canonical_entity_id(subject)
    object_id = canonical_entity_id(obj)
    edge = CanonicalEdge(subject_id, relation, object_id)
    graph = CanonicalGraph.from_edges((edge,))
    reified = ReifiedStatement(
        subject_id,
        relation,
        object_id,
        negation=negation,
        modality=modality,
        temporality=temporality,
        context=context,
    )
    return DatasetRecord(
        id=record_id,
        english=english,
        communicative_act=communicative_act,
        graph=graph,
        reified=reified,
        context=context,
        negation=negation,
        modality=modality,
        temporality=temporality,
        notes=notes,
    )


def _record_from_expression(
    *,
    record_id: str,
    english: str,
    communicative_act: CommunicativeAct,
    expression: SemanticExpression,
    context: str | None = None,
    negation: str | None = None,
    modality: str | None = None,
    temporality: str | None = None,
    ambiguity: str | None = None,
    alternatives: tuple[SemanticExpression, ...] = (),
    paraphrase_group: str | None = None,
) -> DatasetRecord:
    subject, predicate, obj = expression_reified_fields(expression)
    graph = graph_from_expression(expression)
    statement = ReifiedStatement(
        subject,
        predicate,
        obj,
        context=context,
        negation=negation,
        modality=modality,
        temporality=temporality,
    )
    return DatasetRecord(
        id=record_id,
        english=english,
        communicative_act=communicative_act,
        graph=graph,
        reified=statement,
        context=context,
        negation=negation,
        modality=modality,
        temporality=temporality,
        ambiguity=ambiguity,
        expression=expression,
        alternatives=alternatives,
        paraphrase_group=paraphrase_group,
    )


def phase1_hand_checked_examples() -> tuple[DatasetRecord, ...]:
    """Return a small curated fixture set; this does not generate training data."""
    bee_can_fly = SemanticExpression("CAN", ("bee", "fly"))
    nested_belief = SemanticExpression(
        "BELIEVES",
        ("Alice", SemanticExpression("HAS", ("Mars", "life"))),
    )
    reading_owns = SemanticExpression("OWNS", ("Alex", "bicycle"))
    reading_borrows = SemanticExpression("BORROWS", ("Alex", "bicycle"))
    ambiguous_expression = SemanticExpression(
        "AMBIGUOUS",
        (reading_owns, reading_borrows),
    )
    return (
        _record_from_expression(
            record_id="phase1-bee-assertion",
            english="The bee can fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            expression=bee_can_fly,
            paraphrase_group="bee-can-fly",
        ),
        _record_from_expression(
            record_id="phase1-bee-question",
            english="Can the bee fly?",
            communicative_act=CommunicativeAct.QUESTION,
            expression=bee_can_fly,
            paraphrase_group="bee-can-fly",
        ),
        _record_from_expression(
            record_id="phase1-alice-command",
            english="Please open the door.",
            communicative_act=CommunicativeAct.COMMAND,
            expression=SemanticExpression("OPENS", ("you", "door")),
            modality="IMPERATIVE",
        ),
        _record_from_expression(
            record_id="phase1-greeting",
            english="Hello!",
            communicative_act=CommunicativeAct.OTHER,
            expression=SemanticExpression("GREET", ("speaker", "listener")),
            context="social",
        ),
        _record_from_expression(
            record_id="phase1-negation",
            english="The bee cannot fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            expression=SemanticExpression("NOT", (bee_can_fly,)),
            negation="NEGATED",
        ),
        _record_from_expression(
            record_id="phase1-nested-belief",
            english="Alice believes that Mars has life.",
            communicative_act=CommunicativeAct.ASSERTION,
            expression=nested_belief,
        ),
        _record_from_expression(
            record_id="phase1-temporal-before",
            english="The door opened before the alarm rang.",
            communicative_act=CommunicativeAct.ASSERTION,
            expression=SemanticExpression("BEFORE", ("door_opening", "alarm_ringing")),
            temporality="PAST",
        ),
        _record_from_expression(
            record_id="phase1-ambiguous-possession",
            english="Alex has the bicycle.",
            communicative_act=CommunicativeAct.ASSERTION,
            expression=ambiguous_expression,
            ambiguity="PROVISIONAL",
            alternatives=(reading_owns, reading_borrows),
        ),
        _record_from_expression(
            record_id="phase1-argument-order",
            english="Bob likes Alice.",
            communicative_act=CommunicativeAct.ASSERTION,
            expression=SemanticExpression("LIKES", ("Bob", "Alice")),
        ),
    )


def _phase2_assertion_records(target_count: int = 10_000) -> list[DatasetRecord]:
    records: list[DatasetRecord] = []
    subjects = [
        "alice", "bob", "bee", "bird", "robot", "dog", "cat", "teacher",
        "student", "farmer", "parent", "child", "box", "door", "window",
        "bicycle", "house", "book", "machine", "person", "tree", "river",
        "painter", "chef", "driver", "writer",
    ]
    actions = [
        "fly", "swim", "run", "dance", "sing", "read", "write", "move",
        "hide", "carry", "open", "close", "lift", "repair", "build",
        "inspect", "paint", "travel", "rest", "study", "cook", "repair",
        "listen", "teach", "observe", "garden",
    ]
    types_ = [
        "animal", "person", "robot", "plant", "vehicle", "tool", "furniture",
        "building", "book", "machine", "bird", "pet", "artist", "student",
        "library", "garden", "device", "appliance",
    ]
    properties = [
        "yellow", "small", "heavy", "safe", "quiet", "modern", "warm", "fast",
        "blue", "bright", "clever", "gentle", "curious", "silent", "helpful",
        "reliable", "calm", "simple",
    ]
    places = [
        "house", "garden", "school", "library", "garage", "kitchen", "office",
        "village", "river", "forest", "mountain", "market", "studio", "classroom",
        "platform", "garage",
    ]
    ownership_targets = [
        "bicycle", "book", "dog", "cat", "house", "window", "machine", "box",
        "garden", "boat", "chair", "tablet", "camera", "garden", "laptop",
    ]

    for i, subject in enumerate(subjects):
        for j, action in enumerate(actions):
            for variant in ("positive", "negative", "modal"):
                if len(records) >= target_count:
                    return records
                variant_index = (i + j) % 3
                english = (
                    f"{subject.title()} can {action}."
                    if variant == "positive"
                    else f"{subject.title()} cannot {action}."
                    if variant == "negative"
                    else f"{subject.title()} may {action}."
                )
                records.append(
                    _make_record(
                        record_id=f"assertion-can-{i}-{j}-{variant_index}-{len(records)}",
                        english=english,
                        communicative_act=CommunicativeAct.ASSERTION.value,
                        subject=subject,
                        relation="CAN" if variant != "negative" else "CANNOT",
                        obj=action,
                        negation=None if variant != "negative" else "NEGATED",
                        modality="MAY" if variant == "modal" else None,
                        temporality="PRESENT",
                        notes="assertion_can_family",
                    )
                )

    for i, subject in enumerate(subjects):
        for kind in types_:
            if len(records) >= target_count:
                return records
            records.append(
                _make_record(
                    record_id=f"assertion-is-a-{i}-{len(records)}",
                    english=f"{subject.title()} is a {kind}.",
                    communicative_act=CommunicativeAct.ASSERTION.value,
                    subject=subject,
                    relation="IS_A",
                    obj=kind,
                    temporality="PRESENT",
                    notes="assertion_kind_family",
                )
            )

    for i, subject in enumerate(subjects):
        for prop in properties:
            if len(records) >= target_count:
                return records
            records.append(
                _make_record(
                    record_id=f"assertion-has-property-{i}-{len(records)}",
                    english=f"{subject.title()} is {prop}.",
                    communicative_act=CommunicativeAct.ASSERTION.value,
                    subject=subject,
                    relation="HAS_PROPERTY",
                    obj=prop,
                    temporality="PRESENT",
                    notes="assertion_property_family",
                )
            )

    for i, subject in enumerate(subjects):
        for target in ownership_targets:
            if len(records) >= target_count:
                return records
            records.append(
                _make_record(
                    record_id=f"assertion-owns-{i}-{len(records)}",
                    english=f"{subject.title()} owns a {target}.",
                    communicative_act=CommunicativeAct.ASSERTION.value,
                    subject=subject,
                    relation="OWNS",
                    obj=target,
                    temporality="PRESENT",
                    notes="assertion_ownership_family",
                )
            )

    for i, subject in enumerate(subjects):
        for place in places:
            if len(records) >= target_count:
                return records
            records.append(
                _make_record(
                    record_id=f"assertion-located-{i}-{len(records)}",
                    english=f"{subject.title()} is in the {place}.",
                    communicative_act=CommunicativeAct.ASSERTION.value,
                    subject=subject,
                    relation="LOCATED_IN",
                    obj=place,
                    temporality="PRESENT",
                    notes="assertion_location_family",
                )
            )

    while len(records) < target_count:
        subject = subjects[len(records) % len(subjects)]
        action = actions[(len(records) // len(subjects)) % len(actions)]
        variant = ["positive", "negative", "modal"][len(records) % 3]
        english = (
            f"{subject.title()} can {action}."
            if variant == "positive"
            else f"{subject.title()} cannot {action}."
            if variant == "negative"
            else f"{subject.title()} may {action}."
        )
        records.append(
            _make_record(
                record_id=f"assertion-can-filler-{len(records)}",
                english=english,
                communicative_act=CommunicativeAct.ASSERTION.value,
                subject=subject,
                relation="CAN" if variant != "negative" else "CANNOT",
                obj=action,
                negation=None if variant != "negative" else "NEGATED",
                modality="MAY" if variant == "modal" else None,
                temporality="PRESENT",
                notes="assertion_can_family",
            )
        )
    return records[:target_count]


def _phase2_question_records(target_count: int = 6_000) -> list[DatasetRecord]:
    records: list[DatasetRecord] = []
    subjects = [
        "alice", "bob", "bee", "bird", "robot", "dog", "cat", "teacher",
        "student", "farmer", "box", "door", "window", "bicycle", "house",
        "garden", "library", "river", "market", "painter",
    ]
    actions = ["fly", "swim", "run", "dance", "read", "move", "open", "repair", "build", "teach"]
    ownership_targets = ["bicycle", "book", "dog", "machine", "house", "chair", "camera", "laptop"]

    while len(records) < target_count:
        subject = subjects[len(records) % len(subjects)]
        action = actions[(len(records) // len(subjects)) % len(actions)]
        target = ownership_targets[(len(records) // len(subjects)) % len(ownership_targets)]
        if len(records) % 3 == 0:
            records.append(
                _make_record(
                    record_id=f"question-can-{len(records)}",
                    english=f"Can {subject} {action}?",
                    communicative_act=CommunicativeAct.QUESTION.value,
                    subject=subject,
                    relation="CAN",
                    obj=action,
                    notes="question_yes_no_family",
                )
            )
        elif len(records) % 3 == 1:
            records.append(
                _make_record(
                    record_id=f"question-wh-{len(records)}",
                    english=f"What can {subject} do?",
                    communicative_act=CommunicativeAct.QUESTION.value,
                    subject=subject,
                    relation="CAN",
                    obj="?action",
                    notes="question_variable_family",
                )
            )
        else:
            records.append(
                _make_record(
                    record_id=f"question-location-{len(records)}",
                    english=f"Where is {subject}?",
                    communicative_act=CommunicativeAct.QUESTION.value,
                    subject=subject,
                    relation="LOCATED_IN",
                    obj="?location",
                    notes="question_location_family",
                )
            )
        if len(records) >= target_count:
            break
        records.append(
            _make_record(
                record_id=f"question-owns-{len(records)}",
                english=f"Who owns the {target}?",
                communicative_act=CommunicativeAct.QUESTION.value,
                subject="?owner",
                relation="OWNS",
                obj=target,
                notes="question_ownership_family",
            )
        )
    return records[:target_count]


def _phase2_command_records(target_count: int = 3_000) -> list[DatasetRecord]:
    records: list[DatasetRecord] = []
    agent_pool = ["you", "alice", "bob", "teacher", "student"]
    verbs = ["open", "close", "move", "carry", "repair", "touch", "lift", "place", "paint", "read"]
    targets = ["door", "window", "box", "book", "machine", "crate", "chair", "bicycle", "file", "tool"]

    while len(records) < target_count:
        agent = agent_pool[len(records) % len(agent_pool)]
        verb = verbs[(len(records) // len(agent_pool)) % len(verbs)]
        target = targets[(len(records) * 2 // len(agent_pool)) % len(targets)]
        records.append(
            _make_record(
                record_id=f"command-{len(records)}",
                english=f"Please {verb} the {target}.",
                communicative_act=CommunicativeAct.COMMAND.value,
                subject=agent,
                relation=verb.upper(),
                obj=target,
                modality="POLITE",
                notes="command_family",
            )
        )
    return records[:target_count]


def _phase2_other_records(target_count: int = 1_000) -> list[DatasetRecord]:
    records: list[DatasetRecord] = []
    greetings = [
        "Hello there!",
        "Hi friend!",
        "Good morning!",
        "Thanks!",
        "Please continue.",
        "Well done!",
        "Nice to meet you.",
        "Good luck!",
        "How are you?",
        "Take care!",
    ]
    for index, text in enumerate(greetings * 100):
        record_id = f"other-greeting-{index}"
        records.append(
            DatasetRecord(
                id=record_id,
                english=text,
                communicative_act=CommunicativeAct.OTHER,
                graph=CanonicalGraph.from_edges((CanonicalEdge("speaker", "GREET", "listener"),)),
                reified=ReifiedStatement("speaker", "GREET", "listener", context="social"),
                context="social",
                notes="other_social_family",
            )
        )
        if len(records) >= target_count:
            return records
    return records[:target_count]


def dataset_summary(records: Iterable[DatasetRecord]) -> dict[str, Any]:
    all_records = tuple(records)
    by_act: dict[str, int] = {}
    for record in all_records:
        by_act[record.communicative_act.value] = by_act.get(record.communicative_act.value, 0) + 1

    splits = split_dataset(all_records)
    minimal_pair_groups: dict[tuple[Any, ...], list[DatasetRecord]] = {}
    for record in all_records:
        minimal_pair_groups.setdefault(SemanticGrader.minimal_pair_key(record), []).append(record)
    summary = {
        "total_examples": len(all_records),
        "examples_by_communicative_act": by_act,
        "unique_surface_strings": len({record.english.casefold() for record in all_records}),
        "duplicate_count": len(all_records) - len({record.english.casefold() for record in all_records}),
        "minimal_pair_count": sum(1 for group in minimal_pair_groups.values() if len(group) > 1),
        "ambiguous_example_count": sum(1 for record in all_records if record.ambiguity is not None),
        "train_count": len(splits["train"]),
        "validation_count": len(splits["validation"]),
        "test_count": len(splits["test"]),
    }
    return summary


def generate_phase2_dataset(
    target_examples: int = 20_000,
    *,
    seed: int = 0,
) -> tuple[DatasetRecord, ...]:
    """Explicitly generate and validate a Phase 2 dataset in memory."""
    from eru.knowledge.core.semantic_dataset_generation import (
        GenerationConfig,
        generate_phase2_result,
    )

    return generate_phase2_result(
        GenerationConfig(target_examples=target_examples, seed=seed)
    ).records


__all__ = [
    "CommunicativeAct",
    "CanonicalEdge",
    "CanonicalGraph",
    "CanonicalNode",
    "CanonicalRecord",
    "DatasetRecord",
    "GraphRecord",
    "GradeBreakdown",
    "ReifiedStatement",
    "SemanticExpression",
    "SemanticCanonicalizer",
    "SemanticGrader",
    "Statement",
    "canonical_entity_id",
    "canonicalize_text",
    "expression_reified_fields",
    "generate_phase2_dataset",
    "graph_from_expression",
    "normalize_relation",
    "phase1_hand_checked_examples",
    "split_dataset",
    "validate_dataset_record",
]
