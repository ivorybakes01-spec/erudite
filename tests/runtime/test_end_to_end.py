"""End-to-end measurement of the current information funnel.

This is intentionally a measurement experiment rather than a new reasoning
feature. It uses one retained context for several information needs and
records the existing pipeline boundaries.
"""

from __future__ import annotations

from dataclasses import dataclass
import unittest
from collections import Counter

from eru.runtime.answer import Answer, AnswerLayer, SUPPORTED
from eru.runtime.discourse import InformationNeed, WorkingContext
from eru.knowledge.graph.inference import InferenceEvaluation, INFERRED, UNKNOWN
from eru.retrieval.proof_retrieval import ProofOrientedRetriever
from eru.runtime.query_satisfaction import SATISFIES


PASSAGE = (
    "A dog is an animal. "
    "It can bark. "
    "Animals can breathe. "
    "The dog will run. "
    "A cat can meow. "
    "The cat watched the dog. "
    "A wall is blue. "
    "A mouse can hide. "
    "The house has a kitchen. "
    "A bird can fly. "
    "The garden is green. "
    "A chair is wooden."
)

QUERY_CASES = (
    (
        "direct contextual reference",
        InformationNeed("DOG", "CAN", "BARK"),
    ),
    (
        "one-hop implication",
        InformationNeed("DOG", "CAN", "RUN"),
    ),
    (
        "two-premise inheritance",
        InformationNeed("DOG", "CAN", "BREATHE"),
    ),
    (
        "unknown",
        InformationNeed("DOG", "NEEDS", "WATER"),
    ),
)

REQUIRED_EVIDENCE = {
    "direct contextual reference": {
        ("DOG", "CAN", "BARK"),
    },
    "one-hop implication": {
        ("DOG", "WILL", "RUN"),
    },
    "two-premise inheritance": {
        ("DOG", "IS_A", "ANIMAL"),
        ("ANIMAL", "CAN", "BREATHE"),
    },
    "unknown": set(),
}


@dataclass(frozen=True)
class FunnelMeasurement:
    name: str
    query: InformationNeed
    retained: int
    retrieved: int
    satisfying: int
    inference_premises: int
    conclusions: int
    state: str

    def report(self) -> str:
        return (
            f"{self.name}: {self.query.explain()}\n"
            f"  retained={self.retained} -> retrieved={self.retrieved} -> "
            f"satisfying={self.satisfying} -> premises={self.inference_premises} "
            f"-> conclusions={self.conclusions} -> state={self.state}"
        )


@dataclass(frozen=True)
class RetrievalBaseline:
    required: frozenset[tuple[str, str, str]]
    retrieved: frozenset[tuple[str, str, str]]
    required_retrieved: frozenset[tuple[str, str, str]]
    missing: frozenset[tuple[str, str, str]]
    unnecessary: frozenset[tuple[str, str, str]]

    @property
    def recall(self) -> float | None:
        if not self.required:
            return None
        return len(self.required_retrieved) / len(self.required)

    def report(self) -> str:
        recall = "N/A" if self.recall is None else f"{self.recall:.0%}"
        return (
            f"  required={len(self.required)} "
            f"required_retrieved={len(self.required_retrieved)} "
            f"missing={len(self.missing)} recall={recall} "
            f"unnecessary={len(self.unnecessary)}"
        )


def retrieval_baseline(
    evaluation: InferenceEvaluation,
    required: set[tuple[str, str, str]],
) -> RetrievalBaseline:
    retrieved = frozenset(
        (
            candidate.triple.subject,
            candidate.triple.relation,
            candidate.triple.obj,
        )
        for candidate in evaluation.satisfaction.candidates
    )
    required_set = frozenset(required)
    required_retrieved = required_set & retrieved
    return RetrievalBaseline(
        required=required_set,
        retrieved=retrieved,
        required_retrieved=required_retrieved,
        missing=required_set - retrieved,
        unnecessary=retrieved - required_set,
    )


