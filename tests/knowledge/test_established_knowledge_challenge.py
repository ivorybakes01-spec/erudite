"""Adversarial tests for established knowledge under accumulating contradiction."""

from __future__ import annotations

import unittest

from eru.knowledge.core.hypotheses import HypothesisRegistry, HypothesisStatus
from eru.knowledge.core.semantic_core import (
    ApprovalAuthority,
    Argument,
    EvidenceStance,
    KnowledgeStatus,
    Polarity,
    PropositionAssessment,
    Quantification,
    Scope,
    SemanticCore,
)


class EstablishedKnowledgeChallengeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.core = SemanticCore()

    def _established_claim(self, subject_label: str, predicate: str, object_label: str):
        subject = self.core.create_concept(label=subject_label)
        object_ = self.core.create_concept(label=object_label)
        proposition = self.core.create_proposition(
            predicate,
            (
                Argument("SUBJECT", subject.id),
                Argument("OBJECT", object_.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.EVERY,
        )
        support = self.core.create_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            "initial-confirming-source",
            1.0,
            content=f"Initial support for {subject_label} {predicate} {object_label}.",
        )
        approval = self.core.promote(
            proposition.id,
            actor=ApprovalAuthority.USER,
            reason="Explicit initial user confirmation.",
            evidence_count=1,
            confidence=1.0,
        )
        return proposition, support, approval

    def _add_challenges(self, proposition_id, count: int, prefix: str) -> None:
        for index in range(count):
            self.core.create_evidence(
                proposition_id,
                EvidenceStance.CHALLENGES,
                f"{prefix}-source-{index:03d}",
                1.0,
                content=f"Contradictory observation {index + 1}.",
            )

    def test_one_hundred_challenges_do_not_revoke_two_established_claims(self) -> None:
        daxes_have_wings, _, _ = self._established_claim(
            "DAX", "HAS_PROPERTY", "WINGS"
        )
        zorbs_are_blue, _, _ = self._established_claim(
            "ZORB", "HAS_PROPERTY", "BLUE"
        )

        self._add_challenges(daxes_have_wings.id, 100, "dax")
        self._add_challenges(zorbs_are_blue.id, 100, "zorb")

        for proposition in (daxes_have_wings, zorbs_are_blue):
            with self.subTest(claim=proposition.predicate, proposition=proposition.id):
                self.assertEqual(
                    self.core.status_for(proposition.id),
                    KnowledgeStatus.ESTABLISHED,
                )
                self.assertEqual(
                    self.core.assessment_for(proposition.id),
                    PropositionAssessment.CHALLENGED,
                )
                self.assertEqual(len(self.core.approvals_for(proposition.id)), 1)

    def test_challenge_volume_changes_assessment_not_established_status(self) -> None:
        proposition, _, _ = self._established_claim("DAX", "HAS_PROPERTY", "WINGS")

        self.assertEqual(
            self.core.assessment_for(proposition.id),
            PropositionAssessment.SUPPORTED,
        )
        for count in (1, 9, 10, 50, 100):
            with self.subTest(challenge_count=count):
                current = len(self.core.evidence_for(proposition.id)) - 1
                self._add_challenges(proposition.id, count - current, "volume")
                self.assertEqual(
                    self.core.status_for(proposition.id),
                    KnowledgeStatus.ESTABLISHED,
                )
                expected_assessment = (
                    PropositionAssessment.CONFLICTING
                    if count == 1
                    else PropositionAssessment.CHALLENGED
                )
                self.assertEqual(
                    self.core.assessment_for(proposition.id),
                    expected_assessment,
                )

    def test_evidence_order_does_not_change_final_status_or_assessment(self) -> None:
        first, _, _ = self._established_claim("DAX", "HAS_PROPERTY", "WINGS")
        second, _, _ = self._established_claim("ZORB", "HAS_PROPERTY", "BLUE")

        # First claim: a large block of challenges, then additional support.
        self._add_challenges(first.id, 25, "first-challenge")
        for index in range(5):
            self.core.create_evidence(
                first.id, EvidenceStance.SUPPORTS, f"first-support-{index}",
                1.0, content="Additional supporting observation.",
            )

        # Second claim: support first, then the same amount of challenge evidence.
        for index in range(5):
            self.core.create_evidence(
                second.id, EvidenceStance.SUPPORTS, f"second-support-{index}",
                1.0, content="Additional supporting observation.",
            )
        self._add_challenges(second.id, 25, "second-challenge")

        for proposition in (first, second):
            with self.subTest(proposition=proposition.id):
                self.assertEqual(
                    self.core.status_for(proposition.id),
                    KnowledgeStatus.ESTABLISHED,
                )
                self.assertEqual(
                    self.core.assessment_for(proposition.id),
                    PropositionAssessment.CHALLENGED,
                )

    def test_only_explicit_adjudication_changes_established_status(self) -> None:
        proposition, _, _ = self._established_claim("DAX", "HAS_PROPERTY", "WINGS")
        self._add_challenges(proposition.id, 100, "review")

        self.assertEqual(
            self.core.status_for(proposition.id),
            KnowledgeStatus.ESTABLISHED,
        )
        self.assertEqual(len(self.core.revisions_for(proposition.id)), 1)

        self.core.set_status(
            proposition.id,
            KnowledgeStatus.CONTRADICTED,
            actor=ApprovalAuthority.USER,
            reason="User reviewed the contradictory evidence and adjudicated the claim.",
        )

        self.assertEqual(
            self.core.status_for(proposition.id),
            KnowledgeStatus.CONTRADICTED,
        )
        revisions = self.core.revisions_for(proposition.id)
        self.assertEqual(len(revisions), 2)
        self.assertEqual(revisions[-1].previous_status, KnowledgeStatus.ESTABLISHED)
        self.assertEqual(revisions[-1].new_status, KnowledgeStatus.CONTRADICTED)
        self.assertEqual(revisions[-1].actor, ApprovalAuthority.USER.value)

    def test_snapshot_preserves_established_status_and_accumulated_challenges(self) -> None:
        proposition, _, _ = self._established_claim("DAX", "HAS_PROPERTY", "WINGS")
        self._add_challenges(proposition.id, 100, "snapshot")

        restored = SemanticCore.from_dict(self.core.to_dict())

        self.assertEqual(
            restored.status_for(proposition.id),
            KnowledgeStatus.ESTABLISHED,
        )
        self.assertEqual(
            restored.assessment_for(proposition.id),
            PropositionAssessment.CHALLENGED,
        )
        self.assertEqual(len(restored.evidence_for(proposition.id)), 101)
        self.assertEqual(len(restored.approvals_for(proposition.id)), 1)

    def test_many_challenges_do_not_automatically_reject_a_hypothesis(self) -> None:
        registry = HypothesisRegistry()
        hypothesis = registry.propose(
            "PROPERTY_ASSOCIATION",
            "dax-has-wings",
            "Daxes have wings.",
        )
        registry.attach_evidence(hypothesis.id, "initial-support", supports=True)
        for index in range(100):
            registry.attach_evidence(
                hypothesis.id, f"challenge-{index:03d}", supports=False
            )

        current = registry.get(hypothesis.id)
        self.assertEqual(current.status, HypothesisStatus.CHALLENGED)
        self.assertEqual(len(current.evidence), 101)
        self.assertFalse(
            any(revision.current is HypothesisStatus.REJECTED for revision in current.history)
        )


if __name__ == "__main__":
    unittest.main()
