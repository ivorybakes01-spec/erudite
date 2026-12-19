"""Interactive demonstration of the two optional neural translators."""

from __future__ import annotations

from eru.neural.dataset import FRAME_BY_KEY
from eru.neural.eru_to_sentence import EruToEnglishTranslator
from eru.neural.representation import EruRepresentation, RepresentationError
from eru.neural.sentence_to_eru import EnglishToEruTranslator


def _show_english_to_eru(translator: EnglishToEruTranslator) -> None:
    sentence = input("You: ").strip()
    result = translator.translate(sentence)
    if not result.accepted:
        print(f"Uncertain: {result.failure}")
        return
    assert result.representation is not None
    print("Eru:")
    print(result.representation.format())
    print(f"(confidence: {result.confidence:.3f}; frame: {result.frame_key})")


def _read_representation() -> EruRepresentation | None:
    print("Paste the Eru JSON representation on one line (blank to cancel).")
    value = input("Eru JSON: ").strip()
    if not value:
        return None
    try:
        return EruRepresentation.deserialize(value)
    except RepresentationError as error:
        print(f"Invalid Eru representation: {error}")
        return None


def _show_eru_to_english(translator: EruToEnglishTranslator) -> None:
    representation = _read_representation()
    if representation is None:
        return
    sentence, confidence, failure = translator.translate(representation)
    if failure is not None:
        print(f"Uncertain: {failure}")
        return
    print(f"Generated: {sentence} (confidence: {confidence:.3f})")


def _show_round_trip(
    english_to_eru: EnglishToEruTranslator,
    eru_to_english: EruToEnglishTranslator,
) -> None:
    sentence = input("You: ").strip()
    forward = english_to_eru.translate(sentence)
    if not forward.accepted or forward.representation is None:
        print(f"Uncertain: {forward.failure}")
        return
    print("Eru:")
    print(forward.representation.format())
    generated, confidence, failure = eru_to_english.translate(
        forward.representation
    )
    if failure is not None:
        print(f"Uncertain: {failure}")
        return
    print(f"Generated: {generated} (confidence: {confidence:.3f})")
    try:
        parser_result = EruRepresentation.from_semantic_text(generated or "")
    except RepresentationError as error:
        print(f"Existing parser comparison: unavailable ({error})")
    else:
        if parser_result == forward.representation:
            print("Existing parser comparison: same canonical representation")
        else:
            print("Existing parser comparison: representations differ")

    assert forward.frame_key is not None
    frame = FRAME_BY_KEY[forward.frame_key]
    if sentence.strip().lower() == frame.canonical_english.lower():
        print("Round-trip frame: unchanged")
    else:
        print("Round-trip output uses the frame's canonical training sentence.")


def main() -> None:
    try:
        english_to_eru = EnglishToEruTranslator()
        eru_to_english = EruToEnglishTranslator()
    except (FileNotFoundError, ValueError, OSError) as error:
        raise SystemExit(
            f"Neural checkpoints unavailable ({error}). "
            "Run `python -m eru.neural.training` first."
        ) from error

    while True:
        print("\nTiny Eru Neural Boundary")
        print("1. English → Eru")
        print("2. Eru → English")
        print("3. Round trip")
        print("4. Quit")
        choice = input("Choice: ").strip()
        if choice == "1":
            _show_english_to_eru(english_to_eru)
        elif choice == "2":
            _show_eru_to_english(eru_to_english)
        elif choice == "3":
            _show_round_trip(english_to_eru, eru_to_english)
        elif choice == "4":
            return
        else:
            print("Choose 1, 2, 3, or 4.")


if __name__ == "__main__":
    main()
