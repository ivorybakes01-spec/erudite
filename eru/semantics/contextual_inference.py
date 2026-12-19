"""Small, inspectable rules for proposing lexical meanings from sentence context.

These rules produce candidates, never facts. Callers may record a candidate in
SemanticCore, where its derivation remains explicitly marked INFERRED.
"""
from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class ContextualLexicalInference:
    term: str
    inferred_type: str
    cue: str
    rule: str
    confidence: float
    source_text: str
    status: str = "INFERRED"


# Deliberately narrow: a lexical cue must support a useful type with relatively
# little ambiguity. Add rules only with reviewed examples and counterexamples.
_SUBJECT_RULES = {
    "bark": ("ANIMAL", "context.subject_barking_implies_animal", 0.82),
    "meow": ("ANIMAL", "context.subject_meowing_implies_animal", 0.92),
    "purr": ("ANIMAL", "context.subject_purring_implies_animal", 0.90),
    "neigh": ("ANIMAL", "context.subject_neighing_implies_animal", 0.92),
    "quack": ("ANIMAL", "context.subject_quacking_implies_animal", 0.90),
}
_OBJECT_RULES = {
    "eat": ("FOOD", "context.object_of_eat_is_food", 0.78),
    "drink": ("LIQUID", "context.object_of_drink_is_liquid", 0.80),
    "read": ("INFORMATIONAL_OBJECT", "context.object_of_read_is_information", 0.72),
}
_FORMS = {
    "bark": r"bark(?:s|ed|ing)?", "meow": r"meow(?:s|ed|ing)?",
    "purr": r"purr(?:s|ed|ing)?", "neigh": r"neigh(?:s|ed|ing)?",
    "quack": r"quack(?:s|ed|ing)?", "eat": r"eat(?:s|ing)?|ate",
    "drink": r"drink(?:s|ing)?|drank|drunk", "read": r"read(?:s|ing)?",
}


def infer_contextual_lexical_meanings(
    text: str, *, unknown_tokens: tuple[str, ...] = ()
) -> tuple[ContextualLexicalInference, ...]:
    """Return narrow type guesses for OOV words found in supported contexts."""
    unknown = {token.casefold() for token in unknown_tokens if token.isalpha()}
    if not unknown:
        return ()
    found: list[ContextualLexicalInference] = []
    seen: set[tuple[str, str]] = set()
    for lemma, (kind, rule, confidence) in _SUBJECT_RULES.items():
        verb = _FORMS[lemma]
        pattern = re.compile(
            rf"\b(?:the|a|an)?\s*([A-Za-z][A-Za-z'-]*)\s+(?:is\s+)?{verb}\b",
            re.IGNORECASE,
        )
        for match in pattern.finditer(text):
            term = match.group(1)
            if term.casefold() in unknown and (term.casefold(), kind) not in seen:
                found.append(ContextualLexicalInference(
                    term, kind, match.group(0).strip(), rule, confidence, text
                ))
                seen.add((term.casefold(), kind))
    # Object rules use the nearest simple noun phrase after the verb. This is
    # restricted to an article plus one word so it cannot silently absorb clauses.
    for lemma, (kind, rule, confidence) in _OBJECT_RULES.items():
        verb = _FORMS[lemma]
        pattern = re.compile(
            rf"\b(?:{verb})\s+(?:(?:the|a|an)\s+)?([A-Za-z][A-Za-z'-]*)\b",
            re.IGNORECASE,
        )
        for match in pattern.finditer(text):
            term = match.group(1)
            # Keep this boundary defensive: all successful branches should
            # capture a noun, including irregular verb forms such as "drank".
            if term is None:
                continue
            if term.casefold() in unknown and (term.casefold(), kind) not in seen:
                found.append(ContextualLexicalInference(
                    term, kind, match.group(0).strip(), rule, confidence, text
                ))
                seen.add((term.casefold(), kind))
    return tuple(found)
