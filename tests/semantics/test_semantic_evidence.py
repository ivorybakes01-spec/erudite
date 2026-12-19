"""Tests for proposition-level grouping of extraction occurrences."""

from __future__ import annotations

import unittest

from eru.language.parser import Triple
from eru.semantics.semantic import Entity, Event, Proposition, SemanticStatus
from eru.semantics.semantic_evidence import aggregate_extractions
from eru.semantics.semantic_extraction import (
    EXTRACTABLE_ASSERTION,
    EXTRACTABLE_INFERENCE,
    SemanticExtraction,
    SemanticExtractor,
)


class SemanticEvidenceTests(unittest.TestCase):
    def test_grouping_preserves_mixed_extraction_dispositions(self) -> None:
        triple = Triple("MACHINE", "IS_A", "BROKEN")
        extractions = (
            SemanticExtraction(
                Proposition(
                    Entity("MACHINE"),
                    "IS_A",
                    Entity("BROKEN"),
                    SemanticStatus.ASSERTED,
                ),
                triple,
                EXTRACTABLE_ASSERTION,
                ("content",),
                "embedded",
                SemanticStatus.ASSERTED,
                Entity("ALICE"),
            ),
            SemanticExtraction(
                Proposition(
                    Entity("MACHINE"),
                    "IS_A",
                    Entity("BROKEN"),
                    SemanticStatus.INFERRED,
                ),
                triple,
                EXTRACTABLE_INFERENCE,
                (),
                "direct",
                SemanticStatus.INFERRED,
            ),
        )

        evidence = aggregate_extractions(extractions)

        self.assertEqual(len(evidence), 1)
        self.assertEqual(len(evidence[0].occurrences), 2)
        self.assertEqual(
            tuple(item.disposition for item in evidence[0].occurrences),
            (EXTRACTABLE_ASSERTION, EXTRACTABLE_INFERENCE),
        )
        self.assertEqual(
            tuple(item.assertion_status for item in evidence[0].occurrences),
            (SemanticStatus.ASSERTED, SemanticStatus.INFERRED),
        )
        self.assertEqual(evidence[0].occurrences[0].speaker, Entity("ALICE"))
        self.assertIsNone(evidence[0].occurrences[1].speaker)

    def test_same_proposition_groups_occurrences_without_deduplicating_them(self) -> None:
        proposition = lambda: Proposition(
            Entity("MACHINE"),
            "IS_A",
            Entity("BROKEN"),
        )
        meanings = (
            Event("SAY", Entity("ALICE"), content=proposition()),
            Event("SAY", Entity("CHARLIE"), content=proposition()),
            Event(
                "TELL",
                Entity("BOB"),
                content=Event(
                    "SAY",
                    Entity("ALICE"),
                    content=proposition(),
                ),
            ),
        )
        extractor = SemanticExtractor()
        extractions = tuple(
            extraction
            for meaning in meanings
            for extraction in extractor.extract(
                meaning,
                include_nested=True,
            )
        )

        evidence = aggregate_extractions(extractions)

        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence[0].triple, Triple("MACHINE", "IS_A", "BROKEN"))
        self.assertEqual(len(evidence[0].occurrences), 3)
        self.assertEqual(
            tuple(item.speaker for item in evidence[0].occurrences),
            (Entity("ALICE"), Entity("CHARLIE"), Entity("ALICE")),
        )
        self.assertEqual(
            tuple(item.path for item in evidence[0].occurrences),
            (("content",), ("content",), ("content", "content")),
        )

    def test_distinct_propositions_remain_separate_groups(self) -> None:
        extractor = SemanticExtractor()
        extractions = tuple(
            extraction
            for meaning in (
                Event(
                    "SAY",
                    Entity("ALICE"),
                    content=Proposition(
                        Entity("MACHINE"),
                        "IS_A",
                        Entity("BROKEN"),
                    ),
                ),
                Event(
                    "SAY",
                    Entity("CHARLIE"),
                    content=Proposition(
                        Entity("ALARM"),
                        "IS_A",
                        Entity("ACTIVE"),
                    ),
                ),
            )
            for extraction in extractor.extract(
                meaning,
                include_nested=True,
            )
        )

        evidence = aggregate_extractions(extractions)

        self.assertEqual(
            tuple(item.triple for item in evidence),
            (
                Triple("MACHINE", "IS_A", "BROKEN"),
                Triple("ALARM", "IS_A", "ACTIVE"),
            ),
        )


if __name__ == "__main__":
    unittest.main()
