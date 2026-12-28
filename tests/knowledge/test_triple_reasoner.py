from __future__ import annotations

import copy
import unittest

from eru.knowledge.core.semantic_core import (
    ApprovalAuthority,
    ApprovalScenario,
    Argument,
    AuthorityPolicy,
    Concept,
    ContradictionPolicy,
    ContradictionResolution,
    EvidenceStance,
    KnowledgeStatus,
    Polarity,
    PredicateApprovalScope,
    PromotionPolicy,
    PropositionAssessment,
    PropositionId,
    Quantification,
    Scope,
    SemanticCore,
)
from eru.knowledge.core.triple_reasoner import (
    ReasoningContext,
    TripleInspection,
    TripleReasoner,
)


class TripleReasonerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.reasoner = TripleReasoner()
        self.alice = self.reasoner.entity("Alice")
        self.bob = self.reasoner.entity("Bob")
        self.mars = self.reasoner.entity("Mars")
        self.life = self.reasoner.entity("Life")

    def test_triple_has_id_and_structured_subject_predicate_object(self) -> None:
        triple = self.reasoner.create_triple(self.mars, "HAS", self.life)

        self.assertTrue(str(triple.id))
        self.assertEqual(triple.id, PropositionId(str(triple.id)))
        self.assertEqual(triple.subject, self.mars.id)
        self.assertEqual(triple.predicate, "HAS")
        self.assertEqual(triple.object, self.life.id)
        self.assertIs(self.reasoner.get_triple(triple.id), triple)

    def test_nested_triple_preserves_exact_id_and_expands_for_inspection(self) -> None:
        fact = self.reasoner.create_triple(self.mars, "HAS", self.life)
        belief = self.reasoner.create_triple(self.alice, "BELIEVES", fact)

        self.assertEqual(belief.object, fact.id)
        inspected = self.reasoner.inspect(belief.id)
        self.assertIsInstance(inspected.object, TripleInspection)
        self.assertEqual(inspected.object.id, fact.id)
        self.assertEqual(inspected.object.subject, self.mars)
        self.assertEqual(inspected.object.predicate, "HAS")
        self.assertEqual(inspected.object.object, self.life)

    def test_arbitrary_nested_depth_is_inspectable(self) -> None:
        nested = self.reasoner.create_triple(self.mars, "HAS", self.life)
        for index in range(5):
            holder = self.alice if index % 2 == 0 else self.bob
            nested = self.reasoner.create_triple(
                holder,
                f"ATTITUDE_{index}",
                nested,
            )
        current = self.reasoner.inspect(nested.id)
        depth = 0
        while isinstance(current.object, TripleInspection):
            current = current.object
            depth += 1

        self.assertEqual(depth, 5)
        self.assertIsInstance(current.subject, Concept)
        self.assertEqual(current.subject.id, self.mars.id)
        self.assertEqual(current.predicate, "HAS")

    def test_different_holders_have_distinct_outer_triples(self) -> None:
        fact = self.reasoner.create_triple(self.mars, "HAS", self.life)
        alice_belief = self.reasoner.create_triple(self.alice, "BELIEVES", fact)
        bob_belief = self.reasoner.create_triple(self.bob, "BELIEVES", fact)

        self.assertNotEqual(alice_belief.id, bob_belief.id)
        self.assertEqual(alice_belief.object, bob_belief.object)

    def test_nested_triple_is_not_supported_or_returned_as_supported_fact(self) -> None:
        fact = self.reasoner.create_triple(self.mars, "HAS", self.life)
        belief = self.reasoner.create_triple(self.alice, "BELIEVES", fact)

        self.assertEqual(
            self.reasoner.core.assessment_for(fact.id),
            PropositionAssessment.UNKNOWN,
        )
        self.assertEqual(self.reasoner.query(predicate="HAS", supported_only=True), ())
        self.assertEqual(
            self.reasoner.query(predicate="HAS"),
            (fact,),
        )
        self.reasoner.add_evidence(
            belief.id,
            EvidenceStance.SUPPORTS,
            "example source",
            1.0,
        )
        self.assertEqual(
            self.reasoner.core.assessment_for(fact.id),
            PropositionAssessment.UNKNOWN,
        )
        self.assertEqual(
            self.reasoner.query(predicate="BELIEVES", supported_only=True),
            (belief,),
        )

    def test_evidence_supports_the_exact_nested_target(self) -> None:
        fact = self.reasoner.create_triple(self.mars, "HAS", self.life)
        support = self.reasoner.create_triple(
            self.reasoner.entity("Source A"),
            "SUPPORTS",
            fact,
        )

        self.assertEqual(support.object, fact.id)
        self.assertEqual(
            self.reasoner.core.assessment_for(fact.id),
            PropositionAssessment.UNKNOWN,
        )
        evidence = self.reasoner.add_evidence(
            fact.id,
            EvidenceStance.SUPPORTS,
            "Source A",
            0.9,
        )
        self.assertEqual(evidence.proposition_id, fact.id)
        self.assertEqual(
            self.reasoner.core.assessment_for(fact.id),
            PropositionAssessment.SUPPORTED,
        )

    def test_unknown_predicates_are_preserved(self) -> None:
        triple = self.reasoner.create_triple(
            self.mars,
            "UNREGISTERED_RELATION",
            self.life,
        )

        self.assertEqual(triple.predicate, "UNREGISTERED_RELATION")
        self.assertEqual(self.reasoner.inspect(triple.id).predicate, "UNREGISTERED_RELATION")

    def test_query_matches_exact_referent_ids(self) -> None:
        inner = self.reasoner.create_triple(self.mars, "HAS", self.life)
        belief = self.reasoner.create_triple(self.alice, "BELIEVES", inner)

        self.assertEqual(
            self.reasoner.query(subject=self.alice.id, predicate="BELIEVES", obj=inner.id),
            (belief,),
        )
        self.assertEqual(self.reasoner.query(obj=self.mars.id), ())

    def test_nested_ids_survive_core_serialization_round_trip(self) -> None:
        fact = self.reasoner.create_triple(self.mars, "HAS", self.life)
        claim = self.reasoner.create_triple(self.bob, "CLAIMS", fact)
        belief = self.reasoner.create_triple(self.alice, "BELIEVES", claim)
        restored = TripleReasoner(SemanticCore.from_dict(self.reasoner.core.to_dict()))

        inspected = restored.inspect(belief.id)
        self.assertEqual(inspected.id, belief.id)
        self.assertIsInstance(inspected.object, TripleInspection)
        self.assertEqual(inspected.object.id, claim.id)
        self.assertIsInstance(inspected.object.object, TripleInspection)
        self.assertEqual(inspected.object.object.id, fact.id)
        self.assertEqual(restored.core.to_dict(), self.reasoner.core.to_dict())

    def test_entity_labels_are_shared_case_insensitively(self) -> None:
        self.assertEqual(self.reasoner.entity("ALICE").id, self.alice.id)

    def test_approval_and_revision_track_status_transitions_without_claiming_truth(self) -> None:
        proposition = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        self.assertEqual(self.reasoner.core.status_for(proposition.id), KnowledgeStatus.UNKNOWN)

        initial = self.reasoner.core.set_status(
            proposition.id,
            KnowledgeStatus.PROVISIONAL,
            actor="system",
            reason="candidate record",
        )
        self.assertEqual(initial.new_status, KnowledgeStatus.PROVISIONAL)
        self.assertEqual(self.reasoner.core.status_for(proposition.id), KnowledgeStatus.PROVISIONAL)

        approval = self.reasoner.core.approve(
            proposition.id,
            actor="user",
            approved=True,
            status=KnowledgeStatus.ESTABLISHED,
            reason="manual approval",
        )
        self.assertTrue(approval.approved)
        self.assertEqual(self.reasoner.core.status_for(proposition.id), KnowledgeStatus.ESTABLISHED)
        self.assertEqual(self.reasoner.core.revisions_for(proposition.id)[-1].new_status, KnowledgeStatus.ESTABLISHED)
        self.assertEqual(self.reasoner.core.approvals_for(proposition.id)[0].status, KnowledgeStatus.ESTABLISHED)

        snapshot = self.reasoner.core.to_dict()
        restored = SemanticCore.from_dict(snapshot)
        self.assertEqual(restored.status_for(proposition.id), KnowledgeStatus.ESTABLISHED)
        self.assertEqual(restored.approvals_for(proposition.id)[0].status, KnowledgeStatus.ESTABLISHED)
        self.assertEqual(restored.approvals_for(proposition.id)[0].authority, "user")

    def test_contextual_revision_metadata_is_preserved_in_history_and_snapshots(self) -> None:
        proposition = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        revision = self.reasoner.core.set_status(
            proposition.id,
            KnowledgeStatus.PROVISIONAL,
            actor="user",
            reason="seasonal assessment",
            context="winter",
            valid_from="2025-12-01T00:00:00Z",
            valid_until="2026-03-01T00:00:00Z",
        )

        self.assertEqual(revision.context, "winter")
        self.assertEqual(revision.valid_from, "2025-12-01T00:00:00Z")
        self.assertEqual(revision.valid_until, "2026-03-01T00:00:00Z")

        restored_revision = SemanticCore.from_dict(self.reasoner.core.to_dict()).revisions_for(proposition.id)[-1]
        self.assertEqual(restored_revision.context, "winter")
        self.assertEqual(restored_revision.valid_from, "2025-12-01T00:00:00Z")
        self.assertEqual(restored_revision.valid_until, "2026-03-01T00:00:00Z")

    def test_promotion_policy_accepts_authority_enums_and_records_authority_metadata(self) -> None:
        proposition = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        policy = PromotionPolicy(
            allowed_actors=(ApprovalAuthority.USER, ApprovalAuthority.SYSTEM),
            require_reason=True,
            require_evidence=True,
            minimum_supporting_evidence=1,
            minimum_confidence=0.7,
        )
        self.reasoner.set_promotion_policy(policy)
        self.reasoner.core.create_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            "manual review",
            0.9,
            content="confirmed source",
        )

        allowed, message = self.reasoner.can_promote(
            proposition.id,
            actor=ApprovalAuthority.USER,
            reason="approved by human reviewer",
            evidence_count=1,
            confidence=0.9,
        )
        self.assertTrue(allowed)
        self.assertIsNone(message)

        with self.assertRaisesRegex(ValueError, "only the user"):
            self.reasoner.promote(
                proposition.id,
                actor=ApprovalAuthority.SYSTEM,
                reason="system escalation",
                evidence_count=1,
                confidence=0.8,
            )
        self.assertEqual(self.reasoner.core.status_for(proposition.id), KnowledgeStatus.UNKNOWN)
        self.assertEqual(self.reasoner.core.approvals_for(proposition.id), ())

        approval = self.reasoner.promote(
            proposition.id,
            actor=ApprovalAuthority.USER,
            reason="approved by human reviewer",
            evidence_count=1,
            confidence=0.9,
            authority=ApprovalAuthority.USER,
        )
        self.assertEqual(approval.authority, "user")
        self.assertEqual(self.reasoner.core.revisions_for(proposition.id)[-1].authority, "user")

        restored = SemanticCore.from_dict(self.reasoner.core.to_dict())
        self.assertEqual(restored.revisions_for(proposition.id)[-1].new_status, KnowledgeStatus.ESTABLISHED)
        self.assertEqual(restored.approvals_for(proposition.id)[-1].authority, "user")

    def test_approval_and_revision_support_explicit_authority_metadata(self) -> None:
        proposition = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        self.reasoner.set_promotion_policy(
            PromotionPolicy(
                allowed_actors=("user",),
                minimum_supporting_evidence=1,
                minimum_confidence=0.75,
            )
        )
        self.reasoner.add_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            "source A",
            0.9,
        )

        with self.assertRaisesRegex(ValueError, "only user authority"):
            self.reasoner.promote(
                proposition.id,
                actor="user",
                reason="manual approval",
                evidence_count=1,
                confidence=0.9,
                authority=ApprovalAuthority.SYSTEM,
            )
        self.assertEqual(self.reasoner.core.status_for(proposition.id), KnowledgeStatus.UNKNOWN)
        self.assertEqual(self.reasoner.core.approvals_for(proposition.id), ())

        approval = self.reasoner.promote(
            proposition.id,
            actor="user",
            reason="manual approval",
            evidence_count=1,
            confidence=0.9,
            authority=ApprovalAuthority.USER,
        )
        self.assertEqual(approval.authority, "user")
        self.assertEqual(self.reasoner.core.status_for(proposition.id), KnowledgeStatus.ESTABLISHED)
        self.assertEqual(self.reasoner.core.revisions_for(proposition.id)[-1].authority, "user")

    def test_compare_separates_identity_structure_and_epistemic_status(self) -> None:
        owns = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        same = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        same_claim_different_evidence_state = self.reasoner.create_triple(
            self.alice,
            "OWNS",
            self.mars,
        )
        not_owns = self.reasoner.create_triple(
            self.alice,
            "DOES_NOT_OWN",
            self.mars,
        )
        self.reasoner.add_evidence(
            same_claim_different_evidence_state.id,
            EvidenceStance.SUPPORTS,
            "source",
            1.0,
        )

        same_result = self.reasoner.compare(owns.id, same.id)
        evidence_result = self.reasoner.compare(
            owns.id,
            same_claim_different_evidence_state.id,
        )
        different_result = self.reasoner.compare(owns.id, not_owns.id)

        self.assertTrue(same_result.same_identity)
        self.assertTrue(same_result.same_structure)
        self.assertTrue(evidence_result.same_identity)
        self.assertTrue(evidence_result.same_structure)
        self.assertFalse(different_result.same_identity)
        self.assertFalse(different_result.same_structure)
        self.assertEqual(
            tuple(difference.path for difference in different_result.differences),
            ("predicate",),
        )

    def test_compare_recurses_into_nested_proposition_content(self) -> None:
        inner_a = self.reasoner.create_triple(self.mars, "HAS", self.life)
        inner_b = self.reasoner.create_triple(self.mars, "HAS", self.bob)
        outer_a = self.reasoner.create_triple(self.alice, "BELIEVES", inner_a)
        outer_b = self.reasoner.create_triple(self.alice, "BELIEVES", inner_b)

        result = self.reasoner.compare(outer_a.id, outer_b.id)

        self.assertFalse(result.same_identity)
        self.assertFalse(result.same_structure)
        self.assertEqual(
            tuple(difference.path for difference in result.differences),
            ("arguments.OBJECT[0].arguments.OBJECT[0]",),
        )
        self.assertEqual(
            result.differences[0].first_value,
            self.life.id,
        )
        self.assertEqual(
            result.differences[0].second_value,
            self.bob.id,
        )

    def test_compare_preserves_direction_and_referent_identity(self) -> None:
        alice_likes_bob = self.reasoner.create_triple(self.alice, "LIKES", self.bob)
        bob_likes_alice = self.reasoner.create_triple(self.bob, "LIKES", self.alice)

        forward = self.reasoner.compare(alice_likes_bob.id, bob_likes_alice.id)
        reverse = self.reasoner.compare(bob_likes_alice.id, alice_likes_bob.id)

        self.assertFalse(forward.same_structure)
        self.assertEqual(
            tuple(difference.path for difference in forward.differences),
            ("arguments.OBJECT[0]", "arguments.SUBJECT[0]"),
        )
        self.assertEqual(
            forward.differences[0].first_value,
            reverse.differences[0].second_value,
        )
        self.assertEqual(
            forward.differences[0].second_value,
            reverse.differences[0].first_value,
        )

    def test_beta_api_is_exported_from_knowledge_package(self) -> None:
        from eru.knowledge import (
            PromotionPolicy,
            TraversalVisit,
            ReasoningTrace,
            TripleReasoner as ExportedTripleReasoner,
            TripleRuleEngine,
            PropositionComparison,
        )

        self.assertIs(ExportedTripleReasoner, TripleReasoner)
        self.assertIsNotNone(PromotionPolicy)
        self.assertIsNotNone(ReasoningTrace)
        self.assertIsNotNone(TraversalVisit)
        self.assertIsNotNone(TripleRuleEngine)
        self.assertIsNotNone(PropositionComparison)

    def test_predicate_definition_scope_remains_explicit_and_conservative(self) -> None:
        definition = self.reasoner.register_predicate_definition(
            "OWNS",
            description="ownership relation",
            confidence=0.9,
            approval_scope=PredicateApprovalScope.DEFINITION_ONLY,
        )

        self.assertEqual(definition.approval_scope, PredicateApprovalScope.DEFINITION_ONLY)
        self.assertIn("does not automatically establish", self.reasoner.describe_predicate_approval_policy("OWNS"))

        override = self.reasoner.register_predicate_definition(
            "BELIEVES",
            description="belief relation",
            confidence=0.8,
            approval_scope=PredicateApprovalScope.DEPENDENT_PROPOSITIONS,
        )
        self.assertEqual(override.approval_scope, PredicateApprovalScope.DEPENDENT_PROPOSITIONS)
        self.assertIn("dependent-proposition", self.reasoner.describe_predicate_approval_policy("BELIEVES"))

    def test_promotion_policy_exposes_authority_taxonomy_and_policy_summary(self) -> None:
        policy = PromotionPolicy(
            allowed_actors=(ApprovalAuthority.USER, ApprovalAuthority.SYSTEM),
            allowed_authorities=(ApprovalAuthority.USER, ApprovalAuthority.SYSTEM),
            minimum_supporting_evidence=2,
            minimum_confidence=0.8,
        )

        self.assertEqual(policy.authority_taxonomy, ("user", "system"))
        self.assertIs(AuthorityPolicy, PromotionPolicy)
        self.assertIn("actor", policy.describe())
        self.assertIn("authority", policy.describe())
        self.assertIn("0.80", policy.describe())
        self.assertEqual(len(policy.scenarios()), 3)
        self.assertIsInstance(policy.scenarios()[0], ApprovalScenario)
        self.assertEqual(policy.policy_summary()["authority_taxonomy"], ["user", "system"])
        self.assertEqual(policy.policy_summary()["scenario_count"], 3)
        self.assertEqual(policy.scenarios()[0].to_dict()["actor"], "user")

        self.assertEqual(
            self.reasoner.core.describe_promotion_policy(),
            self.reasoner.core.promotion_policy.describe(),
        )

    def test_contradiction_policy_preserves_history_and_requires_adjudication(self) -> None:
        proposition = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        policy = ContradictionPolicy(
            resolution=ContradictionResolution.REQUIRE_ADJUDICATION,
            preserve_history=True,
            require_reason=True,
            require_authority=True,
        )
        self.reasoner.set_contradiction_policy(policy)

        with self.assertRaisesRegex(ValueError, "authority"):
            self.reasoner.mark_contradicted(
                proposition.id,
                actor="user",
                reason="historical and current records disagree",
            )

        revision = self.reasoner.mark_contradicted(
            proposition.id,
            actor="user",
            reason="historical and current records disagree",
            authority=ApprovalAuthority.USER,
        )
        self.assertEqual(revision.new_status, KnowledgeStatus.CONTRADICTED)
        restored = TripleReasoner(SemanticCore.from_dict(self.reasoner.core.to_dict()))
        self.assertEqual(
            restored.contradiction_policy_summary(),
            self.reasoner.contradiction_policy_summary(),
        )
        self.assertEqual(
            restored.core.status_for(proposition.id),
            KnowledgeStatus.CONTRADICTED,
        )

    def test_predicate_policy_summary_keeps_definition_scope_reviewable_and_conservative(self) -> None:
        definition = self.reasoner.register_predicate_definition(
            "OWNS",
            description="ownership relation",
            confidence=0.9,
            approval_scope=PredicateApprovalScope.DEFINITION_ONLY,
        )
        summary = self.reasoner.predicate_policy_summary("OWNS")

        self.assertEqual(summary["predicate"], "OWNS")
        self.assertTrue(summary["known"])
        self.assertEqual(summary["scope"], PredicateApprovalScope.DEFINITION_ONLY.value)
        self.assertFalse(summary["definition_approval_affects_propositions"])
        self.assertTrue(summary["requires_explicit_proposition_approval"])
        self.assertIn("does not automatically", summary["summary"])
        self.assertEqual(summary["description"], definition.description)

        unknown = self.reasoner.predicate_policy_summary("UNKNOWN_RELATION")
        self.assertFalse(unknown["known"])
        self.assertIsNone(unknown["scope"])
        self.assertTrue(unknown["requires_explicit_proposition_review"])

    def test_promotion_policy_restricts_establishment_to_authorized_actor(self) -> None:
        proposition = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        self.reasoner.add_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            "source A",
            0.9,
        )
        policy = PromotionPolicy(
            allowed_actors=("user",),
            minimum_supporting_evidence=1,
            minimum_confidence=0.75,
        )
        self.reasoner.set_promotion_policy(policy)

        allowed, reason = self.reasoner.can_promote(
            proposition.id,
            actor="user",
            reason="manual approval",
            evidence_count=1,
            confidence=0.9,
        )
        self.assertTrue(allowed)
        self.assertIsNone(reason)

        rejected, message = self.reasoner.can_promote(
            proposition.id,
            actor="system",
            reason="auto approval",
            evidence_count=1,
            confidence=0.9,
        )
        self.assertFalse(rejected)
        self.assertIn("only the user", message)

        record = self.reasoner.promote(
            proposition.id,
            actor="user",
            reason="manual approval",
            evidence_count=1,
            confidence=0.9,
        )
        self.assertTrue(record.approved)
        self.assertEqual(self.reasoner.core.status_for(proposition.id), KnowledgeStatus.ESTABLISHED)

    def test_promotion_policy_can_separately_gate_authority_metadata(self) -> None:
        proposition = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        self.reasoner.add_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            "source A",
            0.9,
        )
        policy = PromotionPolicy(
            allowed_actors=("user",),
            allowed_authorities=(ApprovalAuthority.USER,),
            minimum_supporting_evidence=1,
            minimum_confidence=0.75,
        )
        self.reasoner.set_promotion_policy(policy)

        allowed_without_auth, _ = self.reasoner.can_promote(
            proposition.id,
            actor="user",
            reason="manual approval",
            evidence_count=1,
            confidence=0.9,
        )
        self.assertTrue(allowed_without_auth)

        rejected, message = self.reasoner.can_promote(
            proposition.id,
            actor="user",
            reason="manual approval",
            evidence_count=1,
            confidence=0.9,
            authority=ApprovalAuthority.SYSTEM,
        )
        self.assertFalse(rejected)
        self.assertIn("authority", message)

        record = self.reasoner.promote(
            proposition.id,
            actor="user",
            reason="manual approval",
            evidence_count=1,
            confidence=0.9,
            authority=ApprovalAuthority.USER,
        )
        self.assertEqual(record.authority, "user")
        self.assertEqual(self.reasoner.core.status_for(proposition.id), KnowledgeStatus.ESTABLISHED)

        with self.assertRaisesRegex(ValueError, "only the user"):
            self.reasoner.mark_contradicted(
                proposition.id,
                actor="user",
                reason="conflicting evidence",
                authority=ApprovalAuthority.SYSTEM,
            )
        self.assertEqual(self.reasoner.core.status_for(proposition.id), KnowledgeStatus.ESTABLISHED)

        mark = self.reasoner.mark_contradicted(
            proposition.id,
            actor="user",
            reason="conflicting evidence",
            authority=ApprovalAuthority.USER,
        )
        self.assertEqual(mark.new_status, KnowledgeStatus.CONTRADICTED)
        self.assertEqual(self.reasoner.core.status_for(proposition.id), KnowledgeStatus.CONTRADICTED)

        restored = SemanticCore.from_dict(self.reasoner.core.to_dict())
        self.assertEqual(restored.promotion_policy.allowed_authorities, ("user",))

    def test_connections_and_walk_trace_shared_concept_paths(self) -> None:
        cat = self.reasoner.entity("Cat")
        animal = self.reasoner.entity("Animal")
        breathe = self.reasoner.entity("Breathe")
        cat_is_animal = self.reasoner.create_triple(
            cat,
            "IS_A",
            animal,
        )
        animal_breathes = self.reasoner.create_triple(
            animal,
            "CAN",
            breathe,
        )
        self.reasoner.add_evidence(
            cat_is_animal.id,
            EvidenceStance.SUPPORTS,
            "source A",
            0.9,
        )
        self.reasoner.add_evidence(
            animal_breathes.id,
            EvidenceStance.SUPPORTS,
            "source B",
            0.9,
        )

        connections = self.reasoner.connections(animal.id)
        visits = self.reasoner.walk(
            cat.id,
            max_depth=2,
            supported_only=True,
        )

        self.assertEqual(
            {connection.triple_id for connection in connections},
            {cat_is_animal.id, animal_breathes.id},
        )
        self.assertEqual(
            tuple(visit.referent_id for visit in visits),
            (
                cat.id,
                animal.id,
                breathe.id,
            ),
        )
        self.assertEqual(
            tuple(step.triple_id for step in visits[-1].path),
            (cat_is_animal.id, animal_breathes.id),
        )
        self.assertEqual(
            tuple(step.predicate for step in visits[-1].path),
            ("IS_A", "CAN"),
        )
        self.assertTrue(
            all(
                step.assessment is PropositionAssessment.SUPPORTED
                for step in visits[-1].path
            )
        )

    def test_cbyte_and_cbranch_project_canonical_traversals(self) -> None:
        shared = self.reasoner.entity("Shared")
        endpoint = self.reasoner.entity("Endpoint")
        first = self.reasoner.create_triple(self.alice, "USES", shared)
        second = self.reasoner.create_triple(shared, "CONNECTS_TO", endpoint)

        byte = self.reasoner.cbyte(self.alice.id, endpoint.id, max_depth=2)
        branch = self.reasoner.cbranch(self.alice.id, max_depth=2)

        self.assertEqual(byte.start, self.alice.id)
        self.assertEqual(byte.end, endpoint.id)
        self.assertEqual(byte.depth, 2)
        self.assertEqual(tuple(step.triple_id for step in byte.steps), (first.id, second.id))
        self.assertEqual(branch.root, self.alice.id)
        self.assertEqual(branch.depth, 2)
        self.assertIn(endpoint.id, {visit.referent_id for visit in branch.visits})

    def test_walk_keeps_unasserted_nested_statement_as_id_endpoint(self) -> None:
        fact = self.reasoner.create_triple(self.mars, "HAS", self.life)
        belief = self.reasoner.create_triple(self.alice, "BELIEVES", fact)
        self.reasoner.add_evidence(
            belief.id,
            EvidenceStance.SUPPORTS,
            "Alice's report",
            0.9,
        )

        all_visits = self.reasoner.walk(self.alice.id, max_depth=2)
        supported_visits = self.reasoner.walk(
            self.alice.id,
            max_depth=2,
            supported_only=True,
        )

        self.assertEqual(all_visits[1].referent_id, fact.id)
        self.assertEqual(all_visits[1].path[0].triple_id, belief.id)
        self.assertEqual(supported_visits[1].referent_id, fact.id)
        self.assertEqual(len(supported_visits), 2)
        self.assertEqual(
            self.reasoner.core.assessment_for(fact.id),
            PropositionAssessment.UNKNOWN,
        )

    def test_relevant_returns_connected_triples_by_predicate_and_depth(self) -> None:
        cat = self.reasoner.entity("Cat")
        animal = self.reasoner.entity("Animal")
        breathe = self.reasoner.entity("Breathe")
        cat_is_animal = self.reasoner.create_triple(cat, "IS_A", animal)
        animal_breathes = self.reasoner.create_triple(animal, "CAN", breathe)
        self.reasoner.add_evidence(
            cat_is_animal.id,
            EvidenceStance.SUPPORTS,
            "source A",
            1.0,
        )
        self.reasoner.add_evidence(
            animal_breathes.id,
            EvidenceStance.SUPPORTS,
            "source B",
            1.0,
        )

        relevant = self.reasoner.relevant(cat.id, max_depth=2)
        self.assertEqual(
            {triple.id for triple in relevant},
            {cat_is_animal.id, animal_breathes.id},
        )
        self.assertEqual(
            self.reasoner.relevant(cat.id, predicate="IS_A"),
            (cat_is_animal,),
        )
        self.assertEqual(
            self.reasoner.related(cat.id, max_depth=1),
            (cat_is_animal,),
        )
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            self.reasoner.relevant(cat.id, predicate=" ")
        with self.assertRaisesRegex(TypeError, "must be an integer"):
            self.reasoner.relevant(cat.id, max_depth=1.5)

    def test_record_hypothesis_keeps_learning_separate_from_fact_status(self) -> None:
        record = self.reasoner.record_hypothesis(
            self.alice,
            "BELIEVES",
            self.bob,
            source="example source",
            confidence=0.6,
            notes="possible relationship under review",
        )

        self.assertEqual(record.status, "PROVISIONAL")
        self.assertEqual(record.notes, "possible relationship under review")
        self.assertEqual(len(self.reasoner.learning_records()), 1)
        self.assertEqual(
            self.reasoner.core.assessment_for(record.proposition_id),
            PropositionAssessment.UNKNOWN,
        )
        self.assertEqual(
            self.reasoner.get_triple(record.proposition_id).predicate,
            "BELIEVES",
        )
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            self.reasoner.record_hypothesis(
                self.alice,
                " ",
                self.bob,
                source="example source",
                confidence=0.7,
            )

    def test_self_evaluation_distinguishes_supported_and_unsupported_conclusions(self) -> None:
        unsupported = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        unsupported_audit = self.reasoner.self_evaluate(unsupported.id)
        self.assertFalse(unsupported_audit.follows)
        self.assertTrue(any("UNKNOWN" in item or "no evidence" in item for item in unsupported_audit.uncertainty))

        supported = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        self.reasoner.add_evidence(supported.id, EvidenceStance.SUPPORTS, "source A", 0.9)
        supported_audit = self.reasoner.self_evaluate(supported.id)
        self.assertTrue(supported_audit.follows)
        self.assertEqual(supported_audit.uncertainty, ())

        hypothesis = self.reasoner.record_hypothesis(
            self.alice,
            "MAY_OWN",
            self.mars,
            source="pattern",
            confidence=0.6,
        )
        self.reasoner.add_evidence(hypothesis.proposition_id, EvidenceStance.SUPPORTS, "source B", 0.9)
        hypothesis_audit = self.reasoner.self_evaluate(hypothesis.proposition_id)
        self.assertFalse(hypothesis_audit.follows)
        self.assertTrue(hypothesis_audit.assumptions)

    def test_self_evaluate_accepts_one_complete_proof_among_invalid_alternatives(self) -> None:
        valid_premise = self.reasoner.create_triple(self.alice, "OBSERVED", self.bob)
        invalid_premise = self.reasoner.create_triple(self.alice, "GUESSED", self.bob)
        conclusion = self.reasoner.create_triple(self.alice, "CONCLUSION", self.bob)
        self.reasoner.add_evidence(
            valid_premise.id,
            EvidenceStance.SUPPORTS,
            "direct observation",
            1.0,
        )
        self.reasoner.core.create_derivation(
            conclusion.id,
            "complete deductive path",
            (valid_premise.id,),
            confidence=1.0,
        )
        self.reasoner.core.create_derivation(
            conclusion.id,
            "unsupported alternative path",
            (invalid_premise.id,),
            confidence=1.0,
        )

        evaluation = self.reasoner.self_evaluate(conclusion.id)

        self.assertIs(evaluation.assessment, PropositionAssessment.INFERRED)
        self.assertTrue(evaluation.follows)
        self.assertEqual(evaluation.uncertainty, ())
        self.assertEqual(evaluation.assumptions, ())

    def test_self_evaluate_rejects_empty_premise_derivation(self) -> None:
        conclusion = self.reasoner.create_triple(self.alice, "CONCLUSION", self.bob)
        self.reasoner.core.create_derivation(
            conclusion.id,
            "unsupported axiom",
            (),
            confidence=1.0,
        )

        evaluation = self.reasoner.self_evaluate(conclusion.id)

        self.assertFalse(evaluation.follows)
        self.assertTrue(any("has no premises" in item for item in evaluation.uncertainty))

    def test_explainability_reports_assessment_evidence_and_provisional_assumption(self) -> None:
        unsupported = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        report = self.reasoner.explainability(unsupported.id)
        self.assertFalse(report.follows)
        self.assertTrue(report.steps)
        self.assertTrue(any("assessment=UNKNOWN" in step for step in report.steps))
        self.assertTrue(report.uncertainty)

        hypothesis = self.reasoner.record_hypothesis(
            self.alice,
            "MAY_OWN",
            self.mars,
            source="pattern",
            confidence=0.6,
        )
        hypothesis_report = self.reasoner.explainability(hypothesis.proposition_id)
        self.assertFalse(hypothesis_report.follows)
        self.assertTrue(hypothesis_report.assumptions)

    def test_explanation_traces_evidence_and_challenged_premise_blocks_following(self) -> None:
        premise = self.reasoner.create_triple(self.alice, "OBSERVED", self.bob)
        self.reasoner.add_evidence(
            premise.id, EvidenceStance.CHALLENGES, "counter-observation", 0.9,
            content="The witness reports the opposite.",
        )
        conclusion = self.reasoner.create_triple(self.alice, "LIKELY", self.bob)
        self.reasoner.core.create_derivation(
            conclusion.id, "test defeasible inference", (premise.id,), confidence=1.0
        )

        report = self.reasoner.explainability(conclusion.id)

        self.assertFalse(report.follows)
        self.assertTrue(any("premise assessment is CHALLENGED" in item for item in report.uncertainty))
        self.assertTrue(any("counter-observation" in item for item in report.steps))
        self.assertTrue(any("The witness reports the opposite." in item for item in report.steps))

    def test_polarity_conflicts_require_same_frame_scope_and_context(self) -> None:
        positive = self.reasoner.create_triple(
            self.alice, "OWNS", self.mars, context="survey-A"
        )
        negative = self.reasoner.core.create_proposition(
            "OWNS", positive.arguments, polarity=Polarity.NEGATIVE,
            scope=positive.scope, quantification=positive.quantification,
            context="survey-A",
        )
        other_context = self.reasoner.core.create_proposition(
            "OWNS", positive.arguments, polarity=Polarity.NEGATIVE,
            scope=positive.scope, quantification=positive.quantification,
            context="survey-B",
        )
        self.reasoner.add_evidence(positive.id, EvidenceStance.SUPPORTS, "source-positive", 0.8)
        self.reasoner.add_evidence(negative.id, EvidenceStance.SUPPORTS, "source-negative", 0.7)

        conflicts = self.reasoner.polarity_conflicts()

        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0].positive_id, positive.id)
        self.assertEqual(conflicts[0].negative_id, negative.id)
        self.assertEqual(conflicts[0].positive_assessment, PropositionAssessment.SUPPORTED)
        self.assertEqual(conflicts[0].negative_assessment, PropositionAssessment.SUPPORTED)
        self.assertNotEqual(conflicts[0].negative_id, other_context.id)

    def test_learning_records_preserve_revision_history_without_changing_truth(self) -> None:
        record = self.reasoner.record_hypothesis(
            self.alice,
            "MAY_OWN",
            self.mars,
            source="initial pattern",
            confidence=0.4,
            notes="candidate",
        )

        revision = self.reasoner.revise_learning_record(
            record.proposition_id,
            source="reviewed pattern",
            confidence=0.8,
            status="REVIEWED",
            notes="stronger but still provisional",
            reason="new supporting observations",
        )

        self.assertEqual(revision.previous.confidence, 0.4)
        self.assertEqual(revision.current.confidence, 0.8)
        current = self.reasoner.learning_records()[0]
        self.assertEqual(current.status, "REVIEWED")
        self.assertEqual(current.source, "reviewed pattern")
        self.reasoner.revise_learning_record(
            record.proposition_id,
            confidence=0.9,
            reason="confidence recalibration",
        )
        current = self.reasoner.learning_records()[0]
        self.assertEqual(current.status, "REVIEWED")
        self.assertEqual(current.confidence, 0.9)
        self.assertEqual(len(self.reasoner.learning_revisions(record.proposition_id)), 2)
        self.assertEqual(
            self.reasoner.core.assessment_for(record.proposition_id),
            PropositionAssessment.UNKNOWN,
        )

    def test_reasoner_snapshot_preserves_learning_records_revisions_and_definitions(self) -> None:
        record = self.reasoner.record_hypothesis(
            self.alice,
            "MAY_OWN",
            self.mars,
            source="pattern",
            confidence=0.4,
            notes="candidate",
        )
        self.reasoner.revise_learning_record(
            record.proposition_id,
            confidence=0.7,
            status="REVIEWED",
            reason="new observations",
        )
        definition = self.reasoner.learn_predicate("OWNS", confidence=0.6)

        restored = TripleReasoner.from_dict(self.reasoner.to_dict())

        restored_record = restored.learning_records()[0]
        self.assertEqual(restored_record.confidence, 0.7)
        self.assertEqual(restored_record.status, "REVIEWED")
        restored_revisions = restored.learning_revisions(record.proposition_id)
        self.assertEqual(len(restored_revisions), 1)
        self.assertEqual(restored_revisions[0].previous.confidence, 0.4)
        self.assertEqual(restored_revisions[0].reason, "new observations")
        self.assertEqual(restored.predicate_definition(definition.name).status, "PROVISIONAL")

    def test_reasoner_snapshot_rejects_revision_for_unknown_proposition(self) -> None:
        record = self.reasoner.record_hypothesis(
            self.alice,
            "MAY_OWN",
            self.mars,
            source="pattern",
            confidence=0.4,
        )
        self.reasoner.revise_learning_record(
            record.proposition_id,
            confidence=0.7,
            reason="new observations",
        )
        snapshot = copy.deepcopy(self.reasoner.to_dict())
        snapshot["learning_revisions"][0]["previous"]["proposition_id"] = "prop-unknown"

        with self.assertRaisesRegex(ValueError, "unknown proposition"):
            TripleReasoner.from_dict(snapshot)

    def test_validate_triple_and_render_summary_are_conservative(self) -> None:
        triple = self.reasoner.create_triple(self.alice, "BELIEVES", self.bob)

        valid = self.reasoner.validate_triple(self.alice, "BELIEVES", self.bob)
        self.assertTrue(valid.valid)
        self.assertEqual(valid.issues, ())

        invalid = self.reasoner.validate_triple(self.alice, " ", self.bob)
        self.assertFalse(invalid.valid)
        self.assertEqual(
            {issue.code for issue in invalid.issues},
            {"predicate-empty"},
        )

        proposition_report = self.reasoner.validate_proposition(triple.id)
        self.assertTrue(proposition_report.valid)
        summary = self.reasoner.render_summary(triple.id)
        self.assertIn("BELIEVES", summary)
        self.assertIn("Status:", summary)
        self.assertIn("structural record only", summary)

    def test_reasoning_context_validates_then_accepts_or_records_hypotheses(self) -> None:
        wrapper = ReasoningContext(self.reasoner)
        accepted = wrapper.accept_triple(self.alice, "KNOWS", self.bob, source="user report")
        self.assertEqual(accepted.subject, self.alice.id)
        self.assertEqual(accepted.predicate, "KNOWS")
        self.assertEqual(
            self.reasoner.core.assessment_for(accepted.id),
            PropositionAssessment.SUPPORTED,
        )

        provisional = wrapper.record_hypothesis(
            self.alice,
            "MAYBE_KNOWS",
            self.bob,
            source="pattern note",
            confidence=0.5,
            notes="provisional hypothesis",
        )
        self.assertEqual(provisional.status, "PROVISIONAL")
        self.assertEqual(
            self.reasoner.core.assessment_for(provisional.proposition_id),
            PropositionAssessment.UNKNOWN,
        )
        summary = wrapper.summarize(provisional.proposition_id)
        self.assertIn("Status:", summary)
        self.assertIn("UNKNOWN", summary)

        defined = wrapper.reasoner.register_predicate_definition(
            "FLORPULATES",
            description="candidate relation observed in examples",
            confidence=0.35,
            examples=("A FLORPULATES B",),
            notes="not yet approved",
        )
        self.assertEqual(defined.name, "FLORPULATES")
        self.assertEqual(wrapper.reasoner.predicate_definition("florpulates").name, "FLORPULATES")
        self.assertEqual(len(wrapper.reasoner.known_predicates()), 1)

        with self.assertRaisesRegex(ValueError, "triple validation failed"):
            wrapper.accept_triple(self.alice, " ", self.bob)

    def test_learn_predicate_tracks_observed_examples_without_asserting_truth(self) -> None:
        self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        self.reasoner.create_triple(self.alice, "OWNS", self.life)

        definition = self.reasoner.learn_predicate(
            "OWNS",
            source="example corpus",
            notes="candidate ownership pattern",
        )

        self.assertEqual(definition.name, "OWNS")
        self.assertEqual(definition.status, "PROVISIONAL")
        self.assertEqual(len(definition.examples), 2)
        self.assertIn("OWNS", definition.examples[0])
        self.assertEqual(
            self.reasoner.core.assessment_for(self.reasoner.query(predicate="OWNS")[0].id),
            PropositionAssessment.UNKNOWN,
        )

    def test_walk_is_bounded_and_validates_depth(self) -> None:
        self.reasoner.create_triple(self.alice, "KNOWS", self.bob)

        self.assertEqual(
            len(self.reasoner.walk(self.alice.id, max_depth=0)),
            1,
        )
        with self.assertRaisesRegex(ValueError, "must not be negative"):
            self.reasoner.walk(self.alice.id, max_depth=-1)
        with self.assertRaisesRegex(TypeError, "must be an integer"):
            self.reasoner.walk(self.alice.id, max_depth=1.5)

    def test_uncertainty_summary_tracks_support_and_challenge_state(self) -> None:
        owns = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        challenge = self.reasoner.create_triple(
            self.alice,
            "DOES_NOT_OWN",
            self.mars,
        )
        self.reasoner.add_evidence(
            owns.id,
            EvidenceStance.SUPPORTS,
            "source A",
            0.8,
        )
        self.reasoner.add_evidence(
            challenge.id,
            EvidenceStance.CHALLENGES,
            "source B",
            0.7,
        )

        summary = self.reasoner.evidence_summary()
        self.assertEqual(len(summary), 2)
        lookup = {item.proposition_id: item for item in summary}
        self.assertTrue(lookup[owns.id].uncertain is False)
        self.assertTrue(lookup[challenge.id].uncertain is True)
        self.assertEqual(
            {item.proposition_id for item in self.reasoner.uncertain_propositions()},
            {challenge.id},
        )

    def test_potential_conflicts_require_explicit_opposition_and_matching_endpoints(self) -> None:
        owns = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        does_not_own = self.reasoner.create_triple(
            self.alice,
            "DOES_NOT_OWN",
            self.mars,
        )
        different_owner = self.reasoner.create_triple(
            self.bob,
            "OWNS",
            self.mars,
        )
        owns_evidence = self.reasoner.add_evidence(
            owns.id,
            EvidenceStance.SUPPORTS,
            "source A",
            0.8,
        )
        challenge = self.reasoner.add_evidence(
            does_not_own.id,
            EvidenceStance.CHALLENGES,
            "source B",
            0.7,
        )

        candidates = self.reasoner.find_potential_conflicts(
            {"OWNS": "DOES_NOT_OWN"}
        )

        self.assertEqual(len(candidates), 1)
        candidate = candidates[0]
        self.assertEqual(
            {candidate.first_id, candidate.second_id},
            {owns.id, does_not_own.id},
        )
        self.assertEqual(candidate.subject, self.alice.id)
        self.assertEqual(candidate.object, self.mars.id)
        self.assertEqual(
            {evidence.id for evidence in (*candidate.first_evidence, *candidate.second_evidence)},
            {owns_evidence.id, challenge.id},
        )
        self.assertNotIn(
            different_owner.id,
            {candidate.first_id, candidate.second_id},
        )
        self.assertIsNotNone(self.reasoner.get_triple(owns.id))
        self.assertIsNotNone(self.reasoner.get_triple(does_not_own.id))

    def test_potential_conflict_is_not_a_definitive_conflict_and_filters_status(self) -> None:
        first = self.reasoner.create_triple(self.alice, "HERE", self.mars)
        second = self.reasoner.create_triple(self.alice, "NOT_HERE", self.mars)
        pair = {"HERE": "NOT_HERE"}

        self.assertEqual(
            len(self.reasoner.find_potential_conflicts(pair)),
            1,
        )
        self.assertEqual(
            self.reasoner.find_potential_conflicts(pair, supported_only=True),
            (),
        )
        self.reasoner.add_evidence(
            first.id,
            EvidenceStance.SUPPORTS,
            "source A",
            1.0,
        )
        self.reasoner.add_evidence(
            second.id,
            EvidenceStance.SUPPORTS,
            "source B",
            1.0,
        )
        filtered = self.reasoner.find_potential_conflicts(
            pair,
            supported_only=True,
        )
        self.assertEqual(len(filtered), 1)
        self.assertIsNot(
            self.reasoner.core.assessment_for(first.id),
            PropositionAssessment.CONFLICTING,
        )

    def test_conflict_summary_exposes_evidence_mixed_state_without_resolving_it(self) -> None:
        first = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        second = self.reasoner.create_triple(self.alice, "DOES_NOT_OWN", self.mars)
        self.reasoner.add_evidence(
            first.id,
            EvidenceStance.SUPPORTS,
            "source A",
            0.8,
        )
        self.reasoner.add_evidence(
            second.id,
            EvidenceStance.CHALLENGES,
            "source B",
            0.7,
        )

        summaries = self.reasoner.conflict_summary({"OWNS": "DOES_NOT_OWN"})

        self.assertEqual(len(summaries), 1)
        self.assertEqual(summaries[0].status, "EVIDENCE_CONFLICT")
        self.assertEqual(summaries[0].supporting_evidence, 1)
        self.assertEqual(summaries[0].challenging_evidence, 1)
        self.assertTrue(summaries[0].uncertain)
        self.assertEqual(
            summaries[0].candidate.subject,
            self.alice.id,
        )
        self.assertEqual(
            summaries[0].candidate.object,
            self.mars.id,
        )

    def test_temporal_and_contextual_claims_can_be_separate(self) -> None:
        first = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        second = self.reasoner.create_triple(self.alice, "DOES_NOT_OWN", self.mars)
        self.reasoner.set_status(
            first.id,
            KnowledgeStatus.ESTABLISHED,
            actor="user",
            context="winter",
            valid_from="2025-12-01T00:00:00Z",
            valid_until="2026-02-28T00:00:00Z",
        )
        self.reasoner.set_status(
            second.id,
            KnowledgeStatus.ESTABLISHED,
            actor="user",
            context="summer",
            valid_from="2026-06-01T00:00:00Z",
            valid_until="2026-08-31T00:00:00Z",
        )

        temporal = self.reasoner.conflict_summary({"OWNS": "DOES_NOT_OWN"})[0]
        self.assertEqual(temporal.status, "TEMPORALLY_DISJOINT")
        self.assertEqual({temporal.candidate.first_context, temporal.candidate.second_context}, {"winter", "summer"})

        second_temporal_only = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        other_temporal = self.reasoner.create_triple(self.alice, "DOES_NOT_OWN", self.mars)
        self.reasoner.set_status(
            second_temporal_only.id,
            KnowledgeStatus.ESTABLISHED,
            actor="user",
            valid_from="2020-01-01T00:00:00Z",
            valid_until="2020-12-31T00:00:00Z",
        )
        self.reasoner.set_status(
            other_temporal.id,
            KnowledgeStatus.ESTABLISHED,
            actor="user",
            valid_from="2022-01-01T00:00:00Z",
            valid_until="2022-12-31T00:00:00Z",
        )
        summaries = self.reasoner.conflict_summary({"OWNS": "DOES_NOT_OWN"})
        self.assertTrue(any(summary.status == "TEMPORALLY_DISJOINT" for summary in summaries))

    def test_concept_discovery_reports_shared_observations_without_merging(self) -> None:
        shared = self.reasoner.entity("Mars")
        first = self.reasoner.entity("Alice")
        second = self.reasoner.entity("Alicia")
        self.reasoner.create_triple(first, "OWNS", shared)
        self.reasoner.create_triple(second, "OWNS", shared)

        discoveries = self.reasoner.discover_concepts(first.id)

        self.assertEqual(len(discoveries), 1)
        discovery = discoveries[0]
        self.assertEqual(discovery.candidate, second.id)
        self.assertEqual(discovery.shared_predicates, ("OWNS",))
        self.assertEqual(discovery.shared_endpoints, (shared.id,))
        self.assertNotEqual(discovery.referent, discovery.candidate)

    def test_predicate_discovery_materializes_repeated_usage_as_provisional_definition(self) -> None:
        alice = self.reasoner.entity("Alice")
        bob = self.reasoner.entity("Bob")
        mars = self.reasoner.entity("Mars")
        earth = self.reasoner.entity("Earth")
        self.reasoner.create_triple(alice, "OWNS", mars)
        self.reasoner.create_triple(bob, "OWNS", earth)

        discoveries = self.reasoner.discover_predicates(minimum_support=2)

        self.assertEqual(len(discoveries), 1)
        discovery = discoveries[0]
        self.assertEqual(discovery.predicate, "OWNS")
        self.assertEqual(len(discovery.supporting_triples), 2)
        self.assertEqual(set(discovery.subjects), {alice.id, bob.id})
        definitions = self.reasoner.propose_predicate_definitions(discoveries, source="repeated usage")
        self.assertEqual(len(definitions), 1)
        definition = definitions[0]
        self.assertEqual(definition.name, "OWNS")
        self.assertEqual(definition.status, "PROVISIONAL")
        self.assertEqual(len(definition.examples), 2)

    def test_relationship_discovery_finds_shared_endpoint_without_establishing_claim(self) -> None:
        first = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        self.reasoner.create_triple(self.reasoner.entity("Bob"), "OWNS", self.mars)

        discoveries = self.reasoner.discover_relationships(self.alice.id)

        self.assertEqual(len(discoveries), 1)
        discovery = discoveries[0]
        self.assertEqual(discovery.shared_via, self.mars.id)
        self.assertEqual(discovery.predicates, ("OWNS",))
        self.assertIn(self.alice.id, (discovery.first, discovery.second))
        self.assertEqual(self.reasoner.core.status_for(first.id), KnowledgeStatus.UNKNOWN)

    def test_relationship_discovery_materializes_only_provisional_hypotheses(self) -> None:
        alice = self.reasoner.entity("Alice")
        bob = self.reasoner.entity("Bob")
        shared = self.reasoner.entity("Shared")
        self.reasoner.create_triple(alice, "OWNS", shared)
        self.reasoner.create_triple(bob, "OWNS", shared)

        discoveries = self.reasoner.discover_relationships(alice.id)
        hypotheses = self.reasoner.propose_relationship_hypotheses(
            discoveries,
            candidate_predicate="MAY_INTERACT_WITH",
            source="shared ownership pattern",
            confidence=0.4,
        )

        self.assertEqual(len(hypotheses), 1)
        hypothesis = hypotheses[0]
        self.assertEqual(hypothesis.candidate_predicate, "MAY_INTERACT_WITH")
        self.assertEqual(hypothesis.learning_record.status, "PROVISIONAL")
        candidate = self.reasoner.get_triple(hypothesis.learning_record.proposition_id)
        self.assertEqual(candidate.predicate, "MAY_INTERACT_WITH")
        self.assertEqual(
            self.reasoner.core.assessment_for(hypothesis.learning_record.proposition_id),
            PropositionAssessment.UNKNOWN,
        )

    def test_contextually_distinct_claims_are_not_marked_as_evidence_conflicts(self) -> None:
        first = self.reasoner.create_triple(self.alice, "OWNS", self.mars)
        second = self.reasoner.create_triple(self.alice, "DOES_NOT_OWN", self.mars)
        self.reasoner.set_status(first.id, KnowledgeStatus.ESTABLISHED, actor="user", context="personal")
        self.reasoner.set_status(second.id, KnowledgeStatus.ESTABLISHED, actor="user", context="business")
        self.reasoner.add_evidence(first.id, EvidenceStance.SUPPORTS, "source A", 0.8)
        self.reasoner.add_evidence(second.id, EvidenceStance.CHALLENGES, "source B", 0.8)

        summary = self.reasoner.conflict_summary({"OWNS": "DOES_NOT_OWN"})[0]

        self.assertEqual(summary.status, "CONTEXTUALLY_SEPARATE")
        self.assertFalse(summary.uncertain)

    def test_potential_conflict_rejects_invalid_predicate_pairs(self) -> None:
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            self.reasoner.find_potential_conflicts({"OWNS": " "})
        with self.assertRaisesRegex(ValueError, "cannot oppose itself"):
            self.reasoner.find_potential_conflicts({"OWNS": "OWNS"})

    def test_explanation_follows_derivations_to_evidence(self) -> None:
        from eru.knowledge.core.triple_rules import (
            TriplePattern,
            TripleRule,
            TripleRuleEngine,
            Variable,
        )

        is_a = self.reasoner.create_triple(self.mars, "IS_A", self.life)
        can_breathe = self.reasoner.create_triple(
            self.life,
            "CAN",
            self.reasoner.entity("Breathe"),
        )
        is_a_evidence = self.reasoner.add_evidence(
            is_a.id,
            EvidenceStance.SUPPORTS,
            "source A",
            0.8,
        )
        can_breathe_evidence = self.reasoner.add_evidence(
            can_breathe.id,
            EvidenceStance.SUPPORTS,
            "source B",
            0.9,
        )
        x, y, z = Variable("x"), Variable("y"), Variable("z")
        rule = TripleRule(
            "inherit ability",
            (
                TriplePattern(x, "IS_A", y),
                TriplePattern(y, "CAN", z),
            ),
            TriplePattern(x, "CAN", z),
        )
        conclusion = TripleRuleEngine(self.reasoner).apply(rule)[0].conclusion

        trace = self.reasoner.explain(conclusion.id)

        self.assertEqual(trace.proposition_id, conclusion.id)
        self.assertEqual(trace.statement.predicate, "CAN")
        self.assertEqual(trace.evidence, ())
        self.assertEqual(len(trace.derivations), 1)
        derivation = trace.derivations[0]
        self.assertEqual(derivation.rule, "inherit ability")
        self.assertEqual(
            tuple(premise.proposition_id for premise in derivation.premises),
            (is_a.id, can_breathe.id),
        )
        self.assertEqual(derivation.premises[0].evidence, (is_a_evidence,))
        self.assertEqual(
            derivation.premises[1].evidence,
            (can_breathe_evidence,),
        )

    def test_explanation_marks_derivation_cycles_without_recursing_forever(self) -> None:
        first = self.reasoner.create_triple(self.mars, "RELATES_TO", self.life)
        second = self.reasoner.create_triple(self.alice, "RELATES_TO", first)
        self.reasoner.core.create_derivation(first.id, "cycle A", (second.id,))
        self.reasoner.core.create_derivation(second.id, "cycle B", (first.id,))

        trace = self.reasoner.explain(first.id)

        repeated = trace.derivations[0].premises[0].derivations[0].premises[0]
        self.assertEqual(repeated.proposition_id, first.id)
        self.assertTrue(repeated.cycle)
        self.assertEqual(repeated.derivations, ())

    def test_only_triple_shaped_propositions_are_returned(self) -> None:
        self.reasoner.core.create_proposition(
            "EXISTS",
            (Argument("ENTITY", self.mars.id),),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        self.assertEqual(self.reasoner.triples(), ())


if __name__ == "__main__":
    unittest.main()
