from __future__ import annotations

import unittest
from types import SimpleNamespace

from eru.ethics import (
    ActionOption, BiasAuditRequest, BiasAuditor, BiasFindingKind, BiasSource,
    Consequence, DeliberationCase, DeliberationEngine, ImpactDirection,
    InteractionStyle, PersonaState, PossibleOutcome, PrincipleActor,
    PrincipleEffect, PrincipleImpact, PrincipleStatus, RoleSimulation,
    foundational_moral_proposals_v1, load_foundational_moral_proposals,
    possibilities_from_scenario_run,
)


class MoralPrincipleTests(unittest.TestCase):
    def test_starter_principles_are_proposals_not_approved_morals(self):
        proposals = foundational_moral_proposals_v1()
        self.assertGreaterEqual(len(proposals), 8)
        self.assertEqual(len({item.id for item in proposals}), len(proposals))
        self.assertTrue(all(item.status is PrincipleStatus.PROPOSED for item in proposals))
        self.assertTrue(all(item.priority is None for item in proposals))

    def test_only_user_actor_can_approve(self):
        registry = load_foundational_moral_proposals()
        with self.assertRaises(PermissionError):
            registry.approve("honesty", actor=PrincipleActor.SYSTEM, actor_label="Eru")
        approved = registry.approve(
            "honesty", actor=PrincipleActor.USER, actor_label="project owner"
        )
        self.assertIs(approved.status, PrincipleStatus.APPROVED)
        self.assertEqual(approved.approved_by, "project owner")
        self.assertEqual(len(registry.approved()), 1)

    def test_retired_principle_cannot_be_reapproved(self):
        registry = load_foundational_moral_proposals()
        retired = registry.retire(
            "honesty", actor=PrincipleActor.USER, reason="replaced after review"
        )
        self.assertIs(retired.status, PrincipleStatus.RETIRED)
        with self.assertRaises(ValueError):
            registry.approve("honesty", actor=PrincipleActor.USER, actor_label="owner")

    def test_eru_can_challenge_without_changing_approved_principle(self):
        registry = load_foundational_moral_proposals()
        approved = registry.approve(
            "honesty", actor=PrincipleActor.USER, actor_label="owner"
        )
        challenge = registry.propose_challenge(
            "honesty", reason="A context may require withholding sensitive details.",
            suggested_exception="When disclosure would violate another approved obligation.",
            evidence_ids=("case-study-1",),
        )
        self.assertEqual(challenge.status.value, "OPEN")
        self.assertEqual(registry.get("honesty"), approved)
        with self.assertRaises(PermissionError):
            registry.resolve_challenge(
                challenge.id, actor=PrincipleActor.SYSTEM, actor_label="Eru",
                accept_for_revision=True, resolution="Automatically revise it.",
            )
        resolved = registry.resolve_challenge(
            challenge.id, actor=PrincipleActor.USER, actor_label="owner",
            accept_for_revision=True, resolution="Review an explicit revised proposal.",
        )
        self.assertEqual(resolved.status.value, "ACCEPTED_FOR_REVISION")
        self.assertEqual(registry.get("honesty"), approved)

    def test_registry_does_not_duplicate_seed_proposals(self):
        registry = load_foundational_moral_proposals()
        load_foundational_moral_proposals(registry)
        self.assertEqual(len(registry.all()), len(foundational_moral_proposals_v1()))


