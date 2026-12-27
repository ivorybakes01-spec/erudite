from __future__ import annotations

import unittest

from eru.contracts.cbit import CBitInput
from eru.knowledge.core.backstory_instances import (
    BackstoryClaim,
    BackstoryClaimKind,
    SharedKnowledgeCurriculum,
    apply_shared_curriculum,
    apply_shared_curriculum_to_instances,
    ai_backstory,
    create_backstory_instances,
    human_backstory,
    load_backstory,
)
from eru.knowledge.core.semantic_core import EvidenceOrigin, KnowledgeStatus


class BackstoryInstanceTests(unittest.TestCase):
    def test_two_backstories_have_distinct_origins_and_claims(self):
        ai = ai_backstory()
        human = human_backstory()

        self.assertEqual(ai.instance_id, "eru-ai-origin")
        self.assertEqual(human.instance_id, "eru-human-origin")
        self.assertNotEqual(
            {item.cbit for item in ai.claims},
            {item.cbit for item in human.claims},
        )
        self.assertTrue(any(item.kind is BackstoryClaimKind.CAPABILITY for item in ai.claims))
        self.assertTrue(any(item.kind is BackstoryClaimKind.VALUE for item in human.claims))

    def test_loading_backstory_records_cbits_as_testimony_not_established_truth(self):
        instance = load_backstory(ai_backstory())

        self.assertEqual(len(instance.proposition_ids), len(instance.definition.claims))
        self.assertEqual(len(instance.evidence_ids), len(instance.definition.claims))
        for proposition_id in instance.proposition_ids:
            record = instance.interface.inspect(proposition_id)
            self.assertNotEqual(record.knowledge_status, KnowledgeStatus.ESTABLISHED)
            self.assertTrue(record.evidence)
            self.assertTrue(all(item.origin is EvidenceOrigin.TESTIMONY for item in record.evidence))
            self.assertTrue(all(item.source == instance.definition.source_id for item in record.evidence))

    def test_backstory_statements_are_preserved_as_evidence_content(self):
        instance = load_backstory(human_backstory())

        stored_content = {
            evidence.content
            for proposition_id in instance.proposition_ids
            for evidence in instance.interface.inspect(proposition_id).evidence
        }
        expected = {claim.statement for claim in instance.definition.claims}
        self.assertEqual(stored_content, expected)

    def test_instances_have_independent_mutable_reasoning_state(self):
        ai, human = create_backstory_instances()

        self.assertIsNot(ai.interface, human.interface)
        self.assertIsNot(ai.interface.workspace, human.interface.workspace)
        self.assertIsNot(
            ai.interface.workspace.reasoner.core,
            human.interface.workspace.reasoner.core,
        )
        self.assertIsNot(
            ai.interface.workspace.hypotheses,
            human.interface.workspace.hypotheses,
        )
        self.assertIsNot(
            ai.interface.workspace.self_reasoning,
            human.interface.workspace.self_reasoning,
        )

    def test_learning_in_one_instance_does_not_leak_into_the_other(self):
        ai, human = create_backstory_instances()
        ai.interface.assert_cbit(
            CBitInput("AI_ERU", "EXPERIMENTAL_TEST", "INSTANCE_ONLY"),
            source="test",
            confidence=1.0,
        )

        ai_labels = {
            item.proposition.predicate
            for item in ai.interface.workspace.reasoner.core.cbits()
        }
        human_labels = {
            item.proposition.predicate
            for item in human.interface.workspace.reasoner.core.cbits()
        }
        self.assertIn("EXPERIMENTAL_TEST", ai_labels)
        self.assertNotIn("EXPERIMENTAL_TEST", human_labels)


