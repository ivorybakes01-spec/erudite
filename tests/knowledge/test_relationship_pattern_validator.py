from __future__ import annotations

import unittest

from eru.knowledge.core.hypotheses import HypothesisRegistry, HypothesisStatus
from eru.knowledge.core.relationship_pattern_discoverer import RelationshipPatternDiscoverer
from eru.knowledge.core.relationship_pattern_validator import (
    RelationshipPatternValidator,
    RelationshipValidationStatus,
)
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
    SemanticCore,
)


class RelationshipPatternValidatorTests(unittest.TestCase):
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
    ):
        proposition = self.core.create_proposition(
            predicate,
            (Argument("SUBJECT", subject.id),),
            polarity=polarity,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
            context=context,
        )
        evidence = self.core.create_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            source or f"{subject.id}-{predicate}-{polarity.value}",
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
            source=f"{label}-conductive",
            context=context,
        )
        return subject

    def _discovered_pattern(self):
        self._sample("discovery-a")
        self._sample("discovery-b")
        result = RelationshipPatternDiscoverer(
            self.core, self.hypotheses
        ).discover()
        return next(
            item for item in result.patterns
            if item.antecedent.predicate == "metallic"
            and item.consequent.predicate == "conductive"
            and item.expected_polarity is Polarity.POSITIVE
        )

    def _validation_subject(self, label, *, consequent=Polarity.POSITIVE, context=None):
        return self._sample(label, consequent=consequent, context=context)

    def test_held_out_positive_example_matches(self):
        pattern = self._discovered_pattern()
        held_out = self._validation_subject("held-out")
        before = self.hypotheses.get(pattern.hypotheses[0].id)

        result = RelationshipPatternValidator(
            self.core, self.hypotheses
        ).validate(pattern, [held_out.id])

        self.assertEqual(result.independent_validation_count, 1)
        self.assertEqual(result.match_count, 1)
        self.assertEqual(result.mismatch_count, 0)
        self.assertEqual(result.cases[0].status, RelationshipValidationStatus.MATCH)
        self.assertEqual(self.hypotheses.get(before.id), before)

    def test_explicit_negative_outcome_is_a_mismatch(self):
        pattern = self._discovered_pattern()
        held_out = self._validation_subject(
            "counterexample", consequent=Polarity.NEGATIVE
        )

        result = RelationshipPatternValidator(
            self.core, self.hypotheses
        ).validate(pattern, [held_out.id])

        self.assertEqual(result.mismatch_count, 1)
        self.assertEqual(
            result.cases[0].status, RelationshipValidationStatus.MISMATCH
        )
        self.assertEqual(result.cases[0].observed_polarity, Polarity.NEGATIVE)

    def test_discovery_subject_cannot_be_reused_for_validation(self):
        pattern = self._discovered_pattern()
        discovery_subject = pattern.discovery_subject_ids[0]

        result = RelationshipPatternValidator(
            self.core, self.hypotheses
        ).validate(pattern, [discovery_subject])

        self.assertEqual(result.cases, ())
        self.assertEqual(len(result.excluded_subjects), 1)
        self.assertIn("discovery population", result.excluded_subjects[0].reason)

    def test_missing_consequent_is_excluded_not_counted_as_negative(self):
        pattern = self._discovered_pattern()
        subject = self.core.create_concept(label="incomplete")
        self._property(subject, "METALLIC", source="incomplete-metal")

        result = RelationshipPatternValidator(
            self.core, self.hypotheses
        ).validate(pattern, [subject.id])

        self.assertEqual(result.cases, ())
        self.assertIn("no explicitly supported consequent", result.excluded_subjects[0].reason)

    def test_conflicting_consequent_is_ambiguous_and_excluded(self):
        pattern = self._discovered_pattern()
        subject = self.core.create_concept(label="ambiguous")
        self._property(subject, "METALLIC", source="ambiguous-metal")
        self._property(subject, "CONDUCTIVE", source="conductive-positive")
        self._property(
            subject, "CONDUCTIVE",
            polarity=Polarity.NEGATIVE, source="conductive-negative"
        )

        result = RelationshipPatternValidator(
            self.core, self.hypotheses
        ).validate(pattern, [subject.id])

        self.assertEqual(result.cases, ())
        self.assertIn("conflicting supported polarities", result.excluded_subjects[0].reason)

    def test_context_mismatch_is_excluded(self):
        pattern = self._discovered_pattern()
        subject = self._validation_subject("different-context", context="outdoors")

        result = RelationshipPatternValidator(
            self.core, self.hypotheses
        ).validate(pattern, [subject.id])

        self.assertEqual(result.cases, ())
        self.assertTrue(result.excluded_subjects)

    def test_validation_evidence_cannot_overlap_frozen_discovery_evidence(self):
        pattern = self._discovered_pattern()
        subject = self._validation_subject("held-out")
        evidence_ids = tuple(
            str(item.id)
            for proposition in self.core.propositions()
            if proposition.subject == subject.id
            for item in self.core.evidence_for(proposition.id)
        )

        result = RelationshipPatternValidator(
            self.core, self.hypotheses
        ).validate(
            pattern,
            [subject.id],
            discovery_evidence_ids=(
                *pattern.discovery_evidence_ids,
                *evidence_ids,
            ),
        )

        self.assertEqual(result.cases, ())
        self.assertIn("overlaps", result.excluded_subjects[0].reason)

    def test_duplicate_validation_subject_ids_are_rejected(self):
        pattern = self._discovered_pattern()
        subject = self._validation_subject("held-out")

        with self.assertRaisesRegex(ValueError, "must be unique"):
            RelationshipPatternValidator(
                self.core, self.hypotheses
            ).validate(pattern, [subject.id, subject.id])

    def test_later_discovery_does_not_expand_frozen_boundary(self):
        pattern = self._discovered_pattern()
        later_sample = self._validation_subject("later-discovery")
        RelationshipPatternDiscoverer(
            self.core, self.hypotheses
        ).discover()

        result = RelationshipPatternValidator(
            self.core, self.hypotheses
        ).validate(pattern, [later_sample.id])

        self.assertEqual(result.match_count, 1)
        self.assertEqual(
            result.discovery_subject_ids, pattern.discovery_subject_ids
        )

    def test_rejected_hypothesis_cannot_be_validated(self):
        pattern = self._discovered_pattern()
        hypothesis_id = pattern.hypotheses[0].id
        self.hypotheses.adjudicate(
            hypothesis_id, HypothesisStatus.REJECTED, reason="test rejection"
        )
        subject = self._validation_subject("held-out")

        with self.assertRaisesRegex(ValueError, "cannot be validated"):
            RelationshipPatternValidator(
                self.core, self.hypotheses
            ).validate(pattern, [subject.id])


    def test_discovery_boundary_overrides_cannot_remove_frozen_members(self):
        pattern = self._discovered_pattern()
        subject = pattern.discovery_subject_ids[0]
        validator = RelationshipPatternValidator(self.core, self.hypotheses)

        with self.assertRaisesRegex(ValueError, "cannot remove frozen discovery subjects"):
            validator.validate(
                pattern,
                [subject],
                discovery_subject_ids=(),
            )

        with self.assertRaisesRegex(ValueError, "cannot remove frozen discovery evidence"):
            validator.validate(
                pattern,
                [subject],
                discovery_evidence_ids=(),
            )


if __name__ == "__main__":
    unittest.main()
