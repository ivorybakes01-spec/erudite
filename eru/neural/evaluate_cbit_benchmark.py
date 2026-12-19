"""Evaluate the pointer translator on a separately maintained benchmark."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from typing import Any

from eru.neural.cbit_pointer import CHECKPOINT, PointerTranslator, parse_pointer_target


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BENCHMARK = ROOT / "data" / "english_to_cbit_benchmark" / "broad_draft.jsonl"
TRAINING_CORPORA = (
    ROOT / "data" / "english_to_cbit_corpus_predicate_grouped" / "pairs.jsonl",
    ROOT / "data" / "english_to_cbit_pointer" / "pairs.jsonl",
    ROOT / "data" / "english_to_cbit_pointer" / "pairs_property_v1.jsonl",
    ROOT / "data" / "english_to_cbit_pointer" / "pairs_structured_v2.jsonl",
    ROOT / "data" / "english_to_cbit_pointer" / "pairs_quantity_v1.jsonl",
    ROOT / "data" / "english_to_cbit_pointer" / "pairs_curriculum_v1.jsonl",
)


def load_benchmark(path: str | Path, *, allow_unreviewed: bool = False) -> tuple[dict[str, Any], ...]:
    benchmark_path = Path(path)
    rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_inputs: set[str] = set()
    for line_number, line in enumerate(benchmark_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"{benchmark_path}:{line_number}: invalid JSON") from error
        if not isinstance(row, dict):
            raise ValueError(f"{benchmark_path}:{line_number}: row must be an object")
        missing = {"id", "category", "review_status", "expected_status", "english"} - row.keys()
        if missing:
            raise ValueError(f"{benchmark_path}:{line_number}: missing {sorted(missing)}")
        if not isinstance(row["english"], str) or not row["english"].strip():
            raise ValueError(f"{benchmark_path}:{line_number}: english must be non-empty text")
        if row["expected_status"] not in {"TRANSLATE", "ABSTAIN"}:
            raise ValueError(f"{benchmark_path}:{line_number}: invalid expected_status")
        if not allow_unreviewed and row["review_status"] != "reviewed":
            raise ValueError(
                f"{benchmark_path}:{line_number}: {row['id']} is not reviewed; "
                "use --allow-unreviewed only for diagnostic draft scoring"
            )
        if row["expected_status"] == "TRANSLATE":
            if not isinstance(row.get("target"), str):
                raise ValueError(f"{benchmark_path}:{line_number}: TRANSLATE needs target")
            parse_pointer_target(
                str(row["id"]), "test", str(row["id"]), row["english"], row["target"]
            )
        elif row.get("target") is not None:
            raise ValueError(f"{benchmark_path}:{line_number}: ABSTAIN must not have a target")
        record_id = str(row["id"])
        if record_id in seen_ids or row["english"] in seen_inputs:
            raise ValueError(f"{benchmark_path}:{line_number}: duplicate id or English input")
        seen_ids.add(record_id)
        seen_inputs.add(row["english"])
        rows.append(row)
    if not rows:
        raise ValueError(f"benchmark is empty: {benchmark_path}")

    overlaps: list[str] = []
    for corpus_path in TRAINING_CORPORA:
        if not corpus_path.exists():
            continue
        with corpus_path.open(encoding="utf-8") as source:
            for line_number, line in enumerate(source, 1):
                if not line.strip():
                    continue
                item = json.loads(line)
                if item.get("split") == "train" and item.get("english") in seen_inputs:
                    overlaps.append(f"{corpus_path}:{line_number}")
    if overlaps:
        raise ValueError(
            "benchmark contains exact English inputs present in training data: "
            + ", ".join(overlaps[:5])
        )
    return tuple(rows)


def _wilson_interval(correct: int, total: int, z: float = 1.96) -> tuple[float, float]:
    if total == 0:
        return 0.0, 0.0
    proportion = correct / total
    denominator = 1 + z * z / total
    center = (proportion + z * z / (2 * total)) / denominator
    radius = (
        z
        * ((proportion * (1 - proportion) / total + z * z / (4 * total * total)) ** 0.5)
        / denominator
    )
    return max(0.0, center - radius), min(1.0, center + radius)


def evaluate(
    translator: PointerTranslator, rows: tuple[dict[str, Any], ...]
) -> dict[str, Any]:
    category_counts: dict[str, Counter[str]] = defaultdict(Counter)
    translated_total = translated_exact = 0
    abstain_total = abstain_correct = 0
    field_counts: dict[str, Counter[str]] = defaultdict(Counter)
    link_exact = frame_count_exact = act_exact = 0
    output_errors: list[dict[str, str]] = []

    for row in rows:
        category = row["category"]
        expected = row["expected_status"]
        prediction = translator.translate(row["english"])
        if expected == "ABSTAIN":
            abstain_total += 1
            category_counts[category]["total"] += 1
            # The current pointer decoder always emits a candidate; it has no abstain API.
            output_errors.append({"id": row["id"], "reason": "model has no abstain output"})
            continue

        translated_total += 1
        gold = parse_pointer_target(
            str(row["id"]), "test", str(row["id"]), row["english"], row["target"]
        )
        predicted = parse_pointer_target(
            "prediction", "test", "prediction", row["english"], prediction
        )
        exact = (
            gold.act == predicted.act
            and gold.frames == predicted.frames
            and set(gold.links) == set(predicted.links)
        )
        translated_exact += exact
        frame_count_exact += len(gold.frames) == len(predicted.frames)
        act_exact += gold.act == predicted.act
        link_exact += set(gold.links) == set(predicted.links)
        category_counts[category]["total"] += 1
        category_counts[category]["correct"] += exact
        field_counts["act"]["total"] += 1
        field_counts["act"]["correct"] += gold.act == predicted.act
        for index in range(max(len(gold.frames), len(predicted.frames))):
            for field in ("subject", "predicate", "object", "fourth", "modifier"):
                field_counts[field]["total"] += 1
                if index < len(gold.frames) and index < len(predicted.frames):
                    field_counts[field]["correct"] += (
                        getattr(gold.frames[index], field)
                        == getattr(predicted.frames[index], field)
                    )
        field_counts["links"]["total"] += 1
        field_counts["links"]["correct"] += set(gold.links) == set(predicted.links)
        if not exact:
            output_errors.append(
                {
                    "id": row["id"],
                    "reason": "translation mismatch",
                    "english": row["english"],
                    "expected": row["target"],
                    "predicted": prediction,
                }
            )

    categories = {}
    for category, counts in sorted(category_counts.items()):
        total = counts["total"]
        correct = counts["correct"]
        low, high = _wilson_interval(correct, total)
        categories[category] = {
            "exact": correct,
            "total": total,
            "accuracy": correct / total if total else 0.0,
            "wilson_95": [low, high],
        }
    low, high = _wilson_interval(translated_exact, translated_total)
    return {
        "rows": len(rows),
        "translate": {
            "exact": translated_exact,
            "total": translated_total,
            "accuracy": translated_exact / translated_total if translated_total else 0.0,
            "wilson_95": [low, high],
        },
        "frame_count_exact": {
            "correct": frame_count_exact,
            "total": translated_total,
            "accuracy": frame_count_exact / translated_total if translated_total else 0.0,
        },
        "act_exact": {
            "correct": act_exact,
            "total": translated_total,
            "accuracy": act_exact / translated_total if translated_total else 0.0,
        },
        "field_accuracy": {
            field: {
                "correct": counts["correct"],
                "total": counts["total"],
                "accuracy": counts["correct"] / counts["total"] if counts["total"] else 0.0,
            }
            for field, counts in sorted(field_counts.items())
        },
        "abstain": {
            "correct": abstain_correct,
            "total": abstain_total,
            "accuracy": abstain_correct / abstain_total if abstain_total else 0.0,
            "note": "The current pointer decoder does not implement abstention.",
        },
        "categories": categories,
        "errors": output_errors,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", type=Path, default=DEFAULT_BENCHMARK)
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    parser.add_argument(
        "--allow-unreviewed",
        action="store_true",
        help="diagnostic-only scoring of draft annotations; not an accuracy claim",
    )
    parser.add_argument(
        "--show-errors",
        action="store_true",
        help="include every row-level mismatch in the JSON report",
    )
    args = parser.parse_args()
    rows = load_benchmark(args.benchmark, allow_unreviewed=args.allow_unreviewed)
    report = evaluate(PointerTranslator(args.checkpoint), rows)
    report["benchmark"] = str(args.benchmark)
    report["checkpoint"] = str(args.checkpoint)
    report["review_status"] = sorted({row["review_status"] for row in rows})
    if not args.show_errors:
        report.pop("errors")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
