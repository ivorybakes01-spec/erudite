from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from eru.knowledge.candidate_corpus_validator import (
    CandidateCorpusValidationError,
    parse_cbit_triple,
    validate_batch,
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

    def test_accepts_open_vocabulary_predicate(self):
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
        self.assertEqual(
            validate_candidate_pair(candidate, envelope),
            ("DOG", "USED_FOR", "WALKING"),
        )

    def test_batch_accepts_corpus_wide_provenance_references(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "knowledge"
            batch = root / "candidates" / "local-batch"
            source_dir = root / "sources" / "local-batch"
            batch.mkdir(parents=True)
            source_dir.mkdir(parents=True)

            candidate = {
                "record_type": "candidate_proposition",
                "candidate_id": "local-c001",
                "cbit": "(DOG IS_A ANIMAL)",
                "status": "DRAFT",
                "provenance_ids": ["local-p001"],
            }
            envelope = {
                "record_type": "candidate_envelope",
                "envelope_version": 2,
                "candidate_id": "local-c001",
                "cbit": "(DOG IS_A ANIMAL)",
                "semantic": {
                    "status": "ASSERTED",
                    "polarity": "POSITIVE",
                    "scope": "KIND",
                    "quantification": "GENERIC",
                },
                "source": {
                    "assertion_uri": None,
                    "relation_uri": None,
                    "weight": None,
                    "metadata": {},
                },
                "truth_status": "NOT_ADJUDICATED",
            }
            sources = [
                {"source_id": "local-s001", "title": "Local source"},
            ]
            provenance = [
                {
                    "provenance_id": "local-p001",
                    "candidate_id": "local-c001",
                    "source_id": "local-s001",
                },
                {
                    "provenance_id": "cross-p002",
                    "candidate_id": "external-c002",
                    "source_id": "local-s001",
                },
            ]
            for filename, records in (
                ("candidates.jsonl", [candidate]),
                ("candidate_envelopes.jsonl", [envelope]),
            ):
                (batch / filename).write_text(
                    "\n".join(json.dumps(record) for record in records) + "\n",
                    encoding="utf-8",
                )
            (source_dir / "sources.jsonl").write_text(
                json.dumps(sources[0]) + "\n", encoding="utf-8"
            )
            (source_dir / "provenance.jsonl").write_text(
                "\n".join(json.dumps(record) for record in provenance) + "\n",
                encoding="utf-8",
            )

            report = validate_batch(
                batch,
                corpus_candidate_ids={"local-c001", "external-c002"},
                corpus_source_ids={"local-s001"},
                corpus_provenance_ids={"local-p001", "cross-p002"},
            )
            self.assertEqual(report["candidates"], 1)
            self.assertEqual(report["provenance"], 2)

    def test_parses_multiword_predicate(self):
        self.assertEqual(
            parse_cbit_triple("(KRILL DOES EAT PHYTOPLANKTON)"),
            ("KRILL", "DOES EAT", "PHYTOPLANKTON"),
        )

    def test_accepts_multiword_open_predicate_in_core_model(self):
        candidate = {
            "record_type": "candidate_proposition",
            "candidate_id": "fixture-c003",
            "cbit": "(OVULE CAN DEVELOP_INTO SEED)",
            "status": "DRAFT",
            "provenance_ids": [],
        }
        envelope = {
            "record_type": "candidate_envelope",
            "envelope_version": 2,
            "candidate_id": "fixture-c003",
            "cbit": "(OVULE CAN DEVELOP_INTO SEED)",
            "semantic": {
                "status": "ASSERTED",
                "polarity": "POSITIVE",
                "scope": "KIND",
                "quantification": "GENERIC",
            },
            "source": {
                "assertion_uri": None,
                "relation_uri": None,
                "weight": None,
                "metadata": {},
            },
            "truth_status": "NOT_ADJUDICATED",
        }
        self.assertEqual(
            validate_candidate_pair(candidate, envelope),
            ("OVULE", "CAN DEVELOP_INTO", "SEED"),
        )


if __name__ == "__main__":
    unittest.main()
