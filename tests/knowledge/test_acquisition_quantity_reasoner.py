import unittest

from eru.knowledge.core.acquisition_quantity_reasoner import AcquisitionQuantityReasoner
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    PropositionAssessment,
    Quantification,
    Scope,
    SemanticCore,
)


class AcquisitionQuantityReasonerTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.owner = self.core.create_concept(label="Johnny")
        self.apples = self.core.create_concept(label="apples")
        self.start_prop = self.core.create_proposition(
            "HAS_QUANTITY",
            (Argument("SUBJECT", self.owner.id), Argument("OBJECT", self.apples.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        self.start_evidence = self.core.create_evidence(
            self.start_prop.id, EvidenceStance.SUPPORTS, "user", 1.0
        )
        self.core.record_quantity_measurement(
            self.start_prop.id, self.start_evidence.id, 3, "ITEMS"
        )
        self.starting_state = self.core.record_quantity_state(
            self.owner.id, self.apples.id, self.start_prop.id, self.start_evidence.id
        )
        event = self.core.create_event(
            "ACQUIRE",
            (
                Argument("AGENT", self.owner.id),
                Argument("ITEM_KIND", self.apples.id),
            ),
        )

        def event_claim(predicate, content):
            proposition = self.core.create_proposition(
                predicate,
                (Argument("EVENT", event.id),),
                polarity=Polarity.POSITIVE,
                scope=Scope.INDIVIDUAL,
                quantification=Quantification.NONE,
            )
            evidence = self.core.create_evidence(
                proposition.id, EvidenceStance.SUPPORTS, "user", 1.0, content=content
            )
            return proposition, evidence

        occurred, occurred_evidence = event_claim("OCCURRED", "Acquisition occurred")
        succeeded, succeeded_evidence = event_claim("SUCCEEDED", "Acquisition succeeded")
        amount, amount_evidence = event_claim("ACQUISITION_AMOUNT", "Four apples acquired")
        self.core.record_quantity_measurement(
            amount.id, amount_evidence.id, 4, "ITEMS"
        )
        self.transition = self.core.record_acquisition_transition(
            starting_state=self.starting_state,
            event_id=event.id,
            occurrence_proposition_id=occurred.id,
            occurrence_evidence_id=occurred_evidence.id,
            success_proposition_id=succeeded.id,
            success_evidence_id=succeeded_evidence.id,
            amount_proposition_id=amount.id,
            amount_evidence_id=amount_evidence.id,
        )

    def _add_acquisition(self, amount_value, description, starting_state=None):
        event = self.core.create_event(
            "ACQUIRE",
            (Argument("AGENT", self.owner.id), Argument("ITEM_KIND", self.apples.id)),
        )
        def claim(predicate, content):
            proposition = self.core.create_proposition(
                predicate, (Argument("EVENT", event.id),),
                polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
                quantification=Quantification.NONE,
            )
            evidence = self.core.create_evidence(
                proposition.id, EvidenceStance.SUPPORTS, "user", 1.0, content=content
            )
            return proposition, evidence
        occurred, occurred_evidence = claim("OCCURRED", description+" occurred")
        succeeded, succeeded_evidence = claim("SUCCEEDED", description+" succeeded")
        amount, amount_evidence = claim("ACQUISITION_AMOUNT", description)
        self.core.record_quantity_measurement(amount.id, amount_evidence.id, amount_value, "ITEMS")
        return self.core.record_acquisition_transition(
            starting_state=starting_state or self.starting_state,
            event_id=event.id,
            occurrence_proposition_id=occurred.id, occurrence_evidence_id=occurred_evidence.id,
            success_proposition_id=succeeded.id, success_evidence_id=succeeded_evidence.id,
            amount_proposition_id=amount.id, amount_evidence_id=amount_evidence.id,
        )

    def test_successful_acquisition_adds_to_starting_quantity(self):
        result = AcquisitionQuantityReasoner(self.core).evaluate(self.transition)
        self.assertEqual(str(result.value), "7")
        self.assertEqual(result.unit, "ITEMS")
        self.assertTrue(result.verify(self.core))
        self.assertEqual(self.core.quantity_states_for(self.owner.id, self.apples.id), (self.starting_state,))

    def test_result_verification_fails_if_acquisition_is_later_challenged(self):
        result = AcquisitionQuantityReasoner(self.core).evaluate(self.transition)
        self.core.create_evidence(
            self.transition.success_proposition_id,
            EvidenceStance.CHALLENGES,
            "contrary source",
            1.0,
        )
        self.assertFalse(result.verify(self.core))

    def test_rejects_unregistered_transition(self):
        from dataclasses import replace
        fake = replace(self.transition, event_id=type(self.transition.event_id)("missing"))
        with self.assertRaisesRegex(ValueError, "not registered"):
            AcquisitionQuantityReasoner(self.core).evaluate(fake)

    def test_derive_persists_a_verifiable_quantity_state(self):
        derived = AcquisitionQuantityReasoner(self.core).derive(self.transition)
        self.assertEqual(str(derived.value), "7")
        self.assertEqual(derived.unit, "ITEMS")
        self.assertTrue(derived.verify(self.core))
        self.assertEqual(
            self.core.quantity_states_for(self.owner.id, self.apples.id),
            (self.starting_state,),
        )
        self.assertEqual(
            self.core.derived_quantity_states_for(self.owner.id, self.apples.id),
            (derived,),
        )
        self.assertIs(
            self.core.assessment_for(derived.conclusion_proposition_id),
            PropositionAssessment.INFERRED,
        )
        derivation = self.core.get_derivation(derived.derivation_id)
        self.assertEqual(derivation.rule, "ACQUISITION_QUANTITY_ADDITION_V1")
        self.assertEqual(
            derivation.premises,
            (
                self.transition.starting_proposition_id,
                self.transition.amount_proposition_id,
                self.transition.occurrence_proposition_id,
                self.transition.success_proposition_id,
            ),
        )

    def test_reapplying_same_transition_does_not_double_count(self):
        reasoner = AcquisitionQuantityReasoner(self.core)
        first = reasoner.derive(self.transition)
        second = reasoner.derive(self.transition)
        self.assertEqual(first, second)
        self.assertEqual(len(self.core.derived_quantity_states()), 1)
        self.assertEqual(len(self.core.derivations_for(first.conclusion_proposition_id)), 1)

    def test_chained_acquisitions_use_prior_derived_state(self):
        first = AcquisitionQuantityReasoner(self.core).derive(self.transition)
        second_transition = self._add_acquisition(2, "Two more apples acquired", first)
        second = AcquisitionQuantityReasoner(self.core).derive(second_transition)
        self.assertEqual(str(first.value), "7")
        self.assertEqual(str(second.value), "9")
        self.assertTrue(first.verify(self.core))
        self.assertTrue(second.verify(self.core))
        self.assertEqual(second.transition.starting_derived_state_id, first.id)

    def test_chained_quantity_snapshot_round_trip(self):
        first = AcquisitionQuantityReasoner(self.core).derive(self.transition)
        second_transition = self._add_acquisition(2, "Two more apples acquired", first)
        AcquisitionQuantityReasoner(self.core).derive(second_transition)
        restored = SemanticCore.from_dict(self.core.to_dict())
        states = restored.derived_quantity_states()
        self.assertEqual([str(item.value) for item in states], ["7", "9"])
        self.assertTrue(all(item.verify(restored) for item in states))

    def test_chained_snapshot_restores_when_states_are_out_of_order(self):
        first = AcquisitionQuantityReasoner(self.core).derive(self.transition)
        second_transition = self._add_acquisition(2, "Two more apples acquired", first)
        second = AcquisitionQuantityReasoner(self.core).derive(second_transition)

        snapshot = self.core.to_dict()
        snapshot["derived_quantity_states"] = list(
            reversed(snapshot["derived_quantity_states"])
        )
        restored = SemanticCore.from_dict(snapshot)

        states = restored.derived_quantity_states()
        self.assertEqual([str(item.value) for item in states], ["7", "9"])
        self.assertTrue(all(item.verify(restored) for item in states))
        self.assertEqual(states[1].transition.starting_derived_state_id, states[0].id)

    def test_chained_state_fails_when_earlier_acquisition_is_challenged(self):
        first = AcquisitionQuantityReasoner(self.core).derive(self.transition)
        second_transition = self._add_acquisition(2, "Two more apples acquired", first)
        second = AcquisitionQuantityReasoner(self.core).derive(second_transition)
        self.core.create_evidence(
            self.transition.success_proposition_id,
            EvidenceStance.CHALLENGES, "contrary source", 1.0,
        )
        self.assertFalse(first.verify(self.core))
        self.assertFalse(second.verify(self.core))

    def test_derived_quantity_state_survives_snapshot_round_trip(self):
        derived = AcquisitionQuantityReasoner(self.core).derive(self.transition)
        restored = SemanticCore.from_dict(self.core.to_dict())
        restored_states = restored.derived_quantity_states()
        self.assertEqual(len(restored_states), 1)
        restored_state = restored_states[0]
        self.assertEqual(restored_state.value, derived.value)
        self.assertEqual(restored_state.unit, derived.unit)
        self.assertTrue(restored_state.verify(restored))

    def test_derived_state_verification_fails_after_success_is_challenged(self):
        derived = AcquisitionQuantityReasoner(self.core).derive(self.transition)
        self.core.create_evidence(
            self.transition.success_proposition_id,
            EvidenceStance.CHALLENGES,
            "contrary source",
            1.0,
        )
        self.assertFalse(derived.verify(self.core))


    def _record_generic_quantity_change(self, after_value):
        from eru.knowledge.core.quantity_difference_reasoner import QuantityDifferenceReasoner

        after_prop = self.core.create_proposition(
            "HAS_QUANTITY",
            (Argument("SUBJECT", self.owner.id), Argument("OBJECT", self.apples.id)),
            polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        after_evidence = self.core.create_evidence(
            after_prop.id, EvidenceStance.SUPPORTS, "observer", 1.0
        )
        self.core.record_quantity_measurement(
            after_prop.id, after_evidence.id, after_value, "ITEMS"
        )
        after_state = self.core.record_quantity_state(
            self.owner.id, self.apples.id, after_prop.id, after_evidence.id
        )
        event = self.core.create_event(
            "SOMETHING_HAPPENED",
            (Argument("PARTICIPANT", self.owner.id), Argument("ITEM_KIND", self.apples.id)),
        )
        occurred = self.core.create_proposition(
            "OCCURRED", (Argument("EVENT", event.id),),
            polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        occurred_evidence = self.core.create_evidence(
            occurred.id, EvidenceStance.SUPPORTS, "observer", 1.0
        )
        observation = self.core.record_quantity_change_observation(
            before_state=self.starting_state,
            after_state=after_state,
            event_id=event.id,
            occurrence_proposition_id=occurred.id,
            occurrence_evidence_id=occurred_evidence.id,
        )
        return QuantityDifferenceReasoner(self.core), observation, occurred.id

    def test_generic_quantity_difference_is_after_minus_before(self):
        reasoner, observation, _ = self._record_generic_quantity_change(7)
        result = reasoner.evaluate(observation)
        self.assertEqual(str(result.before_value), "3")
        self.assertEqual(str(result.after_value), "7")
        self.assertEqual(str(result.difference), "4")
        self.assertEqual(result.unit, "ITEMS")
        self.assertEqual(result.trace.expression, "after - before")
        self.assertTrue(result.verify(self.core))

    def test_generic_quantity_difference_can_be_negative(self):
        reasoner, observation, _ = self._record_generic_quantity_change(1)
        result = reasoner.evaluate(observation)
        self.assertEqual(str(result.difference), "-2")
        self.assertTrue(result.verify(self.core))

    def test_generic_quantity_difference_fails_if_evidence_is_challenged(self):
        reasoner, observation, occurred_id = self._record_generic_quantity_change(7)
        result = reasoner.evaluate(observation)
        self.core.create_evidence(
            occurred_id, EvidenceStance.CHALLENGES, "contrary source", 1.0
        )
        self.assertFalse(result.verify(self.core))
        with self.assertRaisesRegex(ValueError, "occurrence evidence"):
            reasoner.evaluate(observation)

    def test_generic_quantity_change_observation_records_before_and_after(self):
        from eru.knowledge.core.semantic_core import EventId

        after_prop = self.core.create_proposition(
            "HAS_QUANTITY",
            (Argument("SUBJECT", self.owner.id), Argument("OBJECT", self.apples.id)),
            polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        after_evidence = self.core.create_evidence(
            after_prop.id, EvidenceStance.SUPPORTS, "observer", 1.0
        )
        self.core.record_quantity_measurement(after_prop.id, after_evidence.id, 7, "ITEMS")
        after_state = self.core.record_quantity_state(
            self.owner.id, self.apples.id, after_prop.id, after_evidence.id
        )
        event = self.core.create_event(
            "SOMETHING_HAPPENED",
            (Argument("PARTICIPANT", self.owner.id), Argument("ITEM_KIND", self.apples.id)),
        )
        occurred = self.core.create_proposition(
            "OCCURRED", (Argument("EVENT", event.id),),
            polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        occurred_evidence = self.core.create_evidence(
            occurred.id, EvidenceStance.SUPPORTS, "observer", 1.0
        )

        observation = self.core.record_quantity_change_observation(
            before_state=self.starting_state,
            after_state=after_state,
            event_id=event.id,
            occurrence_proposition_id=occurred.id,
            occurrence_evidence_id=occurred_evidence.id,
        )

        self.assertEqual(observation.owner_id, self.owner.id)
        self.assertEqual(observation.item_kind_id, self.apples.id)
        self.assertEqual(observation.event_id, event.id)
        self.assertEqual(observation.before_proposition_id, self.starting_state.proposition_id)
        self.assertEqual(observation.after_proposition_id, after_state.proposition_id)
        self.assertEqual(self.core.quantity_change_observations(), (observation,))

    def test_quantity_change_observation_snapshot_round_trip(self):
        after_prop = self.core.create_proposition(
            "HAS_QUANTITY",
            (Argument("SUBJECT", self.owner.id), Argument("OBJECT", self.apples.id)),
            polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        after_evidence = self.core.create_evidence(
            after_prop.id, EvidenceStance.SUPPORTS, "observer", 1.0
        )
        self.core.record_quantity_measurement(after_prop.id, after_evidence.id, 7, "ITEMS")
        after_state = self.core.record_quantity_state(
            self.owner.id, self.apples.id, after_prop.id, after_evidence.id
        )
        occurred_prop = self.core.get_proposition(self.transition.occurrence_proposition_id)
        event = self.core.get_event(self.transition.event_id)
        observation = self.core.record_quantity_change_observation(
            before_state=self.starting_state,
            after_state=after_state,
            event_id=event.id,
            occurrence_proposition_id=occurred_prop.id,
            occurrence_evidence_id=self.transition.occurrence_evidence_id,
        )

        restored = SemanticCore.from_dict(self.core.to_dict())
        restored_observations = restored.quantity_change_observations()
        self.assertEqual(len(restored_observations), 1)
        self.assertEqual(restored_observations[0].id, observation.id)
        self.assertEqual(
            restored_observations[0].before_proposition_id,
            observation.before_proposition_id,
        )
        self.assertEqual(
            restored_observations[0].after_proposition_id,
            observation.after_proposition_id,
        )

if __name__ == "__main__":
    unittest.main()
