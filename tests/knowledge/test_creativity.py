from __future__ import annotations

import unittest

from eru.dev import CBitInput, DeveloperInterface
from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.semantic_core import PropositionAssessment


class CreativityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api = DeveloperInterface()
        self.first, _ = self.api.assert_cbit(
            CBitInput("MIRA", "OWNS", "CAMERA", context="studio"),
            source="fixture:ownership",
        )
        self.second, _ = self.api.assert_cbit(
            CBitInput("MIRA", "USES", "TRIPOD", context="studio"),
            source="fixture:use",
        )
        self.third, _ = self.api.assert_cbit(
            CBitInput("MIRA", "LIKES", "BLUE_LIGHT", context="studio"),
            source="fixture:preference",
        )

    def test_association_uses_supported_provenance_and_exact_context(self) -> None:
        found = self.api.associate_concepts(self.first.subject, context="studio")

        self.assertEqual(len(found), 3)
        self.assertTrue(all(item.source_concept_id == str(self.first.subject) for item in found))
        self.assertTrue(all(item.evidence_ids for item in found))
        self.assertEqual(self.api.associate_concepts(self.first.subject, context="other"), ())

    def test_ideas_are_bounded_candidate_hypotheses_and_deduplicated(self) -> None:
        ideas = self.api.generate_ideas(
            (self.first.object, self.second.object, self.third.object),
            prompts=("explore a combination",),
            context="studio",
            max_ideas=1,
        )

        self.assertEqual(len(ideas), 1)
        candidate = self.api.workspace.hypotheses.get(ideas[0].hypothesis_id)
        self.assertEqual(candidate.status, HypothesisStatus.CANDIDATE)
        self.assertEqual(candidate.target_kind, "CREATIVE_IDEA")
        self.assertEqual(
            len(self.api.workspace.reasoner.core.propositions()),
            3,
        )
        repeated = self.api.combine_concepts(
            (self.first.object, self.second.object, self.third.object),
            prompt="explore a combination",
            context="studio",
            max_ideas=1,
        )
        self.assertEqual(repeated[0].id, ideas[0].id)

    def test_imagination_retains_premises_without_asserting_scenario(self) -> None:
        count_before = len(self.api.workspace.reasoner.core.propositions())
        imagined = self.api.imagine(
            (self.first.id,),
            assumptions=("the tripod is unavailable",),
            possibilities=("a handheld setup may work",),
            context="studio",
        )

        self.assertEqual(imagined.premise_ids, (str(self.first.id),))
        self.assertEqual(len(self.api.workspace.reasoner.core.propositions()), count_before)

    def test_design_constraints_aesthetic_rubric_alternatives_and_novelty(self) -> None:
        design = self.api.create_design(
            (self.first.object, self.second.object),
            context="studio",
        )
        evaluation = self.api.evaluate_design(
            design.id,
            required_components=(self.first.object,),
            forbidden_components=(self.third.object,),
            aesthetic_ratings=(("balance", 0.8), ("contrast", 0.6)),
        )

        self.assertTrue(evaluation.viable)
        self.assertEqual(evaluation.aesthetic_score, 0.7)
        self.assertTrue(self.api.assess_innovation(design.id).structurally_novel)
        alternatives = self.api.generate_design_alternatives(
            design.id, (self.third.object,), max_alternatives=5
        )
        self.assertEqual(len(alternatives), 2)
        self.assertTrue(all(item.source_design_id == design.id for item in alternatives))
        duplicate = self.api.create_design(
            (self.second.object, self.first.object), context="studio"
        )
        novelty = self.api.assess_innovation(duplicate.id)
        self.assertFalse(novelty.structurally_novel)
        self.assertIn(design.id, novelty.similar_design_ids)

    def test_design_evaluation_reports_missing_and_forbidden_components(self) -> None:
        design = self.api.create_design((self.first.object,))
        evaluation = self.api.evaluate_design(
            design.id,
            required_components=(self.second.object,),
            forbidden_components=(self.first.object,),
        )

        self.assertFalse(evaluation.viable)
        self.assertEqual(evaluation.missing_requirements, (str(self.second.object),))
        self.assertEqual(evaluation.forbidden_components, (str(self.first.object),))
        self.assertIsNone(evaluation.aesthetic_score)

    def test_snapshot_round_trip_and_legacy_workspace_compatibility(self) -> None:
        idea = self.api.combine_concepts(
            (self.first.object, self.second.object),
            prompt="try a new composition",
        )[0]
        scenario = self.api.imagine(
            (self.first.id,),
            assumptions=("lighting changes",),
            possibilities=("colors may appear different",),
        )
        design = self.api.create_design((self.first.object, self.second.object))
        restored = DeveloperInterface.restore(self.api.snapshot())

        self.assertEqual(restored.workspace.creativity.ideas[0], idea)
        self.assertEqual(restored.workspace.creativity.scenarios[0], scenario)
        self.assertEqual(restored.workspace.creativity.designs[0], design)
        self.assertEqual(
            restored.workspace.hypotheses.get(idea.hypothesis_id).status,
            HypothesisStatus.CANDIDATE,
        )

        legacy = self.api.snapshot()
        legacy["version"] = 2
        workspace = dict(legacy["workspace"])
        workspace["version"] = 2
        workspace.pop("creativity")
        legacy["workspace"] = workspace
        restored_legacy = DeveloperInterface.restore(legacy)
        self.assertEqual(restored_legacy.workspace.creativity.ideas, ())

    def test_creativity_artifacts_do_not_change_fact_assessments(self) -> None:
        idea = self.api.combine_concepts(
            (self.first.object, self.second.object), prompt="combine"
        )[0]
        self.assertEqual(
            self.api.inspect(self.first.id).assessment,
            PropositionAssessment.SUPPORTED,
        )
        self.assertEqual(
            self.api.workspace.hypotheses.get(idea.hypothesis_id).status,
            HypothesisStatus.CANDIDATE,
        )

    def test_invalid_inputs_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.api.generate_ideas((self.first.object,), prompts=("idea",))
        design = self.api.create_design((self.first.object,))
        with self.assertRaises(ValueError):
            self.api.evaluate_design(
                design.id, aesthetic_ratings=(("beauty", 1.1),)
            )
        with self.assertRaises(ValueError):
            self.api.imagine(
                (self.first.id,),
                assumptions=("possible",),
                possibilities=("possible",),
                max_items=1,
            )


if __name__ == "__main__":
    unittest.main()
