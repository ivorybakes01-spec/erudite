"""Held-out and manual-inspection evaluation for the Eru-to-English model."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Sequence

from eru.neural.eru_to_english_seq2seq import EruToEnglishTranslator


def _ngram_counts(tokens: Sequence[str], size: int) -> Counter[tuple[str, ...]]:
    if len(tokens) < size:
        return Counter()
    return Counter(tuple(tokens[index:index + size]) for index in range(len(tokens) - size + 1))


def bleu1(reference: str, candidate: str) -> float:
    """A small, dependency-free single-sentence BLEU-1 score."""
    reference_tokens = reference.lower().split()
    candidate_tokens = candidate.lower().split()
    if not candidate_tokens:
        return 0.0
    reference_counts = Counter(reference_tokens)
    candidate_counts = Counter(candidate_tokens)
    overlap = sum((candidate_counts & reference_counts).values())
    return overlap / len(candidate_tokens)


def evaluate_split(translator: EruToEnglishTranslator, data_dir: Path | str, split: str = "test") -> dict[str, object]:
    """Compute surface metrics while retaining the test inputs for inspection."""
    dataset = Path(data_dir) / "dataset.jsonl"
    references_by_id: dict[str, list[str]] = {}
    inputs_by_id: dict[str, object] = {}
    for line in dataset.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("split") == split:
            inputs_by_id[str(row["id"])] = row["eru_input"]
            references_by_id[str(row["id"])] = list(row["english_variants"])

    generated: list[dict[str, object]] = []
    exact_matches = 0
    bleu_sum = 0.0
    for record_id, eru_input in inputs_by_id.items():
        output = translator.translate(eru_input)
        references = references_by_id[record_id]
        exact_matches += output in references
        bleu_sum += max(bleu1(reference, output) for reference in references)
        generated.append({"record_id": record_id, "reference_options": references, "generated": output})
    count = len(generated)
    return {
        "split": split,
        "examples": count,
        "exact_match": exact_matches,
        "exact_match_rate": exact_matches / count if count else 0.0,
        "best_reference_bleu1": bleu_sum / count if count else 0.0,
        "generated": generated,
    }


MANUAL_INSPECTION_CASES = (
    {"act": "ASSERTION", "reified": {"form": "single", "statements": [{"subject": "Alice", "predicate": "LIKES", "object": "Bob"}]}},
    {"act": "ASSERTION", "reified": {"form": "single", "statements": [{"subject": "Alice", "predicate": "NOT_LIKE", "object": "Bob"}]}},
    {"act": "QUESTION", "reified": {"form": "single", "statements": [{"subject": "Alice", "predicate": "LIKES", "object": "Bob"}]}},
    {"act": "COMMAND", "reified": {"form": "single", "statements": [{"subject": "Bob", "predicate": "OPEN", "object": "DOOR"}]}},
    {"act": "ASSERTION", "reified": {"form": "single", "statements": [{"subject": "Alice", "predicate": "BELIEVE", "object": {"subject": "Bob", "predicate": "LIKES", "object": "Carol"}}]}},
)


def manual_inspection(translator: EruToEnglishTranslator) -> list[dict[str, object]]:
    return [
        {"input": case, "generated": translator.translate(case)}
        for case in MANUAL_INSPECTION_CASES
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", required=True, type=Path)
    parser.add_argument("--data-dir", type=Path, default=Path("data/eru_to_english_variants"))
    parser.add_argument("--split", default="test")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    translator = EruToEnglishTranslator(args.checkpoint)
    report = {
        "held_out": evaluate_split(translator, args.data_dir, args.split),
        "manual_inspection": manual_inspection(translator),
    }
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
