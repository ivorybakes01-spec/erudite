"""Combined reasoning-and-language assessment bundle for Eru.

Runs isolated, manually authored CBit scenarios through the symbolic inference
engine, then realizes only conclusions whose assessment permits factual wording.
Includes a 5,000-rule indexed-engine benchmark and broad predicate coverage.
No persistent workspace is loaded or modified.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from typing import Iterable

from eru.assessment.inference_lab import (
    CASES as INFERENCE_CASES,
    _assert_background,
    _find_proposition,
    _rules_for,
    _target_for,
)
from eru.assessment.epbap03 import run_case as run_epbap03_case
from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.semantic_core import PropositionAssessment
from eru.runtime.language_realization import (
    DEFAULT_PREDICATE_LEXICON,
    EruLanguageRealizer,
    PredicateLexeme,
)


@dataclass(frozen=True)
class BundleResult:
    case_id: str
    title: str
    passed: bool
    detail: str


def _assessment(interface: DeveloperInterface, target: tuple[str, str, str]):
    proposition = _find_proposition(interface, target)
    if proposition is None:
        return None, PropositionAssessment.UNKNOWN
    return proposition, interface.workspace.reasoner.core.assessment_for(proposition.id)


def _safe_realization(realizer, subject, predicate, object_, assessment):
    """Never turn an unknown or challenged proposition into declarative fact."""
    if assessment not in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}:
        return (
            f"I cannot state that {subject.lower().replace('_', ' ')} "
            f"{predicate.lower().replace('_', ' ')} {object_.lower().replace('_', ' ')} "
            f"as an established fact; its assessment is {assessment.value}.",
            False,
        )
    result = realizer.realize_relation(subject, predicate, object_)
    return result.text, True


def run_reasoning_cases(*, show: bool = True) -> tuple[BundleResult, ...]:
    realizer = EruLanguageRealizer()
    results = []
    for case in INFERENCE_CASES:
        interface = DeveloperInterface()
        _assert_background(interface, case.case_id, case.background)
        for rule in _rules_for(interface, case.case_id):
            interface.register_rule(rule)
        inference = interface.infer(max_rounds=8, max_inferences=100)
        target = _target_for(case.case_id)
        proposition, assessment = _assessment(interface, target)
        expected = PropositionAssessment(case.expected)
        reasoning_ok = assessment is expected
        subject = target[0] if proposition is None else interface.workspace.reasoner.entity(target[0]).label
        object_ = target[2] if proposition is None else interface.workspace.reasoner.entity(target[2]).label
        text, stated_as_fact = _safe_realization(realizer, subject, target[1], object_, assessment)
        language_ok = (
            stated_as_fact
            if expected in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
            else not stated_as_fact and "cannot state" in text
        )
        passed = reasoning_ok and language_ok
        detail = (
            f"assessment={assessment.value} (expected {expected.value}); "
            f"derivations={len(inference.inferences)}; "
            f"fact_wording={'yes' if stated_as_fact else 'withheld'}; output={text}"
        )
        results.append(BundleResult(f"R-{case.case_id}", case.title, passed, detail))
        if show:
            print(f"\n{'=' * 76}\nR-{case.case_id} — {case.title}")
            print("MANUAL BACKGROUND CBITS")
            for raw in case.background:
                print(f"  {raw}")
            print(f"INFERENCE: {assessment.value}; derivations={len(inference.inferences)}")
            print(f"LANGUAGE: {text}")
            print(f"RESULT: {'PASS' if passed else 'FAIL'}")
    return tuple(results)


def run_language_matrix(*, show: bool = True) -> tuple[BundleResult, ...]:
    realizer = EruLanguageRealizer()
    results = []
    for predicate in sorted(DEFAULT_PREDICATE_LEXICON):
        singular = realizer.realize_relation("TEST_ENTITY", predicate, "TEST_OBJECT")
        plural = realizer.realize_relation("TEST_ENTITIES", predicate, "TEST_OBJECT", plural_subject=True)
        passed = (
            singular.lexicalized and plural.lexicalized
            and predicate == singular.predicate == plural.predicate
            and singular.text.endswith(".") and plural.text.endswith(".")
            and "test entity" in singular.text.lower()
            and "test entities" in plural.text.lower()
        )
        result = BundleResult(
            f"L-{predicate}", f"Predicate lexicalization: {predicate}", passed,
            f"singular={singular.text} | plural={plural.text}",
        )
        results.append(result)
        if show:
            print(f"{'PASS' if passed else 'FAIL'} {predicate}:")
            print(f"  singular: {singular.text}")
            print(f"  plural:   {plural.text}")

    unknown = realizer.realize_relation("TEST_ENTITY", "UNMAPPED_PREDICATE_X", "TEST_OBJECT")
    unknown_ok = not unknown.lexicalized and "unmapped predicate x" in unknown.text
    results.append(BundleResult("L-UNKNOWN", "Unknown predicate is preserved, not guessed", unknown_ok, unknown.text))
    custom = EruLanguageRealizer({
        "OBSERVES": PredicateLexeme("observes", "observe")
    }).realize_relation("ERU", "OBSERVES", "THE_WORLD")
    custom_ok = custom.text == "Eru observes the world." and custom.lexicalized
    results.append(BundleResult("L-CUSTOM", "Custom lexicon rendering", custom_ok, custom.text))
    if show:
        print(f"{'PASS' if unknown_ok else 'FAIL'} L-UNKNOWN: {unknown.text}")
        print(f"{'PASS' if custom_ok else 'FAIL'} L-CUSTOM: {custom.text}")
    return tuple(results)


def run_scale_case(*, show: bool = True) -> tuple[BundleResult, ...]:
    """Reuse EPBAP-03's manually controlled 5,000-rule mixed workload."""
    report = run_epbap03_case("G7")
    detail = " | ".join(report.observations)
    result = BundleResult("S-5000", "5,000-rule mixed indexed inference workload", bool(report.passed), detail)
    if show:
        print(f"\n{'=' * 76}\nS-5000 — 5,000-rule mixed indexed inference workload")
        for line in report.observations:
            print(f"  {line}")
        print(f"RESULT: {'PASS' if result.passed else 'FAIL'}")
    return (result,)


def run_bundle(*, show: bool = True) -> tuple[BundleResult, ...]:
    if show:
        print("ERU REASONING + LANGUAGE LARGE-SCALE ASSESSMENT")
        print("Isolated CBit workspaces | Explicit rules | Conservative language realization")
        print("No persistent knowledge is changed. This measures implemented behavior,")
        print("not human-like understanding or general natural-language competence.")
    results = (*run_reasoning_cases(show=show), *run_language_matrix(show=show), *run_scale_case(show=show))
    passed = sum(item.passed for item in results)
    if show:
        print("\n" + "=" * 76)
        print(f"BUNDLE SUMMARY: {passed}/{len(results)} passed; {len(results) - passed} failed")
        print(f"Reasoning/language cross-checks: {len(INFERENCE_CASES)}")
        print(f"Predicate lexicalization checks: {len(DEFAULT_PREDICATE_LEXICON)}")
        print("Scale benchmark: 5,000 registered rules")
        print("Knowledge mutation: none (isolated in-memory workspaces)")
    return tuple(results)


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Eru's combined reasoning and language assessment.")
    parser.add_argument("--quiet", action="store_true", help="suppress per-case output and print only the summary")
    args = parser.parse_args(argv)
    results = run_bundle(show=not args.quiet)
    return 0 if all(item.passed for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
