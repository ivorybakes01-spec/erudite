import unittest
from datetime import datetime, timedelta, timezone

from eru.knowledge.core.semantic_core import (
    Argument, EvidenceOrigin, EvidenceStance, Polarity, Quantification,
    Scope, SemanticCore,
)
from eru.knowledge.causal_reasoning import (
    CausalAssessmentKind, CausalMechanism, assess_causality,
)


T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


class CausalReasoningTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.a = self.core.create_concept(label="cause event")
        self.b = self.core.create_concept(label="effect event")
        self.cause = self.core.create_triple(self.a.id, "OCCURS", self.b.id)
        self.effect = self.core.create_triple(self.b.id, "CHANGES", self.a.id)

    def temporal_evidence(self):
        first = self.core.create_evidence(
            self.cause.id, EvidenceStance.SUPPORTS, "cause observer", .9,
        )
        second = self.core.create_evidence(
            self.effect.id, EvidenceStance.SUPPORTS, "effect observer", .9,
        )
        return (str(first.id), str(second.id))

    def proposition(self, predicate="CONDITION", context=None):
        return self.core.create_proposition(
            predicate,
            (Argument("SUBJECT", self.a.id), Argument("OBJECT", self.b.id)),
            polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE, context=context,
        )

    def test_temporal_precedence_alone_is_not_causation(self):
        result = assess_causality(
            self.core, self.cause.id, self.effect.id,
            cause_observed_at=T0, effect_observed_at=T0 + timedelta(seconds=1),
            temporal_evidence_ids=self.temporal_evidence(),
        )
        self.assertEqual(result.kind, CausalAssessmentKind.TEMPORAL_PRECEDENCE_ONLY)
        self.assertFalse(result.causal_conclusion_established)
        self.assertIn("TEMPORAL_PRECEDENCE_IS_NOT_CAUSATION", result.gaps)

    def test_temporal_order_without_endpoint_evidence_is_insufficient(self):
        result = assess_causality(
            self.core, self.cause.id, self.effect.id,
            cause_observed_at=T0, effect_observed_at=T0 + timedelta(seconds=1),
        )
        self.assertEqual(result.kind, CausalAssessmentKind.INSUFFICIENT)
        self.assertIn("TEMPORAL_ORDER_REQUIRES_EVIDENCE_FOR_BOTH_ENDPOINTS", result.gaps)

    def test_temporal_evidence_must_cover_both_endpoint_propositions(self):
        first = self.core.create_evidence(
            self.cause.id, EvidenceStance.SUPPORTS, "observer one", .9,
        )
        second = self.core.create_evidence(
            self.cause.id, EvidenceStance.SUPPORTS, "observer two", .9,
        )
        result = assess_causality(
            self.core, self.cause.id, self.effect.id,
            cause_observed_at=T0, effect_observed_at=T0 + timedelta(seconds=1),
            temporal_evidence_ids=(str(first.id), str(second.id)),
        )
        self.assertEqual(result.kind, CausalAssessmentKind.INSUFFICIENT)
        self.assertIn("EFFECT_TEMPORAL_EVIDENCE_MISSING", result.gaps)

    def test_challenging_evidence_cannot_establish_temporal_endpoint(self):
        first = self.core.create_evidence(
            self.cause.id, EvidenceStance.SUPPORTS, "cause observer", .9,
        )
        second = self.core.create_evidence(
            self.effect.id, EvidenceStance.CHALLENGES, "effect reviewer", .9,
        )
        result = assess_causality(
            self.core, self.cause.id, self.effect.id,
            cause_observed_at=T0, effect_observed_at=T0 + timedelta(seconds=1),
            temporal_evidence_ids=(str(first.id), str(second.id)),
        )
        self.assertEqual(result.kind, CausalAssessmentKind.INSUFFICIENT)
        self.assertIn("TEMPORAL_EVIDENCE_MUST_SUPPORT_BOTH_ENDPOINTS", result.gaps)

    def test_effect_before_cause_is_not_relabelled_as_cause_precedence(self):
        result = assess_causality(
            self.core, self.cause.id, self.effect.id,
            cause_observed_at=T0 + timedelta(seconds=2), effect_observed_at=T0,
            temporal_evidence_ids=self.temporal_evidence(),
        )
        self.assertEqual(result.kind, CausalAssessmentKind.INSUFFICIENT)
        self.assertEqual(result.temporal_order, "EFFECT_PRECEDES_CAUSE")

    def test_equal_timestamps_do_not_establish_order(self):
        result = assess_causality(
            self.core, self.cause.id, self.effect.id,
            cause_observed_at=T0, effect_observed_at=T0,
            temporal_evidence_ids=self.temporal_evidence(),
        )
        self.assertEqual(result.kind, CausalAssessmentKind.INSUFFICIENT)
        self.assertIn("TEMPORAL_RESOLUTION_DOES_NOT_ESTABLISH_ORDER", result.gaps)

    def test_naive_timestamps_are_rejected(self):
        with self.assertRaises(ValueError):
            assess_causality(
                self.core, self.cause.id, self.effect.id,
                cause_observed_at=datetime(2026, 1, 1),
            )

    def test_cooccurrence_is_not_causation(self):
        p1, p2 = self.proposition("OBSERVATION_A"), self.proposition("OBSERVATION_B")
        e1 = self.core.create_evidence(p1.id, EvidenceStance.SUPPORTS, "sensor A", .9)
        e2 = self.core.create_evidence(p2.id, EvidenceStance.SUPPORTS, "sensor B", .9)
        result = assess_causality(
            self.core, self.cause.id, self.effect.id,
            co_observation_evidence_ids=(str(e1.id), str(e2.id)),
        )
        self.assertEqual(result.kind, CausalAssessmentKind.CO_OCCURRENCE_ONLY)
        self.assertIn("CO_OCCURRENCE_DOES_NOT_ESTABLISH_CAUSATION", result.gaps)

    def test_cooccurrence_requires_two_active_evidence_records(self):
        p = self.proposition()
        evidence = self.core.create_evidence(p.id, EvidenceStance.SUPPORTS, "sensor", .9)
        result = assess_causality(
            self.core, self.cause.id, self.effect.id,
            co_observation_evidence_ids=(str(evidence.id),),
        )
        self.assertEqual(result.kind, CausalAssessmentKind.INSUFFICIENT)
        self.assertIn("CO_OCCURRENCE_REQUIRES_AT_LEAST_TWO_EVIDENCE_RECORDS", result.gaps)

    def test_reported_causal_attribution_remains_a_report(self):
        claim = self.core.create_proposition(
            "CAUSES",
            (Argument("CAUSE", self.cause.id), Argument("EFFECT", self.effect.id)),
            polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        evidence = self.core.create_evidence(
            claim.id, EvidenceStance.SUPPORTS, "witness", .8,
            origin=EvidenceOrigin.TESTIMONY,
        )
        before = self.core.to_dict()
        result = assess_causality(
            self.core, self.cause.id, self.effect.id, reported_claim_id=claim.id,
        )
        self.assertEqual(result.kind, CausalAssessmentKind.REPORTED_ATTRIBUTION)
        self.assertIn(str(evidence.id), result.evidence_ids)
        self.assertFalse(result.causal_conclusion_established)
        self.assertEqual(self.core.to_dict(), before)

    def test_challenged_report_is_not_presented_as_supporting_attribution(self):
        claim = self.core.create_proposition(
            "CAUSES",
            (Argument("CAUSE", self.cause.id), Argument("EFFECT", self.effect.id)),
            polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        self.core.create_evidence(
            claim.id, EvidenceStance.CHALLENGES, "reviewer", .9,
        )
        result = assess_causality(
            self.core, self.cause.id, self.effect.id, reported_claim_id=claim.id,
        )
        self.assertEqual(result.kind, CausalAssessmentKind.INSUFFICIENT)
        self.assertIn("REPORTED_CAUSAL_CLAIM_HAS_NO_ACTIVE_SUPPORTING_EVIDENCE", result.gaps)

    def test_reported_claim_must_reference_both_endpoints(self):
        unrelated = self.proposition("CAUSES")
        self.core.create_evidence(unrelated.id, EvidenceStance.SUPPORTS, "witness", .8)
        with self.assertRaisesRegex(ValueError, "both causal endpoints"):
            assess_causality(
                self.core, self.cause.id, self.effect.id,
                reported_claim_id=unrelated.id,
            )

    def test_mechanism_requires_supported_active_premises(self):
        premise = self.proposition("MECHANISM_CONDITION")
        mechanism = CausalMechanism(
            "M1", self.cause.id, self.effect.id, "RULE-1",
            "explicit mechanism", (premise.id,), "reviewer", "reviewed model",
        )
        result = assess_causality(self.core, self.cause.id, self.effect.id, mechanism=mechanism)
        self.assertEqual(result.kind, CausalAssessmentKind.INSUFFICIENT)
        self.assertTrue(any("MECHANISM_PREMISE_NOT_SUPPORTED" in gap for gap in result.gaps))

    def test_causal_endpoint_cannot_be_its_own_mechanism_premise(self):
        with self.assertRaisesRegex(ValueError, "cannot be their own"):
            CausalMechanism(
                "M-CYCLE", self.cause.id, self.effect.id, "RULE",
                "circular premise", (self.cause.id,), "reviewer", "reviewed",
            )

    def test_supported_mechanism_is_candidate_not_established_fact(self):
        premise = self.proposition("MECHANISM_CONDITION")
        evidence = self.core.create_evidence(
            premise.id, EvidenceStance.SUPPORTS, "instrument", .95,
            origin=EvidenceOrigin.OBSERVATION,
        )
        mechanism = CausalMechanism(
            "M2", self.cause.id, self.effect.id, "RULE-2",
            "reviewed mechanism", (premise.id,), "reviewer", "validated in scope",
        )
        before = self.core.to_dict()
        result = assess_causality(self.core, self.cause.id, self.effect.id, mechanism=mechanism)
        self.assertEqual(result.kind, CausalAssessmentKind.MECHANISM_BACKED_CANDIDATE)
        self.assertEqual(result.mechanism_id, "M2")
        self.assertIn(str(evidence.id), result.evidence_ids)
        self.assertFalse(result.causal_conclusion_established)
        self.assertEqual(self.core.to_dict(), before)

    def test_mechanism_context_mismatch_blocks_candidate(self):
        cause = self.core.create_proposition(
            "CAUSE", (Argument("SUBJECT", self.a.id), Argument("OBJECT", self.b.id)),
            polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE, context="ROOM_A",
        )
        effect = self.core.create_proposition(
            "EFFECT", (Argument("SUBJECT", self.a.id), Argument("OBJECT", self.b.id)),
            polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE, context="ROOM_A",
        )
        premise = self.core.create_proposition(
            "CONDITION", (Argument("SUBJECT", self.a.id), Argument("OBJECT", self.b.id)),
            polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE, context="ROOM_A",
        )
        self.core.create_evidence(premise.id, EvidenceStance.SUPPORTS, "sensor", .9)
        mechanism = CausalMechanism(
            "M3", cause.id, effect.id, "RULE-3", "mechanism",
            (premise.id,), "reviewer", "reviewed", context="ROOM_B",
        )
        result = assess_causality(self.core, cause.id, effect.id, mechanism=mechanism)
        self.assertNotEqual(result.kind, CausalAssessmentKind.MECHANISM_BACKED_CANDIDATE)
        self.assertIn("MECHANISM_CONTEXT_DOES_NOT_MATCH_BOTH_ENDPOINTS", result.gaps)

    def test_alternative_causes_are_retained(self):
        alternative = self.proposition("ALTERNATIVE")
        result = assess_causality(
            self.core, self.cause.id, self.effect.id,
            alternative_cause_ids=(alternative.id,),
        )
        self.assertEqual(result.alternative_cause_ids, (alternative.id,))

    def test_inactive_cooccurrence_evidence_is_rejected(self):
        p1, p2 = self.proposition("A"), self.proposition("B")
        e1 = self.core.create_evidence(p1.id, EvidenceStance.SUPPORTS, "s1", .9)
        e2 = self.core.create_evidence(p2.id, EvidenceStance.SUPPORTS, "s2", .9)
        self.core.retract_evidence(e1.id, actor="test", reason="invalid")
        with self.assertRaisesRegex(ValueError, "inactive evidence"):
            assess_causality(
                self.core, self.cause.id, self.effect.id,
                co_observation_evidence_ids=(str(e1.id), str(e2.id)),
            )

    def test_unknown_endpoints_are_rejected(self):
        with self.assertRaises(KeyError):
            assess_causality(self.core, "missing", self.effect.id)


if __name__ == "__main__":
    unittest.main()
