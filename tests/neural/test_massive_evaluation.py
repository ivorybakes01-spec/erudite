"""Regression tests for the diagnostic-only massive evaluation corpus."""

from __future__ import annotations

import unittest
from importlib.util import find_spec

if find_spec("torch") is None:
    raise unittest.SkipTest("optional neural tests require PyTorch; install requirements-neural.txt")

from eru.neural.dataset import EXAMPLES
from eru.neural.massive_evaluation import (
    ENGLISH_CASES,
    GENERATION_CASES,
    QUESTION,
    _make_round_trip_cases,
    format_report,
    run_massive_evaluation,
)


class MassiveEvaluationCorpusTests(unittest.TestCase):
    def test_english_corpus_is_large_unique_and_separate_from_phase2_data(self) -> None:
        texts = {case.text.casefold() for case in ENGLISH_CASES}
        phase2_texts = {example.english.casefold() for example in EXAMPLES}
        self.assertGreaterEqual(len(ENGLISH_CASES), 300)
        self.assertGreaterEqual(len(texts), 300)
        self.assertFalse(texts & phase2_texts)

    def test_requested_categories_and_interrogative_pair_labels_exist(self) -> None:
        categories = {case.category for case in ENGLISH_CASES}
        self.assertTrue(
            {
                "ASSERTION",
                "QUESTION",
                "QUESTION_VS_ASSERTION",
                "QUESTION_PUNCTUATION",
                "QUESTION_ASSERTION_TRAPS",
                "MINIMAL_PAIRS",
                "MINIMAL_DIMENSION",
                "NEGATION",
                "QUANTIFICATION",
                "SCOPE",
                "MODALITY",
                "TENSE",
                "ASPECT",
                "UNKNOWN_WORD",
                "MULTIPLE_UNKNOWN",
                "ROLE_REVERSAL",
                "COMMAND",
                "AMBIGUITY",
                "NONSENSE",
                "TYPO",
                "ELLIPSIS",
            }
            <= categories
        )
        questions = [case for case in ENGLISH_CASES if case.expected_act == QUESTION]
        self.assertGreaterEqual(len(questions), 150)
        trap_questions = [
            case
            for case in ENGLISH_CASES
            if case.category == "QUESTION_ASSERTION_TRAPS"
        ]
        self.assertGreaterEqual(len({case.text for case in trap_questions}), 100)
        pairs = {
            case.pair_id
            for case in ENGLISH_CASES
            if case.category == "QUESTION_VS_ASSERTION"
        }
        self.assertEqual(len(pairs), 7)
        for pair_id in pairs:
            self.assertEqual(
                sum(
                    case.pair_id == pair_id
                    and case.expected_act == QUESTION
                    for case in ENGLISH_CASES
                ),
                1,
            )

    def test_generated_minimal_pairs_are_complete_and_out_of_training_data(self) -> None:
        phase2_texts = {example.english.casefold() for example in EXAMPLES}
        pair_rows: dict[str, list] = {}
        for case in ENGLISH_CASES:
            if case.category in {"MINIMAL_PAIRS", "MINIMAL_DIMENSION"}:
                assert case.pair_id is not None
                pair_rows.setdefault(case.pair_id, []).append(case)
                self.assertNotIn(case.text.casefold(), phase2_texts)
        self.assertGreaterEqual(
            sum(len(rows) == 2 for rows in pair_rows.values()),
            30,
        )
        for rows in pair_rows.values():
            self.assertEqual(len(rows), 2)

    def test_assertion_traps_and_semantic_edges_are_labeled(self) -> None:
        by_text = {case.text: case for case in ENGLISH_CASES}
        expected_labels = {
            "Can Bob fly!": QUESTION,
            "Can Bob fly": QUESTION,
            "Bob can fly!": "ASSERTION",
            "The word bee refers to an animal.": "META_ASSERTION",
            "What does 'bee' mean?": QUESTION,
            "Stop.": "COMMAND",
            "Be quiet.": "COMMAND",
            "My name is Zorvax.": "ASSERTION",
            "Bob says he can fly.": "ASSERTION",
        }
        for text, expected_act in expected_labels.items():
            with self.subTest(text=text):
                self.assertEqual(by_text[text].expected_act, expected_act)

        for category in {case.category for case in ENGLISH_CASES}:
            rows = [case.text for case in ENGLISH_CASES if case.category == category]
            self.assertEqual(len(rows), len(set(rows)), category)

        labels_by_text: dict[str, set[str]] = {}
        for case in ENGLISH_CASES:
            labels_by_text.setdefault(case.text.casefold(), set()).add(
                case.expected_act
            )
        self.assertTrue(all(len(labels) == 1 for labels in labels_by_text.values()))

    def test_generation_and_roundtrip_corpora_are_substantial(self) -> None:
        self.assertGreaterEqual(len(GENERATION_CASES), 300)
        self.assertEqual(
            sum(
                any(
                    argument.lexical_status == "UNRESOLVED"
                    for argument in case.representation.arguments
                )
                for case in GENERATION_CASES
            ),
            10,
        )
        self.assertGreaterEqual(len(_make_round_trip_cases()), 24)

    def test_runner_prints_category_and_global_error_counts(self) -> None:
        report = format_report(run_massive_evaluation())
        self.assertIn("QUESTION_VS_ASSERTION", report)
        self.assertIn("Question/assertion confusion:", report)
        self.assertIn("Eru → English", report)
        self.assertIn("ROUND_TRIP", report)
        self.assertIn("TECHNICAL FAILURE CATEGORIES", report)
        self.assertIn("MOST INFORMATIVE FAILURES", report)


if __name__ == "__main__":
    unittest.main()
