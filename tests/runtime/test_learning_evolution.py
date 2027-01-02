from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import tempfile
import unittest
from pathlib import Path

from eru.dev import DeveloperInterface
from eru.knowledge.core.semantic_core import (
    Argument, EvidenceStance, Polarity, Quantification, Scope,
)
from eru.knowledge.situation_model import SituationSnapshot
from eru.runtime.continuous_learning import ContinuousLearningCoordinator


class LearningEvolutionEngineTests(unittest.TestCase):
    def setUp(self):
        self.interface = DeveloperInterface()
        self.core = self.interface.workspace.reasoner.core
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "evolution.sqlite"
        self.learning = ContinuousLearningCoordinator(self.interface, self.path)
        self.copper = self.core.create_concept(label="copper")
        self.iron = self.core.create_concept(label="iron")
        self.object = self.core.create_concept(label="material")
        self.p1, self.e1 = self.supported(self.copper, "CONDUCTIVE", "lab-A")
        self.p2, self.e2 = self.supported(self.copper, "MALLEABLE", "lab-A")
        self.p3, self.e3 = self.supported(self.iron, "CONDUCTIVE", "lab-A")

    def tearDown(self):
        self.learning.close()
        self.temp.cleanup()

    def supported(self, subject, predicate, source, context="materials"):
        proposition = self.core.create_proposition(
            predicate,
            (Argument("SUBJECT", subject.id),),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
            context=context,
        )
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, source, 0.9
        )
        return proposition, evidence

    def test_experience_requires_exact_active_supporting_evidence(self):
        record = self.learning.evolution.record_experience(
            "EXP-1", "materials", (self.p1.id, self.p2.id),
            (self.e1.id, self.e2.id), source="lab-A", outcome="confirmed",
        )
        self.assertEqual(record.event_id, "EXP-1")
        self.assertEqual(len(self.learning.evolution.experiences()), 1)
        with self.assertRaises(ValueError):
            self.learning.evolution.record_experience(
                "EXP-2", "materials", (self.p1.id,), (self.e2.id,),
                source="lab-A",
            )
        self.core.retract_evidence(self.e1.id, actor="reviewer", reason="withdrawn")
        with self.assertRaises(ValueError):
            self.learning.evolution.record_experience(
                "EXP-3", "materials", (self.p1.id,), (self.e1.id,),
                source="lab-A",
            )

    def test_discovery_does_not_mistake_all_stored_facts_for_experiences(self):
        self.assertEqual(self.learning.evolution.discover_concepts(), ())
        self.assertEqual(self.learning.evolution.discover_generalizations(), ())

    def test_concept_discovery_is_candidate_only_and_role_scoped(self):
        self.learning.evolution.record_experience(
            "EXP-CONCEPT", "materials", (self.p1.id, self.p2.id),
            (self.e1.id, self.e2.id), source="lab-A",
        )
        candidates = self.learning.evolution.discover_concepts()
        candidate = next(item for item in candidates if str(self.copper.id) in item.member_referent_ids)
        self.assertEqual(candidate.shared_role, "SUBJECT")
        self.assertEqual(set(candidate.observed_predicates), {"CONDUCTIVE", "MALLEABLE"})
        self.assertEqual(candidate.disposition, "PROVISIONAL_CANDIDATE")
        self.assertEqual(len(self.core.concepts()), 3)

    def test_generalization_and_transfer_do_not_cross_contexts_implicitly(self):
        self.learning.evolution.record_experience(
            "EXP-GENERAL", "materials", (self.p1.id, self.p3.id),
            (self.e1.id, self.e3.id), source="lab-A",
        )
        general = self.learning.evolution.discover_generalizations()
        conductive = next(item for item in general if item.predicate == "CONDUCTIVE")
        self.assertEqual(len(conductive.example_proposition_ids), 2)
        self.assertEqual(conductive.transfer_contexts, ())
        target, evidence = self.supported(self.iron, "CONDUCTIVE", "lab-B", context="new-lab")
        self.learning.evolution.record_experience(
            "EXP-TRANSFER", "new-lab", (target.id,), (evidence.id,), source="lab-B",
        )
        transferred = self.learning.evolution.review_transfer(conductive, "new-lab")
        self.assertEqual(transferred.disposition, "TRANSFER_SUPPORTED")
        self.assertEqual(transferred.transfer_contexts, ("new-lab",))
        self.assertTrue(self.core.is_evidence_active(evidence.id))

    def test_environment_change_requires_repeated_observations_for_persistence_candidate(self):
        before = SituationSnapshot.capture(
            self.core, (self.p1.id,),
            captured_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
        )
        challenge = self.core.create_evidence(
            self.p1.id, EvidenceStance.CHALLENGES, "new-lab", 0.9
        )
        after = SituationSnapshot.capture(
            self.core, (self.p1.id,),
            captured_at=datetime(2025, 1, 2, tzinfo=timezone.utc),
        )
        first = self.learning.evolution.assess_environment_change("ENV-1", before, after)
        self.assertEqual(first[0].classification, "SINGLE_OBSERVATION_UNCONFIRMED")
        second_before = SituationSnapshot(
            datetime(2025, 1, 3, tzinfo=timezone.utc), before.observations, before.scope
        )
        second_after = SituationSnapshot(
            datetime(2025, 1, 4, tzinfo=timezone.utc), after.observations, after.scope
        )
        second = self.learning.evolution.assess_environment_change("ENV-2", second_before, second_after)
        self.assertEqual(second[0].classification, "REPEATED_CHANGE_CANDIDATE")
        third_before = SituationSnapshot(
            datetime(2025, 1, 5, tzinfo=timezone.utc), before.observations, before.scope
        )
        third_after = SituationSnapshot(
            datetime(2025, 1, 6, tzinfo=timezone.utc), after.observations, after.scope
        )
        third = self.learning.evolution.assess_environment_change("ENV-3", third_before, third_after)
        self.assertEqual(third[0].classification, "RECURRING_PERSISTENT_CANDIDATE")
        self.assertTrue(self.core.is_evidence_active(self.e1.id))
        self.assertTrue(self.core.is_evidence_active(challenge.id))

    def test_mistake_diagnosis_is_provisional_and_does_not_mutate_knowledge(self):
        observed, evidence = self.supported(self.copper, "CONDUCTIVE", "sensor-B")
        before = len(self.core.evidences())
        diagnosis = self.learning.evolution.diagnose_mistake(
            "DIAG-1", str(self.p1.id), str(observed.id)
        )
        self.assertEqual(
            diagnosis.classification,
            "SUPPORTED_CONFLICT_REQUIRES_RULE_OR_CONTEXT_REVIEW",
        )
        self.assertEqual(len(self.core.evidences()), before)
        self.assertTrue(self.core.is_evidence_active(evidence.id))

    def test_correction_validation_uses_held_out_cases_and_never_applies_candidate(self):
        observed, _ = self.supported(self.copper, "CONDUCTIVE", "sensor-B")
        validation = self.learning.evolution.validate_correction(
            "CORR-1", str(observed.id), ((str(self.p1.id), str(observed.id)),),
        )
        self.assertEqual(validation.disposition, "VALIDATED_CANDIDATE")
        self.assertTrue(validation.requires_adjudication)
        self.assertEqual(self.core.status_for(observed.id).value, "UNKNOWN")

    def test_meta_learning_is_context_and_task_scoped(self):
        engine = self.learning.evolution
        for index, reward in enumerate(("0.4", "0.8", "0.6")):
            trial_evidence = self.core.create_evidence(
                self.p1.id, EvidenceStance.SUPPORTS, "lab-A", 0.9,
                content=f"independent calibration record {index}",
            )
            result = engine.record_strategy_trial(
                f"TRIAL-{index}", "classification", "evidence-first", reward,
                context="materials", source="lab-A", evidence_ids=(str(trial_evidence.id),),
            )
        self.assertEqual(result.disposition, "EVALUATED")
        self.assertEqual(result.mean_reward, Decimal("0.6"))
        other = engine.record_strategy_trial(
            "TRIAL-OTHER", "classification", "guess-first", "-0.9",
            context="other", source="lab-A",
        )
        self.assertEqual(other.disposition, "INSUFFICIENT_EXPERIENCE")
        self.assertEqual(len(engine.compare_strategies("classification", context="materials")), 1)

    def test_source_reliability_is_separate_from_concept_identity(self):
        assessment = self.learning.evolution.assess_source(
            "SOURCE-1", "lab-A", "0.7", reviewer="user",
            evidence_ids=(str(self.e1.id),), reason="Initial calibration review.",
        )
        self.assertEqual(assessment.reliability, Decimal("0.7"))
        self.assertEqual(self.learning.evolution.source_assessments(source="lab-A"), (assessment,))
        self.assertEqual(self.core.get_concept(self.copper.id).label, "copper")

    def test_source_reliability_bounds_and_history_are_enforced(self):
        with self.assertRaises(ValueError):
            self.learning.evolution.assess_source(
                "SOURCE-BAD", "lab-A", "1.2", reviewer="user",
                evidence_ids=(str(self.e1.id),), reason="out of range",
            )
        self.core.retract_evidence(self.e1.id, actor="reviewer", reason="source withdrawn")
        history = self.learning.evolution.proposition_history(str(self.p1.id))
        self.assertEqual(history.proposition_id, str(self.p1.id))
        self.assertEqual(len(history.evidence_lifecycle), 1)
        self.assertEqual(history.status_revisions, ())

    def test_retention_checkpoint_detects_missing_ids_without_erasing_history(self):
        engine = self.learning.evolution
        first = engine.review_retention()
        self.assertEqual(first.missing_proposition_ids, ())
        second = engine.review_retention((str(self.p1.id), "missing-proposition"))
        self.assertEqual(second.missing_proposition_ids, ("missing-proposition",))
        self.assertIn(
            "CANONICAL_PROPOSITIONS_MISSING_SINCE_BASELINE",
            second.warnings,
        )

    def test_dependent_conclusion_review_uses_derivation_provenance(self):
        derived = self.core.create_proposition(
            "DERIVED_PROPERTY",
            (Argument("SUBJECT", self.copper.id),),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
            context="materials",
        )
        self.core.create_derivation(
            derived.id, "TEST_RULE", (self.p1.id,),
        )
        review = self.learning.evolution.dependent_conclusions(str(self.p1.id))
        self.assertIn(str(derived.id), review.dependent_proposition_ids)
        self.assertIn(str(derived.id), review.unresolved_dependents)

        replay = self.learning.evolution.replay_dependent_conclusions(str(self.p1.id))
        self.assertEqual(len(replay), 1)
        self.assertEqual(replay[0].disposition, "CURRENT_TRACE_CONSISTENT")
        if isinstance(replay[0].trace, dict):
            self.assertEqual(
                replay[0].trace["trace_kind"],
                "SEMANTIC_CORE_PROVENANCE_REPLAY",
            )
            self.assertEqual(len(replay[0].trace["derivations"]), 1)
        self.core.retract_evidence(self.e1.id, actor="reviewer", reason="premise withdrawn")
        replay_after_withdrawal = self.learning.evolution.replay_dependent_conclusions(str(self.p1.id))
        self.assertEqual(replay_after_withdrawal[0].disposition, "REASSESSMENT_REQUIRED")
        self.assertIn(str(self.p1.id), replay_after_withdrawal[0].unresolved_premise_ids)

    def test_review_report_composes_capabilities(self):
        report = self.learning.evolution.review(acquisition_limit=5)
        self.assertGreaterEqual(report.experience_count, 0)
        self.assertTrue(report.warnings)
        self.assertEqual(
            report.knowledge_retention.checked_proposition_ids,
            tuple(sorted(str(item.id) for item in self.core.propositions())),
        )

    def test_invalid_limits_and_unknown_references_fail_closed(self):
        with self.assertRaises(ValueError):
            self.learning.evolution.discover_concepts(minimum_examples=1)
        with self.assertRaises(KeyError):
            self.learning.evolution.dependent_conclusions("missing")
        with self.assertRaises(ValueError):
            self.learning.evolution.acquire_information(limit=-1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
