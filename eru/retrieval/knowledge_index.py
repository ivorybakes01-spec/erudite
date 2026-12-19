"""
knowledge_index.py
-------------------
Structural lookup over stored triples.

The index deliberately knows nothing about proof rules or inference. It only
answers triple-pattern lookups where None represents an unconstrained slot.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from eru.language.parser import Triple


TriplePattern = tuple[str | None, str | None, str | None]


class KnowledgeIndex:
    """An in-memory exact index for structural triple lookups."""

    def __init__(self, facts: Iterable[Triple] = ()) -> None:
        self._facts: dict[Triple, None] = {}
        self._by_subject: dict[str, set[Triple]] = defaultdict(set)
        self._by_relation: dict[str, set[Triple]] = defaultdict(set)
        self._by_object: dict[str, set[Triple]] = defaultdict(set)
        for fact in facts:
            self.add(fact)

    def add(self, fact: Triple) -> None:
        """Store one fact; repeated identical triples are one indexed fact."""
        if fact in self._facts:
            return
        self._facts[fact] = None
        self._by_subject[fact.subject].add(fact)
        self._by_relation[fact.relation].add(fact)
        self._by_object[fact.obj].add(fact)

    def add_all(self, facts: Iterable[Triple]) -> None:
        for fact in facts:
            self.add(fact)

    def lookup(
        self,
        subject: str | None = None,
        relation: str | None = None,
        obj: str | None = None,
    ) -> tuple[Triple, ...]:
        """Return facts matching the supplied structural triple pattern."""
        matches, _ = self.lookup_with_stats(subject, relation, obj)
        return matches

    def lookup_with_stats(
        self,
        subject: str | None = None,
        relation: str | None = None,
        obj: str | None = None,
    ) -> tuple[tuple[Triple, ...], int]:
        """Return matching facts and the number of bucket facts inspected."""
        constrained_sets = []
        if subject is not None:
            constrained_sets.append(self._by_subject.get(subject, set()))
        if relation is not None:
            constrained_sets.append(self._by_relation.get(relation, set()))
        if obj is not None:
            constrained_sets.append(self._by_object.get(obj, set()))

        if not constrained_sets:
            candidates = self._facts.keys()
        else:
            candidates = min(constrained_sets, key=len)
        inspected = len(candidates)

        matches = tuple(
            sorted(
                (
                    fact
                    for fact in candidates
                    if fact.component_count == 3
                    if (subject is None or fact.subject == subject)
                    and (relation is None or fact.relation == relation)
                    and (obj is None or fact.obj == obj)
                ),
                key=lambda fact: (fact.subject, fact.relation, fact.obj),
            )
        )
        return matches, inspected

    def lookup_cbits(
        self,
        *,
        subject: str | None = None,
        relation: str | None = None,
        obj: str | None = None,
        fourth_role: str | None = None,
        fourth_component: str | None = None,
        modifier: str | None = None,
        size: str | None = None,
    ) -> tuple[Triple, ...]:
        """Return complete CBits, optionally matching predicate-role fields."""
        return tuple(
            sorted(
                (
                    fact
                    for fact in self._facts
                    if (subject is None or fact.subject == subject)
                    and (relation is None or fact.relation == relation)
                    and (obj is None or fact.obj == obj)
                    and (fourth_role is None or fact.fourth_role == fourth_role)
                    and (
                        fourth_component is None
                        or fact.fourth_component == fourth_component
                    )
                    and (modifier is None or fact.modifier == modifier)
                    and (size is None or fact.size == size)
                ),
                key=lambda fact: (
                    fact.subject,
                    fact.relation,
                    fact.obj,
                    fact.fourth_role or "",
                    fact.fourth_component or "",
                    fact.modifier or "",
                ),
            )
        )

    def lookup_pattern(self, pattern: TriplePattern) -> tuple[Triple, ...]:
        return self.lookup(*pattern)

    def __len__(self) -> int:
        return len(self._facts)
