#!/usr/bin/env python3
"""Run the original, deterministic CBit SAT-style mathematics benchmark."""
from __future__ import annotations

import argparse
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


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DATASET_V1 = REPOSITORY_ROOT / "benchmarks" / "cbit_sat_math_v1.json"
DATASET_V2 = REPOSITORY_ROOT / "benchmarks" / "cbit_sat_math_v2.json"


def _short_id(value: object) -> str:
    """Keep opaque registry IDs available without making them the main label."""
    return str(value)[:8]


def run(*, trace: bool = False, dataset_path: Path = DATASET_V2) -> int:
    dataset = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    totals = defaultdict(lambda: {"total": 0, "correct": 0, "solved": 0, "refused": 0})
    failures: list[str] = []
    supported_total = supported_correct = refusal_total = refusal_correct = 0

    for case in dataset["cases"]:
        category = case["kind"]
        stats = totals[category]
        stats["total"] += 1
        core = SemanticCore()
        subject = core.create_concept(label=f"BENCHMARK_{case['id']}")
        if trace:
            print("\n" + "=" * 78)
            print("CASE " + case["id"] + " · " + category)
            print("=" * 78)
        try:
            if case.get("engine") == "RELATION":
                relationship = core.create_concept(label=case["relationship"])
                relation_cbit = core.create_cbit(
                    subject.id, "MATHEMATICAL_RELATION", relationship.id,
                    context="CBIT_SAT_MATH_BENCHMARK_V1",
                )
                core.create_evidence(relation_cbit.id, EvidenceStance.SUPPORTS, "benchmark-fixture", 1.0)
                measured = core.create_concept(label="MEASURED_QUANTITY")
                operand_cbits = []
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
                    operand_cbits.append((operand_cbit, operand, identity))
                if trace:
                    print("INPUT RELATION CBit: (" + subject.label + " [" + _short_id(subject.id) + "] MATHEMATICAL_RELATION " + relationship.label + ")")
                    print("    evidence: SUPPORTS [EVIDENCE " + _short_id(core.active_evidence_for(relation_cbit.id)[0].id) + "]")
                    print("INPUT OPERAND CBits:")
                    for operand_cbit, operand, identity in operand_cbits:
                        print("  (" + subject.label + " HAS_MATH_OPERAND " + identity.label + " FOURTH=" + operand["role"] + " DATA=QUANTITY:" + str(operand["value"]) + " " + operand["unit"] + ")")
                        print("    evidence: SUPPORTS [EVIDENCE " + _short_id(core.active_evidence_for(operand_cbit.id)[0].id) + "]")
                    print("SELECTED RELATIONSHIP: " + case["relationship"])
                    print("SELECTED OPERAND ROLES: " + ", ".join(item["role"] for item in case["operands"]))
                outcome = CBitMathematicalReasoner(core).solve(relation_cbit.id)
                if trace:
                    print("OPERATION SELECTED: " + str(outcome.result.operation))
                    print("OPERANDS: " + repr(list(zip(outcome.result.operand_roles, outcome.result.operand_values, outcome.result.operand_units))))
                    print("CALCULATION: " + repr(outcome.result.trace))
                    print("RESULT: " + str(outcome.result.result) + " " + str(outcome.result.result_unit))
                    print("REPLAY VERIFICATION: " + ("PASS" if outcome.verify(core) else "FAIL"))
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
                if trace:
                    print("INPUT CBit: (" + subject.label + " HAS_MATHEMATICAL_INPUT " + object_.label + " DATA=" + category + ":" + json.dumps(case["payload"], sort_keys=True) + ")")
                    print("EVIDENCE: SUPPORTS [EVIDENCE " + _short_id(core.active_evidence_for(source.id)[0].id) + "]; source=benchmark-fixture")
                    print("MATHEMATICAL INPUT: " + repr(case["payload"]))
                outcome = CBitMathExpressionDeriver(core).solve(source.id)
                result = json.loads(outcome.payload)
                if trace:
                    print("METHOD: " + str(result.get("method", "not specified by solver")))
                    for key in ("expression", "equation", "equations", "inequality", "variable", "degree", "solutions", "solution_set"):
                        if key in result:
                            print(key.upper() + ": " + str(result[key]))
                    print("RESULT CBit: [PROPOSITION " + _short_id(outcome.result_cbit_id) + "]")
                    print("DERIVATION: [DERIVATION " + _short_id(outcome.derivation_id) + "]")
                    print("DERIVED DATA: " + outcome.payload)
                    print("REPLAY VERIFICATION: " + ("PASS" if outcome.verify(core) else "FAIL"))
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
            if trace:
                print("DISPOSITION: REFUSED")
                print("REFUSAL REASON: " + type(error).__name__ + ": " + str(error))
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", action="store_true", help="print each case's CBit inputs, evidence, solver output, and replay verification")
    parser.add_argument("--dataset", choices=("v1", "v2"), default="v2", help="benchmark difficulty version (default: v2)")
    arguments = parser.parse_args()
    selected_dataset = DATASET_V1 if arguments.dataset == "v1" else DATASET_V2
    raise SystemExit(run(trace=arguments.trace, dataset_path=selected_dataset))
