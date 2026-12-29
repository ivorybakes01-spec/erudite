import unittest

from eru.assessment.inference_lab import (
    CASES, _assert_background, _entity, _find_proposition, _rules_for,
    _target_for, run_candidate_gate_demo, run_case,
)
from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.semantic_core import PropositionAssessment
from eru.knowledge.core.triple_rules import RuleSafety, TriplePattern, TripleRule, Variable


class InferenceLabTests(unittest.TestCase):
    def test_lab_has_five_distinct_manual_inference_cases(self):
        self.assertEqual(len(CASES), 5)
        self.assertEqual({case.case_id for case in CASES}, {"R1", "R2", "R3", "R4", "R5"})

    def test_each_case_matches_its_expected_inference_outcome(self):
        for case in CASES:
            with self.subTest(case=case.case_id):
                self.assertTrue(run_case(case.case_id, show_trace=False))

    def test_multistep_chain_has_a_derivation_chain(self):
        interface = DeveloperInterface()
        _assert_background(interface, "R2", (
            "(ANIMAL_A IS_A MAMMAL)", "(MAMMAL HAS_PROPERTY WARM_BLOODED)",
        ))
        for rule in _rules_for(interface, "R2"):
            interface.register_rule(rule)
        result = interface.infer(max_rounds=8, max_inferences=100)
        target = _find_proposition(interface, _target_for("R2"))
        self.assertIsNotNone(target)
        self.assertIs(
            interface.workspace.reasoner.core.assessment_for(target.id),
            PropositionAssessment.INFERRED,
        )
        self.assertTrue(interface.workspace.reasoner.core.derivations_for(target.id))
        self.assertGreaterEqual(len(result.inferences), 2)

    def test_missing_premise_does_not_create_conclusion(self):
        interface = DeveloperInterface()
        _assert_background(interface, "R3", (
            "(OBJECT_A HAS_STATE DAMAGED)", "(REPAIR_A HAS_TARGET OBJECT_A)",
        ))
        for rule in _rules_for(interface, "R3"):
            interface.register_rule(rule)
        interface.infer()
        self.assertIsNone(_find_proposition(interface, _target_for("R3")))

    def test_exception_blocks_otherwise_applicable_rule(self):
        interface = DeveloperInterface()
        _assert_background(interface, "R4", (
            "(AGENT_A HAS_STATUS APPROVED)", "(AGENT_A HAS_STATUS SUSPENDED)",
        ))
        for rule in _rules_for(interface, "R4"):
            interface.register_rule(rule)
        interface.infer()
        self.assertIsNone(_find_proposition(interface, _target_for("R4")))

    def test_facts_from_different_contexts_are_not_combined(self):
        interface = DeveloperInterface()
        _assert_background(interface, "R5", (
            "context=room-a (AGENT_A HAS_KEY TRUE)",
            "context=room-b (AGENT_A HAS_PERMISSION TRUE)",
        ))
        for rule in _rules_for(interface, "R5"):
            interface.register_rule(rule)
        interface.infer()
        self.assertIsNone(_find_proposition(interface, _target_for("R5")))

    def test_candidate_rule_is_inert_until_explicit_approval(self):
        self.assertTrue(run_candidate_gate_demo())

    def test_candidate_is_not_added_to_active_rules_when_proposed(self):
        interface = DeveloperInterface()
        _assert_background(interface, "CANDIDATE", ("(DOG_A IS_A DOG)",))
        dog = _entity(interface, "DOG")
        x = Variable("x")
        rule = TripleRule(
            "candidate-only",
            (TriplePattern(x, "IS_A", dog),),
            TriplePattern(x, "MEMBER_OF", dog),
            safety=RuleSafety.DEFEASIBLE,
        )
        premise = _find_proposition(interface, ("DOG_A", "IS_A", "DOG"))
        evidence = interface.workspace.reasoner.core.evidence_for(premise.id)
        candidate = interface.propose_inductive_rule(
            rule,
            interpretation="Unapproved candidate from one supplied example.",
            supporting_evidence_ids=(str(evidence[0].id),),
        )
        self.assertEqual(interface.rules(), ())
        self.assertEqual(interface.infer().inferences, ())
        self.assertEqual(interface.candidate_rule(candidate.id), rule)


if __name__ == "__main__":
    unittest.main()
