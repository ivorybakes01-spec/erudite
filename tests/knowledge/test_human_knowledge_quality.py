from __future__ import annotations

import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from eru.contracts.cbit import CBitInput
from eru.knowledge.core.human_knowledge import human_knowledge_sources, human_knowledge_v1
from eru.knowledge.core.human_knowledge_quality import (
    SourceReliabilityAssessment,
    SourceReliabilityLevel,
    SourceReliabilityStatus,
    HumanKnowledgeSourceReliabilityLedger,
    audit_human_knowledge,
    source_reliability_assessments,
)


class HumanKnowledgeQualityAuditTests(unittest.TestCase):
    def test_catalog_has_separate_unassessed_publication_reliability_records(self):
        report = audit_human_knowledge()
        self.assertEqual(report.entry_count, 220)
        self.assertEqual(report.source_page_count, 58)
        self.assertEqual(report.publication_count, 14)
        self.assertEqual(report.assessed_publication_count, 0)
        self.assertEqual(len(report.unassessed_publications), 14)
        self.assertTrue(report.structurally_clean, report)
        assessments = source_reliability_assessments()
        self.assertEqual(len(assessments), 13)
        self.assertTrue(all(
            item.status is SourceReliabilityStatus.UNASSESSED
            and item.level is SourceReliabilityLevel.NOT_ASSESSED
            for item in assessments
        ))
        self.assertTrue(all(
            "license permission" in item.basis.lower()
            for item in assessments
        ))

    def test_self_reference_is_flagged_for_review_not_deleted(self):
        original = human_knowledge_v1()[0]
        self_reference = replace(
            original,
            id="audit-self-reference",
            cbit=CBitInput("PERSON_A", "KNOWS", "PERSON_A", context="AUDIT:TEST"),
        )
        report = audit_human_knowledge(
            entries=(self_reference,),
            sources=human_knowledge_sources(),
        )
        findings = [item for item in report.findings if item.code == "SELF_REFERENCE"]
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].entry_ids, ("audit-self-reference",))
        self.assertEqual(findings[0].severity, "REVIEW")
        self.assertEqual(self_reference.cbit.subject, "PERSON_A")

    def test_directed_before_cycle_is_flagged_within_one_context(self):
        template = human_knowledge_v1()[0]
        first = replace(
            template,
            id="audit-before-a",
            cbit=CBitInput("EVENT_A", "BEFORE", "EVENT_B", context="AUDIT:TIME"),
        )
        second = replace(
            template,
            id="audit-before-b",
            cbit=CBitInput("EVENT_B", "BEFORE", "EVENT_A", context="AUDIT:TIME"),
        )
        report = audit_human_knowledge(
            entries=(first, second),
            sources=human_knowledge_sources(),
        )
        cycles = [item for item in report.findings if item.code == "DIRECTED_RELATION_CYCLE"]
        self.assertEqual(len(cycles), 1)
        self.assertEqual(cycles[0].relation, "BEFORE")
        self.assertEqual(set(cycles[0].entry_ids), {"audit-before-a", "audit-before-b"})

    def test_directed_relation_cycles_do_not_cross_context_boundaries(self):
        template = human_knowledge_v1()[0]
        first = replace(
            template,
            id="audit-before-context-a",
            cbit=CBitInput("EVENT_A", "BEFORE", "EVENT_B", context="AUDIT:TIME_A"),
        )
        second = replace(
            template,
            id="audit-before-context-b",
            cbit=CBitInput("EVENT_B", "BEFORE", "EVENT_A", context="AUDIT:TIME_B"),
        )
        report = audit_human_knowledge(
            entries=(first, second),
            sources=human_knowledge_sources(),
        )
        self.assertFalse(any(
            item.code == "DIRECTED_RELATION_CYCLE" for item in report.findings
        ))

    def test_reviewed_reliability_requires_scoped_evidence_and_reviewer(self):
        assessment = source_reliability_assessments()[0]
        with self.assertRaisesRegex(ValueError, "explicit scope"):
            replace(
                assessment,
                status=SourceReliabilityStatus.REVIEWED,
                level=SourceReliabilityLevel.MODERATE_CONFIDENCE_FOR_SCOPE,
            )
        reviewed = replace(
            assessment,
            status=SourceReliabilityStatus.REVIEWED,
            level=SourceReliabilityLevel.MODERATE_CONFIDENCE_FOR_SCOPE,
            scope=("INTRODUCTORY_TEXTBOOK_CONTENT",),
            basis="Reviewed for introductory definitions within the stated scope.",
            reviewed_by="HUMAN_REVIEWER_1",
            reviewed_on="2027-01-01",
            review_evidence_source_ids=(assessment.source_ids[0],),
        )
        report = audit_human_knowledge(
            entries=human_knowledge_v1(),
            sources=human_knowledge_sources(),
            assessments=(reviewed,) + source_reliability_assessments()[1:],
        )
        self.assertEqual(report.assessed_publication_count, 1)
        self.assertEqual(len(report.unassessed_publications), 13)

    def test_missing_or_orphaned_source_assessment_is_reported(self):
        assessments = source_reliability_assessments()
        missing = audit_human_knowledge(assessments=assessments[:-1])
        self.assertTrue(any(
            "missing source reliability assessment" in error
            for error in missing.catalog_errors
        ))
        orphan = replace(
            assessments[0],
            publisher="NONEXISTENT PUBLISHER",
            publication="NONEXISTENT PUBLICATION",
        )
        report = audit_human_knowledge(
            assessments=(orphan,) + assessments[1:]
        )
        self.assertTrue(any(
            "orphan source reliability assessment" in error
            for error in report.catalog_errors
        ))

    def test_source_reliability_ledger_persists_append_only_review_history(self):
        assessment = source_reliability_assessments()[0]
        reviewed = replace(
            assessment,
            status=SourceReliabilityStatus.REVIEWED,
            level=SourceReliabilityLevel.MODERATE_CONFIDENCE_FOR_SCOPE,
            scope=("INTRODUCTORY_TEXTBOOK_CONTENT",),
            basis="Reviewed for introductory definitions within the stated scope.",
            reviewed_by="HUMAN_REVIEWER_1",
            reviewed_on="2027-01-01",
            review_evidence_source_ids=(assessment.source_ids[0],),
        )
        disputed = replace(
            reviewed,
            status=SourceReliabilityStatus.DISPUTED,
            level=SourceReliabilityLevel.DISPUTED,
            basis="A later review identified a documented dispute in this scope.",
            reviewed_by="HUMAN_REVIEWER_2",
            reviewed_on="2027-01-02",
        )
        with TemporaryDirectory() as directory:
            database = Path(directory) / "knowledge.sqlite"
            ledger = HumanKnowledgeSourceReliabilityLedger(str(database))
            try:
                self.assertEqual(len(ledger.assessments()), 14)
                first_id = ledger.record_assessment(reviewed)
                second_id = ledger.record_assessment(disputed)
                self.assertNotEqual(first_id, second_id)
                self.assertEqual(len(ledger.history(
                    reviewed.publisher, reviewed.publication
                )), 2)
                latest = ledger.assessments()
                selected = next(
                    item for item in latest
                    if item.publisher == reviewed.publisher
                    and item.publication == reviewed.publication
                )
                self.assertIs(selected.status, SourceReliabilityStatus.DISPUTED)
            finally:
                ledger.close()
            reopened = HumanKnowledgeSourceReliabilityLedger(str(database))
            try:
                self.assertEqual(len(reopened.history(
                    reviewed.publisher, reviewed.publication
                )), 2)
                self.assertEqual(
                    sum(item.status is not SourceReliabilityStatus.UNASSESSED
                        for item in reopened.assessments()),
                    1,
                )
            finally:
                reopened.close()

    def test_source_reliability_ledger_rejects_partial_page_sets_and_unreviewed_writes(self):
        assessment = next(
            item for item in source_reliability_assessments()
            if len(item.source_ids) > 1
        )
        reviewed = replace(
            assessment,
            status=SourceReliabilityStatus.REVIEWED,
            level=SourceReliabilityLevel.LIMITED_SCOPE,
            scope=("HISTORICAL_CONTEXT_ONLY",),
            basis="Reviewed only for its historical context.",
            reviewed_by="HUMAN_REVIEWER_1",
            reviewed_on="2027-01-01",
            review_evidence_source_ids=(assessment.source_ids[0],),
        )
        with TemporaryDirectory() as directory:
            ledger = HumanKnowledgeSourceReliabilityLedger(
                str(Path(directory) / "knowledge.sqlite")
            )
            try:
                with self.assertRaisesRegex(ValueError, "every exact page"):
                    ledger.record_assessment(replace(
                        reviewed, source_ids=(reviewed.source_ids[0],)
                    ))
                with self.assertRaisesRegex(ValueError, "UNASSESSED"):
                    ledger.record_assessment(assessment)
            finally:
                ledger.close()

    def test_causal_feedback_is_not_assumed_to_be_an_invalid_cycle(self):
        template = human_knowledge_v1()[0]
        first = replace(
            template,
            id="audit-causes-a",
            cbit=CBitInput("EVENT_A", "CAUSES", "EVENT_B", context="AUDIT:CAUSE"),
        )
        second = replace(
            template,
            id="audit-causes-b",
            cbit=CBitInput("EVENT_B", "CAUSES", "EVENT_A", context="AUDIT:CAUSE"),
        )
        report = audit_human_knowledge(
            entries=(first, second),
            sources=human_knowledge_sources(),
        )
        self.assertFalse(any(
            item.code == "DIRECTED_RELATION_CYCLE" for item in report.findings
        ))

    def test_new_source_page_invalidates_old_publication_review_set(self):
        sources = human_knowledge_sources()
        assessments = source_reliability_assessments(sources)
        first = sources[0]
        added_page = replace(
            first,
            id="new-page-after-review",
            title="Additional page added after review",
            url="https://example.org/new-page",
            locator="New section",
        )
        report = audit_human_knowledge(
            entries=human_knowledge_v1(),
            sources=sources + (added_page,),
            assessments=assessments,
        )
        self.assertTrue(any(
            "source assessment page set does not match publication pages" in error
            for error in report.catalog_errors
        ))

    def test_reliability_is_publication_scoped_not_concept_scoped(self):
        entries = human_knowledge_v1()
        changed_concept = replace(entries[0], statement="Changed audit note only.")
        original = audit_human_knowledge(entries=entries)
        changed = audit_human_knowledge(entries=(changed_concept,) + entries[1:])
        self.assertEqual(original.unassessed_publications, changed.unassessed_publications)
        self.assertEqual(original.publication_count, changed.publication_count)
        self.assertEqual(original.assessed_publication_count, changed.assessed_publication_count)


if __name__ == "__main__":
    unittest.main(verbosity=2)
