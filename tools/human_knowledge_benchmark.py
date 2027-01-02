#!/usr/bin/env python3
"""Run the visible CBit-native Human Knowledge retrieval benchmark."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import TextIO

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.human_knowledge import load_human_knowledge
from eru.runtime.cbit_question import answer_cbit_question, parse_cbit_question


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DATASET_V1 = REPOSITORY_ROOT / "benchmarks" / "human_knowledge_query_v1.json"


def _label(interface: DeveloperInterface, referent: object) -> str:
    resolved = interface.workspace.reasoner.core.resolve_referent(referent)
    return getattr(resolved, "label", None) or str(referent)


def _cbit_text(interface: DeveloperInterface, record: object) -> str:
    proposition = record.proposition
    subject = proposition.subject
    object_ = proposition.object
    if subject is None or object_ is None:
        raise ValueError("benchmark expects triple-shaped CBits")
    return (
        f"({_label(interface, subject)} {proposition.predicate} "
        f"{_label(interface, object_)})"
    )


def run(*, dataset_path: Path = DATASET_V1, stream: TextIO | None = None) -> int:
    output = stream or sys.stdout
    dataset = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    interface = DeveloperInterface()
    report = load_human_knowledge(interface)
    if report.total_entries != dataset["catalog_claim_count"]:
        print(
            f"Catalog count mismatch: expected {dataset['catalog_claim_count']}, "
            f"loaded {report.total_entries}",
            file=output,
        )
        return 1

    passed = 0
    failures: list[str] = []
    for case in dataset["cases"]:
        before = interface.snapshot()
        try:
            question = parse_cbit_question(case["question"])
            if question is None:
                raise ValueError("not a CBit QUESTION")
            answer = answer_cbit_question(interface, question)
            actual_status = answer.status
            actual_matches = sorted(
                _cbit_text(interface, record) for record in answer.matches
            )
        except ValueError:
            actual_status = "REFUSED"
            actual_matches = []

        correct = actual_status == case["expected_status"]
        if "expected_matches" in case:
            correct = correct and actual_matches == sorted(case["expected_matches"])
        if "expected_match_count" in case:
            correct = correct and len(actual_matches) == case["expected_match_count"]
        if interface.snapshot() != before:
            correct = False
            failures.append(f"{case['id']}: question mutated the source workspace")
        if correct:
            passed += 1
        else:
            failures.append(
                f"{case['id']} ({case['domain']}): expected "
                f"{case['expected_status']}, received {actual_status}; "
                f"matches={actual_matches!r}"
            )

    total = len(dataset["cases"])
    print(f"Dataset: {dataset['schema']} ({total} cases)", file=output)
    print(f"Catalog: {report.total_entries} CBit claims", file=output)
    print(f"Exact disposition/retrieval: {passed}/{total} ({passed / total:.1%})", file=output)
    if failures:
        print("Failures:", file=output)
        for failure in failures:
            print(f"  - {failure}", file=output)
        return 1
    print("All benchmark cases passed.", file=output)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DATASET_V1)
    args = parser.parse_args()
    return run(dataset_path=args.dataset)


if __name__ == "__main__":
    raise SystemExit(main())
