"""
indexed_candidates.py
----------------------
Turn one declarative proof requirement into dependent index lookups.

This layer plans candidate retrieval only. It does not infer conclusions or
decide whether a requirement is proven; ProofEvaluator remains responsible for
that final verification.
"""

from __future__ import annotations

from dataclasses import dataclass

from eru.retrieval.knowledge_index import KnowledgeIndex
from eru.language.parser import Triple
from eru.retrieval.proof_retrieval import ProofRequirement, ProofVariable


@dataclass(frozen=True)
class CandidateRetrieval:
    candidates: tuple[Triple, ...]
    lookup_count: int
    inspected_count: int
    premise_order: tuple[int, ...] = ()


class IndexedCandidatePlanner:
    """Retrieve facts participating in complete requirement matches."""

    def retrieve(
        self,
        requirement: ProofRequirement,
        index: KnowledgeIndex,
    ) -> CandidateRetrieval:
        self._lookup_count = 0
        self._inspected_count = 0
        self._premise_order: list[int] = []
        matches: list[tuple[Triple, ...]] = []
        self._match(
            requirement,
            index,
            premise_index=0,
            bindings={},
            premises=[],
            matches=matches,
        )

        candidates = {
            fact
            for premise_path in matches
            for fact in premise_path
        }
        return CandidateRetrieval(
            tuple(sorted(candidates, key=lambda fact: (fact.subject, fact.relation, fact.obj))),
            self._lookup_count,
            self._inspected_count,
            tuple(self._premise_order),
        )

    def _match(
        self,
        requirement: ProofRequirement,
        index: KnowledgeIndex,
        premise_index: int,
        bindings: dict[str, str],
        premises: list[Triple],
        matches: list[tuple[Triple, ...]],
        remaining: tuple[int, ...] | None = None,
    ) -> None:
        if remaining is None:
            remaining = tuple(range(len(requirement.premises)))
        if not remaining:
            matches.append(tuple(premises))
            return

        premise_index = self._choose_premise(
            requirement, index, bindings, remaining
        )
        if premise_index not in self._premise_order:
            self._premise_order.append(premise_index)
        template = requirement.premises[premise_index]
        pattern = tuple(
            bindings.get(value.name) if isinstance(value, ProofVariable) else value
            for value in template
        )
        facts, inspected = index.lookup_with_stats(*pattern)
        self._lookup_count += 1
        self._inspected_count += inspected
        for fact in facts:
            next_bindings = dict(bindings)
            if self._matches(template, fact, next_bindings):
                self._match(
                    requirement,
                    index,
                    premise_index + 1,
                    next_bindings,
                    premises + [fact],
                    matches,
                    tuple(item for item in remaining if item != premise_index),
                )

    @staticmethod
    def _choose_premise(
        requirement: ProofRequirement,
        index: KnowledgeIndex,
        bindings: dict[str, str],
        remaining: tuple[int, ...],
    ) -> int:
        estimates: list[tuple[int, int]] = []
        for premise_index in remaining:
            template = requirement.premises[premise_index]
            pattern = tuple(
                bindings.get(value.name)
                if isinstance(value, ProofVariable)
                else value
                for value in template
            )
            _, inspected = index.lookup_with_stats(*pattern)
            estimates.append((inspected, premise_index))
        return min(estimates)[1]

    @staticmethod
    def _matches(
        template: tuple[str | ProofVariable, ...],
        fact: Triple,
        bindings: dict[str, str],
    ) -> bool:
        for expected, actual in zip(template, (fact.subject, fact.relation, fact.obj)):
            if isinstance(expected, ProofVariable):
                bound = bindings.get(expected.name)
                if bound is not None and bound != actual:
                    return False
                bindings[expected.name] = actual
            elif expected != actual:
                return False
        return True
