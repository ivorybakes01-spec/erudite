from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.knowledge.stores.memory_core import (
    EpistemicStatus, LongTermMemoryStore, MemoryDraft, MemoryKind, MemoryOrigin,
)
from eru.knowledge.stores.memory_structure import (
    MemoryRelationKind, MemoryStructureStore, WaypointStatus,
)


def add_record(store, kind, content, *, source="test", origin=MemoryOrigin.TOLD):
    return store.add(MemoryDraft(
        kind, content, origin, source, EpistemicStatus.REPORTED, 0.7
    ))


class MemoryStructureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.memory = LongTermMemoryStore(Path(self.temp.name) / "memory.sqlite3")
        self.structure = MemoryStructureStore(self.memory)
        self.project = add_record(self.memory, MemoryKind.PROJECT, "Eru project")
        self.goal = add_record(self.memory, MemoryKind.GOAL, "Finish memory architecture")
        self.experience = add_record(self.memory, MemoryKind.EXPERIENCE, "A useful design lesson")

    def tearDown(self):
        self.structure.close()
        self.memory.close()
        self.temp.cleanup()

    def test_link_preserves_relation_provenance_and_epistemic_status(self):
        link = self.structure.add_link(
            self.project.id, MemoryRelationKind.WORKS_TOWARD, self.goal.id,
            origin=MemoryOrigin.USER_CONFIRMED, source="project planning",
            epistemic_status=EpistemicStatus.ADJUDICATED, importance=0.9,
        )
        self.assertEqual(link.relation, MemoryRelationKind.WORKS_TOWARD)
        self.assertEqual(link.origin, MemoryOrigin.USER_CONFIRMED)
        self.assertEqual(link.epistemic_status, EpistemicStatus.ADJUDICATED)
        self.assertEqual(link.source, "project planning")
        self.assertEqual(link.importance, 0.9)

    def test_link_requires_existing_active_endpoints(self):
        with self.assertRaises(KeyError):
            self.structure.add_link(
                self.project.id, MemoryRelationKind.RELATED_TO, "missing",
                origin=MemoryOrigin.TOLD, source="test",
            )
        self.memory.archive(self.goal.id)
        with self.assertRaises(KeyError):
            self.structure.add_link(
                self.project.id, MemoryRelationKind.WORKS_TOWARD, self.goal.id,
                origin=MemoryOrigin.TOLD, source="test",
            )

    def test_link_rejects_self_links_and_invalid_metadata(self):
        with self.assertRaisesRegex(ValueError, "itself"):
            self.structure.add_link(
                self.project.id, MemoryRelationKind.RELATED_TO, self.project.id,
                origin=MemoryOrigin.TOLD, source="test",
            )
        with self.assertRaises(ValueError):
            self.structure.add_link(
                self.project.id, MemoryRelationKind.RELATED_TO, self.goal.id,
                origin=MemoryOrigin.TOLD, source=" ",
            )
        with self.assertRaises(ValueError):
            self.structure.add_link(
                self.project.id, MemoryRelationKind.RELATED_TO, self.goal.id,
                origin=MemoryOrigin.TOLD, source="test", importance=1.1,
            )

    def test_directional_queries_are_explicit(self):
        link = self.structure.add_link(
            self.project.id, MemoryRelationKind.PART_OF, self.goal.id,
            origin=MemoryOrigin.TOLD, source="test",
        )
        self.assertEqual(self.structure.links_from(self.project.id), (link,))
        self.assertEqual(self.structure.links_to(self.goal.id), (link,))
        self.assertEqual(self.structure.links_from(self.goal.id), ())

    def test_link_retraction_preserves_history(self):
        link = self.structure.add_link(
            self.project.id, MemoryRelationKind.RELATED_TO, self.experience.id,
            origin=MemoryOrigin.TOLD, source="test",
        )
        inactive = self.structure.retract_link(link.id, note="The association was mistaken.")
        self.assertFalse(inactive.active)
        self.assertEqual(self.structure.links_from(self.project.id), ())
        self.assertEqual(
            [event.event_type for event in self.structure.link_events(link.id)],
            ["CREATED", "RETRACTED"],
        )
        self.assertEqual(
            self.structure.get_link(link.id, include_inactive=True).target_memory_id,
            self.experience.id,
        )

    def test_retracting_link_twice_is_rejected(self):
        link = self.structure.add_link(
            self.project.id, MemoryRelationKind.RELATED_TO, self.experience.id,
            origin=MemoryOrigin.TOLD, source="test",
        )
        self.structure.retract_link(link.id, note="withdrawn")
        with self.assertRaisesRegex(ValueError, "already inactive"):
            self.structure.retract_link(link.id, note="again")

    def test_traversal_follows_explicit_links_in_both_directions(self):
        link_a = self.structure.add_link(
            self.project.id, MemoryRelationKind.WORKS_TOWARD, self.goal.id,
            origin=MemoryOrigin.TOLD, source="test",
        )
        link_b = self.structure.add_link(
            self.experience.id, MemoryRelationKind.ABOUT, self.goal.id,
            origin=MemoryOrigin.TOLD, source="test",
        )
        results = self.structure.traverse(self.project.id, max_depth=2)
        by_id = {item.record.id: item for item in results}
        self.assertEqual(set(by_id), {self.goal.id, self.experience.id})
        self.assertEqual(by_id[self.goal.id].link_ids, (link_a.id,))
        self.assertEqual(by_id[self.experience.id].link_ids, (link_a.id, link_b.id))

    def test_traversal_can_filter_relationship_type(self):
        self.structure.add_link(
            self.project.id, MemoryRelationKind.WORKS_TOWARD, self.goal.id,
            origin=MemoryOrigin.TOLD, source="test",
        )
        self.structure.add_link(
            self.project.id, MemoryRelationKind.ABOUT, self.experience.id,
            origin=MemoryOrigin.TOLD, source="test",
        )
        results = self.structure.traverse(
            self.project.id, max_depth=1, relation=MemoryRelationKind.ABOUT
        )
        self.assertEqual([item.record.id for item in results], [self.experience.id])

    def test_traversal_rejects_nonpositive_bounds(self):
        with self.assertRaises(ValueError):
            self.structure.traverse(self.project.id, max_depth=0)
        with self.assertRaises(ValueError):
            self.structure.traverse(self.project.id, limit=0)

    def test_waypoint_requires_waypoint_memory_kind(self):
        with self.assertRaisesRegex(ValueError, "kind WAYPOINT"):
            self.structure.create_waypoint(self.goal.id)

    def test_waypoint_starts_planned_and_records_creation(self):
        waypoint_memory = add_record(
            self.memory, MemoryKind.WAYPOINT, "Complete memory architecture"
        )
        waypoint = self.structure.create_waypoint(
            waypoint_memory.id, target_memory_id=self.goal.id,
            due_at="2027-01-15T12:00:00+00:00",
        )
        self.assertEqual(waypoint.status, WaypointStatus.PLANNED)
        self.assertEqual(waypoint.target_memory_id, self.goal.id)
        self.assertEqual(len(self.structure.waypoint_events(waypoint_memory.id)), 1)

    def test_waypoint_due_time_requires_timezone(self):
        waypoint_memory = add_record(self.memory, MemoryKind.WAYPOINT, "A waypoint")
        with self.assertRaisesRegex(ValueError, "timezone"):
            self.structure.create_waypoint(
                waypoint_memory.id, due_at="2027-01-15T12:00:00"
            )

    def test_waypoint_transition_history_and_completion_timestamp(self):
        waypoint_memory = add_record(self.memory, MemoryKind.WAYPOINT, "A waypoint")
        self.structure.create_waypoint(waypoint_memory.id)
        active = self.structure.transition_waypoint(
            waypoint_memory.id, WaypointStatus.ACTIVE, note="Started."
        )
        self.assertEqual(active.status, WaypointStatus.ACTIVE)
        achieved = self.structure.transition_waypoint(
            waypoint_memory.id, WaypointStatus.ACHIEVED, note="Verified complete."
        )
        self.assertEqual(achieved.status, WaypointStatus.ACHIEVED)
        self.assertIsNotNone(achieved.completed_at)
        events = self.structure.waypoint_events(waypoint_memory.id)
        self.assertEqual(
            [event.new_status for event in events],
            [WaypointStatus.PLANNED, WaypointStatus.ACTIVE, WaypointStatus.ACHIEVED],
        )
        self.assertEqual(events[-1].note, "Verified complete.")

    def test_waypoint_transition_rules_reject_skipping_and_terminal_reopen(self):
        waypoint_memory = add_record(self.memory, MemoryKind.WAYPOINT, "A waypoint")
        self.structure.create_waypoint(waypoint_memory.id)
        with self.assertRaisesRegex(ValueError, "invalid waypoint transition"):
            self.structure.transition_waypoint(
                waypoint_memory.id, WaypointStatus.ACHIEVED, note="Skip"
            )
        self.structure.transition_waypoint(
            waypoint_memory.id, WaypointStatus.ACTIVE, note="Started"
        )
        self.structure.transition_waypoint(
            waypoint_memory.id, WaypointStatus.ACHIEVED, note="Done"
        )
        with self.assertRaisesRegex(ValueError, "invalid waypoint transition"):
            self.structure.transition_waypoint(
                waypoint_memory.id, WaypointStatus.ACTIVE, note="Reopen"
            )

    def test_blocked_waypoint_can_resume(self):
        waypoint_memory = add_record(self.memory, MemoryKind.WAYPOINT, "A waypoint")
        self.structure.create_waypoint(waypoint_memory.id)
        self.structure.transition_waypoint(
            waypoint_memory.id, WaypointStatus.ACTIVE, note="Started"
        )
        blocked = self.structure.transition_waypoint(
            waypoint_memory.id, WaypointStatus.BLOCKED, note="Dependency missing"
        )
        self.assertEqual(blocked.status, WaypointStatus.BLOCKED)
        resumed = self.structure.transition_waypoint(
            waypoint_memory.id, WaypointStatus.ACTIVE, note="Dependency resolved"
        )
        self.assertEqual(resumed.status, WaypointStatus.ACTIVE)

    def test_waypoint_listing_filters_status(self):
        first = add_record(self.memory, MemoryKind.WAYPOINT, "First")
        second = add_record(self.memory, MemoryKind.WAYPOINT, "Second")
        self.structure.create_waypoint(first.id)
        self.structure.create_waypoint(second.id)
        self.structure.transition_waypoint(
            second.id, WaypointStatus.ACTIVE, note="Started"
        )
        self.assertEqual(
            [item.memory.id for item in self.structure.list_waypoints(
                status=WaypointStatus.ACTIVE
            )],
            [second.id],
        )

    def test_waypoint_target_must_exist_and_not_be_self(self):
        waypoint_memory = add_record(self.memory, MemoryKind.WAYPOINT, "A waypoint")
        with self.assertRaises(KeyError):
            self.structure.create_waypoint(
                waypoint_memory.id, target_memory_id="missing"
            )
        with self.assertRaisesRegex(ValueError, "itself"):
            self.structure.create_waypoint(
                waypoint_memory.id, target_memory_id=waypoint_memory.id
            )

    def test_link_and_waypoint_data_survive_reopening_database(self):
        waypoint_memory = add_record(self.memory, MemoryKind.WAYPOINT, "Persistent waypoint")
        link = self.structure.add_link(
            self.project.id, MemoryRelationKind.RELATED_TO, waypoint_memory.id,
            origin=MemoryOrigin.TOLD, source="test",
        )
        self.structure.create_waypoint(waypoint_memory.id)
        self.structure.close()
        self.structure = MemoryStructureStore(self.memory)
        self.assertEqual(self.structure.get_link(link.id).target_memory_id, waypoint_memory.id)
        self.assertEqual(
            self.structure.get_waypoint(waypoint_memory.id).status,
            WaypointStatus.PLANNED,
        )


if __name__ == "__main__":
    unittest.main()
