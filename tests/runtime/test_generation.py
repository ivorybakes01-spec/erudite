"""Focused deterministic generation tests."""

from __future__ import annotations

import unittest

from eru.runtime.generation import generate
from eru.semantics.semantic import (
    Command,
    Entity,
    Event,
    Fragment,
    Proposition,
    SemanticStatus,
)


class GenerationTests(unittest.TestCase):
    def test_simple_proposition(self) -> None:
        result = generate(Proposition(Entity("DOG"), "IS_A", Entity("ANIMAL")))
        self.assertEqual(result.text, "The dog is an animal.")
        self.assertEqual(result.status, SemanticStatus.ASSERTED)

    def test_command(self) -> None:
        self.assertEqual(generate(Command("RUN")).text, "Run.")

    def test_fragment_does_not_invent_a_subject(self) -> None:
        result = generate(Fragment("DARK", ("missing_subject",)))
        self.assertEqual(result.text, "DARK.")
        self.assertEqual(result.status, SemanticStatus.INCOMPLETE)
        self.assertIn("missing_subject", result.unresolved)

    def test_event_generation_preserves_actor_and_target(self) -> None:
        result = generate(
            Event(
                "CHASE",
                Entity("DOG"),
                (("target", Entity("CAT")),),
            )
        )

        self.assertEqual(result.text, "The dog chased the cat.")