def proof_retrieval_baseline(
    context: WorkingContext,
    query: InformationNeed,
    required: set[tuple[str, str, str]],
) -> RetrievalBaseline:
    _, candidates = ProofOrientedRetriever().retrieve(context, query)
    retrieved = frozenset(
        (candidate.triple.subject, candidate.triple.relation, candidate.triple.obj)
        for candidate in candidates
    )
    required_set = frozenset(required)
    return RetrievalBaseline(
        required=required_set,
        retrieved=retrieved,
        required_retrieved=required_set & retrieved,
        missing=required_set - retrieved,
        unnecessary=retrieved - required_set,
    )


DIRECT_SUPPORT = "DIRECT_SUPPORT"
INFERENCE_PREMISE = "INFERENCE_PREMISE"
CONTEXT_SUPPORT = "CONTEXT_SUPPORT"
REFERENCE_SUPPORT = "REFERENCE_SUPPORT"
IRRELEVANT = "IRRELEVANT"


@dataclass(frozen=True)
class CandidateClassification:
    candidate: object
    role: str
    reasons: tuple[str, ...]


def classify_candidates(
    context: WorkingContext,
    evaluation: InferenceEvaluation,
    meanings: list | None = None,
) -> list[CandidateClassification]:
    """Classify retrieved candidates after observing downstream use.

    This is intentionally a measurement pass, not a retrieval rule. It
    describes how the current pipeline used each candidate after the fact.
    """
    direct_keys = {
        (answer.conclusion.subject, answer.conclusion.relation, answer.conclusion.obj)
        for answer in evaluation.direct_answers
    }
    premise_keys = {
        (premise.subject, premise.relation, premise.obj)
        for answer in evaluation.inferred_answers
        if answer.provenance is not None
        for premise in answer.provenance.premises
    }
    reference_fact_keys = {
        (meaning.triple.subject, meaning.triple.relation, meaning.triple.obj)
        for meaning in (meanings or [])
        if meaning.triple is not None
        and meaning.references
        and any(reference.status == "RESOLVED" for reference in meaning.references)
    }
    classifications: list[CandidateClassification] = []
    for evidence in evaluation.satisfaction.candidates:
        triple = evidence.triple
        key = (triple.subject, triple.relation, triple.obj)
        if key in direct_keys:
            role = DIRECT_SUPPORT
            reasons = ("candidate directly supports the query conclusion",)
        elif key in premise_keys:
            role = INFERENCE_PREMISE
            reasons = ("candidate appears in controlled inference provenance",)
        elif key in reference_fact_keys:
            role = REFERENCE_SUPPORT
            reasons = ("candidate was produced from a resolved contextual reference",)
        elif evidence.status == SATISFIES:
            role = CONTEXT_SUPPORT
            reasons = ("candidate satisfies the structure but was not used in a final path",)
        else:
            role = IRRELEVANT
            reasons = ("candidate was retrieved but used by neither satisfaction nor inference",)
        classifications.append(CandidateClassification(evidence, role, reasons))
    return classifications


def measure(
    name: str,
    context: WorkingContext,
    answer_layer: AnswerLayer,
    query: InformationNeed,
) -> tuple[FunnelMeasurement, Answer, InferenceEvaluation]:
    evaluation = answer_layer.inference.evaluate(context, query)
    answer = answer_layer.aggregate(evaluation)
    premises = sum(
        len(item.provenance.premises)
        for item in evaluation.inferred_answers
        if item.provenance is not None
    )
    measurement = FunnelMeasurement(
        name=name,
        query=query,
        retained=len(context.facts),
        retrieved=len(evaluation.satisfaction.candidates),
        satisfying=len(evaluation.satisfaction.satisfying),
        inference_premises=premises,
        conclusions=len(answer.conclusions),
        state=answer.state,
    )
    return measurement, answer, evaluation


class EndToEndMeasurementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.context = WorkingContext()
        cls.meanings = cls.context.process(PASSAGE)
        cls.answer_layer = AnswerLayer()
        cls.        queries = QUERY_CASES

    def test_context_contains_multiple_entities_and_distractors(self) -> None:
        self.assertGreaterEqual(len(self.context.facts), 10)
        entities = {
            value
            for fact in self.context.facts
            for value in (fact.triple.subject, fact.triple.obj)
        }
        self.assertGreaterEqual(len(entities), 8)

    def test_contextual_reference_is_resolved_before_retrieval(self) -> None:
        second = self.meanings[1]

        self.assertEqual(second.references[0].status, "RESOLVED")
        self.assertEqual(second.references[0].chosen, "DOG")
        self.assertTrue(any(
            fact.triple == second.triple for fact in self.context.facts
        ))

    def test_funnel_measurements_cover_all_pipeline_stages(self) -> None:
        measurements = [
            measure(name, self.context, self.answer_layer, query)[0]
            for name, query in self.queries
        ]

        self.assertTrue(all(item.retained == len(self.context.facts)
                            for item in measurements))
        self.assertTrue(all(item.retrieved >= item.satisfying
                            for item in measurements))
        self.assertEqual(
            {item.name for item in measurements},
            {
                "direct contextual reference",
                "one-hop implication",
                "two-premise inheritance",
                "unknown",
            },
        )

    def test_direct_contextual_reference_is_supported(self) -> None:
        measurement, answer, _ = measure(
            "direct contextual reference",
            self.context,
            self.answer_layer,
            InformationNeed("DOG", "CAN", "BARK"),
        )

        self.assertEqual(answer.state, SUPPORTED)
        self.assertGreaterEqual(measurement.satisfying, 1)
        self.assertEqual(measurement.inference_premises, 0)

    def test_one_hop_funnel_ends_supported_with_one_premise(self) -> None:
        measurement, answer, evaluation = measure(
            "one-hop implication",
            self.context,
            self.answer_layer,
            InformationNeed("DOG", "CAN", "RUN"),
        )

        self.assertEqual(answer.state, SUPPORTED)
        self.assertEqual(measurement.satisfying, 0)
        self.assertEqual(measurement.inference_premises, 1)
        self.assertEqual(measurement.conclusions, 1)
        self.assertEqual(evaluation.inferred_answers[0].status, INFERRED)

    def test_two_premise_funnel_records_both_premises(self) -> None:
        measurement, answer, evaluation = measure(
            "two-premise inheritance",
            self.context,
            self.answer_layer,
            InformationNeed("DOG", "CAN", "BREATHE"),
        )

        self.assertEqual(answer.state, SUPPORTED)
        self.assertEqual(measurement.satisfying, 0)
        self.assertEqual(measurement.inference_premises, 2)
        self.assertEqual(measurement.conclusions, 1)
        self.assertEqual(
            len(evaluation.inferred_answers[0].provenance.premises),
            2,
        )

    def test_unknown_funnel_never_becomes_false(self) -> None:
        measurement, answer, _ = measure(
            "unknown",
            self.context,
            self.answer_layer,
            InformationNeed("DOG", "NEEDS", "WATER"),
        )

        self.assertEqual(answer.state, UNKNOWN)
        self.assertEqual(measurement.conclusions, 0)
        self.assertNotEqual(answer.state, "FALSE")

    def test_distractors_can_leak_into_candidate_generation_but_not_answers(self) -> None:
        _, answer, evaluation = measure(
            "two-premise inheritance",
            self.context,
            self.answer_layer,
            InformationNeed("DOG", "CAN", "BREATHE"),
        )

        self.assertTrue(any(
            candidate.status != "SATISFIES"
            for candidate in evaluation.satisfaction.candidates
        ))
        self.assertEqual(len(answer.conclusions), 1)
        self.assertTrue(all(
            conclusion.conclusion.subject == "DOG"
            for conclusion in answer.conclusions
        ))

    def test_candidate_roles_are_measured_after_downstream_processing(self) -> None:
        _, _, evaluation = measure(
            "two-premise inheritance",
            self.context,
            self.answer_layer,
            InformationNeed("DOG", "CAN", "BREATHE"),
        )
        roles = [
            item.role
            for item in classify_candidates(self.context, evaluation, self.meanings)
        ]

        self.assertIn(INFERENCE_PREMISE, roles)
        self.assertIn(IRRELEVANT, roles)
        self.assertEqual(roles.count(INFERENCE_PREMISE), 2)

    def test_direct_support_is_distinguished_from_inference_premises(self) -> None:
        _, _, evaluation = measure(
            "direct contextual reference",
            self.context,
            self.answer_layer,
            InformationNeed("DOG", "CAN", "BARK"),
        )
        classifications = classify_candidates(self.context, evaluation, self.meanings)

        self.assertTrue(any(item.role == DIRECT_SUPPORT for item in classifications))
        self.assertFalse(any(item.role == INFERENCE_PREMISE for item in classifications))

    def test_direct_required_evidence_is_fully_retrieved(self) -> None:
        _, _, evaluation = measure(
            "direct contextual reference",
            self.context,
            self.answer_layer,
            InformationNeed("DOG", "CAN", "BARK"),
        )
        baseline = retrieval_baseline(
            evaluation, REQUIRED_EVIDENCE["direct contextual reference"]
        )

        self.assertEqual(baseline.recall, 1.0)
        self.assertFalse(baseline.missing)

    def test_one_hop_required_premise_is_fully_retrieved(self) -> None:
        _, _, evaluation = measure(
            "one-hop implication",
            self.context,
            self.answer_layer,
            InformationNeed("DOG", "CAN", "RUN"),
        )
        baseline = retrieval_baseline(
            evaluation, REQUIRED_EVIDENCE["one-hop implication"]
        )

        self.assertEqual(baseline.recall, 1.0)
        self.assertFalse(baseline.missing)

    def test_two_premise_required_evidence_is_fully_retrieved(self) -> None:
        _, _, evaluation = measure(
            "two-premise inheritance",
            self.context,
            self.answer_layer,
            InformationNeed("DOG", "CAN", "BREATHE"),
        )
        baseline = retrieval_baseline(
            evaluation, REQUIRED_EVIDENCE["two-premise inheritance"]
        )

        self.assertEqual(baseline.recall, 1.0)
        self.assertFalse(baseline.missing)

    def test_baseline_can_measure_missing_required_evidence_independently(self) -> None:
        _, _, evaluation = measure(
            "one-hop implication",
            self.context,
            self.answer_layer,
            InformationNeed("DOG", "CAN", "RUN"),
        )
        required = {
            ("DOG", "WILL", "RUN"),
            ("DOG", "IS_A", "MISSING_CLASS"),
        }
        baseline = retrieval_baseline(evaluation, required)

        self.assertEqual(baseline.required_retrieved,
                         frozenset({("DOG", "WILL", "RUN")}))
        self.assertEqual(baseline.missing,
                         frozenset({("DOG", "IS_A", "MISSING_CLASS")}))
        self.assertEqual(baseline.recall, 0.5)

    def test_unknown_query_has_no_required_evidence_and_recall_is_not_applicable(self) -> None:
        _, _, evaluation = measure(
            "unknown",
            self.context,
            self.answer_layer,
            InformationNeed("DOG", "NEEDS", "WATER"),
        )
        baseline = retrieval_baseline(evaluation, REQUIRED_EVIDENCE["unknown"])

        self.assertEqual(baseline.required, frozenset())
        self.assertIsNone(baseline.recall)
        self.assertFalse(baseline.missing)

    def test_baseline_reports_unnecessary_candidates(self) -> None:
        _, _, evaluation = measure(
            "two-premise inheritance",
            self.context,
            self.answer_layer,
            InformationNeed("DOG", "CAN", "BREATHE"),
        )
        baseline = retrieval_baseline(
            evaluation, REQUIRED_EVIDENCE["two-premise inheritance"]
        )

        self.assertGreater(len(baseline.unnecessary), 0)
        self.assertEqual(
            len(baseline.unnecessary) + len(baseline.required_retrieved),
            len(baseline.retrieved),
        )

    def test_proof_retrieval_preserves_required_evidence_recall(self) -> None:
        for name, query in self.queries:
            _, _, evaluation = measure(name, self.context, self.answer_layer, query)
            current = retrieval_baseline(evaluation, REQUIRED_EVIDENCE[name])
            proof = proof_retrieval_baseline(
                self.context, query, REQUIRED_EVIDENCE[name]
            )
            if current.required:
                self.assertEqual(proof.recall, 1.0, name)
            else:
                self.assertIsNone(proof.recall, name)

    def test_proof_retrieval_reduces_candidate_waste_on_controlled_cases(self) -> None:
        for name, query in self.queries:
            _, _, evaluation = measure(name, self.context, self.answer_layer, query)
            current = retrieval_baseline(evaluation, REQUIRED_EVIDENCE[name])
            proof = proof_retrieval_baseline(
                self.context, query, REQUIRED_EVIDENCE[name]
            )
            self.assertLessEqual(len(proof.unnecessary),
                                 len(current.unnecessary), name)

    def test_proof_retrieval_does_not_mutate_context(self) -> None:
        before = list(self.context.facts)
        for name, query in self.queries:
            proof_retrieval_baseline(
                self.context, query, REQUIRED_EVIDENCE[name]
            )

        self.assertEqual(self.context.facts, before)

    def test_answering_multiple_queries_does_not_mutate_context(self) -> None:
        before = list(self.context.facts)
        for _, query in self.queries:
            self.answer_layer.evaluate(self.context, query)

        self.assertEqual(self.context.facts, before)


