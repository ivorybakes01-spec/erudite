from __future__ import annotations

import unittest

from eru.dev import CBitInput, DeveloperInterface
from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.semantic_core import PropositionAssessment
from eru.knowledge.core.triple_rules import TriplePattern, TripleRule, Variable


class InductiveRuleLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.interface = DeveloperInterface()
        self.first, self.first_evidence = self.interface.assert_cbit(
            CBitInput("MIRA", "HAS_PROPERTY", "METALLIC"),
            source="observation:metallic",
        )
        self.second, self.second_evidence = self.interface.assert_cbit(
            CBitInput("MIRA", "HAS_PROPERTY", "CONDUCTIVE"),
            source="observation:conductive",
        )
        self.rule = self._rule()

    def _rule(self, name="observed-metal-property-rule", conclusion="METAL"):
        subject = Variable("sample")
        metallic = self.first.object
        conductive = self.second.object
        conclusion_referent = self.interface.workspace.reasoner.entity(conclusion).id
        return TripleRule(
            name,
            (
                TriplePattern(subject, "HAS_PROPERTY", metallic),
                TriplePattern(subject, "HAS_PROPERTY", conductive),
            ),
            TriplePattern(subject, "IS_A", conclusion_referent),
        )

    def _propose(self, **overrides):
        arguments = {
            "interpretation": (
                "Samples with both recorded properties may be classified as metal; "
                "this remains provisional pending review."
            ),
            "supporting_evidence_ids": (
                str(self.first_evidence.id),
                str(self.second_evidence.id),
            ),
        }
        arguments.update(overrides)
        return self.interface.propose_inductive_rule(self.rule, **arguments)

    def test_candidate_is_inactive_until_explicit_approval(self):
        hypothesis = self._propose()

        self.assertEqual(hypothesis.status, HypothesisStatus.SUPPORTED)
        self.assertEqual(self.interface.rules(), ())
        self.assertEqual(self.interface.candidate_rule(hypothesis.id), self.rule)
        self.assertEqual(self.interface.inspect(self.first.id).assessment,
                         PropositionAssessment.SUPPORTED)

        run = self.interface.infer()
        self.assertEqual(run.inferences, ())

        approved = self.interface.approve_candidate_rule(hypothesis.id)
        self.assertEqual(approved, self.rule)
        self.assertEqual(self.interface.rules(), (self.rule,))
        self.assertEqual(
            self.interface.workspace.hypotheses.get(hypothesis.id).status,
            HypothesisStatus.CONFIRMED,
        )

        inferred = self.interface.infer()
        self.assertTrue(inferred.converged)
        self.assertEqual(len(inferred.inferences), 1)
        conclusion = inferred.inferences[0].conclusion
        self.assertEqual(conclusion.predicate, "IS_A")
        conclusion_object = self.interface.workspace.reasoner.core.resolve_referent(
            conclusion.object
        )
        self.assertEqual(conclusion_object.label, "METAL")
        self.assertEqual(
            self.interface.workspace.reasoner.core.assessment_for(conclusion.id),
            PropositionAssessment.INFERRED,
        )
        explanation = self.interface.explain(conclusion.id)
        self.assertTrue(any(self.rule.name in step for step in explanation.steps))

    def test_candidate_definition_survives_snapshot_without_becoming_active(self):
        hypothesis = self._propose()
        restored = DeveloperInterface.restore(self.interface.snapshot())

        self.assertEqual(restored.rules(), ())
        self.assertEqual(restored.candidate_rule(hypothesis.id), self.rule)
        self.assertEqual(
            restored.workspace.hypotheses.get(hypothesis.id).status,
            HypothesisStatus.SUPPORTED,
        )

        restored.approve_candidate_rule(hypothesis.id)
        self.assertEqual(restored.rules(), (self.rule,))

    def test_unknown_evidence_is_rejected_before_candidate_creation(self):
        before = self.interface.workspace.hypotheses.all()

        with self.assertRaisesRegex(ValueError, "only stored semantic evidence"):
            self._propose(supporting_evidence_ids=("invented-evidence-id",))

        self.assertEqual(self.interface.workspace.hypotheses.all(), before)

    def test_same_evidence_cannot_support_and_challenge(self):
        evidence_id = str(self.first_evidence.id)

        with self.assertRaisesRegex(ValueError, "both support and challenge"):
            self._propose(
                supporting_evidence_ids=(evidence_id,),
                challenging_evidence_ids=(evidence_id,),
            )

        self.assertEqual(self.interface.workspace.hypotheses.all(), ())

    def test_duplicate_evidence_ids_are_rejected(self):
        evidence_id = str(self.first_evidence.id)

        with self.assertRaisesRegex(ValueError, "must be unique"):
            self._propose(supporting_evidence_ids=(evidence_id, evidence_id))

        self.assertEqual(self.interface.workspace.hypotheses.all(), ())

    def test_same_candidate_cannot_be_silently_redefined(self):
        self._propose()
        replacement = self._rule(conclusion="ALLOY")

        with self.assertRaisesRegex(ValueError, "definition is immutable"):
            self.interface.propose_inductive_rule(
                replacement,
                interpretation="A different proposed conclusion.",
                supporting_evidence_ids=(str(self.first_evidence.id),),
            )

        self.assertEqual(
            self.interface.candidate_rule(
                self.interface.workspace.hypotheses.all()[0].id
            ),
            self.rule,
        )

    def test_rejected_candidate_cannot_be_approved(self):
        hypothesis = self._propose()
        self.interface.workspace.hypotheses.adjudicate(
            hypothesis.id,
            HypothesisStatus.REJECTED,
            reason="The candidate failed independent review.",
        )

        with self.assertRaisesRegex(ValueError, "cannot be approved"):
            self.interface.approve_candidate_rule(hypothesis.id)

        self.assertEqual(self.interface.rules(), ())

    def test_candidate_with_challenging_evidence_remains_challenged_and_inactive(self):
        third, challenge = self.interface.assert_cbit(
            CBitInput("NOOR", "HAS_PROPERTY", "METALLIC"),
            source="counter-observation:metallic-only",
        )
        hypothesis = self.interface.propose_inductive_rule(
            self.rule,
            interpretation="A provisional association with a counter-observation.",
            supporting_evidence_ids=(str(self.first_evidence.id),),
            challenging_evidence_ids=(str(challenge.id),),
        )

        self.assertEqual(hypothesis.status, HypothesisStatus.CHALLENGED)
        self.assertEqual(self.interface.rules(), ())
        self.assertEqual(self.interface.infer().inferences, ())
        self.assertEqual(self.interface.inspect(third.id).assessment,
                         PropositionAssessment.SUPPORTED)


if __name__ == "__main__":
    unittest.main()
