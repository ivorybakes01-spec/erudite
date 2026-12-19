"""
cold_hot_query.py
------------------
Compose persistent lookup, working-memory caching, proof planning, and proof
evaluation without changing any of those layers' responsibilities.
"""

from __future__ import annotations

from dataclasses import dataclass

from eru.retrieval.indexed_candidates import IndexedCandidatePlanner
from eru.knowledge.stores.knowledge_store import PersistentKnowledgeStore, WorkingMemoryCache
from eru.contracts.context import InformationNeed
from eru.language.parser import Triple
from eru.retrieval.proof_evaluator import ProofEvaluator, ValidProof
from eru.retrieval.proof_retrieval import ProofPlanner


SUPPORTED = "SUPPORTED"
CONTRADICTED = "CONTRADICTED"
UNKNOWN = "UNKNOWN"


class CachedStoreIndex:
    """KnowledgeIndex-compatible structural adapter over cold/hot storage."""

    def __init__(
        self,
        store: PersistentKnowledgeStore,
        cache: WorkingMemoryCache,
    ) -> None:
        self.store = store
        self.cache = cache

    def lookup_with_stats(
        self,
        subject: str | None = None,
        relation: str | None = None,
        obj: str | None = None,
    ) -> tuple[tuple[Triple, ...], int]:
        facts = self.cache.lookup(self.store, subject, relation, obj)
        return facts, len(facts)


@dataclass(frozen=True)
class ColdHotTrace:
    cache_hits: int
    cache_misses: int
    cold_lookups: int
    materialized_facts: int
    store_revision: int


@dataclass(frozen=True)
class ColdHotAnswer:
    query: InformationNeed
    state: str
    proofs: tuple[ValidProof, ...]
    trace: ColdHotTrace
    negative_facts: tuple[Triple, ...] = ()


class ColdHotProofQuery:
    """Run proof requirements through a persistent store and hot cache."""

    def __init__(
        self,
        store: PersistentKnowledgeStore,
        cache: WorkingMemoryCache | None = None,
        planner: ProofPlanner | None = None,
    ) -> None:
        self.store = store
        self.cache = cache or WorkingMemoryCache()
        self.proof_planner = planner or ProofPlanner()
        self.candidate_planner = IndexedCandidatePlanner()
        self.evaluator = ProofEvaluator()

    def answer(self, query: InformationNeed) -> ColdHotAnswer:
        plan = self.proof_planner.plan(query)
        index = CachedStoreIndex(self.store, self.cache)
        before_hits = self.cache.cache_hits
        before_misses = self.cache.cache_misses
        before_cold = self.store.cold_lookup_count
        candidates: set[Triple] = set()
        for requirement in plan.requirements:
            retrieval = self.candidate_planner.retrieve(requirement, index)
            candidates.update(retrieval.candidates)
        proofs = tuple(self.evaluator.evaluate_all(plan.requirements, tuple(candidates)))
        negative_facts = () if proofs else self.store.lookup_negative(
            query.subject,
            query.relation,
            query.obj,
        )
        state = SUPPORTED if proofs else CONTRADICTED if negative_facts else UNKNOWN
        trace = ColdHotTrace(
            cache_hits=self.cache.cache_hits - before_hits,
            cache_misses=self.cache.cache_misses - before_misses,
            cold_lookups=self.store.cold_lookup_count - before_cold,
            materialized_facts=len(candidates),
            store_revision=self.store.revision,
        )
        return ColdHotAnswer(
            query,
            state,
            proofs,
            trace,
            negative_facts,
        )
