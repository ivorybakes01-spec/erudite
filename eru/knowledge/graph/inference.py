"""
inference.py
------------
The first controlled reasoning experiment: one-hop relation implication.

This layer consumes retrieval/satisfaction results but never writes inferred
facts back into WorkingContext, KnowledgeGraph, or MemoryStore.
"""

from __future__ import annotations

from dataclasses import dataclass

from eru.contracts.context import ContextView, InformationNeed
from eru.language.parser import Triple
from eru.knowledge.query_satisfaction import (
    QuerySatisfaction,
    QuerySatisfactionLayer,
)
from eru.knowledge.graph.relations import implied_relations, is_inheritable


INFERRED = "INFERRED"
DIRECT = "DIRECT"
UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class InferenceProvenance:
    premises: tuple[Triple, ...]
    inference_rule: str
    conclusion: Triple

    @property
    def source_fact(self) -> Triple:
        """Compatibility accessor for the one-premise implication rule."""
        return self.premises[0]

    def explain(self) -> str:
        premise_lines = "\n".join(f"  {premise}" for premise in self.premises)
        return (
            f"Premises:\n{premise_lines}\n"
            f"Rule: {self.inference_rule}\n"
            f"Conclusion: {self.conclusion}"
        )


@dataclass(frozen=True)
class InferenceAnswer:
    conclusion: Triple
    status: str
    direct_evidence: object | None = None
    provenance: InferenceProvenance | None = None

    def explain(self) -> str:
        lines = [f"{self.status}: {self.conclusion}"]
        if self.provenance is not None:
            lines.append("  Provenance:")
            lines.append("    " + self.provenance.explain().replace("\n", "\n    "))
        return "\n".join(lines)


@dataclass
class InferenceEvaluation:
    query: InformationNeed
    satisfaction: QuerySatisfaction
    answers: list[InferenceAnswer]
    status: str

    @property
    def direct_answers(self) -> list[InferenceAnswer]:
        return [answer for answer in self.answers if answer.status == DIRECT]

    @property
    def inferred_answers(self) -> list[InferenceAnswer]:
        return [answer for answer in self.answers if answer.status == INFERRED]

    def explain(self) -> str:
        lines = [
            f"Query: {self.query.explain()}",
            f"Status: {self.status}",
        ]
        if self.answers:
            lines.extend(answer.explain() for answer in self.answers)
        else:
            lines.append("UNKNOWN: no direct or one-hop inferred conclusion")
        return "\n\n".join(lines)


class OneHopInference:
    """Apply only relation implication to retrieved candidate facts."""

    def __init__(self, satisfaction: QuerySatisfactionLayer | None = None) -> None:
        self.satisfaction = satisfaction or QuerySatisfactionLayer()

    def evaluate(
        self,
        context: ContextView,
        query: InformationNeed,
        limit: int | None = None,
    ) -> InferenceEvaluation:
        satisfaction = self.satisfaction.evaluate(context, query, limit=limit)
        answers: list[InferenceAnswer] = [
            InferenceAnswer(
                conclusion=candidate.triple,
                status=DIRECT,
                direct_evidence=candidate.evidence,
            )
            for candidate in satisfaction.satisfying
        ]

        # A partial query can be satisfied directly, but cannot identify one
        # concrete conclusion for either bounded inference pattern.
        if (
            query.subject is not None
            and query.relation is not None
            and query.obj is not None
            and query.fourth_component is None
            and query.fourth_role is None
            and query.modifier is None
        ):
            answers.extend(self._infer_from_candidates(query, satisfaction))

        if answers:
            status = DIRECT if any(answer.status == DIRECT for answer in answers) else INFERRED
        else:
            status = UNKNOWN
        return InferenceEvaluation(query, satisfaction, answers, status)

    @staticmethod
    def _infer_from_candidates(
        query: InformationNeed, satisfaction: QuerySatisfaction
    ) -> list[InferenceAnswer]:
        conclusion = query.as_triple()
        assert conclusion is not None
        inferred: list[InferenceAnswer] = []
        seen_provenance: set[tuple[tuple[str, str, str], ...]] = set()
        triples = [candidate.triple for candidate in satisfaction.candidates]

        # Pattern 1: one-hop directional relation implication.
        for source in triples:
            if source.component_count != 3:
                continue
            source_key = (source.subject, source.relation, source.obj)
            if source.subject != conclusion.subject or source.obj != conclusion.obj:
                continue
            if conclusion.relation not in implied_relations(source.relation):
                continue
            premises = (source,)
            if tuple((p.subject, p.relation, p.obj) for p in premises) in seen_provenance:
                continue
            seen_provenance.add(tuple((p.subject, p.relation, p.obj) for p in premises))
            rule = f"{source.relation} implies {conclusion.relation}"
            inferred.append(InferenceAnswer(
                conclusion, INFERRED,
                provenance=InferenceProvenance(premises, rule, conclusion),
            ))

        # Pattern 2: bounded IS_A inheritance:
        # X IS_A Y, Y R Z -> X R Z. No recursive traversal.
        for membership in triples:
            if (
                membership.component_count != 3
                or membership.relation != "IS_A"
                or membership.subject != conclusion.subject
            ):
                continue
            for property_fact in triples:
                if (
                    property_fact.component_count != 3
                    or
                    property_fact.subject != membership.obj
                    or property_fact.relation != conclusion.relation
                    or property_fact.obj != conclusion.obj
                    or not is_inheritable(property_fact.relation)
                ):
                    continue
                premises = (membership, property_fact)
                provenance_key = tuple(
                    (p.subject, p.relation, p.obj) for p in premises
                )
                if provenance_key in seen_provenance:
                    continue
                seen_provenance.add(provenance_key)
                inferred.append(InferenceAnswer(
                    conclusion,
                    INFERRED,
                    provenance=InferenceProvenance(
                        premises, "IS_A inheritance", conclusion
                    ),
                ))
        return inferred
