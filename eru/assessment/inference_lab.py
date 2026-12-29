"""Terminal inference lab using manual CBits and explicit symbolic rules."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from typing import Iterable

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.semantic_core import PropositionAssessment
from eru.knowledge.core.triple_rules import RuleSafety, TriplePattern, TripleRule, Variable
from eru.runtime.cbit_conversation import parse_cbit_tuple


@dataclass(frozen=True)
class LabCase:
    case_id: str
    title: str
    background: tuple[str, ...]
    expected: str
    explanation: str


CASES = (
    LabCase("R1", "Derive a conclusion from three premises", (
        "(OBJECT_A HAS_STATE DAMAGED)",
        "(REPAIR_A HAS_TARGET OBJECT_A)",
        "(REPAIR_A HAS_STATUS COMPLETED)",
    ), "INFERRED", "The target state is absent from the background and must be derived."),
    LabCase("R2", "Chain two rules", (
        "(ANIMAL_A IS_A MAMMAL)",
        "(MAMMAL HAS_PROPERTY WARM_BLOODED)",
    ), "INFERRED", "The second rule uses a proposition produced by the first."),
    LabCase("R3", "Refuse to infer with a missing premise", (
        "(OBJECT_A HAS_STATE DAMAGED)",
        "(REPAIR_A HAS_TARGET OBJECT_A)",
    ), "UNKNOWN", "The repair-completed premise is deliberately absent."),
    LabCase("R4", "Respect an explicit exception", (
        "(AGENT_A HAS_STATUS APPROVED)",
        "(AGENT_A HAS_STATUS SUSPENDED)",
    ), "UNKNOWN", "Suspension is an exception to the otherwise applicable approval rule."),
    LabCase("R5", "Do not combine facts across contexts", (
        "context=room-a (AGENT_A HAS_KEY TRUE)",
        "context=room-b (AGENT_A HAS_PERMISSION TRUE)",
    ), "UNKNOWN", "The premises belong to different contexts and cannot be combined."),
)


def _entity(interface: DeveloperInterface, label: str) -> str:
    return str(interface.workspace.reasoner.entity(label).id)


def _assert_background(interface: DeveloperInterface, case_id: str, background: tuple[str, ...]) -> None:
    for index, raw in enumerate(background, start=1):
        interface.assert_cbit(
            parse_cbit_tuple(raw),
            source=f"INFERENCE-LAB:{case_id}:premise-{index}",
        )


def _rules_for(interface: DeveloperInterface, case_id: str) -> tuple[TripleRule, ...]:
    x, y, z = Variable("x"), Variable("y"), Variable("z")
    if case_id in {"R1", "R3"}:
        damaged = _entity(interface, "DAMAGED")
        completed = _entity(interface, "COMPLETED")
        restored = _entity(interface, "RESTORED")
        repair = Variable("repair")
        return (TripleRule(
            "completed repair restores its target",
            (
                TriplePattern(x, "HAS_STATE", damaged),
                TriplePattern(repair, "HAS_TARGET", x),
                TriplePattern(repair, "HAS_STATUS", completed),
            ),
            TriplePattern(x, "HAS_STATE", restored),
            safety=RuleSafety.DEFEASIBLE,
        ),)
    if case_id == "R2":
        warm = _entity(interface, "WARM_BLOODED")
        return (
            TripleRule(
                "warm-blooded property is a trait",
                (TriplePattern(x, "HAS_PROPERTY", warm),),
                TriplePattern(x, "HAS_TRAIT", warm),
                safety=RuleSafety.DEFEASIBLE,
            ),
            TripleRule(
                "inherit a class property",
                (TriplePattern(x, "IS_A", y), TriplePattern(y, "HAS_PROPERTY", z)),
                TriplePattern(x, "HAS_PROPERTY", z),
                safety=RuleSafety.DEFEASIBLE,
            ),
        )
    if case_id == "R4":
        approved, suspended = _entity(interface, "APPROVED"), _entity(interface, "SUSPENDED")
        true_value = _entity(interface, "TRUE")
        return (TripleRule(
            "approved agents may access unless suspended",
            (TriplePattern(x, "HAS_STATUS", approved),),
            TriplePattern(x, "MAY_ACCESS", true_value),
            safety=RuleSafety.DEFEASIBLE,
            exceptions=(TriplePattern(x, "HAS_STATUS", suspended),),
        ),)
    if case_id == "R5":
        true_value = _entity(interface, "TRUE")
        return (TripleRule(
            "a key and permission establish readiness",
            (TriplePattern(x, "HAS_KEY", true_value), TriplePattern(x, "HAS_PERMISSION", true_value)),
            TriplePattern(x, "IS_READY", true_value),
            safety=RuleSafety.DEFEASIBLE,
        ),)
    raise KeyError(f"unknown inference lab case: {case_id}")


def _target_for(case_id: str) -> tuple[str, str, str]:
    targets = {
        "R1": ("OBJECT_A", "HAS_STATE", "RESTORED"),
        "R2": ("ANIMAL_A", "HAS_TRAIT", "WARM_BLOODED"),
        "R3": ("OBJECT_A", "HAS_STATE", "RESTORED"),
        "R4": ("AGENT_A", "MAY_ACCESS", "TRUE"),
        "R5": ("AGENT_A", "IS_READY", "TRUE"),
    }
    try:
        return targets[case_id]
    except KeyError as error:
        raise KeyError(f"unknown inference lab case: {case_id}") from error


def _find_proposition(interface: DeveloperInterface, target: tuple[str, str, str]):
    subject, predicate, object_label = target
    subject_id, object_id = _entity(interface, subject), _entity(interface, object_label)
    return next((
        item for item in interface.workspace.reasoner.core.propositions()
        if item.subject == subject_id and item.predicate == predicate and item.object == object_id
    ), None)


def run_case(case_id: str, *, show_trace: bool = True) -> bool:
    case = next((item for item in CASES if item.case_id == case_id), None)
    if case is None:
        raise KeyError(f"unknown inference lab case: {case_id}")
    interface = DeveloperInterface()
    _assert_background(interface, case.case_id, case.background)
    rules = _rules_for(interface, case.case_id)
    for rule in rules:
        interface.register_rule(rule)
    run = interface.infer(max_rounds=8, max_inferences=100)
    target = _target_for(case.case_id)
    proposition = _find_proposition(interface, target)
    assessment = (
        PropositionAssessment.UNKNOWN if proposition is None
        else interface.workspace.reasoner.core.assessment_for(proposition.id)
    )
    observed = assessment.value
    passed = observed == case.expected

    print("\n" + "=" * 72)
    print(f"{case.case_id} — {case.title}")
    print("BACKGROUND CBITS")
    for raw in case.background:
        print(f"  {raw}")
    print("ACTIVE RULES")
    for rule in rules:
        print(f"  {rule.describe()}")
    print(f"TARGET: ({target[0]} {target[1]} {target[2]})")
    print("INFERENCE RESULT")
    print(f"  Engine rounds: {run.rounds}; converged: {run.converged}")
    print(f"  New derivations: {len(run.inferences)}")
    print(f"  Observed assessment: {observed}")
    print(f"  Expected assessment: {case.expected}")
    print(f"  Outcome: {'PASS' if passed else 'FAIL'}")
    print(f"  Why: {case.explanation}")
    if show_trace and proposition is not None:
        derivations = interface.workspace.reasoner.core.derivations_for(proposition.id)
        print("PROOF TRACE")
        if not derivations:
            print("  No derivation record exists.")
        for derivation in derivations:
            print(f"  Rule: {derivation.rule}")
            for premise_id in derivation.premises:
                premise = interface.workspace.reasoner.core.get_proposition(premise_id)
                if premise is None:
                    print(f"    Missing premise record: {premise_id}")
                else:
                    print(f"    Premise {premise.id}: ({premise.subject} {premise.predicate} {premise.object})")
    return passed


def run_pattern_learning_demo() -> bool:
    """Discover a repeated relational pattern without activating an executable rule."""
    interface = DeveloperInterface()
    examples = (
        "(CAT_A IS_A MAMMAL)",
        "(CAT_A IS_A ANIMAL)",
        "(DOG_A IS_A MAMMAL)",
        "(DOG_A IS_A ANIMAL)",
    )
    for index, raw in enumerate(examples, start=1):
        interface.assert_cbit(parse_cbit_tuple(raw), source=f"INFERENCE-LAB:PATTERN-LEARNING:example-{index}")
    cat_premise = _find_proposition(interface, ("CAT_A", "IS_A", "MAMMAL"))
    cat_conclusion = _find_proposition(interface, ("CAT_A", "IS_A", "ANIMAL"))
    dog_premise = _find_proposition(interface, ("DOG_A", "IS_A", "MAMMAL"))
    dog_conclusion = _find_proposition(interface, ("DOG_A", "IS_A", "ANIMAL"))
    first = interface.learn_rule_candidate((cat_premise.id,), cat_conclusion.id, minimum_demonstrations=2)
    second = interface.learn_rule_candidate((dog_premise.id,), dog_conclusion.id, minimum_demonstrations=2)
    learned = tuple(item for item in interface.workspace.hypotheses.all() if item.target_kind == "LEARNED_RULE")
    passed = first is None and second is not None and len(second.demonstrations) == 2 and "IS_A" in second.signature and len(learned) == 1 and interface.rules() == () and interface.infer().inferences == ()
    print("\n" + "=" * 72)
    print("C1 — Repeated-example pattern discovery")
    print("  Demonstrations: CAT_A IS_A MAMMAL -> CAT_A IS_A ANIMAL")
    print("                  DOG_A IS_A MAMMAL -> DOG_A IS_A ANIMAL")
    print(f"  Candidate after first example: {'NONE' if first is None else first.id}")
    print(f"  Candidate after second example: {'NONE' if second is None else second.id}")
    if second is not None:
        print(f"  Generalized pattern: {second.signature}")
        print(f"  Demonstrations grouped: {len(second.demonstrations)}")
    print(f"  Active executable rules: {len(interface.rules())}")
    print(f"  Outcome: {'PASS' if passed else 'FAIL'}")
    print("  Boundary: Eru detects a repeated structure; it has not invented the rule's meaning.")
    print("  The candidate remains provisional and cannot drive inference.")
    return passed

def run_candidate_gate_demo() -> bool:
    """Show that a proposed rule is inert until the explicit approval API runs."""
    interface = DeveloperInterface()
    _assert_background(interface, "CANDIDATE", ("(DOG_A IS_A DOG)",))
    dog = _entity(interface, "DOG")
    x = Variable("x")
    rule = TripleRule(
        "class membership follows IS_A",
        (TriplePattern(x, "IS_A", dog),),
        TriplePattern(x, "MEMBER_OF", dog),
        safety=RuleSafety.DEFEASIBLE,
    )
    premise = _find_proposition(interface, ("DOG_A", "IS_A", "DOG"))
    evidence = interface.workspace.reasoner.core.evidence_for(premise.id)
    candidate = interface.propose_inductive_rule(
        rule,
        interpretation="A candidate generalization from the supplied example.",
        supporting_evidence_ids=(str(evidence[0].id),),
    )
    before = interface.infer()
    before_prop = _find_proposition(interface, ("DOG_A", "MEMBER_OF", "DOG"))
    before_status = (
        PropositionAssessment.UNKNOWN if before_prop is None
        else interface.workspace.reasoner.core.assessment_for(before_prop.id)
    )
    approved_rule = interface.approve_candidate_rule(candidate.id)
    after = interface.infer()
    after_prop = _find_proposition(interface, ("DOG_A", "MEMBER_OF", "DOG"))
    after_status = (
        PropositionAssessment.UNKNOWN if after_prop is None
        else interface.workspace.reasoner.core.assessment_for(after_prop.id)
    )
    passed = (
        before_status is PropositionAssessment.UNKNOWN
        and after_status is PropositionAssessment.INFERRED
        and approved_rule == rule
        and len(after.inferences) == 1
    )
    print("\n" + "=" * 72)
    print("C2 — Candidate rule approval gate")
    print(f"  Candidate hypothesis: {candidate.id} ({candidate.status.value})")
    print(f"  Before approval: {before_status.value}; derivations={len(before.inferences)}")
    print("  Explicit approval: performed by this isolated demonstration.")
    print(f"  After approval: {after_status.value}; new derivations={len(after.inferences)}")
    print(f"  Outcome: {'PASS' if passed else 'FAIL'}")
    print("  Boundary: Approval is a governance action, not proof of universal truth.")
    return passed


def run_lab(*, interactive: bool = True, include_learning_demos: bool = True) -> tuple[int, int]:
    print("ERUDITE RULE-APPLICATION AND LEARNING LAB")
    print("Manual CBit facts | Explicit rule schemas | Isolated in-memory workspaces")
    print("This tests rule application and governance, not human-like understanding.")
    passed = completed = 0
    for index, case in enumerate(CASES, start=1):
        if interactive:
            try:
                input(f"\n[{index}/5] ENTER to run {case.case_id}; Ctrl+C to stop: ")
            except EOFError:
                break
        passed += int(run_case(case.case_id))
        completed += 1
    if include_learning_demos:
        if interactive:
            try:
                input("\n[6/7] ENTER to test repeated-example pattern discovery; Ctrl+C to stop: ")
            except EOFError:
                print("Pattern discovery skipped.")
            else:
                passed += int(run_pattern_learning_demo())
                completed += 1
            try:
                input("\n[7/7] ENTER to test candidate-rule approval; Ctrl+C to stop: ")
            except EOFError:
                print("Candidate gate skipped.")
            else:
                passed += int(run_candidate_gate_demo())
                completed += 1
        else:
            passed += int(run_pattern_learning_demo())
            completed += 1
            passed += int(run_candidate_gate_demo())
            completed += 1
    print("\n" + "=" * 72)
    print(f"LAB SUMMARY: {passed}/{completed} passed; {completed - passed} failed")
    print("All workspaces were in-memory. No persistent knowledge was modified.")
    return passed, completed


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Eru's rule-application lab.")
    parser.add_argument("--case", choices=(*tuple(case.case_id for case in CASES), "C1", "C2"))
    parser.add_argument("--non-interactive", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--skip-learning-demos", action="store_true")
    args = parser.parse_args(argv)
    if args.list:
        for case in CASES:
            print(f"{case.case_id}: {case.title}")
        print("C1: Repeated-example pattern discovery")
        print("C2: Candidate rule approval gate")
        return 0
    if args.case == "C1":
        return 0 if run_pattern_learning_demo() else 1
    if args.case == "C2":
        return 0 if run_candidate_gate_demo() else 1
    if args.case:
        return 0 if run_case(args.case) else 1
    passed, completed = run_lab(
        interactive=not args.non_interactive,
        include_learning_demos=not args.skip_learning_demos,
    )
    return 0 if passed == completed else 1


if __name__ == "__main__":
    raise SystemExit(main())
