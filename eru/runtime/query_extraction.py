"""Minimal semantic-question to information-need adapter."""

from __future__ import annotations

import re

from eru.contracts.context import InformationNeed
from eru.semantics.semantic import (
    Entity,
    Fragment,
    Proposition,
    Question,
    SemanticResult,
    SemanticStatus,
    parse_semantic,
)


def extract_information_need(
    result: SemanticResult,
) -> InformationNeed | None:
    """Convert one simple understood semantic question into a query."""
    if result.status != SemanticStatus.UNDERSTOOD:
        return None
    if not isinstance(result.meaning, Question):
        return None
    content = result.meaning.content
    if isinstance(content, Fragment) and isinstance(content.content, str):
        content = _bridge_inverted_question(content.content)
    if not isinstance(content, Proposition):
        return None
    if not isinstance(content.subject, Entity):
        return None
    if not isinstance(content.object, Entity):
        return None
    if not content.relation:
        return None
    return InformationNeed(
        content.subject.name,
        content.relation,
        content.object.name,
    )


def _bridge_inverted_question(text: str) -> Proposition | None:
    """Handle only the two prototype question forms supported here."""
    match = re.fullmatch(r"\s*can\s+(.+?)\s+([a-zA-Z]+)\s*", text, re.I)
    if match:
        result = parse_semantic(f"{match.group(1)} can {match.group(2)}.")
    else:
        match = re.fullmatch(r"\s*is\s+(.+?)\s+an?\s+(.+?)\s*", text, re.I)
        if not match:
            return None
        result = parse_semantic(f"{match.group(1)} is an {match.group(2)}.")
    if isinstance(result.meaning, Proposition):
        return result.meaning
    return None
