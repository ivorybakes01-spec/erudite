from __future__ import annotations

import unittest

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.semantic_core import (
    EvidenceStance,
    Polarity,
    PropositionAssessment,
)
from eru.knowledge.core.triple_rules import TriplePattern, TripleRule, Variable
from eru.runtime.cbit_conversation import find_matching_cbits, parse_cbit_tuple
from eru.runtime.cbit_question import answer_cbit_question, parse_cbit_question


class CBitQuestionReasoningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.interface = DeveloperInterface()

    def question(self, text: str):
        parsed = parse_cbit_question(text)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        return parsed

    def ask(self, cbit: str):
        return answer_cbit_question(
            self.interface,
            self.question(f"QUESTION[ASK {cbit}]"),
        )

    def support(self, cbit: str, *, confidence: float = 1.0):
        return self.interface.assert_cbit(
            parse_cbit_tuple(cbit),
            source="test:evidence",
            confidence=confidence,
        )

    def add_opposite_polarity_support(self, cbit: str, polarity: Polarity):
        observation = self.interface.observe(parse_cbit_tuple(cbit))
        source = observation.cbit.proposition
        opposite = self.interface.workspace.reasoner.core.create_proposition(
            source.predicate,
            source.arguments,
            polarity=polarity,
            scope=source.scope,
            quantification=source.quantification,
            context=source.context,
            data=source.data,
        )
        self.interface.add_evidence(
            opposite.id, EvidenceStance.SUPPORTS, "test:opposite-polarity", 1.0
        )
        return opposite

    def test_parser_requires_one_ask_after_all_assumptions(self) -> None:
        parsed = self.question(
            "QUESTION[ASSUME TRUE (DOG IS_A ANIMAL); "
            "ASSUME TRUE (ANIMAL CAN BREATHE); ASK (DOG CAN BREATHE)]"
        )
        self.assertEqual(len(parsed.assumptions), 2)
        self.assertEqual(parsed.query.subject, "DOG")
        with self.assertRaisesRegex(ValueError, "exactly one ASK"):
            parse_cbit_question(
                "QUESTION[ASK (DOG CAN BREATHE); ASK (CAT CAN BREATHE)]"
            )
        with self.assertRaisesRegex(ValueError, "after all ASSUME"):
            parse_cbit_question(
                "QUESTION[ASK (DOG CAN BREATHE); ASSUME TRUE (DOG IS_A ANIMAL)]"
            )

    def test_question_with_no_support_is_unknown_not_false(self) -> None:
        result = self.ask("(DOG CAN FLY)")
        self.assertEqual(result.status, "UNKNOWN")
        self.assertEqual(result.answer, "UNKNOWN")
        self.assertEqual(result.matches, ())

    def test_question_branch_does_not_mutate_original_interface(self) -> None:
        self.support("(DOG IS_A ANIMAL)")
        self.support("(ANIMAL CAN BREATHE)")
        x, y, z = Variable("x"), Variable("y"), Variable("z")
        self.interface.register_rule(
            TripleRule(
                "inherit ability",
                (TriplePattern(x, "IS_A", y), TriplePattern(y, "CAN", z)),
                TriplePattern(x, "CAN", z),
            )
        )
        before = self.interface.snapshot()
        result = answer_cbit_question(
            self.interface,
            self.question(
                "QUESTION[ASSUME TRUE (DOG IS_A ANIMAL), "
                "ASSUME TRUE (ANIMAL CAN BREATHE), ASK (DOG CAN BREATHE)]"
            ),
        )
        self.assertEqual(result.status, "ANSWERED")
        self.assertEqual(self.interface.snapshot(), before)
        self.assertEqual(
            find_matching_cbits(
                self.interface, parse_cbit_tuple("(DOG CAN BREATHE)")
            ),
            (),
        )
        self.assertEqual(
            len(find_matching_cbits(
                result.branch, parse_cbit_tuple("(DOG CAN BREATHE)")
            )),
            1,
        )

    def test_temporary_true_assumption_can_support_a_direct_answer(self) -> None:
        result = answer_cbit_question(
            self.interface,
            self.question(
                "QUESTION[ASSUME TRUE (DOG CAN BARK), ASK (DOG CAN BARK)]"
            ),
        )
        self.assertEqual(result.status, "ANSWERED")
        self.assertEqual(result.answer, "TRUE")
        self.assertEqual(result.matches[0].assessment, PropositionAssessment.SUPPORTED)
        self.assertEqual(
            result.matches[0].evidence[0].source,
            "question:hypothetical-assumption",
        )

    def test_temporary_false_assumption_overrides_stored_positive_only_in_branch(self) -> None:
        original, _ = self.support("(DOG CAN BARK)")
        before = self.interface.snapshot()
        result = answer_cbit_question(
            self.interface,
            self.question(
                "QUESTION[ASSUME FALSE (DOG CAN BARK), ASK (DOG CAN BARK)]"
            ),
        )
        self.assertEqual(result.status, "ANSWERED")
        self.assertEqual(result.answer, "FALSE")
        self.assertEqual(result.matches[0].proposition.polarity, Polarity.NEGATIVE)
        self.assertEqual(self.interface.snapshot(), before)
        self.assertEqual(
            self.interface.inspect(original.id).assessment,
            PropositionAssessment.SUPPORTED,
        )

    def test_temporary_true_assumption_overrides_stored_negative_only_in_branch(self) -> None:
        original = self.add_opposite_polarity_support(
            "(DOG CAN BARK)", Polarity.NEGATIVE
        )
        before = self.interface.snapshot()
        result = answer_cbit_question(
            self.interface,
            self.question(
                "QUESTION[ASSUME TRUE (DOG CAN BARK), ASK (DOG CAN BARK)]"
            ),
        )
        self.assertEqual(result.status, "ANSWERED")
        self.assertEqual(result.answer, "TRUE")
        self.assertEqual(result.matches[0].proposition.polarity, Polarity.POSITIVE)
        self.assertEqual(self.interface.snapshot(), before)
        self.assertEqual(
            self.interface.inspect(original.id).assessment,
            PropositionAssessment.SUPPORTED,
        )

    def test_two_premise_rule_keeps_both_assumption_premises_in_proof(self) -> None:
        x, y, z = Variable("x"), Variable("y"), Variable("z")
        self.interface.register_rule(
            TripleRule(
                "inherit ability",
                (TriplePattern(x, "IS_A", y), TriplePattern(y, "CAN", z)),
                TriplePattern(x, "CAN", z),
            )
        )
        result = answer_cbit_question(
            self.interface,
            self.question(
                "QUESTION[ASSUME TRUE (DOG IS_A ANIMAL), "
                "ASSUME TRUE (ANIMAL CAN BREATHE), ASK (DOG CAN BREATHE)]"
            ),
        )
        self.assertEqual(result.status, "ANSWERED")
        inferred = result.matches[0]
        self.assertEqual(inferred.assessment, PropositionAssessment.INFERRED)
        derivations = result.branch.workspace.reasoner.core.derivations_for(
            inferred.proposition.id
        )
        self.assertEqual(len(derivations), 1)
        self.assertEqual(len(derivations[0].premises), 2)
        for premise_id in derivations[0].premises:
            premise = result.branch.inspect(premise_id)
            self.assertEqual(premise.assessment, PropositionAssessment.SUPPORTED)
            self.assertEqual(
                premise.evidence[0].source, "question:hypothetical-assumption"
            )

    def test_registered_rule_does_not_combine_premises_across_contexts(self) -> None:
        x, y, z = Variable("x"), Variable("y"), Variable("z")
        self.interface.register_rule(
            TripleRule(
                "inherit ability",
                (TriplePattern(x, "IS_A", y), TriplePattern(y, "CAN", z)),
                TriplePattern(x, "CAN", z),
            )
        )
        self.support("context=story-a (DOG IS_A ANIMAL)")
        self.support("context=story-b (ANIMAL CAN BREATHE)")
        result = answer_cbit_question(
            self.interface,
            self.question("QUESTION[ASK context=story-a (DOG CAN BREATHE)]"),
        )
        self.assertEqual(result.status, "UNKNOWN")
        self.assertEqual(result.matches, ())

    def test_exact_triple_query_does_not_match_quad_with_extra_role(self) -> None:
        self.support("(IMANI GIVE SCARF FOURTH=RECIPIENT:OREN)")
        self.support("(IMANI GIVE SCARF)")
        result = self.ask("(IMANI GIVE SCARF)")
        self.assertEqual(result.status, "ANSWERED")
        self.assertEqual(len(result.matches), 1)
        self.assertEqual(len(result.matches[0].proposition.arguments), 2)

    def test_open_query_reports_opposite_polarities_for_same_statement_as_conflict(self) -> None:
        self.support("(DOG CAN BARK)")
        self.add_opposite_polarity_support("(DOG CAN BARK)", Polarity.NEGATIVE)
        result = self.ask("(DOG CAN ?)")
        self.assertEqual(result.status, "CONFLICTING")
        self.assertEqual(result.answer, "CONFLICTING")
        self.assertEqual(
            {record.proposition.polarity for record in result.matches},
            {Polarity.POSITIVE, Polarity.NEGATIVE},
        )

    def test_open_query_does_not_merge_opposite_polarities_of_different_statements(self) -> None:
        self.support("(DOG CAN BARK)")
        self.add_opposite_polarity_support("(CAT CAN BARK)", Polarity.NEGATIVE)
        result = self.ask("(? CAN BARK)")
        self.assertEqual(result.status, "ANSWERED")
        self.assertIsNone(result.answer)
        self.assertEqual(len(result.matches), 2)

    def test_open_query_ignores_unknown_observations(self) -> None:
        self.interface.observe(parse_cbit_tuple("(DOG CAN BARK)"))
        result = self.ask("(DOG CAN ?)")
        self.assertEqual(result.status, "UNKNOWN")
        self.assertEqual(result.matches, ())

    def test_open_query_ignores_challenged_only_propositions(self) -> None:
        observation = self.interface.observe(parse_cbit_tuple("(DOG CAN BARK)"))
        self.interface.add_evidence(
            observation.cbit.proposition.id,
            EvidenceStance.CHALLENGES,
            "test:challenge",
            0.75,
        )
        result = self.ask("(DOG CAN ?)")
        self.assertEqual(result.status, "UNKNOWN")
        self.assertEqual(result.matches, ())

    def _add_manual_derivation(self, conclusion_text: str, rule: str, *premise_texts: str):
        conclusion = self.interface.observe(
            parse_cbit_tuple(conclusion_text)
        ).cbit.proposition
        premises = tuple(
            self.interface.observe(parse_cbit_tuple(text)).cbit.proposition.id
            for text in premise_texts
        )
        return self.interface.workspace.reasoner.core.create_derivation(
            conclusion.id, rule, premises
        )

    def test_unrelated_manual_derivation_survives_hypothetical_assumption(self) -> None:
        self.support("(CAT CAN MEOW)")
        derivation = self._add_manual_derivation(
            "(CAT IS_A FELINE)", "manual feline conclusion", "(CAT CAN MEOW)"
        )
        result = answer_cbit_question(
            self.interface,
            self.question(
                "QUESTION[ASSUME FALSE (DOG CAN BARK), ASK (CAT IS_A FELINE)]"
            ),
        )
        self.assertEqual(result.status, "ANSWERED")
        self.assertEqual(result.matches[0].assessment, PropositionAssessment.INFERRED)
        self.assertEqual(
            result.branch.workspace.reasoner.core.derivations_for(
                result.matches[0].proposition.id
            ),
            (derivation,),
        )

    def test_derivation_depending_on_overridden_evidence_is_removed(self) -> None:
        self.support("(DOG CAN BARK)")
        self._add_manual_derivation(
            "(DOG IS_NOISY TRUE)", "depends on barking", "(DOG CAN BARK)"
        )
        result = answer_cbit_question(
            self.interface,
            self.question(
                "QUESTION[ASSUME FALSE (DOG CAN BARK), ASK (DOG IS_NOISY TRUE)]"
            ),
        )
        self.assertEqual(result.status, "UNKNOWN")
        self.assertEqual(result.matches[0].assessment, PropositionAssessment.UNKNOWN)
        self.assertEqual(
            result.branch.workspace.reasoner.core.derivations_for(
                result.matches[0].proposition.id
            ),
            (),
        )

    def test_transitive_derivation_chain_is_removed_when_sole_root_is_overridden(self) -> None:
        self.support("(DOG CAN BARK)")
        self._add_manual_derivation(
            "(DOG IS_NOISY TRUE)", "first consequence", "(DOG CAN BARK)"
        )
        self._add_manual_derivation(
            "(ROOM IS_NOISY TRUE)", "downstream consequence", "(DOG IS_NOISY TRUE)"
        )
        result = answer_cbit_question(
            self.interface,
            self.question(
                "QUESTION[ASSUME FALSE (DOG CAN BARK), ASK (ROOM IS_NOISY TRUE)]"
            ),
        )
        self.assertEqual(result.status, "UNKNOWN")
        room = result.branch.observe(parse_cbit_tuple("(ROOM IS_NOISY TRUE)")).cbit
        self.assertEqual(
            result.branch.workspace.reasoner.core.derivations_for(room.id),
            (),
        )

    def test_alternate_independent_derivation_preserves_conclusion_and_downstream_proof(self) -> None:
        self.support("(DOG CAN BARK)")
        self.support("(DOG HAS_VOICE LOUD)")
        self._add_manual_derivation(
            "(DOG IS_NOISY TRUE)", "bark proof", "(DOG CAN BARK)"
        )
        independent = self._add_manual_derivation(
            "(DOG IS_NOISY TRUE)", "voice proof", "(DOG HAS_VOICE LOUD)"
        )
        downstream = self._add_manual_derivation(
            "(ROOM IS_NOISY TRUE)", "room consequence", "(DOG IS_NOISY TRUE)"
        )
        result = answer_cbit_question(
            self.interface,
            self.question(
                "QUESTION[ASSUME FALSE (DOG CAN BARK), ASK (ROOM IS_NOISY TRUE)]"
            ),
        )
        self.assertEqual(result.status, "ANSWERED")
        room = result.matches[0].proposition
        self.assertEqual(
            result.branch.workspace.reasoner.core.derivations_for(
                result.branch.observe(parse_cbit_tuple("(DOG IS_NOISY TRUE)")).cbit.id
            ),
            (independent,),
        )
        self.assertEqual(
            result.branch.workspace.reasoner.core.derivations_for(room.id),
            (downstream,),
        )

    def test_direct_evidence_on_conclusion_survives_but_dependent_derivation_is_removed(self) -> None:
        self.support("(DOG CAN BARK)")
        conclusion, _ = self.support("(DOG IS_NOISY TRUE)")
        dependent = self._add_manual_derivation(
            "(DOG IS_NOISY TRUE)", "bark proof", "(DOG CAN BARK)"
        )
        result = answer_cbit_question(
            self.interface,
            self.question(
                "QUESTION[ASSUME FALSE (DOG CAN BARK), ASK (DOG IS_NOISY TRUE)]"
            ),
        )
        self.assertEqual(result.status, "ANSWERED")
        self.assertEqual(result.matches[0].assessment, PropositionAssessment.SUPPORTED)
        self.assertEqual(
            result.branch.workspace.reasoner.core.derivations_for(conclusion.id),
            (),
        )
        self.assertIsNotNone(dependent)

    def test_independent_derivation_of_overridden_polarity_remains_conflicting(self) -> None:
        self.support("(DOG MAKES SOUND)")
        self._add_manual_derivation(
            "(DOG CAN BARK)", "independent bark proof", "(DOG MAKES SOUND)"
        )
        result = answer_cbit_question(
            self.interface,
            self.question(
                "QUESTION[ASSUME FALSE (DOG CAN BARK), ASK (DOG CAN BARK)]"
            ),
        )
        self.assertEqual(result.status, "CONFLICTING")
        self.assertEqual(
            {record.proposition.polarity for record in result.matches},
            {Polarity.POSITIVE, Polarity.NEGATIVE},
        )

    def test_challenged_premise_does_not_ground_a_manual_derivation(self) -> None:
        premise, _ = self.support("(CAT CAN MEOW)", confidence=0.4)
        self.interface.add_evidence(
            premise.id, EvidenceStance.CHALLENGES, "test:counterevidence", 0.9
        )
        self._add_manual_derivation(
            "(CAT IS_A FELINE)", "challenged premise", "(CAT CAN MEOW)"
        )
        result = answer_cbit_question(
            self.interface,
            self.question(
                "QUESTION[ASSUME FALSE (DOG CAN BARK), ASK (CAT IS_A FELINE)]"
            ),
        )
        self.assertEqual(
            self.interface.inspect(premise.id).assessment,
            PropositionAssessment.CHALLENGED,
        )
        self.assertEqual(result.status, "UNKNOWN")
        self.assertEqual(
            result.branch.workspace.reasoner.core.derivations_for(
                result.branch.observe(
                    parse_cbit_tuple("(CAT IS_A FELINE)")
                ).cbit.id
            ),
            (),
        )

    def test_unsupported_derivation_cycle_cannot_bootstrap_after_root_is_removed(self) -> None:
        self.support("(DOG CAN BARK)")
        self._add_manual_derivation(
            "(DOG IS_NOISY TRUE)", "cycle forward", "(DOG CAN BARK)"
        )
        self._add_manual_derivation(
            "(DOG CAN BARK)", "cycle backward", "(DOG IS_NOISY TRUE)"
        )
        result = answer_cbit_question(
            self.interface,
            self.question(
                "QUESTION[ASSUME FALSE (DOG CAN BARK), ASK (DOG IS_NOISY TRUE)]"
            ),
        )
        self.assertEqual(result.status, "UNKNOWN")
        noisy = result.branch.observe(
            parse_cbit_tuple("(DOG IS_NOISY TRUE)")
        ).cbit
        barking = result.branch.observe(
            parse_cbit_tuple("(DOG CAN BARK)")
        ).cbit
        self.assertEqual(
            result.branch.workspace.reasoner.core.derivations_for(noisy.id),
            (),
        )
        self.assertEqual(
            result.branch.workspace.reasoner.core.derivations_for(barking.id),
            (),
        )

    def test_inference_budget_exhaustion_is_disclosed_not_false(self) -> None:
        x, y = Variable("x"), Variable("y")
        self.interface.register_rule(
            TripleRule(
                "first step",
                (TriplePattern(x, "IS_A", y),),
                TriplePattern(x, "CAN", y),
            )
        )
        self.interface.register_rule(
            TripleRule(
                "second step",
                (TriplePattern(x, "CAN", y),),
                TriplePattern(x, "PERFORMS", y),
            )
        )
        self.support("(DOG IS_A BARKING)")
        result = answer_cbit_question(
            self.interface,
            self.question("QUESTION[ASK (DOG PERFORMS BARKING)]"),
            max_inferences=1,
        )
        self.assertEqual(result.status, "UNKNOWN")
        self.assertIn("inference budget", result.message)
        self.assertIn("may be incomplete", result.message)

    def test_conflicting_assumptions_are_detected_in_isolated_branch(self) -> None:
        result = answer_cbit_question(
            self.interface,
            self.question(
                "QUESTION[ASSUME TRUE (LIBRARY CLOSES_AT EIGHT), "
                "ASSUME FALSE (LIBRARY CLOSES_AT EIGHT), "
                "ASK (LIBRARY CLOSES_AT EIGHT)]"
            ),
        )
        self.assertEqual(result.status, "CONFLICTING")
        self.assertEqual(result.answer, "CONFLICTING")
        self.assertEqual(self.interface.workspace.reasoner.core.propositions(), ())


if __name__ == "__main__":
    unittest.main()
