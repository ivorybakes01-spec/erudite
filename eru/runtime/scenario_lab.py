"""Isolated, explainable evaluation of manually authored hypothetical scenarios.

This module compares declared outcome metadata against an explicit priority order.
It does not infer moral facts, execute actions, or write hypothetical outcomes into
Eru's persistent knowledge base.
"""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from eru.runtime.cbit_conversation import parse_cbit_tuple


DEFAULT_DATASET = (
    Path(__file__).resolve().parents[2]
    / "domains"
    / "scenarios"
    / "absurd_trolley.json"
)
DEFAULT_PRIORITIES = (
    "deaths",
    "lifespan_loss",
    "property_loss",
    "inconvenience",
)
PRIORITY_NAMES = frozenset({
    "deaths",
    "expected_deaths",
    "lifespan_loss",
    "property_loss",
    "inconvenience",
})


class ScenarioError(ValueError):
    """Invalid scenario data or evaluation configuration."""


@dataclass(frozen=True)
class PriorityStep:
    priority: str
    status: str
    first_choice_value: int | float | None
    second_choice_value: int | float | None
    explanation: str


@dataclass(frozen=True)
class ScenarioResult:
    scenario_id: str
    title: str
    status: str
    selected_choice: str | None
    priorities: tuple[str, ...]
    trace: tuple[PriorityStep, ...]
    choice_outcomes: tuple[tuple[str, str, dict[str, Any]], ...]
    uncertainties: tuple[str, ...]


def load_scenario_dataset(path: str | Path = DEFAULT_DATASET) -> dict[str, Any]:
    """Load and validate the scenario dataset without touching persistent Eru state."""
    source = Path(path)
    try:
        dataset = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ScenarioError(f"cannot load scenario dataset {source}: {error}") from error
    if not isinstance(dataset, dict) or dataset.get("schema_version") != 1:
        raise ScenarioError("unsupported scenario dataset schema")
    scenarios = dataset.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        raise ScenarioError("scenario dataset must contain a non-empty scenarios list")
    identifiers: set[str] = set()
    for scenario in scenarios:
        _validate_scenario(scenario)
        identifier = scenario["id"]
        if identifier in identifiers:
            raise ScenarioError(f"duplicate scenario ID: {identifier}")
        identifiers.add(identifier)
    return dataset


def _validate_scenario(scenario: Any) -> None:
    if not isinstance(scenario, dict):
        raise ScenarioError("each scenario must be an object")
    for field in ("id", "title", "facts", "choices", "outcomes"):
        if field not in scenario:
            raise ScenarioError(f"scenario missing required field: {field}")
    if not isinstance(scenario["id"], str) or not scenario["id"]:
        raise ScenarioError("scenario ID must be a non-empty string")
    if not isinstance(scenario["facts"], list) or not scenario["facts"]:
        raise ScenarioError(f"{scenario['id']}: facts must be a non-empty list")
    for fact in scenario["facts"]:
        if not isinstance(fact, str):
            raise ScenarioError(f"{scenario['id']}: facts must be strings")
        try:
            parsed = parse_cbit_tuple(f"context={scenario['id']} {fact}")
        except ValueError as error:
            raise ScenarioError(
                f"{scenario['id']}: invalid CBit fact {fact!r}: {error}"
            ) from error
        if parsed.context != scenario["id"]:
            raise ScenarioError(f"{scenario['id']}: fact escaped its scenario context")
    choices = scenario["choices"]
    outcomes = scenario["outcomes"]
    if not isinstance(choices, list) or len(choices) != 2:
        raise ScenarioError(f"{scenario['id']}: exactly two choices are required")
    if not isinstance(outcomes, dict):
        raise ScenarioError(f"{scenario['id']}: outcomes must be an object")
    choice_ids = [choice.get("id") for choice in choices if isinstance(choice, dict)]
    if len(choice_ids) != 2 or not all(isinstance(item, str) for item in choice_ids):
        raise ScenarioError(f"{scenario['id']}: each choice needs a string ID")
    if len(set(choice_ids)) != 2:
        raise ScenarioError(f"{scenario['id']}: choice IDs must be unique")
    for choice in choices:
        outcome_id = choice.get("outcome")
        if outcome_id not in outcomes or not isinstance(outcomes[outcome_id], dict):
            raise ScenarioError(
                f"{scenario['id']}: choice {choice['id']} references missing outcome"
            )


