"""Tests for structural knowledge-index lookup."""

from __future__ import annotations

import unittest

from eru.retrieval.knowledge_index import KnowledgeIndex
from eru.language.parser import Triple


class KnowledgeIndexTests(unittest.TestCase):
    def setUp(self) -> None:
        self.facts = [
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("DOG", "IS_A", "MAMMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
            Triple("MAMMAL", "CAN", "BREATHE"),
            Triple("CAT", "CAN", "BREATHE"),
        ]
        self.index = KnowledgeIndex(self.facts)

    def test_exact_lookup(self) -> None:
        self.assertEqual(
            self.index.lookup("DOG", "IS_A", "ANIMAL"),
            (Triple("DOG", "IS_A", "ANIMAL"),),
        )

    def test_wildcard_lookup_returns_only_matching_facts(self) -> None:
        self.assertEqual(
            set(self.index.lookup("DOG", "IS_A")),
            {
                Triple("DOG", "IS_A", "ANIMAL"),
                Triple("DOG", "IS_A", "MAMMAL"),
            },
        )
        self.assertEqual(
            set(self.index.lookup(None, "CAN", "BREATHE")),
            {
                Triple("ANIMAL", "CAN", "BREATHE"),
                Triple("MAMMAL", "CAN", "BREATHE"),
                Triple("CAT", "CAN", "BREATHE"),
            },
        )

    def test_duplicate_facts_are_indexed_once(self) -> None:
        self.index.add(Triple("DOG", "IS_A", "ANIMAL"))

        self.assertEqual(len(self.index), 5)
        self.assertEqual(
            self.index.lookup("DOG", "IS_A", "ANIMAL"),
            (Triple("DOG", "IS_A", "ANIMAL"),),
        )

    def test_lookup_pattern_is_equivalent_to_slot_arguments(self) -> None:
        pattern = ("DOG", "IS_A", None)

        self.assertEqual(
            self.index.lookup_pattern(pattern),
            self.index.lookup("DOG", "IS_A", None),
        )

    def test_empty_or_missing_lookup_is_safe(self) -> None:
        self.assertEqual(self.index.lookup(), tuple(sorted(self.facts, key=repr)))
        self.assertEqual(self.index.lookup("BIRD", None, None), ())


if __name__ == "__main__":
    unittest.main()
