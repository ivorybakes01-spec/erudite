from __future__ import annotations

import unittest

from eru.knowledge.core.backstory_instances import (
    BackstoryClaimKind,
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
            self.assertEqual(record.knowledge_status, KnowledgeStatus.OBSERVED)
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
            __import__("eru.contracts.cbit", fromlist=["CBitInput"]).CBitInput(
                "AI_ERU", "EXPERIMENTAL_TEST", "INSTANCE_ONLY"
            ),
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


if __name__ == "__main__":
    unittest.main()
