from __future__ import annotations

import unittest

from eru.knowledge.candidate_corpus_validator import (
    CandidateCorpusValidationError,
    parse_cbit_triple,
    validate_candidate_pair,
)


class CandidateCorpusValidatorTests(unittest.TestCase):
    def test_parses_canonical_three_component_tuple(self):
        self.assertEqual(
            parse_cbit_triple("(DOG IS_A ANIMAL)"),
            ("DOG", "IS_A", "ANIMAL"),
        )

    def test_rejects_lowercase_and_malformed_tuples(self):
        for value in ("(dog IS_A ANIMAL)", "(DOG IS_A)", "DOG IS_A ANIMAL"):
            with self.subTest(value=value):
                with self.assertRaises(CandidateCorpusValidationError):
                    parse_cbit_triple(value)

    def test_candidate_and_envelope_are_checked_against_core_model(self):
        candidate = {
            "record_type": "candidate_proposition",
            "candidate_id": "fixture-c001",
            "cbit": "(DOG IS_A ANIMAL)",
            "status": "DRAFT",
            "provenance_ids": ["fixture-p001"],
        }
        envelope = {
            "record_type": "candidate_envelope",
            "envelope_version": 2,
            "candidate_id": "fixture-c001",
            "cbit": "(DOG IS_A ANIMAL)",
            "semantic": {
                "status": "ASSERTED",
                "polarity": "POSITIVE",
                "scope": "KIND",
                "quantification": "GENERIC",
            },
            "source": {"assertion_uri": None, "relation_uri": None, "weight": None, "metadata": {}},
            "truth_status": "NOT_ADJUDICATED",
        }
        self.assertEqual(
            validate_candidate_pair(candidate, envelope),
            ("DOG", "IS_A", "ANIMAL"),
        )

    def test_rejects_unregistered_predicate(self):
        candidate = {
            "record_type": "candidate_proposition",
            "candidate_id": "fixture-c002",
            "cbit": "(DOG USED_FOR WALKING)",
            "status": "DRAFT",
            "provenance_ids": [],
        }
        envelope = {
            "record_type": "candidate_envelope",
            "envelope_version": 2,
            "candidate_id": "fixture-c002",
            "cbit": "(DOG USED_FOR WALKING)",
            "semantic": {
                "status": "ASSERTED",
                "polarity": "POSITIVE",
                "scope": "KIND",
                "quantification": "GENERIC",
            },
            "source": {"assertion_uri": None, "relation_uri": None, "weight": None, "metadata": {}},
            "truth_status": "NOT_ADJUDICATED",
        }
        with self.assertRaisesRegex(CandidateCorpusValidationError, "unregistered predicate"):
            validate_candidate_pair(candidate, envelope)


if __name__ == "__main__":
    unittest.main()
