from __future__ import annotations

import unittest

from eru.translation.elr import ELRDocument, SourceSpan, validate_document


def sample_document():
    return {
        "schema_version": "0.6.0",
        "document_id": "doc-1",
        "source": {"original_text": "Hello.", "language": "en"},
        "paragraphs": [{
            "paragraph_id": "p-1",
            "source_span": {"start": 0, "end": 6,
                            "coordinate_system": "UNICODE_CODE_POINTS"},
            "sentence_ids": ["s-1"],
        }],
        "document_blocks": [{
            "block_id": "b-1", "block_type": "PARAGRAPH",
            "parent_block_id": None, "order": 0,
            "source_span": {"start": 0, "end": 6,
                            "coordinate_system": "UNICODE_CODE_POINTS"},
            "paragraph_id": "p-1",
        }],
        "sentences": [{"sentence_id": "s-1", "source_span": {
            "start": 0, "end": 6, "coordinate_system": "UNICODE_CODE_POINTS"},
            "interpretations": [], "analysis_status": "COMPLETE"}],
        "document_relationships": [],
        "analyzer_metadata": [],
        "future_extension": {"preserve": True},
    }


class ELRDocumentTests(unittest.TestCase):
    def test_json_round_trip_preserves_unknown_fields(self):
        document = ELRDocument.from_dict(sample_document())
        restored = ELRDocument.from_json(document.to_json()).to_dict()
        self.assertEqual(restored, sample_document())
        self.assertEqual(restored["future_extension"], {"preserve": True})

    def test_document_accessors(self):
        document = ELRDocument.from_dict(sample_document())
        self.assertEqual(document.document_id, "doc-1")
        self.assertEqual(document.original_text, "Hello.")
        self.assertEqual(document.language, "en")
        self.assertEqual([s["sentence_id"] for s in document.sentences], ["s-1"])

    def test_source_span_is_half_open_and_validated(self):
        self.assertEqual(SourceSpan(2, 5).to_dict(), {
            "start": 2, "end": 5, "coordinate_system": "UNICODE_CODE_POINTS"})
        with self.assertRaises(ValueError):
            SourceSpan(5, 2)


    def test_source_span_rejects_non_integer_offsets(self):
        with self.assertRaises(ValueError):
            SourceSpan(1.5, 3)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            SourceSpan(False, 3)  # type: ignore[arg-type]

    def test_document_validator_checks_span_bounds_and_coordinate_system(self):
        data = sample_document()
        data["sentences"][0]["source_span"]["end"] = 99
        data["paragraphs"][0]["source_span"]["coordinate_system"] = "bytes"
        codes = {item.code for item in validate_document(data)}
        self.assertIn("SOURCE_SPAN_BOUNDS", codes)
        self.assertIn("SOURCE_SPAN_COORDINATES", codes)

    def test_document_validator_checks_known_block_containment(self):
        data = sample_document()
        data["document_blocks"].extend([
            {
                "block_id": "b-2", "block_type": "LIST",
                "parent_block_id": None, "order": 1,
                "source_span": {
                    "start": 0, "end": 6,
                    "coordinate_system": "UNICODE_CODE_POINTS",
                },
            },
            {
                "block_id": "b-3", "block_type": "HEADING",
                "parent_block_id": "b-2", "order": 0,
                "source_span": {
                    "start": 0, "end": 6,
                    "coordinate_system": "UNICODE_CODE_POINTS",
                },
            },
        ])
        codes = {item.code for item in validate_document(data)}
        self.assertIn("INVALID_BLOCK_CONTAINMENT", codes)

    def test_valid_document_has_no_document_level_issues(self):
        self.assertEqual(validate_document(sample_document()), [])

    def test_sentence_must_belong_to_exactly_one_paragraph(self):
        data = sample_document()
        data["paragraphs"][0]["sentence_ids"] = []
        issues = validate_document(data)
        self.assertIn("PARAGRAPH_COVERAGE", {item.code for item in issues})

    def test_document_blocks_must_cover_paragraphs(self):
        data = sample_document()
        data["document_blocks"] = []
        issues = validate_document(data)
        self.assertIn("PARAGRAPH_BLOCK_COVERAGE", {item.code for item in issues})

    def test_document_block_hierarchy_must_be_acyclic(self):
        data = sample_document()
        data["document_blocks"].append({
            "block_id": "b-2", "block_type": "LIST",
            "parent_block_id": "b-1", "order": 0,
            "source_span": {"start": 0, "end": 6,
                            "coordinate_system": "UNICODE_CODE_POINTS"},
        })
        data["document_blocks"][0]["parent_block_id"] = "b-2"
        issues = validate_document(data)
        self.assertIn("BLOCK_CYCLE", {item.code for item in issues})


if __name__ == "__main__":
    unittest.main()
