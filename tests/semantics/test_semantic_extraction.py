"""Tests for the semantic-containment versus assertion boundary."""

from __future__ import annotations

import unittest

from eru.language.parser import Triple
from eru.semantics.semantic import Entity, Event, Proposition, SemanticResult, SemanticStatus
from eru.semantics.semantic_extraction import (
    EXTRACTABLE_ASSERTION,
    EXTRACTABLE_INFERENCE,
    SemanticExtractor,
)


class SemanticExtractionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.extractor = SemanticExtractor()

    def test_direct_asserted_proposition_is_extractable(self) -> None:
        meaning = Proposition(
            Entity("MACHINE"),
            "IS_A",
            Entity("BROKEN"),
            SemanticStatus.ASSERTED,
        )

        extracted = self.extractor.extract(meaning)

        self.assertEqual(len(extracted), 1)
        self.assertEqual(extracted[0].triple, Triple("MACHINE", "IS_A", "BROKEN"))
        self.assertEqual(extracted[0].disposition, EXTRACTABLE_ASSERTION)
        self.assertEqual(extracted[0].source, "direct")
        self.assertEqual(extracted[0].assertion_status, SemanticStatus.ASSERTED)

    def test_unknown_proposition_is_not_extractable(self) -> None:
        meaning = Proposition(
            Entity("MACHINE"),
            "IS_A",
            Entity("BROKEN"),
            SemanticStatus.UNKNOWN,
        )

        self.assertEqual(self.extractor.extract(meaning), ())

    def test_inferred_proposition_requires_explicit_policy(self) -> None:
        meaning = Proposition(
            Entity("DOG"),
            "CAN",
            Entity("BREATHE"),
            SemanticStatus.INFERRED,
        )

        self.assertEqual(self.extractor.extract(meaning), ())
        extracted = self.extractor.extract(meaning, allow_inferred=True)
        self.assertEqual(extracted[0].disposition, EXTRACTABLE_INFERENCE)
        self.assertEqual(extracted[0].assertion_status, SemanticStatus.INFERRED)

    def test_outer_report_does_not_assert_embedded_content(self) -> None:
        meaning = Event(
            "TELL",
            Entity("JOHN"),
            (("target", Entity("SARAH")),),
            content=Proposition(
                Entity("MACHINE"),
                "IS_A",
                Entity("BROKEN"),
            ),
        )

        self.assertEqual(self.extractor.extract(meaning), ())

    def test_nested_content_requires_explicit_opt_in(self) -> None:
        meaning = Event(
            "TELL",
            Entity("JOHN"),
            content=Proposition(
                Entity("DRAGONS"),
                "IS_A",
                Entity("REAL"),
            ),
        )

        extracted = self.extractor.extract(meaning, include_nested=True)

        self.assertEqual(len(extracted), 1)
        self.assertEqual(
            extracted[0].triple,
            Triple("DRAGONS", "IS_A", "REAL"),
        )
        self.assertEqual(extracted[0].path, ("content",))
        self.assertEqual(extracted[0].source, "embedded")
        self.assertEqual(extracted[0].speaker, Entity("JOHN"))

    def test_nested_reports_use_immediate_speaker(self) -> None:
        meaning = Event(
            "TELL",
            Entity("ALICE"),
            (("target", Entity("BOB")),),
            content=Event(
                "SAY",
                Entity("CHARLIE"),
                content=Proposition(
                    Entity("MACHINE"),
                    "IS_A",
                    Entity("BROKEN"),
                ),
            ),
        )

        extracted = self.extractor.extract(meaning, include_nested=True)

        self.assertEqual(len(extracted), 1)
        self.assertEqual(extracted[0].triple, Triple("MACHINE", "IS_A", "BROKEN"))
        self.assertEqual(extracted[0].path, ("content", "content"))
        self.assertEqual(extracted[0].speaker, Entity("CHARLIE"))

    def test_direct_and_nested_reports_preserve_different_provenance(self) -> None:
        direct = Event(
            "SAY",
            Entity("ALICE"),
            content=Proposition(
                Entity("MACHINE"),
                "IS_A",
                Entity("BROKEN"),
            ),
        )
        nested = Event(
            "TELL",
            Entity("ALICE"),
            content=Event(
                "SAY",
                Entity("CHARLIE"),
                content=Proposition(
                    Entity("MACHINE"),
                    "IS_A",
                    Entity("BROKEN"),
                ),
            ),
        )

        direct_extraction = self.extractor.extract(
            direct,
            include_nested=True,
        )[0]
        nested_extraction = self.extractor.extract(
            nested,
            include_nested=True,
        )[0]

        self.assertEqual(direct_extraction.speaker, Entity("ALICE"))
        self.assertEqual(nested_extraction.speaker, Entity("CHARLIE"))
        self.assertNotEqual(direct_extraction.path, nested_extraction.path)

    def test_report_of_error_keeps_claim_source_distinct_from_reporter(self) -> None:
        meaning = Event(
            "TELL",
            Entity("ALICE"),
            (("target", Entity("BOB")),),
            content=Event(
                "WRONG",
                Entity("CHARLIE"),
                content=Proposition(
                    Entity("MACHINE"),
                    "IS_A",
                    Entity("BROKEN"),
                ),
            ),
        )

        extracted = self.extractor.extract(meaning, include_nested=True)

        self.assertEqual(len(extracted), 1)
        self.assertEqual(extracted[0].triple, Triple("MACHINE", "IS_A", "BROKEN"))
        self.assertEqual(extracted[0].path, ("content", "content"))
        self.assertEqual(extracted[0].speaker, Entity("CHARLIE"))
        self.assertNotEqual(extracted[0].speaker, Entity("ALICE"))

    def test_inverted_report_tracks_nested_claim_owner(self) -> None:
        meaning = Event(
            "TELL",
            Entity("CHARLIE"),
            (("target", Entity("ALICE")),),
            content=Event(
                "WRONG",
                Entity("ALICE"),
                content=Proposition(
                    Entity("MACHINE"),
                    "IS_A",
                    Entity("BROKEN"),
                ),
            ),
        )

        extracted = self.extractor.extract(meaning, include_nested=True)

        self.assertEqual(len(extracted), 1)
        self.assertEqual(extracted[0].triple, Triple("MACHINE", "IS_A", "BROKEN"))
        self.assertEqual(extracted[0].path, ("content", "content"))
        self.assertEqual(extracted[0].speaker, Entity("ALICE"))
        self.assertNotEqual(extracted[0].speaker, Entity("CHARLIE"))

    def test_identical_claims_remain_separate_evidence_occurrences(self) -> None:
        proposition = lambda: Proposition(
            Entity("MACHINE"),
            "IS_A",
            Entity("BROKEN"),
        )
        claims = (
            Event("SAY", Entity("ALICE"), content=proposition()),
            Event("SAY", Entity("CHARLIE"), content=proposition()),
            Event(
                "TELL",
                Entity("BOB"),
                content=Event("SAY", Entity("ALICE"), content=proposition()),
            ),
        )

        extracted = tuple(
            self.extractor.extract(claim, include_nested=True)[0]
            for claim in claims
        )

        self.assertEqual(
            tuple(item.triple for item in extracted),
            (
                Triple("MACHINE", "IS_A", "BROKEN"),
                Triple("MACHINE", "IS_A", "BROKEN"),
                Triple("MACHINE", "IS_A", "BROKEN"),
            ),
        )
        self.assertEqual(
            tuple(item.speaker for item in extracted),
            (Entity("ALICE"), Entity("CHARLIE"), Entity("ALICE")),
        )
        self.assertEqual(
            tuple(item.path for item in extracted),
            (("content",), ("content",), ("content", "content")),
        )
        self.assertEqual(len({item.speaker for item in extracted}), 2)
        self.assertEqual(len({item.path for item in extracted}), 2)

    def test_semantic_result_status_can_block_promotion(self) -> None:
        meaning = SemanticResult(
            SemanticStatus.UNKNOWN,
            Proposition(
                Entity("MACHINE"),
                "IS_A",
                Entity("BROKEN"),
            ),
        )

        self.assertEqual(self.extractor.extract(meaning), ())

    def test_nested_proposition_chain_preserves_paths(self) -> None:
        meaning = Proposition(
            Entity("I"),
            "KNOW",
            Proposition(
                Entity("MACHINE"),
                "IS_A",
                Entity("BROKEN"),
            ),
        )

        extracted = self.extractor.extract(meaning, include_nested=True)

        self.assertEqual(len(extracted), 1)
        self.assertEqual(extracted[0].path, ("object",))


if __name__ == "__main__":
    unittest.main()
