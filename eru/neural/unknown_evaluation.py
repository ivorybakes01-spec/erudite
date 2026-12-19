"""Fixed, non-training evaluation cases for unknown-word handling."""

from __future__ import annotations

from dataclasses import dataclass

from eru.neural.sentence_to_eru import EnglishToEruTranslator
from eru.neural.vocabulary import tokenize


@dataclass(frozen=True)
class UnknownWordCase:
    category: str
    sentence: str
    unknown_words: tuple[str, ...]
    expected_structure: tuple[str, str, str, str] | None


@dataclass(frozen=True)
class UnknownWordCaseResult:
    case: UnknownWordCase
    accepted: bool
    partial: bool
    structurally_correct: bool
    preserved_words: tuple[str, ...]
    false_semantic_guesses: tuple[str, ...]


@dataclass(frozen=True)
class UnknownWordMetrics:
    results: tuple[UnknownWordCaseResult, ...]
    rejection_rate: float
    partial_resolution_rate: float
    structural_accuracy: float
    surface_preservation_rate: float
    false_semantic_guess_count: int


UNKNOWN_WORD_CASES = (
    UnknownWordCase(
        "unknown noun",
        "Bob is a glorb.",
        ("glorb",),
        ("IS_A", "POSITIVE", "INDIVIDUAL", "NONE"),
    ),
    UnknownWordCase(
        "unknown name",
        "Zorvax can fly.",
        ("zorvax",),
        ("CAN", "POSITIVE", "INDIVIDUAL", "NONE"),
    ),
    UnknownWordCase(
        "unknown name and noun",
        "Zorvax is a glorb.",
        ("zorvax", "glorb"),
        ("IS_A", "POSITIVE", "INDIVIDUAL", "NONE"),
    ),
    UnknownWordCase(
        "unknown negative noun",
        "Bob is not a glorb.",
        ("glorb",),
        ("IS_A", "NEGATIVE", "INDIVIDUAL", "NONE"),
    ),
    UnknownWordCase(
        "unknown action",
        "Bob can glorb.",
        ("glorb",),
        ("CAN", "POSITIVE", "INDIVIDUAL", "NONE"),
    ),
    UnknownWordCase(
        "unknown quantified noun",
        "Every glorb is an animal.",
        ("glorb",),
        ("IS_A", "POSITIVE", "KIND", "EVERY"),
    ),
    UnknownWordCase(
        "unknown quantified subject",
        "Some glorb can fly.",
        ("glorb",),
        ("CAN", "POSITIVE", "KIND", "SOME"),
    ),
    UnknownWordCase(
        "multiple unknown words",
        "Zorvax can glorb the flarn.",
        ("zorvax", "glorb", "flarn"),
        ("CAN", "POSITIVE", "INDIVIDUAL", "NONE"),
    ),
    UnknownWordCase(
        "unknown object in unsupported predicate",
        "Bob sees the flarn.",
        ("see", "flarn"),
        None,
    ),
    UnknownWordCase(
        "unknown verb",
        "Bob glorks.",
        ("glork",),
        None,
    ),
    UnknownWordCase(
        "unknown adjective",
        "Bob is very glorpish.",
        ("very", "glorpish"),
        None,
    ),
    UnknownWordCase(
        "unknown property with unsupported copula",
        "The glorb is blue.",
        ("glorb", "blue"),
        None,
    ),
    UnknownWordCase(
        "unsupported sentence",
        "My computer invented the word blorptastic.",
        ("computer", "invented", "word", "blorptastic"),
        None,
    ),
    UnknownWordCase(
        "unknown name in unsupported predicate",
        "Bob sees Zorvax.",
        ("see", "zorvax"),
        None,
    ),
    UnknownWordCase(
        "unfamiliar structure",
        "Flarnish blorp.",
        ("flarnish", "blorp"),
        None,
    ),
)


def evaluate_unknown_words(
    translator: EnglishToEruTranslator,
) -> UnknownWordMetrics:
    """Measure rejection, partial recovery, structure, and lexical preservation."""
    results: list[UnknownWordCaseResult] = []
    expected_supported = 0
    correct_supported = 0
    expected_surface_words = 0
    preserved_surface_words = 0
    false_guesses: set[str] = set()

    for case in UNKNOWN_WORD_CASES:
        translation = translator.translate(case.sentence)
        representation = translation.representation
        partial = translation.resolution_status == "PARTIALLY_RESOLVED"
        structurally_correct = False
        preserved: set[str] = set()
        guessed: set[str] = set()
        if representation is not None:
            actual_structure = (
                representation.predicate,
                representation.polarity,
                representation.scope,
                representation.quantification,
            )
            structurally_correct = (
                case.expected_structure is not None
                and actual_structure == case.expected_structure
            )
            unresolved_tokens = {
                token
                for argument in representation.arguments
                if argument.lexical_status == "UNRESOLVED"
                for token in tokenize(argument.surface_form or "")
            }
            resolved_tokens = {
                token
                for argument in representation.arguments
                if argument.lexical_status == "RESOLVED"
                for token in tokenize(argument.surface_form or argument.referent)
            }
            preserved = set(case.unknown_words) & unresolved_tokens
            guessed = set(case.unknown_words) & resolved_tokens

        if case.expected_structure is not None:
            expected_supported += 1
            correct_supported += int(translation.accepted and structurally_correct)
            expected_surface_words += len(case.unknown_words)
            preserved_surface_words += len(preserved)
        false_guesses.update(guessed)
        results.append(
            UnknownWordCaseResult(
                case,
                translation.accepted,
                partial,
                structurally_correct,
                tuple(sorted(preserved)),
                tuple(sorted(guessed)),
            )
        )

    total = len(results)
    return UnknownWordMetrics(
        tuple(results),
        sum(not result.accepted for result in results) / total,
        sum(result.partial for result in results) / total,
        correct_supported / expected_supported if expected_supported else 0.0,
        (
            preserved_surface_words / expected_surface_words
            if expected_surface_words
            else 0.0
        ),
        len(false_guesses),
    )


def main() -> None:
    metrics = evaluate_unknown_words(EnglishToEruTranslator())
    print("Unknown-word evaluation (fixed cases; not used for training)")
    for result in metrics.results:
        status = "PARTIAL" if result.partial else (
            "ACCEPTED" if result.accepted else "REJECTED"
        )
        print(
            f"{status:8} | {result.case.category:38} | "
            f"{result.case.sentence}"
        )
    print(f"Sentence rejection rate: {metrics.rejection_rate:.1%}")
    print(f"Partial-resolution rate: {metrics.partial_resolution_rate:.1%}")
    print(f"Structural accuracy on supported cases: {metrics.structural_accuracy:.1%}")
    print(f"Unknown surface preservation: {metrics.surface_preservation_rate:.1%}")
    print(f"False semantic guesses: {metrics.false_semantic_guess_count}")


if __name__ == "__main__":
    main()
