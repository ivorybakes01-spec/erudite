"""Terminal demonstration of Eru's conversational pragmatics inventory."""
from __future__ import annotations

import argparse
from typing import Iterable

from eru.runtime.conversational_pragmatics import (
    ConversationalPragmatics,
    Resolution,
    inventory_summary,
)


EXAMPLES = (
    (
        "yo wsg eru how you doing",
        ("conversation_opening",),
        "multi-expression greeting with an unresolved name-like span",
    ),
    ("nah", ("yes_no_question",), "short negative answer"),
    ("how?", (), "ambiguous short question/reaction"),
    (
        "look what the cat dragged in",
        (),
        "figurative playful recognition",
    ),
    ("idk", (), "informal uncertainty expression"),
    ("go on", (), "request to continue"),
)


def run_lab(*, show: bool = True) -> tuple[bool, ...]:
    engine = ConversationalPragmatics()
    outcomes: list[bool] = []
    if show:
        print("ERU CONVERSATIONAL PRAGMATICS LAB")
        print("Curated expressions -> candidate communicative CBits")
        print("No facts, evidence, rules, or persistent knowledge are created.")
    for source, tags, description in EXAMPLES:
        result = engine.interpret_utterance(
            source, context_tags=tags, known_vocatives=("Eru",)
        )
        passed = bool(result.segments)
        if source == "yo wsg eru how you doing":
            passed = passed and len(result.segments) == 4
            passed = passed and result.segments[2].interpretation.resolution is Resolution.RESOLVED
            passed = passed and result.segments[2].interpretation.candidates[0].function == "VOCATIVE_ADDRESS"
        if source == "how?":
            passed = passed and result.segments[0].interpretation.resolution is Resolution.AMBIGUOUS
        outcomes.append(passed)
        if show:
            print(f"\n{source!r} — {description}")
            for segment in result.segments:
                interpretation = segment.interpretation
                print(f"  [{interpretation.resolution.value}] {segment.text}")
                for candidate in interpretation.candidates:
                    print(f"    {candidate.function}: {candidate.cbit}")
    passed_count = sum(outcomes)
    if show:
        print("\nINVENTORY")
        for category, count in sorted(inventory_summary().items()):
            print(f"  {category}: {count} variants")
        print(
            f"\nSUMMARY: {passed_count}/{len(outcomes)} demonstrations passed; "
            f"{sum(inventory_summary().values())} surface variants; "
            f"{len(engine.expressions)} expression records."
        )
    return tuple(outcomes)


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Demonstrate conversational expression interpretation."
    )
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    outcomes = run_lab(show=not args.quiet)
    return 0 if all(outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
