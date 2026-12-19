"""Evidence-based comparison of compositional semantic representations."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterable, Protocol

from eru.language.concepts import normalize_phrase
from eru.language.morphology import MorphologyLearner
from eru.knowledge.graph.relations import relation_closeness
from eru.semantics.semantic import (
    Command,
    AmbiguousInterpretation,
    CompositionalAnalysis,
    Entity,
    EntityComposition,
    Event,
    Fragment,
    Negation,
    Property,
    Proposition,
    Question,
    Reference,
    SemanticCoordination,
    SemanticLink,
    SemanticModifier,
    SemanticResult,
    SemanticSequence,
    StructuralAnalysis,
    SubordinateMeaning,
)


class StructuralComparison(str, Enum):
    IDENTICAL = "IDENTICAL"
    SIMILAR = "SIMILAR"
    DIFFERENT = "DIFFERENT"
    UNKNOWN = "UNKNOWN"


class SimilarityLevel(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    UNKNOWN = "UNKNOWN"


class EquivalenceLevel(str, Enum):
    ESTABLISHED = "ESTABLISHED"
    PROVISIONAL = "PROVISIONAL"
    UNKNOWN = "UNKNOWN"


class CorrespondenceLevel(str, Enum):
    EXACT = "EXACT"
    POSSIBLE = "POSSIBLE"
    DIFFERENT = "DIFFERENT"
    UNKNOWN = "UNKNOWN"


class ComparisonClassification(str, Enum):
    EQUIVALENT = "EQUIVALENT"
    PROVISIONAL = "PROVISIONAL"
    SIMILAR = "SIMILAR"
    STRUCTURALLY_SIMILAR = "STRUCTURALLY_SIMILAR"
    DIFFERENT = "DIFFERENT"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class NormalizedNode:
    """Canonical comparison form; it is not a world-knowledge assertion."""

    kind: str
    symbol: str | None = None
    relation: str | None = None
    children: tuple[tuple[str, NormalizedNode], ...] = ()
    lexical_status: str | None = None
    support_status: str | None = field(default=None, compare=False)
    evidence: tuple[str, ...] = field(default=(), compare=False)
    unresolved: tuple[str, ...] = field(default=(), compare=False)


@dataclass(frozen=True)
class ReadingMatch:
    left_index: int
    right_index: int
    left: NormalizedNode
    right: NormalizedNode
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class SemanticComparison:
    classification: ComparisonClassification
    structural: StructuralComparison
    semantic_similarity: SimilarityLevel
    equivalence: EquivalenceLevel
    contradiction: str
    relation_correspondence: CorrespondenceLevel
    left_status: str
    right_status: str
    normalized_left: tuple[NormalizedNode, ...]
    normalized_right: tuple[NormalizedNode, ...]
    matches: tuple[ReadingMatch, ...]
    evidence: tuple[str, ...]

    def explain(self) -> str:
        lines = [
            f"Classification: {self.classification.value}",
            f"Structural comparison: {self.structural.value}",
            f"Semantic similarity: {self.semantic_similarity.value}",
            f"Equivalence: {self.equivalence.value}",
            f"Contradiction: {self.contradiction}"
            + (
                " (not evaluated by the semantic-comparison layer)"
                if self.contradiction == "UNKNOWN"
                else ""
            ),
            f"Relation correspondence: {self.relation_correspondence.value}",
            f"Input statuses: {self.left_status} / {self.right_status}",
            "Evidence:",
        ]
        lines.extend(f"  - {item}" for item in self.evidence)
        return "\n".join(lines)


class _AlignmentEvidence(Protocol):
    span_a: tuple[str, ...]
    span_b: tuple[str, ...]
    supporting: int
    contradicting: int
    linked_relation: str | None


@dataclass(frozen=True)
class _Reading:
    meaning: Any
    syntax_signature: tuple[Any, ...] | None
    support: float | None
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class _ReadingSet:
    readings: tuple[_Reading, ...]
    status: str


def _normalize(value: Any) -> NormalizedNode:
    if isinstance(value, Entity):
        return NormalizedNode(
            "ENTITY",
            value.name,
            lexical_status=value.lexical_status.value,
        )
    if isinstance(value, EntityComposition):
        children: list[tuple[str, NormalizedNode]] = []
        if value.determiner:
            children.append(("determiner", NormalizedNode("DETERMINER", value.determiner.lower())))
        if value.head is not None:
            children.append(("head", _normalize(value.head)))
        children.extend(
            ("modifier", _normalize(modifier))
            for modifier in value.modifiers
        )
        children.extend(
            ("relation", _normalize(link))
            for link in value.relations
        )
        return NormalizedNode(
            "ENTITY_COMPOSITION",
            children=tuple(children),
            support_status="UNRESOLVED" if value.unresolved else "STRUCTURALLY_SUPPORTED",
            unresolved=value.unresolved,
        )
    if isinstance(value, SemanticModifier):
        return NormalizedNode(
            "MODIFIER",
            children=(
                ("value", _normalize(value.value)),
                ("target", _normalize(value.target)),
            ),
            support_status=value.status,
            evidence=value.evidence,
        )
    if isinstance(value, SemanticLink):
        return NormalizedNode(
            "RELATION",
            relation=value.relation,
            children=(("target", _normalize(value.target)),),
            support_status=value.status,
            evidence=value.evidence,
        )
    if isinstance(value, Proposition):
        return NormalizedNode(
            "PROPOSITION",
            relation=value.relation,
            children=(
                ("subject", _normalize(value.subject)),
                ("object", _normalize(value.object)),
            ),
            support_status=value.status.value,
        )
    if isinstance(value, Property):
        children = ()
        if value.entity is not None:
            children = (("entity", _normalize(value.entity)),)
        return NormalizedNode("PROPERTY", value.name, children=children)
    if isinstance(value, Negation):
        return NormalizedNode("NEGATION", children=(("content", _normalize(value.content)),))
    if isinstance(value, Question):
        return NormalizedNode("QUESTION", children=(("content", _normalize(value.content)),))
    if isinstance(value, Reference):
        return NormalizedNode(
            "REFERENCE",
            value.text,
            children=tuple(
                (f"candidate_{index}", _normalize(candidate))
                for index, candidate in enumerate(value.candidates)
            ),
        )
    if isinstance(value, Event):
        children = []
        if value.actor is not None:
            children.append(("actor", _normalize(value.actor)))
        children.extend(
            (role, _normalize(argument))
            for role, argument in value.arguments
        )
        if value.content is not None:
            children.append(("content", _normalize(value.content)))
        return NormalizedNode("EVENT", value.action, children=tuple(children))
    if isinstance(value, Command):
        return NormalizedNode("COMMAND", value.action)
    if isinstance(value, SemanticCoordination):
        return NormalizedNode(
            "COORDINATION",
            value.conjunction,
            children=tuple(
                (f"conjunct_{index}", _normalize(item))
                for index, item in enumerate(value.conjuncts)
            ),
            support_status=value.status,
        )
    if isinstance(value, SubordinateMeaning):
        children = [("clause", _normalize(value.clause))]
        if value.main_clause is not None:
            children.append(("main_clause", _normalize(value.main_clause)))
        return NormalizedNode(
            "SUBORDINATE",
            value.marker,
            children=tuple(children),
            support_status="UNRESOLVED" if value.unresolved else "STRUCTURALLY_SUPPORTED",
            unresolved=value.unresolved,
        )
    if isinstance(value, SemanticSequence):
        return NormalizedNode(
            value.role,
            children=tuple(
                (f"item_{index}", _normalize(item))
                for index, item in enumerate(value.items)
            ),
        )
    if isinstance(value, Fragment):
        return NormalizedNode("FRAGMENT", children=(("content", _normalize(value.content)),))
    if isinstance(value, str):
        canonical = normalize_phrase(value) or value.strip().upper()
        return NormalizedNode("LEXICAL_ITEM", canonical)
    return NormalizedNode(type(value).__name__.upper())


def _syntax_signature(node: Any) -> tuple[Any, ...] | None:
    if isinstance(node, StructuralAnalysis):
        return None
    role = getattr(node, "role", None)
    if role is None:
        return None
    return (role, tuple(_syntax_signature(child) for child in getattr(node, "children", ())))


def _readings(value: Any) -> _ReadingSet:
    if isinstance(value, SemanticResult):
        status = value.status.value
        value = value.meaning
    else:
        status = "UNKNOWN"
    if isinstance(value, CompositionalAnalysis):
        return _ReadingSet(
            tuple(
                _Reading(
                    item.meaning,
                    _syntax_signature(item.structure),
                    item.support,
                    item.evidence,
                )
                for item in value.readings
            ),
            status,
        )
    if isinstance(value, AmbiguousInterpretation):
        return _ReadingSet(
            tuple(_Reading(item, None, None, ()) for item in value.candidates),
            status,
        )
    return _ReadingSet((_Reading(value, None, None, ()),), status)


def _symbols(node: NormalizedNode) -> set[str]:
    if node.kind == "DETERMINER":
        return set()
    values = {node.symbol} if node.symbol else set()
    for _, child in node.children:
        values.update(_symbols(child))
    return values


def _trace_node(node: NormalizedNode, side: str, path: tuple[str, ...] = ()) -> list[str]:
    location = ".".join(path) or node.kind.lower()
    evidence = []
    if node.support_status:
        evidence.append(f"{side} {location} support status: {node.support_status}")
    if node.lexical_status == "UNKNOWN" and node.symbol:
        evidence.append(f"{side} lexical concept {node.symbol} remains unresolved")
    evidence.extend(
        f"{side} {location} unresolved role: {item}"
        for item in node.unresolved
    )
    evidence.extend(f"{side} {location}: {item}" for item in node.evidence)
    for role, child in node.children:
        evidence.extend(_trace_node(child, side, path + (role,)))
    return evidence


def _relation_nodes(node: NormalizedNode, path: tuple[str, ...] = ()):
    found = []
    if node.kind == "RELATION":
        target = next((child for role, child in node.children if role == "target"), None)
        found.append((path, node.relation, target))
    elif node.kind == "PROPOSITION":
        target = next((child for role, child in node.children if role == "object"), None)
        found.append((path + ("proposition_relation",), node.relation, target))
    for role, child in node.children:
        found.extend(_relation_nodes(child, path + (role,)))
    return found


def _shape(node: NormalizedNode) -> tuple[Any, ...]:
    return (
        node.kind,
        node.relation is not None,
        tuple((role, _shape(child)) for role, child in node.children),
    )


def _shared_anchor(left: NormalizedNode, right: NormalizedNode) -> bool:
    if left.kind != right.kind:
        return False
    if left.kind == "ENTITY_COMPOSITION":
        left_head = next((child for role, child in left.children if role == "head"), None)
        right_head = next((child for role, child in right.children if role == "head"), None)
        return left_head is not None and left_head == right_head
    if left.kind == "PROPOSITION":
        left_subject = next((child for role, child in left.children if role == "subject"), None)
        right_subject = next((child for role, child in right.children if role == "subject"), None)
        return left_subject is not None and left_subject == right_subject and left.relation == right.relation
    if left.kind == "EVENT":
        left_actor = next((child for role, child in left.children if role == "actor"), None)
        right_actor = next((child for role, child in right.children if role == "actor"), None)
        return left.symbol == right.symbol and left_actor is not None and left_actor == right_actor
    return left.symbol is not None and left.symbol == right.symbol


def _relation_correspondence(
    left: NormalizedNode,
    right: NormalizedNode,
) -> tuple[CorrespondenceLevel, tuple[str, ...], bool]:
    left_relations = _relation_nodes(left)
    right_relations = _relation_nodes(right)
    if not left_relations and not right_relations:
        return CorrespondenceLevel.UNKNOWN, ("neither meaning contains an explicit relation link",), False
    if not left_relations or not right_relations:
        return CorrespondenceLevel.UNKNOWN, ("an explicit relation link is present on only one side",), False

    exact = False
    possible = False
    incompatible = False
    evidence: list[str] = []
    for _, left_relation, left_target in left_relations:
        for _, right_relation, right_target in right_relations:
            if left_relation == right_relation:
                exact = True
                if _targets_match(left_target, right_target):
                    evidence.append(f"both readings use {left_relation} with the same normalized target")
                else:
                    evidence.append(f"both readings use relation type {left_relation}")
                continue
            closeness = relation_closeness(left_relation or "", right_relation or "")
            if closeness > 0:
                possible = True
                evidence.append(
                    f"relations {left_relation} and {right_relation} have registered closeness "
                    f"({closeness:.1f}), not implication or equivalence"
                )
                continue
            if {left_relation, right_relation} == {"POSSESSOR", "PREPOSITION_OF"}:
                if _targets_match(left_target, right_target):
                    possible = True
                    evidence.append(
                        "possessor role and generic OF link share a target; correspondence is possible, "
                        "but OF is not defined as possession"
                    )
                continue
            incompatible = True
            evidence.append(
                f"explicit relation labels differ ({left_relation} vs {right_relation}); "
                "no correspondence evidence is registered"
            )
    if exact:
        return CorrespondenceLevel.EXACT, tuple(dict.fromkeys(evidence)), False
    if possible:
        return CorrespondenceLevel.POSSIBLE, tuple(dict.fromkeys(evidence)), False
    if incompatible:
        return CorrespondenceLevel.DIFFERENT, tuple(dict.fromkeys(evidence)), True
    return CorrespondenceLevel.UNKNOWN, tuple(evidence), False


def _targets_match(left: NormalizedNode | None, right: NormalizedNode | None) -> bool:
    if left is None or right is None:
        return left == right
    left_symbols, right_symbols = _symbols(left), _symbols(right)
    return left == right or bool(left_symbols) and left_symbols == right_symbols


def _learned_relation_correspondence(
    left: NormalizedNode,
    right: NormalizedNode,
    alignments: tuple[_AlignmentEvidence, ...],
) -> tuple[str, ...]:
    left_relations = {relation for _, relation, _ in _relation_nodes(left) if relation}
    right_relations = {relation for _, relation, _ in _relation_nodes(right) if relation}
    left_symbols, right_symbols = _symbols(left), _symbols(right)
    for alignment in alignments:
        if alignment.supporting < 1 or alignment.contradicting or not alignment.linked_relation:
            continue
        if alignment.linked_relation in left_relations:
            target_symbols = right_symbols - left_symbols
        elif alignment.linked_relation in right_relations:
            target_symbols = left_symbols - right_symbols
        else:
            continue
        target_tokens = {
            token
            for symbol in target_symbols
            for token in symbol.lower().replace("_", " ").split()
        }
        for span in (alignment.span_a, alignment.span_b):
            span_tokens = set(
                normalize_phrase(" ".join(span)).replace("_", " ").lower().split()
            )
            if len(span_tokens & target_tokens) >= 2:
                return (
                    f"SAL links an aligned span to relation {alignment.linked_relation}; "
                    "matching phrase material occurs in the other reading, so relation correspondence is possible",
                )
    return ()


class SemanticComparator:
    """Compare semantic results without consulting or mutating world knowledge."""

    def compare(
        self,
        left: Any,
        right: Any,
        *,
        morphology: MorphologyLearner | None = None,
        alignments: Iterable[_AlignmentEvidence] = (),
    ) -> SemanticComparison:
        alignments = tuple(alignments)
        left_set, right_set = _readings(left), _readings(right)
        left_readings, right_readings = left_set.readings, right_set.readings
        normalized_left = tuple(_normalize(item.meaning) for item in left_readings)
        normalized_right = tuple(_normalize(item.meaning) for item in right_readings)

        evidence: list[str] = []
        candidates = []
        for li, left_reading in enumerate(left_readings):
            for ri, right_reading in enumerate(right_readings):
                left_node, right_node = normalized_left[li], normalized_right[ri]
                relation, relation_evidence, incompatible = _relation_correspondence(
                    left_node, right_node
                )
                if relation == CorrespondenceLevel.DIFFERENT:
                    learned_relation_evidence = _learned_relation_correspondence(
                        left_node, right_node, alignments
                    )
                    if learned_relation_evidence:
                        relation = CorrespondenceLevel.POSSIBLE
                        incompatible = False
                        relation_evidence += learned_relation_evidence
                left_shape = left_reading.syntax_signature
                right_shape = right_reading.syntax_signature
                if left_shape is None or right_shape is None:
                    structural = StructuralComparison.UNKNOWN
                elif left_shape == right_shape:
                    structural = StructuralComparison.IDENTICAL
                elif left_shape[0] == right_shape[0]:
                    structural = StructuralComparison.SIMILAR
                else:
                    structural = StructuralComparison.DIFFERENT

                same_meaning = left_node == right_node
                left_symbols, right_symbols = _symbols(left_node), _symbols(right_node)
                common_symbols = left_symbols & right_symbols
                symbol_ratio = len(common_symbols) / max(len(left_symbols | right_symbols), 1)
                if same_meaning:
                    semantic_similarity = SimilarityLevel.HIGH
                elif incompatible:
                    semantic_similarity = SimilarityLevel.LOW
                elif relation == CorrespondenceLevel.POSSIBLE and symbol_ratio >= 0.5:
                    semantic_similarity = SimilarityLevel.HIGH
                elif common_symbols and (
                    structural == StructuralComparison.IDENTICAL
                    or left_node.kind == right_node.kind
                ):
                    semantic_similarity = (
                        SimilarityLevel.HIGH
                        if symbol_ratio >= 0.5 or _shared_anchor(left_node, right_node)
                        else SimilarityLevel.MEDIUM
                    )
                elif structural in {StructuralComparison.IDENTICAL, StructuralComparison.SIMILAR}:
                    semantic_similarity = SimilarityLevel.MEDIUM
                else:
                    semantic_similarity = SimilarityLevel.UNKNOWN

                pair_evidence = list(relation_evidence)
                pair_evidence.extend(left_reading.evidence)
                pair_evidence.extend(right_reading.evidence)
                pair_evidence.extend(_trace_node(left_node, "left"))
                pair_evidence.extend(_trace_node(right_node, "right"))
                if left_reading.support is not None:
                    pair_evidence.append(
                        f"left structure support rank: {left_reading.support:.2f}"
                    )
                if right_reading.support is not None:
                    pair_evidence.append(
                        f"right structure support rank: {right_reading.support:.2f}"
                    )
                if structural == StructuralComparison.IDENTICAL:
                    pair_evidence.append("constituent role trees have identical shape")
                elif structural == StructuralComparison.SIMILAR:
                    pair_evidence.append("constituent role trees share a root but differ internally")
                elif structural == StructuralComparison.DIFFERENT:
                    pair_evidence.append("constituent role trees differ")
                if common_symbols:
                    pair_evidence.append(
                        "shared normalized lexical symbols: " + ", ".join(sorted(common_symbols))
                    )
                differing_symbols = left_symbols ^ right_symbols
                if differing_symbols:
                    pair_evidence.append(
                        "unmatched normalized lexical symbols: " + ", ".join(sorted(differing_symbols))
                    )

                equivalence = EquivalenceLevel.UNKNOWN
                if same_meaning:
                    pair_evidence.append(
                        "this candidate pair has identical normalized representations; this does not assert truth"
                    )
                elif morphology is not None and _has_morphology_evidence(
                    left_node, right_node, morphology
                ):
                    equivalence = EquivalenceLevel.PROVISIONAL
                    pair_evidence.append(
                        "MorphologyLearner contains an observed same-concept surface-form pair"
                    )
                elif _has_alignment_evidence(left_symbols, right_symbols, alignments) or (
                    relation == CorrespondenceLevel.POSSIBLE
                    and any("SAL links an aligned span" in line for line in relation_evidence)
                ):
                    equivalence = EquivalenceLevel.PROVISIONAL
                    pair_evidence.append(
                        "SAL contains an explicitly taught span correspondence; lexical equivalence remains provisional"
                    )

                candidates.append((
                    _similarity_rank(semantic_similarity),
                    _structural_rank(structural),
                    li,
                    ri,
                    structural,
                    semantic_similarity,
                    equivalence,
                    relation,
                    tuple(dict.fromkeys(pair_evidence)),
                    incompatible,
                    left_node,
                    right_node,
                ))

        if not candidates:
            return SemanticComparison(
                ComparisonClassification.UNKNOWN,
                StructuralComparison.UNKNOWN,
                SimilarityLevel.UNKNOWN,
                EquivalenceLevel.UNKNOWN,
                "UNKNOWN",
                CorrespondenceLevel.UNKNOWN,
                left_set.status,
                right_set.status,
                normalized_left,
                normalized_right,
                (),
                ("one or both inputs produced no semantic readings",),
            )

        candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
        best = candidates[0]
        matches = tuple(
            ReadingMatch(
                item[2],
                item[3],
                item[10],
                item[11],
                item[8] + (
                    f"candidate similarity={item[5].value}, structure={item[4].value}",
                ),
            )
            for item in candidates
        )
        structural, similarity, equivalence, relation = best[4:8]
        evidence.extend(best[8])

        all_meanings_match = (
            len(normalized_left) == len(normalized_right)
            and Counter(normalized_left) == Counter(normalized_right)
        )
        incomplete_statuses = {"UNKNOWN", "INCOMPLETE"}
        if all_meanings_match and left_set.status not in incomplete_statuses and right_set.status not in incomplete_statuses:
            equivalence = EquivalenceLevel.ESTABLISHED
            evidence.append(
                "all normalized readings match as sets; this is representational equivalence, not a truth claim"
            )
        elif len(left_readings) > 1 or len(right_readings) > 1:
            equivalence = EquivalenceLevel.UNKNOWN
            evidence.append(
                "one or more candidate readings differ; a matching candidate pair does not establish equivalence"
            )

        if equivalence == EquivalenceLevel.ESTABLISHED:
            classification = ComparisonClassification.EQUIVALENT
        elif equivalence == EquivalenceLevel.PROVISIONAL:
            classification = ComparisonClassification.PROVISIONAL
        elif similarity in {SimilarityLevel.HIGH, SimilarityLevel.MEDIUM}:
            classification = ComparisonClassification.SIMILAR
        elif similarity == SimilarityLevel.LOW:
            classification = ComparisonClassification.DIFFERENT
        elif structural in {StructuralComparison.IDENTICAL, StructuralComparison.SIMILAR}:
            classification = ComparisonClassification.STRUCTURALLY_SIMILAR
        elif structural == StructuralComparison.DIFFERENT:
            classification = ComparisonClassification.DIFFERENT
        else:
            classification = ComparisonClassification.UNKNOWN

        if equivalence == EquivalenceLevel.UNKNOWN:
            evidence.append("semantic equivalence is not established")
        evidence.append("contradiction is UNKNOWN; differing meanings are not treated as contradictory")
        return SemanticComparison(
            classification,
            structural,
            similarity,
            equivalence,
            "UNKNOWN",
            relation,
            left_set.status,
            right_set.status,
            normalized_left,
            normalized_right,
            matches,
            tuple(dict.fromkeys(evidence)),
        )


def _similarity_rank(level: SimilarityLevel) -> int:
    return {
        SimilarityLevel.UNKNOWN: 0,
        SimilarityLevel.LOW: 1,
        SimilarityLevel.MEDIUM: 2,
        SimilarityLevel.HIGH: 3,
    }[level]


def _structural_rank(level: StructuralComparison) -> int:
    return {
        StructuralComparison.UNKNOWN: 0,
        StructuralComparison.DIFFERENT: 1,
        StructuralComparison.SIMILAR: 2,
        StructuralComparison.IDENTICAL: 3,
    }[level]


def _has_morphology_evidence(
    left: NormalizedNode,
    right: NormalizedNode,
    morphology: MorphologyLearner,
) -> bool:
    symbols_a = {symbol.lower() for symbol in _symbols(left)}
    symbols_b = {symbol.lower() for symbol in _symbols(right)}
    for pattern in morphology.all_patterns():
        if pattern.supporting < 1:
            continue
        for base, variant in pattern.examples:
            if (base in symbols_a and variant in symbols_b) or (
                variant in symbols_a and base in symbols_b
            ):
                return True
    return False


def _has_alignment_evidence(
    left_symbols: set[str],
    right_symbols: set[str],
    alignments: Iterable[_AlignmentEvidence],
) -> bool:
    normalized_left = {normalize_phrase(symbol).replace("_", " ") for symbol in left_symbols}
    normalized_right = {normalize_phrase(symbol).replace("_", " ") for symbol in right_symbols}
    for alignment in alignments:
        if alignment.supporting < 1 or alignment.contradicting:
            continue
        span_a = normalize_phrase(" ".join(alignment.span_a)).replace("_", " ")
        span_b = normalize_phrase(" ".join(alignment.span_b)).replace("_", " ")
        if (span_a in normalized_left and span_b in normalized_right) or (
            span_b in normalized_left and span_a in normalized_right
        ):
            return True
    return False
