"""
index_benchmark.py
-------------------
Opt-in measurements for KnowledgeIndex selection and lookup cost.

Run directly:

    /usr/bin/python3 index_benchmark.py

This is intentionally separate from the unittest suite. Timings are
environment-dependent and are reported, not asserted.
"""

from __future__ import annotations

import argparse
import time
import tracemalloc
from dataclasses import dataclass

from eru.retrieval.knowledge_index import KnowledgeIndex
from eru.language.parser import Triple
from eru.retrieval.proof_retrieval import ProofRequirement, ProofVariable
from eru.retrieval.indexed_candidates import IndexedCandidatePlanner
from eru.retrieval.proof_evaluator import ProofEvaluator


Query = tuple[str | None, str | None, str | None]


@dataclass(frozen=True)
class BenchmarkResult:
    size: int
    query_name: str
    scan_ms: float
    indexed_ms: float
    build_ms: float
    peak_build_mib: float
    scan_inspected: int
    indexed_inspected: int
    candidates: int


def build_facts(size: int) -> list[Triple]:
    """Build a repeatable corpus with rare and common dimensions."""
    facts = [
        Triple("DOG", "IS_A", "ANIMAL"),
        Triple("ANIMAL", "CAN", "BREATHE"),
    ]
    for index in range(max(0, size - len(facts))):
        entity = f"ENTITY_{index}"
        relation = "CAN" if index % 2 == 0 else "NEEDS"
        obj = "BREATHE" if index % 3 == 0 else "WATER"
        facts.append(Triple(entity, relation, obj))
    return facts[:size]


def measure(
    size: int,
    query_name: str,
    query: Query,
    repeats: int,
) -> BenchmarkResult:
    facts = build_facts(size)
    tracemalloc.start()
    build_start = time.perf_counter()
    index = KnowledgeIndex(facts)
    build_ms = (time.perf_counter() - build_start) * 1_000
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    scan_start = time.perf_counter()
    scan_candidates = [
        fact
        for fact in facts
        if (query[0] is None or fact.subject == query[0])
        and (query[1] is None or fact.relation == query[1])
        and (query[2] is None or fact.obj == query[2])
    ]
    scan_candidates.sort(
        key=lambda fact: (fact.subject, fact.relation, fact.obj)
    )
    scan_ms = (time.perf_counter() - scan_start) * 1_000

    indexed_start = time.perf_counter()
    indexed_candidates: tuple[Triple, ...] = ()
    indexed_inspected = 0
    for _ in range(repeats):
        indexed_candidates, indexed_inspected = index.lookup_with_stats(*query)
    indexed_ms = (time.perf_counter() - indexed_start) * 1_000 / repeats

    if tuple(scan_candidates) != indexed_candidates:
        raise AssertionError(f"lookup mismatch for {query_name}")

    return BenchmarkResult(
        size=size,
        query_name=query_name,
        scan_ms=scan_ms,
        indexed_ms=indexed_ms,
        build_ms=build_ms,
        peak_build_mib=peak / (1024 * 1024),
        scan_inspected=len(facts),
        indexed_inspected=indexed_inspected,
        candidates=len(indexed_candidates),
    )


def benchmark(
    sizes: list[int],
    repeats: int = 5,
) -> list[BenchmarkResult]:
    queries: list[tuple[str, Query]] = [
        ("rare_subject", ("DOG", None, None)),
        ("common_relation", (None, "CAN", None)),
        ("common_object", (None, None, "BREATHE")),
        ("unconstrained", (None, None, None)),
        ("exact_triple", ("DOG", "IS_A", "ANIMAL")),
    ]
    return [
        measure(size, query_name, query, repeats)
        for size in sizes
        for query_name, query in queries
    ]


def print_report(results: list[BenchmarkResult]) -> None:
    print(
        "size query scan_ms indexed_ms build_ms peak_build_mib "
        "scan_inspected indexed_inspected candidates"
    )
    for result in results:
        print(
            f"{result.size} {result.query_name} "
            f"{result.scan_ms:.3f} {result.indexed_ms:.3f} "
            f"{result.build_ms:.3f} {result.peak_build_mib:.2f} "
            f"{result.scan_inspected} {result.indexed_inspected} "
            f"{result.candidates}"
        )


