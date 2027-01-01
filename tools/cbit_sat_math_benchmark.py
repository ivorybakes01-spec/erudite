#!/usr/bin/env python3
"""Run the original, deterministic CBit SAT-style mathematics benchmark."""
from __future__ import annotations

import json
from decimal import Decimal
from collections import defaultdict
from pathlib import Path
import sys

# Support both module execution and direct script invocation.
_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from eru.knowledge.core.cbit_math_expression import CBitMathExpressionDeriver
from eru.knowledge.core.cbit_mathematical_reasoner import CBitMathematicalReasoner
from eru.knowledge.core.semantic_core import EvidenceStance, SemanticCore
from eru.knowledge.core.structured_data import StructuredData


DATASET = Path(__file__).resolve().parents[1] / "benchmarks" / "cbit_sat_math_v1.json"


def run() -> int:
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    totals = defaultdict(lambda: {"total": 0, "correct": 0, "solved": 0, "refused": 0})
    failures: list[str] = []
    supported_total = supported_correct = refusal_total = refusal_correct = 0

    for case in dataset["cases"]:
        category = case["kind"]
        stats = totals[category]
        stats["total"] += 1
        core = SemanticCore()
        subject = core.create_concept(label=f"BENCHMARK_{case['id']}")
        try:
            if case.get("engine") == "RELATION":
                relationship = core.create_concept(label=case["relationship"])
                relation_cbit = core.create_cbit(
                    subject.id, "MATHEMATICAL_RELATION", relationship.id,
                    context="CBIT_SAT_MATH_BENCHMARK_V1",
                )
                core.create_evidence(relation_cbit.id, EvidenceStance.SUPPORTS, "benchmark-fixture", 1.0)
                measured = core.create_concept(label="MEASURED_QUANTITY")
                for index, operand in enumerate(case["operands"]):
                    identity = core.create_concept(label=f"OPERAND_{index}")
                    operand_cbit = core.create_cbit(
                        subject.id, "HAS_MATH_OPERAND", identity.id,
                        fourth_component=measured.id, fourth_role=operand["role"],
                        context="CBIT_SAT_MATH_BENCHMARK_V1",
                        data=StructuredData("QUANTITY", json.dumps({
                            "value": operand["value"], "unit": operand["unit"],
                        }, sort_keys=True)),
                    )
                    core.create_evidence(operand_cbit.id, EvidenceStance.SUPPORTS, "benchmark-fixture", 1.0)
                outcome = CBitMathematicalReasoner(core).solve(relation_cbit.id)
                result = {
                    "operation": outcome.result.operation,
                    "result": str(outcome.result.result),
                    "unit": outcome.result.result_unit,
                }
                correct = outcome.verify(core) and (
                    result["operation"] == case["expected"]["operation"]
                    and Decimal(result["result"]) == Decimal(case["expected"]["result"])
                    and result["unit"] == case["expected"]["unit"]
                )
            else:
                object_ = core.create_concept(label="MATH_INPUT")
                source = core.create_cbit(
                    subject.id, "HAS_MATHEMATICAL_INPUT", object_.id,
                    context="CBIT_SAT_MATH_BENCHMARK_V1",
                    data=StructuredData(category, json.dumps(case["payload"], sort_keys=True)),
                )
                core.create_evidence(source.id, EvidenceStance.SUPPORTS, "benchmark-fixture", 1.0)
                outcome = CBitMathExpressionDeriver(core).solve(source.id)
                result = json.loads(outcome.payload)
                correct = outcome.verify(core) and all(
                    (
                        Decimal(str(result.get(key))) == Decimal(str(value))
                        if key == "result" else result.get(key) == value
                    )
                    for key, value in case["expected"].items()
                )
            if case.get("expected_refusal"):
                stats["solved"] += 1
                refusal_total += 1
                failures.append(f"{case['id']}: solved an item marked for refusal")
                continue
            stats["solved"] += 1
            supported_total += 1
            expected = case["expected"]
            if correct:
                stats["correct"] += 1
                supported_correct += 1
            else:
                failures.append(f"{case['id']}: expected {expected!r}, received {result!r}")
        except (ValueError, ArithmeticError, KeyError, TypeError) as error:
            stats["refused"] += 1
            if case.get("expected_refusal"):
                refusal_total += 1
                refusal_correct += 1
            else:
                supported_total += 1
                failures.append(f"{case['id']}: unexpected refusal: {error}")

    print(f"Dataset: {dataset['schema']} ({len(dataset['cases'])} cases)")
    print("Category                         Correct / Total")
    for category, stats in sorted(totals.items()):
        denominator = stats["total"]
        print(f"{category:<32} {stats['correct']:>2} / {denominator:<2}  solved={stats['solved']} refused={stats['refused']}")
    supported_accuracy = supported_correct / supported_total if supported_total else 0.0
    refusal_accuracy = refusal_correct / refusal_total if refusal_total else 0.0
    print(f"Supported-case accuracy: {supported_correct}/{supported_total} ({supported_accuracy:.1%})")
    print(f"Expected-refusal accuracy: {refusal_correct}/{refusal_total} ({refusal_accuracy:.1%})")
    print(f"Overall exact disposition/result accuracy: {supported_correct + refusal_correct}/{len(dataset['cases'])} ({(supported_correct + refusal_correct) / len(dataset['cases']):.1%})")
    if failures:
        print("Failures:")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("All benchmark cases passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
