"""
generation.py
-------------
Deterministic generation from the small semantic representation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from eru.semantics.semantic import (
    AmbiguousInterpretation,
    Command,
    Entity,
    Event,
    Fragment,
    Property,
    Proposition,
    SemanticStatus,
)


@dataclass(frozen=True)
class GenerationResult:
    text: str
    status: SemanticStatus
    unresolved: tuple[str, ...] = ()


def _article_name(value: Any) -> str:
    if isinstance(value, Entity):
        return value.name.lower()
    return str(value).lower()


def generate(value: Any) -> GenerationResult:
    if isinstance(value, Proposition):
        subject = _article_name(value.subject)
        obj = _article_name(value.object)
        if value.relation == "IS_A":
            text = f"The {subject} is an {obj}."
        elif value.relation == "CAN":
            text = f"The {subject} can {obj}."
        elif value.relation == "WILL":
            text = f"The {subject} will {obj}."
        else:
            text = f"The {subject} {value.relation.lower()} {obj}."
        return GenerationResult(text, value.status)
    if isinstance(value, Property):
        if value.entity is None:
            return GenerationResult(
                f"{value.name.lower()}.",
                SemanticStatus.INCOMPLETE,
                ("missing_subject",),
            )
        return GenerationResult(
            f"The {value.entity.name.lower()} is {value.name.lower()}.",
            SemanticStatus.UNDERSTOOD,
        )
    if isinstance(value, Command):
        return GenerationResult(f"{value.action.lower().capitalize()}.", SemanticStatus.UNDERSTOOD)
    if isinstance(value, Event):
        if value.actor is None:
            return GenerationResult(
                f"{value.action.lower()}.",
                SemanticStatus.INCOMPLETE,
                ("missing_actor",),
            )
        verb = {
            "CHASE": "chased",
            "RUN": "ran",
        }.get(value.action, value.action.lower())
        target = dict(value.arguments).get("target")
        if isinstance(target, Entity):
            text = (
                f"The {value.actor.name.lower()} {verb} "
                f"the {target.name.lower()}."
            )
        else:
            text = f"The {value.actor.name.lower()} {verb}."
        return GenerationResult(text, SemanticStatus.ASSERTED)
    if isinstance(value, Fragment):
        nested = generate(value.content) if not isinstance(value.content, str) else None
        text = nested.text if nested else f"{value.content}."
        return GenerationResult(text, SemanticStatus.INCOMPLETE, value.unresolved_roles)
    if isinstance(value, AmbiguousInterpretation):
        return GenerationResult(
            " / ".join(generate(candidate).text for candidate in value.candidates),
            SemanticStatus.AMBIGUOUS,
            ("multiple_interpretations",),
        )
    return GenerationResult(
        "",
        SemanticStatus.UNKNOWN,
        ("unsupported_semantic_value",),
    )
