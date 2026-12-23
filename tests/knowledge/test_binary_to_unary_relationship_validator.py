from __future__ import annotations

import unittest
from dataclasses import replace

from eru.knowledge.core.binary_to_unary_relationship_discoverer import (
    BinaryToUnaryRelationshipDiscoverer,
)
from eru.knowledge.core.binary_to_unary_relationship_validator import (
    BinaryToUnaryRelationshipValidator,
    BinaryToUnaryValidationStatus,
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


class BinaryToUnaryRelationshipValidatorTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.hypotheses = HypothesisRegistry()

    def _concept(self, label):
        return self.core.create_concept(label=label)

    def _relation(self, owner, pet):
        proposition = self.core.create_proposition(
            "OWNS",
            (Argument("OWNER", owner.id), Argument("PET", pet.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
        )
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS,
            f"relation-{owner.label}-{pet.label}", 1.0,
        )
        return proposition, evidence

    def _property(self, pet, polarity=Polarity.POSITIVE):
        proposition = self.core.create_proposition(
            "FURRY", (Argument("SUBJECT", pet.id),),
            polarity=polarity, scope=Scope.KIND,
            quantification=Quantification.GENERIC,
        )
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS,
            f"property-{pet.label}-{polarity.value}", 1.0,
        )
        return proposition, evidence

    def _sample(self, owner_label, pet_label, polarity=Polarity.POSITIVE):
        owner, pet = self._concept(owner_label), self._concept(pet_label)
        self._relation(owner, pet)
        self._property(pet, polarity)
        return owner, pet

    def _pattern(self):
        self._sample("alice", "dog-1")
        self._sample("bob", "dog-2")
        result = BinaryToUnaryRelationshipDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()
        return next(
            item for item in result.patterns
            if item.relation.predicate == "owns"
            and item.property.predicate == "furry"
            and item.endpoint_role == "PET"
            and item.expected_polarity is Polarity.POSITIVE
        )

    def _heldout(self, owner_label, pet_label, polarity=Polarity.POSITIVE):
        owner, pet = self._concept(owner_label), self._concept(pet_label)
        self._relation(owner, pet)
        self._property(pet, polarity)
        return {"OWNER": owner.id, "PET": pet.id}

    def test_heldout_binding_matches(self):
        pattern = self._pattern()
        binding = self._heldout("carol", "dog-3")
        result = BinaryToUnaryRelationshipValidator(
            self.core, self.hypotheses
        ).validate(pattern, [binding])
        self.assertEqual(result.match_count, 1)
        self.assertEqual(result.mismatch_count, 0)
        self.assertEqual(result.cases[0].status, BinaryToUnaryValidationStatus.MATCH)
        self.assertEqual(result.cases[0].endpoint_role, "PET")

    def test_explicit_opposite_property_is_mismatch(self):
        pattern = self._pattern()
        binding = self._heldout("carol", "dog-3", Polarity.NEGATIVE)
        result = BinaryToUnaryRelationshipValidator(
            self.core, self.hypotheses
        ).validate(pattern, [binding])
        self.assertEqual(result.mismatch_count, 1)

    def test_discovery_binding_cannot_be_reused(self):
        pattern = self._pattern()
        binding = dict(pattern.discovery_bindings[0])
        result = BinaryToUnaryRelationshipValidator(
            self.core, self.hypotheses
        ).validate(pattern, [binding])
        self.assertEqual(result.cases, ())
        self.assertIn("frozen discovery", result.excluded_bindings[0].reason)

    def test_missing_property_is_excluded_not_mismatch(self):
        pattern = self._pattern()
        owner, pet = self._concept("carol"), self._concept("dog-3")
        self._relation(owner, pet)
        result = BinaryToUnaryRelationshipValidator(
            self.core, self.hypotheses
        ).validate(pattern, [{"OWNER": owner.id, "PET": pet.id}])
        self.assertEqual(result.cases, ())
        self.assertIn("no explicitly supported endpoint property", result.excluded_bindings[0].reason)

    def test_frozen_discovery_evidence_overlap_is_excluded(self):
        pattern = self._pattern()
        binding = self._heldout("carol", "dog-3")
        validation_relation = next(
            item for item in self.core.propositions()
            if item.predicate == "OWNS"
            and item.referent_for_role("OWNER") == binding["OWNER"]
        )
        evidence_id = str(self.core.evidence_for(validation_relation.id)[0].id)
        altered = replace(
            pattern,
            discovery_evidence_ids=pattern.discovery_evidence_ids + (evidence_id,),
        )
        result = BinaryToUnaryRelationshipValidator(
            self.core, self.hypotheses
        ).validate(altered, [binding])
        self.assertEqual(result.cases, ())
        self.assertIn("overlaps frozen", result.excluded_bindings[0].reason)

    def test_duplicate_validation_bindings_are_rejected(self):
        pattern = self._pattern()
        binding = self._heldout("carol", "dog-3")
        with self.assertRaises(ValueError):
            BinaryToUnaryRelationshipValidator(
                self.core, self.hypotheses
            ).validate(pattern, [binding, binding])

    def test_wrong_role_binding_is_rejected(self):
        pattern = self._pattern()
        binding = self._heldout("carol", "dog-3")
        with self.assertRaises(ValueError):
            BinaryToUnaryRelationshipValidator(
                self.core, self.hypotheses
            ).validate(pattern, [{"OWNER": binding["OWNER"], "TARGET": binding["PET"]}])


if __name__ == "__main__":
    unittest.main()
