from __future__ import annotations

import unittest

from eru.knowledge.core.binary_to_binary_relationship_discoverer import (
    BinaryToBinaryRelationshipDiscoverer,
)
from eru.knowledge.core.binary_to_binary_relationship_validator import (
    BinaryToBinaryRelationshipValidator,
    BinaryToBinaryValidationStatus,
)
from eru.knowledge.core.hypotheses import HypothesisRegistry
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
    SemanticCore,
)


class BinaryToBinaryRelationshipValidatorTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.hypotheses = HypothesisRegistry()

    def _concept(self, label):
        return self.core.create_concept(label=label)

    def _relation(self, predicate, role_a, entity_a, role_b, entity_b, source):
        proposition = self.core.create_proposition(
            predicate,
            (Argument(role_a, entity_a.id), Argument(role_b, entity_b.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
        )
        self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, source, 1.0
        )
        return proposition

    def _sample(self, owner_label, pet_label):
        owner, pet = self._concept(owner_label), self._concept(pet_label)
        self._relation(
            "OWNS", "OWNER", owner, "PET", pet,
            f"owns-{owner_label}-{pet_label}",
        )
        self._relation(
            "LIVES_WITH", "RESIDENT", owner, "COMPANION", pet,
            f"lives-{owner_label}-{pet_label}",
        )
        return owner, pet

    def _pattern(self):
        self._sample("alice", "dog-1")
        self._sample("bob", "dog-2")
        result = BinaryToBinaryRelationshipDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()
        return next(
            item for item in result.patterns
            if item.relation_a.predicate == "lives_with"
            and item.relation_b.predicate == "owns"
            and item.shared_role_mapping == (
                ("COMPANION", "PET"), ("RESIDENT", "OWNER")
            )
        )

    def _heldout(self, owner_label, pet_label):
        owner, pet = self._concept(owner_label), self._concept(pet_label)
        self._relation(
            "OWNS", "OWNER", owner, "PET", pet,
            f"heldout-owns-{owner_label}-{pet_label}",
        )
        self._relation(
            "LIVES_WITH", "RESIDENT", owner, "COMPANION", pet,
            f"heldout-lives-{owner_label}-{pet_label}",
        )
        return (
            {"RESIDENT": owner.id, "COMPANION": pet.id},
            {"OWNER": owner.id, "PET": pet.id},
        )

    def test_heldout_pair_matches(self):
        pattern = self._pattern()
        pair = self._heldout("carol", "dog-3")
        result = BinaryToBinaryRelationshipValidator(
            self.core, self.hypotheses
        ).validate(pattern, [pair])
        self.assertEqual(result.match_count, 1)
        self.assertEqual(result.cases[0].status, BinaryToBinaryValidationStatus.MATCH)

    def test_missing_relation_is_unknown_not_mismatch(self):
        pattern = self._pattern()
        owner, pet = self._concept("carol"), self._concept("dog-3")
        self._relation(
            "OWNS", "OWNER", owner, "PET", pet, "heldout-owns-only"
        )
        pair = (
            {"RESIDENT": owner.id, "COMPANION": pet.id},
            {"OWNER": owner.id, "PET": pet.id},
        )
        result = BinaryToBinaryRelationshipValidator(
            self.core, self.hypotheses
        ).validate(pattern, [pair])
        self.assertEqual(result.cases, ())
        self.assertIn("no explicitly supported observation", result.excluded_bindings[0].reason)

    def test_discovery_pair_cannot_be_reused(self):
        pattern = self._pattern()
        pair = pattern.discovery_bindings[0]
        result = BinaryToBinaryRelationshipValidator(
            self.core, self.hypotheses
        ).validate(pattern, [pair])
        self.assertEqual(result.cases, ())
        self.assertIn("frozen discovery", result.excluded_bindings[0].reason)

    def test_mismatched_shared_entity_binding_is_rejected(self):
        pattern = self._pattern()
        owner_a, pet_a = self._concept("carol"), self._concept("dog-3")
        owner_b, pet_b = self._concept("dana"), self._concept("dog-4")
        pair = (
            {"RESIDENT": owner_a.id, "COMPANION": pet_a.id},
            {"OWNER": owner_b.id, "PET": pet_b.id},
        )
        with self.assertRaises(ValueError):
            BinaryToBinaryRelationshipValidator(
                self.core, self.hypotheses
            ).validate(pattern, [pair])


    def test_validation_cannot_reuse_one_relation_binding(self):
        # Discover a one-role pattern: LIVES_WITH and OWNS share only OWNER.
        for owner_label, pet_label, companion_label in (
            ("alice", "dog-1", "cat-1"),
            ("bob", "dog-2", "cat-2"),
        ):
            owner = self._concept(owner_label)
            pet = self._concept(pet_label)
            companion = self._concept(companion_label)
            self._relation(
                "OWNS", "OWNER", owner, "PET", pet,
                f"discovery-owns-{owner_label}",
            )
            self._relation(
                "LIVES_WITH", "RESIDENT", owner, "COMPANION", companion,
                f"discovery-lives-{owner_label}",
            )

        result = BinaryToBinaryRelationshipDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()
        pattern = next(
            item for item in result.patterns
            if item.relation_a.predicate == "lives_with"
            and item.relation_b.predicate == "owns"
            and item.shared_role_mapping == (("RESIDENT", "OWNER"),)
        )

        owner = self._concept("carol")
        pet = self._concept("dog-3")
        companion1 = self._concept("cat-3")
        companion2 = self._concept("cat-4")
        self._relation(
            "OWNS", "OWNER", owner, "PET", pet, "heldout-owns"
        )
        self._relation(
            "LIVES_WITH", "RESIDENT", owner, "COMPANION", companion1,
            "heldout-lives-1",
        )
        self._relation(
            "LIVES_WITH", "RESIDENT", owner, "COMPANION", companion2,
            "heldout-lives-2",
        )
        pairs = [
            (
                {"RESIDENT": owner.id, "COMPANION": companion1.id},
                {"OWNER": owner.id, "PET": pet.id},
            ),
            (
                {"RESIDENT": owner.id, "COMPANION": companion2.id},
                {"OWNER": owner.id, "PET": pet.id},
            ),
        ]
        with self.assertRaises(ValueError):
            BinaryToBinaryRelationshipValidator(
                self.core, self.hypotheses
            ).validate(pattern, pairs)

    def test_duplicate_validation_pairs_are_rejected(self):
        pattern = self._pattern()
        pair = self._heldout("carol", "dog-3")
        with self.assertRaises(ValueError):
            BinaryToBinaryRelationshipValidator(
                self.core, self.hypotheses
            ).validate(pattern, [pair, pair])


if __name__ == "__main__":
    unittest.main()