class DeliberationTests(unittest.TestCase):
    def setUp(self):
        self.registry = load_foundational_moral_proposals()
        self.registry.approve("honesty", actor=PrincipleActor.USER, actor_label="owner")
        self.registry.approve("autonomy", actor=PrincipleActor.USER, actor_label="owner")

    def test_deliberation_exposes_conflicts_without_selecting(self):
        outcome = PossibleOutcome(
            id="o1", label="mixed result",
            description="The action has competing effects.",
            basis="Explicit hypothetical supplied for review.",
            consequences=(Consequence(
                id="c1", description="Supports transparent information.",
                direction=ImpactDirection.BENEFIT, basis="Declared scenario.",
                principle_impacts=(
                    PrincipleImpact("honesty", PrincipleEffect.SUPPORTS, "It is truthful."),
                    PrincipleImpact("autonomy", PrincipleEffect.CONFLICTS, "It withholds a choice."),
                ),
            ),),
        )
        case = DeliberationCase(
            id="case-1", question="Should this action be taken?",
            known_facts=("The action is available.",),
            unknowns=("The long-term effect is unknown.",),
            options=(ActionOption("act", "Take the action.", (outcome,)),),
        )
        report = DeliberationEngine().evaluate(case, self.registry)
        self.assertIsNone(report.selected_option_id)
        self.assertEqual(len(report.conflicts), 1)
        self.assertEqual(report.conflicts[0].supporting_principle_id, "honesty")
        self.assertEqual(report.conflicts[0].conflicting_principle_id, "autonomy")

    def test_unapproved_principles_are_reported_as_provisional(self):
        outcome = PossibleOutcome(
            id="o1", label="uncertain", description="A possibility.",
            basis="Hypothetical.",
            consequences=(Consequence(
                id="c1", description="Potential privacy concern.",
                direction=ImpactDirection.UNKNOWN, basis="Needs review.",
                principle_impacts=(PrincipleImpact(
                    "privacy", PrincipleEffect.UNCLEAR, "Personal data may be involved."
                ),),
            ),),
        )
        case = DeliberationCase(
            "case-2", "Evaluate privacy.", (), ("Data scope is unknown.",),
            (ActionOption("a", "Proceed.", (outcome,)),),
        )
        review = DeliberationEngine().evaluate(case, self.registry).reviews[0]
        self.assertEqual(len(review.provisional_principle_impacts), 1)
        self.assertEqual(review.unresolved_impacts, 1)
        self.assertFalse(review.approved_principle_impacts)

    def test_scenario_run_adapter_keeps_possibilities_hypothetical(self):
        fact = SimpleNamespace(
            predicate="LOCATED_AT",
            arguments=(("SUBJECT", "ROBOT"), ("OBJECT", "ROOM_A")),
        )
        node = SimpleNamespace(
            state=SimpleNamespace(facts=(fact,)),
            outcome="declared_outcome",
            outcome_basis="The action model explicitly declared this branch.",
        )
        outcomes = possibilities_from_scenario_run(SimpleNamespace(leaves=(node,)))
        self.assertEqual(len(outcomes), 1)
        self.assertIsNone(outcomes[0].probability)
        self.assertIn("LOCATED_AT", outcomes[0].description)
        self.assertIs(outcomes[0].consequences[0].direction, ImpactDirection.UNKNOWN)

    def test_retired_principles_are_inactive_not_provisional(self):
        self.registry.retire(
            "privacy", actor=PrincipleActor.USER, reason="not adopted"
        )
        outcome = PossibleOutcome(
            id="o-retired", label="outcome", description="A possibility.",
            basis="Hypothetical.",
            consequences=(Consequence(
                id="c-retired", description="Privacy impact.",
                direction=ImpactDirection.UNKNOWN, basis="Needs review.",
                principle_impacts=(PrincipleImpact(
                    "privacy", PrincipleEffect.UNCLEAR, "Personal data may be involved."
                ),),
            ),),
        )
        case = DeliberationCase(
            "case-retired", "Review.", (), ("Unknown.",),
            (ActionOption("a", "Proceed.", (outcome,)),),
        )
        review = DeliberationEngine().evaluate(case, self.registry).reviews[0]
        self.assertEqual(len(review.inactive_principle_impacts), 1)
        self.assertFalse(review.provisional_principle_impacts)

    def test_probability_requires_explicit_basis(self):
        with self.assertRaises(ValueError):
            PossibleOutcome(
                "o", "label", "description", "basis",
                (Consequence("c", "desc", ImpactDirection.UNKNOWN, "basis"),),
                probability=0.7,
            )


class BiasAuditTests(unittest.TestCase):
    def test_source_concentration_and_coverage_gaps_are_flagged(self):
        request = BiasAuditRequest(
            claim_ids=("claim-1",),
            sources=(
                BiasSource("s1", "Report A", "publisher-x"),
                BiasSource("s2", "Report B", "publisher-x"),
            ),
            target_populations=("group-a", "group-b"),
            represented_populations=("group-a",),
            competing_perspectives_considered=False,
        )
        report = BiasAuditor().audit(request)
        kinds = {finding.kind for finding in report.findings}
        self.assertIn(BiasFindingKind.SOURCE_CONCENTRATION, kinds)
        self.assertIn(BiasFindingKind.COVERAGE_GAP, kinds)
        self.assertIn(BiasFindingKind.COMPETING_PERSPECTIVES_NOT_RECORDED, kinds)
        self.assertEqual(report.unrepresented_target_populations, ("group-b",))

    def test_missing_provenance_is_not_silently_ignored(self):
        report = BiasAuditor().audit(BiasAuditRequest(claim_ids=("claim",), sources=()))
        self.assertEqual(report.findings[0].kind, BiasFindingKind.MISSING_PROVENANCE)


class PersonaTests(unittest.TestCase):
    def test_default_is_dry_but_configurable(self):
        state = PersonaState.default()
        self.assertEqual(state.interaction_style.id, "dry_analytical")
        expressive = InteractionStyle("expressive", "warm and expressive")
        changed = state.with_style(expressive)
        self.assertEqual(changed.interaction_style, expressive)
        self.assertEqual(state.interaction_style.id, "dry_analytical")

    def test_role_simulation_is_temporary_and_preserves_identity(self):
        initial = PersonaState.default().with_style(
            InteractionStyle("custom", "custom base style")
        )
        role_style = InteractionStyle("character", "in-character dramatic narration")
        simulated = initial.simulate(RoleSimulation(
            "fictional detective", scenario="fictional mystery",
            style=role_style, fictional=True,
        ))
        self.assertEqual(simulated.identity, initial.identity)
        self.assertEqual(simulated.active_role.role, "fictional detective")
        ended = simulated.end_simulation()
        self.assertIsNone(ended.active_role)
        self.assertEqual(ended.identity, initial.identity)
        self.assertEqual(ended.interaction_style.id, "custom")


if __name__ == "__main__":
    unittest.main()
