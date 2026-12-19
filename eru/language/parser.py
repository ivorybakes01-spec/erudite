"""
parser.py
---------
Layer 1: raw text -> structured triple. This is the SEED GRAMMAR --
a small, fixed, hand-written pattern table, deliberately kept separate
from the LEARNED grammar in learned_grammar.py (discovered from teaching
examples). See README.md for the full seed-vs-learned architecture.

The important architectural property is not that the parser is smart --
it isn't -- it's that everything downstream only ever sees the structured
Triple, never the raw string, and that seed knowledge stays visibly
distinct from anything learned later.

Multiple surface patterns can map to the SAME relation (that's precisely
how "Dogs can bark" and "A dog has the capability to bark" end up as the
identical triple DOG -> CAN -> BARK).

--------------------------------------------------------------------------
SPECIFICITY: why every pattern is tagged "specific" or "generic"
--------------------------------------------------------------------------
An earlier version of this file tried to fix a real bug -- the catch-all
"X are Y." -> IS_A pattern was greedily (and wrongly) matching sentences
like "Dogs are able to bark." -- by adding a negative-lookahead exclusion
list to the regex. That approach doesn't scale: every new capability
phrasing SAL might learn would need its own regex exception added by
hand, which defeats the point of having SAL learn things at all.

This version reverts that patch and instead tags each pattern as either:
  - "specific": a dedicated pattern for one particular construction
    (e.g. "X can Y", "X has the capability to Y"). High trust.
  - "generic": a broad catch-all with no real understanding of what
    follows (e.g. "X are Y" -> IS_A matches almost anything). Low trust.

Downstream (sal.py, grammar_engine.py) uses this tag as an explicit
PRECEDENCE signal: when a seed-generic reading and something more
specific (another seed-specific pattern, or an established learned rule)
disagree about the same sentence, the generic one is treated as weaker
evidence rather than blindly trusted -- and, critically, that
disagreement is surfaced for inspection rather than silently discarded.
See grammar_engine.py's docstring for the full policy.
"""

from __future__ import annotations
import re
from dataclasses import dataclass

from eru.language.concepts import normalize_phrase, normalize_verb

SPECIFIC = "specific"
GENERIC = "generic"


@dataclass(frozen=True)
class Triple:
    subject: str
    relation: str
    obj: str
    fourth_component: str | None = None
    fourth_role: str | None = None
    modifier: str | None = None

    def __post_init__(self) -> None:
        if not self.subject.strip() or not self.relation.strip() or not self.obj.strip():
            raise ValueError("the first three CBit components must not be empty")
        if self.fourth_component is None and self.fourth_role is not None:
            raise ValueError("fourth_role requires a fourth_component")
        if self.fourth_component is not None and not self.fourth_component.strip():
            raise ValueError("fourth_component must not be empty")
        if self.modifier is not None and not self.modifier.strip():
            raise ValueError("modifier must not be empty")
        if self.fourth_role is not None and (
            not self.fourth_role.strip()
            or self.fourth_role in {"SUBJECT", "PREDICATE", "OBJECT", "MODIFIER"}
        ):
            raise ValueError("fourth_role must be a non-reserved semantic role")

    @property
    def component_count(self) -> int:
        return 3 + int(self.fourth_component is not None) + int(self.modifier is not None)

    @property
    def size(self) -> str:
        if self.fourth_component is not None and self.modifier is not None:
            return "PENTA"
        if self.fourth_component is not None or self.modifier is not None:
            return "QUAD"
        return "TRIPLE"

    @property
    def fourth_role_ambiguous(self) -> bool:
        return (
            self.fourth_component is not None
            and self.fourth_role in (None, "PREDICATE_DEPENDENT")
        )

    @property
    def components(self) -> tuple[tuple[str, str, str], ...]:
        values = [
            ("ENTITY", "SUBJECT", self.subject),
            ("PREDICATE", "PREDICATE", self.relation),
            ("ENTITY", "OBJECT", self.obj),
        ]
        if self.fourth_component is not None:
            values.append(
                (
                    "PREDICATE_DEPENDENT",
                    self.fourth_role or "PREDICATE_DEPENDENT",
                    self.fourth_component,
                )
            )
        if self.modifier is not None:
            values.append(("MODIFIER", "MODIFIER", self.modifier))
        return tuple(values)

    def __repr__(self) -> str:
        if self.component_count == 3:
            return f"{self.subject} --{self.relation}--> {self.obj}"
        values = [self.subject, self.relation, self.obj]
        if self.fourth_component is not None:
            role = self.fourth_role or "PREDICATE_DEPENDENT"
            values.append(f"{role}={self.fourth_component}")
        if self.modifier is not None:
            values.append(f"MODIFIER={self.modifier}")
        return "(" + " ".join(values) + ")"


@dataclass(frozen=True)
class ParseResult:
    triple: Triple
    specificity: str  # SPECIFIC | GENERIC -- see module docstring


