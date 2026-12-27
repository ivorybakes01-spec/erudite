from __future__ import annotations

import unittest
from dataclasses import replace

from eru.dev import DeveloperInterface
from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.relationship_pattern_validator import RelationshipValidationStatus
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    PropositionAssessment,
    Quantification,
    Scope,
)


class UnaryPropertyRuleLearningTests(unittest.TestCase):
    def setUp(self):
        self.interface = DeveloperInterface()
        self.core = self.interface.workspace.reasoner.core

    def _property(self, subject, predicate, *, polarity=Polarity.POSITIVE, context="materials-lab"):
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
            f"{subject.label}:{predicate}:{polarity.value}:{context}",
            1.0,
        )
        return proposition, evidence

    def _sample(self, label, *, conductivity=Polarity.POSITIVE, include_conductivity=True):
        subject = self.core.create_concept(label=label)
        self._property(subject, "METALLIC")
        if include_conductivity:
            self._property(subject, "CONDUCTIVE", polarity=conductivity)
        return subject

    def _discovered_pattern(self):
        self._sample("discovery-a")
        self._sample("discovery-b")
        result = self.interface.discover_relationship_patterns(minimum_examples=2)
        return next(
            item for item in result.patterns
            if item.antecedent.predicate == "metallic"
            and item.consequent.predicate == "conductive"
            and item.expected_polarity is Polarity.POSITIVE
        )

    def _validated_candidate(self):
        pattern = self._discovered_pattern()
        held_out_a = self._sample("validation-a")
        held_out_b = self._sample("validation-b")
        report = self.interface.validate_relationship_pattern(
            pattern, [held_out_a.id, held_out_b.id]
        )
        self.assertEqual(report.match_count, 2)
        self.assertEqual(report.mismatch_count, 0)
        hypothesis = self.interface.propose_unary_property_rule(pattern, report)
        return pattern, report, hypothesis

    def test_candidate_requires_independent_validation_and_explicit_approval(self):
        pattern = self._discovered_pattern()
        held_out = self._sample("validation-a")
        report = self.interface.validate_relationship_pattern(pattern, [held_out.id])
        with self.assertRaisesRegex(ValueError, "at least two"):
            self.interface.propose_unary_property_rule(pattern, report)

        held_out_b = self._sample("validation-b")
        counterexample = self._sample(
            "validation-counterexample", conductivity=Polarity.NEGATIVE
        )
        report = self.interface.validate_relationship_pattern(
            pattern, [held_out.id, held_out_b.id, counterexample.id]
        )
        self.assertEqual(report.mismatch_count, 1)
        with self.assertRaisesRegex(ValueError, "counterexamples"):
            self.interface.propose_unary_property_rule(pattern, report)

        # Once a known counterexample exists, a caller cannot omit it from
        # a smaller hand-picked validation set. Start a fresh population for
        # the clean approval path.
        self.setUp()
        _, _, hypothesis = self._validated_candidate()
        self.assertEqual(
            self.interface.workspace.hypotheses.get(hypothesis.id).status,
            HypothesisStatus.SUPPORTED,
        )
        self.assertEqual(self.interface.unary_property_rules(), ())
        self.assertEqual(self.interface.infer_unary_properties().inferences, ())

        self.interface.approve_unary_property_rule(hypothesis.id)
        self.assertEqual(
            self.interface.workspace.hypotheses.get(hypothesis.id).status,
            HypothesisStatus.CONFIRMED,
        )
        self.assertEqual(len(self.interface.unary_property_rules()), 1)

    def test_approved_rule_infers_unary_property_with_provenance(self):
        _, _, hypothesis = self._validated_candidate()
        self.interface.approve_unary_property_rule(hypothesis.id)
        target = self.core.create_concept(label="unseen-metal")
        premise, _ = self._property(target, "METALLIC")

        run = self.interface.infer_unary_properties()
        self.assertEqual(len(run.inferences), 1)
        inference = run.inferences[0]
        self.assertEqual(inference.subject_id, target.id)
        self.assertEqual(inference.premise_id, premise.id)
        self.assertEqual(inference.conclusion.predicate, "conductive")
        self.assertEqual(inference.conclusion.arguments[0].referent, target.id)
        self.assertEqual(inference.conclusion.context, "materials-lab")
        self.assertEqual(
            self.core.assessment_for(inference.conclusion.id),
            PropositionAssessment.INFERRED,
        )
        derivations = self.core.derivations_for(inference.conclusion.id)
        self.assertEqual(len(derivations), 1)
        self.assertEqual(derivations[0].rule, f"unary-property:{hypothesis.id}")
        self.assertEqual(derivations[0].premises, (premise.id,))
        self.assertEqual(self.core.evidence_for(inference.conclusion.id), ())

        repeated = self.interface.infer_unary_properties()
        self.assertEqual(len(repeated.inferences), 1)
        self.assertEqual(
            repeated.inferences[0].conclusion.id,
            inference.conclusion.id,
        )
        self.assertEqual(len(self.core.derivations_for(inference.conclusion.id)), 1)

    def test_explicit_counterexample_blocks_inference_for_that_subject(self):
        _, _, hypothesis = self._validated_candidate()
        self.interface.approve_unary_property_rule(hypothesis.id)
        target = self.core.create_concept(label="exception-metal")
        self._property(target, "METALLIC")
        self._property(target, "CONDUCTIVE", polarity=Polarity.NEGATIVE)

        run = self.interface.infer_unary_properties()
        self.assertEqual(run.inferences, ())
        self.assertEqual(run.skipped_counterexamples, (target.id,))
        self.assertFalse(any(
            item.arguments[0].referent == target.id
            and item.predicate == "conductive"
            and item.polarity is Polarity.POSITIVE
            and self.core.assessment_for(item.id) is PropositionAssessment.INFERRED
            for item in self.core.propositions()
        ))

    def test_new_counterexample_retracts_stale_unary_inference(self):
        _, _, hypothesis = self._validated_candidate()
        self.interface.approve_unary_property_rule(hypothesis.id)
        target = self.core.create_concept(label="later-exception")
        self._property(target, "METALLIC")
        first = self.interface.infer_unary_properties()
        self.assertEqual(len(first.inferences), 1)
        conclusion_id = first.inferences[0].conclusion.id
        self.assertEqual(
            self.core.assessment_for(conclusion_id),
            PropositionAssessment.INFERRED,
        )

        self._property(target, "CONDUCTIVE", polarity=Polarity.NEGATIVE)
        second = self.interface.infer_unary_properties()
        self.assertEqual(second.inferences, ())
        self.assertEqual(second.skipped_counterexamples, (target.id,))
        self.assertEqual(self.core.derivations_for(conclusion_id), ())
        self.assertEqual(
            self.core.assessment_for(conclusion_id),
            PropositionAssessment.UNKNOWN,
        )

    def test_new_counterexample_after_proposal_blocks_approval(self):
        _, _, hypothesis = self._validated_candidate()
        exception = self.core.create_concept(label="post-proposal-exception")
        self._property(exception, "METALLIC")
        self._property(exception, "CONDUCTIVE", polarity=Polarity.NEGATIVE)
        with self.assertRaisesRegex(ValueError, "new counterexamples"):
            self.interface.approve_unary_property_rule(hypothesis.id)
        self.assertEqual(self.interface.unary_property_rules(), ())
        self.assertNotEqual(
            self.interface.workspace.hypotheses.get(hypothesis.id).status,
            HypothesisStatus.CONFIRMED,
        )

    def test_candidate_snapshot_stays_inactive_until_restored_approval(self):
        _, _, hypothesis = self._validated_candidate()
        restored = DeveloperInterface.restore(self.interface.snapshot())
        self.assertEqual(restored.unary_property_rules(), ())
        self.assertEqual(
            restored.workspace.hypotheses.get(hypothesis.id).status,
            HypothesisStatus.SUPPORTED,
        )
        restored.unary_property_candidate(hypothesis.id)
        restored.approve_unary_property_rule(hypothesis.id)
        self.assertEqual(len(restored.unary_property_rules()), 1)
        self.assertEqual(
            restored.workspace.hypotheses.get(hypothesis.id).status,
            HypothesisStatus.CONFIRMED,
        )
        target = restored.workspace.reasoner.core.create_concept(label="restored-metal")
        premise = restored.workspace.reasoner.core.create_proposition(
            "METALLIC",
            (Argument("SUBJECT", target.id),),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
            context="materials-lab",
        )
        restored.workspace.reasoner.core.create_evidence(
            premise.id, EvidenceStance.SUPPORTS, "restored-metal-evidence", 1.0
        )
        run = restored.infer_unary_properties()
        self.assertEqual(len(run.inferences), 1)
        self.assertEqual(run.inferences[0].conclusion.predicate, "conductive")

    def test_discovery_counterexamples_and_forged_validation_are_rejected(self):
        self._sample("discovery-a")
        self._sample("discovery-b")
        self._sample("discovery-exception", conductivity=Polarity.NEGATIVE)
        discovery = self.interface.discover_relationship_patterns(minimum_examples=2)
        pattern = next(
            item for item in discovery.patterns
            if item.antecedent.predicate == "metallic"
            and item.consequent.predicate == "conductive"
            and item.expected_polarity is Polarity.POSITIVE
        )
        self.assertEqual(pattern.independent_challenge_count, 1)
        held_out_a = self._sample("validation-a")
        held_out_b = self._sample("validation-b")
        report = self.interface.validate_relationship_pattern(
            pattern, [held_out_a.id, held_out_b.id]
        )
        with self.assertRaisesRegex(ValueError, "discovery-set counterexamples"):
            self.interface.propose_unary_property_rule(pattern, report)

        # A caller cannot remove an observed mismatch by editing a report object.
        self.setUp()
        clean_pattern = self._discovered_pattern()
        valid_a = self._sample("forged-validation-a")
        valid_b = self._sample("forged-validation-b")
        valid_report = self.interface.validate_relationship_pattern(
            clean_pattern, [valid_a.id, valid_b.id]
        )
        forged = replace(valid_report, cases=())
        with self.assertRaisesRegex(ValueError, "cover every currently known"):
            self.interface.propose_unary_property_rule(clean_pattern, forged)

    def test_discovery_and_validation_must_be_same_context_and_pattern(self):
        pattern = self._discovered_pattern()
        wrong_context = self.core.create_concept(label="wrong-context")
        self._property(wrong_context, "METALLIC", context="outdoors")
        self._property(wrong_context, "CONDUCTIVE", context="outdoors")
        report = self.interface.validate_relationship_pattern(pattern, [wrong_context.id])
        self.assertEqual(report.independent_validation_count, 0)
        with self.assertRaisesRegex(ValueError, "independent held-out matches"):
            self.interface.propose_unary_property_rule(pattern, report)


if __name__ == "__main__":
    unittest.main()
