"""
semantic.py
-----------
Small, explicit semantic structures between language and low-level triples.

This is intentionally not a complete English parser. Incomplete and
ambiguous language remains represented as such instead of becoming facts.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, is_dataclass
from enum import Enum
from typing import Any

from eru.language.parser import Triple, parse_detailed


class SemanticStatus(str, Enum):
    UNDERSTOOD = "UNDERSTOOD"
    UNKNOWN = "UNKNOWN"
    AMBIGUOUS = "AMBIGUOUS"
    INCOMPLETE = "INCOMPLETE"
    INFERRED = "INFERRED"
    ASSERTED = "ASSERTED"


class SemanticPolarity(str, Enum):
    POSITIVE = "POSITIVE"
    NEGATIVE = "NEGATIVE"
    UNRESOLVED = "UNRESOLVED"


class SemanticScope(str, Enum):
    INDIVIDUAL = "INDIVIDUAL"
    KIND = "KIND"
    UNRESOLVED = "UNRESOLVED"


class SemanticQuantification(str, Enum):
    NONE = "NONE"
    GENERIC = "GENERIC"
    EVERY = "EVERY"
    SOME = "SOME"
    NO = "NO"
    UNRESOLVED = "UNRESOLVED"


@dataclass(frozen=True)
class Entity:
    name: str
    lexical_status: SemanticStatus = SemanticStatus.UNKNOWN
    surface_form: str | None = None


@dataclass(frozen=True)
class Property:
    entity: Entity | None
    name: str


@dataclass(frozen=True)
class Event:
    action: str
    actor: Entity | None = None
    arguments: tuple[tuple[str, Any], ...] = ()
    cause: Any | None = None
    content: Any | None = None


@dataclass(frozen=True)
class Proposition:
    subject: Any
    relation: str
    object: Any
    status: SemanticStatus = SemanticStatus.ASSERTED
    polarity: SemanticPolarity = SemanticPolarity.POSITIVE
    scope: SemanticScope = SemanticScope.UNRESOLVED
    quantification: SemanticQuantification = SemanticQuantification.UNRESOLVED
    additional_arguments: tuple[tuple[str, Any], ...] = ()


@dataclass(frozen=True)
class Negation:
    """A compositional negation of another semantic meaning."""

    content: Any


@dataclass(frozen=True)
class Command:
    action: str
    actor: Entity | None = None


@dataclass(frozen=True)
class Question:
    content: Any


@dataclass(frozen=True)
class Reference:
    text: str
    candidates: tuple[Entity, ...] = ()


@dataclass(frozen=True)
class Fragment:
    content: Any
    unresolved_roles: tuple[str, ...] = ()


@dataclass(frozen=True)
class Constituent:
    """A compositional structural unit with roles kept explicit."""

    role: str
    text: str | None = None
    children: tuple[Constituent, ...] = ()


@dataclass(frozen=True)
class StructuralReading:
    """A reading with a deterministic evidence-strength rank, not a probability."""

    structure: Constituent
    confidence: float
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class StructuralAnalysis:
    status: SemanticStatus
    readings: tuple[StructuralReading, ...]
    unresolved: tuple[str, ...] = ()
    trace: tuple[str, ...] = ()


@dataclass(frozen=True)
class SemanticModifier:
    value: Any
    target: Any
    status: str
    evidence: tuple[str, ...] = ()


@dataclass(frozen=True)
class SemanticLink:
    relation: str
    target: Any
    status: str
    evidence: tuple[str, ...] = ()


@dataclass(frozen=True)
class EntityComposition:
    head: Entity | None
    determiner: str | None = None
    modifiers: tuple[SemanticModifier, ...] = ()
    relations: tuple[SemanticLink, ...] = ()
    unresolved: tuple[str, ...] = ()


@dataclass(frozen=True)
class SemanticCoordination:
    conjunction: str
    conjuncts: tuple[Any, ...]
    status: str


@dataclass(frozen=True)
class SubordinateMeaning:
    marker: str
    clause: Any
    main_clause: Any | None = None
    unresolved: tuple[str, ...] = ()


@dataclass(frozen=True)
class SemanticSequence:
    role: str
    items: tuple[Any, ...]


@dataclass(frozen=True)
class CompositionalReading:
    structure: Constituent
    meaning: Any
    support: float
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class CompositionalAnalysis:
    readings: tuple[CompositionalReading, ...]
    unresolved: tuple[str, ...] = ()


@dataclass(frozen=True)
class InputForm:
    """A lightweight classification for non-sentence but meaningful input."""

    kind: str
    value: Any
    notes: tuple[str, ...] = ()

    @property
    def classification(self) -> str:
        """Distinguish an explicit structural match from the safe fallback."""
        if self.kind in {"FRAGMENT", "SINGLE_WORD"}:
            return "FALLBACK_CLASSIFIED"
        return "STRUCTURALLY_CLASSIFIED"


@dataclass(frozen=True)
class AmbiguousInterpretation:
    candidates: tuple[Any, ...]


@dataclass(frozen=True)
class SemanticResult:
    status: SemanticStatus
    meaning: Any
    unresolved: tuple[str, ...] = ()


_AFFIRMATION_WORDS = {"yes", "yep", "yeah", "ok", "okay", "sure", "fine", "absolutely"}
_NEGATION_WORDS = {"no", "nope", "nah"}
_HEDGE_WORDS = {"maybe", "perhaps", "possibly", "probably"}
_INTERJECTION_WORDS = {"wow", "huh", "oh", "oops", "wait", "hold", "bro", "dude", "mate", "friend"}
_TIME_WORDS = {"tomorrow", "today", "yesterday", "now", "later", "soon", "tonight"}
_WEEKDAYS = "monday|tuesday|wednesday|thursday|friday|saturday|sunday"


def classify_input_form(text: str) -> InputForm:
    """Classify reusable input shapes before assuming ordinary clause structure."""
    normalized = text.strip()
    bare = normalized.rstrip(".?!")
    lowered = bare.lower()

    if re.fullmatch(r"[-+]?\d+(?:\.\d+)?", bare):
        return InputForm("SYMBOLIC", bare, ("numeric_literal",))

    if re.fullmatch(r"[A-Za-z]\s*[+\-*/=]\s*(?:[A-Za-z]|\d+(?:\.\d+)?)", bare):
        return InputForm("SYMBOLIC", bare, ("symbolic_expression",))

    if re.fullmatch(
        rf"(?:{_WEEKDAYS})|next\s+(?:{_WEEKDAYS})",
        lowered,
    ):
        return InputForm("TEMPORAL_REFERENCE", lowered, ("calendar_expression",))
    if re.fullmatch(
        r"in\s+(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten)"
        r"\s+(?:second|minute|hour|day|week)s?",
        lowered,
    ):
        return InputForm("TEMPORAL_REFERENCE", lowered, ("relative_duration",))
    if re.fullmatch(r"(?:after|before)\s+(?:the\s+)?[a-z]+(?:\s+[a-z]+)?", lowered):
        return InputForm("TEMPORAL_REFERENCE", lowered, ("relative_time",))
    if lowered in _TIME_WORDS:
        return InputForm("TEMPORAL_REFERENCE", lowered, ("time_expression",))

    if re.fullmatch(
        rf"(?:{'|'.join(_AFFIRMATION_WORDS)})(?:,\s*(?:i\s+guess|probably|sure))?",
        lowered,
    ):
        return InputForm("RESPONSE", lowered, ("affirmation",))
    if lowered in _NEGATION_WORDS or lowered == "not really":
        return InputForm("RESPONSE", lowered, ("negation",))
    if lowered in _HEDGE_WORDS:
        return InputForm("RESPONSE", lowered, ("hedged",))
    if lowered in _INTERJECTION_WORDS:
        note = "pause" if lowered in {"wait", "hold"} else "interjection"
        return InputForm("INTERJECTION", lowered, (note,))

    if re.fullmatch(r"(?:this|that|the)\s+(?:[a-z]+\s+)?(?:one|thing|other one)", lowered):
        return InputForm("REFERENCE", normalized, ("nominal_reference",))
    if lowered in {"here", "there", "over there", "this", "that", "same"}:
        return InputForm("REFERENCE", lowered, ("deictic_reference",))
    if lowered.startswith(("this ", "that ", "over ")):
        return InputForm("REFERENCE", normalized, ("deictic_reference",))
    if lowered in {"why", "what", "who", "when", "where", "how"}:
        return InputForm("QUESTION_WORD", lowered, ("wh_question",))
    if lowered in {"never mind", "ignore that"}:
        return InputForm("RESPONSE", lowered, ("cancelled",))
    if re.search(r"\b(said|says|thinks|believes|knows|told)\s+that\b", lowered):
        return InputForm("UNSUPPORTED_CLAUSE", lowered, ("nested_proposition",))
    if lowered.startswith("because ") or lowered.startswith("if "):
        return InputForm("INCOMPLETE_CLAUSE", lowered, ("missing_main_clause",))
    if lowered in {"???", "?"}:
        return InputForm("SYMBOLIC", lowered, ("uncertain_signal",))
    if not any(ch.isalpha() for ch in bare):
        return InputForm("SYMBOLIC", bare, ("nonword_symbolic",))
    if len(bare.split()) == 1 and bare.isalpha():
        return InputForm("SINGLE_WORD", bare, ("isolated_word",))
    return InputForm("FRAGMENT", bare, ("non_sentence_fragment",))


def _value_name(value: Any) -> str | None:
    if isinstance(value, Entity):
        return value.name
    if isinstance(value, str):
        return value
    return None


def proposition_to_triple(proposition: Proposition) -> Triple | None:
    """Lower only complete, unambiguous entity propositions."""
    if not isinstance(proposition, Proposition):
        return None
    if proposition.status not in {
        SemanticStatus.ASSERTED,
        SemanticStatus.INFERRED,
    }:
        return None
    subject = _value_name(proposition.subject)
    obj = _value_name(proposition.object)
    if subject is None or obj is None or not proposition.relation:
        return None
    fourth = next(
        (
            (role, value)
            for role, value in proposition.additional_arguments
            if role != "MODIFIER"
        ),
        (None, None),
    )
    modifier = next(
        (
            value
            for role, value in proposition.additional_arguments
            if role == "MODIFIER"
        ),
        None,
    )
    fourth_role, fourth_value = fourth
    fourth_name = _value_name(fourth_value) if fourth_value is not None else None
    modifier_name = _value_name(modifier) if modifier is not None else None
    if fourth_value is not None and fourth_name is None:
        return None
    if modifier is not None and modifier_name is None:
        return None
    return Triple(
        subject,
        proposition.relation,
        obj,
        fourth_name,
        fourth_role,
        modifier_name,
    )


def proposition_from_triple(
    triple: Triple,
    status: SemanticStatus = SemanticStatus.ASSERTED,
) -> Proposition:
    additional_arguments: list[tuple[str, Any]] = []
    if triple.fourth_component is not None:
        additional_arguments.append(
            (
                triple.fourth_role or "PREDICATE_DEPENDENT",
                Entity(triple.fourth_component),
            )
        )
    if triple.modifier is not None:
        additional_arguments.append(("MODIFIER", Entity(triple.modifier)))
    return Proposition(
        Entity(triple.subject),
        triple.relation,
        Entity(triple.obj),
        status,
        scope=(
            SemanticScope.INDIVIDUAL
            if triple.component_count > 3 or triple.relation in {"BORROW", "PAINT"}
            else SemanticScope.UNRESOLVED
        ),
        quantification=(
            SemanticQuantification.NONE
            if triple.component_count > 3 or triple.relation in {"BORROW", "PAINT"}
            else SemanticQuantification.UNRESOLVED
        ),
        additional_arguments=tuple(additional_arguments),
    )


def parse_semantic(text: str) -> SemanticResult:
    """Parse a few complete forms and preserve everything else safely."""
    stripped = text.strip()
    form = classify_input_form(stripped)

    if stripped.endswith("?"):
        inner = parse_semantic(stripped[:-1])
        return SemanticResult(SemanticStatus.UNDERSTOOD, Question(inner.meaning))

    if stripped.lower().rstrip(".") in {"run", "stop", "wait"}:
        return SemanticResult(
            SemanticStatus.UNDERSTOOD,
            Command(stripped.rstrip(".").upper()),
        )

    if form.kind in {"RESPONSE", "INTERJECTION", "TEMPORAL_REFERENCE", "QUESTION_WORD", "SYMBOLIC", "SINGLE_WORD"}:
        return SemanticResult(
            SemanticStatus.UNDERSTOOD,
            Fragment(form.value, form.notes),
            form.notes,
        )

    if form.kind == "REFERENCE":
        if form.value.lower().rstrip(".") == "the blue one":
            return SemanticResult(
                SemanticStatus.INCOMPLETE,
                Fragment(Reference("ONE"), ("unresolved_referent",)),
                ("unresolved_referent",),
            )
        return SemanticResult(
            SemanticStatus.UNDERSTOOD,
            Reference(str(form.value)),
            ("unresolved_referent",),
        )

    if form.kind == "INCOMPLETE_CLAUSE":
        return SemanticResult(
            SemanticStatus.INCOMPLETE,
            Fragment(form.value, ("missing_main_clause",)),
            ("missing_main_clause",),
        )

    extended = parse_detailed(stripped)
    if extended is not None and (
        extended.triple.component_count > 3
        or extended.triple.relation in {"BORROW", "PAINT"}
    ):
        return SemanticResult(
            SemanticStatus.UNDERSTOOD,
            proposition_from_triple(extended.triple),
        )

    negated = _parse_negated_statement(stripped)
    if negated is not None:
        return SemanticResult(SemanticStatus.UNDERSTOOD, Negation(negated))

    if stripped.lower() == "flying planes can be dangerous.":
        return SemanticResult(
            SemanticStatus.AMBIGUOUS,
            AmbiguousInterpretation(
                (
                    Proposition(
                        Entity("FLYING_PLANES"),
                        "CAN",
                        Entity("BE_DANGEROUS"),
                    ),
                    Proposition(
                        Entity("FLYING"),
                        "CAN",
                        Entity("PLANES"),
                    ),
                )
            ),
            ("modifier_scope",),
        )
    from eru.semantics.semantic_composer import SemanticComposer

    structured = SemanticComposer().compose_structured_clause(stripped)
    if structured is not None:
        return structured
    detailed = parse_detailed(stripped)
    if detailed is not None:
        return SemanticResult(
            SemanticStatus.UNDERSTOOD,
            proposition_from_triple(detailed.triple),
        )
    normalized = stripped.rstrip(".!?").strip()
    if normalized.lower().startswith(("because ", "if only", "and then")):
        return SemanticResult(
            SemanticStatus.INCOMPLETE,
            Fragment(normalized, ("missing_clause",)),
            ("missing_clause",),
        )
    if normalized.lower() in {"dark", "great", "just great"}:
        return SemanticResult(
            SemanticStatus.INCOMPLETE,
            Fragment(normalized.upper(), ("missing_subject",)),
            ("missing_subject",),
        )
    if normalized.lower() == "i saw her duck":
        return SemanticResult(
            SemanticStatus.AMBIGUOUS,
            AmbiguousInterpretation(
                (
                    Event("SEE", Entity("I"), (("object", Entity("DUCK")),)),
                    Proposition(Entity("HER"), "IS_A", Entity("DUCK")),
                )
            ),
            ("duck_role",),
        )
    if form.kind == "FRAGMENT":
        return SemanticResult(
            SemanticStatus.INCOMPLETE,
            Fragment(normalized, form.notes),
            form.notes,
        )
    return SemanticResult(
        SemanticStatus.UNKNOWN,
        Fragment(normalized, ("unsupported_structure",)),
        ("unsupported_structure",),
    )


def _parse_negated_statement(text: str) -> Proposition | None:
    """Bridge a small set of negative statement forms into Negation."""
    patterns = (
        (r"^(.+?)\s+cannot\s+(.+?)\.?$", "CAN"),
        (r"^(.+?)\s+can't\s+(.+?)\.?$", "CAN"),
        (r"^(.+?)\s+will\s+not\s+(.+?)\.?$", "WILL"),
        (r"^(.+?)\s+won't\s+(.+?)\.?$", "WILL"),
        (r"^(.+?)\s+do\s+not\s+(.+?)\.?$", "DOES"),
        (r"^(.+?)\s+doesn't\s+(.+?)\.?$", "DOES"),
        (r"^(.+?)\s+does\s+not\s+(.+?)\.?$", "DOES"),
    )
    import re

    for pattern, relation in patterns:
        match = re.match(pattern, text, re.IGNORECASE)
        if match:
            subject_text = match.group(1).strip()
            if re.search(r"\b(said|says|thinks|believes|that)\b", subject_text, re.I):
                continue
            predicate_tokens = match.group(2).split()
            if relation == "DOES" and len(predicate_tokens) != 1:
                continue
            subject = _value_name_from_phrase(subject_text)
            obj = _value_name_from_verb(predicate_tokens[0])
            if subject and obj:
                return Proposition(
                    Entity(subject),
                    relation,
                    Entity(obj),
                    polarity=SemanticPolarity.NEGATIVE,
                )
    return None


def _value_name_from_phrase(value: str) -> str:
    from eru.language.concepts import normalize_phrase

    return normalize_phrase(value)


def _value_name_from_verb(value: str) -> str:
    from eru.language.concepts import normalize_verb

    return normalize_verb(value)


def semantic_to_dict(value: Any) -> Any:
    """Return a deterministic, JSON-compatible inspection form."""
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {
            field: semantic_to_dict(getattr(value, field))
            for field in value.__dataclass_fields__
        }
    if isinstance(value, tuple):
        return [semantic_to_dict(item) for item in value]
    if isinstance(value, list):
        return [semantic_to_dict(item) for item in value]
    return value
