"""Capability tests for conservative semantic consistency checking."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.knowledge.graph.graph import KnowledgeGraph
from eru.language.lexicon import Lexicon
from eru.knowledge.stores.memory import MemoryStore, STATUS_RETRACTED
from eru.language.parser import Triple
from eru.semantics.semantic import (
    AmbiguousInterpretation,
    Entity,
    EntityComposition,
    Negation,
    Proposition,
    SemanticLink,
    SemanticResult,
    SemanticStatus,
)
from eru.semantics.semantic_composer import SemanticComposer
from eru.semantics.semantic_consistency import (
    ConsistencyState,
    EntityAlignment,
    SemanticConsistency,
)


class SemanticConsistencyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.composer = SemanticComposer()
        self.consistency = SemanticConsistency()

    def compare_text(self, left: str, right: str, graph=None, memory=None):
        return self.consistency.check(
            self.composer.compose_text(left),
            self.composer.compose_text(right),
            graph=graph,
            memory=memory,
        )

    def test_identical_propositions_are_consistent(self) -> None:
        result = self.compare_text("The car is red.", "The car is red.")

        self.assertEqual(result.state, ConsistencyState.CONSISTENT)
        self.assertEqual(result.pairings[0].subject_alignment, EntityAlignment.MATCHED)
        self.assertTrue(any("same explicit relation" in line for line in result.pairings[0].evidence))

    def test_repeated_composed_property_is_consistent(self) -> None:
        result = self.compare_text("The car is red.", "A car is red.")

        self.assertEqual(result.state, ConsistencyState.CONSISTENT)
        self.assertTrue(any("same normalized object/value" in line for line in result.pairings[0].evidence))

    def test_explicit_negation_of_same_property_is_contradictory(self) -> None:
        positive = self.composer.compose_text("The car is red.")
        negative = self.composer.compose_text("The car is not red.")

        self.assertIsInstance(negative.meaning.readings[0].meaning, Negation)
        self.assertEqual(
            negative.meaning.readings[0].structure.children[2].role,
            "NEGATION",
        )
        result = self.consistency.check(positive, negative)

        self.assertEqual(result.state, ConsistencyState.CONTRADICTORY)
        self.assertTrue(any("explicitly negates" in line for line in result.pairings[0].evidence))

    def test_explicit_negation_of_spatial_relation_is_contradictory(self) -> None:
        result = self.compare_text(
            "The dog is near the house.",
            "The dog is not near the house.",
        )

        self.assertEqual(result.state, ConsistencyState.CONTRADICTORY)
        self.assertEqual(result.comparison.normalized_left[0].relation, "NEAR")

    def test_different_entities_are_not_contradictory(self) -> None:
        result = self.compare_text("The car is red.", "The house is blue.")

        self.assertEqual(result.state, ConsistencyState.UNKNOWN)
        self.assertEqual(result.pairings[0].subject_alignment, EntityAlignment.UNKNOWN)
        self.assertNotEqual(result.state, ConsistencyState.CONTRADICTORY)

    def test_different_possessors_do_not_align_as_the_same_entity(self) -> None:
        johns_car = EntityComposition(
            Entity("CAR"),
            relations=(
                SemanticLink(
                    "POSSESSOR",
                    Entity("JOHN"),
                    "STRUCTURALLY_SUPPORTED",
                ),
            ),
        )
        marys_car = EntityComposition(
            Entity("CAR"),
            relations=(
                SemanticLink(
                    "POSSESSOR",
                    Entity("MARY"),
                    "STRUCTURALLY_SUPPORTED",
                ),
            ),
        )
        left = SemanticResult(
            SemanticStatus.ASSERTED,
            Proposition(johns_car, "HAS_PROPERTY", Entity("RED")),
        )
        right = SemanticResult(
            SemanticStatus.ASSERTED,
            Proposition(marys_car, "HAS_PROPERTY", Entity("BLUE")),
        )

        result = self.consistency.check(left, right)

        self.assertEqual(result.state, ConsistencyState.UNKNOWN)
        self.assertEqual(result.pairings[0].subject_alignment, EntityAlignment.UNKNOWN)

    def test_different_relations_can_coexist(self) -> None:
        near = SemanticResult(
            SemanticStatus.ASSERTED,
            Proposition(Entity("DOG"), "NEAR", Entity("HOUSE")),
        )
        owns = SemanticResult(
            SemanticStatus.ASSERTED,
            Proposition(Entity("DOG"), "OWNS", Entity("HOUSE")),
        )

        result = self.consistency.check(near, owns)

        self.assertEqual(result.state, ConsistencyState.CONSISTENT)
        self.assertTrue(any("different explicit relations" in line for line in result.pairings[0].evidence))

    def test_different_property_values_are_unknown_without_incompatibility(self) -> None:
        result = self.compare_text("The car is red.", "The car is blue.")

        self.assertEqual(result.state, ConsistencyState.UNKNOWN)
        self.assertTrue(any("no explicit incompatibility" in line for line in result.pairings[0].evidence))

    def test_registered_incompatibility_is_used_for_same_property_slot(self) -> None:
        graph = KnowledgeGraph()
        graph.teach_triple(
            Triple("RED", "INCOMPATIBLE_WITH", "BLUE"),
            "explicitly registered incompatible values",
        )

        result = self.compare_text("The car is red.", "The car is blue.", graph)

        self.assertEqual(result.state, ConsistencyState.CONTRADICTORY)
        self.assertTrue(any("explicitly registers" in line for line in result.pairings[0].evidence))

    def test_incompatibility_registration_is_symmetric(self) -> None:
        graph = KnowledgeGraph()
        graph.teach_triple(
            Triple("BLUE", "INCOMPATIBLE_WITH", "RED"),
            "explicitly registered incompatible values",
        )

        result = self.compare_text("The car is red.", "The car is blue.", graph)

        self.assertEqual(result.state, ConsistencyState.CONTRADICTORY)

    def test_unknown_vocabulary_does_not_create_incompatibility(self) -> None:
        result = self.compare_text("The zorp is flarn.", "The zorp is blarg.")

        self.assertEqual(result.state, ConsistencyState.UNKNOWN)
        self.assertTrue(any("no explicit incompatibility" in line for line in result.pairings[0].evidence))

    def test_ambiguous_reading_pairings_are_not_collapsed(self) -> None:
        proposition = Proposition(
            Entity("DOG"),
            "HAS_PROPERTY",
            Entity("RED"),
            SemanticStatus.ASSERTED,
        )
        alternate = Proposition(
            Entity("CAT"),
            "HAS_PROPERTY",
            Entity("RED"),
            SemanticStatus.ASSERTED,
        )
        left = SemanticResult(
            SemanticStatus.AMBIGUOUS,
            AmbiguousInterpretation((proposition, alternate)),
        )
        right = SemanticResult(SemanticStatus.UNDERSTOOD, Negation(proposition))

        result = self.consistency.check(left, right)

        self.assertEqual(len(result.pairings), 2)
        self.assertEqual(
            {pairing.state for pairing in result.pairings},
            {ConsistencyState.UNKNOWN, ConsistencyState.CONTRADICTORY},
        )
        self.assertEqual(result.state, ConsistencyState.UNKNOWN)

    def test_read_only_check_does_not_create_graph_or_memory_conflict(self) -> None:
        graph = KnowledgeGraph()
        memory = MemoryStore(graph, Lexicon())
        memory.teach_triple(
            Triple("RED", "INCOMPATIBLE_WITH", "BLUE"),
            "explicitly registered incompatible values",
        )
        before = [(edge.key, tuple(edge.evidence)) for edge in graph.all_edges()]

        result = self.compare_text("The car is red.", "The car is blue.", graph)

        self.assertEqual(result.state, ConsistencyState.CONTRADICTORY)
        self.assertEqual(
            [(edge.key, tuple(edge.evidence)) for edge in graph.all_edges()],
            before,
        )
        self.assertEqual(len(memory.conflicts()), 0)

    def test_explicit_constraint_uses_memory_replay_and_retraction(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.json"
            memory = MemoryStore(KnowledgeGraph(), Lexicon())
            memory.teach_triple(
                Triple("RED", "INCOMPATIBLE_WITH", "BLUE"),
                "explicitly registered incompatible values",
            )
            self.assertEqual(
                self.compare_text(
                    "The car is red.",
                    "The car is blue.",
                    graph=memory.graph,
                    memory=memory,
                ).state,
                ConsistencyState.CONTRADICTORY,
            )
            retracted = memory.retract(
                "RED",
                "INCOMPATIBLE_WITH",
                "BLUE",
                note="constraint withdrawn",
            )
            self.assertEqual(retracted.status, STATUS_RETRACTED)
            self.assertEqual(
                self.compare_text(
                    "The car is red.",
                    "The car is blue.",
                    graph=memory.graph,
                    memory=memory,
                ).state,
                ConsistencyState.UNKNOWN,
            )
            memory.save(str(path))

            loaded = MemoryStore.load(str(path), KnowledgeGraph(), Lexicon())

            record = loaded.query("RED", "INCOMPATIBLE_WITH", "BLUE")[0]
            self.assertEqual(record.status, STATUS_RETRACTED)
            self.assertTrue(record.history)
            self.assertEqual(record.history[-1].status, "DIRECT")
            self.assertEqual(
                self.compare_text(
                    "The car is red.",
                    "The car is blue.",
                    graph=loaded.graph,
                    memory=loaded,
                ).state,
                ConsistencyState.UNKNOWN,
            )

    def test_incomplete_or_unsupported_analysis_remains_unknown(self) -> None:
        result = self.compare_text("because it was raining", "because it was raining")

        self.assertEqual(result.state, ConsistencyState.UNKNOWN)


if __name__ == "__main__":
    unittest.main()
