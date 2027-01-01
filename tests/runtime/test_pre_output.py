"""Tests for the universal pre-output deliberation stage."""
import unittest

from eru.runtime.pre_output import (
    OutputDisposition,
    PreOutputDeliberator,
)


class PreOutputDeliberatorTests(unittest.TestCase):
    def setUp(self):
        self.reasoner = PreOutputDeliberator()

    def review(self, **overrides):
        values = dict(
            question="What is supported?",
            draft="The supported answer is 42.",
            upstream_status="ANSWERED",
            answer_basis="A stored claim and an explicit inference rule support it.",
            incoming_act="QUESTION",
            outgoing_act="ANSWER",
            ethical_findings=("No material ethical impact identified by upstream review.",),
        )
        values.update(overrides)
        return self.reasoner.review(**values)

    def test_runs_three_distinct_stages(self):
        report = self.review()
        self.assertEqual(report.content.answerability, "UPSTREAM_RESULT_AVAILABLE")
        self.assertEqual(report.communication.format_choice, "plain_direct_response")
        self.assertEqual(report.context.incoming_act, "QUESTION")
        self.assertEqual(report.disposition, OutputDisposition.READY)

    def test_unknown_answer_is_caveated_not_promoted(self):
        report = self.review(
            upstream_status="UNKNOWN",
            draft="I don't know from the saved information.",
            answer_basis="No supporting evidence was found.",
            ethical_findings=(),
        )
        self.assertIn("does not support an unqualified definite answer.", report.content.unresolved_items[0])
        self.assertEqual(report.disposition, OutputDisposition.READY_WITH_CAVEATS)

    def test_unresolved_runtime_outcomes_are_always_caveated(self):
        for status in (
            "INFERRED_PROVISIONAL",
            "UNRESOLVED",
            "BUDGET_EXHAUSTED",
            "UNKNOWN_TASK",
            "AMBIGUOUS_TASK_REFERENCE",
            "NOT_ESTABLISHED",
            "UNVERIFIED",
            "INTEGRITY_FAILURE",
        ):
            with self.subTest(status=status):
                report = self.review(
                    upstream_status=status,
                    draft="The available result is not conclusive.",
                    answer_basis="The upstream operation reported an unresolved outcome.",
                )
                self.assertEqual(
                    report.disposition, OutputDisposition.READY_WITH_CAVEATS
                )

    def test_assertion_is_not_promoted_to_truth(self):
        report = self.review(
            question="Record this claim.",
            draft="I recorded it as user-reported evidence.",
            upstream_status="EVIDENCE_RECORDED",
            incoming_act="ASSERTION",
            outgoing_act="ACKNOWLEDGMENT",
        )
        self.assertTrue(any("does not promote it to established truth" in item
                            for item in report.context.safeguards))

    def test_missing_ethical_assessment_is_explicit(self):
        report = self.review(ethical_findings=(), ethical_review_required=True)
        self.assertFalse(report.context.ethical_findings_supplied)
        self.assertTrue(any("will not invent them" in item
                            for item in report.context.safeguards))
        self.assertEqual(report.disposition, OutputDisposition.READY_WITH_CAVEATS)

    def test_ethical_review_is_not_assumed_for_every_routine_reply(self):
        report = self.review(ethical_findings=(), ethical_review_required=False)
        self.assertEqual(report.disposition, OutputDisposition.READY)
        self.assertFalse(report.context.ethical_findings_supplied)

    def test_style_cannot_change_answer_basis_or_status(self):
        direct = self.review(style_id="dry_analytical")
        roleplay = self.review(style_id="fictional_detective")
        self.assertEqual(direct.content, roleplay.content)
        self.assertEqual(direct.context, roleplay.context)

    def test_trace_has_all_three_stages(self):
        trace = self.review().explain()
        self.assertIn("1. CONTENT", trace)
        self.assertIn("2. COMMUNICATION", trace)
        self.assertIn("3. CONTEXT", trace)

    def test_empty_draft_is_not_ready(self):
        report = self.review(draft="")
        self.assertEqual(report.disposition, OutputDisposition.NO_DRAFT)

    def test_invalid_context_inputs_are_rejected(self):
        with self.assertRaises(TypeError):
            self.review(context_considerations=["not", "a", "tuple"])


if __name__ == "__main__":
    unittest.main()
