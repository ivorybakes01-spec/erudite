"""Cross-module exploration of event-linked situation representations.

These tests characterize composition of existing semantic objects. They do not
introduce a Situation registry or claim that arbitrary relationship labels have
built-in semantics.
"""
from __future__ import annotations

import unittest

from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    PropositionAssessment,
    Quantification,
    Scope,
    SemanticCore,
)
from eru.knowledge.core.triple_reasoner import TripleReasoner


class SituationIntegrationExplorationTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.alice = self.core.create_concept(label="ALICE")
        self.bob = self.core.create_concept(label="BOB")
        self.book = self.core.create_concept(label="BOOK")
        self.room = self.core.create_concept(label="ROOM")
        self.kitchen = self.core.create_concept(label="KITCHEN")
        self.reasoner = TripleReasoner(self.core)

    def claim(self, predicate, *roles, polarity=Polarity.POSITIVE, context=None):
        return self.core.create_proposition(
            predicate,
            tuple(Argument(role, referent) for role, referent in roles),
            polarity=polarity,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context=context,
        )

    def support(self, proposition, source="fixture"):
        return self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, source, 1.0
        )

    def event(self, action, **roles):
        return self.core.create_event(
            action, tuple(Argument(role, value.id) for role, value in roles.items())
        )

    def test_one_situation_anchor_can_be_referenced_by_multiple_events_without_merging_them(self):
        situation = self.core.create_concept(label="MORNING_ROUTINE")
        pickup = self.event("PICK_UP", AGENT=self.alice, OBJECT=self.book)
        move = self.event("MOVE", AGENT=self.alice, DESTINATION=self.room)
        first = self.claim("IN_SITUATION", ("EVENT", pickup.id), ("SITUATION", situation.id))
        second = self.claim("IN_SITUATION", ("EVENT", move.id), ("SITUATION", situation.id))
        self.assertNotEqual(pickup.id, move.id)
        self.assertEqual(first.referent_for_role("SITUATION"), situation.id)
        self.assertEqual(second.referent_for_role("SITUATION"), situation.id)
        self.assertEqual(self.core.events(), (pickup, move))
        self.assertIs(self.core.resolve_referent(situation.id), situation)

    def test_situation_membership_labels_are_stored_claims_not_a_builtin_situation_registry(self):
        situation = self.core.create_concept(label="SCENE_A")
        event = self.event("OPEN", AGENT=self.alice, OBJECT=self.book)
        membership = self.claim("IN_SITUATION", ("EVENT", event.id), ("SITUATION", situation.id))
        self.assertEqual(self.core.get_proposition(membership.id), membership)
        self.assertFalse(hasattr(self.core, "get_situation"))
        self.assertFalse(hasattr(self.core, "situations"))

    def test_event_action_and_shared_participants_do_not_establish_situation_membership(self):
        first = self.event("READ", AGENT=self.alice, OBJECT=self.book)
        second = self.event("WRITE", AGENT=self.alice, OBJECT=self.book)
        self.assertEqual(first.roles[0].referent, second.roles[0].referent)
        self.assertEqual(self.core.propositions(), ())

    def test_temporal_order_claim_does_not_create_causal_claim(self):
        first = self.event("PUSH", AGENT=self.alice, OBJECT=self.book)
        second = self.event("FALL", PATIENT=self.book)
        before = self.claim("BEFORE", ("EARLIER", first.id), ("LATER", second.id))
        self.support(before)
        causal = self.claim("CAUSES", ("CAUSE", first.id), ("EFFECT", second.id))
        self.assertIs(self.core.assessment_for(before.id), PropositionAssessment.SUPPORTED)
        self.assertIs(self.core.assessment_for(causal.id), PropositionAssessment.UNKNOWN)

    def test_explicit_causal_relation_without_evidence_remains_unknown(self):
        first = self.event("PUSH", AGENT=self.alice, OBJECT=self.book)
        second = self.event("FALL", PATIENT=self.book)
        causal = self.claim("CAUSES", ("CAUSE", first.id), ("EFFECT", second.id))
        self.assertIs(self.core.assessment_for(causal.id), PropositionAssessment.UNKNOWN)
        self.assertEqual(self.core.evidence_for(causal.id), ())

    def test_support_for_event_occurrence_does_not_support_participant_description(self):
        event = self.event("GIVE", GIVER=self.alice, RECIPIENT=self.bob, OBJECT=self.book)
        occurred = self.claim("OCCURRED", ("EVENT", event.id))
        description = self.claim("HAS_RECIPIENT", ("EVENT", event.id), ("RECIPIENT", self.bob.id))
        evidence = self.support(occurred)
        self.assertIs(self.core.assessment_for(occurred.id), PropositionAssessment.SUPPORTED)
        self.assertIs(self.core.assessment_for(description.id), PropositionAssessment.UNKNOWN)
        self.assertNotEqual(evidence.proposition_id, description.id)

    def test_challenging_one_description_does_not_challenge_another(self):
        event = self.event("GIVE", GIVER=self.alice, RECIPIENT=self.bob, OBJECT=self.book)
        recipient = self.claim("HAS_RECIPIENT", ("EVENT", event.id), ("RECIPIENT", self.bob.id))
        location = self.claim("OCCURRED_AT", ("EVENT", event.id), ("LOCATION", self.room.id))
        self.core.create_evidence(recipient.id, EvidenceStance.CHALLENGES, "witness", 1.0)
        self.assertIs(self.core.assessment_for(recipient.id), PropositionAssessment.CHALLENGED)
        self.assertIs(self.core.assessment_for(location.id), PropositionAssessment.UNKNOWN)

    def test_two_events_in_one_situation_keep_independent_occurrence_assessments(self):
        situation = self.core.create_concept(label="SCENE")
        first = self.event("ENTER", AGENT=self.alice, DESTINATION=self.room)
        second = self.event("LEAVE", AGENT=self.bob, SOURCE=self.room)
        first_member = self.claim("IN_SITUATION", ("EVENT", first.id), ("SITUATION", situation.id))
        second_member = self.claim("IN_SITUATION", ("EVENT", second.id), ("SITUATION", situation.id))
        first_occurred = self.claim("OCCURRED", ("EVENT", first.id))
        second_occurred = self.claim("OCCURRED", ("EVENT", second.id))
        self.support(first_occurred)
        self.assertEqual(first_member.referent_for_role("EVENT"), first.id)
        self.assertEqual(second_member.referent_for_role("EVENT"), second.id)
        self.assertIs(self.core.assessment_for(first_occurred.id), PropositionAssessment.SUPPORTED)
        self.assertIs(self.core.assessment_for(second_occurred.id), PropositionAssessment.UNKNOWN)

    def test_location_descriptions_for_same_event_are_independently_evidenced(self):
        event = self.event("MEET", AGENT=self.alice, OTHER=self.bob)
        at_room = self.claim("OCCURRED_AT", ("EVENT", event.id), ("LOCATION", self.room.id))
        at_kitchen = self.claim("OCCURRED_AT", ("EVENT", event.id), ("LOCATION", self.kitchen.id))
        self.support(at_room, "source-a")
        self.assertIs(self.core.assessment_for(at_room.id), PropositionAssessment.SUPPORTED)
        self.assertIs(self.core.assessment_for(at_kitchen.id), PropositionAssessment.UNKNOWN)

    def test_spatial_measurements_remain_attached_to_their_claim_and_evidence(self):
        event = self.event("MOVE", AGENT=self.alice)
        at_room = self.claim("LOCATED_AT", ("SUBJECT", event.id), ("OBJECT", self.room.id))
        at_kitchen = self.claim("LOCATED_AT", ("SUBJECT", event.id), ("OBJECT", self.kitchen.id))
        room_evidence = self.support(at_room, "room-observation")
        kitchen_evidence = self.support(at_kitchen, "kitchen-observation")
        room_position = self.core.record_spatial_position(
            at_room.id, room_evidence.id, frame="building", coordinates=(1, 2), unit="m"
        )
        kitchen_position = self.core.record_spatial_position(
            at_kitchen.id, kitchen_evidence.id, frame="building", coordinates=(8, 9), unit="m"
        )
        self.assertEqual(self.core.spatial_positions_for(at_room.id), (room_position,))
        self.assertEqual(self.core.spatial_positions_for(at_kitchen.id), (kitchen_position,))
        self.assertNotEqual(room_position, kitchen_position)

    def test_reasoner_explains_situation_membership_without_inventing_other_members(self):
        situation = self.core.create_concept(label="SCENE")
        event = self.event("OPEN", AGENT=self.alice, OBJECT=self.book)
        # TripleReasoner inspection currently accepts only SUBJECT/OBJECT
        # propositions. Keep the membership relation triple-shaped rather
        # than treating arbitrary named-role propositions as inspectable triples.
        membership = self.claim("IN_SITUATION", ("SUBJECT", event.id), ("OBJECT", situation.id))
        evidence = self.support(membership)
        trace = self.reasoner.explain(membership.id)
        self.assertEqual(trace.statement.id, membership.id)
        self.assertEqual(trace.evidence, (evidence,))
        self.assertEqual(self.core.events(), (event,))
        self.assertEqual(membership.subject, event.id)
        self.assertEqual(membership.object, situation.id)

    def test_property_change_is_two_claims_not_a_generic_transition_object(self):
        closed = self.claim("HAS_STATE", ("SUBJECT", self.book.id), ("OBJECT", self.core.create_concept(label="CLOSED").id))
        open_state = self.core.create_concept(label="OPEN")
        opened = self.claim("HAS_STATE", ("SUBJECT", self.book.id), ("OBJECT", open_state.id))
        closed_evidence = self.support(closed, "before-observation")
        opened_evidence = self.support(opened, "after-observation")
        self.assertIs(self.core.assessment_for(closed.id), PropositionAssessment.SUPPORTED)
        self.assertIs(self.core.assessment_for(opened.id), PropositionAssessment.SUPPORTED)
        self.assertEqual(closed_evidence.proposition_id, closed.id)
        self.assertEqual(opened_evidence.proposition_id, opened.id)
        self.assertFalse(hasattr(self.core, "property_transitions"))

    def test_opposing_state_claims_do_not_erase_historical_evidence(self):
        open_state = self.core.create_concept(label="OPEN")
        positive = self.claim("HAS_STATE", ("SUBJECT", self.book.id), ("OBJECT", open_state.id))
        negative = self.claim(
            "HAS_STATE", ("SUBJECT", self.book.id), ("OBJECT", open_state.id),
            polarity=Polarity.NEGATIVE,
        )
        positive_evidence = self.support(positive, "observer-a")
        negative_evidence = self.support(negative, "observer-b")
        self.assertNotEqual(positive.id, negative.id)
        self.assertIs(self.core.assessment_for(positive.id), PropositionAssessment.SUPPORTED)
        self.assertIs(self.core.assessment_for(negative.id), PropositionAssessment.SUPPORTED)
        self.assertEqual(self.core.get_evidence(positive_evidence.id).proposition_id, positive.id)
        self.assertEqual(self.core.get_evidence(negative_evidence.id).proposition_id, negative.id)

    def test_temporal_order_is_not_available_from_event_insertion_order(self):
        later = self.event("ARRIVE", AGENT=self.alice)
        earlier = self.event("DEPART", AGENT=self.alice)
        self.assertEqual(self.core.events(), (later, earlier))
        self.assertFalse(hasattr(later, "timestamp"))
        self.assertFalse(hasattr(earlier, "timestamp"))
        self.assertEqual(self.core.propositions(), ())

    def test_event_frames_do_not_automatically_create_property_state_changes(self):
        event = self.event("OPEN", AGENT=self.alice, OBJECT=self.book)
        self.assertEqual(self.core.events(), (event,))
        self.assertEqual(self.core.propositions(), ())
        self.assertEqual(self.core.evidences(), ())

    def test_event_and_proposition_references_survive_snapshot_round_trip(self):
        situation = self.core.create_concept(label="SCENE")
        event = self.event("GIVE", GIVER=self.alice, RECIPIENT=self.bob, OBJECT=self.book)
        membership = self.claim("IN_SITUATION", ("EVENT", event.id), ("SITUATION", situation.id))
        evidence = self.support(membership)
        restored = SemanticCore.from_dict(self.core.to_dict())
        restored_event = restored.get_event(event.id)
        restored_membership = restored.get_proposition(membership.id)
        self.assertEqual(restored_event, event)
        self.assertEqual(restored_membership, membership)
        self.assertEqual(restored.get_evidence(evidence.id), evidence)
        self.assertIs(restored.assessment_for(membership.id), PropositionAssessment.SUPPORTED)


if __name__ == "__main__":
    unittest.main()
