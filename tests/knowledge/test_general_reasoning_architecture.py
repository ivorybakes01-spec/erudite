from __future__ import annotations

import unittest

from eru.knowledge.core.inference_rules import category_transitivity_rule
from eru.knowledge.core.cbit_comparison import compare_cbits, propose_structural_analogies
from eru.knowledge.core.hypotheses import HypothesisRegistry, HypothesisStatus
from eru.knowledge.core.partial_understanding import assess_partial_understanding
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
)
from eru.knowledge.core.triple_reasoner import TripleReasoner
from eru.knowledge.core.triple_rules import TriplePattern, TripleRule, TripleRuleEngine, Variable
from eru.knowledge.core.semantic_core import CBitSize
from eru.knowledge.core.reasoning_workspace import ReasoningWorkspace


class GeneralReasoningArchitectureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.reasoner = TripleReasoner()
        self.engine = TripleRuleEngine(self.reasoner)

    def support(self, proposition) -> None:
        self.reasoner.add_evidence(
            proposition.id, EvidenceStance.SUPPORTS, "test fixture", 1.0
        )

    def category_fact(self, child: str, parent: str, *, quant=Quantification.EVERY, context=None):
        return self.reasoner.core.create_proposition(
            "BE",
            (
                Argument("SUBJECT", self.reasoner.entity(child).id),
                Argument("OBJECT", self.reasoner.entity(parent).id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=quant,
            context=context,
        )

    def test_universal_category_transitivity_is_symbol_general_and_multistep(self) -> None:
        facts = (
            self.category_fact("VORP", "NARU"),
            self.category_fact("NARU", "KELD"),
            self.category_fact("KELD", "LIVING_SYSTEM"),
            self.category_fact("LIVING_SYSTEM", "PHYSICAL_THING"),
        )
        for fact in facts:
            self.support(fact)

        result = self.engine.run((category_transitivity_rule(),))

        self.assertTrue(result.converged)
        conclusion = next(
            proposition
            for proposition in self.reasoner.core.propositions()
            if proposition.subject == self.reasoner.entity("VORP").id
            and proposition.object == self.reasoner.entity("PHYSICAL_THING").id
            and proposition.predicate == "BE"
        )
        self.assertEqual(conclusion.scope, Scope.KIND)
        self.assertEqual(conclusion.quantification, Quantification.EVERY)
        self.assertTrue(self.reasoner.core.derivations_for(conclusion.id))
        explanation = self.reasoner.explainability(conclusion.id)
        self.assertTrue(explanation.steps)

    def test_language_promotions_feed_general_category_reasoning(self) -> None:
        workspace = ReasoningWorkspace()
        first = workspace.promote_text("Every Vorp is a Naru.")
        second = workspace.promote_text("Every Naru is a Keld.")
        self.assertTrue(first.promoted, first.failure)
        self.assertTrue(second.promoted, second.failure)
        core = workspace.reasoner.core
        results = workspace.infer(
            (category_transitivity_rule(predicate="IS_A"),)
        )

        self.assertTrue(results.converged)
        inferred = next(
            proposition for proposition in core.propositions()
            if proposition.subject == first.proposition.subject
            and proposition.object == second.proposition.object
            and proposition.predicate == "IS_A"
        )
        self.assertEqual(inferred.quantification, Quantification.EVERY)
        self.assertTrue(core.derivations_for(inferred.id))

        restored = ReasoningWorkspace.from_dict(workspace.to_dict())
        restored.promote_text("Every Keld is a Zunn.")
        self.assertEqual(
            sum(concept.label.casefold() == "vorp" for concept in restored.reasoner.core.concepts()),
            1,
        )

    def test_category_rule_does_not_mix_individual_scope_or_non_every_facts(self) -> None:
        first = self.category_fact("QIV", "RUX")
        second = self.category_fact("RUX", "ZEL", quant=Quantification.SOME)
        self.support(first)
        self.support(second)

        self.engine.run((category_transitivity_rule(),))

        self.assertFalse(
            any(
                item.subject == self.reasoner.entity("QIV").id
                and item.object == self.reasoner.entity("ZEL").id
                and item.predicate == "BE"
                for item in self.reasoner.core.propositions()
            )
        )

    def test_partial_understanding_preserves_known_structure_around_unknown_predicate(self) -> None:
        alice = self.reasoner.entity("Alice")
        book = self.reasoner.entity("Book")
        carol = self.reasoner.entity("Carol")
        cbit = self.reasoner.create_cbit(
            alice,
            "GLORP",
            book,
            fourth_component=carol,
            modifier=self.reasoner.entity("PAST"),
        )

        reading = assess_partial_understanding(
            self.reasoner,
            cbit,
            temporal_or_contextual_markers=("PAST",),
            context="story-17",
        )

        self.assertTrue(reading.structure_understood)
        self.assertFalse(reading.predicate_recognized)
        self.assertEqual(reading.predicate, "GLORP")
        self.assertEqual(
            {component.role for component in reading.components},
            {"SUBJECT", "OBJECT", "PREDICATE_DEPENDENT", "MODIFIER"},
        )
        self.assertIn("PREDICATE:GLORP", reading.unknown_parts)
        self.assertEqual(reading.context, "story-17")
        self.assertEqual(len(self.reasoner.core.propositions()), 1)

    def test_workspace_observation_keeps_unknown_structure_unasserted(self) -> None:
        workspace = ReasoningWorkspace()
        observation = workspace.observe_cbit(
            "ALICE", "GLORP", "BOOK_SPECIFIC",
            fourth_component="CAROL", modifier="PAST",
            context="story-17", markers=("PAST",),
        )

        self.assertEqual(observation.cbit.predicate, "GLORP")
        self.assertTrue(observation.understanding.structure_understood)
        self.assertIn("PREDICATE:GLORP", observation.understanding.unknown_parts)
        self.assertEqual(workspace.reasoner.core.evidence_for(observation.cbit.id), ())
        self.assertEqual(workspace.reasoner.core.status_for(observation.cbit.id).value, "UNKNOWN")

    def test_role_aware_rule_matches_quad_and_preserves_unfamiliar_roles(self) -> None:
        alice = self.reasoner.entity("Alice")
        artifact = self.reasoner.entity("Artifact")
        bob = self.reasoner.entity("Bob")
        action = self.reasoner.create_cbit(
            alice, "GLORP", artifact, fourth_component=bob, fourth_role="PARTNER"
        )
        self.support(action)
        subject, object_, partner = Variable("subject"), Variable("object"), Variable("partner")
        rule = TripleRule(
            "describe partner frame",
            (TriplePattern(subject, "GLORP", object_, roles=(("PARTNER", partner),)),),
            TriplePattern(subject, "HAS_PARTNER", object_, roles=(("PARTNER", partner),)),
        )

        results = self.engine.apply(rule)

        self.assertEqual(len(results), 1)
        self.assertEqual(self.reasoner.core.get_cbit(results[0].conclusion.id).size, CBitSize.QUAD)
        self.assertEqual(results[0].conclusion.referent_for_role("PARTNER"), bob.id)

    def test_structural_similarity_creates_candidate_hypothesis_not_equivalence(self) -> None:
        alice = self.reasoner.entity("Alice")
        artifact = self.reasoner.entity("Artifact")
        bob = self.reasoner.entity("Bob")
        known = self.reasoner.create_cbit(
            alice, "BORROW", artifact, fourth_component=bob, fourth_role="PARTNER"
        )
        unknown = self.reasoner.create_cbit(
            alice, "GLORP", artifact, fourth_component=bob, fourth_role="PARTNER"
        )
        self.reasoner.register_predicate_definition("BORROW", description="known action")

        comparison = compare_cbits(unknown, known)
        registry = HypothesisRegistry()
        candidates = propose_structural_analogies(self.reasoner, unknown, registry)

        self.assertEqual(comparison.structural.value, "IDENTICAL")
        self.assertEqual(comparison.semantic_similarity.value, "UNKNOWN")
        self.assertEqual(comparison.equivalence.value, "UNKNOWN")
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].status, HypothesisStatus.CANDIDATE)
        self.assertIn("structurally similar", candidates[0].interpretation)
        restored = HypothesisRegistry.from_dict(registry.to_dict())
        self.assertEqual(restored.get(candidates[0].id), candidates[0])

    def test_hypothesis_evidence_and_adjudication_preserve_revision_history(self) -> None:
        registry = HypothesisRegistry()
        item = registry.propose("PREDICATE", "GLORP", "may describe an exchange")
        item = registry.attach_evidence(item.id, "evidence-a", supports=True)
        self.assertEqual(item.status, HypothesisStatus.SUPPORTED)
        item = registry.attach_evidence(item.id, "evidence-b", supports=False)
        self.assertEqual(item.status, HypothesisStatus.CHALLENGED)
        item = registry.adjudicate(item.id, HypothesisStatus.REJECTED, reason="counterexample")
        self.assertEqual(item.status, HypothesisStatus.REJECTED)
        self.assertEqual([revision.current for revision in item.history], [
            HypothesisStatus.SUPPORTED,
            HypothesisStatus.CHALLENGED,
            HypothesisStatus.REJECTED,
        ])

    def test_rule_closure_does_not_mix_contexts_and_preserves_context(self) -> None:
        first = self.category_fact("MIV", "RAN", context="model-A")
        second = self.category_fact("RAN", "TEV", context="model-B")
        self.support(first)
        self.support(second)

        self.engine.run((category_transitivity_rule(),))

        self.assertFalse(
            any(
                item.subject == self.reasoner.entity("MIV").id
                and item.object == self.reasoner.entity("TEV").id
                for item in self.reasoner.core.propositions()
            )
        )
        same_context = self.category_fact("RAN", "TEV", context="model-A")
        self.support(same_context)
        result = self.engine.run((category_transitivity_rule(),))
        self.assertTrue(result.converged)
        conclusion = self.reasoner.core.get_proposition(
            next(
                item.id for item in self.reasoner.core.propositions()
                if item.subject == self.reasoner.entity("MIV").id
                and item.object == self.reasoner.entity("TEV").id
                and item.context == "model-A"
            )
        )
        self.assertEqual(conclusion.context, "model-A")

    def test_reasoning_budget_returns_explicit_incomplete_result(self) -> None:
        for child, parent in (("AAX", "BBX"), ("BBX", "CCX"), ("CCX", "DDX")):
            self.support(self.category_fact(child, parent))

        result = self.engine.run((category_transitivity_rule(),), max_inferences=1)

        self.assertFalse(result.converged)
        self.assertEqual(result.stopped_reason, "max_inferences")

    def test_reasoning_workspace_persists_reasoning_and_hypothesis_state(self) -> None:
        workspace = ReasoningWorkspace(self.reasoner)
        observed = self.reasoner.create_triple(
            self.reasoner.entity("contextual-subject"),
            "UNKNOWN_LINK",
            self.reasoner.entity("contextual-object"),
        )
        contextual = self.reasoner.core.create_proposition(
            "LINK_IN_CONTEXT",
            (
                Argument("SUBJECT", observed.subject),
                Argument("OBJECT", observed.object),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context="archive-42",
        )
        evidence = self.reasoner.add_evidence(
            contextual.id, EvidenceStance.SUPPORTS, "dataset:archive-42", 0.8
        )
        candidate = workspace.hypotheses.propose("PREDICATE", "GLORP", "possible transfer")
        workspace.attach_hypothesis_evidence(candidate.id, str(evidence.id), supports=False)

        restored = ReasoningWorkspace.from_dict(workspace.to_dict())

        self.assertEqual(restored.hypotheses.get(candidate.id).status, HypothesisStatus.CHALLENGED)
        self.assertEqual(restored.hypotheses.get(candidate.id).evidence[0].stance, "CHALLENGES")
        restored_contextual = next(
            item for item in restored.reasoner.core.propositions()
            if item.predicate == "LINK_IN_CONTEXT"
        )
        self.assertEqual(restored_contextual.context, "archive-42")


if __name__ == "__main__":
    unittest.main()
