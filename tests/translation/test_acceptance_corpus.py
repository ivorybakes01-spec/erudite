"""Structural checks for the real ACE/ERG acceptance corpus.

These tests do not pretend to replace a real parser run. They ensure the
baseline remains complete, uniquely addressable, and grouped consistently.
"""
from __future__ import annotations

import re
import unittest

from scripts.translation_acceptance import CASES


class TranslationAcceptanceCorpusTests(unittest.TestCase):
    def test_corpus_contains_twelve_complete_ten_case_groups(self):
        self.assertEqual(len(CASES), 120)
        prefixes = ("B", "P", "Q", "N", "R", "PR", "QN", "S", "M", "T", "C", "A")
        ids = [case_id for case_id, _sentence in CASES]
        for prefix in prefixes:
            group = [
                case_id for case_id in ids
                if re.fullmatch(re.escape(prefix) + r"\d{2}", case_id)
            ]
            self.assertEqual(len(group), 10, prefix)
            self.assertEqual(
                set(group),
                {f"{prefix}{number:02d}" for number in range(1, 11)},
                prefix,
            )

    def test_case_ids_are_unique_and_sentences_are_nonempty(self):
        ids = [case_id for case_id, _sentence in CASES]
        self.assertEqual(len(ids), len(set(ids)))
        for case_id, sentence in CASES:
            with self.subTest(case_id=case_id):
                self.assertTrue(sentence.strip())

    def test_deliberately_repeated_baseline_sentence_is_retained(self):
        sentences = [sentence for _case_id, sentence in CASES]
        self.assertGreaterEqual(sentences.count("The red door opened."), 2)
        self.assertIn("The dog did not chase the cat.", sentences)
        self.assertIn(
            "The dog chased the cat because the cat ran.",
            sentences,
        )


if __name__ == "__main__":
    unittest.main()
