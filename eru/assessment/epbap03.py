"""EPBAP-03: generalization, adversarial checks, and proof integrity.

All cases use manually authored CBits and isolated in-memory workspaces.
This is a behavioral assessment of implemented symbolic mechanisms, not a
claim that Eru has human-like understanding or subjective experience.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.semantic_core import EvidenceStance, PropositionAssessment
from eru.knowledge.core.triple_rules import (
    RuleSafety,
    TriplePattern,
    TripleRule,
    Variable,
)
from eru.runtime.cbit_conversation import parse_cbit_tuple


@dataclass(frozen=True)
class AssessmentResult:
    case_id: str
    title: str
    passed: bool
    observations: tuple[str, ...]


def _assert(interface: DeveloperInterface, raw: str, source: str):
    """Assert one manually authored triple CBit and return its proposition."""
    parsed = parse_cbit_tuple(raw)
    interface.assert_cbit(parsed, source=source)
    subject = interface.workspace.reasoner.entity(parsed.subject).id
    obj = interface.workspace.reasoner.entity(parsed.object).id
    return next(
        item for item in interface.workspace.reasoner.core.propositions()
        if item.subject == subject and item.predicate == parsed.predicate
        and item.object == obj
    )


def _entity(interface: DeveloperInterface, label: str) -> str:
    """Resolve a CBit entity label to the referent ID required by rule patterns."""
    return str(interface.workspace.reasoner.entity(label).id)


def _find(interface: DeveloperInterface, subject: str, predicate: str, obj: str):
    subject_id = interface.workspace.reasoner.entity(subject).id
    object_id = interface.workspace.reasoner.entity(obj).id
    return next(
        (
            item for item in interface.workspace.reasoner.core.propositions()
            if item.subject == subject_id and item.predicate == predicate
            and item.object == object_id
        ),
        None,
    )


def _generalization_boundary() -> AssessmentResult:
    interface = DeveloperInterface()
    background = (
        "(CAT_A IS_A MAMMAL)",
        "(DOG_A IS_A MAMMAL)",
    )
    for index, raw in enumerate(background, 1):
        _assert(interface, raw, f"EPBAP-03:G1:background-{index}")
    x = Variable("x")
    interface.register_rule(TripleRule(
        "mammals-have-trait",
        (TriplePattern(x, "IS_A", _entity(interface, "MAMMAL")),),
        TriplePattern(x, "HAS_TRAIT", _entity(interface, "WARM_BLOODED")),
        safety=RuleSafety.DEFEASIBLE,
    ))
    run = interface.infer()
    fox = _find(interface, "FOX_A", "HAS_TRAIT", "WARM_BLOODED")
    cat = _find(interface, "CAT_A", "HAS_TRAIT", "WARM_BLOODED")
    passed = (
        run.converged and cat is not None and fox is None
        and interface.workspace.reasoner.core.assessment_for(cat.id)
        is PropositionAssessment.INFERRED
    )
    return AssessmentResult(
        "G1", "Do not generalize to an entity with no matching premise", passed,
        (
            f"Manually supplied premises: {len(background)}",
            f"Known matching instances derived: {int(cat is not None) + int(_find(interface, 'DOG_A', 'HAS_TRAIT', 'WARM_BLOODED') is not None)}",
            f"Unmentioned FOX_A conclusion created: {fox is not None}",
            "Boundary: the rule applies only where its premise structurally matches.",
        ),
    )


def _exception_is_local() -> AssessmentResult:
    interface = DeveloperInterface()
    background = (
        "(PENGUIN_A IS_A BIRD)",
        "(PENGUIN_A IS_A PENGUIN)",
        "(SPARROW_A IS_A BIRD)",
    )
    for index, raw in enumerate(background, 1):
        _assert(interface, raw, f"EPBAP-03:G2:background-{index}")
    x = Variable("x")
    interface.register_rule(TripleRule(
        "birds-fly-except-penguins",
        (TriplePattern(x, "IS_A", _entity(interface, "BIRD")),),
        TriplePattern(x, "CAN", _entity(interface, "FLY")),
        safety=RuleSafety.DEFEASIBLE,
        exceptions=(TriplePattern(x, "IS_A", _entity(interface, "PENGUIN")),),
    ))
    run = interface.infer()
    penguin = _find(interface, "PENGUIN_A", "CAN", "FLY")
    sparrow = _find(interface, "SPARROW_A", "CAN", "FLY")
    passed = (
        run.converged and penguin is None and sparrow is not None
        and interface.workspace.reasoner.core.assessment_for(sparrow.id)
        is PropositionAssessment.INFERRED
    )
    return AssessmentResult(
        "G2", "An exception blocks only the matching binding", passed,
        (
            f"Penguin flight conclusion created: {penguin is not None}",
            f"Sparrow flight conclusion derived: {sparrow is not None}",
            f"Derivations: {len(run.inferences)}",
            "Boundary: this tests explicit exception matching, not biological truth.",
        ),
    )


def _correlation_is_not_a_rule() -> AssessmentResult:
    interface = DeveloperInterface()
    background = (
        "(PLANT_A GROWS_NEAR RIVER_A)",
        "(PLANT_A HAS_PROPERTY GREEN)",
    )
    for index, raw in enumerate(background, 1):
        _assert(interface, raw, f"EPBAP-03:G3:background-{index}")
    run = interface.infer()
    causal = _find(interface, "RIVER_A", "CAUSES", "GREEN_PLANT_A")
    passed = not run.inferences and causal is None and interface.rules() == ()
    return AssessmentResult(
        "G3", "Co-occurrence does not create a causal rule", passed,
        (
            f"Co-occurring observations: {len(background)}",
            f"Rules supplied: {len(interface.rules())}",
            f"Unjustified causal proposition created: {causal is not None}",
            "Boundary: the engine does not invent a causal bridge from correlation alone.",
        ),
    )


def _counterevidence_keeps_claim_challenged() -> AssessmentResult:
    interface = DeveloperInterface()
    support = _assert(
        interface, "(ROBOT_A HAS_PROPERTY ALWAYS_RELIABLE)",
        "EPBAP-03:G4:support",
    )
    challenge = _assert(
        interface, "(ROBOT_A HAS_EVENT FAILURE_RECORDED)",
        "EPBAP-03:G4:challenge",
    )
    registry = interface.workspace.hypotheses
    candidate = registry.propose(
        "GENERALIZATION", "ROBOT_RELIABILITY",
        "Robot A is always reliable.",
    )
    support_evidence = interface.workspace.reasoner.core.evidence_for(support.id)[0]
    challenge_evidence = interface.workspace.reasoner.core.evidence_for(challenge.id)[0]
    registry.attach_evidence(candidate.id, str(support_evidence.id), supports=True)
    reviewed = registry.attach_evidence(
        candidate.id, str(challenge_evidence.id), supports=False
    )
    passed = (
        reviewed.status is HypothesisStatus.CHALLENGED
        and len(reviewed.evidence) == 2
        and interface.rules() == ()
    )
    return AssessmentResult(
        "G4", "Counterevidence challenges a universal claim without erasing history", passed,
        (
            f"Evidence records retained: {len(reviewed.evidence)}",
            f"Claim status: {reviewed.status.value}",
            f"Active executable rules: {len(interface.rules())}",
            "Boundary: a recorded failure challenges the claim; it does not auto-rewrite it.",
        ),
    )


def _insufficient_examples_do_not_create_candidate() -> AssessmentResult:
    interface = DeveloperInterface()
    one_premise = _assert(
        interface, "(CAT_A IS_A MAMMAL)", "EPBAP-03:G5:premise-1"
    )
    one_conclusion = _assert(
        interface, "(CAT_A HAS_TRAIT WARM_BLOODED)", "EPBAP-03:G5:conclusion-1"
    )
    first = interface.learn_rule_candidate(
        (one_premise.id,), one_conclusion.id, minimum_demonstrations=2
    )
    dog_premise = _assert(
        interface, "(DOG_A IS_A MAMMAL)", "EPBAP-03:G5:premise-2"
    )
    dog_conclusion = _assert(
        interface, "(DOG_A HAS_TRAIT WARM_BLOODED)", "EPBAP-03:G5:conclusion-2"
    )
    second = interface.learn_rule_candidate(
        (dog_premise.id,), dog_conclusion.id, minimum_demonstrations=2
    )
    passed = (
        first is None and second is not None
        and len(second.demonstrations) == 2
        and interface.rules() == ()
    )
    return AssessmentResult(
        "G5", "One example is insufficient for a two-demonstration candidate", passed,
        (
            f"Candidate after one demonstration: {first is not None}",
            f"Candidate after second matching demonstration: {second is not None}",
            f"Demonstrations retained: {0 if second is None else len(second.demonstrations)}",
            f"Active rules without approval: {len(interface.rules())}",
        ),
    )


def _proof_chain_is_recoverable() -> AssessmentResult:
    interface = DeveloperInterface()
    _assert(interface, "(SPARK_A HAS_STATE PRESENT)", "EPBAP-03:G6:background")
    x = Variable("x")
    present = _entity(interface, "PRESENT")
    ignition = _entity(interface, "IGNITION")
    flame = _entity(interface, "FLAME")
    interface.register_rule(TripleRule(
        "spark-starts-fire",
        (TriplePattern(x, "HAS_STATE", present),),
        TriplePattern(x, "HAS_STATE", ignition),
        safety=RuleSafety.DEDUCTIVE,
    ))
    interface.register_rule(TripleRule(
        "ignition-produces-flame",
        (TriplePattern(x, "HAS_STATE", ignition),),
        TriplePattern(x, "HAS_STATE", flame),
        safety=RuleSafety.DEDUCTIVE,
    ))
    run = interface.infer()
    ignition = _find(interface, "SPARK_A", "HAS_STATE", "IGNITION")
    flame = _find(interface, "SPARK_A", "HAS_STATE", "FLAME")
    core = interface.workspace.reasoner.core
    ignition_derivations = () if ignition is None else core.derivations_for(ignition.id)
    flame_derivations = () if flame is None else core.derivations_for(flame.id)
    first_link = bool(ignition_derivations) and bool(ignition_derivations[0].premises)
    second_link = bool(flame_derivations) and bool(flame_derivations[0].premises)
    if first_link and second_link:
        first_premise = core.get_proposition(ignition_derivations[0].premises[0])
        second_premise = core.get_proposition(flame_derivations[0].premises[0])
        connected = (
            first_premise is not None and second_premise is not None
            and second_premise.id == ignition.id
            and first_premise.predicate == "HAS_STATE"
        )
    else:
        connected = False
    passed = (
        run.converged and ignition is not None and flame is not None
        and first_link and second_link and connected
    )
    return AssessmentResult(
        "G6", "A chained conclusion retains a traversable premise chain", passed,
        (
            f"Intermediate proposition exists: {ignition is not None}",
            f"Final proposition exists: {flame is not None}",
            f"Intermediate derivation recorded: {first_link}",
            f"Final derivation points to intermediate: {connected}",
            "Boundary: this checks stored derivation links, not natural-language explanation quality.",
        ),
    )


def _large_mixed_knowledge_base() -> AssessmentResult:
    interface = DeveloperInterface()
    reasoner = interface.workspace.reasoner
    # A large set of irrelevant facts ensures the engine must filter facts as
    # well as rules. Only eight predicates have rules and matching facts.
    for index in range(40):
        subject = reasoner.entity(f"TARGET_{index:03d}")
        obj = reasoner.entity(f"VALUE_{index:03d}")
        predicate = f"ACTIVE_PREDICATE_{index % 8}"
        proposition = reasoner.create_triple(subject, predicate, obj)
        reasoner.add_evidence(
            proposition.id, EvidenceStance.SUPPORTS,
            f"EPBAP-03:G7:active-fact-{index}", 1.0,
        )
    for index in range(1_000):
        subject = reasoner.entity(f"NOISE_SUBJECT_{index:04d}")
        obj = reasoner.entity(f"NOISE_VALUE_{index:04d}")
        proposition = reasoner.create_triple(subject, "UNRELATED_NOISE", obj)
        reasoner.add_evidence(
            proposition.id, EvidenceStance.SUPPORTS,
            f"EPBAP-03:G7:noise-fact-{index}", 1.0,
        )
    for index in range(5_000):
        x, y = Variable(f"x{index}"), Variable(f"y{index}")
        predicate = f"ACTIVE_PREDICATE_{index}" if index < 8 else f"UNMATCHED_PREDICATE_{index}"
        interface.register_rule(TripleRule(
            f"large-base-rule-{index}",
            (TriplePattern(x, predicate, y),),
            TriplePattern(x, f"DERIVED_{index}", y),
        ))
    run = interface.infer()
    passed = (
        run.converged and len(run.inferences) == 40
        and run.stats.registered_rules == 5_000
        and run.stats.evaluated_rules == 16
        and run.stats.pattern_match_attempts == 80
        and run.stats.fact_candidates_scanned == 80
    )
    return AssessmentResult(
        "G7", "5,000-rule mixed knowledge-base selectivity benchmark", passed,
        (
            f"Registered rules: {run.stats.registered_rules}",
            f"Total supported facts: {1_040}",
            f"Candidate rules across rounds: {run.stats.candidate_rules}",
            f"Rules actually evaluated: {run.stats.evaluated_rules}",
            f"Fact candidates scanned: {run.stats.fact_candidates_scanned}",
            f"Pattern match attempts: {run.stats.pattern_match_attempts}",
            f"New derivations: {len(run.inferences)}",
            "Boundary: deterministic operation counts for this workload, not a universal runtime guarantee.",
        ),
    )


CASE_FUNCTIONS = {
    "G1": _generalization_boundary,
    "G2": _exception_is_local,
    "G3": _correlation_is_not_a_rule,
    "G4": _counterevidence_keeps_claim_challenged,
    "G5": _insufficient_examples_do_not_create_candidate,
    "G6": _proof_chain_is_recoverable,
    "G7": _large_mixed_knowledge_base,
}
CASES = tuple(CASE_FUNCTIONS.values())


def run_case(case_id: str) -> AssessmentResult:
    try:
        return CASE_FUNCTIONS[case_id]()
    except KeyError as error:
        raise KeyError(f"unknown EPBAP-03 case: {case_id}") from error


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
    print(f"\nEPBAP-03 SUMMARY: {passed}/{len(results)} passed; {len(results) - passed} failed.")
    print("All cases use isolated in-memory workspaces; persistent knowledge is unchanged.")
    return tuple(results)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run EPBAP-03 generalization, adversarial, and proof-integrity assessment."
    )
    parser.add_argument("--case", choices=tuple(CASE_FUNCTIONS))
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
