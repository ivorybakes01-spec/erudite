from __future__ import annotations

import json
import unittest
from decimal import Decimal

from eru.knowledge.core.cbit_mathematical_derivation import (
    CBitMathematicalDeriver, RESULT_DATA_KIND, RESULT_PREDICATE,
)
from eru.knowledge.core.semantic_core import (
    EvidenceStance, KnowledgeStatus, PropositionAssessment, SemanticCore,
)
from eru.knowledge.core.structured_data import StructuredData


class CBitMathematicalDerivationTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.problem = self.core.create_concept(label="PROBLEM")
        self.relation = self.core.create_concept(label="TOTAL_OF_PARTS")
        self.kind = self.core.create_concept(label="APPLES")
        self.relationship = self.core.create_cbit(
            self.problem.id, "MATHEMATICAL_RELATION", self.relation.id,
            context="EXERCISE_1",
        )
        self.relationship_evidence = self.core.create_evidence(
            self.relationship.id, EvidenceStance.SUPPORTS, "test", 1.0,
        )
        self.operands = []
        self.evidence = []
        for label, amount in (("PART_A", "3"), ("PART_B", "4")):
            identity = self.core.create_concept(label=label)
            cbit = self.core.create_cbit(
                self.problem.id, "HAS_MATH_OPERAND", identity.id,
                fourth_component=self.kind.id, fourth_role="PART",
                context="EXERCISE_1",
                data=StructuredData(
                    "QUANTITY",
                    json.dumps({"value": amount, "unit": "ITEMS"}),
                ),
            )
            evidence = self.core.create_evidence(
                cbit.id, EvidenceStance.SUPPORTS, "test", 1.0,
            )
            self.operands.append(cbit)
            self.evidence.append(evidence)

    def test_result_is_a_trace_bearing_inferred_cbit_not_direct_evidence(self):
        result = CBitMathematicalDeriver(self.core).derive(self.relationship.id)
        cbit = self.core.get_cbit(result.result_cbit_id)
        self.assertIsNotNone(cbit)
        self.assertEqual(cbit.predicate, RESULT_PREDICATE)
        self.assertEqual(cbit.proposition.data.kind, RESULT_DATA_KIND)
        payload = json.loads(cbit.proposition.data.value)
        self.assertEqual(payload["result"], "7")
        self.assertEqual(payload["operation"], "ADDITION")
        self.assertEqual(len(payload["premises"]), 2)
        self.assertEqual(payload["trace"]["result"], "7")
        self.assertEqual(
            self.core.assessment_for(result.result_cbit_id),
            PropositionAssessment.INFERRED,
        )
        self.assertEqual(self.core.status_for(result.result_cbit_id), KnowledgeStatus.PROVISIONAL)
        self.assertEqual(self.core.evidence_for(result.result_cbit_id), ())
        self.assertTrue(result.verify(self.core))

    def test_derivation_links_relationship_and_every_operand(self):
        result = CBitMathematicalDeriver(self.core).derive(self.relationship.id)
        derivation = self.core.get_derivation(result.derivation_id)
        self.assertEqual(
            derivation.premises,
            (self.relationship.id, self.operands[0].id, self.operands[1].id),
        )
        self.assertIn("TOTAL_OF_PARTS", derivation.rule)
        self.assertIsNone(derivation.confidence)

    def test_repeated_derivation_is_idempotent(self):
        deriver = CBitMathematicalDeriver(self.core)
        first = deriver.derive(self.relationship.id)
        second = deriver.derive(self.relationship.id)
        self.assertEqual(first.result_cbit_id, second.result_cbit_id)
        self.assertEqual(first.derivation_id, second.derivation_id)
        self.assertEqual(len(self.core.derivations_for(first.result_cbit_id)), 1)
        self.assertEqual(
            len([c for c in self.core.cbits() if c.predicate == RESULT_PREDICATE]), 1,
        )

    def test_retracted_premise_evidence_prevents_new_derivation_and_invalidates_replay(self):
        deriver = CBitMathematicalDeriver(self.core)
        result = deriver.derive(self.relationship.id)
        self.core.retract_evidence(
            self.evidence[0].id, actor="test", reason="Test premise withdrawn.",
        )
        self.assertFalse(result.verify(self.core))
        with self.assertRaises(ValueError):
            deriver.derive(self.relationship.id)

    def test_user_contradiction_blocks_rederivation(self):
        deriver = CBitMathematicalDeriver(self.core)
        result = deriver.derive(self.relationship.id)
        self.core.set_status(
            result.result_cbit_id,
            KnowledgeStatus.CONTRADICTED,
            actor="user",
            reason="Reviewed result and rejected it.",
        )
        self.assertFalse(result.verify(self.core))
        with self.assertRaisesRegex(ValueError, "adjudicated contradicted"):
            deriver.derive(self.relationship.id)

    def test_result_is_context_scoped(self):
        result = CBitMathematicalDeriver(self.core).derive(self.relationship.id)
        cbit = self.core.get_cbit(result.result_cbit_id)
        self.assertEqual(cbit.proposition.context, "EXERCISE_1")


if __name__ == "__main__":
    unittest.main()
