"""Interactively translate English sentences into Eru."""

from __future__ import annotations

import argparse
from pathlib import Path

from eru.neural.corpus_seq2seq import CHECKPOINT, EnglishToEruCorpusTranslator


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=CHECKPOINT,
        help="trained checkpoint path",
    )
    args = parser.parse_args()

    try:
        translator = EnglishToEruCorpusTranslator(args.checkpoint)
    except FileNotFoundError as error:
        parser.error(
            f"trained model not found at {error.filename}; "
            "train it first with `python -m eru.neural.corpus_seq2seq`"
        )

    print("English → Eru translator. Enter a sentence, or type 'quit' to exit.")
    try:
        while True:
            try:
                sentence = input("\nEnglish> ").strip()
            except EOFError:
                print()
                return
            if sentence.casefold() in {"quit", "exit", "q"}:
                return
            if not sentence:
                continue
            try:
                print(translator.translate(sentence))
            except RuntimeError as error:
                print(f"Could not translate that input: {error}")
    except KeyboardInterrupt:
        print("\nGoodbye.")


if __name__ == "__main__":
    main()
