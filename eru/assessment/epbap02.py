"""EPBAP-02: rule discovery, counterexample handling, revision, and scale."""

from __future__ import annotations

import argparse
from dataclasses import dataclass

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.semantic_core import EvidenceStance
from eru.knowledge.core.triple_rules import TriplePattern, TripleRule, Variable
from eru.runtime.cbit_conversation import parse_cbit_tuple


@dataclass(frozen=True)
class AssessmentResult:
    case_id: str
    title: str
    passed: bool
    observations: tuple[str, ...]


def _assert(interface: DeveloperInterface, raw: str, source: str):
    parsed = parse_cbit_tuple(raw)
    interface.assert_cbit(parsed, source=source)
    subject_id = interface.workspace.reasoner.entity(parsed.subject).id
    object_id = interface.workspace.reasoner.entity(parsed.object).id
    return next(
        proposition
        for proposition in interface.workspace.reasoner.core.propositions()
        if proposition.subject == subject_id
        and proposition.object == object_id
        and proposition.predicate == parsed.predicate
    )


def _evidence_id(interface: DeveloperInterface, raw: str, source: str) -> str:
    proposition = _assert(interface, raw, source)
    evidence = interface.workspace.reasoner.core.evidence_for(proposition.id)
    if not evidence:
        raise RuntimeError(f"asserted CBit has no evidence record: {raw}")
    return str(evidence[0].id)


def _pattern_learning() -> AssessmentResult:
    interface = DeveloperInterface()
    examples = (
        "(CAT_A IS_A MAMMAL)", "(CAT_A IS_A ANIMAL)",
        "(DOG_A IS_A MAMMAL)", "(DOG_A IS_A ANIMAL)",
    )
    for index, raw in enumerate(examples, 1):
        _assert(interface, raw, f"EPBAP-02:L1:example-{index}")
    core = interface.workspace.reasoner.core

    def proposition(raw_subject: str, raw_object: str):
        return next(
            item for item in core.propositions()
            if item.predicate == "IS_A"
            and item.subject == interface.workspace.reasoner.entity(raw_subject).id
            and item.object == interface.workspace.reasoner.entity(raw_object).id
        )

    cat_premise = proposition("CAT_A", "MAMMAL")
    cat_conclusion = proposition("CAT_A", "ANIMAL")
    dog_premise = proposition("DOG_A", "MAMMAL")
    dog_conclusion = proposition("DOG_A", "ANIMAL")
    first = interface.learn_rule_candidate(
        (cat_premise.id,), cat_conclusion.id, minimum_demonstrations=2
    )
    second = interface.learn_rule_candidate(
        (dog_premise.id,), dog_conclusion.id, minimum_demonstrations=2
    )
    hypotheses = tuple(
        item for item in interface.workspace.hypotheses.all()
        if item.target_kind == "LEARNED_RULE"
    )
    passed = (
        first is None and second is not None
        and len(second.demonstrations) == 2
        and len(hypotheses) == 1
        and hypotheses[0].status is HypothesisStatus.CANDIDATE
        and interface.rules() == ()
    )
    return AssessmentResult(
        "L1", "Repeated examples create only a provisional pattern", passed,
        (
            f"First example candidate: {first!r}",
            f"Second example demonstrations: {0 if second is None else len(second.demonstrations)}",
            f"Hypothesis status: {hypotheses[0].status.value if hypotheses else 'MISSING'}",
            f"Active executable rules: {len(interface.rules())}",
        ),
    )


def _counterexample_challenge() -> AssessmentResult:
    interface = DeveloperInterface()
    support = _evidence_id(
        interface, "(CAT_A HAS_PROPERTY WARM_BLOODED)", "EPBAP-02:L2:support"
    )
    counterexample_premise = _evidence_id(
        interface, "(BAT_A IS_A MAMMAL)", "EPBAP-02:L2:counterexample-premise"
    )
    challenge = _evidence_id(
        interface, "(BAT_A HAS_PROPERTY NOT_WARM_BLOODED)", "EPBAP-02:L2:counterexample"
    )
    hypothesis = interface.workspace.hypotheses.propose(
        "INDUCTIVE_RULE", "RULE:ALL_MAMMALS_WARM_BLOODED",
        "All mammals have the warm-blooded property.",
    )
    registry = interface.workspace.hypotheses
    registry.attach_evidence(hypothesis.id, support, supports=True)
    registry.attach_evidence(
        hypothesis.id, counterexample_premise, supports=False
    )
    challenged = registry.attach_evidence(
        hypothesis.id, challenge, supports=False
    )
    passed = (
        challenged.status is HypothesisStatus.CHALLENGED
        and len(challenged.evidence) == 3
        and interface.rules() == ()
    )
    return AssessmentResult(
        "L2", "Counterexample evidence challenges rather than silently edits a rule",
        passed,
        (
            f"Evidence records: {len(challenged.evidence)}",
            f"Status after challenge: {challenged.status.value}",
            "Active rules unchanged: yes" if not interface.rules() else "Active rules changed",
        ),
    )