def dependent_scan(
    requirement: ProofRequirement,
    facts: list[Triple],
) -> tuple[tuple[Triple, ...], int]:
    """Match a requirement by scanning every fact at each dependent step."""
    matches: list[tuple[Triple, ...]] = []
    inspected = 0

    def match(
        premise_index: int,
        bindings: dict[str, str],
        premises: list[Triple],
    ) -> None:
        nonlocal inspected
        if premise_index == len(requirement.premises):
            matches.append(tuple(premises))
            return
        template = requirement.premises[premise_index]
        for fact in facts:
            inspected += 1
            next_bindings = dict(bindings)
            pattern_matches = True
            for expected, actual in zip(
                template, (fact.subject, fact.relation, fact.obj)
            ):
                if isinstance(expected, ProofVariable):
                    bound = next_bindings.get(expected.name)
                    if bound is not None and bound != actual:
                        pattern_matches = False
                        break
                    next_bindings[expected.name] = actual
                elif expected != actual:
                    pattern_matches = False
                    break
            if pattern_matches:
                match(premise_index + 1, next_bindings, premises + [fact])

    match(0, {}, [])
    candidates = {
        fact
        for premise_path in matches
        for fact in premise_path
    }
    return (
        tuple(
            sorted(
                candidates,
                key=lambda fact: (fact.subject, fact.relation, fact.obj),
            )
        ),
        inspected,
    )


def dependent_report(size: int) -> None:
    facts = build_facts(size)
    requirement = ProofRequirement(
        "IS_A_INHERITANCE",
        (
            ("DOG", "IS_A", ProofVariable("X")),
            (ProofVariable("X"), "CAN", "BREATHE"),
        ),
        ("DOG", "CAN", "BREATHE"),
        "IS_A inheritance with one shared intermediate",
    )
    scan_candidates, scan_inspected = dependent_scan(requirement, facts)
    index = KnowledgeIndex(facts)
    indexed = IndexedCandidatePlanner().retrieve(requirement, index)
    scan_proofs = ProofEvaluator().evaluate(requirement, scan_candidates)
    indexed_proofs = ProofEvaluator().evaluate(requirement, indexed.candidates)
    if scan_candidates != indexed.candidates:
        raise AssertionError("dependent lookup candidate mismatch")
    if len(scan_proofs) != len(indexed_proofs):
        raise AssertionError("dependent lookup proof mismatch")
    print(
        "\ndependent proof workload\n"
        "size approach inspected index_operations candidates proofs\n"
        f"{size} scan {scan_inspected} - {len(scan_candidates)} "
        f"{len(scan_proofs)}\n"
        f"{size} indexed {indexed.inspected_count} "
        f"{indexed.lookup_count} {len(indexed.candidates)} "
        f"{len(indexed_proofs)}"
    )


def branching_report(branches: list[int]) -> None:
    """Measure dependent joins when the first premise has many bindings."""
    requirements = {
        "membership_first": ProofRequirement(
            "IS_A_INHERITANCE",
            (
                ("DOG", "IS_A", ProofVariable("X")),
                (ProofVariable("X"), "CAN", "BREATHE"),
            ),
            ("DOG", "CAN", "BREATHE"),
            "membership premise first",
        ),
        "property_first": ProofRequirement(
            "IS_A_INHERITANCE",
            (
                (ProofVariable("X"), "CAN", "BREATHE"),
                ("DOG", "IS_A", ProofVariable("X")),
            ),
            ("DOG", "CAN", "BREATHE"),
            "property premise first",
        ),
    }
    print(
        "\nbranching dependent proof workload\n"
        "branches order first_candidates index_operations inspected "
        "candidates proofs"
    )
    for branch_count in branches:
        facts = [
            Triple("DOG", "IS_A", f"CLASS_{index}")
            for index in range(branch_count)
        ]
        facts.append(Triple("CLASS_0", "CAN", "BREATHE"))
        index = KnowledgeIndex(facts)
        for name, requirement in requirements.items():
            indexed = IndexedCandidatePlanner().retrieve(requirement, index)
            proofs = ProofEvaluator().evaluate(requirement, indexed.candidates)
            print(
                f"{branch_count} {name} "
                f"{branch_count if name == 'membership_first' else 1} "
                f"{indexed.lookup_count} {indexed.inspected_count} "
                f"{len(indexed.candidates)} {len(proofs)}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sizes",
        nargs="+",
        type=int,
        default=[100, 1_000, 10_000, 100_000],
    )
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument(
        "--branching-sizes",
        nargs="+",
        type=int,
        default=[1, 10, 100, 1_000, 10_000],
    )
    args = parser.parse_args()
    print_report(benchmark(args.sizes, args.repeats))
    for size in args.sizes:
        dependent_report(size)
    branching_report(args.branching_sizes)


if __name__ == "__main__":
    main()
