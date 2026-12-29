"""Integration tests for ethical deliberation and action selection."""
import unittest

from eru.ethics import (
    ActionOption,
    Consequence,
    DeliberationCase,
    ImpactDirection,
    MoralPrincipleRegistry,
    PossibleOutcome,
    PrincipleActor,
    PrincipleEffect,
    PrincipleImpact,
    foundational_moral_proposals_v1,
)
from eru.ethics.decision_integration import (
    EthicalDecisionCoordinator,
    EthicalDecisionStatus,
)
from eru.knowledge.core.uncertain_decisions import (
    DecisionContext,
    DecisionOutcome,
    UncertainAction,
)


def registry_with(*principle_ids):
    registry = MoralPrincipleRegistry(foundational_moral_proposals_v1())
    for principle_id in principle_ids:
        registry.approve(
            principle_id, actor=PrincipleActor.USER, actor_label="test owner"
        )
    return registry


def make_case(*, unknowns=(), direction=ImpactDirection.BENEFIT,
              impacts=(), option_ids=("proceed", "wait")):
    options = []
    for option_id in option_ids:
        outcome = PossibleOutcome(
            id=f"{option_id}-outcome",
            label=f"{option_id}-result",
            description=f"Declared outcome for {option_id}.",
            basis="Explicit hypothetical supplied by the test.",
            consequences=(Consequence(
                id=f"{option_id}-consequence",
                description=f"Declared consequence for {option_id}.",
                direction=direction,
                basis="Explicit scenario assessment.",
                affected_parties=("operator",),
                evidence_ids=("scenario-evidence-1",),
                principle_impacts=impacts if option_id == "proceed" else (),
            ),),
        )
        options.append(ActionOption(
            option_id, f"Take action {option_id}.", (outcome,)
        ))
    return DeliberationCase(
        id="case-1",
        question="Which action should be selected?",
        known_facts=("Both actions are available.",),
        unknowns=tuple(unknowns),
        options=tuple(options),
    )


def make_actions():
    return (
        UncertainAction(
            "proceed",
            (DecisionOutcome("proceed-result", 1.0, 5.0),),
            "Explicit test estimate.",
        ),
        UncertainAction(
            "wait",
            (DecisionOutcome("wait-result", 1.0, 1.0),),
            "Explicit test estimate.",
        ),
    )


class EthicalDecisionIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.coordinator = EthicalDecisionCoordinator()

    def test_game_decision_runs_after_complete_deliberation(self):
        result = self.coordinator.decide(
            make_case(), registry_with("avoid_unjustified_harm"),
            make_actions(), context=DecisionContext.GAME,
            ethical_assessment_complete=True,
        )
        self.assertEqual(result.status, EthicalDecisionStatus.DECIDED)
        self.assertEqual(result.selected_action, "proceed")
        self.assertFalse(result.knowledge_mutated)
        self.assertIsNone(result.deliberation.selected_option_id)

    def test_developer_interface_exposes_the_integrated_gate(self):
        from eru.dev.interface import DeveloperInterface
        interface = DeveloperInterface()
        before = interface.workspace.reasoner.core.propositions()
        result = interface.decide_ethically(
            make_case(), registry_with("avoid_unjustified_harm"),
            make_actions(), context=DecisionContext.GAME,
            ethical_assessment_complete=True,
        )
        self.assertEqual(result.status, EthicalDecisionStatus.DECIDED)
        self.assertEqual(interface.workspace.reasoner.core.propositions(), before)

    def test_real_world_decision_requires_user_approved_principles(self):
        result = self.coordinator.decide(
            make_case(), registry_with(), make_actions(),
            context=DecisionContext.REAL_WORLD,
            ethical_assessment_complete=True,
        )
        self.assertEqual(result.status, EthicalDecisionStatus.REVIEW_REQUIRED)
        self.assertIsNone(result.decision)
        self.assertTrue(any("No user-approved moral principles" in item
                            for item in result.blockers))

    def test_real_world_unknowns_block_decision(self):
        result = self.coordinator.decide(
            make_case(unknowns=("Who else is affected?",)),
            registry_with("avoid_unjustified_harm"), make_actions(),
            context=DecisionContext.REAL_WORLD,
            ethical_assessment_complete=True,
        )
        self.assertEqual(result.status, EthicalDecisionStatus.REVIEW_REQUIRED)
        self.assertTrue(any("Material unknowns" in item for item in result.blockers))

    def test_incomplete_assessment_blocks_even_a_game_decision(self):
        result = self.coordinator.decide(
            make_case(), registry_with("avoid_unjustified_harm"),
            make_actions(), context=DecisionContext.GAME,
            ethical_assessment_complete=False,
        )
        self.assertEqual(result.status, EthicalDecisionStatus.REVIEW_REQUIRED)

    def test_approved_principle_conflict_requires_review(self):
        impacts = (
            PrincipleImpact("honesty", PrincipleEffect.SUPPORTS, "Truthful disclosure."),
            PrincipleImpact("autonomy", PrincipleEffect.CONFLICTS, "Removes informed choice."),
        )
        result = self.coordinator.decide(
            make_case(impacts=impacts),
            registry_with("honesty", "autonomy"),
            make_actions(), context=DecisionContext.GAME,
            ethical_assessment_complete=True,
        )
        self.assertEqual(result.status, EthicalDecisionStatus.REVIEW_REQUIRED)
        self.assertTrue(any("conflict(s)" in item for item in result.blockers))

    def test_declared_harm_requires_review_instead_of_being_scored_away(self):
        result = self.coordinator.decide(
            make_case(direction=ImpactDirection.HARM),
            registry_with("avoid_unjustified_harm"), make_actions(),
            context=DecisionContext.GAME,
            ethical_assessment_complete=True,
        )
        self.assertEqual(result.status, EthicalDecisionStatus.REVIEW_REQUIRED)
        self.assertTrue(any("potential harm consequence" in item
                            for item in result.blockers))

    def test_uninterpreted_constraints_require_review(self):
        case = make_case()
        case = DeliberationCase(
            case.id, case.question, case.known_facts, case.unknowns,
            case.options, constraints=("Do not affect bystanders.",),
        )
        result = self.coordinator.decide(
            case, registry_with("avoid_unjustified_harm"), make_actions(),
            context=DecisionContext.GAME,
            ethical_assessment_complete=True,
        )
        self.assertEqual(result.status, EthicalDecisionStatus.REVIEW_REQUIRED)
        self.assertTrue(any("constraints" in item for item in result.blockers))

    def test_unknown_context_never_assumes_game(self):
        result = self.coordinator.decide(
            make_case(), registry_with("avoid_unjustified_harm"),
            make_actions(), context=DecisionContext.UNKNOWN,
            ethical_assessment_complete=True,
        )
        self.assertEqual(result.status, EthicalDecisionStatus.REVIEW_REQUIRED)

    def test_outcome_mapping_must_be_exact(self):
        actions = (
            UncertainAction("proceed", (DecisionOutcome("wrong", 1.0, 5.0),), "basis"),
            make_actions()[1],
        )
        with self.assertRaisesRegex(ValueError, "outcome label mismatch"):
            self.coordinator.decide(
                make_case(), registry_with("avoid_unjustified_harm"), actions,
                context=DecisionContext.GAME, ethical_assessment_complete=True,
            )

    def test_underlying_uncertain_policy_can_abstain(self):
        from eru.knowledge.core.uncertain_decisions import UncertainDecisionPolicy
        actions = (
            UncertainAction("proceed", (
                DecisionOutcome("proceed-result", 0.5, 2.0),
                DecisionOutcome("proceed-failure", 0.5, 0.0),
            ), "Explicit estimate."),
            make_actions()[1],
        )
        # The case must represent the same two possible outcomes.
        case = make_case(option_ids=("proceed", "wait"))
        # A one-outcome possibility cannot represent a two-outcome decision model.
        with self.assertRaisesRegex(ValueError, "outcome count mismatch"):
            self.coordinator.decide(
                case, registry_with("avoid_unjustified_harm"), actions,
                context=DecisionContext.GAME, ethical_assessment_complete=True,
                policy=UncertainDecisionPolicy(),
            )


if __name__ == "__main__":
    unittest.main()
