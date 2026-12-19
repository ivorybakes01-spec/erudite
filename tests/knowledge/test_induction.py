from __future__ import annotations

import unittest

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    PropositionAssessment,
    Quantification,
    Scope,
)
from eru.runtime.cbit_conversation import parse_cbit_tuple


class InductionTests(unittest.TestCase):
    def test_repeated_supported_instances_create_unasserted_pattern_hypothesis(self) -> None:
        interface = DeveloperInterface()
        first, _ = interface.assert_cbit(
            parse_cbit_tuple("context=colony-1 (MIRA HAS_PROPERTY BRIGHT)"),
            source="observer:1",
        )
        second, _ = interface.assert_cbit(
            parse_cbit_tuple("context=colony-1 (NOOR HAS_PROPERTY BRIGHT)"),
            source="observer:2",
        )
        before = len(interface.workspace.reasoner.core.propositions())

        candidates = interface.induce_patterns(predicate="HAS_PROPERTY")

        self.assertEqual(len(candidates), 1)
        candidate = candidates[0]
        self.assertEqual(candidate.pattern, "(?SUBJECT HAS_PROPERTY BRIGHT)")
        self.assertEqual(candidate.varying_role, "SUBJECT")
        self.assertEqual(set(candidate.example_ids), {str(first.id), str(second.id)})
        self.assertEqual(candidate.example_count, 2)
        self.assertIs(candidate.hypothesis.status, HypothesisStatus.CANDIDATE)
        self.assertEqual(candidate.hypothesis.context, "colony-1")
        self.assertEqual(len(interface.workspace.reasoner.core.propositions()), before)

    def test_induction_requires_at_least_two_distinct_supported_examples(self) -> None:
        interface = DeveloperInterface()
        observed = interface.observe(
            parse_cbit_tuple("(MIRA HAS_PROPERTY BRIGHT)")
        ).cbit

        self.assertEqual(interface.induce_patterns(), ())
        self.assertIs(
            interface.inspect(observed.id).assessment,
            PropositionAssessment.UNKNOWN,
        )

    def test_induction_does_not_mix_contexts_predicates_or_quantified_claims(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("context=one (MIRA HAS_PROPERTY BRIGHT)"),
            source="one",
        )
        interface.assert_cbit(
            parse_cbit_tuple("context=two (NOOR HAS_PROPERTY BRIGHT)"),
            source="two",
        )
        interface.assert_cbit(
            parse_cbit_tuple("context=one (KAI HAS_PROPERTY LOUD)"),
            source="three",
        )
        quantified = interface.workspace.reasoner.core.create_proposition(
            "HAS_PROPERTY",
            (
                Argument("SUBJECT", interface.workspace.reasoner.entity("THE_GROUP").id),
                Argument("OBJECT", interface.workspace.reasoner.entity("BRIGHT").id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.EVERY,
        )
        interface.workspace.reasoner.add_evidence(
            quantified.id,
            EvidenceStance.SUPPORTS,
            "test",
            1.0,
        )

        candidates = interface.induce_patterns(predicate="HAS_PROPERTY")

        self.assertEqual(candidates, ())

    def test_induced_hypotheses_are_deduplicated_and_persisted(self) -> None:
        interface = DeveloperInterface()
        for subject in ("MIRA", "NOOR"):
            interface.assert_cbit(
                parse_cbit_tuple(f"({subject} HAS_PROPERTY BRIGHT)"),
                source="test",
            )

        first = interface.induce_patterns()
        second = interface.induce_patterns()
        restored = DeveloperInterface.restore(interface.snapshot())

        self.assertEqual(first, second)
        self.assertEqual(len(restored.workspace.hypotheses.all()), 1)
        self.assertIs(
            restored.workspace.hypotheses.all()[0].status,
            HypothesisStatus.CANDIDATE,
        )


if __name__ == "__main__":
    unittest.main()
