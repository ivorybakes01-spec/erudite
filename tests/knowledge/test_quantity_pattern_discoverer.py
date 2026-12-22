from __future__ import annotations

import unittest

from eru.knowledge.core.hypotheses import HypothesisRegistry, HypothesisStatus
from eru.knowledge.core.quantity_pattern_discoverer import QuantityPatternDiscoverer
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
    SemanticCore,
)


class QuantityPatternDiscovererTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.hypotheses = HypothesisRegistry()
        self.owner = self.core.create_concept(label="person")
        self.items = self.core.create_concept(label="objects")
        self.before_state = self._quantity_state(3, "initial measurement")

    def _quantity_state(self, value, source):
        proposition = self.core.create_proposition(
            "HAS_QUANTITY",
            (
                Argument("SUBJECT", self.owner.id),
                Argument("OBJECT", self.items.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, source, 1.0
        )
        self.core.record_quantity_measurement(
            proposition.id, evidence.id, value, "ITEMS"
        )
        state = self.core.record_quantity_state(
            self.owner.id, self.items.id, proposition.id, evidence.id
        )
        return state

    def _record(self, after_value, *, action="SHIFT", occurrence_evidence=None):
        after_state = self._quantity_state(
            after_value, f"after-measurement-{after_value}-{len(self.core.quantity_states())}"
        )
        event = self.core.create_event(
            action,
            (
                Argument("AGENT", self.owner.id),
                Argument("ITEM_KIND", self.items.id),
            ),
        )
        occurred = self.core.create_proposition(
            "OCCURRED",
            (Argument("EVENT", event.id),),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        if occurrence_evidence is None:
            occurrence_evidence = self.core.create_evidence(
                occurred.id,
                EvidenceStance.SUPPORTS,
                f"event-observation-{len(self.core.quantity_change_observations())}",
                1.0,
            )
        observation = self.core.record_quantity_change_observation(
            before_state=self.before_state,
            after_state=after_state,
            event_id=event.id,
            occurrence_proposition_id=occurred.id,
            occurrence_evidence_id=occurrence_evidence.id,
        )
        return observation, occurrence_evidence

    def test_repeated_pattern_creates_provisional_association(self):
        self._record(5)
        self._record(8)

        result = QuantityPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()

        self.assertEqual(len(result.groups), 1)
        group = result.groups[0]
        self.assertEqual(group.increase_count, 2)
        self.assertEqual(group.decrease_count, 0)
        self.assertEqual(group.independent_example_count, 2)
        self.assertEqual(len(group.hypotheses), 1)
        hypothesis = group.hypotheses[0]
        self.assertEqual(hypothesis.status, HypothesisStatus.SUPPORTED)
        self.assertIn("observed alongside", hypothesis.interpretation)
        self.assertNotIn("caused", hypothesis.interpretation.lower())
        self.assertNotIn("ACQUIRE", hypothesis.interpretation)

    def test_counterexample_challenges_candidate_without_erasing_it(self):
        self._record(5)
        self._record(8)
        self._record(1)

        group = QuantityPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover().groups[0]

        self.assertEqual(group.increase_count, 2)
        self.assertEqual(group.decrease_count, 1)
        self.assertEqual(len(group.hypotheses), 1)
        self.assertEqual(group.hypotheses[0].status, HypothesisStatus.CHALLENGED)
        stances = {item.stance for item in group.hypotheses[0].evidence}
        self.assertEqual(stances, {"SUPPORTS", "CHALLENGES"})

    def test_one_example_does_not_create_a_hypothesis(self):
        self._record(5)
        group = QuantityPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover().groups[0]
        self.assertEqual(group.independent_example_count, 1)
        self.assertEqual(group.hypotheses, ())
        self.assertEqual(self.hypotheses.all(), ())

    def test_reused_occurrence_evidence_does_not_count_as_independent_examples(self):
        first, evidence = self._record(5)
        after_state = self._quantity_state(7, "another after measurement")
        # Reusing evidence for a different occurrence proposition is invalid,
        # so create a second observation of the same original event instead.
        original_event = self.core.get_event(first.event_id)
        self.core.record_quantity_change_observation(
            before_state=self.before_state,
            after_state=after_state,
            event_id=original_event.id,
            occurrence_proposition_id=self.core.get_proposition(first.occurrence_proposition_id).id,
            occurrence_evidence_id=evidence.id,
        )

        group = QuantityPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover().groups[0]
        self.assertEqual(group.total_observation_count, 2)
        self.assertEqual(group.independent_example_count, 1)
        self.assertEqual(group.hypotheses, ())

    def test_conflicting_directions_for_same_occurrence_evidence_are_not_independent(self):
        first, evidence = self._record(5)
        event = self.core.get_event(first.event_id)
        occurred = self.core.get_proposition(first.occurrence_proposition_id)
        lower_state = self._quantity_state(1, "lower after measurement")
        self.core.record_quantity_change_observation(
            before_state=self.before_state,
            after_state=lower_state,
            event_id=event.id,
            occurrence_proposition_id=occurred.id,
            occurrence_evidence_id=evidence.id,
        )

        group = QuantityPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover().groups[0]
        self.assertEqual(group.independent_example_count, 0)
        self.assertEqual(group.conflicting_evidence_ids, (str(evidence.id),))
        self.assertEqual(group.hypotheses, ())

    def test_discovery_is_idempotent(self):
        self._record(5)
        self._record(8)
        discoverer = QuantityPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        )
        first = discoverer.discover()
        second = discoverer.discover()
        self.assertEqual(len(self.hypotheses.all()), 1)
        self.assertEqual(first.groups[0].hypotheses, second.groups[0].hypotheses)


    def test_unchanged_quantity_is_a_distinct_observed_outcome(self):
        self._record(3)
        self._record(3)

        group = QuantityPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover().groups[0]

        self.assertEqual(group.unchanged_count, 2)
        self.assertEqual(group.increase_count, 0)
        self.assertEqual(group.decrease_count, 0)
        self.assertEqual(len(group.unchanged_observation_ids), 2)
        self.assertEqual(len(group.hypotheses), 1)
        self.assertIn("unchanged", group.hypotheses[0].interpretation)
        self.assertEqual(group.hypotheses[0].status, HypothesisStatus.SUPPORTED)

    def test_minimum_examples_must_be_an_integer_of_at_least_two(self):
        for invalid in (True, 1, 2.5, "2"):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(ValueError, "integer of at least 2"):
                    QuantityPatternDiscoverer(
                        self.core, self.hypotheses, minimum_examples=invalid
                    )

    def test_different_event_actions_are_not_merged(self):
        self._record(5, action="SHIFT")
        self._record(8, action="TRANSFER")
        result = QuantityPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()
        self.assertEqual(len(result.groups), 2)
        self.assertTrue(all(group.hypotheses == () for group in result.groups))


if __name__ == "__main__":
    unittest.main()
