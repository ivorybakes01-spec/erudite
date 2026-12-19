"""
query_satisfaction.py
---------------------
Structural query satisfaction over retrieved contextual evidence.

The context provider selects relevant candidates. This layer checks whether
each candidate matches the requested InformationNeed without performing
inference, graph traversal, or negation reasoning.
"""

from __future__ import annotations

from dataclasses import dataclass

from eru.contracts.context import ContextView, InformationNeed, RelevanceEvidence
from eru.language.parser import Triple


SATISFIES = "SATISFIES"
DOES_NOT_SATISFY = "DOES_NOT_SATISFY"
NO_SATISFYING_FACT = "NO_SATISFYING_FACT"


@dataclass
class SatisfactionResult:
    evidence: RelevanceEvidence
    status: str
    reasons: list[str]

    @property
    def triple(self) -> Triple:
        return self.evidence.fact.triple

    def explain(self) -> str:
        return (
            f"{self.triple} [{self.status}]\n"
            + "\n".join(f"  - {reason}" for reason in self.reasons)
        )


@dataclass
class QuerySatisfaction:
    query: InformationNeed
    candidates: list[SatisfactionResult]
    status: str

    @property
    def satisfying(self) -> list[SatisfactionResult]:
        return [candidate for candidate in self.candidates
                if candidate.status == SATISFIES]

    def explain(self) -> str:
        header = f"Query: {self.query.explain()}\nStatus: {self.status}"
        details = "\n\n".join(candidate.explain() for candidate in self.candidates)
        return header + (f"\n\n{details}" if details else "")


class QuerySatisfactionLayer:
    """Evaluate retrieved candidates against an InformationNeed."""

    def evaluate(
        self,
        context: ContextView,
        query: InformationNeed,
        limit: int | None = None,
    ) -> QuerySatisfaction:
        candidates = [
            self._evaluate_candidate(query, evidence)
            for evidence in context.retrieve_for_query(query, limit=limit)
        ]
        satisfying = [candidate for candidate in candidates
                      if candidate.status == SATISFIES]
        status = SATISFIES if satisfying else NO_SATISFYING_FACT
        return QuerySatisfaction(query, candidates, status)

    @staticmethod
    def _evaluate_candidate(
        query: InformationNeed, evidence: RelevanceEvidence
    ) -> SatisfactionResult:
        actual = evidence.fact.triple
        reasons: list[str] = []
        matches = True
        for label, expected, observed in (
            ("subject", query.subject, actual.subject),
            ("relation", query.relation, actual.relation),
            ("object", query.obj, actual.obj),
        ):
            if expected is None:
                reasons.append(f"{label} is unconstrained")
            elif expected == observed:
                reasons.append(f"{label} matches {expected}")
            else:
                reasons.append(
                    f"{label} mismatch: expected {expected}, actual {observed}"
                )
                matches = False
        has_component_filter = any(
            value is not None
            for value in (
                query.fourth_component,
                query.fourth_role,
                query.modifier,
            )
        )
        if actual.component_count > 3 and not has_component_filter:
            reasons.append(
                f"{actual.size} is a complete CBit, not a triple-shaped match"
            )
            matches = False
        for label, expected, observed in (
            ("fourth component", query.fourth_component, actual.fourth_component),
            ("fourth role", query.fourth_role, actual.fourth_role),
            ("modifier", query.modifier, actual.modifier),
        ):
            if expected is None:
                continue
            if expected == observed:
                reasons.append(f"{label} matches {expected}")
            else:
                reasons.append(
                    f"{label} mismatch: expected {expected}, actual {observed}"
                )
                matches = False
        return SatisfactionResult(
            evidence=evidence,
            status=SATISFIES if matches else DOES_NOT_SATISFY,
            reasons=reasons,
        )