def print_report() -> None:
    context = WorkingContext()
    meanings = context.process(PASSAGE)
    answer_layer = AnswerLayer()
    print("END-TO-END INFORMATION FUNNEL REPORT")
    print(f"Passage facts retained: {len(context.facts)}")
    for name, query in QUERY_CASES:
        measurement, answer, evaluation = measure(
            name, context, answer_layer, query
        )
        print(measurement.report())
        print(f"  candidate explanations: {len(evaluation.satisfaction.candidates)}")
        classifications = classify_candidates(context, evaluation, meanings)
        role_counts = Counter(item.role for item in classifications)
        print("  candidate roles: " + ", ".join(
            f"{role}={role_counts.get(role, 0)}"
            for role in (
                DIRECT_SUPPORT,
                INFERENCE_PREMISE,
                CONTEXT_SUPPORT,
                REFERENCE_SUPPORT,
                IRRELEVANT,
            )
        ))
        baseline = retrieval_baseline(evaluation, REQUIRED_EVIDENCE[name])
        print(baseline.report())
        proof_baseline = proof_retrieval_baseline(
            context, query, REQUIRED_EVIDENCE[name]
        )
        proof_recall = (
            "N/A"
            if proof_baseline.recall is None
            else f"{proof_baseline.recall:.0%}"
        )
        print(
            "  proof-oriented: "
            f"retrieved={len(proof_baseline.retrieved)} "
            f"required_retrieved={len(proof_baseline.required_retrieved)} "
            f"missing={len(proof_baseline.missing)} "
            f"recall={proof_recall} "
            f"unnecessary={len(proof_baseline.unnecessary)}"
        )
        if baseline.required:
            print(f"  required facts: {sorted(baseline.required)}")
        if baseline.missing:
            print(f"  missing required facts: {sorted(baseline.missing)}")
        print(f"  final evidence paths: {len(answer.evidence)}")
    print("Observations:")
    print("  - Contextual reference resolution promoted IT -> DOG before retrieval.")
    print("  - Retrieval generated candidates beyond the final satisfying set.")
    print("  - Two-premise inheritance narrowed to two explicit premises.")
    print("  - Unknown queries remained UNKNOWN, never FALSE.")


if __name__ == "__main__":
    print_report()
