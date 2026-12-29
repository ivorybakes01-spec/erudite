from __future__ import annotations

import unittest

from eru.knowledge.core.semantic_core import (
    EvidenceStance,
    PropositionAssessment,
    SemanticCore,
)
from eru.knowledge.core.triple_reasoner import TripleReasoner
from eru.knowledge.core.triple_rules import (
    ConditionalRule,
    PatternMatch,
    TriplePattern,
    TripleRule,
    TripleRuleEngine,
    Variable,
)


class TripleRuleEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.reasoner = TripleReasoner()
        self.engine = TripleRuleEngine(self.reasoner)
        self.alice = self.reasoner.entity("Alice")
        self.bob = self.reasoner.entity("Bob")
        self.cat = self.reasoner.entity("Cat")
        self.animal = self.reasoner.entity("Animal")
        self.mars = self.reasoner.entity("Mars")
        self.life = self.reasoner.entity("Life")

    def support(self, triple) -> None:
        self.reasoner.add_evidence(
            triple.id,
            EvidenceStance.SUPPORTS,
            "test source",
            1.0,
        )

    def test_explicit_conditional_rule_preserves_if_then_provenance(self) -> None:
        is_a = self.reasoner.create_triple(self.cat, "IS_A", self.animal)
        breathes = self.reasoner.create_triple(self.animal, "CAN", self.reasoner.entity("Breathe"))
        self.support(is_a)
        self.support(breathes)
        x, y, z = Variable("x"), Variable("y"), Variable("z")
        conditional = ConditionalRule(
            "if classified as animal then inherited ability",
            (
                TriplePattern(x, "IS_A", y),
                TriplePattern(y, "CAN", z),
            ),
            TriplePattern(x, "CAN", z),
        )

        results = self.engine.apply_conditional(conditional)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].conclusion.subject, self.cat.id)
        self.assertEqual(results[0].conclusion.predicate, "CAN")
        self.assertEqual(results[0].derivation.premises, (is_a.id, breathes.id))
        self.assertEqual(
            conditional.review_summary()["form"],
            "IF antecedents THEN consequent",
        )

    def test_conditional_rule_checks_named_role_context_and_explicit_exception(self) -> None:
        # A permit plus a matching activity allows entry during the named event,
        # unless a supported suspension record exists in that same context.
        event = self.reasoner.entity("Workshop-2026")
        permit = self.reasoner.create_cbit(
            self.alice, "HAS_PERMIT", self.reasoner.entity("VISITOR"),
            fourth_component=event, fourth_role="EVENT", context="Workshop-2026",
        )
        active = self.reasoner.create_cbit(
            self.alice, "IS_OPEN", self.reasoner.entity("TRUE"),
            fourth_component=event, fourth_role="EVENT", context="Workshop-2026",
        )
        suspended = self.reasoner.create_cbit(
            self.alice, "IS_SUSPENDED", self.reasoner.entity("TRUE"),
            fourth_component=event, fourth_role="EVENT", context="Workshop-2026",
        )
        self.support(permit)
        self.support(active)
        self.support(suspended)
        person, activity = Variable("person"), Variable("activity")
        rule = ConditionalRule(
            "event entry with suspension exception",
            (
                TriplePattern(person, "HAS_PERMIT", self.reasoner.entity("VISITOR").id,
                             roles=(("EVENT", activity),), context="Workshop-2026"),
                TriplePattern(person, "IS_OPEN", self.reasoner.entity("TRUE").id,
                             roles=(("EVENT", activity),), context="Workshop-2026"),
            ),
            TriplePattern(person, "MAY_ENTER", activity, context="Workshop-2026"),
            exceptions=(
                TriplePattern(person, "IS_SUSPENDED", self.reasoner.entity("TRUE").id,
                             roles=(("EVENT", activity),), context="Workshop-2026"),
            ),
        )

        self.assertEqual(self.engine.apply_conditional(rule), ())
        summary = rule.review_summary()
        self.assertEqual(summary["exception_count"], 1)
        self.assertIn("UNLESS", summary["form"])
        restored = TripleRule.from_dict(rule.as_rule().to_dict())
        self.assertEqual(len(restored.exceptions), 1)

    def test_exception_only_blocks_in_matching_context(self) -> None:
        eligible = self.reasoner.create_triple(self.bob, "HAS_PERMIT", self.animal, context="event-a")
        unrelated_exception = self.reasoner.create_triple(self.bob, "IS_SUSPENDED", self.animal, context="event-b")
        self.support(eligible)
        self.support(unrelated_exception)
        person, category = Variable("person"), Variable("category")
        rule = ConditionalRule(
            "permit unless suspended in same event",
            (TriplePattern(person, "HAS_PERMIT", category),),
            TriplePattern(person, "MAY_ENTER", category),
            exceptions=(TriplePattern(person, "IS_SUSPENDED", category),),
        )

        result = self.engine.apply_conditional(rule)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].conclusion.context, "event-a")

    def test_run_retracts_exception_blocked_conclusions_and_dependent_results(self) -> None:
        true_value = self.reasoner.entity("TRUE")
        eligible = self.reasoner.create_triple(self.alice, "ELIGIBLE", true_value)
        self.support(eligible)
        person = Variable("person")
        may_enter_rule = TripleRule(
            "eligible unless suspended",
            (TriplePattern(person, "ELIGIBLE", true_value.id),),
            TriplePattern(person, "MAY_ENTER", true_value.id),
            exceptions=(TriplePattern(person, "SUSPENDED", true_value.id),),
        )
        can_access_rule = TripleRule(
            "entry grants access",
            (TriplePattern(person, "MAY_ENTER", true_value.id),),
            TriplePattern(person, "CAN_ACCESS", true_value.id),
        )
        manually_derived = self.reasoner.create_triple(
            self.alice, "MANUAL_CONCLUSION", true_value
        )
        manual_premise = self.reasoner.create_triple(
            self.alice, "MANUAL_PREMISE", true_value
        )
        self.reasoner.core.create_derivation(
            manually_derived.id, "manual derivation", (manual_premise.id,)
        )

        first_run = self.engine.run((may_enter_rule, can_access_rule))

        may_enter = next(
            item
            for item in self.reasoner.core.propositions()
            if item.subject == self.alice.id and item.predicate == "MAY_ENTER"
        )
        can_access = next(
            item
            for item in self.reasoner.core.propositions()
            if item.subject == self.alice.id and item.predicate == "CAN_ACCESS"
        )
        self.assertEqual(len(first_run.inferences), 2)
        self.assertIs(
            self.reasoner.core.assessment_for(may_enter.id),
            PropositionAssessment.INFERRED,
        )
        self.assertTrue(
            self.reasoner.core.derivations_for(may_enter.id)[0].engine_managed
        )
        restored_core = SemanticCore.from_dict(self.reasoner.core.to_dict())
        self.assertEqual(restored_core.to_dict(), self.reasoner.core.to_dict())
        self.assertIs(
            self.reasoner.core.assessment_for(can_access.id),
            PropositionAssessment.INFERRED,
        )

        suspended = self.reasoner.create_triple(self.alice, "SUSPENDED", true_value)
        self.support(suspended)
        second_run = self.engine.run((may_enter_rule, can_access_rule))

        self.assertEqual(second_run.inferences, ())
        self.assertEqual(set(second_run.retracted), {may_enter.id, can_access.id})
        self.assertIs(
            self.reasoner.core.assessment_for(may_enter.id),
            PropositionAssessment.UNKNOWN,
        )
        self.assertIs(
            self.reasoner.core.assessment_for(can_access.id),
            PropositionAssessment.UNKNOWN,
        )
        self.assertEqual(
            self.reasoner.core.derivations_for(manually_derived.id)[0].rule,
            "manual derivation",
        )

    def test_run_recomputes_when_premise_evidence_becomes_challenged(self) -> None:
        premise = self.reasoner.create_triple(self.alice, "IS_ELIGIBLE", self.animal)
        self.support(premise)
        subject = Variable("subject")
        rule = TripleRule(
            "eligibility implies review",
            (TriplePattern(subject, "IS_ELIGIBLE", self.animal.id),),
            TriplePattern(subject, "NEEDS_REVIEW", self.animal.id),
        )

        first_run = self.engine.run((rule,))
        conclusion = first_run.inferences[0].conclusion
        self.assertIs(
            self.reasoner.core.assessment_for(conclusion.id),
            PropositionAssessment.INFERRED,
        )

        self.reasoner.add_evidence(
            premise.id,
            EvidenceStance.CHALLENGES,
            "counterexample source",
            1.0,
        )
        second_run = self.engine.run((rule,))

        self.assertEqual(second_run.inferences, ())
        self.assertEqual(second_run.retracted, (conclusion.id,))
        self.assertIs(
            self.reasoner.core.assessment_for(conclusion.id),
            PropositionAssessment.UNKNOWN,
        )

    def test_explicit_two_premise_rule_records_provenance(self) -> None:
        is_a = self.reasoner.create_triple(self.cat, "IS_A", self.animal)
        breathes = self.reasoner.create_triple(self.animal, "CAN", self.reasoner.entity("Breathe"))
        self.support(is_a)
        self.support(breathes)

        x = Variable("x")
        y = Variable("y")
        z = Variable("z")
        rule = TripleRule(
            "inherit ability across IS_A",
            (
                TriplePattern(x, "IS_A", y),
                TriplePattern(y, "CAN", z),
            ),
            TriplePattern(x, "CAN", z),
        )

        summary = rule.review_summary()
        self.assertEqual(summary["premise_count"], 2)
        self.assertEqual(summary["variables"], ["x", "y", "z"])
        self.assertIn("inherit ability across IS_A", summary["summary"])
        self.assertIn("IS_A", summary["predicate_scope"])

        results = self.engine.apply(rule)

        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertEqual(result.conclusion.subject, self.cat.id)
        self.assertEqual(result.conclusion.predicate, "CAN")
        self.assertEqual(
            result.conclusion.object,
            self.reasoner.entity("Breathe").id,
        )
        self.assertEqual(
            result.derivation.premises,
            (is_a.id, breathes.id),
        )
        self.assertEqual(
            self.reasoner.core.assessment_for(result.conclusion.id),
            PropositionAssessment.INFERRED,
        )

    def test_same_rule_application_does_not_duplicate_derivation(self) -> None:
        is_a = self.reasoner.create_triple(self.cat, "IS_A", self.animal)
        breathes = self.reasoner.create_triple(self.animal, "CAN", self.life)
        self.support(is_a)
        self.support(breathes)
        x, y, z = Variable("x"), Variable("y"), Variable("z")
        rule = TripleRule(
            "inherit",
            (
                TriplePattern(x, "IS_A", y),
                TriplePattern(y, "CAN", z),
            ),
            TriplePattern(x, "CAN", z),
        )

        first = self.engine.apply(rule)
        second = self.engine.apply(rule)

        self.assertEqual(len(first), 1)
        self.assertEqual(second, ())
        self.assertEqual(
            self.reasoner.core.derivations_for(first[0].conclusion.id),
            (first[0].derivation,),
        )

    def test_run_chains_rules_to_a_fixed_point(self) -> None:
        cat_is_animal = self.reasoner.create_triple(
            self.cat,
            "IS_A",
            self.animal,
        )
        animal_breathes = self.reasoner.create_triple(
            self.animal,
            "CAN",
            self.reasoner.entity("Breathe"),
        )
        self.support(cat_is_animal)
        self.support(animal_breathes)

        x, y, z = Variable("x"), Variable("y"), Variable("z")
        inherit_ability = TripleRule(
            "inherit ability",
            (
                TriplePattern(x, "IS_A", y),
                TriplePattern(y, "CAN", z),
            ),
            TriplePattern(x, "CAN", z),
        )
        can_breathe = self.reasoner.create_triple(
            self.cat,
            "CAN",
            self.reasoner.entity("Breathe"),
        )
        derive_action = TripleRule(
            "breathing enables respiration",
            (
                TriplePattern(
                    self.cat.id,
                    "CAN",
                    self.reasoner.entity("Breathe").id,
                ),
            ),
            TriplePattern(
                self.cat.id,
                "PERFORMS",
                self.reasoner.entity("Respiration").id,
            ),
        )

        result = self.engine.run((inherit_ability, derive_action))

        self.assertTrue(result.converged)
        self.assertEqual(result.rounds, 2)
        self.assertEqual(len(result.inferences), 2)
        self.assertEqual(result.inferences[0].conclusion.id, can_breathe.id)
        self.assertEqual(result.inferences[1].conclusion.predicate, "PERFORMS")
        self.assertEqual(
            result.inferences[1].derivation.premises,
            (can_breathe.id,),
        )

    def test_run_reports_when_recursive_rule_reaches_round_limit(self) -> None:
        base = self.reasoner.create_triple(self.mars, "P", self.life)
        self.support(base)
        x, y = Variable("x"), Variable("y")
        recursive = TripleRule(
            "nest P",
            (TriplePattern(x, "P", y),),
            TriplePattern(
                x,
                "P",
                TriplePattern(x, "P", y),
            ),
        )

        result = self.engine.run((recursive,), max_rounds=3)

        self.assertFalse(result.converged)
        self.assertEqual(result.rounds, 3)
        self.assertEqual(len(result.inferences), 3)
        for inference in result.inferences:
            self.assertEqual(
                self.reasoner.core.assessment_for(inference.conclusion.id),
                PropositionAssessment.INFERRED,
            )

    def test_run_rejects_nonpositive_round_limit(self) -> None:
        with self.assertRaisesRegex(ValueError, "at least 1"):
            self.engine.run((), max_rounds=0)

    def test_embedded_unknown_proposition_is_not_a_premise_fact(self) -> None:
        embedded = self.reasoner.create_triple(self.mars, "HAS", self.life)
        belief = self.reasoner.create_triple(self.alice, "BELIEVES", embedded)
        self.support(belief)
        x, y = Variable("x"), Variable("y")
        rule = TripleRule(
            "copy supported has statements",
            (TriplePattern(x, "HAS", y),),
            TriplePattern(x, "HAS_LIFE", y),
        )

        self.assertEqual(self.engine.apply(rule), ())
        self.assertEqual(
            self.reasoner.core.assessment_for(embedded.id),
            PropositionAssessment.UNKNOWN,
        )

    def test_recursive_pattern_matches_structure_without_asserting_child(self) -> None:
        proposition = self.reasoner.create_triple(self.mars, "HAS", self.life)
        belief = self.reasoner.create_triple(self.alice, "BELIEVES", proposition)
        self.support(belief)
        x, y, z = Variable("x"), Variable("y"), Variable("z")
        nested_rule = TripleRule(
            "reported belief content",
            (
                TriplePattern(
                    x,
                    "BELIEVES",
                    TriplePattern(y, "HAS", z),
                ),
            ),
            TriplePattern(
                x,
                "CLAIMS",
                TriplePattern(y, "HAS", z),
            ),
        )

        result = self.engine.apply(nested_rule)[0]

        self.assertEqual(result.conclusion.predicate, "CLAIMS")
        self.assertEqual(result.conclusion.object, proposition.id)
        self.assertEqual(result.derivation.premises, (belief.id,))
        self.assertEqual(
            self.reasoner.core.assessment_for(proposition.id),
            PropositionAssessment.UNKNOWN,
        )
        self.assertEqual(
            self.reasoner.core.assessment_for(result.conclusion.id),
            PropositionAssessment.INFERRED,
        )

    def test_public_relationship_matching_binds_unknown_predicate_structurally(self) -> None:
        unfamiliar = self.reasoner.create_triple(
            self.mars,
            "FLORPULATES",
            self.life,
        )
        matcher = TripleRuleEngine(self.reasoner)
        subject, obj = Variable("subject"), Variable("object")

        matches = matcher.match(
            TriplePattern(subject, "FLORPULATES", obj)
        )

        self.assertEqual(len(matches), 1)
        match = matches[0]
        self.assertIsInstance(match, PatternMatch)
        self.assertEqual(match.triple_id, unfamiliar.id)
        self.assertEqual(match.binding("subject"), self.mars.id)
        self.assertEqual(match.binding("object"), self.life.id)
        self.assertEqual(self.reasoner.core.derivations_for(unfamiliar.id), ())

    def test_public_relationship_matching_handles_nested_structure_and_filtering(self) -> None:
        nested = self.reasoner.create_triple(self.mars, "HAS", self.life)
        outer = self.reasoner.create_triple(self.alice, "BELIEVES", nested)
        unknown = self.reasoner.create_triple(
            self.bob,
            "BELIEVES",
            self.reasoner.create_triple(self.mars, "HAS", self.animal),
        )
        self.support(outer)
        x, y = Variable("x"), Variable("y")
        pattern = TriplePattern(
            x,
            "BELIEVES",
            TriplePattern(self.mars.id, "HAS", y),
        )

        all_matches = self.engine.match(pattern)
        supported_matches = self.engine.match(pattern, supported_only=True)

        self.assertEqual(
            {match.triple_id for match in all_matches},
            {outer.id, unknown.id},
        )
        self.assertEqual(
            tuple(match.triple_id for match in supported_matches),
            (outer.id,),
        )
        self.assertEqual(all_matches[0].binding("y"), self.life.id)
        self.assertEqual(all_matches[1].binding("y"), self.animal.id)

    def test_relationship_matching_enforces_repeated_variable_identity(self) -> None:
        matching = self.reasoner.create_triple(self.alice, "RELATES", self.alice)
        nonmatching = self.reasoner.create_triple(self.alice, "RELATES", self.bob)
        same = Variable("same")

        matches = self.engine.match(TriplePattern(same, "RELATES", same))

        self.assertEqual(
            tuple(match.triple_id for match in matches),
            (matching.id,),
        )
        self.assertNotIn(nonmatching.id, {match.triple_id for match in matches})

    def test_pattern_match_missing_binding_raises_key_error(self) -> None:
        fact = self.reasoner.create_triple(self.mars, "HAS", self.life)
        match = self.engine.match(
            TriplePattern(Variable("x"), "HAS", Variable("y"))
        )[0]

        self.assertEqual(match.triple_id, fact.id)
        with self.assertRaisesRegex(KeyError, "unbound variable"):
            match.binding("missing")

    def test_substitute_creates_statement_structure_without_asserting_it(self) -> None:
        template = TriplePattern(
            Variable("person"),
            "OWNS",
            Variable("object"),
        )

        statement = self.engine.substitute(
            template,
            {"person": self.alice.id, "object": self.mars.id},
        )

        self.assertEqual(statement.subject, self.alice.id)
        self.assertEqual(statement.object, self.mars.id)
        self.assertEqual(statement.predicate, "OWNS")
        self.assertEqual(
            self.reasoner.core.assessment_for(statement.id),
            PropositionAssessment.UNKNOWN,
        )
        self.assertEqual(self.reasoner.core.evidence_for(statement.id), ())
        self.assertEqual(self.reasoner.core.derivations_for(statement.id), ())

    def test_substitute_recursively_builds_nested_statement_reference(self) -> None:
        template = TriplePattern(
            Variable("person"),
            "BELIEVES",
            TriplePattern(
                Variable("owner"),
                "OWNS",
                Variable("object"),
            ),
        )

        outer = self.engine.substitute(
            template,
            {
                "person": self.alice.id,
                "owner": self.bob.id,
                "object": self.mars.id,
            },
        )

        inner_id = outer.object
        self.assertIsNotNone(inner_id)
        inner = self.reasoner.get_triple(inner_id)
        self.assertIsNotNone(inner)
        self.assertEqual(inner.subject, self.bob.id)
        self.assertEqual(inner.predicate, "OWNS")
        self.assertEqual(inner.object, self.mars.id)
        self.assertEqual(self.reasoner.core.evidence_for(inner.id), ())
        self.assertEqual(self.reasoner.core.derivations_for(inner.id), ())
        self.assertEqual(
            self.reasoner.core.assessment_for(inner.id),
            PropositionAssessment.UNKNOWN,
        )

    def test_substitute_validates_binding_names_and_referents_before_mutation(self) -> None:
        template = TriplePattern(
            Variable("person"),
            "OWNS",
            Variable("object"),
        )
        initial_count = len(self.reasoner.triples())

        with self.assertRaisesRegex(ValueError, "unbound variables"):
            self.engine.substitute(template, {"person": self.alice.id})
        with self.assertRaisesRegex(ValueError, "unused variables"):
            self.engine.substitute(
                template,
                {
                    "person": self.alice.id,
                    "object": self.mars.id,
                    "typo": self.bob.id,
                },
            )
        with self.assertRaisesRegex(ValueError, "not a known referent"):
            self.engine.substitute(
                template,
                {"person": "missing-id", "object": self.mars.id},
            )
        self.assertEqual(len(self.reasoner.triples()), initial_count)

    def test_substitute_validates_nested_literals_before_mutation(self) -> None:
        template = TriplePattern(
            Variable("person"),
            "BELIEVES",
            TriplePattern(
                Variable("owner"),
                "OWNS",
                "missing-id",
            ),
        )
        initial_count = len(self.reasoner.triples())

        with self.assertRaises(KeyError):
            self.engine.substitute(
                template,
                {"person": self.alice.id, "owner": self.bob.id},
            )

        self.assertEqual(len(self.reasoner.triples()), initial_count)

    def test_unsupported_conclusion_variable_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unbound variables"):
            TripleRule(
                "invalid",
                (TriplePattern(Variable("x"), "IS_A", self.animal.id),),
                TriplePattern(Variable("missing"), "IS_A", self.animal.id),
            )

    def test_literal_referents_must_exist(self) -> None:
        rule = TripleRule(
            "introduce literal",
            (TriplePattern(Variable("x"), "IS_A", self.animal.id),),
            TriplePattern(Variable("x"), "RELATED_TO", "not-a-known-id"),
        )
        fact = self.reasoner.create_triple(self.cat, "IS_A", self.animal)
        self.support(fact)

        with self.assertRaises(KeyError):
            self.engine.apply(rule)

    def test_engine_can_be_used_with_restored_core(self) -> None:
        fact = self.reasoner.create_triple(self.cat, "IS_A", self.animal)
        self.support(fact)
        restored = TripleReasoner(SemanticCore.from_dict(self.reasoner.core.to_dict()))
        restored_engine = TripleRuleEngine(restored)
        x = Variable("x")
        rule = TripleRule(
            "same subject relation",
            (TriplePattern(x, "IS_A", self.animal.id),),
            TriplePattern(x, "MEMBER_OF", self.animal.id),
        )

        result = restored_engine.apply(rule)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].derivation.premises, (fact.id,))


    def test_context_scoped_run_retracts_outputs_from_omitted_rules(self) -> None:
        true_value = self.reasoner.entity("TRUE")
        eligible = self.reasoner.create_triple(
            self.alice, "ELIGIBLE", true_value, context="event-a"
        )
        self.support(eligible)
        person = Variable("person")
        rule_a = TripleRule(
            "eligible permits entry",
            (TriplePattern(person, "ELIGIBLE", true_value.id, context="event-a", context_is_set=True),),
            TriplePattern(person, "MAY_ENTER", true_value.id, context="event-a", context_is_set=True),
        )
        rule_b = TripleRule(
            "eligible grants access",
            (TriplePattern(person, "ELIGIBLE", true_value.id, context="event-a", context_is_set=True),),
            TriplePattern(person, "CAN_ACCESS", true_value.id, context="event-a", context_is_set=True),
        )

        first_run = self.engine.run(
            (rule_a, rule_b), context_scope=("event-a",)
        )
        self.assertEqual(len(first_run.inferences), 2)
        may_enter = next(
            item for item in self.reasoner.core.propositions()
            if item.predicate == "MAY_ENTER"
        )
        can_access = next(
            item for item in self.reasoner.core.propositions()
            if item.predicate == "CAN_ACCESS"
        )

        second_run = self.engine.run((rule_a,), context_scope=("event-a",))

        self.assertTrue(second_run.converged)
        self.assertIs(
            self.reasoner.core.assessment_for(may_enter.id),
            PropositionAssessment.INFERRED,
        )
        self.assertIs(
            self.reasoner.core.assessment_for(can_access.id),
            PropositionAssessment.UNKNOWN,
        )
        self.assertEqual(self.reasoner.core.derivations_for(can_access.id), ())
        self.assertEqual(second_run.retracted, (can_access.id,))

    def test_context_scoped_run_preserves_derivations_owned_by_another_engine(self) -> None:
        true_value = self.reasoner.entity("TRUE")
        premise = self.reasoner.create_triple(
            self.alice, "ELIGIBLE", true_value, context="event-a"
        )
        self.support(premise)
        person = Variable("person")
        rule = TripleRule(
            "separately-managed-same-context-rule",
            (
                TriplePattern(
                    person, "ELIGIBLE", true_value.id,
                    context="event-a", context_is_set=True,
                ),
            ),
            TriplePattern(
                person, "MAY_ENTER", true_value.id,
                context="event-a", context_is_set=True,
            ),
        )
        separate_engine = TripleRuleEngine(self.reasoner)
        separate_run = separate_engine.run(
            (rule,), context_scope=("event-a",)
        )
        self.assertEqual(len(separate_run.inferences), 1)
        conclusion = separate_run.inferences[0].conclusion
        separate_derivations = self.reasoner.core.derivations_for(conclusion.id)
        self.assertEqual(len(separate_derivations), 1)
        self.assertEqual(
            separate_derivations[0].engine_owner_id, separate_engine.owner_id
        )

        own_run = self.engine.run((), context_scope=("event-a",))

        self.assertTrue(own_run.converged)
        self.assertEqual(
            self.reasoner.core.derivations_for(conclusion.id),
            separate_derivations,
        )

    def test_context_scoped_run_preserves_manual_derivation_with_colliding_rule_name(self) -> None:
        true_value = self.reasoner.entity("TRUE")
        eligible = self.reasoner.create_triple(
            self.alice, "ELIGIBLE", true_value, context="event-a"
        )
        self.support(eligible)
        manual_premise = self.reasoner.create_triple(
            self.bob, "MANUAL_PREMISE", true_value, context="event-a"
        )
        manual_conclusion = self.reasoner.create_triple(
            self.bob, "MANUAL_CONCLUSION", true_value, context="event-a"
        )
        manual_derivation = self.reasoner.core.create_derivation(
            manual_conclusion.id,
            "shared rule label",
            (manual_premise.id,),
            engine_managed=False,
        )
        person = Variable("person")
        rule = TripleRule(
            "shared rule label",
            (TriplePattern(person, "ELIGIBLE", true_value.id, context="event-a", context_is_set=True),),
            TriplePattern(person, "MAY_ENTER", true_value.id, context="event-a", context_is_set=True),
        )

        self.engine.run((rule,), context_scope=("event-a",))

        self.assertEqual(
            self.reasoner.core.derivations_for(manual_conclusion.id),
            (manual_derivation,),
        )


    def test_indexed_run_skips_rules_with_absent_premise_predicates(self):
        subject = self.reasoner.entity("FocusedSubject")
        value = self.reasoner.entity("FocusedValue")
        fact = self.reasoner.create_triple(subject, "PREDICATE_317", value)
        self.support(fact)
        rules = []
        for index in range(500):
            x, y = Variable(f"x{index}"), Variable(f"y{index}")
            rules.append(TripleRule(
                f"rule-{index}",
                (TriplePattern(x, f"PREDICATE_{index}", y),),
                TriplePattern(x, f"DERIVED_{index}", y),
            ))

        result = self.engine.run(tuple(rules))

        self.assertTrue(result.converged)
        self.assertEqual(len(result.inferences), 1)
        self.assertEqual(result.stats.registered_rules, 500)
        self.assertLessEqual(result.stats.candidate_rules, 2)
        self.assertLessEqual(result.stats.evaluated_rules, 2)
        self.assertLessEqual(result.stats.fact_candidates_scanned, 2)
        self.assertLessEqual(result.stats.pattern_match_attempts, 2)

    def test_indexed_join_orders_selective_premise_but_preserves_proof_order(self):
        target = self.reasoner.entity("JoinTarget")
        rare_value = self.reasoner.entity("RareValue")
        common_ids = []
        for index in range(20):
            common = self.reasoner.create_triple(
                target, "COMMON_PREDICATE", self.reasoner.entity(f"Common{index}")
            )
            self.support(common)
            common_ids.append(common.id)
        rare = self.reasoner.create_triple(target, "RARE_PREDICATE", rare_value)
        self.support(rare)
        subject, common_value, rare_value_var = (
            Variable("subject"), Variable("common_value"), Variable("rare_value")
        )
        rule = TripleRule(
            "selective-join",
            (
                TriplePattern(subject, "COMMON_PREDICATE", common_value),
                TriplePattern(subject, "RARE_PREDICATE", rare_value_var),
            ),
            TriplePattern(subject, "COMBINED_RESULT", common_value),
        )

        result = self.engine.run((rule,))

        self.assertTrue(result.converged)
        self.assertEqual(len(result.inferences), 20)
        derivation = result.inferences[0].derivation
        self.assertEqual(derivation.premises, (common_ids[0], rare.id))
        self.assertEqual(result.stats.pattern_match_attempts, 42)

    def test_same_round_index_never_chains_from_a_challenged_conclusion(self):
        true_value = self.reasoner.entity("TRUE")
        premise = self.reasoner.create_triple(self.alice, "STARTS", true_value)
        challenged_conclusion = self.reasoner.create_triple(
            self.alice, "MAYBE_READY", true_value
        )
        self.support(premise)
        self.reasoner.add_evidence(
            challenged_conclusion.id,
            EvidenceStance.CHALLENGES,
            "counterevidence",
            1.0,
        )
        subject = Variable("subject")
        first = TripleRule(
            "start-implies-readiness",
            (TriplePattern(subject, "STARTS", true_value.id),),
            TriplePattern(subject, "MAYBE_READY", true_value.id),
        )
        second = TripleRule(
            "readiness-implies-action",
            (TriplePattern(subject, "MAYBE_READY", true_value.id),),
            TriplePattern(subject, "TAKES_ACTION", true_value.id),
        )

        result = self.engine.run((first, second))

        self.assertTrue(result.converged)
        self.assertEqual(len(result.inferences), 1)
        self.assertIs(
            self.reasoner.core.assessment_for(challenged_conclusion.id),
            PropositionAssessment.CHALLENGED,
        )
        self.assertFalse(
            any(item.conclusion.predicate == "TAKES_ACTION" for item in result.inferences)
        )

    def test_indexed_and_exhaustive_application_reach_same_conclusion(self):
        indexed_reasoner = TripleReasoner()
        exhaustive_reasoner = TripleReasoner()
        for reasoner in (indexed_reasoner, exhaustive_reasoner):
            source = reasoner.entity("Source")
            target = reasoner.entity("Target")
            fact = reasoner.create_triple(source, "HAS_LINK", target)
            reasoner.add_evidence(fact.id, EvidenceStance.SUPPORTS, "fixture", 1.0)
        x, y = Variable("x"), Variable("y")
        rule = TripleRule(
            "link-implies-related",
            (TriplePattern(x, "HAS_LINK", y),),
            TriplePattern(x, "IS_RELATED_TO", y),
        )

        indexed = TripleRuleEngine(indexed_reasoner).run((rule,))
        exhaustive_engine = TripleRuleEngine(exhaustive_reasoner)
        exhaustive_results = ()
        for _ in range(3):
            new_results = exhaustive_engine.apply(rule)
            exhaustive_results = (*exhaustive_results, *new_results)
            if not new_results:
                break

        self.assertEqual(len(indexed.inferences), len(exhaustive_results))
        self.assertEqual(
            {item.conclusion.predicate for item in indexed.inferences},
            {"IS_RELATED_TO"},
        )
        self.assertEqual(
            {item.conclusion.predicate for item in exhaustive_results},
            {"IS_RELATED_TO"},
        )
        self.assertEqual(
            indexed.inferences[0].conclusion.subject,
            indexed_reasoner.entity("Source").id,
        )
        self.assertEqual(
            exhaustive_results[0].conclusion.subject,
            exhaustive_reasoner.entity("Source").id,
        )

if __name__ == "__main__":
    unittest.main()
