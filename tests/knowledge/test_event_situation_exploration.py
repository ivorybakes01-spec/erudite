"""Exploratory tests for event identity, event descriptions, and situation structure.

These tests deliberately separate event frames from propositions about events.
They characterize existing support and make unsupported event reasoning visible;
they do not define a new event syntax or infer event semantics from labels.
"""

from __future__ import annotations

import unittest

from eru.knowledge.core.triple_reasoner import TripleReasoner
from eru.knowledge.core.semantic_core import (
    Argument,
    EventId,
    EvidenceStance,
    Polarity,
    PropositionAssessment,
    PropositionId,
    Quantification,
    Scope,
    SemanticCore,
)


class EventSituationExplorationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.core = SemanticCore()
        self.alice = self.core.create_concept(label="ALICE")
        self.bob = self.core.create_concept(label="BOB")
        self.carol = self.core.create_concept(label="CAROL")
        self.book = self.core.create_concept(label="BOOK")
        self.room = self.core.create_concept(label="ROOM")

    def proposition(self, predicate: str, *arguments: tuple[str, object], context=None):
        return self.core.create_proposition(
            predicate,
            tuple(Argument(role, referent) for role, referent in arguments),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context=context,
        )

    def supported_claim(self, predicate: str, *arguments: tuple[str, object]):
        proposition = self.proposition(predicate, *arguments)
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, "fixture", 1.0
        )
        return proposition, evidence

    def give_event(self):
        return self.core.create_event(
            "GIVE",
            (
                Argument("GIVER", self.alice.id),
                Argument("RECIPIENT", self.bob.id),
                Argument("TRANSFERRED_OBJECT", self.book.id),
            ),
        )

    # Event identity and structure

    def test_event_id_is_a_string_backed_newtype_in_the_event_registry(self):
        event = self.give_event()
        self.assertIs(EventId.__supertype__, str)
        self.assertIsInstance(event.id, str)
        self.assertIs(self.core.get_event(event.id), event)
        self.assertIs(self.core.resolve_referent(event.id), event)

    def test_event_and_proposition_ids_are_distinct_string_backed_newtypes(self):
        event = self.give_event()
        claim = self.proposition("OCCURRED", ("EVENT", event.id))
        self.assertIsNot(EventId, PropositionId)
        self.assertIs(EventId.__supertype__, str)
        self.assertIs(PropositionId.__supertype__, str)
        self.assertIsInstance(event.id, str)
        self.assertIsInstance(claim.id, str)
        self.assertNotEqual(event.id, claim.id)
        self.assertIs(self.core.get_event(event.id), event)
        self.assertIs(self.core.get_proposition(claim.id), claim)

    def test_repeated_creation_with_same_action_and_roles_creates_distinct_events(self):
        first = self.give_event()
        second = self.give_event()
        self.assertNotEqual(first.id, second.id)
        self.assertEqual(first.action, second.action)
        self.assertEqual(first.roles, second.roles)

    def test_event_preserves_action_label_without_interpreting_it(self):
        event = self.core.create_event("UNFAMILIAR_ACTION_LABEL", ())
        self.assertEqual(event.action, "UNFAMILIAR_ACTION_LABEL")

    def test_event_preserves_named_participant_roles(self):
        event = self.give_event()
        self.assertEqual(
            {role.role: role.referent for role in event.roles},
            {
                "GIVER": self.alice.id,
                "RECIPIENT": self.bob.id,
                "TRANSFERRED_OBJECT": self.book.id,
            },
        )

    def test_event_role_order_is_preserved_as_supplied(self):
        event = self.give_event()
        self.assertEqual(
            tuple(role.role for role in event.roles),
            ("GIVER", "RECIPIENT", "TRANSFERRED_OBJECT"),
        )

    def test_one_event_can_have_multiple_distinct_participants(self):
        event = self.core.create_event(
            "MEETING",
            (
                Argument("PARTICIPANT", self.alice.id),
                Argument("PARTICIPANT", self.bob.id),
                Argument("PARTICIPANT", self.carol.id),
                Argument("LOCATION", self.room.id),
            ),
        )
        participants = tuple(
            role.referent for role in event.roles if role.role == "PARTICIPANT"
        )
        self.assertEqual(participants, (self.alice.id, self.bob.id, self.carol.id))

    def test_same_person_can_fill_two_distinct_event_roles(self):
        event = self.core.create_event(
            "SELF_TRANSFER",
            (
                Argument("GIVER", self.alice.id),
                Argument("RECIPIENT", self.alice.id),
                Argument("OBJECT", self.book.id),
            ),
        )
        self.assertEqual(
            {role.role: role.referent for role in event.roles},
            {
                "GIVER": self.alice.id,
                "RECIPIENT": self.alice.id,
                "OBJECT": self.book.id,
            },
        )

    def test_unlabelled_concept_can_be_an_event_participant_without_claiming_real_world_existence(self):
        unresolved_name = self.core.create_concept()
        event = self.core.create_event(
            "OBSERVE",
            (Argument("OBSERVER", unresolved_name.id),),
        )
        self.assertEqual(event.roles[0].referent, unresolved_name.id)
        self.assertIsNone(self.core.get_concept(unresolved_name.id).label)

    def test_event_rejects_unknown_participant_referents(self):
        from eru.knowledge.core.semantic_core import ConceptId

        with self.assertRaises(KeyError):
            self.core.create_event(
                "GIVE",
                (Argument("GIVER", ConceptId("missing-concept")),),
            )

    def test_event_can_reference_another_event_as_a_sub_event(self):
        movement = self.core.create_event(
            "MOVE",
            (Argument("AGENT", self.alice.id),),
        )
        pickup = self.core.create_event(
            "PICK_UP",
            (
                Argument("AGENT", self.alice.id),
                Argument("SUB_EVENT", movement.id),
            ),
        )
        self.assertEqual(pickup.roles[1].referent, movement.id)
        self.assertIs(self.core.resolve_referent(movement.id), movement)

    # Event existence is not event occurrence

    def test_creating_event_does_not_create_an_occurrence_proposition(self):
        event = self.give_event()
        self.assertEqual(self.core.propositions(), ())
        self.assertEqual(self.core.events(), (event,))
        self.assertEqual(event.action, "GIVE")

    def test_event_without_occurrence_evidence_is_not_assessed_as_occurred(self):
        event = self.give_event()
        occurred = self.proposition("OCCURRED", ("EVENT", event.id))
        self.assertIs(
            self.core.assessment_for(occurred.id),
            PropositionAssessment.UNKNOWN,
        )

    def test_occurrence_evidence_attaches_to_occurrence_proposition_not_event(self):
        event = self.give_event()
        occurred, evidence = self.supported_claim("OCCURRED", ("EVENT", event.id))
        self.assertEqual(evidence.proposition_id, occurred.id)
        self.assertEqual(self.core.assessment_for(occurred.id), PropositionAssessment.SUPPORTED)
        self.assertEqual(self.core.get_event(event.id), event)

    def test_negative_occurrence_claim_does_not_mutate_event_identity(self):
        event = self.give_event()
        not_occurred = self.core.create_proposition(
            "OCCURRED",
            (Argument("EVENT", event.id),),
            polarity=Polarity.NEGATIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        evidence = self.core.create_evidence(
            not_occurred.id, EvidenceStance.SUPPORTS, "fixture", 1.0
        )
        self.assertEqual(self.core.assessment_for(not_occurred.id), PropositionAssessment.SUPPORTED)
        self.assertEqual(self.core.get_event(event.id).action, "GIVE")
        self.assertEqual(evidence.proposition_id, not_occurred.id)

    # Propositions describe and connect to events

    def test_multiple_propositions_can_describe_one_event(self):
        event = self.give_event()
        giver = self.proposition("HAS_GIVER", ("EVENT", event.id), ("GIVER", self.alice.id))
        recipient = self.proposition(
            "HAS_RECIPIENT", ("EVENT", event.id), ("RECIPIENT", self.bob.id)
        )
        transferred = self.proposition(
            "HAS_OBJECT", ("EVENT", event.id), ("OBJECT", self.book.id)
        )
        self.assertEqual(len({giver.id, recipient.id, transferred.id}), 3)
        self.assertTrue(all(
            item.referent_for_role("EVENT") == event.id
            for item in (giver, recipient, transferred)
        ))

    def test_same_event_and_same_claim_content_reuse_one_proposition_identity(self):
        event = self.give_event()
        first = self.proposition("OCCURRED", ("EVENT", event.id))
        second = self.proposition("OCCURRED", ("EVENT", event.id))
        self.assertEqual(first.id, second.id)
        self.assertEqual(len(self.core.propositions()), 1)

    def test_similar_events_produce_distinct_event_linked_claims(self):
        first_event = self.give_event()
        second_event = self.give_event()
        first_claim = self.proposition("OCCURRED", ("EVENT", first_event.id))
        second_claim = self.proposition("OCCURRED", ("EVENT", second_event.id))
        self.assertNotEqual(first_claim.id, second_claim.id)

    def test_event_can_be_subject_or_object_of_a_proposition(self):
        event = self.give_event()
        as_subject = self.proposition("HAS_STATUS", ("SUBJECT", event.id), ("OBJECT", self.book.id))
        as_object = self.proposition("DESCRIBES", ("SUBJECT", self.alice.id), ("OBJECT", event.id))
        self.assertEqual(as_subject.subject, event.id)
        self.assertEqual(as_object.object, event.id)

    def test_proposition_rejects_unknown_event_reference(self):
        with self.assertRaises(KeyError):
            self.proposition("OCCURRED", ("EVENT", EventId("missing-event")))

    def test_evidence_for_one_event_description_does_not_support_another(self):
        event = self.give_event()
        occurred, evidence = self.supported_claim("OCCURRED", ("EVENT", event.id))
        location = self.proposition(
            "OCCURRED_AT", ("EVENT", event.id), ("LOCATION", self.room.id)
        )
        self.assertEqual(self.core.assessment_for(occurred.id), PropositionAssessment.SUPPORTED)
        self.assertEqual(self.core.assessment_for(location.id), PropositionAssessment.UNKNOWN)
        self.assertNotEqual(evidence.proposition_id, location.id)

    # Relationships between events are explicit propositions, not implicit rules

    def test_before_relation_can_reference_two_distinct_events(self):
        first = self.core.create_event("PICK_UP", (Argument("AGENT", self.alice.id),))
        second = self.core.create_event("GIVE", (Argument("AGENT", self.alice.id),))
        before = self.proposition(
            "BEFORE", ("FIRST_EVENT", first.id), ("SECOND_EVENT", second.id)
        )
        self.assertEqual(before.referent_for_role("FIRST_EVENT"), first.id)
        self.assertEqual(before.referent_for_role("SECOND_EVENT"), second.id)

    def test_causal_relation_requires_its_own_explicit_proposition(self):
        first = self.core.create_event("PUSH", (Argument("AGENT", self.alice.id),))
        second = self.core.create_event("FALL", (Argument("PATIENT", self.book.id),))
        temporal = self.proposition(
            "BEFORE", ("FIRST_EVENT", first.id), ("SECOND_EVENT", second.id)
        )
        causal = self.proposition(
            "CAUSES", ("CAUSE", first.id), ("EFFECT", second.id)
        )
        self.assertNotEqual(temporal.id, causal.id)
        self.assertEqual(temporal.predicate, "BEFORE")
        self.assertEqual(causal.predicate, "CAUSES")
        self.assertIs(self.core.assessment_for(causal.id), PropositionAssessment.UNKNOWN)

    def test_shared_participant_does_not_merge_two_events(self):
        first = self.core.create_event(
            "READ", (Argument("AGENT", self.alice.id), Argument("OBJECT", self.book.id))
        )
        second = self.core.create_event(
            "WRITE", (Argument("AGENT", self.alice.id), Argument("OBJECT", self.book.id))
        )
        self.assertNotEqual(first.id, second.id)
        self.assertEqual(first.roles[0].referent, second.roles[0].referent)


    def test_triple_reasoner_inspects_event_referents_without_flattening_identity(self):
        event = self.give_event()
        reasoner = TripleReasoner(self.core)
        claim = reasoner.create_triple(event, "OCCURRED_AT", self.room)
        inspected = reasoner.inspect(claim.id)
        self.assertEqual(inspected.subject, event)
        self.assertEqual(inspected.object, self.room)
        self.assertEqual(inspected.id, claim.id)

    def test_reasoning_trace_keeps_event_referent_and_claim_evidence_separate(self):
        event = self.give_event()
        reasoner = TripleReasoner(self.core)
        claim = reasoner.create_triple(event, "OCCURRED_AT", self.room)
        evidence = self.core.create_evidence(
            claim.id, EvidenceStance.SUPPORTS, "fixture", 1.0
        )
        trace = reasoner.explain(claim.id)
        self.assertEqual(trace.statement.subject, event)
        self.assertEqual(trace.evidence, (evidence,))
        self.assertEqual(self.core.get_event(event.id), event)

    def test_event_referent_is_not_expanded_into_an_implicit_action_claim(self):
        event = self.give_event()
        reasoner = TripleReasoner(self.core)
        claim = reasoner.create_triple(event, "HAS_LOCATION", self.room)
        self.assertEqual(claim.predicate, "HAS_LOCATION")
        self.assertEqual(len(self.core.propositions()), 1)
        self.assertEqual(self.core.assessment_for(claim.id), PropositionAssessment.UNKNOWN)

    def test_event_action_label_does_not_supply_a_predicate_definition(self):
        event = self.core.create_event("UNKNOWN_VERB", ())
        self.assertEqual(event.action, "UNKNOWN_VERB")
        self.assertEqual(self.core.propositions(), ())

    # Persistence and typed references

    def test_snapshot_round_trip_preserves_event_identity_and_roles(self):
        event = self.give_event()
        restored = SemanticCore.from_dict(self.core.to_dict())
        restored_event = restored.get_event(event.id)
        self.assertEqual(restored_event, event)
        self.assertEqual(restored.resolve_referent(event.id), event)

    def test_snapshot_round_trip_preserves_propositions_that_reference_events(self):
        event = self.give_event()
        occurred, evidence = self.supported_claim("OCCURRED", ("EVENT", event.id))
        restored = SemanticCore.from_dict(self.core.to_dict())
        restored_claim = restored.get_proposition(occurred.id)
        self.assertEqual(restored_claim.referent_for_role("EVENT"), event.id)
        self.assertEqual(restored.get_event(event.id), event)
        self.assertEqual(restored.get_evidence(evidence.id).proposition_id, occurred.id)

    def test_snapshot_round_trip_preserves_two_same_shaped_events_as_distinct(self):
        first = self.give_event()
        second = self.give_event()
        restored = SemanticCore.from_dict(self.core.to_dict())
        self.assertNotEqual(first.id, second.id)
        self.assertEqual({item.id for item in restored.events()}, {first.id, second.id})

    # Event-linked state and quantity change

    def quantity_state(self, owner, item, value, source):
        proposition = self.proposition(
            "HAS_QUANTITY", ("OWNER", owner.id), ("ITEM_KIND", item.id)
        )
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, source, 1.0
        )
        self.core.record_quantity_measurement(
            proposition.id, evidence.id, value, "ITEMS"
        )
        state = self.core.record_quantity_state(
            owner.id, item.id, proposition.id, evidence.id
        )
        return state, proposition, evidence

    def test_event_description_alone_does_not_change_observed_quantity_state(self):
        before, _, _ = self.quantity_state(self.alice, self.book, 2, "before")
        self.core.create_event(
            "RECEIVE",
            (
                Argument("RECIPIENT", self.alice.id),
                Argument("ITEM_KIND", self.book.id),
            ),
        )
        states = self.core.quantity_states_for(self.alice.id, self.book.id)
        self.assertEqual(states, (before,))

    def test_quantity_change_observation_links_before_after_and_occurrence_evidence(self):
        before, _, _ = self.quantity_state(self.alice, self.book, 2, "before")
        after, _, _ = self.quantity_state(self.alice, self.book, 5, "after")
        event = self.core.create_event(
            "RECEIVE",
            (
                Argument("RECIPIENT", self.alice.id),
                Argument("ITEM_KIND", self.book.id),
            ),
        )
        occurred, occurrence_evidence = self.supported_claim("OCCURRED", ("EVENT", event.id))
        observation = self.core.record_quantity_change_observation(
            before_state=before,
            after_state=after,
            event_id=event.id,
            occurrence_proposition_id=occurred.id,
            occurrence_evidence_id=occurrence_evidence.id,
        )
        self.assertEqual(observation.event_id, event.id)
        self.assertEqual(observation.before_proposition_id, before.proposition_id)
        self.assertEqual(observation.after_proposition_id, after.proposition_id)
        self.assertEqual(observation.occurrence_proposition_id, occurred.id)

    def test_quantity_change_observation_requires_supported_occurrence_evidence(self):
        before, _, _ = self.quantity_state(self.alice, self.book, 2, "before")
        after, _, _ = self.quantity_state(self.alice, self.book, 5, "after")
        event = self.core.create_event(
            "RECEIVE",
            (
                Argument("RECIPIENT", self.alice.id),
                Argument("ITEM_KIND", self.book.id),
            ),
        )
        occurred = self.proposition("OCCURRED", ("EVENT", event.id))
        with self.assertRaisesRegex(ValueError, "supporting evidence"):
            self.core.record_quantity_change_observation(
                before_state=before,
                after_state=after,
                event_id=event.id,
                occurrence_proposition_id=occurred.id,
                occurrence_evidence_id=self.core.create_evidence(
                    occurred.id, EvidenceStance.CHALLENGES, "counter", 1.0
                ).id,
            )

    def test_quantity_change_observation_requires_event_to_reference_owner_and_item(self):
        before, _, _ = self.quantity_state(self.alice, self.book, 2, "before")
        after, _, _ = self.quantity_state(self.alice, self.book, 5, "after")
        event = self.core.create_event(
            "RECEIVE", (Argument("RECIPIENT", self.bob.id),)
        )
        occurred, evidence = self.supported_claim("OCCURRED", ("EVENT", event.id))
        with self.assertRaisesRegex(ValueError, "owner and item kind"):
            self.core.record_quantity_change_observation(
                before_state=before,
                after_state=after,
                event_id=event.id,
                occurrence_proposition_id=occurred.id,
                occurrence_evidence_id=evidence.id,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
