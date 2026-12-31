from __future__ import annotations

import unittest

from eru.dev import DeveloperInterface
from eru.knowledge.core.learning import (
    LearningAnswerDisposition,
    LearningCoordinator,
    LearningDisposition,
)
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
)


class LearningCoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.interface = DeveloperInterface()
        self.core = self.interface.workspace.reasoner.core
        self.learning = LearningCoordinator(self.interface)

    def _property(self, subject, predicate, *, polarity=Polarity.POSITIVE):
        proposition = self.core.create_proposition(
            predicate,
            (Argument("SUBJECT", subject.id),),
            polarity=polarity,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
            context="materials-lab",
        )
        evidence = self.core.create_evidence(
            proposition.id,
            EvidenceStance.SUPPORTS,
            f"{subject.label}:{predicate}:{polarity.value}",
            1.0,
        )
        return proposition, evidence

    def _sample(self, label, *, conductive=Polarity.POSITIVE, include_conductivity=True):
        subject = self.core.create_concept(label=label)
        self._property(subject, "METALLIC")
        if include_conductivity:
            self._property(subject, "CONDUCTIVE", polarity=conductive)
        return subject

    def test_review_discovers_candidates_and_asks_about_missing_properties(self):
        self._sample("metal-a")
        self._sample("metal-b")
        unknown = self._sample("metal-unknown", include_conductivity=False)

        report = self.learning.review()

        candidate = next(
            item for item in report.candidate_reviews
            if item.pattern.antecedent.predicate == "metallic"
            and item.pattern.consequent.predicate == "conductive"
            and item.pattern.expected_polarity is Polarity.POSITIVE
        )
        self.assertEqual(candidate.disposition, LearningDisposition.DISCOVERY_ONLY)
        self.assertEqual(candidate.validation.match_count, 0)
        self.assertEqual(len(report.questions), 1)
        question = report.questions[0]
        self.assertEqual(question.subject_id, unknown.id)
        self.assertEqual(question.predicate, "conductive")
        self.assertEqual(question.scope, Scope.KIND)
        self.assertEqual(question.quantification, Quantification.GENERIC)
        self.assertEqual(question.context, "materials-lab")
        self.assertEqual(question.proposition_shape, "UNARY_PROPERTY_QUERY")
        self.assertEqual(question.arguments, (Argument("SUBJECT", unknown.id),))
        self.assertIn("truth is unknown", question.reason)


    def test_existing_ungrounded_consequent_is_reported_as_missing_evidence(self):
        self._sample("metal-a")
        self._sample("metal-b")
        incomplete = self.core.create_concept(label="metal-unverified")
        self._property(incomplete, "METALLIC")
        ungrounded = self.core.create_proposition(
            "CONDUCTIVE",
            (Argument("SUBJECT", incomplete.id),),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
            context="materials-lab",
        )

        report = self.learning.review()
        question = next(
            item for item in report.questions if item.subject_id == incomplete.id
        )

        self.assertEqual(question.predicate, "conductive")
        self.assertEqual(question.existing_proposition_ids, (str(ungrounded.id),))
        self.assertIn("exists without evidence", question.reason)


    def test_retracted_consequent_evidence_does_not_block_a_question(self):
        self._sample("metal-a")
        self._sample("metal-b")
        subject = self.core.create_concept(label="metal-retracted")
        self._property(subject, "METALLIC")
        proposition, evidence = self._property(subject, "CONDUCTIVE")
        self.core.retract_evidence(
            evidence.id, actor="reviewer", reason="measurement was withdrawn"
        )

        report = self.learning.review()
        question = next(
            item for item in report.questions if item.subject_id == subject.id
        )

        self.assertEqual(question.existing_proposition_ids, (str(proposition.id),))
        self.assertIn("exists without evidence", question.reason)

    def test_explicit_counterexample_challenges_candidate_not_silently_ignored(self):
        self._sample("metal-a")
        self._sample("metal-b")
        exception = self._sample(
            "metal-exception", conductive=Polarity.NEGATIVE
        )

        report = self.learning.review()
        candidate = next(
            item for item in report.candidate_reviews
            if item.pattern.antecedent.predicate == "metallic"
            and item.pattern.consequent.predicate == "conductive"
            and item.pattern.expected_polarity is Polarity.POSITIVE
        )

        self.assertEqual(candidate.disposition, LearningDisposition.CHALLENGED)
        self.assertEqual(candidate.pattern.independent_challenge_count, 1)
        self.assertEqual(candidate.validation.mismatch_count, 0)
        self.assertEqual(report.questions, ())
        self.assertTrue(any(
            item == str(exception.id)
            for item in candidate.pattern.challenging_subject_ids
        ))

    def test_held_out_matches_are_reported_as_replication_not_proof(self):
        self._sample("discovery-a")
        self._sample("discovery-b")
        discovery = self.learning.discover()
        held_out_a = self._sample("held-out-a")
        held_out_b = self._sample("held-out-b")

        report = self.learning.review(
            discovery=discovery, minimum_validation_examples=2
        )
        candidate = next(
            item for item in report.candidate_reviews
            if item.pattern.antecedent.predicate == "metallic"
            and item.pattern.consequent.predicate == "conductive"
            and item.pattern.expected_polarity is Polarity.POSITIVE
        )

        self.assertEqual(candidate.disposition, LearningDisposition.REPLICATED)
        self.assertEqual(candidate.validation.match_count, 2)
        self.assertEqual(candidate.validation.mismatch_count, 0)
        validated_subjects = {case.subject_id for case in candidate.validation.cases}
        self.assertEqual(validated_subjects, {held_out_a.id, held_out_b.id})
        self.assertIn("not a universal rule", candidate.explanation)

    def test_review_does_not_adjudicate_or_activate_rules(self):
        self._sample("metal-a")
        self._sample("metal-b")
        before = self.interface.rules()

        report = self.learning.review()

        hypothesis = report.candidate_reviews[0].pattern.hypotheses[0]
        self.assertEqual(
            self.interface.workspace.hypotheses.get(hypothesis.id).status.value,
            "SUPPORTED",
        )
        self.assertEqual(self.interface.rules(), before)

    def test_questions_preserve_context_and_do_not_hide_explicit_negative(self):
        self._sample("metal-a")
        self._sample("metal-b")
        negative = self._sample("metal-negative", conductive=Polarity.NEGATIVE)
        unknown = self._sample("metal-unknown", include_conductivity=False)

        report = self.learning.review()
        asked_subjects = {item.subject_id for item in report.questions}

        self.assertEqual(asked_subjects, {unknown.id})
        self.assertNotIn(negative.id, asked_subjects)
        self.assertTrue(all(item.context == "materials-lab" for item in report.questions))

    def test_review_is_deterministic_in_candidate_and_question_order(self):
        self._sample("metal-b")
        self._sample("metal-a")
        self._sample("metal-unknown", include_conductivity=False)

        first = self.learning.review()
        second = self.learning.review()

        self.assertEqual(
            [(item.pattern.antecedent.predicate,
              item.pattern.consequent.predicate,
              item.pattern.expected_polarity,
              item.disposition) for item in first.candidate_reviews],
            [(item.pattern.antecedent.predicate,
              item.pattern.consequent.predicate,
              item.pattern.expected_polarity,
              item.disposition) for item in second.candidate_reviews],
        )
        self.assertEqual(first.questions, second.questions)


    def _unanswered_question(self):
        self._sample("metal-a")
        self._sample("metal-b")
        unknown = self._sample("metal-unknown", include_conductivity=False)
        report = self.learning.review()
        question = next(
            item for item in report.questions if item.subject_id == unknown.id
            and item.predicate == "conductive"
            and item.expected_polarity is Polarity.POSITIVE
        )
        return unknown, question

    def test_answer_resolution_links_matching_evidence_without_confirmation(self):
        subject, question = self._unanswered_question()
        proposition, evidence = self._property(subject, "CONDUCTIVE")

        resolution = self.learning.resolve_question(question, proposition.id)

        self.assertEqual(resolution.disposition, LearningAnswerDisposition.MATCH)
        self.assertEqual(resolution.evidence_ids, (str(evidence.id),))
        self.assertEqual(resolution.expected_polarity, Polarity.POSITIVE)
        self.assertEqual(resolution.observed_polarity, Polarity.POSITIVE)
        hypothesis = self.interface.workspace.hypotheses.get(question.hypothesis_id)
        self.assertEqual(hypothesis.status.value, "SUPPORTED")
        self.assertIn(
            (str(evidence.id), "SUPPORTS"),
            tuple((item.evidence_id, item.stance) for item in hypothesis.evidence),
        )
        self.assertNotEqual(hypothesis.status.value, "CONFIRMED")

    def test_answer_resolution_records_negative_exception_as_challenge(self):
        subject, question = self._unanswered_question()
        proposition, evidence = self._property(
            subject, "CONDUCTIVE", polarity=Polarity.NEGATIVE
        )

        resolution = self.learning.resolve_question(question, proposition.id)

        self.assertEqual(
            resolution.disposition, LearningAnswerDisposition.COUNTEREXAMPLE
        )
        self.assertEqual(resolution.evidence_ids, (str(evidence.id),))
        hypothesis = self.interface.workspace.hypotheses.get(question.hypothesis_id)
        self.assertEqual(hypothesis.status.value, "CHALLENGED")
        self.assertIn(
            (str(evidence.id), "CHALLENGES"),
            tuple((item.evidence_id, item.stance) for item in hypothesis.evidence),
        )

    def test_answer_resolution_rejects_wrong_subject_and_scope(self):
        subject, question = self._unanswered_question()
        other = self.core.create_concept(label="different-subject")
        wrong_subject, _ = self._property(other, "CONDUCTIVE")
        with self.assertRaises(ValueError):
            self.learning.resolve_question(question, wrong_subject.id)

        wrong_scope = self.core.create_proposition(
            "CONDUCTIVE",
            (Argument("SUBJECT", subject.id),),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.GENERIC,
            context="materials-lab",
        )
        self.core.create_evidence(
            wrong_scope.id, EvidenceStance.SUPPORTS, "sensor", 1.0
        )
        with self.assertRaises(ValueError):
            self.learning.resolve_question(question, wrong_scope.id)

    def test_answer_resolution_rejects_missing_or_conflicted_evidence(self):
        subject, question = self._unanswered_question()
        unsupported = self.core.create_proposition(
            "CONDUCTIVE",
            (Argument("SUBJECT", subject.id),),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
            context="materials-lab",
        )
        with self.assertRaises(ValueError):
            self.learning.resolve_question(question, unsupported.id)

        conflicted, _ = self._property(subject, "CONDUCTIVE")
        self.core.create_evidence(
            conflicted.id, EvidenceStance.CHALLENGES, "reviewer", 1.0
        )
        with self.assertRaises(ValueError):
            self.learning.resolve_question(question, conflicted.id)

    def test_question_rejects_retracted_antecedent_evidence(self):
        subject, question = self._unanswered_question()
        evidence_id = question.antecedent_evidence_ids[0]
        evidence = next(
            item for item in self.core.evidences()
            if str(item.id) == evidence_id
        )
        self.core.retract_evidence(
            evidence.id, actor="reviewer", reason="source withdrawn"
        )
        proposition, _ = self._property(subject, "CONDUCTIVE")
        with self.assertRaises(ValueError):
            self.learning.resolve_question(question, proposition.id)

    def test_question_rejects_hypothesis_with_different_target(self):
        from dataclasses import replace

        subject, question = self._unanswered_question()
        unrelated = self.interface.workspace.hypotheses.propose(
            "PROPERTY_ASSOCIATION",
            "unrelated-target",
            "unrelated interpretation",
            context=self.interface.workspace.hypotheses.get(
                question.hypothesis_id
            ).context,
        )
        forged = replace(question, hypothesis_id=unrelated.id)
        proposition, _ = self._property(subject, "CONDUCTIVE")
        with self.assertRaises(ValueError):
            self.learning.resolve_question(forged, proposition.id)

    def test_invalid_limits_are_rejected(self):
        with self.assertRaises(ValueError):
            self.learning.review(minimum_examples=1)
        with self.assertRaises(ValueError):
            self.learning.review(max_structural_candidates=-1)
        with self.assertRaises(ValueError):
            self.learning.review(learning_gap_limit=0)

    def test_non_developer_interface_is_rejected(self):
        with self.assertRaises(TypeError):
            LearningCoordinator(object())


if __name__ == "__main__":
    unittest.main(verbosity=2)
