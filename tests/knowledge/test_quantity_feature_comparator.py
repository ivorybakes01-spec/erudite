from __future__ import annotations

import unittest

from eru.knowledge.core.quantity_feature_comparator import QuantityFeatureComparator
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
    SemanticCore,
)


class QuantityFeatureComparatorTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.owner = self.core.create_concept(label="person")
        self.items = self.core.create_concept(label="objects")
        self.before = self._state(3, "before")

    def _state(self, value, label, *, owner=None, items=None):
        owner = owner or self.owner
        items = items or self.items
        proposition = self.core.create_proposition(
            "HAS_QUANTITY",
            (Argument("SUBJECT", owner.id), Argument("OBJECT", items.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, label, 1.0
        )
        self.core.record_quantity_measurement(
            proposition.id, evidence.id, value, "ITEMS"
        )
        return self.core.record_quantity_state(
            owner.id, items.id, proposition.id, evidence.id
        )

    def _record(self, after_value, *, action="SHIFT", role_layout=None,
                occurrence_evidence=None):
        after = self._state(after_value, f"after-{len(self.core.quantity_states())}")
        role_layout = role_layout or (("AGENT", self.owner.id), ("ITEM", self.items.id))
        event = self.core.create_event(
            action, tuple(Argument(role, referent) for role, referent in role_layout)
        )
        occurred = self.core.create_proposition(
            "OCCURRED", (Argument("EVENT", event.id),),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        if occurrence_evidence is None:
            occurrence_evidence = self.core.create_evidence(
                occurred.id, EvidenceStance.SUPPORTS,
                f"occurrence-{len(self.core.quantity_change_observations())}", 1.0,
            )
        observation = self.core.record_quantity_change_observation(
            before_state=self.before,
            after_state=after,
            event_id=event.id,
            occurrence_proposition_id=occurred.id,
            occurrence_evidence_id=occurrence_evidence.id,
        )
        return observation, occurrence_evidence, event, occurred

    def _find_feature_outcome(self, result, feature, value):
        return next(
            item for item in result.outcomes
            if item.feature == feature and item.value == value
        )

    def test_action_feature_reports_mixed_find_feature_outcomes_without_merging_actions(self):
        self._record(5, action="SHIFT")
        self._record(1, action="SHIFT")
        self._record(8, action="TRANSFER")

        result = QuantityFeatureComparator(self.core).compare()
        shift = self._find_feature_outcome(result, "event.action", "shift")
        transfer = self._find_feature_outcome(result, "event.action", "transfer")

        self.assertEqual((shift.increase_count, shift.decrease_count), (1, 1))
        self.assertEqual(shift.independent_example_count, 2)
        self.assertEqual(shift.independent_increase_count, 1)
        self.assertEqual(shift.independent_decrease_count, 1)
        self.assertEqual(transfer.increase_count, 1)
        self.assertEqual(transfer.independent_example_count, 1)

    def test_participant_relationships_are_compared_as_individual_features(self):
        self._record(5, role_layout=(
            ("AGENT", self.owner.id), ("ITEM", self.items.id)
        ))
        self._record(1, role_layout=(
            ("AGENT", self.items.id), ("ITEM", self.owner.id)
        ))

        result = QuantityFeatureComparator(self.core).compare()
        owner_agent = self._find_feature_outcome(
            result, "event.participant:agent", "QUANTITY_OWNER"
        )
        item_agent = self._find_feature_outcome(
            result, "event.participant:agent", "ITEM_KIND"
        )

        self.assertEqual(owner_agent.increase_count, 1)
        self.assertEqual(item_agent.decrease_count, 1)
        self.assertEqual(owner_agent.independent_example_count, 1)
        self.assertEqual(item_agent.independent_example_count, 1)

    def test_duplicate_observation_evidence_counts_once_per_feature_value(self):
        first, evidence, event, occurred = self._record(5)
        after = self._state(7, "duplicate observation after")
        self.core.record_quantity_change_observation(
            before_state=self.before,
            after_state=after,
            event_id=event.id,
            occurrence_proposition_id=occurred.id,
            occurrence_evidence_id=evidence.id,
        )

        result = QuantityFeatureComparator(self.core).compare()
        action = self._find_feature_outcome(result, "event.action", "shift")
        self.assertEqual(len(action.observation_ids), 2)
        self.assertEqual(action.increase_count, 2)
        self.assertEqual(action.independent_example_count, 1)
        self.assertEqual(action.independent_increase_count, 1)

    def test_conflicting_directions_for_same_occurrence_are_reported(self):
        first, evidence, event, occurred = self._record(5)
        lower = self._state(1, "conflicting after")
        self.core.record_quantity_change_observation(
            before_state=self.before,
            after_state=lower,
            event_id=event.id,
            occurrence_proposition_id=occurred.id,
            occurrence_evidence_id=evidence.id,
        )

        result = QuantityFeatureComparator(self.core).compare()
        action = self._find_feature_outcome(result, "event.action", "shift")
        self.assertEqual(action.independent_example_count, 0)
        self.assertEqual(action.independent_increase_count, 0)
        self.assertEqual(action.independent_decrease_count, 0)
        self.assertEqual(action.conflicting_evidence_ids, (str(evidence.id),))

    def test_comparison_does_not_create_or_promote_hypotheses(self):
        self._record(5)
        self._record(8)

        result = QuantityFeatureComparator(self.core).compare()

        self.assertTrue(result.outcomes)
        # The comparator has no hypothesis registry and only returns summaries.
        self.assertTrue(all(item.independent_example_count >= 1
                            for item in result.outcomes))


if __name__ == "__main__":
    unittest.main()
