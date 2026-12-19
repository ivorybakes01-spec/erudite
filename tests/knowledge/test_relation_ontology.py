"""Focused tests for the canonical relation ontology metadata."""

from __future__ import annotations

import unittest

from eru.knowledge.graph.relations import RELATIONS, implied_relations, relation_metadata


class RelationOntologyTests(unittest.TestCase):
    EXPECTED = {
        "IS_A", "INSTANCE_OF", "PART_OF", "HAS_PART", "MEMBER_OF",
        "HAS_MEMBER", "CAN", "CANNOT", "DOES", "NEEDS", "HAS_PROPERTY",
        "HAS_COLOR", "HAS_SIZE", "HAS_AGE_STATE", "HAS_QUANTITY",
        "LOCATED_IN", "CONTAINS", "NEAR", "OWNS", "OWNED_BY",
        "RELATED_TO", "WORKS_FOR", "EMPLOYS", "MEMBER_OF_ORG", "CAUSES",
        "REQUIRES", "BEFORE", "AFTER", "ENABLES", "SAME_AS",
        "OPPOSITE_OF", "SIMILAR_TO", "INCOMPATIBLE_WITH",
    }

    def test_every_initial_relation_is_canonical_and_unique(self) -> None:
        self.assertTrue(self.EXPECTED.issubset(RELATIONS))
        self.assertEqual(len(RELATIONS), len({metadata.name for metadata in RELATIONS.values()}))

    def test_metadata_is_inspectable(self) -> None:
        metadata = relation_metadata("SAME_AS")
        self.assertIsNotNone(metadata)
        self.assertEqual(metadata.name, "SAME_AS")
        self.assertEqual(metadata.category, "lexical")
        self.assertTrue(metadata.symmetric)
        self.assertTrue(metadata.transitive)

    def test_symmetry_and_nontransitivity_are_explicit(self) -> None:
        for relation in ("NEAR", "RELATED_TO", "OPPOSITE_OF", "SIMILAR_TO"):
            metadata = relation_metadata(relation)
            self.assertTrue(metadata.symmetric)
            self.assertFalse(metadata.transitive)

    def test_transitive_relations_are_explicit(self) -> None:
        for relation in ("IS_A", "SAME_AS", "BEFORE", "AFTER"):
            self.assertTrue(relation_metadata(relation).transitive)

    def test_inverse_pairs_are_declared(self) -> None:
        pairs = (
            ("PART_OF", "HAS_PART"),
            ("MEMBER_OF", "HAS_MEMBER"),
            ("LOCATED_IN", "CONTAINS"),
            ("OWNS", "OWNED_BY"),
            ("WORKS_FOR", "EMPLOYS"),
            ("BEFORE", "AFTER"),
        )
        for left, right in pairs:
            self.assertEqual(relation_metadata(left).inverse, right)
            self.assertEqual(relation_metadata(right).inverse, left)

    def test_can_retains_will_implication_metadata_and_behavior(self) -> None:
        self.assertEqual(relation_metadata("CAN").implication, ("WILL",))
        self.assertEqual(implied_relations("WILL"), ["CAN"])

    def test_strict_hierarchy_relations_are_not_interchangeable(self) -> None:
        self.assertNotEqual(relation_metadata("IS_A"), relation_metadata("INSTANCE_OF"))
        self.assertEqual(relation_metadata("IS_A").category, "taxonomic")
        self.assertEqual(relation_metadata("INSTANCE_OF").category, "taxonomic")

    def test_lexical_relations_remain_distinct(self) -> None:
        self.assertNotEqual(
            relation_metadata("SAME_AS"),
            relation_metadata("SIMILAR_TO"),
        )
        self.assertNotEqual(
            relation_metadata("SAME_AS"),
            relation_metadata("OPPOSITE_OF"),
        )

    def test_incompatibility_is_explicitly_symmetric_not_inferred(self) -> None:
        metadata = relation_metadata("INCOMPATIBLE_WITH")

        self.assertEqual(metadata.category, "constraint")
        self.assertTrue(metadata.symmetric)
        self.assertFalse(metadata.transitive)
        self.assertEqual(metadata.implication, ())


if __name__ == "__main__":
    unittest.main()