class SharedCurriculumTests(unittest.TestCase):
    def setUp(self):
        self.instances = create_backstory_instances()
        self.curriculum = SharedKnowledgeCurriculum(
            curriculum_id="foundation-v1",
            source_id="curriculum:foundation-v1",
            source_description="The same supplied foundation for both experiments",
            claims=(
                BackstoryClaim(
                    CBitInput("EARTH", "IS_A", "PLANET"),
                    "Earth is a planet.",
                    BackstoryClaimKind.HISTORICAL,
                ),
                BackstoryClaim(
                    CBitInput("SUN", "IS_A", "STAR"),
                    "The Sun is a star.",
                    BackstoryClaimKind.HISTORICAL,
                ),
                BackstoryClaim(
                    CBitInput("LOGICAL_CONCLUSION", "REQUIRES", "SUPPORTING_PREMISES"),
                    "A conclusion should be supported by its premises.",
                    BackstoryClaimKind.VALUE,
                ),
            ),
        )

    def test_same_curriculum_is_loaded_into_both_independent_instances(self):
        applications = apply_shared_curriculum_to_instances(
            self.instances, self.curriculum
        )

        self.assertEqual(len(applications), 2)
        self.assertEqual(
            applications[0].curriculum_id, applications[1].curriculum_id
        )
        for instance, application in zip(self.instances, applications):
            self.assertEqual(application.instance_id, instance.instance_id)
            self.assertEqual(len(application.proposition_ids), 3)
            self.assertEqual(len(application.evidence_ids), 3)
            records = [
                instance.interface.inspect(item)
                for item in application.proposition_ids
            ]
            self.assertEqual(
                [record.proposition.predicate for record in records],
                ["IS_A", "IS_A", "REQUIRES"],
            )
            for record in records:
                self.assertEqual(record.proposition.context, instance.instance_id)
                self.assertTrue(
                    all(
                        evidence.origin is EvidenceOrigin.TESTIMONY
                        and evidence.source == self.curriculum.source_id
                        for evidence in record.evidence
                    )
                )
                self.assertNotEqual(
                    record.knowledge_status, KnowledgeStatus.ESTABLISHED
                )

    def test_curriculum_is_scoped_per_instance_not_shared_as_mutable_state(self):
        applications = apply_shared_curriculum_to_instances(
            self.instances, self.curriculum
        )
        ai, human = self.instances
        ai_application, human_application = applications

        ai_records = [
            ai.interface.inspect(item) for item in ai_application.proposition_ids
        ]
        human_records = [
            human.interface.inspect(item) for item in human_application.proposition_ids
        ]
        self.assertEqual(
            [item.proposition.predicate for item in ai_records],
            [item.proposition.predicate for item in human_records],
        )
        self.assertIsNot(
            ai.interface.workspace.reasoner.core,
            human.interface.workspace.reasoner.core,
        )
        self.assertEqual(
            {item.proposition.context for item in ai_records},
            {ai.instance_id},
        )
        self.assertEqual(
            {item.proposition.context for item in human_records},
            {human.instance_id},
        )
        ai.interface.assert_cbit(
            CBitInput("EARTH", "EXPERIMENTAL_ONLY", "TRUE"),
            source="test",
            confidence=1.0,
        )
        self.assertNotIn(
            "EXPERIMENTAL_ONLY",
            {
                item.proposition.predicate
                for item in human.interface.workspace.reasoner.core.cbits()
            },
        )

    def test_reapplying_curriculum_does_not_duplicate_its_evidence(self):
        instance = self.instances[0]
        first = apply_shared_curriculum(instance, self.curriculum)
        second = apply_shared_curriculum(instance, self.curriculum)

        self.assertEqual(first.proposition_ids, second.proposition_ids)
        self.assertEqual(first.evidence_ids, second.evidence_ids)
        for proposition_id in first.proposition_ids:
            record = instance.interface.inspect(proposition_id)
            matching = [
                item for item in record.evidence
                if item.source == self.curriculum.source_id
                and item.origin is EvidenceOrigin.TESTIMONY
            ]
            self.assertEqual(len(matching), 1)


if __name__ == "__main__":
    unittest.main()
