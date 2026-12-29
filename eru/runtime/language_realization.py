"""Deterministic English realization for Eru's structured relational meanings.

This is deliberately a small, inspectable grammar rather than a language model.
Known predicates receive natural-language lexicalizations. Unknown predicates
remain explicit as named relations instead of being silently assigned a meaning.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PredicateLexeme:
    singular: str
    plural: str

    def __post_init__(self) -> None:
        if not self.singular.strip() or not self.plural.strip():
            raise ValueError("predicate forms must be non-empty")


# These are presentation mappings only. They do not assert that a predicate is
# logically equivalent to another predicate or alter the proposition itself.
DEFAULT_PREDICATE_LEXICON: dict[str, PredicateLexeme] = {
    "LOCATED_IN": PredicateLexeme("is located in", "are located in"),
    "LIVES_IN": PredicateLexeme("lives in", "live in"),
    "LIVE_IN": PredicateLexeme("lives in", "live in"),
    "PART_OF": PredicateLexeme("is part of", "are part of"),
    "CONTAINS": PredicateLexeme("contains", "contain"),
    "INCLUDES": PredicateLexeme("includes", "include"),
    "CREATED_BY": PredicateLexeme("was created by", "were created by"),
    "INVENTED_BY": PredicateLexeme("was invented by", "were invented by"),
    "DISCOVERED_BY": PredicateLexeme("was discovered by", "were discovered by"),
    "FOUNDED_BY": PredicateLexeme("was founded by", "were founded by"),
    "BORN_IN": PredicateLexeme("was born in", "were born in"),
    "DIED_IN": PredicateLexeme("died in", "died in"),
    "OCCURRED_IN": PredicateLexeme("occurred in", "occurred in"),
    "OCCURRED_DURING": PredicateLexeme("occurred during", "occurred during"),
    "WORKED_ON": PredicateLexeme("worked on", "worked on"),
    "STUDIED": PredicateLexeme("studied", "studied"),
    "CONTRIBUTED_TO": PredicateLexeme("contributed to", "contributed to"),
    "INFLUENCED": PredicateLexeme("influenced", "influenced"),
    "RELATED_TO": PredicateLexeme("is related to", "are related to"),
    "USED_FOR": PredicateLexeme("is used for", "are used for"),
    "MADE_OF": PredicateLexeme("is made of", "are made of"),
    "HAS_PROPERTY": PredicateLexeme("has the property", "have the property"),
    "HAS_STATUS": PredicateLexeme("has the status", "have the status"),
    "HAS_ROLE": PredicateLexeme("has the role", "have the role"),
    "MEMBER_OF": PredicateLexeme("is a member of", "are members of"),
    "ALLIED_WITH": PredicateLexeme("was allied with", "were allied with"),
    "OPPOSED": PredicateLexeme("opposed", "opposed"),
    "RULED": PredicateLexeme("ruled", "ruled"),
    "PARTICIPATED_IN": PredicateLexeme("participated in", "participated in"),
    "RESULTED_IN": PredicateLexeme("resulted in", "resulted in"),
    "LED_TO": PredicateLexeme("led to", "led to"),
    "CAUSES": PredicateLexeme("causes", "cause"),
    "ENABLES": PredicateLexeme("enables", "enable"),
    "BEFORE": PredicateLexeme("occurred before", "occurred before"),
}


@dataclass(frozen=True)
class RealizedRelation:
    text: str
    predicate: str
    lexicalized: bool


class EruLanguageRealizer:
    """Render a known CBit relation as one restrained English sentence."""

    def __init__(
        self,
        lexicon: dict[str, PredicateLexeme] | None = None,
    ) -> None:
        selected = DEFAULT_PREDICATE_LEXICON if lexicon is None else lexicon
        if any(not isinstance(key, str) or not isinstance(value, PredicateLexeme)
               for key, value in selected.items()):
            raise TypeError("lexicon must map predicate strings to PredicateLexeme values")
        self.lexicon = {key.upper(): value for key, value in selected.items()}

    def realize_relation(
        self,
        subject: str,
        predicate: str,
        object_: str,
        *,
        plural_subject: bool = False,
    ) -> RealizedRelation:
        if not all(isinstance(value, str) and value.strip()
                   for value in (subject, predicate, object_)):
            raise ValueError("subject, predicate, and object must be non-empty strings")
        subject_text = self._surface(subject, capitalize=True)
        object_text = self._surface(object_, capitalize=False)
        normalized = predicate.strip().upper()
        lexeme = self.lexicon.get(normalized)
        if lexeme is None:
            # Preserve the unknown predicate visibly; never pretend its meaning
            # is known merely because a fluent synonym can be guessed.
            relation = normalized.lower().replace("_", " ")
            verb = "have" if plural_subject else "has"
            text = f"{subject_text} {verb} the relation “{relation}” to {object_text}."
            return RealizedRelation(text, normalized, False)
        verb_phrase = lexeme.plural if plural_subject else lexeme.singular
        return RealizedRelation(
            f"{subject_text} {verb_phrase} {object_text}.",
            normalized,
            True,
        )

    @staticmethod
    def _surface(value: str, *, capitalize: bool) -> str:
        """Convert identifier-style labels to readable words.

        CBit identifiers are canonical symbols, commonly uppercase with
        underscores. Their presentation form uses lowercase words and, for a
        sentence-initial subject, an initial capital. This is formatting only;
        callers needing exact proper-name casing should supply a display label
        in a later vocabulary layer rather than mutate the canonical identifier.
        """
        cleaned = " ".join(value.strip().replace("_", " ").split()).lower()
        if capitalize:
            return cleaned[0].upper() + cleaned[1:]
        return cleaned


__all__ = [
    "PredicateLexeme",
    "RealizedRelation",
    "EruLanguageRealizer",
    "DEFAULT_PREDICATE_LEXICON",
]
