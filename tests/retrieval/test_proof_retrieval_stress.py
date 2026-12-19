"""Adversarial measurements for proof-oriented retrieval.

This suite deliberately includes noise, competing proof shapes, distractor
entities, and incomplete proofs. It does not change the planner or scorer.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import unittest

from eru.runtime.discourse import InformationNeed, WorkingContext
from eru.retrieval.proof_retrieval import (
    DIRECT_PATTERN,
    IMPLICATION_PATTERN,
    INHERITANCE_PATTERN,
    ProofCandidate,
    ProofOrientedRetriever,
)


STRESS_PASSAGE = (
    # Valid inheritance proof.
    "A dog is an animal. Animals can breathe. "
    # Same-entity noise.
    "The dog is hungry. The dog is brown. The dog entered the house. "
    "The dog entered the yard. The dog can run. The dog can sleep. "
    # Fake proof paths.
    "A dog is a pet. Pets can play. "
    "A dog is a mammal. Mammals can walk. "
    # A second valid proof of the same conclusion.
    "The dog will breathe. "
    # Other entities and distractor chains.
    "A cat is an animal. A cat can breathe. "
    "A cat is a pet. Pets can play. "
    "A house is a building. Buildings can stand. "
    # Incomplete proof that must not be returned as sufficient evidence.
    "A fox is a creature."
)

COMPETING_PROOF_PASSAGE = (
    "A dog can breathe. "
    "A dog will breathe. "
    "A dog is an animal. Animals can breathe. "
    "A cat will breathe. "
    "A dog is a pet. Pets can play. "
    "Animals can run. "
    "A house is a building. Buildings can stand. "
    "A dog will run. "
    "A mammal can breathe."
)


@dataclass(frozen=True)
class StressCase:
    name: str
    query: InformationNeed
    required: frozenset[tuple[str, str, str]]


CASES = (
    StressCase(
        "multiple valid proofs",
        InformationNeed("DOG", "CAN", "BREATHE"),
        frozenset({
            ("DOG", "IS_A", "ANIMAL"),
            ("ANIMAL", "CAN", "BREATHE"),
            ("DOG", "WILL", "BREATHE"),
        }),
    ),
    StressCase(
        "missing inheritance premise",
        InformationNeed("FOX", "CAN", "BREATHE"),
        frozenset(),
    ),
)


def triples(candidates: list[ProofCandidate]) -> set[tuple[str, str, str]]:
    return {
        (candidate.triple.subject, candidate.triple.relation, candidate.triple.obj)
        for candidate in candidates
    }


class ProofRetrievalStressTests(unittest.TestCase):
    def setUp(self) -> None:
        self.context = WorkingContext()
        self.context.process(STRESS_PASSAGE)
        self.retriever = ProofOrientedRetriever()

    def retrieve(self, query: InformationNeed) -> list[ProofCandidate]:
        return self.retriever.retrieve(self.context, query)[1]

    def test_same_entity_noise_is_excluded(self) -> None:
        candidates = self.retrieve(InformationNeed("DOG", "CAN", "BREATHE"))

        self.assertNotIn(("DOG", "HAS_PROPERTY", "HUNGRY"), triples(candidates))
        self.assertNotIn(("DOG", "DOES", "HOUSE"), triples(candidates))
        self.assertNotIn(("DOG", "CAN", "RUN"), triples(candidates))

    def test_fake_proof_paths_are_not_treated_as_breathe_proofs(self) -> None:
        candidates = self.retrieve(InformationNeed("DOG", "CAN", "BREATHE"))

        self.assertNotIn(("DOG", "IS_A", "PET"), triples(candidates))
        self.assertNotIn(("PET", "CAN", "PLAY"), triples(candidates))
        self.assertNotIn(("DOG", "IS_A", "MAMMAL"), triples(candidates))
        self.assertNotIn(("MAMMAL", "CAN", "WALK"), triples(candidates))

    def test_multiple_valid_proofs_are_preserved(self) -> None:
        candidates = self.retrieve(InformationNeed("DOG", "CAN", "BREATHE"))
        candidate_triples = triples(candidates)

        self.assertTrue({
            ("DOG", "IS_A", "ANIMAL"),
            ("ANIMAL", "CAN", "BREATHE"),
            ("DOG", "WILL", "BREATHE"),
        } <= candidate_triples)
        patterns = Counter(
            slot.pattern
            for candidate in candidates
            for slot in candidate.slots
        )
        self.assertGreaterEqual(patterns[INHERITANCE_PATTERN], 2)
        self.assertGreaterEqual(patterns[IMPLICATION_PATTERN], 1)

    def test_distractor_entities_do_not_replace_dog_proof(self) -> None:
        candidates = self.retrieve(InformationNeed("DOG", "CAN", "BREATHE"))

        self.assertIn(("DOG", "IS_A", "ANIMAL"), triples(candidates))
        self.assertIn(("DOG", "WILL", "BREATHE"), triples(candidates))
        self.assertNotIn(("HOUSE", "CAN", "STAND"), triples(candidates))
        self.assertNotIn(("CAT", "IS_A", "PET"), triples(candidates))

    def test_incomplete_proof_returns_no_orphan_premise(self) -> None:
        candidates = self.retrieve(InformationNeed("FOX", "CAN", "BREATHE"))

        self.assertEqual(candidates, [])

    def test_proof_size_is_measured_not_invented(self) -> None:
        candidates = self.retrieve(InformationNeed("DOG", "CAN", "BREATHE"))
        premise_counts = {
            (candidate.triple.subject, candidate.triple.relation, candidate.triple.obj):
                len(candidate.slots)
            for candidate in candidates
        }

        self.assertEqual(
            premise_counts[("DOG", "WILL", "BREATHE")],
            1,
        )
        self.assertEqual(
            premise_counts[("DOG", "IS_A", "ANIMAL")],
            1,
        )
        self.assertEqual(
            premise_counts[("ANIMAL", "CAN", "BREATHE")],
            1,
        )

    def test_stress_cases_have_independent_required_sets(self) -> None:
        for case in CASES:
            candidates = self.retrieve(case.query)
            found = triples(candidates)
            self.assertTrue(case.required <= found, case.name)

    def test_retrieval_does_not_mutate_stress_context(self) -> None:
        before = list(self.context.facts)
        for case in CASES:
            self.retrieve(case.query)

        self.assertEqual(self.context.facts, before)

    def test_wildcard_inheritance_slot_does_not_leak_unrelated_subjects(self) -> None:
        candidates = self.retrieve(InformationNeed("DOG", "CAN", "BREATHE"))

        # The retriever validates the pair of inheritance slots against a
        # shared intermediate concept, so CAT's fact cannot fill DOG's proof.
        self.assertNotIn(("CAT", "CAN", "BREATHE"), triples(candidates))


class CompetingProofStructureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.context = WorkingContext()
        self.context.process(COMPETING_PROOF_PASSAGE)
        self.retriever = ProofOrientedRetriever()
        self.query = InformationNeed("DOG", "CAN", "BREATHE")

    def test_all_three_supported_proof_mechanisms_are_planned(self) -> None:
        plan, _ = self.retriever.retrieve(self.context, self.query)

        self.assertEqual(
            {slot.pattern for slot in plan.slots},
            {DIRECT_PATTERN, IMPLICATION_PATTERN, INHERITANCE_PATTERN},
        )

    def test_all_valid_competing_paths_are_retrieved(self) -> None:
        _, candidates = self.retriever.retrieve(self.context, self.query)

        self.assertEqual(
            triples(candidates),
            {
                ("DOG", "CAN", "BREATHE"),
                ("DOG", "WILL", "BREATHE"),
                ("DOG", "IS_A", "ANIMAL"),
                ("ANIMAL", "CAN", "BREATHE"),
            },
        )

    def test_competing_paths_keep_their_mechanism_labels(self) -> None:
        _, candidates = self.retriever.retrieve(self.context, self.query)
        by_triple = {
            (
                candidate.triple.subject,
                candidate.triple.relation,
                candidate.triple.obj,
            ): {slot.pattern for slot in candidate.slots}
            for candidate in candidates
        }

        self.assertIn(DIRECT_PATTERN, by_triple[("DOG", "CAN", "BREATHE")])
        self.assertIn(IMPLICATION_PATTERN, by_triple[("DOG", "WILL", "BREATHE")])
        self.assertIn(
            INHERITANCE_PATTERN,
            by_triple[("DOG", "IS_A", "ANIMAL")],
        )
        self.assertIn(
            INHERITANCE_PATTERN,
            by_triple[("ANIMAL", "CAN", "BREATHE")],
        )

    def test_near_miss_and_unrelated_proof_shapes_are_excluded(self) -> None:
        _, candidates = self.retriever.retrieve(self.context, self.query)
        found = triples(candidates)

        self.assertNotIn(("CAT", "WILL", "BREATHE"), found)
        self.assertNotIn(("DOG", "IS_A", "PET"), found)
        self.assertNotIn(("PET", "CAN", "PLAY"), found)
        self.assertNotIn(("ANIMAL", "CAN", "RUN"), found)
        self.assertNotIn(("DOG", "WILL", "RUN"), found)
        self.assertNotIn(("MAMMAL", "CAN", "BREATHE"), found)

    def test_competing_proof_retrieval_has_no_unnecessary_candidates(self) -> None:
        _, candidates = self.retriever.retrieve(self.context, self.query)
        required = {
            ("DOG", "CAN", "BREATHE"),
            ("DOG", "WILL", "BREATHE"),
            ("DOG", "IS_A", "ANIMAL"),
            ("ANIMAL", "CAN", "BREATHE"),
        }

        self.assertEqual(triples(candidates), required)
        self.assertEqual(len(triples(candidates) - required), 0)

    def test_competing_proof_retrieval_is_non_mutating(self) -> None:
        before = list(self.context.facts)
        self.retriever.retrieve(self.context, self.query)

        self.assertEqual(self.context.facts, before)


def print_report() -> None:
    context = WorkingContext()
    context.process(STRESS_PASSAGE)
    retriever = ProofOrientedRetriever()
    print("PROOF-ORIENTED RETRIEVAL STRESS REPORT")
    print(f"Retained facts: {len(context.facts)}")
    for case in CASES:
        plan, candidates = retriever.retrieve(context, case.query)
        found = triples(candidates)
        missing = case.required - found
        unnecessary = found - case.required
        recall = "N/A" if not case.required else f"{len(case.required - missing) / len(case.required):.0%}"
        print(f"{case.name}: {case.query.explain()}")
        print(
            f"  planned_slots={len(plan.slots)} retrieved={len(found)} "
            f"required={len(case.required)} missing={len(missing)} "
            f"recall={recall} unnecessary={len(unnecessary)}"
        )
        print(f"  candidates={sorted(found)}")
    print("Boundary observation:")
    print("  The current bounded retriever validates inheritance premises against")
    print("  a shared intermediate concept, so unrelated CAT premises do not leak")
    print("  into the DOG proof in this stress corpus.")
    competing_context = WorkingContext()
    competing_context.process(COMPETING_PROOF_PASSAGE)
    query = InformationNeed("DOG", "CAN", "BREATHE")
    plan, candidates = ProofOrientedRetriever().retrieve(competing_context, query)
    print("COMPETING PROOF STRUCTURE REPORT")
    print(f"  planned mechanisms: {sorted({slot.pattern for slot in plan.slots})}")
    print(f"  retained facts: {len(competing_context.facts)}")
    print(f"  candidates: {len(candidates)}")
    print(f"  candidate triples: {sorted(triples(candidates))}")
    print("  valid paths: direct, WILL -> CAN, IS_A inheritance")
    print("  unrelated and near-miss proof shapes: excluded")


if __name__ == "__main__":
    print_report()