def _scope_separation() -> AssessmentResult:
    interface = DeveloperInterface()
    registry = interface.workspace.hypotheses
    forest = registry.propose(
        "INDUCTIVE_RULE", "RULE:ANIMAL_ACTIVE",
        "Animals are active under the forest conditions represented here.",
        context="habitat=forest",
    )
    desert = registry.propose(
        "INDUCTIVE_RULE", "RULE:ANIMAL_ACTIVE",
        "Animals are active under the desert conditions represented here.",
        context="habitat=desert",
    )
    comparison = registry.compare(forest.id, desert.id)
    passed = (
        comparison.same_target
        and not comparison.same_context
        and forest.id != desert.id
        and len(registry.all()) == 2
    )
    return AssessmentResult(
        "L3", "Different contexts remain separate hypotheses", passed,
        (
            f"Same target: {comparison.same_target}",
            f"Same context: {comparison.same_context}",
            f"Relationship: {comparison.relation.value}",
            "Candidates merged: no",
        ),
    )


def _evidence_accounting() -> AssessmentResult:
    interface = DeveloperInterface()
    registry = interface.workspace.hypotheses
    hypothesis = registry.propose(
        "INDUCTIVE_RULE", "RULE:REPAIR_RESTORES",
        "Completed repair restores its target.",
    )
    evidence_ids = tuple(
        _evidence_id(interface, raw, f"EPBAP-02:L4:evidence-{index}")
        for index, raw in enumerate(
            (
                "(OBJECT_A HAS_STATE RESTORED)",
                "(OBJECT_B HAS_STATE RESTORED)",
                "(OBJECT_C HAS_STATE RESTORED)",
                "(OBJECT_D HAS_STATE DAMAGED)",
            ),
            1,
        )
    )
    for evidence_id in evidence_ids[:3]:
        registry.attach_evidence(hypothesis.id, evidence_id, supports=True)
    result = registry.attach_evidence(
        hypothesis.id, evidence_ids[3], supports=False
    )
    supports = sum(item.stance == "SUPPORTS" for item in result.evidence)
    challenges = sum(item.stance == "CHALLENGES" for item in result.evidence)
    passed = (
        supports == 3 and challenges == 1
        and result.status is HypothesisStatus.CHALLENGED
        and not hasattr(result, "confidence")
    )
    return AssessmentResult(
        "L4", "Evidence is counted and classified, not converted into probability",
        passed,
        (
            f"Supporting evidence records: {supports}",
            f"Challenging evidence records: {challenges}",
            f"Status: {result.status.value}",
            "Confidence/probability invented: no",
        ),
    )


def _supersession() -> AssessmentResult:
    interface = DeveloperInterface()
    registry = interface.workspace.hypotheses
    old = registry.propose(
        "INDUCTIVE_RULE", "RULE:ACCESS",
        "Anyone with a permit may enter.",
        context="facility=A",
    )
    replacement = registry.propose(
        "INDUCTIVE_RULE", "RULE:ACCESS",
        "A person with a valid permit may enter unless suspended.",
        context="facility=A",
    )
    superseded = registry.supersede(
        old.id, replacement.id,
        reason="Replacement narrows the rule and states its exception.",
    )
    passed = (
        superseded.status is HypothesisStatus.SUPERSEDED
        and superseded.superseded_by == replacement.id
        and replacement.status is HypothesisStatus.CANDIDATE
        and len(superseded.history) == 1
    )
    return AssessmentResult(
        "L5", "Rule refinement preserves the previous hypothesis history",
        passed,
        (
            f"Previous status: {superseded.status.value}",
            f"Replacement status: {replacement.status.value}",
            f"Supersession link recorded: {superseded.superseded_by == replacement.id}",
            f"History entries: {len(superseded.history)}",
        ),
    )


def _rejection_is_terminal() -> AssessmentResult:
    interface = DeveloperInterface()
    registry = interface.workspace.hypotheses
    evidence_id = _evidence_id(
        interface, "(CLAIM_A HAS_STATUS DISPUTED)", "EPBAP-02:L6:evidence"
    )
    hypothesis = registry.propose(
        "INDUCTIVE_RULE", "RULE:UNSUPPORTED",
        "This candidate is deliberately rejected.",
    )
    registry.attach_evidence(hypothesis.id, evidence_id, supports=True)
    rejected = registry.adjudicate(
        hypothesis.id, HypothesisStatus.REJECTED,
        reason="The candidate is contradicted by the reviewed evidence.",
    )
    blocked = False
    try:
        registry.attach_evidence(hypothesis.id, evidence_id, supports=False)
    except ValueError:
        blocked = True
    passed = rejected.status is HypothesisStatus.REJECTED and blocked
    return AssessmentResult(
        "L6", "Rejected candidates cannot silently re-enter the learning process",
        passed,
        (
            f"Final status: {rejected.status.value}",
            f"Further evidence blocked: {blocked}",
            "Automatic reactivation: no",
        ),
    )


