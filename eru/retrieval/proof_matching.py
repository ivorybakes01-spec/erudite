"""Shared recursive premise matching for proof requirements."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence

from eru.language.parser import Triple


@dataclass(frozen=True)
class ProofVariable:
    name: str

    def __str__(self) -> str:
        return self.name


ProofTemplateValue = str | ProofVariable


class ProofRequirementLike(Protocol):
    premises: tuple[tuple[ProofTemplateValue, ...], ...]


def match_template(
    template: tuple[ProofTemplateValue, ...],
    fact: Triple,
    bindings: dict[str, str],
) -> bool:
    """Match one premise template and add any variable bindings."""
    if fact.component_count != 3:
        return False
    for expected, actual in zip(template, (fact.subject, fact.relation, fact.obj)):
        if isinstance(expected, ProofVariable):
            bound = bindings.get(expected.name)
            if bound is not None and bound != actual:
                return False
            bindings[expected.name] = actual
        elif expected != actual:
            return False
    return True


def match_requirement(
    requirement: ProofRequirementLike,
    facts: Sequence[Triple],
) -> list[tuple[dict[str, str], tuple[Triple, ...]]]:
    """Return every ordered complete binding and its supporting premises."""
    results: list[tuple[dict[str, str], tuple[Triple, ...]]] = []

    def match_from(
        premise_index: int,
        bindings: dict[str, str],
        matched: tuple[Triple, ...],
    ) -> None:
        if premise_index == len(requirement.premises):
            results.append((bindings, matched))
            return
        template = requirement.premises[premise_index]
        for fact in facts:
            next_bindings = dict(bindings)
            if match_template(template, fact, next_bindings):
                match_from(premise_index + 1, next_bindings, matched + (fact,))

    match_from(0, {}, ())
    return results
