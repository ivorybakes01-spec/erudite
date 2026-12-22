import unittest

from eru.knowledge.core.acquisition_quantity_reasoner import AcquisitionQuantityReasoner
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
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


if __name__ == "__main__":
    unittest.main()
