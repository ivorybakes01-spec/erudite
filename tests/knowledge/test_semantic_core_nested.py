from __future__ import annotations

import unittest

from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Proposition,
    PropositionAssessment,
    Quantification,
    ReferentId,
    Scope,
    SemanticCore,
)


def _create(
    core: SemanticCore,
    predicate: str,
    subject: ReferentId,
    obj: ReferentId,
) -> Proposition:
    return core.create_proposition(
        predicate,
        (Argument("SUBJECT", subject), Argument("OBJECT", obj)),
        polarity=Polarity.POSITIVE,
        scope=Scope.INDIVIDUAL,
        quantification=Quantification.NONE,
    )


class NestedPropositionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.core = SemanticCore()
        self.alice = self.core.create_concept(label="Alice")
        self.bob = self.core.create_concept(label="Bob")
        self.mars = self.core.create_concept(label="Mars")
        self.life = self.core.create_concept(label="Life")

    def test_nested_statement_is_a_resolvable_structural_argument(self) -> None:
        inner = _create(self.core, "HAS", self.mars.id, self.life.id)
        outer = _create(self.core, "BELIEVES", self.alice.id, inner.id)

        object_id = outer.referent_for_role("OBJECT")
        self.assertIsNotNone(object_id)
        self.assertEqual(object_id, inner.id)
        self.assertIs(self.core.resolve_referent(object_id), inner)
        self.assertEqual(inner.referent_for_role("SUBJECT"), self.mars.id)
        self.assertEqual(inner.predicate, "HAS")
        self.assertEqual(inner.referent_for_role("OBJECT"), self.life.id)

    def test_nested_nesting_preserves_every_statement_level(self) -> None:
        fact = _create(self.core, "HAS", self.mars.id, self.life.id)
        claim = _create(self.core, "CLAIMS", self.bob.id, fact.id)
        belief = _create(self.core, "BELIEVES", self.alice.id, claim.id)

        resolved_claim = self.core.resolve_referent(
            belief.referent_for_role("OBJECT")
        )
        self.assertIsInstance(resolved_claim, Proposition)
        self.assertEqual(resolved_claim.predicate, "CLAIMS")
        resolved_fact = self.core.resolve_referent(
            resolved_claim.referent_for_role("OBJECT")
        )
        self.assertIsInstance(resolved_fact, Proposition)
        self.assertEqual(resolved_fact.predicate, "HAS")
        subject_id = resolved_fact.referent_for_role("SUBJECT")
        self.assertIsNotNone(subject_id)
        self.assertEqual(self.core.resolve_referent(subject_id), self.mars)

    def test_outer_propositions_differ_when_the_holder_differs(self) -> None:
        inner = _create(self.core, "HAS", self.mars.id, self.life.id)
        alice_belief = _create(self.core, "BELIEVES", self.alice.id, inner.id)
        bob_belief = _create(self.core, "BELIEVES", self.bob.id, inner.id)

        self.assertEqual(alice_belief.referent_for_role("OBJECT"), bob_belief.referent_for_role("OBJECT"))
        self.assertNotEqual(alice_belief.id, bob_belief.id)
        self.assertNotEqual(alice_belief.arguments, bob_belief.arguments)

    def test_belief_does_not_support_embedded_proposition(self) -> None:
        inner = _create(self.core, "HAS", self.mars.id, self.life.id)
        _create(self.core, "BELIEVES", self.alice.id, inner.id)

        self.assertEqual(self.core.assessment_for(inner.id), PropositionAssessment.UNKNOWN)
        self.assertEqual(self.core.evidence_for(inner.id), ())
        self.assertIs(self.core.resolve_referent(inner.id), inner)

    def test_support_statement_targets_the_proposition_by_reference(self) -> None:
        source = self.core.create_concept(label="Source A")
        fact = _create(self.core, "HAS", self.mars.id, self.life.id)
        support = _create(self.core, "SUPPORTS", source.id, fact.id)

        self.assertIs(self.core.resolve_referent(support.referent_for_role("OBJECT")), fact)
        self.assertEqual(self.core.assessment_for(fact.id), PropositionAssessment.UNKNOWN)
        evidence = self.core.create_evidence(
            fact.id,
            EvidenceStance.SUPPORTS,
            "Source A",
            0.9,
        )
        self.assertEqual(evidence.proposition_id, fact.id)
        self.assertEqual(self.core.assessment_for(fact.id), PropositionAssessment.SUPPORTED)

    def test_propositions_can_be_subjects_and_derivation_premises(self) -> None:
        premise = _create(self.core, "HAS", self.mars.id, self.life.id)
        conclusion = _create(self.core, "RELEVANT_TO", premise.id, self.alice.id)
        derivation = self.core.create_derivation(
            conclusion.id,
            "nested proposition rule",
            (premise.id,),
        )

        self.assertEqual(derivation.premises, (premise.id,))
        self.assertEqual(
            self.core.resolve_referent(conclusion.referent_for_role("SUBJECT")),
            premise,
        )
        self.assertEqual(
            self.core.derivations_for(conclusion.id),
            (derivation,),
        )

    def test_arbitrary_depth_nesting_is_traversable(self) -> None:
        current = _create(self.core, "HAS", self.mars.id, self.life.id)
        for index in range(5):
            holder = self.alice if index % 2 == 0 else self.bob
            current = _create(self.core, f"ATTITUDE_{index}", holder.id, current.id)

        resolved = current
        traversed = 0
        while isinstance(
            self.core.resolve_referent(resolved.referent_for_role("OBJECT")),
            Proposition,
        ):
            resolved = self.core.resolve_referent(
                resolved.referent_for_role("OBJECT")
            )
            traversed += 1
            if resolved.predicate == "HAS":
                break
        self.assertEqual(traversed, 5)
        self.assertEqual(resolved.predicate, "HAS")
        self.assertEqual(resolved.referent_for_role("SUBJECT"), self.mars.id)

    def test_nested_propositions_round_trip_without_losing_ids_or_evidence(self) -> None:
        fact = _create(self.core, "HAS", self.mars.id, self.life.id)
        claim = _create(self.core, "CLAIMS", self.bob.id, fact.id)
        belief = _create(self.core, "BELIEVES", self.alice.id, claim.id)
        self.core.create_evidence(
            belief.id,
            EvidenceStance.SUPPORTS,
            "testimony",
            0.75,
            content="Alice believes Bob's claim.",
        )
        restored = SemanticCore.from_dict(self.core.to_dict())

        self.assertEqual(restored.to_dict(), self.core.to_dict())
        restored_belief = restored.get_proposition(belief.id)
        self.assertIsNotNone(restored_belief)
        restored_claim = restored.resolve_referent(
            restored_belief.referent_for_role("OBJECT")
        )
        restored_fact = restored.resolve_referent(
            restored_claim.referent_for_role("OBJECT")
        )
        self.assertEqual(restored_fact, fact)
        self.assertEqual(restored.assessment_for(fact.id), PropositionAssessment.UNKNOWN)

    def test_snapshot_restores_event_references_for_compatibility(self) -> None:
        event = self.core.create_event("ARRIVE", ())
        proposition = self.core.create_proposition(
            "OCCURRED",
            (Argument("EVENT", event.id),),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        restored = SemanticCore.from_dict(self.core.to_dict())

        self.assertEqual(restored.to_dict(), self.core.to_dict())
        self.assertEqual(restored.resolve_referent(event.id), event)
        self.assertIsNotNone(restored.get_proposition(proposition.id))


if __name__ == "__main__":
    unittest.main()
