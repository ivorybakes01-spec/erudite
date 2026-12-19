from __future__ import annotations

import unittest

from eru.dev import CBitInput, DeveloperInterface, EvidenceOrigin
from eru.knowledge.core.semantic_core import (
    EvidenceStance,
    KnowledgeStatus,
    PropositionAssessment,
    SemanticCore,
)


class KnowledgeUnderstandingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api = DeveloperInterface()

    def test_evidence_origin_is_explicit_and_survives_snapshot_restore(self) -> None:
        cbit, observed = self.api.assert_cbit(
            CBitInput("MIRA", "SEES", "COMET"),
            source="camera-3",
            confidence=0.7,
            origin=EvidenceOrigin.OBSERVATION,
        )
        told = self.api.add_evidence(
            cbit.id,
            EvidenceStance.SUPPORTS,
            "NIKO",
            0.6,
            origin=EvidenceOrigin.TESTIMONY,
            content="Niko reported the sighting.",
        )

        restored = DeveloperInterface.restore(self.api.snapshot())

        restored_evidence = restored.inspect(cbit.id).evidence
        self.assertEqual(
            tuple(item.origin for item in restored_evidence),
            (EvidenceOrigin.OBSERVATION, EvidenceOrigin.TESTIMONY),
        )
        self.assertEqual(tuple(item.id for item in restored_evidence), (observed.id, told.id))

    def test_old_snapshots_default_evidence_origin_to_unspecified(self) -> None:
        _, evidence = self.api.assert_cbit(
            CBitInput("MIRA", "HAS", "MAP"), source="legacy"
        )
        snapshot = self.api.workspace.reasoner.core.to_dict()
        snapshot["format_version"] = 3
        evidence_record = next(
            item for item in snapshot["evidence"]
            if item["id"] == str(evidence.id)
        )
        evidence_record.pop("origin")

        restored = SemanticCore.from_dict(snapshot)

        self.assertEqual(
            restored.evidence_for(evidence.proposition_id)[0].origin,
            EvidenceOrigin.UNSPECIFIED,
        )

    def test_belief_attitude_does_not_assert_the_embedded_proposition(self) -> None:
        target = self.api.observe(
            CBitInput("COMET", "IS", "INHABITED")
        ).cbit

        belief, evidence = self.api.record_belief(
            "MIRA",
            target.id,
            source="MIRA",
            confidence=0.8,
            origin=EvidenceOrigin.TESTIMONY,
            context="STORY_1",
        )

        self.assertEqual(belief.predicate, "BELIEVES")
        self.assertEqual(belief.referent_for_role("OBJECT"), target.id)
        self.assertEqual(self.api.inspect(belief.id).assessment, PropositionAssessment.SUPPORTED)
        self.assertEqual(self.api.inspect(belief.id).knowledge_status, KnowledgeStatus.UNKNOWN)
        self.assertEqual(self.api.inspect(target.id).assessment, PropositionAssessment.UNKNOWN)
        self.assertEqual(evidence.origin, EvidenceOrigin.TESTIMONY)

    def test_inventions_remain_candidates_separate_from_world_knowledge(self) -> None:
        before = len(self.api.workspace.reasoner.core.propositions())

        invention = self.api.record_invention(
            "LUMEN_ENGINE",
            "A fictional engine powered by stored moonlight.",
            context="STORY_1",
        )

        self.assertEqual(invention.target_kind, "INVENTION")
        self.assertEqual(invention.status.value, "CANDIDATE")
        self.assertEqual(len(self.api.workspace.reasoner.core.propositions()), before)
        restored = DeveloperInterface.restore(self.api.snapshot())
        self.assertEqual(restored.workspace.hypotheses.get(invention.id), invention)

    def test_evidence_summary_preserves_source_observations_without_probability_sum(self) -> None:
        cbit, _ = self.api.assert_cbit(
            CBitInput("MIRA", "OWNS", "BOAT"),
            source="register",
            confidence=0.8,
            origin=EvidenceOrigin.DOCUMENT,
        )
        self.api.add_evidence(
            cbit.id,
            EvidenceStance.SUPPORTS,
            "witness",
            0.7,
            origin=EvidenceOrigin.TESTIMONY,
        )

        summary = self.api.evidence_summary()
        item = next(result for result in summary if result.proposition_id == cbit.id)

        self.assertEqual(item.supporting_sources, ("register", "witness"))
        self.assertEqual(item.confidence_observations, (0.8, 0.7))
        self.assertFalse(item.uncertain)
        self.assertFalse(hasattr(item, "net_confidence"))


if __name__ == "__main__":
    unittest.main()
