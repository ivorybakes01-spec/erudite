from __future__ import annotations

import unittest

from eru.knowledge.conceptnet_review_export import build_review_records


class FakeConceptNet:
    def lookup(self, term, *, limit, relation=None):
        rows = {
            "dog": [
                {
                    "assertion_uri": "/a/1", "predicate": "IS_A",
                    "relation_uri": "/r/IsA", "start_uri": "/c/en/dog",
                    "start_term": "dog", "end_uri": "/c/en/animal",
                    "end_term": "animal", "weight": 2.0,
                    "metadata": {"dataset": "/d/test"},
                }
            ],
            "animal": [
                {
                    "assertion_uri": "/a/1", "predicate": "IS_A",
                    "relation_uri": "/r/IsA", "start_uri": "/c/en/dog",
                    "start_term": "dog", "end_uri": "/c/en/animal",
                    "end_term": "animal", "weight": 2.0,
                    "metadata": {"dataset": "/d/test"},
                },
                {
                    "assertion_uri": "/a/2", "predicate": "RELATED_TO",
                    "relation_uri": "/r/RelatedTo", "start_uri": "/c/en/animal",
                    "start_term": "animal", "end_uri": "/c/en/living_thing",
                    "end_term": "living thing", "weight": 1.0,
                    "metadata": {"dataset": "/d/test"},
                },
            ],
        }
        return tuple(rows.get(term, [])[:limit])


class ConceptNetReviewExportTests(unittest.TestCase):
    def test_deduplicates_assertions_across_terms(self):
        records = build_review_records(FakeConceptNet(), ["dog", "animal"])
        self.assertEqual([item["assertion_uri"] for item in records], ["/a/1", "/a/2"])
        self.assertEqual(records[0]["source_relation_uri"], "/r/IsA")
        self.assertEqual(records[0]["truth_status"], "NOT_ADJUDICATED")

    def test_unknown_relations_remain_held(self):
        records = build_review_records(FakeConceptNet(), ["animal"])
        related = next(item for item in records if item["assertion_uri"] == "/a/2")
        self.assertEqual(related["decision"], "HOLD_FOR_SCHEMA_REVIEW")
        self.assertIsNone(related["eru_predicate"])

    def test_rejects_unbounded_limits(self):
        with self.assertRaisesRegex(ValueError, "between 1 and 1000"):
            build_review_records(FakeConceptNet(), ["dog"], limit_per_term=1001)

    def test_rejects_empty_terms(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            build_review_records(FakeConceptNet(), [" "])

if __name__ == "__main__":
    unittest.main()
