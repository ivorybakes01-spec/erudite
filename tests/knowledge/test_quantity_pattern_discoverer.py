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

    def _quantity_state(self, value, source, *, owner=None, items=None):
        owner = owner or self.owner
        items = items or self.items
        proposition = self.core.create_proposition(
            "HAS_QUANTITY",
            (
                Argument("SUBJECT", owner.id),
                Argument("OBJECT", items.id),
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
            owner.id, items.id, proposition.id, evidence.id
        )
        return state

    def _record(
        self,
        after_value,
        *,
        action="SHIFT",
        occurrence_evidence=None,
        owner=None,
        items=None,
        before_state=None,
        role_layout=None,
    ):
        owner = owner or self.owner
        items = items or self.items
        before_state = before_state or self.before_state
        after_state = self._quantity_state(
            after_value,
            f"after-measurement-{after_value}-{len(self.core.quantity_states())}",
            owner=owner,
            items=items,
        )
        role_layout = role_layout or (
            ("AGENT", "OWNER"),
            ("ITEM_KIND", "ITEM"),
        )
        referents = {
            "OWNER": owner.id,
            "ITEM": items.id,
        }
        event_roles = []
        for role_name, participant in role_layout:
            if participant.startswith("OTHER:"):
                label = participant.split(":", 1)[1]
                if label not in referents:
                    referents[label] = self.core.create_concept(label=label).id
                referent = referents[label]
            else:
                referent = referents[participant]
            event_roles.append(Argument(role_name, referent))
        event = self.core.create_event(action, tuple(event_roles))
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
            before_state=before_state,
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


    def test_role_relationships_to_owner_and_item_kind_split_patterns(self):
        self._record(5, role_layout=(
            ("AGENT", "OWNER"),
            ("ITEM_KIND", "ITEM"),
        ))
        self._record(8, role_layout=(
            ("AGENT", "ITEM"),
            ("ITEM_KIND", "OWNER"),
        ))

        result = QuantityPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()

        self.assertEqual(len(result.groups), 2)
        self.assertTrue(all(group.hypotheses == () for group in result.groups))
        structures = {group.signature.participant_structure for group in result.groups}
        self.assertEqual(
            structures,
            {
                (("agent", "QUANTITY_OWNER"), ("item_kind", "ITEM_KIND")),
                (("agent", "ITEM_KIND"), ("item_kind", "QUANTITY_OWNER")),
            },
        )

    def test_different_entity_ids_with_same_participant_structure_share_pattern(self):
        self._record(5)
        other_owner = self.core.create_concept(label="another person")
        other_items = self.core.create_concept(label="another item kind")
        other_before = self._quantity_state(
            3, "other initial measurement", owner=other_owner, items=other_items
        )
        self._record(
            5,
            owner=other_owner,
            items=other_items,
            before_state=other_before,
        )

        result = QuantityPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()

        self.assertEqual(len(result.groups), 1)
        self.assertEqual(result.groups[0].independent_example_count, 2)
        self.assertEqual(len(result.groups[0].hypotheses), 1)

    def test_shared_other_participant_relationship_is_part_of_pattern(self):
        shared_other = (
            ("AGENT", "OWNER"),
            ("ITEM_KIND", "ITEM"),
            ("SOURCE", "OTHER:third-party"),
            ("DESTINATION", "OTHER:third-party"),
        )
        distinct_others = (
            ("AGENT", "OWNER"),
            ("ITEM_KIND", "ITEM"),
            ("SOURCE", "OTHER:source"),
            ("DESTINATION", "OTHER:destination"),
        )
        self._record(5, role_layout=shared_other)
        self._record(8, role_layout=distinct_others)

        result = QuantityPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()

        self.assertEqual(len(result.groups), 2)
        structures = {group.signature.participant_structure for group in result.groups}
        self.assertIn(
            (("agent", "QUANTITY_OWNER"), ("destination", "OTHER_0"),
             ("item_kind", "ITEM_KIND"), ("source", "OTHER_0")),
            structures,
        )
        self.assertIn(
            (("agent", "QUANTITY_OWNER"), ("destination", "OTHER_0"),
             ("item_kind", "ITEM_KIND"), ("source", "OTHER_1")),
            structures,
        )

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
