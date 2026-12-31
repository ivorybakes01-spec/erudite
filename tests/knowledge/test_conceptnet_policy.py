from __future__ import annotations
import unittest
from eru.knowledge.conceptnet_policy import ReviewDecision, relation_policy, review_assertion

class ConceptNetPolicyTests(unittest.TestCase):
    def assertion(self, predicate="IS_A"):
        return {
            "assertion_uri": "/a/test/1", "predicate": predicate,
            "relation_uri": "/r/IsA", "start_uri": "/c/en/dog",
            "start_term": "dog", "end_uri": "/c/en/animal",
            "end_term": "animal", "weight": 3.0,
            "metadata": {"dataset": "/d/example", "sources": [{"contributor": "/s/example"}], "license": "cc:by-sa/4.0"},
        }

    def test_isa_is_eligible_with_kind_every(self):
        result = review_assertion(self.assertion())
        self.assertEqual(result["decision"], ReviewDecision.CANDIDATE_ELIGIBLE.value)
        self.assertEqual(result["eru_predicate"], "IS_A")
        self.assertEqual(result["scope"], "KIND")
        self.assertEqual(result["quantification"], "EVERY")
        self.assertEqual(result["truth_status"], "NOT_ADJUDICATED")

    def test_typical_capability_is_held(self):
        result = review_assertion(self.assertion("CAPABLE_OF"))
        self.assertEqual(result["decision"], ReviewDecision.HOLD_FOR_SCHEMA_REVIEW.value)
        self.assertIsNone(result["eru_predicate"])

    def test_typical_causation_is_held(self):
        result = review_assertion(self.assertion("CAUSES"))
        self.assertEqual(result["decision"], ReviewDecision.HOLD_FOR_SCHEMA_REVIEW.value)
        self.assertIsNone(result["eru_predicate"])

    def test_part_of_is_not_silently_inverted(self):
        result = review_assertion(self.assertion("PART_OF"))
        self.assertEqual(result["direction"], "REVIEW")
        self.assertIsNone(result["eru_predicate"])

    def test_has_a_does_not_collapse_possession_and_part_whole(self):
        self.assertIn("possession", relation_policy("HAS_A").rationale)

    def test_unknown_relation_is_held(self):
        result = review_assertion(self.assertion("SOME_NEW_RELATION"))
        self.assertEqual(result["decision"], ReviewDecision.HOLD_FOR_SCHEMA_REVIEW.value)
        self.assertIsNone(result["eru_predicate"])

    def test_missing_source_metadata_blocks_eligibility(self):
        assertion = self.assertion()
        assertion["metadata"] = {}
        result = review_assertion(assertion)
        self.assertEqual(result["decision"], ReviewDecision.HOLD_FOR_SCHEMA_REVIEW.value)
        self.assertIsNone(result["eru_predicate"])

    def test_uppercase_snake_case_relation_normalizes_correctly(self):
        self.assertEqual(relation_policy("IS_A").decision, ReviewDecision.CANDIDATE_ELIGIBLE)

    def test_source_weight_and_metadata_are_preserved(self):
        result = review_assertion(self.assertion())
        self.assertEqual(result["source_weight"], 3.0)
        self.assertEqual(result["source_metadata"]["license"], "cc:by-sa/4.0")
        self.assertEqual(result["truth_status"], "NOT_ADJUDICATED")

    def test_exact_source_relation_uri_is_preserved(self):
        result = review_assertion(self.assertion())
        self.assertEqual(result["source_relation_uri"], "/r/IsA")

if __name__ == "__main__":
    unittest.main()
