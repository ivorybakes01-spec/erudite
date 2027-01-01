from __future__ import annotations

import unittest

from eru.knowledge.core.reference_resolution import (
    AssessmentStatus, CandidateOrigin, EpistemicStatus, EvidenceDirection,
    EvidenceKind, ReferenceResolutionLedger,
)


class ReferenceResolutionLedgerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ledger = ReferenceResolutionLedger()
        self.event = self.ledger.record_event(
            "conversation-1", "it", "speaker-a", anchor="turn-2:token-4",
            context_id="chat-1", addressee_ids=("speaker-b",),
        )
        self.mention_a = self.ledger.record_mention(
            self.event.id, "the red folder", CandidateOrigin.DISCOURSE_MENTION,
            anchor="turn-1:tokens-2-4", context_id="chat-1",
        )
        self.candidate_a = self.ledger.record_candidate(
            self.event.id, "red folder mentioned earlier",
            CandidateOrigin.DISCOURSE_MENTION, mention_id=self.mention_a.id,
        )
        self.candidate_b = self.ledger.record_candidate(
            self.event.id, "blue notebook in scene", CandidateOrigin.PHYSICAL_SCENE,
        )

    def evidence(self, candidate_id: str, direction: EvidenceDirection):
        return self.ledger.record_evidence(
            self.event.id, candidate_id, direction, EvidenceKind.SEMANTIC_COMPATIBILITY,
            EpistemicStatus.INFERRED, "description fits the expression",
            source_anchor="turn-2:tokens-1-4",
        )

    def test_ambiguous_assessment_preserves_multiple_candidates(self) -> None:
        support = self.evidence(self.candidate_a.id, EvidenceDirection.SUPPORTS)
        weaken = self.evidence(self.candidate_b.id, EvidenceDirection.WEAKENS)
        assessment = self.ledger.assess(
            self.event.id, AssessmentStatus.AMBIGUOUS,
            candidate_ids=(self.candidate_a.id, self.candidate_b.id),
            rationale="available evidence does not distinguish conclusively",
            evidence_ids=(support.id, weaken.id),
        )
        self.assertEqual(assessment.status, AssessmentStatus.AMBIGUOUS)
        self.assertEqual(len(assessment.candidate_ids), 2)
        self.assertEqual(self.ledger.evidence[1].direction, EvidenceDirection.WEAKENS)

    def test_selection_requires_same_event_supporting_evidence(self) -> None:
        with self.assertRaisesRegex(ValueError, "supporting evidence"):
            self.ledger.assess(
                self.event.id, AssessmentStatus.PROVISIONAL,
                candidate_ids=(self.candidate_a.id,), selected_candidate_id=self.candidate_a.id,
                rationale="unsupported selection",
            )
        support = self.evidence(self.candidate_a.id, EvidenceDirection.SUPPORTS)
        selected = self.ledger.assess(
            self.event.id, AssessmentStatus.PROVISIONAL,
            candidate_ids=(self.candidate_a.id,), selected_candidate_id=self.candidate_a.id,
            rationale="provisional candidate", evidence_ids=(support.id,),
        )
        self.assertEqual(selected.selected_candidate_id, self.candidate_a.id)

    def test_cross_event_candidate_and_mention_links_are_rejected(self) -> None:
        other = self.ledger.record_event("conversation-2", "they", "speaker-b", anchor="turn-1")
        with self.assertRaisesRegex(ValueError, "same reference event"):
            self.ledger.record_candidate(
                other.id, "foreign mention", CandidateOrigin.DISCOURSE_MENTION,
                mention_id=self.mention_a.id,
            )
        with self.assertRaisesRegex(ValueError, "same reference event"):
            self.ledger.record_evidence(
                other.id, self.candidate_a.id, EvidenceDirection.SUPPORTS,
                EvidenceKind.OTHER, EpistemicStatus.OBSERVED, "foreign",
                source_anchor="turn-1",
            )

    def test_perspectives_are_participant_attributed(self) -> None:
        perspective = self.ledger.record_perspective(
            self.event.id, "speaker-b", "speaker thinks it is the folder",
            source_anchor="turn-3", epistemic_status=EpistemicStatus.REPORTED,
            candidate_id=self.candidate_a.id,
        )
        self.assertEqual(perspective.participant_id, "speaker-b")
        self.assertEqual(perspective.epistemic_status, EpistemicStatus.REPORTED)

    def test_revision_is_append_only_and_round_trips(self) -> None:
        support = self.evidence(self.candidate_a.id, EvidenceDirection.SUPPORTS)
        first = self.ledger.assess(
            self.event.id, AssessmentStatus.AMBIGUOUS,
            candidate_ids=(self.candidate_a.id, self.candidate_b.id),
            rationale="two candidates", evidence_ids=(support.id,),
        )
        clarification = self.ledger.record_evidence(
            self.event.id, self.candidate_a.id, EvidenceDirection.SUPPORTS,
            EvidenceKind.EXPLICIT_CLARIFICATION, EpistemicStatus.REPORTED,
            "speaker explicitly identifies the folder", source_anchor="turn-4",
            participant_id="speaker-a",
        )
        second, revision = self.ledger.revise(
            first.id, AssessmentStatus.CONFIRMED_BY_CONTEXT,
            candidate_ids=(self.candidate_a.id,), selected_candidate_id=self.candidate_a.id,
            rationale="explicit clarification supports the folder",
            evidence_ids=(clarification.id,), reason="speaker clarification",
        )
        self.assertEqual(first.status, AssessmentStatus.AMBIGUOUS)
        self.assertEqual(second.version, 2)
        self.assertEqual(second.created_from_revision_id, revision.id)
        restored = ReferenceResolutionLedger.from_dict(self.ledger.to_dict())
        self.assertEqual(restored.to_dict(), self.ledger.to_dict())

    def test_invalid_status_shapes_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "at least two"):
            self.ledger.assess(
                self.event.id, AssessmentStatus.AMBIGUOUS,
                candidate_ids=(self.candidate_a.id,), rationale="not ambiguous",
            )
        with self.assertRaisesRegex(ValueError, "selected candidate"):
            self.ledger.assess(
                self.event.id, AssessmentStatus.UNRESOLVED,
                candidate_ids=(self.candidate_a.id,), selected_candidate_id=self.candidate_a.id,
                rationale="invalid status",
            )

    def test_restore_rejects_dangling_and_duplicate_ids(self) -> None:
        snapshot = self.ledger.to_dict()
        broken = dict(snapshot)
        broken["candidates"] = [dict(snapshot["candidates"][0], event_id="missing")]
        with self.assertRaisesRegex(ValueError, "unknown event"):
            ReferenceResolutionLedger.from_dict(broken)
        duplicate = dict(snapshot)
        duplicate["events"] = [snapshot["events"][0], snapshot["events"][0]]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            ReferenceResolutionLedger.from_dict(duplicate)

    def test_assessment_rejects_cross_event_evidence(self) -> None:
        other = self.ledger.record_event("conversation-2", "this", "speaker-b", anchor="turn-9")
        foreign = self.ledger.record_candidate(other.id, "foreign", CandidateOrigin.OTHER)
        foreign_evidence = self.ledger.record_evidence(
            other.id, foreign.id, EvidenceDirection.SUPPORTS, EvidenceKind.OTHER,
            EpistemicStatus.OBSERVED, "foreign evidence", source_anchor="turn-9",
        )
        with self.assertRaisesRegex(ValueError, "same reference event"):
            self.ledger.assess(
                self.event.id, AssessmentStatus.UNRESOLVED,
                candidate_ids=(self.candidate_a.id,), rationale="cross event",
                evidence_ids=(foreign_evidence.id,),
            )


if __name__ == "__main__":
    unittest.main()
