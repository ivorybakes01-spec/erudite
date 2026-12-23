from __future__ import annotations

import unittest

from eru.knowledge.core.binary_to_binary_relationship_discoverer import (
    BinaryToBinaryRelationshipDiscoverer,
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


class BinaryToBinaryRelationshipDiscovererTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.hypotheses = HypothesisRegistry()

    def _concept(self, label):
        return self.core.create_concept(label=label)

    def _relation(
        self, predicate, role_a, entity_a, role_b, entity_b,
        *, context=None, source=None,
    ):
        proposition = self.core.create_proposition(
            predicate,
            (Argument(role_a, entity_a.id), Argument(role_b, entity_b.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
            context=context,
        )
        self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS,
            source or f"{predicate}-{entity_a.label}-{entity_b.label}-{context}",
            1.0,
        )
        return proposition

    def _paired_sample(self, owner_label, pet_label, resident_label=None, animal_label=None):
        owner = self._concept(owner_label)
        pet = self._concept(pet_label)
        resident = owner if resident_label is None else self._concept(resident_label)
        animal = pet if animal_label is None else self._concept(animal_label)
        self._relation("OWNS", "OWNER", owner, "PET", pet)
        self._relation("LIVES_WITH", "RESIDENT", resident, "COMPANION", animal)
        return owner, pet, resident, animal

    def _discover(self):
        return BinaryToBinaryRelationshipDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()

    def _pattern(self, result, mapping=(("COMPANION", "PET"), ("RESIDENT", "OWNER"))):
        return next(
            item for item in result.patterns
            if item.relation_a.predicate == "lives_with"
            and item.relation_b.predicate == "owns"
            and item.shared_role_mapping == mapping
        )

    def test_discovers_two_relations_sharing_both_entity_bindings(self):
        self._paired_sample("alice", "dog-1")
        self._paired_sample("bob", "dog-2")
        result = self._discover()
        pattern = self._pattern(result)
        self.assertEqual(pattern.independent_support_count, 2)
        self.assertEqual(pattern.hypotheses[0].status, HypothesisStatus.SUPPORTED)
        self.assertEqual(
            pattern.shared_role_mapping,
            (("COMPANION", "PET"), ("RESIDENT", "OWNER")),
        )

    def test_discovers_relations_sharing_one_entity_binding(self):
        self._paired_sample("alice", "dog-1", animal_label="cat-1")
        self._paired_sample("bob", "dog-2", animal_label="cat-2")
        result = self._discover()
        pattern = self._pattern(result, mapping=(("RESIDENT", "OWNER"),))
        self.assertEqual(pattern.independent_support_count, 2)

    def test_one_paired_binding_does_not_create_hypothesis(self):
        self._paired_sample("alice", "dog-1")
        result = self._discover()
        self.assertEqual(result.patterns, ())
        self.assertEqual(self.hypotheses.all(), ())

    def test_duplicate_propositions_do_not_inflate_independent_examples(self):
        owner, pet, _, _ = self._paired_sample("alice", "dog-1")
        self._paired_sample("bob", "dog-2")
        self._relation(
            "OWNS", "OWNER", owner, "PET", pet,
            source="duplicate-owns-evidence",
        )
        self._relation(
            "LIVES_WITH", "RESIDENT", owner, "COMPANION", pet,
            source="duplicate-lives-evidence",
        )
        pattern = self._pattern(self._discover())
        self.assertEqual(pattern.independent_support_count, 2)


    def test_one_relation_observation_cannot_be_reused_as_two_examples(self):
        owner = self._concept("alice")
        dog = self._concept("dog-1")
        cat1 = self._concept("cat-1")
        cat2 = self._concept("cat-2")
        self._relation("OWNS", "OWNER", owner, "PET", dog)
        self._relation("LIVES_WITH", "RESIDENT", owner, "COMPANION", cat1)
        self._relation("LIVES_WITH", "RESIDENT", owner, "COMPANION", cat2)
        result = self._discover()
        self.assertEqual(result.patterns, ())

    def test_relations_without_shared_entities_are_not_associated(self):
        self._relation(
            "OWNS", "OWNER", self._concept("alice"), "PET", self._concept("dog")
        )
        self._relation(
            "LIVES_WITH", "RESIDENT", self._concept("bob"),
            "COMPANION", self._concept("cat")
        )
        result = self._discover()
        self.assertEqual(result.patterns, ())

    def test_different_contexts_are_not_combined(self):
        for owner_label, pet_label, context in (
            ("alice", "dog-1", "home"),
            ("bob", "dog-2", "shelter"),
        ):
            owner, pet = self._concept(owner_label), self._concept(pet_label)
            self._relation("OWNS", "OWNER", owner, "PET", pet, context=context)
            self._relation(
                "LIVES_WITH", "RESIDENT", owner, "COMPANION", pet,
                context=context,
            )
        result = self._discover()
        self.assertEqual(result.patterns, ())

    def test_challenged_relation_is_excluded(self):
        owner, pet = self._concept("alice"), self._concept("dog-1")
        proposition = self._relation("OWNS", "OWNER", owner, "PET", pet)
        self.core.create_evidence(
            proposition.id, EvidenceStance.CHALLENGES, "counter-evidence", 1.0
        )
        self._relation("LIVES_WITH", "RESIDENT", owner, "COMPANION", pet)
        result = self._discover()
        self.assertEqual(result.patterns, ())
        self.assertTrue(result.excluded_relations)


    def test_one_shared_entity_cannot_inflate_independent_example_count(self):
        owner = self._concept("alice")
        pets = (self._concept("dog-1"), self._concept("dog-2"))
        companions = (self._concept("cat-1"), self._concept("cat-2"))
        for pet in pets:
            self._relation("OWNS", "OWNER", owner, "PET", pet)
        for companion in companions:
            self._relation(
                "LIVES_WITH", "RESIDENT", owner,
                "COMPANION", companion,
            )

        result = self._discover()
        self.assertFalse(any(
            item.relation_a.predicate == "lives_with"
            and item.relation_b.predicate == "owns"
            and item.shared_role_mapping == (("RESIDENT", "OWNER"),)
            for item in result.patterns
        ))


if __name__ == "__main__":
    unittest.main()
