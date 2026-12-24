"""Adversarial tests for user-only established-knowledge authorization."""

from __future__ import annotations

import unittest

from eru.knowledge.core.semantic_core import (
    ApprovalAuthority,
    Argument,
    EvidenceStance,
    KnowledgeStatus,
    Polarity,
    PromotionPolicy,
    Quantification,
    Scope,
    SemanticCore,
)


class KnowledgeAuthorizationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.core = SemanticCore()
        subject = self.core.create_concept(label="DAX")
        object_ = self.core.create_concept(label="WINGS")
        self.proposition = self.core.create_proposition(
            "HAS_PROPERTY",
            (
                Argument("SUBJECT", subject.id),
                Argument("OBJECT", object_.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.EVERY,
        )

    def _establish(self) -> None:
        self.core.create_evidence(
            self.proposition.id,
            EvidenceStance.SUPPORTS,
            "initial-source",
            1.0,
            content="Initial support for the proposition.",
        )
        self.core.promote(
            self.proposition.id,
            actor=ApprovalAuthority.USER,
            reason="Explicit user confirmation.",
            evidence_count=1,
            confidence=1.0,
        )

    def test_non_user_actors_cannot_establish_via_set_status(self) -> None:
        for actor in ("system", "automated", "external", "background_worker"):
            with self.subTest(actor=actor):
                with self.assertRaisesRegex(ValueError, "only the user"):
                    self.core.set_status(
                        self.proposition.id,
                        KnowledgeStatus.ESTABLISHED,
                        actor=actor,
                        reason="Attempted automatic establishment.",
                    )
                self.assertEqual(
                    self.core.status_for(self.proposition.id),
                    KnowledgeStatus.UNKNOWN,
                )
                self.assertEqual(self.core.revisions_for(self.proposition.id), ())

    def test_non_user_cannot_establish_through_approve_or_promote(self) -> None:
        with self.assertRaisesRegex(ValueError, "only the user"):
            self.core.approve(
                self.proposition.id,
                actor=ApprovalAuthority.SYSTEM,
                approved=True,
            )
        self.assertEqual(self.core.approvals_for(self.proposition.id), ())
        self.assertEqual(self.core.revisions_for(self.proposition.id), ())

        with self.assertRaisesRegex(ValueError, "only the user"):
            self.core.promote(
                self.proposition.id,
                actor=ApprovalAuthority.SYSTEM,
                reason="Automated approval attempt.",
                evidence_count=1,
                confidence=1.0,
            )
        self.assertEqual(self.core.status_for(self.proposition.id), KnowledgeStatus.UNKNOWN)

    def test_user_actor_cannot_delegate_established_truth_to_non_user_authority(self) -> None:
        with self.assertRaisesRegex(ValueError, "only the user"):
            self.core.set_status(
                self.proposition.id,
                KnowledgeStatus.ESTABLISHED,
                actor=ApprovalAuthority.USER,
                authority=ApprovalAuthority.SYSTEM,
                reason="User actor label paired with system authority.",
            )

        eligible, detail = self.core.can_promote(
            self.proposition.id,
            actor=ApprovalAuthority.USER,
            authority=ApprovalAuthority.AUTOMATED,
            reason="User actor label paired with automated authority.",
            evidence_count=1,
            confidence=1.0,
        )
        self.assertFalse(eligible)
        self.assertIn("only user authority", detail)

        with self.assertRaisesRegex(ValueError, "only user authority"):
            self.core.approve(
                self.proposition.id,
                actor=ApprovalAuthority.USER,
                authority=ApprovalAuthority.EXTERNAL,
                approved=True,
                reason="Non-user authority cannot establish truth.",
            )

        self.assertEqual(self.core.status_for(self.proposition.id), KnowledgeStatus.UNKNOWN)
        self.assertEqual(self.core.approvals_for(self.proposition.id), ())
        self.assertEqual(self.core.revisions_for(self.proposition.id), ())

    def test_custom_promotion_policy_cannot_override_user_only_boundary(self) -> None:
        self.core.set_promotion_policy(
            PromotionPolicy(
                allowed_actors=("system",),
                require_reason=True,
                require_evidence=True,
                minimum_supporting_evidence=1,
                minimum_confidence=0.5,
            )
        )
        self.core.create_evidence(
            self.proposition.id,
            EvidenceStance.SUPPORTS,
            "system-validated-source",
            1.0,
        )

        eligible, detail = self.core.can_promote(
            self.proposition.id,
            actor="system",
            reason="Custom policy permits system, but established truth is user-controlled.",
            evidence_count=1,
            confidence=1.0,
        )
        self.assertFalse(eligible)
        self.assertIn("only the user", detail)

        with self.assertRaisesRegex(ValueError, "only the user"):
            self.core.promote(
                self.proposition.id,
                actor="system",
                reason="Custom policy permits system, but established truth is user-controlled.",
                evidence_count=1,
                confidence=1.0,
            )
        self.assertEqual(self.core.status_for(self.proposition.id), KnowledgeStatus.UNKNOWN)
        self.assertEqual(self.core.approvals_for(self.proposition.id), ())

    def test_non_user_cannot_change_an_established_proposition(self) -> None:
        self._establish()
        before_revisions = self.core.revisions_for(self.proposition.id)
        before_approvals = self.core.approvals_for(self.proposition.id)

        for target in (
            KnowledgeStatus.CONTRADICTED,
            KnowledgeStatus.PROVISIONAL,
            KnowledgeStatus.UNKNOWN,
            KnowledgeStatus.LEARNED,
        ):
            with self.subTest(target=target):
                with self.assertRaisesRegex(ValueError, "only the user"):
                    self.core.set_status(
                        self.proposition.id,
                        target,
                        actor=ApprovalAuthority.SYSTEM,
                        reason="Automated attempt to revise established knowledge.",
                    )
                self.assertEqual(
                    self.core.status_for(self.proposition.id),
                    KnowledgeStatus.ESTABLISHED,
                )
                self.assertEqual(
                    self.core.revisions_for(self.proposition.id),
                    before_revisions,
                )
                self.assertEqual(
                    self.core.approvals_for(self.proposition.id),
                    before_approvals,
                )

    def test_non_user_cannot_mark_a_provisional_claim_contradicted(self) -> None:
        self.core.set_status(
            self.proposition.id,
            KnowledgeStatus.PROVISIONAL,
            actor=ApprovalAuthority.SYSTEM,
            reason="System records an unconfirmed interpretation.",
        )
        before_revisions = self.core.revisions_for(self.proposition.id)

        with self.assertRaisesRegex(ValueError, "only the user"):
            self.core.mark_contradicted(
                self.proposition.id,
                actor=ApprovalAuthority.AUTOMATED,
                reason="Automated reviewer found contrary evidence.",
            )

        self.assertEqual(
            self.core.status_for(self.proposition.id),
            KnowledgeStatus.PROVISIONAL,
        )
        self.assertEqual(self.core.revisions_for(self.proposition.id), before_revisions)

    def test_non_user_approval_cannot_demote_established_claim_or_leave_partial_record(self) -> None:
        self._establish()
        before_revisions = self.core.revisions_for(self.proposition.id)
        before_approvals = self.core.approvals_for(self.proposition.id)

        with self.assertRaisesRegex(ValueError, "only the user"):
            self.core.approve(
                self.proposition.id,
                actor=ApprovalAuthority.SYSTEM,
                approved=True,
                status=KnowledgeStatus.PROVISIONAL,
                reason="Automated demotion attempt.",
            )

        self.assertEqual(
            self.core.status_for(self.proposition.id),
            KnowledgeStatus.ESTABLISHED,
        )
        self.assertEqual(self.core.revisions_for(self.proposition.id), before_revisions)
        self.assertEqual(self.core.approvals_for(self.proposition.id), before_approvals)

    def test_non_user_can_record_non_established_statuses(self) -> None:
        for status in (
            KnowledgeStatus.OBSERVED,
            KnowledgeStatus.LEARNED,
            KnowledgeStatus.INFERRED,
            KnowledgeStatus.PROVISIONAL,
        ):
            with self.subTest(status=status):
                core = SemanticCore()
                subject = core.create_concept(label="SUBJECT")
                object_ = core.create_concept(label="OBJECT")
                proposition = core.create_proposition(
                    "RELATES_TO",
                    (Argument("SUBJECT", subject.id), Argument("OBJECT", object_.id)),
                    polarity=Polarity.POSITIVE,
                    scope=Scope.INDIVIDUAL,
                    quantification=Quantification.NONE,
                )
                revision = core.set_status(
                    proposition.id,
                    status,
                    actor=ApprovalAuthority.SYSTEM,
                    reason="System records a non-established epistemic state.",
                )
                self.assertEqual(core.status_for(proposition.id), status)
                self.assertEqual(revision.actor, ApprovalAuthority.SYSTEM.value)

    def test_user_can_establish_and_explicitly_adjudicate_contradiction(self) -> None:
        self._establish()
        self.assertEqual(
            self.core.status_for(self.proposition.id),
            KnowledgeStatus.ESTABLISHED,
        )

        revision = self.core.mark_contradicted(
            self.proposition.id,
            actor=ApprovalAuthority.USER,
            reason="User reviewed the evidence and rejected the established claim.",
        )

        self.assertEqual(
            self.core.status_for(self.proposition.id),
            KnowledgeStatus.CONTRADICTED,
        )
        self.assertEqual(revision.previous_status, KnowledgeStatus.ESTABLISHED)
        self.assertEqual(revision.new_status, KnowledgeStatus.CONTRADICTED)
        self.assertEqual(revision.actor, ApprovalAuthority.USER.value)
        self.assertEqual(len(self.core.revisions_for(self.proposition.id)), 2)


if __name__ == "__main__":
    unittest.main()
