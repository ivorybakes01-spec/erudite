from __future__ import annotations

import unittest

from eru.knowledge.core.binary_to_unary_relationship_discoverer import (
    BinaryToUnaryRelationshipDiscoverer,
)
from eru.knowledge.core.hypotheses import HypothesisRegistry, HypothesisStatus
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
    SemanticCore,
)


class BinaryToUnaryRelationshipDiscovererTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.hypotheses = HypothesisRegistry()

    def _concept(self, label):
        return self.core.create_concept(label=label)

    def _relation(self, owner, pet, *, polarity=Polarity.POSITIVE, source=None):
        proposition = self.core.create_proposition(
            "OWNS",
            (Argument("OWNER", owner.id), Argument("PET", pet.id)),
            polarity=polarity,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
        )
        evidence = self.core.create_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            source or f"owns-{owner.label}-{pet.label}-{polarity.value}",
            1.0,
        )
        return proposition, evidence

    def _property(self, subject, predicate, *, polarity=Polarity.POSITIVE, source=None):
        proposition = self.core.create_proposition(
            predicate,
            (Argument("SUBJECT", subject.id),),
            polarity=polarity,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
        )
        evidence = self.core.create_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            source or f"{predicate}-{subject.label}-{polarity.value}",
            1.0,
        )
        return proposition, evidence

    def _sample(self, owner_label, pet_label, *, furry=Polarity.POSITIVE):
        owner = self._concept(owner_label)
        pet = self._concept(pet_label)
        self._relation(owner, pet)
        self._property(pet, "FURRY", polarity=furry)
        return owner, pet

    def _discover(self):
        return BinaryToUnaryRelationshipDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()

    def _pattern(self, result, *, role="PET", polarity=Polarity.POSITIVE):
        return next(
            item for item in result.patterns
            if item.relation.predicate == "owns"
            and item.endpoint_role == role
            and item.property.predicate == "furry"
            and item.expected_polarity is polarity
        )

    def test_discovers_relation_to_property_on_shared_endpoint(self):
        self._sample("alice", "dog-1")
        self._sample("bob", "dog-2")
        result = self._discover()
        pattern = self._pattern(result)
        self.assertEqual(pattern.independent_support_count, 2)
        self.assertEqual(pattern.independent_challenge_count, 0)
        self.assertEqual(pattern.hypotheses[0].status, HypothesisStatus.SUPPORTED)
        self.assertIn("PET", pattern.relation.roles)
        self.assertNotIn("dog-1", pattern.hypotheses[0].target_id)

    def test_does_not_attach_endpoint_property_to_other_role(self):
        alice = self._concept("alice")
        bob = self._concept("bob")
        dog1 = self._concept("dog-1")
        dog2 = self._concept("dog-2")
        self._relation(alice, dog1)
        self._relation(bob, dog2)
        self._property(alice, "FURRY")
        self._property(bob, "FURRY")
        result = self._discover()
        owner_pattern = self._pattern(result, role="OWNER")
        self.assertEqual(owner_pattern.independent_support_count, 2)
        self.assertFalse(any(
            item.endpoint_role == "PET"
            and item.property.predicate == "furry"
            for item in result.patterns
        ))

    def test_explicit_negative_endpoint_property_challenges_positive_pattern(self):
        self._sample("alice", "dog-1")
        self._sample("bob", "dog-2")
        self._sample("carol", "dog-3", furry=Polarity.NEGATIVE)
        pattern = self._pattern(self._discover())
        self.assertEqual(pattern.independent_support_count, 2)
        self.assertEqual(pattern.independent_challenge_count, 1)
        self.assertEqual(pattern.hypotheses[0].status, HypothesisStatus.CHALLENGED)

    def test_missing_endpoint_property_is_unknown(self):
        self._sample("alice", "dog-1")
        self._sample("bob", "dog-2")
        owner = self._concept("carol")
        pet = self._concept("dog-3")
        self._relation(owner, pet)
        pattern = self._pattern(self._discover())
        self.assertEqual(pattern.independent_support_count, 2)
        self.assertEqual(pattern.independent_challenge_count, 0)

    def test_same_binding_does_not_count_twice(self):
        self._sample("alice", "dog-1")
        self._sample("bob", "dog-2")
        owner = next(item for item in self.core.concepts() if item.label == "alice")
        pet = next(item for item in self.core.concepts() if item.label == "dog-1")
        self._relation(owner, pet, source="duplicate relation evidence")
        self._property(pet, "FURRY", source="duplicate property evidence")
        pattern = self._pattern(self._discover())
        self.assertEqual(pattern.independent_support_count, 2)

    def test_one_binding_never_creates_hypothesis(self):
        self._sample("alice", "dog-1")
        result = self._discover()
        self.assertEqual(result.patterns, ())
        self.assertEqual(self.hypotheses.all(), ())

    def test_different_contexts_are_not_combined(self):
        for owner_label, pet_label, context in (
            ("alice", "dog-1", "home"),
            ("bob", "dog-2", "shelter"),
        ):
            owner = self._concept(owner_label)
            pet = self._concept(pet_label)
            relation = self.core.create_proposition(
                "OWNS",
                (Argument("OWNER", owner.id), Argument("PET", pet.id)),
                polarity=Polarity.POSITIVE,
                scope=Scope.KIND,
                quantification=Quantification.GENERIC,
                context=context,
            )
            self.core.create_evidence(relation.id, EvidenceStance.SUPPORTS, f"r-{owner_label}", 1.0)
            prop = self.core.create_proposition(
                "FURRY", (Argument("SUBJECT", pet.id),),
                polarity=Polarity.POSITIVE, scope=Scope.KIND,
                quantification=Quantification.GENERIC, context=context,
            )
            self.core.create_evidence(prop.id, EvidenceStance.SUPPORTS, f"p-{pet_label}", 1.0)
        result = self._discover()
        self.assertFalse(any(
            item.relation.predicate == "owns" and item.property.predicate == "furry"
            for item in result.patterns
        ))

    def test_unresolved_relation_and_property_are_not_used(self):
        owner = self._concept("alice")
        pet = self._concept("dog-1")
        relation, _ = self._relation(owner, pet)
        # Add a challenge to the relation so it is no longer directly supported.
        self.core.create_evidence(
            relation.id, EvidenceStance.CHALLENGES, "counter-source", 1.0
        )
        self._property(pet, "FURRY")
        result = self._discover()
        self.assertEqual(result.relations, ())
        self.assertTrue(result.excluded_relations)


if __name__ == "__main__":
    unittest.main()