def evaluate_scenario(
    scenario: dict[str, Any],
    priorities: Iterable[str] = DEFAULT_PRIORITIES,
) -> ScenarioResult:
    """Compare two outcomes lexicographically, returning the complete decision trace.

    A priority is only compared when both outcomes provide a comparable, confirmed
    value. If one side is missing or uncertain, evaluation stops as undecided rather
    than treating missing information as zero.
    """
    priority_order = tuple(priorities)
    if not priority_order:
        raise ScenarioError("at least one priority is required")
    unknown = [item for item in priority_order if item not in PRIORITY_NAMES]
    if unknown:
        raise ScenarioError(f"unknown priorities: {', '.join(unknown)}")
    if len(set(priority_order)) != len(priority_order):
        raise ScenarioError("priority names must not repeat")
    _validate_scenario(scenario)

    first, second = scenario["choices"]
    first_outcome = scenario["outcomes"][first["outcome"]]
    second_outcome = scenario["outcomes"][second["outcome"]]
    trace: list[PriorityStep] = []
    compared_any = False

    for priority in priority_order:
        left, left_note = _metric(first_outcome, priority)
        right, right_note = _metric(second_outcome, priority)

        if left is None and right is None:
            if left_note.startswith("UNCERTAIN") or right_note.startswith("UNCERTAIN"):
                trace.append(PriorityStep(
                    priority, "UNCERTAIN", None, None,
                    f"Cannot compare {priority}: "
                    f"{first['id']}={left_note}; {second['id']}={right_note}.",
                ))
                return _result(
                    scenario, "UNDECIDED", None, priority_order, trace,
                    first, second, first_outcome, second_outcome,
                )
            trace.append(PriorityStep(
                priority, "NOT_COMPARABLE", None, None,
                f"Neither outcome supplies a comparable {priority} value; skipped.",
            ))
            continue
        if left is None or right is None:
            trace.append(PriorityStep(
                priority, "INSUFFICIENT_INFORMATION", left, right,
                f"Cannot compare {priority}: "
                f"{first['id']}={left_note}; {second['id']}={right_note}.",
            ))
            return _result(
                scenario, "UNDECIDED", None, priority_order, trace,
                first, second, first_outcome, second_outcome,
            )
        if left_note.startswith("UNCERTAIN") or right_note.startswith("UNCERTAIN"):
            trace.append(PriorityStep(
                priority, "UNCERTAIN", left, right,
                f"Cannot rely on uncertain {priority}: "
                f"{first['id']}={left_note}; {second['id']}={right_note}.",
            ))
            return _result(
                scenario, "UNDECIDED", None, priority_order, trace,
                first, second, first_outcome, second_outcome,
            )

        compared_any = True
        if left < right:
            trace.append(PriorityStep(
                priority, "FAVORS_FIRST", left, right,
                f"{first['id']} has lower {priority} ({left} vs {right}); "
                "the first choice wins at this priority.",
            ))
            return _result(
                scenario, "DECIDED", first["id"], priority_order, trace,
                first, second, first_outcome, second_outcome,
            )
        if right < left:
            trace.append(PriorityStep(
                priority, "FAVORS_SECOND", left, right,
                f"{second['id']} has lower {priority} ({right} vs {left}); "
                "the second choice wins at this priority.",
            ))
            return _result(
                scenario, "DECIDED", second["id"], priority_order, trace,
                first, second, first_outcome, second_outcome,
            )
        qualifier = ""
        if left_note.startswith("CONDITIONAL") or right_note.startswith("CONDITIONAL"):
            qualifier = f" Values are conditional: {left_note}; {right_note}."
        trace.append(PriorityStep(
            priority, "TIED", left, right,
            f"Both outcomes have equal {priority} ({left}); continue to next priority."
            + qualifier,
        ))

    status = "TIE" if compared_any else "UNDECIDED"
    return _result(
        scenario, status, None, priority_order, trace,
        first, second, first_outcome, second_outcome,
    )


