from __future__ import annotations

import unittest

from eru.knowledge.core.binary_to_binary_relationship_discoverer import (
    BinaryToBinaryRelationshipDiscoverer,
)
from eru.knowledge.core.binary_to_unary_relationship_discoverer import (
    BinaryToUnaryRelationshipDiscoverer,
)
from eru.knowledge.core.hypotheses import HypothesisRegistry, HypothesisStatus
from eru.knowledge.core.relationship_pattern_discoverer import (
    RelationshipPatternDiscoverer,
)
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
    SemanticCore,
)


class RelationshipDiscoveryCrossFamilySafetyTests(unittest.TestCase):
    """Cross-family invariants for the three relationship discovery layers."""

    def setUp(self):
        self.core = SemanticCore()
        self.hypotheses = HypothesisRegistry()
        self._source_index = 0

    def _concept(self, label):
        return self.core.create_concept(label=label)

    def _record(self, predicate, arguments, *, scope=Scope.KIND,
                quantification=Quantification.GENERIC, context=None,
                polarity=Polarity.POSITIVE):
        proposition = self.core.create_proposition(
            predicate,
            arguments,
            polarity=polarity,
            scope=scope,
            quantification=quantification,
            context=context,
        )
        self._source_index += 1
        self.core.create_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            f"cross-family-source-{self._source_index}",
            1.0,
        )
        return proposition

    def _unary(self, predicate, subject, **kwargs):
        return self._record(
            predicate, (Argument("SUBJECT", subject.id),), **kwargs
        )

    def _binary(self, predicate, role_a, entity_a, role_b, entity_b, **kwargs):
        return self._record(
            predicate,
            (Argument(role_a, entity_a.id), Argument(role_b, entity_b.id)),
            **kwargs,
        )

    def _populate_unary_pair(self):
        for owner in ("alice", "bob"):
            subject = self._concept(owner)
            self._unary("HAS_WINGS", subject)
            self._unary("CAN_FLY", subject)

    def _populate_binary_to_unary(self):
        for owner_label, pet_label in (("alice", "bird-1"), ("bob", "bird-2")):
            owner, pet = self._concept(owner_label), self._concept(pet_label)
            self._binary("OWNS", "OWNER", owner, "PET", pet)
            self._unary("HAS_WINGS", pet)

    def _populate_binary_to_binary(self):
        for owner_label, pet_label in (("alice", "bird-1"), ("bob", "bird-2")):
            owner, pet = self._concept(owner_label), self._concept(pet_label)
            self._binary("OWNS", "OWNER", owner, "PET", pet)
            self._binary("LIVES_WITH", "RESIDENT", owner, "COMPANION", pet)

    def test_all_three_families_keep_discovered_hypotheses_unconfirmed(self):
        scenarios = (
            ("unary-to-unary", self._populate_unary_pair,
             RelationshipPatternDiscoverer),
            ("binary-to-unary", self._populate_binary_to_unary,
             BinaryToUnaryRelationshipDiscoverer),
            ("binary-to-binary", self._populate_binary_to_binary,
             BinaryToBinaryRelationshipDiscoverer),
        )
        for name, populate, discoverer_type in scenarios:
            with self.subTest(family=name):
                self.core = SemanticCore()
                self.hypotheses = HypothesisRegistry()
                self._source_index = 0
                populate()
                result = discoverer_type(
                    self.core, self.hypotheses, minimum_examples=2
                ).discover()
                self.assertTrue(result.patterns)
                self.assertTrue(self.hypotheses.all())
                self.assertTrue(all(
                    item.status is not HypothesisStatus.CONFIRMED
                    for item in self.hypotheses.all()
                ))

    def test_repeated_discovery_is_idempotent_for_all_three_families(self):
        scenarios = (
            ("unary-to-unary", self._populate_unary_pair,
             RelationshipPatternDiscoverer),
            ("binary-to-unary", self._populate_binary_to_unary,
             BinaryToUnaryRelationshipDiscoverer),
            ("binary-to-binary", self._populate_binary_to_binary,
             BinaryToBinaryRelationshipDiscoverer),
        )
        for name, populate, discoverer_type in scenarios:
            with self.subTest(family=name):
                self.core = SemanticCore()
                self.hypotheses = HypothesisRegistry()
                self._source_index = 0
                populate()
                discoverer = discoverer_type(
                    self.core, self.hypotheses, minimum_examples=2
                )
                first = discoverer.discover()
                hypothesis_ids = tuple(sorted(
                    item.id for item in self.hypotheses.all()
                ))
                second = discoverer.discover()
                self.assertEqual(
                    tuple(sorted(item.id for item in self.hypotheses.all())),
                    hypothesis_ids,
                )
                self.assertEqual(
                    {item.target_id for item in first.patterns},
                    {item.target_id for item in second.patterns},
                )

    def test_minimum_example_threshold_rejects_boolean_and_values_below_two(self):
        discoverers = (
            RelationshipPatternDiscoverer,
            BinaryToUnaryRelationshipDiscoverer,
            BinaryToBinaryRelationshipDiscoverer,
        )
        for discoverer_type in discoverers:
            with self.subTest(discoverer=discoverer_type.__name__):
                for invalid in (1, 0, -1, True, 2.0):
                    with self.subTest(minimum_examples=invalid):
                        with self.assertRaises(ValueError):
                            discoverer_type(
                                self.core, self.hypotheses,
                                minimum_examples=invalid,
                            )

    def test_binary_to_binary_interpretation_is_observational_not_causal(self):
        self._populate_binary_to_binary()
        result = BinaryToBinaryRelationshipDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()
        self.assertTrue(result.patterns)
        for pattern in result.patterns:
            interpretation = pattern.hypotheses[0].interpretation.casefold()
            self.assertIn("observed together", interpretation)
            self.assertNotIn("caused", interpretation)
            self.assertNotIn("because", interpretation)


    def test_scope_mismatches_are_not_combined_across_any_family(self):
        scenarios = (
            ("unary-to-unary", RelationshipPatternDiscoverer),
            ("binary-to-unary", BinaryToUnaryRelationshipDiscoverer),
            ("binary-to-binary", BinaryToBinaryRelationshipDiscoverer),
        )
        for name, discoverer_type in scenarios:
            with self.subTest(family=name):
                self.core = SemanticCore()
                self.hypotheses = HypothesisRegistry()
                self._source_index = 0
                for index, owner_label in enumerate(("alice", "bob")):
                    owner = self._concept(owner_label)
                    pet = self._concept(f"bird-{index}")
                    if name == "unary-to-unary":
                        self._unary("HAS_WINGS", owner, scope=Scope.KIND)
                        self._unary(
                            "CAN_FLY", owner,
                            scope=Scope.KIND if index == 0 else Scope.INDIVIDUAL,
                        )
                    elif name == "binary-to-unary":
                        self._binary("OWNS", "OWNER", owner, "PET", pet)
                        self._unary(
                            "HAS_WINGS", pet,
                            scope=Scope.KIND if index == 0 else Scope.INDIVIDUAL,
                        )
                    else:
                        self._binary("OWNS", "OWNER", owner, "PET", pet)
                        self._binary(
                            "LIVES_WITH", "RESIDENT", owner,
                            "COMPANION", pet,
                            scope=Scope.KIND if index == 0 else Scope.INDIVIDUAL,
                        )
                result = discoverer_type(
                    self.core, self.hypotheses, minimum_examples=2
                ).discover()
                self.assertEqual(result.patterns, ())
                self.assertEqual(self.hypotheses.all(), ())


if __name__ == "__main__":
    unittest.main()
