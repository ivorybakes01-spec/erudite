"""Deterministic Eru-to-English variant generation for the curated v1.1 corpus.

This module intentionally treats the source JSONL records as authoritative.  It
adds construction-level English variants without changing the structured Eru
fields and marks records that it cannot safely paraphrase as human review items.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Iterable, Mapping


GENERATOR_VERSION = "1.0.0"
SCHEMA_VERSION = "1.0"
DEFAULT_SOURCE = Path("englisheruneural")
DEFAULT_OUTPUT = Path("data/eru_to_english_variants")


def canonical_text(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def _dedupe(values: Iterable[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        clean = re.sub(r"\s+", " ", value.strip())
        key = canonical_text(clean)
        if clean and key and key not in seen:
            seen.add(key)
            result.append(clean)
    return result


def _underlying_statement(text: str, terminator: str = ".") -> str:
    text = text.strip()
    text = re.sub(r"^please\s+", "", text, flags=re.IGNORECASE)
    if text.endswith((".", "?", "!")):
        text = text[:-1]
    text = text.strip()
    return text[0].upper() + text[1:] if text else text


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:] if text else text


def _assertion_variants(english: str) -> list[str]:
    sentence = english.strip()
    variants = [sentence]
    body = sentence[:-1] if sentence.endswith(".") else sentence
    if sentence.endswith("."):
        variants.extend([
            "It is the case that " + _lower_first(body) + ".",
            "The fact is that " + _lower_first(body) + ".",
        ])
    # Meaning-preserving construction substitutions.
    variants.extend([
        sentence.replace(" does not ", " doesn't "),
        sentence.replace(" cannot ", " can't "),
        sentence.replace(" will not ", " won't "),
        sentence.replace(" is not ", " isn't "),
        sentence.replace(" are not ", " aren't "),
        sentence.replace(" has not ", " hasn't "),
        sentence.replace(" have not ", " haven't "),
        sentence.replace(" is able to ", " can "),
        sentence.replace(" can ", " is able to "),
        sentence.replace(" has to ", " must "),
        sentence.replace(" must ", " has to "),
    ])
    return _dedupe(variants)


def _question_variants(english: str) -> list[str]:
    question = english.strip()
    if not question.endswith("?"):
        return [question]
    stem = question[:-1].strip()
    variants = [question, "Could you clarify " + stem + "?", "Would you tell me: " + stem + "?"]
    # Questions with a stored wh-variable should keep their explicit focus.
    if re.match(r"^(who|what|where|when|why|which|whose)\b", stem, re.IGNORECASE):
        variants.extend(["Please tell me " + _lower_first(stem) + ".", "I would like to know " + _lower_first(stem) + "."])
    else:
        variants.extend([
            "Is it correct that " + _lower_first(stem) + "?",
            "Could you confirm whether " + _lower_first(stem) + "?",
        ])
    return _dedupe(variants)


def _command_variants(english: str) -> list[str]:
    command = english.strip()
    body = command[:-1] if command.endswith((".", "!")) else command
    if re.match(r"^do not\b", body, re.IGNORECASE):
        imperative = re.sub(r"^do not\s+", "", body, flags=re.IGNORECASE)
        variants = [command, "Please do not " + _lower_first(imperative) + ".", "Do not " + _lower_first(imperative) + "—kindly refrain from doing so.", "Kindly refrain from " + _lower_first(imperative) + "."]
    else:
        if re.match(r"^please\b", body, re.IGNORECASE):
            base = re.sub(r"^please\s+", "", body, flags=re.IGNORECASE)
        else:
            base = body
        variants = [command, "Please " + _lower_first(base) + ".", "Would you " + _lower_first(base) + "?", "Kindly " + _lower_first(base) + "."]
    return _dedupe(variants)


def generate_variants(record: Mapping[str, Any]) -> list[str]:
    english = record.get("english")
    if not isinstance(english, str) or not english.strip():
        return []
    act = str(record.get("act", "OTHER")).upper()
    if act == "QUESTION":
        return _question_variants(english)
    if act == "COMMAND":
        return _command_variants(english)
    if act == "ASSERTION":
        return _assertion_variants(english)
    return _dedupe([english, "It is the case that " + _lower_first(english.rstrip(".")) + "."])


def _semantic_key(record: Mapping[str, Any]) -> str:
    payload = json.dumps({
        "act": record.get("act"),
        "reified": record.get("reified"),
    }, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def suspicious_pair(a: str, b: str) -> bool:
    left, right = canonical_text(a), canonical_text(b)
    if not left or not right:
        return True
    ratio = SequenceMatcher(None, left, right).ratio()
    shorter = min(len(left), len(right))
    return ratio >= 0.97 if shorter >= 30 else left == right


def validate_variants(record: Mapping[str, Any], variants: Iterable[str]) -> tuple[list[str], list[str]]:
    accepted: list[str] = []
    rejected: list[str] = []
    canonical = str(record.get("english", "")).strip()
    for variant in _dedupe(variants):
        if not variant or canonical_text(variant) == "":
            rejected.append("empty_variant")
            continue
        if any(suspicious_pair(variant, earlier) for earlier in accepted):
            rejected.append("suspiciously_similar")
            continue
        accepted.append(variant)
    return accepted, rejected


def _source_records(source_dir: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    paths = sorted(source_dir.glob("eru_*.jsonl"))
    for path in paths:
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            record = json.loads(line)
            record["_source_file"] = path.name
            record["_source_line"] = line_number
            records.append(record)
    return records


def _category(record: Mapping[str, Any]) -> str:
    reified = record.get("reified")
    if isinstance(reified, Mapping):
        form = str(reified.get("form", "single"))
        statements = reified.get("statements")
        if form == "rule":
            return "conditional"
        if isinstance(statements, list) and len(statements) > 1:
            return "multi_statement"
        if isinstance(statements, list) and statements:
            statement = statements[0]
            if isinstance(statement, Mapping):
                text = json.dumps(statement).lower()
                if statement.get("question") or record.get("act") == "QUESTION":
                    return "question"
                if statement.get("command"):
                    return "command"
                if statement.get("negated"):
                    return "negation"
                for key in ("modality", "can", "may", "must", "should"):
                    if statement.get(key) is not None:
                        return "modal"
                if any(statement.get(key) for key in ("temporality", "time", "aspect")):
                    return "temporal"
                if statement.get("attitude") or statement.get("source"):
                    return "attitude"
    return str(record.get("category", "other")).replace(" ", "_")


def build_dataset(source_dir: Path | str = DEFAULT_SOURCE) -> dict[str, Any]:
    source_dir = Path(source_dir)
    records = _source_records(source_dir)
    examples: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    duplicate_records = 0
    rejected_variant_count = 0
    seen_semantics: dict[str, str] = {}

    for record in records:
        source_id = str(record["id"])
        key = _semantic_key(record)
        variants, reasons = validate_variants(record, generate_variants(record))
        if not variants:
            rejected.append({"id": source_id, "eru_input": {k: v for k, v in record.items() if not k.startswith("_")}, "reason": "no_valid_variants"})
            continue
        category = _category(record)
        counts[category] += 1
        if key in seen_semantics and seen_semantics[key] != source_id:
            duplicate_records += 1
        seen_semantics.setdefault(key, source_id)
        examples.append({
            "id": source_id,
            "eru_input": {k: v for k, v in record.items() if not k.startswith("_") and k != "english"},
            "english_variants": variants,
            "original_english": record["english"],
            "semantic_category": category,
            "split": record["split"],
            "provenance": {"source_file": record["_source_file"], "source_line": record["_source_line"]},
            "generator_version": GENERATOR_VERSION,
            "schema_version": SCHEMA_VERSION,
        })
        if reasons:
            rejected_variant_count += len(reasons)

    # Group duplicate semantic records before assigning output splits. Source
    # splits are preferred, but every member of a semantic key must follow one
    # split so held-out English variants cannot leak across folds.
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for example in examples:
        key = _semantic_key(example["eru_input"])
        groups[key].append(example)
    for key, group in groups.items():
        counts_by_split = Counter(record["split"] for record in group)
        majority = max(counts_by_split.values())
        candidates = sorted(split for split, count in counts_by_split.items() if count == majority)
        selected = candidates[0]
        for record in group:
            record["original_split"] = record["split"]
            record["split"] = selected

    variants_total = sum(len(example["english_variants"]) for example in examples)
    split_counts = Counter(example["split"] for example in examples)
    split_variant_counts = Counter({split: sum(len(e["english_variants"]) for e in examples if e["split"] == split) for split in split_counts})
    return {
        "examples": examples,
        "rejected": rejected,
        "manifest": {
            "generator_version": GENERATOR_VERSION,
            "schema_version": SCHEMA_VERSION,
            "source_directory": str(source_dir),
            "unique_eru_inputs": len(examples),
            "semantic_duplicate_inputs_preserved": duplicate_records,
            "total_english_variants": variants_total,
            "average_variants_per_input": round(variants_total / len(examples), 4) if examples else 0.0,
            "counts_by_semantic_category": dict(sorted(counts.items())),
            "input_counts_by_split": dict(sorted(split_counts.items())),
            "variant_counts_by_split": dict(sorted(split_variant_counts.items())),
            "rejected_examples": len(rejected),
            "rejected_variants": rejected_variant_count,
            "untranslatable_examples": sum(1 for item in rejected if item["reason"] == "no_valid_variants"),
            "known_limitations": [
                "Variants are deterministic construction-level transformations; they are not generated by an independent language model.",
                "The source v1.1 corpus has one English surface sentence per semantic input.",
                "Conditional, multi-statement, and unknown-predicate records receive conservative constructions that are not reverse-parsed automatically.",
            ],
        },
    }


def write_dataset(output_dir: Path | str, source_dir: Path | str = DEFAULT_SOURCE) -> dict[str, Any]:
    output = Path(output_dir)
    if output.exists():
        raise FileExistsError(f"refusing to overwrite existing output directory: {output}")
    result = build_dataset(source_dir)
    output.mkdir(parents=True)
    dataset = output / "dataset.jsonl"
    dataset.write_text("".join(json.dumps(example, ensure_ascii=False, sort_keys=True) + "\n" for example in result["examples"]), encoding="utf-8")
    for split in ("train", "validation", "test", "val"):
        split_dir = output / "splits"
        split_dir.mkdir(exist_ok=True)
        records = [example for example in result["examples"] if example["split"] == split or (split == "validation" and example["split"] == "val")]
        if records:
            (split_dir / f"{split}.jsonl").write_text("".join(json.dumps(example, ensure_ascii=False, sort_keys=True) + "\n" for example in records), encoding="utf-8")
    (output / "rejected.jsonl").write_text("".join(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n" for item in result["rejected"]), encoding="utf-8")
    manifest = dict(result["manifest"])
    semantic_splits: dict[str, set[str]] = defaultdict(set)
    for example in result["examples"]:
        semantic_splits[_semantic_key(example["eru_input"])].add(example["split"])
    leakage = sum(len(splits) > 1 for splits in semantic_splits.values())
    manifest["dataset_sha256"] = hashlib.sha256(dataset.read_bytes()).hexdigest()
    manifest["validation_results"] = {
        "records": len(result["examples"]),
        "unique_ids": len({example["id"] for example in result["examples"]}),
        "all_records_have_variants": all(example["english_variants"] for example in result["examples"]),
        "empty_variants": sum(1 for example in result["examples"] for variant in example["english_variants"] if not canonical_text(variant)),
        "cross_split_semantic_leakage": leakage,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output / "generation_report.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=str(DEFAULT_SOURCE))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    result = write_dataset(args.output, args.source)
    print(json.dumps(result["manifest"], indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
