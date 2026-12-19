"""Small, explicit English-to-CBit compiler for conjunctive definitions.

This is a bounded input adapter, not a general natural-language parser. Every
accepted surface pattern maps to a declared CBit condition; unsupported text is
reported instead of being guessed into a rule.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from eru.knowledge.core.definition_rules import (
    CompiledConceptDefinition,
    ConceptDefinition,
    DefinitionCondition,
    compile_concept_definition,
)
from eru.knowledge.core.triple_reasoner import TripleReasoner


@dataclass(frozen=True)
class DefinitionParse:
    source_text: str
    supported: bool
    definition: ConceptDefinition | None
    normalized_reading: str | None
    unresolved_text: str = ""


@dataclass(frozen=True)
class CompiledDefinitionText:
    parse: DefinitionParse
    compiled: CompiledConceptDefinition | None


_ARTICLE = r"(?:a|an|the)\s+"


def parse_definition_sentence(text: str) -> DefinitionParse:
    """Parse definitions of the form ``A X is a Y that is Z``.

    ``X`` is classified as ``Y`` and has property ``Z``. The copula and the
    relative clause are a supported compositional construction; arbitrary
    relative clauses, negation, exceptions, and quantifier language are not.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("definition text must not be empty")
    cleaned = re.sub(r"[.!?]+$", "", text.strip())
    match = re.fullmatch(
        rf"{_ARTICLE}(?P<concept>[\w-]+)\s+is\s+{_ARTICLE}"
        rf"(?P<category>[\w-]+)\s+that\s+is\s+(?P<property>[\w-]+)",
        cleaned,
        flags=re.IGNORECASE,
    )
    if match is None:
        return DefinitionParse(
            source_text=text,
            supported=False,
            definition=None,
            normalized_reading=None,
            unresolved_text=cleaned,
        )
    concept, category, prop = (match.group(key).upper() for key in ("concept", "category", "property"))
    definition = ConceptDefinition(
        concept,
        (DefinitionCondition("IS_A", category), DefinitionCondition("HAS_PROPERTY", prop)),
    )
    return DefinitionParse(
        source_text=text,
        supported=True,
        definition=definition,
        normalized_reading=(
            f"{concept} requires IS_A {category} AND HAS_PROPERTY {prop}"
        ),
    )


def compile_definition_sentence(
    reasoner: TripleReasoner,
    text: str,
    *,
    source: str,
) -> CompiledDefinitionText:
    """Translate a supported sentence into stored native CBits and a rule."""
    parsed = parse_definition_sentence(text)
    if not parsed.supported or parsed.definition is None:
        return CompiledDefinitionText(parsed, None)
    return CompiledDefinitionText(
        parsed,
        compile_concept_definition(reasoner, parsed.definition, source=source),
    )
