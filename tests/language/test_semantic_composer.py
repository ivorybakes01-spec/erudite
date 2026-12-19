"""Tests for composing existing parser outputs into semantic objects."""

from __future__ import annotations

import unittest

from eru.language.parser import Triple, parse_detailed
from eru.semantics.semantic import Command, Entity, Event, Proposition, SemanticStatus
from eru.semantics.semantic_composer import EventStructure, SemanticComposer


class SemanticComposerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.composer = SemanticComposer()

    def test_parser_triple_becomes_proposition(self) -> None:
        parsed = parse_detailed("The dog is an animal.")
        self.assertIsNotNone(parsed)
        result = self.composer.compose_parse_result(parsed)

        self.assertEqual(
            result.meaning,
            Proposition(Entity("DOG"), "IS_A", Entity("ANIMAL")),
        )

    def test_existing_triple_can_be_composed_without_reparsing(self) -> None:
        result = self.composer.compose_triple(
            Triple("DOG", "CAN", "BREATHE")
        )

        self.assertEqual(
            result.meaning,
            Proposition(Entity("DOG"), "CAN", Entity("BREATHE")),
        )

    def test_action_triple_becomes_event(self) -> None:
        result = self.composer.compose_triple(
            Triple("DOG", "DOES", "CHASE")
        )

        self.assertEqual(result.status, SemanticStatus.UNDERSTOOD)
        self.assertEqual(result.meaning, Event("CHASE", Entity("DOG")))

    def test_active_and_passive_structures_converge(self) -> None:
        active = self.composer.compose_event_structure(
            EventStructure("DOG", "CHASE", "CAT", "active")
        )
        passive = self.composer.compose_event_structure(
            EventStructure("CAT", "CHASE", "DOG", "passive")
        )

        self.assertEqual(active.meaning, passive.meaning)
        self.assertEqual(
            active.meaning,
            Event(
                "CHASE",
                Entity("DOG"),
                (("target", Entity("CAT")),),
            ),
        )

    def test_transitive_event_round_trips_to_language(self) -> None:
        from eru.runtime.generation import generate

        result = self.composer.compose_event_structure(
            EventStructure("DOG", "CHASE", "CAT", "active")
        )

        self.assertEqual(generate(result.meaning).text, "The dog chased the cat.")

    def test_intransitive_event_has_actor_without_target(self) -> None:
        result = self.composer.compose_event_structure(
            EventStructure("DOG", "RUN")
        )

        self.assertEqual(
            result.meaning,
            Event("RUN", Entity("DOG")),
        )

    def test_event_structure_can_carry_nested_content(self) -> None:
        content = Proposition(
            Entity("MACHINE"),
            "IS_A",
            Entity("BROKEN"),
        )
        result = self.composer.compose_event_structure(
            EventStructure(
                "JOHN",
                "TELL",
                "SARAH",
                content=content,
            )
        )

        self.assertEqual(result.meaning.content, content)
        self.assertEqual(
            result.meaning.arguments,
            (("target", Entity("SARAH")),),
        )

    def test_command_is_not_an_actor_bearing_event(self) -> None:
        command = self.composer.compose_text("Run.")
        event = self.composer.compose_event_structure(
            EventStructure("DOG", "RUN")
        )

        self.assertEqual(command.meaning, Command("RUN"))
        self.assertNotEqual(command.meaning, event.meaning)

    def test_bare_command_remains_a_command(self) -> None:
        result = self.composer.compose_text("Run.")

        self.assertEqual(result.meaning, Command("RUN"))
        self.assertIsNone(getattr(result.meaning, "subject", None))

    def test_equivalent_structural_inputs_converge(self) -> None:
        first = self.composer.compose_triple(
            Triple("DOG", "IS_A", "ANIMAL")
        )
        second = self.composer.compose_parse_result(
            parse_detailed("The dog is an animal.")
        )

        self.assertEqual(first.meaning, second.meaning)

    def test_unresolved_text_is_not_lowered_to_a_fact(self) -> None:
        result = self.composer.compose_text("The blue one.")

        self.assertEqual(result.status, SemanticStatus.INCOMPLETE)
        self.assertFalse(hasattr(result.meaning, "relation"))


if __name__ == "__main__":
    unittest.main()
