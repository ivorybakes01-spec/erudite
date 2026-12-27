from __future__ import annotations

import unittest

from eru.dev import DeveloperInterface
from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.relationship_pattern_validator import (
    RelationshipValidationStatus,
)
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
)


class RelationshipLearningPipelineTests(unittest.TestCase):
    def setUp(self):
        self.interface = DeveloperInterface()
        self.core = self.interface.workspace.reasoner.core

    def _property(self, subject, predicate, *, polarity=Polarity.POSITIVE):
        proposition = self.core.create_proposition(
            predicate,
            (Argument("SUBJECT", subject.id),),
            polarity=polarity,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
            context="materials-lab",
        )
        evidence = self.core.create_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            f"{subject.label}:{predicate}:{polarity.value}",
            1.0,
        )
        return proposition, evidence

    def _sample(self, label, *, conductive=Polarity.POSITIVE, include_conductivity=True):
        subject = self.core.create_concept(label=label)
        self._property(subject, "METALLIC")
        if include_conductivity:
            self._property(subject, "CONDUCTIVE", polarity=conductive)
        return subject

    def test_discovery_and_population_counterexample_search_stay_provisional(self):
        self._sample("discovery-a")
        self._sample("discovery-b")
        discovery = self.interface.discover_relationship_patterns(
            minimum_examples=2
        )
        pattern = next(
            item for item in discovery.patterns
            if item.antecedent.predicate == "metallic"
            and item.consequent.predicate == "conductive"
            and item.expected_polarity is Polarity.POSITIVE
        )
        hypothesis_id = pattern.hypotheses[0].id
        self.assertEqual(
            self.interface.workspace.hypotheses.get(hypothesis_id).status,
            HypothesisStatus.SUPPORTED,
        )
        self.assertEqual(self.interface.rules(), ())

        counterexample = self._sample(
            "held-out-counterexample", conductive=Polarity.NEGATIVE
        )
        unknown = self._sample(
            "held-out-unknown", include_conductivity=False
        )
        report = self.interface.search_relationship_counterexamples(pattern)

        self.assertEqual(report.independent_validation_count, 1)
        self.assertEqual(report.match_count, 0)
        self.assertEqual(report.mismatch_count, 1)
        self.assertEqual(
            report.cases[0].status,
            RelationshipValidationStatus.MISMATCH,
        )
        self.assertEqual(report.cases[0].subject_id, counterexample.id)
        self.assertEqual(len(report.excluded_subjects), 1)
        self.assertEqual(report.excluded_subjects[0].subject_id, unknown.id)
        self.assertIn("no explicitly supported consequent", report.excluded_subjects[0].reason)

        # Validation is an inspectable report, not automatic adjudication,
        # evidence attachment, rule construction, or activation.
        self.assertEqual(
            self.interface.workspace.hypotheses.get(hypothesis_id).status,
            HypothesisStatus.SUPPORTED,
        )
        self.assertEqual(self.interface.rules(), ())

    def test_explicit_validation_uses_only_requested_held_out_subjects(self):
        self._sample("discovery-a")
        self._sample("discovery-b")
        discovery = self.interface.discover_relationship_patterns()
        pattern = next(
            item for item in discovery.patterns
            if item.antecedent.predicate == "metallic"
            and item.consequent.predicate == "conductive"
            and item.expected_polarity is Polarity.POSITIVE
        )
        held_out = self._sample("held-out-match")
        unrequested = self._sample(
            "unrequested-counterexample", conductive=Polarity.NEGATIVE
        )

        report = self.interface.validate_relationship_pattern(
            pattern, [held_out.id]
        )

        self.assertEqual(report.independent_validation_count, 1)
        self.assertEqual(report.match_count, 1)
        self.assertEqual(report.mismatch_count, 0)
        self.assertEqual(report.cases[0].subject_id, held_out.id)
        self.assertNotIn(
            unrequested.id, [case.subject_id for case in report.cases]
        )


if __name__ == "__main__":
    unittest.main()
