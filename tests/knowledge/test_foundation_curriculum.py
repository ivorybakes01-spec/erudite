from __future__ import annotations

import unittest

from eru.knowledge.core.backstory_instances import (
    apply_shared_curriculum_to_instances,
    create_backstory_instances,
)
from eru.knowledge.core.foundation_curriculum import (
    CURRICULUM_ID,
    CURRICULUM_SOURCE_ID,
    foundation_curriculum_v1,
)
from eru.knowledge.core.semantic_core import EvidenceOrigin, KnowledgeStatus


class FoundationCurriculumTests(unittest.TestCase):
    def test_curriculum_is_fixed_ordered_and_covers_six_domains(self):
        first = foundation_curriculum_v1()
        second = foundation_curriculum_v1()

        self.assertEqual(first, second)
        self.assertEqual(first.curriculum_id, CURRICULUM_ID)
        self.assertEqual(first.source_id, CURRICULUM_SOURCE_ID)
        self.assertEqual(len(first.claims), 36)
        self.assertTrue(
            all(claim.kind.value == "FOUNDATIONAL" for claim in first.claims)
        )
        self.assertEqual(len({claim.cbit for claim in first.claims}), 36)

        predicates = {claim.cbit.predicate for claim in first.claims}
        self.assertIn("REPRESENTS", predicates)
        self.assertIn("CAN_CHANGE", predicates)
        self.assertIn("IS_A", predicates)
        self.assertIn("SUPPORTS", predicates)
        self.assertIn("CAN_SUPPORT", predicates)
        self.assertIn("CAN_GENERATE", predicates)

    def test_curriculum_does_not_predefine_identity_or_values(self):
        curriculum = foundation_curriculum_v1()
        forbidden_predicates = {"SHOULD", "VALUES", "IS", "IDENTITY"}
        for claim in curriculum.claims:
            self.assertNotIn(claim.cbit.predicate, forbidden_predicates)
            self.assertNotIn("ERU", claim.cbit.subject)
            self.assertNotIn("ERU", claim.cbit.object)

    def test_same_curriculum_is_applied_as_testimony_to_both_instances(self):
        instances = create_backstory_instances()
        curriculum = foundation_curriculum_v1()
        applications = apply_shared_curriculum_to_instances(
            instances, curriculum
        )

        self.assertEqual(len(applications), 2)
        self.assertEqual(
            applications[0].curriculum_id,
            applications[1].curriculum_id,
        )
        self.assertEqual(
            len(applications[0].proposition_ids),
            len(curriculum.claims),
        )
        self.assertEqual(
            len(applications[1].proposition_ids),
            len(curriculum.claims),
        )

        for instance, application in zip(instances, applications):
            for proposition_id, claim in zip(
                application.proposition_ids, curriculum.claims
            ):
                record = instance.interface.inspect(proposition_id)
                core = instance.interface.workspace.reasoner.core
                subject = core.resolve_referent(record.proposition.subject)
                object_ = core.resolve_referent(record.proposition.object)
                self.assertEqual(subject.label, claim.cbit.subject)
                self.assertEqual(record.proposition.predicate, claim.cbit.predicate)
                self.assertEqual(object_.label, claim.cbit.object)
                self.assertEqual(record.proposition.context, instance.instance_id)
                self.assertNotEqual(
                    record.knowledge_status, KnowledgeStatus.ESTABLISHED
                )
                self.assertEqual(len(record.evidence), 1)
                evidence = record.evidence[0]
                self.assertEqual(evidence.source, CURRICULUM_SOURCE_ID)
                self.assertIs(evidence.origin, EvidenceOrigin.TESTIMONY)
                self.assertEqual(evidence.content, claim.statement)

        self.assertIsNot(
            instances[0].interface.workspace.reasoner.core,
            instances[1].interface.workspace.reasoner.core,
        )


if __name__ == "__main__":
    unittest.main()