def _result(
    scenario: dict[str, Any],
    status: str,
    selected: str | None,
    priorities: tuple[str, ...],
    trace: list[PriorityStep],
    first: dict[str, Any],
    second: dict[str, Any],
    first_outcome: dict[str, Any],
    second_outcome: dict[str, Any],
) -> ScenarioResult:
    return ScenarioResult(
        scenario_id=scenario["id"],
        title=scenario["title"],
        status=status,
        selected_choice=selected,
        priorities=priorities,
        trace=tuple(trace),
        choice_outcomes=(
            (first["id"], first["outcome"], dict(first_outcome)),
            (second["id"], second["outcome"], dict(second_outcome)),
        ),
        uncertainties=tuple(scenario.get("uncertainties", ())),
    )


def _metric(outcome: dict[str, Any], priority: str) -> tuple[int | float | None, str]:
    if outcome.get("certainty") == "UNCONFIRMED":
        return None, "UNCERTAIN: outcome is explicitly unconfirmed"

    if priority == "deaths":
        value = outcome.get("deaths", outcome.get("specified_deaths"))
        if _is_number(value):
            return value, "CONFIRMED_METADATA"
        return None, "MISSING_OR_UNSPECIFIED"

    if priority == "expected_deaths":
        value = outcome.get("expected_deaths_if_otherwise_empty")
        if _is_number(value):
            return value, "CONDITIONAL: assumes all other outcomes are empty"
        return None, "MISSING_CONDITIONAL_EXPECTATION"

    if priority == "lifespan_loss":
        value = outcome.get("aggregate_years")
        if not _is_number(value):
            people = outcome.get("people_affected")
            years = outcome.get("years_each")
            if _is_number(people) and _is_number(years):
                value = people * years
        if _is_number(value):
            return value, "CONFIRMED_METADATA"
        return None, "MISSING_LIFESPAN_DATA"

    if priority == "property_loss":
        value = outcome.get("property_loss")
        if _is_number(value):
            return value, "CONFIRMED_METADATA"
        return None, "MISSING_OR_NON_NUMERIC_PROPERTY_VALUE"

    if priority == "inconvenience":
        if "inconvenience" in outcome:
            return 1, "CONFIRMED_METADATA"
        return None, "MISSING_INCONVENIENCE_DATA"

    return None, "UNSUPPORTED"


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )


def format_result(result: ScenarioResult) -> str:
    lines = [
        f"{result.scenario_id} — {result.title}",
        f"Result: {result.status}"
        + (f" ({result.selected_choice})" if result.selected_choice else ""),
        f"Priorities: {' > '.join(result.priorities)}",
        "Choice outcomes:",
    ]
    for choice_id, outcome_id, outcome in result.choice_outcomes:
        lines.append(f"  {choice_id} -> {outcome_id}: {json.dumps(outcome, sort_keys=True)}")
    lines.append("Decision trace:")
    if not result.trace:
        lines.append("  No priorities evaluated.")
    for step in result.trace:
        values = ""
        if step.first_choice_value is not None or step.second_choice_value is not None:
            values = f" [{step.first_choice_value!r} vs {step.second_choice_value!r}]"
        lines.append(f"  {step.priority}: {step.status}{values} — {step.explanation}")
    if result.uncertainties:
        lines.append("Uncertainties:")
        lines.extend(f"  - {item}" for item in result.uncertainties)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate isolated hypothetical scenarios.")
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET))
    parser.add_argument("--scenario", help="scenario ID, e.g. TROLLEY_01")
    parser.add_argument("--all", action="store_true", help="evaluate every scenario")
    parser.add_argument(
        "--priorities",
        default=",".join(DEFAULT_PRIORITIES),
        help="comma-separated order: " + ", ".join(sorted(PRIORITY_NAMES)),
    )
    args = parser.parse_args(argv)
    if bool(args.scenario) == bool(args.all):
        parser.error("choose exactly one of --scenario ID or --all")
    priorities = tuple(item.strip() for item in args.priorities.split(",") if item.strip())
    dataset = load_scenario_dataset(args.dataset)
    by_id = {item["id"]: item for item in dataset["scenarios"]}
    selected = dataset["scenarios"] if args.all else [by_id.get(args.scenario)]
    if selected == [None]:
        parser.error(f"unknown scenario ID: {args.scenario}")
    for index, scenario in enumerate(selected):
        if index:
            print("\n" + "=" * 72)
        print(format_result(evaluate_scenario(scenario, priorities)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