def _candidate_gate() -> AssessmentResult:
    interface = DeveloperInterface()
    support = _evidence_id(
        interface, "(DOG_A IS_A DOG)", "EPBAP-02:L7:support"
    )
    challenge = _evidence_id(
        interface, "(DOG_A IS_A NOT_ANIMAL)", "EPBAP-02:L7:challenge"
    )
    x = Variable("x")
    rule = TripleRule(
        "candidate-dog-classification",
        (TriplePattern(x, "IS_A", interface.workspace.reasoner.entity("DOG").id),),
        TriplePattern(x, "MEMBER_OF", interface.workspace.reasoner.entity("ANIMAL").id),
    )
    hypothesis = interface.propose_inductive_rule(
        rule,
        interpretation="A dog classification implies membership in the animal class.",
        supporting_evidence_ids=(support,),
        challenging_evidence_ids=(challenge,),
    )
    passed = (
        hypothesis.status is HypothesisStatus.CHALLENGED
        and interface.rules() == ()
        and interface.candidate_rule(hypothesis.id) == rule
    )
    return AssessmentResult(
        "L7", "A challenged executable rule remains inactive pending adjudication",
        passed,
        (
            f"Candidate status: {hypothesis.status.value}",
            f"Active rules: {len(interface.rules())}",
            "Candidate definition retained: yes",
        ),
    )


def _scale_test() -> AssessmentResult:
    interface = DeveloperInterface()
    subject = interface.workspace.reasoner.entity("SCALE_SUBJECT")
    value = interface.workspace.reasoner.entity("SCALE_VALUE")
    fact = interface.workspace.reasoner.create_triple(
        subject, "PREDICATE_317", value
    )
    interface.workspace.reasoner.add_evidence(
        fact.id, EvidenceStance.SUPPORTS,
        "EPBAP-02:P1:background", 1.0,
    )
    for index in range(500):
        x, y = Variable(f"x{index}"), Variable(f"y{index}")
        interface.register_rule(TripleRule(
            f"scale-rule-{index}",
            (TriplePattern(x, f"PREDICATE_{index}", y),),
            TriplePattern(x, f"DERIVED_{index}", y),
        ))
    run = interface.infer()
    passed = (
        run.converged and len(run.inferences) == 1
        and run.stats.registered_rules == 500
        and run.stats.evaluated_rules <= 2
        and run.stats.fact_candidates_scanned <= 2
    )
    return AssessmentResult(
        "P1", "500-rule indexed selection", passed,
        (
            f"Registered rules: {run.stats.registered_rules}",
            f"Candidate rule checks across fixed-point rounds: {run.stats.candidate_rules}",
            f"Rules actually evaluated: {run.stats.evaluated_rules}",
            f"Fact candidates scanned: {run.stats.fact_candidates_scanned}",
            f"Pattern match attempts: {run.stats.pattern_match_attempts}",
            f"New derivations: {len(run.inferences)}",
        ),
    )


CASE_FUNCTIONS = {
    "L1": _pattern_learning,
    "L2": _counterexample_challenge,
    "L3": _scope_separation,
    "L4": _evidence_accounting,
    "L5": _supersession,
    "L6": _rejection_is_terminal,
    "L7": _candidate_gate,
    "P1": _scale_test,
}
CASES = tuple(CASE_FUNCTIONS.values())


def run_case(case_id: str) -> AssessmentResult:
    try:
        selected = CASE_FUNCTIONS[case_id]
    except KeyError as error:
        raise KeyError(f"unknown EPBAP-02 case: {case_id}") from error
    return selected()


def run_all(*, interactive: bool = True) -> tuple[AssessmentResult, ...]:
    results = []
    for case in CASES:
        if interactive:
            input(f"\nPress Enter to administer {case.__name__}...")
        result = case()
        results.append(result)
        print("\n" + "=" * 72)
        print(f"{result.case_id} — {result.title}")
        for observation in result.observations:
            print(f"  {observation}")
        print(f"  RESULT: {'PASS' if result.passed else 'FAIL'}")
    passed = sum(item.passed for item in results)
    print(f"\nEPBAP-02 SUMMARY: {passed}/{len(results)} passed; {len(results) - passed} failed.")
    return tuple(results)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run EPBAP-02 rule learning and scale assessment.")
    parser.add_argument("--case", choices=("L1", "L2", "L3", "L4", "L5", "L6", "L7", "P1"))
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--non-interactive", action="store_true")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    if args.list:
        for case_id, case in CASE_FUNCTIONS.items():
            print(f"{case_id} — {case.__name__}")
        return 0
    if args.case:
        result = run_case(args.case)
        print(f"{result.case_id} — {result.title}: {'PASS' if result.passed else 'FAIL'}")
        for observation in result.observations:
            print(f"  {observation}")
        return 0 if result.passed else 1
    results = run_all(interactive=not args.non_interactive)
    return 0 if all(item.passed for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
