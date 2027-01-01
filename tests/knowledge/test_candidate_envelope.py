from __future__ import annotations

import unittest

from eru.knowledge.candidate_envelope import CandidateEnvelope, ENVELOPE_VERSION
from eru.semantics.semantic import (
    SemanticPolarity,
    SemanticQuantification,
    SemanticScope,
)


class CandidateEnvelopeTests(unittest.TestCase):
    def test_round_trip_preserves_genericity_context_and_source_identity(self):
        envelope = CandidateEnvelope(
            cbit="(BIRD IS_A ANIMAL)",
            polarity=SemanticPolarity.POSITIVE,
            scope=SemanticScope.KIND,
            quantification=SemanticQuantification.GENERIC,
            context="ordinary biological classification",
            modality="TYPICAL",
            qualifiers={"exception_policy": "exceptions_permitted"},
            source_assertion_uri="/a/test/17",
            source_relation_uri="/r/IsA",
            source_weight=2.5,
            source_metadata={"dataset": "/d/test", "license": "cc:by-sa/4.0"},
        )
        restored = CandidateEnvelope.from_dict(envelope.to_dict())
        self.assertEqual(restored, envelope)
        self.assertEqual(envelope.to_dict()["truth_status"], "NOT_ADJUDICATED")
        self.assertEqual(envelope.to_dict()["envelope_version"], ENVELOPE_VERSION)

    def test_unresolved_semantics_are_preserved_not_defaulted(self):
        envelope = CandidateEnvelope(
            cbit="(OBJECT RELATED_TO THING)",
            polarity=SemanticPolarity.UNRESOLVED,
            scope=SemanticScope.UNRESOLVED,
            quantification=SemanticQuantification.UNRESOLVED,
        )
        restored = CandidateEnvelope.from_dict(envelope.to_dict())
        self.assertEqual(restored.scope, SemanticScope.UNRESOLVED)
        self.assertEqual(restored.quantification, SemanticQuantification.UNRESOLVED)

    def test_rejects_truth_status_promotion(self):
        record = CandidateEnvelope(
            cbit="(DOG IS_A ANIMAL)",
            polarity=SemanticPolarity.POSITIVE,
            scope=SemanticScope.KIND,
            quantification=SemanticQuantification.EVERY,
        ).to_dict()
        record["truth_status"] = "TRUE"
        with self.assertRaisesRegex(ValueError, "NOT_ADJUDICATED"):
            CandidateEnvelope.from_dict(record)

    def test_rejects_unknown_envelope_version(self):
        record = CandidateEnvelope(
            cbit="(DOG IS_A ANIMAL)",
            polarity=SemanticPolarity.POSITIVE,
            scope=SemanticScope.KIND,
            quantification=SemanticQuantification.EVERY,
        ).to_dict()
        record["envelope_version"] = 1
        with self.assertRaisesRegex(ValueError, "unsupported envelope_version"):
            CandidateEnvelope.from_dict(record)

    def test_rejects_empty_cbit(self):
        with self.assertRaisesRegex(ValueError, "non-empty"):
            CandidateEnvelope(
                cbit=" ",
                polarity=SemanticPolarity.POSITIVE,
                scope=SemanticScope.KIND,
                quantification=SemanticQuantification.EVERY,
            )


if __name__ == "__main__":
    unittest.main()
