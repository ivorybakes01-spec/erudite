"""
proof_retrieval.py
------------------
Measurement-only proof-oriented retrieval.

The planner describes fact shapes that could establish a query under the
currently supported bounded inference patterns. It runs beside, rather than
replacing, WorkingContext relevance retrieval.
"""

from __future__ import annotations

from dataclasses import dataclass

from eru.contracts.context import ContextFact, ContextView, InformationNeed
from eru.language.parser import Triple
from eru.knowledge.graph.relations import is_inheritable
from eru.retrieval.proof_matching import (
    ProofVariable,
    match_requirement,
    match_template,
)


DIRECT_PATTERN = "DIRECT"
IMPLICATION_PATTERN = "IMPLICATION"
INHERITANCE_PATTERN = "IS_A_INHERITANCE"
KNOWN_PROOF_SPACE = "KNOWN_PROOF_SPACE"
UNKNOWN_COVERAGE = "UNKNOWN_COVERAGE"


@dataclass(frozen=True)
class ProofSlot:
    pattern: str
    subject: str | None
    relation: str | None
    obj: str | None
    description: str

    def matches(self, triple: Triple) -> bool:
        return all(
            expected is None or expected == actual
            for expected, actual in (
                (self.subject, triple.subject),
                (self.relation, triple.relation),
                (self.obj, triple.obj),
            )
        )

    def explain(self) -> str:
        return (
            f"{self.pattern}: "
            f"({self.subject or '?'}, {self.relation or '?'}, {self.obj or '?'}) "
            f"{self.description}"
        )


@dataclass(frozen=True)
class ProofRequirement:
    """A declarative proof shape with variables shared across premises."""

    pattern: str
    premises: tuple[tuple[str | ProofVariable, ...], ...]
    conclusion: tuple[str, str, str]
    description: str

    def bindings_for(
        self, facts: list[Triple]
    ) -> list[tuple[Triple, ...]]:
        """Return complete premise bindings without performing inference."""
        return [premises for _, premises in match_requirement(self, facts)]

    @staticmethod
    def _matches_template(
        template: tuple[str | ProofVariable, ...],
        fact: Triple,
        bindings: dict[str, str],
    ) -> bool:
        return match_template(template, fact, bindings)

    def explain(self) -> str:
        premises = "\n".join(
            f"  ({', '.join(map(str, premise))})" for premise in self.premises
        )
        return (
            f"{self.pattern}: {self.description}\n"
            f"Premises:\n{premises}\n"
            f"Conclusion: ({', '.join(self.conclusion)})"
        )


@dataclass(frozen=True)
class ProofPlan:
    query: InformationNeed
    slots: tuple[ProofSlot, ...]
    coverage: str
    requirements: tuple[ProofRequirement, ...] = ()

    def explain(self) -> str:
        lines = [f"coverage: {self.coverage}"]
        if self.requirements:
            lines.append("requirements:")
            lines.extend(requirement.explain() for requirement in self.requirements)
        lines.extend(slot.explain() for slot in self.slots)
        return "\n".join(lines)


@dataclass(frozen=True)
class ProofCandidate:
    fact: ContextFact
    slots: tuple[ProofSlot, ...]
    reasons: tuple[str, ...]

    @property
    def triple(self) -> Triple:
        return self.fact.triple

    def explain(self) -> str:
        return f"{self.triple} - " + "; ".join(self.reasons)


class ProofPlanner:
    """Generate only evidence shapes supported by current inference rules."""

    def plan(self, query: InformationNeed) -> ProofPlan:
        if query.subject is None or query.relation is None or query.obj is None:
            return ProofPlan(query, (), UNKNOWN_COVERAGE)
        subject, relation, obj = query.subject, query.relation, query.obj
        slots = [
            ProofSlot(
                    DIRECT_PATTERN,
                    query.subject,
                    query.relation,
                    query.obj,
                    "direct conclusion",
                )
        ]
        if query.relation in {"CAN"}:
            slots.append(
                ProofSlot(
                    IMPLICATION_PATTERN,
                    query.subject,
                    "WILL",
                    query.obj,
                    "WILL can imply the requested relation",
                )
            )
        if is_inheritable(query.relation):
            slots.extend((
                ProofSlot(
                    INHERITANCE_PATTERN,
                    query.subject,
                    "IS_A",
                    None,
                    "first premise; intermediate class is unknown",
                ),
                ProofSlot(
                    INHERITANCE_PATTERN,
                    None,
                    query.relation,
                    query.obj,
                    "second premise; intermediate class is unknown",
                ),
            ))
        requirements = [
            ProofRequirement(
                DIRECT_PATTERN,
                ((subject, relation, obj),),
                (subject, relation, obj),
                "direct fact",
            )
        ]
        if query.relation == "CAN":
            requirements.append(
                ProofRequirement(
                    IMPLICATION_PATTERN,
                    ((subject, "WILL", obj),),
                    (subject, relation, obj),
                    "WILL implies CAN",
                )
            )
        if is_inheritable(query.relation):
            intermediate = ProofVariable("X")
            requirements.append(
                ProofRequirement(
                    INHERITANCE_PATTERN,
                    (
                        (subject, "IS_A", intermediate),
                        (intermediate, relation, obj),
                    ),
                    (subject, relation, obj),
                    "IS_A inheritance with one shared intermediate",
                )
            )
        return ProofPlan(
            query, tuple(slots), KNOWN_PROOF_SPACE, tuple(requirements)
        )


class ProofOrientedRetriever:
    """Retrieve facts matching planned proof slots, without reasoning."""

    def __init__(self, planner: ProofPlanner | None = None) -> None:
        self.planner = planner or ProofPlanner()

    def retrieve(
        self,
        context: ContextView,
        query: InformationNeed,
    ) -> tuple[ProofPlan, list[ProofCandidate]]:
        plan = self.planner.plan(query)
        candidates: list[ProofCandidate] = []
        inheritance_slots = tuple(
            slot for slot in plan.slots if slot.pattern == INHERITANCE_PATTERN
        )
        valid_intermediates = {
            membership.triple.obj
            for membership in context.facts
            if inheritance_slots
            and inheritance_slots[0].matches(membership.triple)
            for property_fact in context.facts
            if property_fact.triple.subject == membership.triple.obj
            and inheritance_slots[-1].matches(property_fact.triple)
            and is_inheritable(property_fact.triple.relation)
        }
        for fact in context.facts:
            matches = tuple(slot for slot in plan.slots if slot.matches(fact.triple))
            if (
                matches
                and any(slot.pattern == INHERITANCE_PATTERN for slot in matches)
                and fact.triple.subject not in valid_intermediates
                and fact.triple.obj not in valid_intermediates
            ):
                matches = tuple(
                    slot for slot in matches
                    if slot.pattern != INHERITANCE_PATTERN
                )
            if not matches:
                continue
            reasons = tuple(
                f"matches planned {slot.pattern} evidence slot"
                for slot in matches
            )
            candidates.append(ProofCandidate(fact, matches, reasons))
        return plan, candidates