# Each entry: (compiled regex with two capture groups: subject phrase,
# object/predicate phrase), relation name, whether group 2 is a verb
# (True) or a noun phrase (False), specificity tag.
#
# Ordered so more specific patterns (longer, more distinctive phrasings)
# are tried before shorter generic ones, since regex alternation here is
# "first match wins" -- but see the specificity tag for how downstream
# code handles ties/conflicts rather than relying purely on this order.
_PATTERN_TABLE: list[tuple[re.Pattern, str, bool, str]] = [
    (re.compile(r"^(.+?)\s+has the capability to\s+(.+?)\.?$", re.I), "CAN", True, SPECIFIC),
    (re.compile(r"^(.+?)\s+is able to\s+(.+?)\.?$", re.I), "CAN", True, SPECIFIC),
    (re.compile(r"^(.+?)\s+is capable of\s+(.+?ing)\.?$", re.I), "CAN", True, SPECIFIC),
    (re.compile(r"^(.+?)\s+is certain to\s+(.+?)\.?$", re.I), "WILL", True, SPECIFIC),
    (re.compile(r"^(.+?)\s+is going to\s+(.+?)\.?$", re.I), "WILL", True, SPECIFIC),
    (re.compile(r"^(.+?)\s+might\s+(.+?)\.?$", re.I), "MIGHT", True, SPECIFIC),
    (re.compile(r"^(.+?)\s+may\s+(.+?)\.?$", re.I), "MIGHT", True, SPECIFIC),
    (re.compile(r"^(.+?)\s+must\s+(.+?)\.?$", re.I), "MUST", True, SPECIFIC),
    (re.compile(r"^(.+?)\s+will\s+(.+?)\.?$", re.I), "WILL", True, SPECIFIC),
    (re.compile(r"^(.+?)\s+can\s+(.+?)\.?$", re.I), "CAN", True, SPECIFIC),
    (re.compile(r"^(.+?)\s+needs?\s+(.+?)\.?$", re.I), "NEEDS", False, SPECIFIC),
    (re.compile(r"^(.+?)\s+requires?\s+(.+?)\.?$", re.I), "NEEDS", False, SPECIFIC),
    # Generic catch-alls: match almost any "X is/are Y" shape, with no
    # real understanding of what Y is. Deliberately NOT hand-patched to
    # exclude specific phrasings -- see module docstring.
    (re.compile(r"^(.+?)\s+is an?\s+(.+?)\.?$", re.I), "IS_A", False, GENERIC),
    (re.compile(r"^(.+?)\s+are\s+(.+?)\.?$", re.I), "IS_A", False, GENERIC),
]


def parse_detailed(sentence: str) -> ParseResult | None:
    """
    Try every seed pattern in order and return the first structural match
    as a ParseResult (triple + specificity), or None if nothing matched.
    """
    sentence = sentence.strip()
    extended = _parse_extended_cbit(sentence)
    if extended is not None:
        return ParseResult(extended, SPECIFIC)
    for pattern, relation, obj_is_verb, specificity in _PATTERN_TABLE:
        m = pattern.match(sentence)
        if not m:
            continue
        subj_raw, obj_raw = m.group(1), m.group(2)
        subject = normalize_phrase(subj_raw)
        obj = normalize_verb(obj_raw) if obj_is_verb else normalize_phrase(obj_raw)
        if not subject or not obj:
            continue
        return ParseResult(Triple(subject=subject, relation=relation, obj=obj), specificity)
    return None


def _parse_extended_cbit(sentence: str) -> Triple | None:
    paint = re.fullmatch(
        r"(.+?)\s+paint(?:s|ed)?\s+(.+?)\s+"
        r"(blue|red|green|yellow|black|white)"
        r"(?:\s+in the past)?\.?",
        sentence.strip(),
        re.IGNORECASE,
    )
    if paint is not None:
        subject, obj, result = paint.groups()
        has_past = re.search(r"\s+in the past\.?$", sentence, re.IGNORECASE) is not None
        return Triple(
            normalize_phrase(subject),
            "PAINT",
            normalize_phrase(obj),
            normalize_phrase(result),
            "RESULT_COLOR",
            "PAST" if has_past else None,
        )

    borrow = re.fullmatch(
        r"(.+?)\s+borrow(?:s|ed)?\s+(.+?)"
        r"(?:\s+from\s+(.+?))?"
        r"(?:\s+in the past)?\.?",
        sentence.strip(),
        re.IGNORECASE,
    )
    if borrow is None:
        return None
    subject, obj, source = borrow.groups()
    has_past = re.search(r"\s+in the past\.?$", sentence, re.IGNORECASE) is not None
    return Triple(
        normalize_phrase(subject),
        "BORROW",
        normalize_phrase(obj),
        None if source is None else normalize_phrase(source),
        None if source is None else "SOURCE",
        "PAST" if has_past else None,
    )


def parse(sentence: str) -> Triple | None:
    """
    Convenience wrapper around parse_detailed() for callers that don't
    care about specificity (similarity.py, graph.py, etc.) -- kept so
    the rest of the pipeline doesn't need to change.

    Returning None is a deliberate, visible failure mode rather than
    guessing -- an explicit "I don't know how to structure this yet" is
    more honest than a wrong guess.
    """
    result = parse_detailed(sentence)
    return result.triple if result else None
