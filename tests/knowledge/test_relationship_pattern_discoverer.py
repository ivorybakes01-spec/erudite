from __future__ import annotations

import unittest

from eru.knowledge.core.hypotheses import HypothesisRegistry, HypothesisStatus
from eru.knowledge.core.relationship_pattern_discoverer import RelationshipPatternDiscoverer
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
    SemanticCore,
)


class RelationshipPatternDiscovererTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.hypotheses = HypothesisRegistry()

    def _property(
        self,
        subject,
        predicate,
        *,
        polarity=Polarity.POSITIVE,
        source=None,
        context=None,
        scope=Scope.KIND,
    ):
        proposition = self.core.create_proposition(
            predicate,
            (Argument("SUBJECT", subject.id),),
            polarity=polarity,
            scope=scope,
            quantification=Quantification.GENERIC,
            context=context,
        )
        evidence = self.core.create_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            source or f"source-{len(self.core.propositions())}-{polarity.value}",
            1.0,
        )
        return proposition, evidence

    def _sample(self, label, *, consequent=Polarity.POSITIVE, context=None):
        subject = self.core.create_concept(label=label)
        self._property(subject, "METALLIC", source=f"{label}-metal", context=context)
        self._property(
            subject,
            "CONDUCTIVE",
            polarity=consequent,
            source=f"{label}-conductivity",
            context=context,
        )
        return subject

    def test_repeated_property_association_creates_hypothesis(self):
        self._sample("sample-a")
        self._sample("sample-b")

        result = RelationshipPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()

        pattern = next(
            item for item in result.patterns
            if item.antecedent.predicate == "metallic"
            and item.consequent.predicate == "conductive"
            and item.expected_polarity is Polarity.POSITIVE
        )
        self.assertEqual(pattern.independent_support_count, 2)
        self.assertEqual(pattern.independent_challenge_count, 0)
        self.assertEqual(len(pattern.hypotheses), 1)
        self.assertEqual(pattern.hypotheses[0].status, HypothesisStatus.SUPPORTED)
        self.assertIn("observed", pattern.hypotheses[0].interpretation.lower())
        self.assertNotIn("caused", pattern.hypotheses[0].interpretation.lower())

    def test_one_example_never_creates_hypothesis(self):
        self._sample("sample-a")
        result = RelationshipPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()
        self.assertEqual(result.patterns, ())
        self.assertEqual(self.hypotheses.all(), ())

    def test_explicit_negative_outcome_challenges_positive_pattern(self):
        self._sample("sample-a")
        self._sample("sample-b")
        self._sample("sample-c", consequent=Polarity.NEGATIVE)

        result = RelationshipPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()
        pattern = next(
            item for item in result.patterns
            if item.antecedent.predicate == "metallic"
            and item.consequent.predicate == "conductive"
            and item.expected_polarity is Polarity.POSITIVE
        )
        self.assertEqual(pattern.independent_support_count, 2)
        self.assertEqual(pattern.independent_challenge_count, 1)
        self.assertEqual(pattern.hypotheses[0].status, HypothesisStatus.CHALLENGED)

    def test_missing_outcome_is_unknown_not_negative(self):
        self._sample("sample-a")
        self._sample("sample-b")
        missing = self.core.create_concept(label="sample-c")
        self._property(missing, "METALLIC", source="sample-c-metal")

        result = RelationshipPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()
        pattern = next(
            item for item in result.patterns
            if item.antecedent.predicate == "metallic"
            and item.consequent.predicate == "conductive"
            and item.expected_polarity is Polarity.POSITIVE
        )
        self.assertEqual(pattern.independent_support_count, 2)
        self.assertEqual(pattern.independent_challenge_count, 0)

    def test_multiple_evidence_records_for_one_subject_count_once(self):
        subject = self._sample("sample-a")
        proposition = next(
            item for item in self.core.propositions()
            if item.subject == subject.id and item.predicate == "METALLIC"
        )
        self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, "second source", 1.0
        )
        self._sample("sample-b")

        result = RelationshipPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()
        pattern = next(
            item for item in result.patterns
            if item.antecedent.predicate == "metallic"
            and item.consequent.predicate == "conductive"
            and item.expected_polarity is Polarity.POSITIVE
        )
        self.assertEqual(pattern.independent_support_count, 2)

    def test_opposing_supported_polarities_are_excluded(self):
        subject = self.core.create_concept(label="ambiguous")
        self._property(subject, "METALLIC", source="metal-positive")
        self._property(
            subject, "METALLIC", polarity=Polarity.NEGATIVE, source="metal-negative"
        )
        self._property(subject, "CONDUCTIVE", source="conductive")
        self._sample("sample-b")
        self._sample("sample-c")

        result = RelationshipPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()
        pattern = next(
            item for item in result.patterns
            if item.antecedent.predicate == "metallic"
            and item.consequent.predicate == "conductive"
            and item.expected_polarity is Polarity.POSITIVE
        )
        self.assertNotIn(subject.id, pattern.supporting_subject_ids)
        self.assertTrue(any(
            "opposing supported polarities" in item.reason
            for item in result.excluded_propositions
        ))

    def test_different_contexts_are_not_combined(self):
        self._sample("sample-a", context="laboratory")
        self._sample("sample-b", context="outdoors")

        result = RelationshipPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()
        self.assertFalse(any(
            item.antecedent.predicate == "metallic"
            and item.consequent.predicate == "conductive"
            for item in result.patterns
        ))

    def test_non_unary_propositions_are_not_misread_as_properties(self):
        subject = self.core.create_concept(label="sample")
        other = self.core.create_concept(label="material")
        proposition = self.core.create_proposition(
            "MADE_OF",
            (Argument("SUBJECT", subject.id), Argument("OBJECT", other.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
        )
        self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, "material evidence", 1.0
        )

        result = RelationshipPatternDiscoverer(
            self.core, self.hypotheses
        ).discover()
        self.assertEqual(result.observations, ())


if __name__ == "__main__":
    unittest.main()
