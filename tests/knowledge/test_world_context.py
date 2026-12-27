from __future__ import annotations

import unittest

from eru.knowledge.core.world_context import (
    ActionActor,
    AttributionKind,
    WorldContextEngine,
)
from eru.knowledge.core.world_model import WorldModel


class WorldContextEngineTests(unittest.TestCase):
    def setUp(self):
        self.world = WorldModel("context-world")
        self.first, _ = self.world.observe(
            {"door": "closed", "lamp": "off"}, source="environment"
        )
        self.context = WorldContextEngine(self.world)

    def test_context_tracks_changes_with_observation_provenance(self):
        second, _ = self.world.observe(
            {"door": "open", "lamp": "off"}, source="environment"
        )

        view = self.context.build()

        self.assertEqual(view.current_observation.id, second.id)
        self.assertEqual(len(view.changes), 1)
        change = view.changes[0]
        self.assertEqual(change.key, "door")
        self.assertEqual(change.previous_value, "closed")
        self.assertEqual(change.current_value, "open")
        self.assertEqual(change.before_observation_id, self.first.id)
        self.assertEqual(change.after_observation_id, second.id)

    def test_repeated_context_builds_do_not_duplicate_indexed_changes(self):
        self.world.observe(
            {"door": "open", "lamp": "off"}, source="environment"
        )

        first_view = self.context.build()
        second_view = self.context.build()

        self.assertEqual(first_view.changes, second_view.changes)
        self.assertEqual(len(second_view.changes), 1)

    def test_omitted_keys_are_not_interpreted_as_deletions(self):
        self.world.observe({"door": "closed"}, source="partial-sensor")

        view = self.context.build()

        self.assertEqual(view.changes, ())

    def test_action_is_context_not_automatic_causal_proof(self):
        action = self.context.record_action("open door", actor=ActionActor.SELF)
        second, _ = self.world.observe(
            {"door": "open", "lamp": "off"}, source="environment"
        )
        self.context.complete_action(action.id, second.id)

        view = self.context.build()

        self.assertEqual(view.actions[0].description, "open door")
        self.assertEqual(view.attributions, ())

    def test_attribution_requires_explicit_evidence_and_linked_self_action(self):
        action = self.context.record_action("open door")
        second, _ = self.world.observe(
            {"door": "open", "lamp": "off"}, source="environment"
        )
        self.context.complete_action(action.id, second.id)
        attribution = self.context.propose_attribution(
            "door", self.first.id, second.id, AttributionKind.SELF,
            explanation="The action and resulting observation support this proposal.",
            evidence_observation_ids=(self.first.id, second.id),
            action_ids=(action.id,),
        )

        self.assertEqual(attribution.kind, AttributionKind.SELF)
        self.assertIn(attribution, self.context.build().attributions)

    def test_attribution_rejects_temporal_only_or_missing_action_evidence(self):
        second, _ = self.world.observe(
            {"door": "open", "lamp": "off"}, source="environment"
        )
        with self.assertRaises(ValueError):
            self.context.propose_attribution(
                "door", self.first.id, second.id, AttributionKind.SELF,
                explanation="It happened after my turn.",
                evidence_observation_ids=(self.first.id, second.id),
            )

    def test_focus_filters_changes_and_attributions(self):
        second, _ = self.world.observe(
            {"door": "open", "lamp": "on"}, source="environment"
        )
        view = self.context.build(focused_keys=("door",))
        self.assertEqual([item.key for item in view.changes], ["door"])
        self.assertEqual(view.focused_keys, ("door",))
        self.assertEqual(view.current_observation.id, second.id)

    def test_context_window_is_bounded_without_discarding_world_history(self):
        for index in range(5):
            self.world.observe({"door": f"state-{index}"}, source="environment")

        view = self.context.build(recent_limit=2)

        self.assertEqual(len(view.recent_observations), 2)
        self.assertEqual(view.omitted_observation_count, 4)
        self.assertEqual(len(self.world.observations()), 6)

    def test_context_ledger_round_trip(self):
        action = self.context.record_action("toggle lamp")
        second, _ = self.world.observe(
            {"door": "closed", "lamp": "on"}, source="environment"
        )
        self.context.complete_action(action.id, second.id)
        attribution = self.context.propose_attribution(
            "lamp", self.first.id, second.id, AttributionKind.SELF,
            explanation="The recorded toggle and observed lamp change support this proposal.",
            evidence_observation_ids=(self.first.id, second.id),
            action_ids=(action.id,),
        )
        restored = WorldContextEngine.from_dict(self.world, self.context.to_dict())

        self.assertEqual(restored.actions(), self.context.actions())
        self.assertEqual(restored.attributions(), (attribution,))
        self.assertEqual(restored.build().actions, self.context.build().actions)

    def test_context_rejects_a_world_from_another_environment(self):
        payload = self.context.to_dict()
        with self.assertRaises(ValueError):
            WorldContextEngine.from_dict(WorldModel("other"), payload)


if __name__ == "__main__":
    unittest.main()
