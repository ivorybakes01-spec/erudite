import unittest

from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
    SemanticCore,
)
from eru.knowledge.world_understanding import WorldUnderstanding


class WorldUnderstandingInspectionTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.world = WorldUnderstanding(self.core)

    def proposition(self, subject, obj, predicate="OWNS"):
        return self.core.create_proposition(
            predicate,
            (Argument("SUBJECT", subject.id), Argument("OBJECT", obj.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )

    def test_empty_entity_is_reported_as_incomplete_not_nonexistent(self):
        entity = self.core.create_concept(label="unknown object")
        view = self.world.inspect_entity(entity.id)
        self.assertEqual(view.relationships, ())
        self.assertIn("NO_RECORDED_RELATIONSHIPS", view.gaps)
        self.assertFalse(view.has_active_relationship_evidence)
        self.assertIsNotNone(view.concept)

    def test_relationship_preserves_all_argument_roles(self):
        owner = self.core.create_concept(label="owner")
        object_ = self.core.create_concept(label="object")
        proposition = self.proposition(owner, object_)
        view = self.world.inspect_entity(owner.id)
        self.assertEqual(len(view.relationships), 1)
        self.assertEqual(view.relationships[0].proposition.id, proposition.id)
        self.assertEqual(
            {arg.role: arg.referent for arg in view.relationships[0].proposition.arguments},
            {"SUBJECT": owner.id, "OBJECT": object_.id},
        )

    def test_event_frame_is_not_reported_as_event_occurrence(self):
        actor = self.core.create_concept(label="actor")
        event = self.core.create_event("MOVE", (Argument("AGENT", actor.id),))
        view = self.world.inspect_entity(actor.id)
        self.assertEqual(view.participating_events, (event,))
        self.assertIn("EVENT_FRAMES_DO_NOT_ESTABLISH_EVENT_OCCURRENCE", view.gaps)

    def test_inventory_separates_unconnected_and_unsupported_records(self):
        entity = self.core.create_concept(label="unconnected")
        subject = self.core.create_concept(label="subject")
        obj = self.core.create_concept(label="object")
        proposition = self.proposition(subject, obj)
        inventory = self.world.inventory()
        self.assertIn(entity.id, inventory.entities_without_relationships)
        self.assertIn(str(proposition.id), inventory.propositions_without_active_evidence)
        self.assertIn(str(proposition.id), inventory.unresolved_propositions)

    def test_active_evidence_is_reported_without_promoting_claim(self):
        owner = self.core.create_concept(label="owner")
        object_ = self.core.create_concept(label="object")
        proposition = self.proposition(owner, object_)
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, "sensor", 0.8,
            content="sensor reports ownership",
        )
        before_status = self.core.status_for(proposition.id)
        view = self.world.inspect_entity(owner.id)
        self.assertEqual(view.relationships[0].evidence, (evidence,))
        self.assertEqual(self.core.status_for(proposition.id), before_status)
        self.assertEqual(self.world.inspect_proposition(proposition.id).assessment,
                         self.core.assessment_for(proposition.id))

    def test_retracted_evidence_is_not_presented_as_active(self):
        owner = self.core.create_concept(label="owner")
        object_ = self.core.create_concept(label="object")
        proposition = self.proposition(owner, object_)
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, "sensor", 0.8,
        )
        self.core.retract_evidence(evidence.id, reason="sensor fault", actor="test")
        view = self.world.inspect_entity(owner.id)
        self.assertEqual(view.relationships[0].evidence, ())
        self.assertIn(str(proposition.id), self.world.inventory().propositions_without_active_evidence)

    def test_inspection_does_not_mutate_core(self):
        owner = self.core.create_concept(label="owner")
        object_ = self.core.create_concept(label="object")
        proposition = self.proposition(owner, object_)
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, "sensor", 0.8,
        )
        before = (self.core.to_dict(), self.core.revisions_for(proposition.id))
        self.world.inspect_entity(owner.id)
        self.world.inspect_proposition(proposition.id)
        self.world.inventory()
        self.assertEqual((self.core.to_dict(), self.core.revisions_for(proposition.id)), before)

    def test_unknown_entity_raises_key_error(self):
        with self.assertRaises(KeyError):
            self.world.inspect_entity("not-registered")


if __name__ == "__main__":
    unittest.main()
