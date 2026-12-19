"""Human-facing playground for neural language experiments.

Run with ``python -m eru.neural.test``. This is separate from unittest.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from eru.neural.dataset import FRAME_BY_KEY, Frame
from eru.neural.eru_to_sentence import EruToEnglishTranslator
from eru.neural.representation import EruRepresentation, RepresentationError
from eru.neural.sentence_to_eru import (
    EnglishToEruTranslator,
    EnglishTranslation,
)


_COMPACT = re.compile(
    r"^\s*([A-Z][A-Z0-9_]*)"
    r"(?:\[([A-Z]+),([A-Z]+),([A-Z]+)\])?"
    r"\(([^()]*)\)\s*$",
    re.IGNORECASE,
)
_ROLE_ORDER = ("SUBJECT", "INSTANCE", "ACTION", "KIND", "OBJECT", "PROPERTY", "NAME")


class ManualInputError(ValueError):
    """An Eru entry could not be resolved to one complete known representation."""


@dataclass(frozen=True)
class ExperimentResult:
    text: str
    accepted: bool
    representation: EruRepresentation | None = None


def _frame_arguments(frame: Frame) -> tuple[str, ...]:
    by_role = {argument.role: argument.referent for argument in frame.representation.arguments}
    ordered_roles = [role for role in _ROLE_ORDER if role in by_role]
    return tuple(by_role[role] for role in ordered_roles)


def parse_eru_input(value: str) -> EruRepresentation:
    """Parse strict JSON or an unambiguous compact Eru frame such as CAN(...)."""
    normalized = value.strip()
    if normalized.startswith("{"):
        try:
            return EruRepresentation.deserialize(normalized)
        except RepresentationError as error:
            raise ManualInputError(str(error)) from error

    match = _COMPACT.fullmatch(normalized)
    if match is None:
        raise ManualInputError(
            "use CAN[POSITIVE,INDIVIDUAL,NONE](BOB,FLY) or paste full Eru JSON"
        )
    predicate, polarity, scope, quantification, raw_arguments = match.groups()
    referents = tuple(
        item.strip().upper()
        for item in raw_arguments.split(",")
        if item.strip()
    )
    if not referents:
        raise ManualInputError("compact Eru input must include arguments")

    metadata = None
    if polarity is not None:
        metadata = (
            polarity.upper(),
            scope.upper(),
            quantification.upper(),
        )
    matches = [
        frame
        for frame in FRAME_BY_KEY.values()
        if frame.representation.predicate == predicate.upper()
        and _frame_arguments(frame) == referents
        and (
            metadata is None
            or (
                frame.representation.polarity,
                frame.representation.scope,
                frame.representation.quantification,
            )
            == metadata
        )
    ]
    if len(matches) != 1:
        if not matches:
            raise ManualInputError(
                "no known frame matches this predicate, arguments, and metadata"
            )
        raise ManualInputError(
            "input omits fields that distinguish known meanings; "
            "include [POLARITY,SCOPE,QUANTIFICATION]"
        )
    return matches[0].representation


def format_english_result(
    sentence: str,
    result: EnglishTranslation,
) -> ExperimentResult:
    lines = [
        f"INPUT: {sentence}",
        f"NORMALIZED: {result.normalized_input or '(empty)'}",
        f"TOKENS: {' | '.join(result.tokens) if result.tokens else '(none)'}",
        "RECOGNIZED WORDS: "
        + (
            " | ".join(
                token for token in result.tokens
                if token not in result.unknown_tokens
                and any(character.isalpha() for character in token)
            )
            or "(none)"
        ),
        "UNKNOWN WORDS: "
        + (" | ".join(result.unknown_tokens) if result.unknown_tokens else "(none)"),
    ]
    if result.accepted and result.representation is not None:
        lines.extend(
            (
                f"PREDICTION: {result.representation.predicate}"
                f"({_compact_args(result.representation)})",
                "REPRESENTATION:",
                result.representation.format(),
                (
                    f"STRUCTURAL CONFIDENCE: {result.confidence:.3f} "
                    "(model score, not calibrated)"
                    if result.unknown_tokens
                    else f"CONFIDENCE: {result.confidence:.3f} "
                    "(model confidence, not calibrated)"
                ),
                "LEXICAL STATUS: "
                + (
                    "UNRESOLVED WORDS PRESERVED"
                    if result.unknown_tokens
                    else "ALL TOKENS IN TRAINING VOCABULARY"
                ),
                "STATUS: "
                + (
                    "PARTIALLY RESOLVED"
                    if result.resolution_status == "PARTIALLY_RESOLVED"
                    else "ACCEPTED"
                ),
            )
        )
    else:
        lines.extend(
            (
                "PREDICTION: UNKNOWN",
                (
                    f"STRUCTURAL CONFIDENCE: {result.confidence:.3f} "
                    "(model score, not calibrated)"
                    if result.unknown_tokens
                    else f"CONFIDENCE: {result.confidence:.3f} "
                    "(model confidence, not calibrated)"
                ),
                "STATUS: REJECTED / UNCERTAIN",
                f"REASON: {result.failure or 'prediction not accepted'}",
            )
        )
        if result.predicted_representation is not None:
            lines.extend(
                (
                    "TOP PREDICTED REPRESENTATION (not accepted):",
                    result.predicted_representation.format(),
                )
            )
    if result.candidates:
        lines.append(
            "TOP TRAINED FRAME CANDIDATES (not definitions of unresolved words):"
        )
        lines.extend(
            f"  {candidate.frame_key}: "
            f"{candidate.representation.predicate}"
            f"({_compact_args(candidate.representation)}) "
            f"{candidate.confidence:.3f}"
            for candidate in result.candidates
        )
    return ExperimentResult(
        "\n".join(lines),
        result.accepted,
        result.representation,
    )


def run_english(
    sentence: str,
    translator: EnglishToEruTranslator,
) -> ExperimentResult:
    return format_english_result(sentence, translator.translate(sentence))


def run_eru(
    serialized: str,
    translator: EruToEnglishTranslator,
) -> ExperimentResult:
    try:
        representation = parse_eru_input(serialized)
    except ManualInputError as error:
        return ExperimentResult(
            f"ERU: {serialized}\nGENERATED: UNKNOWN\nSTATUS: REJECTED\nREASON: {error}",
            False,
        )
    sentence, confidence, failure = translator.translate(representation)
    if failure is not None:
        return ExperimentResult(
            f"ERU:\n{representation.format()}\n"
            f"GENERATED: UNKNOWN\n"
            f"CONFIDENCE: {confidence:.3f}\n"
            f"STATUS: REJECTED / UNCERTAIN\nREASON: {failure}",
            False,
            representation,
        )
    return ExperimentResult(
        f"ERU:\n{representation.format()}\n"
        f"GENERATED: {sentence}\n"
        f"CONFIDENCE: {confidence:.3f} (model confidence, not calibrated)\n"
        "STATUS: ACCEPTED",
        True,
        representation,
    )


def run_roundtrip(
    sentence: str,
    english_to_eru: EnglishToEruTranslator,
    eru_to_english: EruToEnglishTranslator,
) -> ExperimentResult:
    first = english_to_eru.translate(sentence)
    if not first.accepted or first.representation is None:
        report = format_english_result(sentence, first)
        return ExperimentResult(report.text + "\nROUND TRIP: stopped after rejection", False)
    generated, reverse_confidence, failure = eru_to_english.translate(first.representation)
    if failure is not None or generated is None:
        return ExperimentResult(
            format_english_result(sentence, first).text
            + f"\nGENERATED: UNKNOWN\nROUND TRIP: stopped ({failure})",
            False,
            first.representation,
        )
    second = english_to_eru.translate(generated)
    same = second.accepted and second.representation == first.representation
    lines = [
        f"INPUT: {sentence}",
        "FIRST E→ERU:",
        first.representation.format(),
        f"FIRST CONFIDENCE: {first.confidence:.3f}",
        f"GENERATED: {generated}",
        f"REVERSE CONFIDENCE: {reverse_confidence:.3f}",
    ]
    if second.representation is not None:
        lines.extend(
            (
                "SECOND E→ERU:",
                second.representation.format(),
                f"SECOND CONFIDENCE: {second.confidence:.3f}",
            )
        )
    else:
        lines.extend(("SECOND E→ERU: UNKNOWN", f"REASON: {second.failure}"))
    lines.append(f"MEANING PRESERVED: {'YES' if same else 'NO'}")
    return ExperimentResult("\n".join(lines), same, first.representation)


def _compact_args(representation: EruRepresentation) -> str:
    by_role = {argument.role: argument.referent for argument in representation.arguments}
    return ",".join(by_role[role] for role in _ROLE_ORDER if role in by_role)


def _show_info() -> None:
    print("Neural experiment: small English/Eru language-boundary models.")
    print("Token features use simple inflection normalization.")
    print("Unknown words can be preserved when the structure is supported.")
    print("Structural confidence is a model score, not calibrated probability.")
    print("See docs/NEURAL_PHASE_3.md for the evaluation and limitations.")
    print("Run `python -m eru.neural.unknown_evaluation` for the fixed OOV test set.")


def main() -> None:
    english_to_eru = EnglishToEruTranslator()
    eru_to_english = EruToEnglishTranslator()
    print("Eru neural experiment tester. Type help for commands.")
    while True:
        try:
            command = input("eru-test> ").strip().lower()
        except EOFError:
            return
        if command in {"quit", "exit"}:
            return
        if command in {"help", "?"}:
            print("Commands: english, eru, roundtrip, info, help, quit")
        elif command == "info":
            _show_info()
        elif command in {"english", "roundtrip", "eru"}:
            try:
                prompt = "Enter English: " if command != "eru" else "Enter Eru representation: "
                value = input(prompt).strip()
            except EOFError:
                return
            result = (
                run_english(value, english_to_eru)
                if command == "english"
                else run_roundtrip(value, english_to_eru, eru_to_english)
                if command == "roundtrip"
                else run_eru(value, eru_to_english)
            )
            print(result.text)
        elif command:
            print("Unknown command. Type help for options.")


if __name__ == "__main__":
    main()
