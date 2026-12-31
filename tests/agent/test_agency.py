"""Tests for environment-independent agency contracts and action review."""
from __future__ import annotations

import unittest

from eru.agent.agency import (
    ActionProposal,
    ActionRegistry,
    ActionSpec,
    AffectDimension,
    AffectSignal,
    AffectState,
    AgencyCoordinator,
    AgencyPolicy,
    CapabilityRegistry,
    CapabilitySpec,
    CommandCoordinator,
    CommandProposal,
    CommandRegistry,
    CommandReviewStatus,
    CommandSpec,
    EnvironmentScope,
    GoalOrigin,
    GoalRecord,
    GoalStatus,
    ProposalStatus,
)


class GoalContractTests(unittest.TestCase):
    def test_self_proposed_goal_starts_as_proposal(self) -> None:
        goal = GoalRecord("g1", "(ERU EXPLORE AREA)", GoalOrigin.SELF_PROPOSED)
        self.assertEqual(goal.status, GoalStatus.PROPOSED)

    def test_self_proposed_goal_requires_review_before_activation(self) -> None:
        with self.assertRaises(ValueError):
            GoalRecord(
                "g1", "(ERU EXPLORE AREA)", GoalOrigin.SELF_PROPOSED,
                status=GoalStatus.ACTIVE,
            )
        goal = GoalRecord(
            "g1", "(ERU EXPLORE AREA)", GoalOrigin.SELF_PROPOSED,
            status=GoalStatus.ACTIVE, review_event_id="COMMUNICATION_8",
        )
        self.assertEqual(goal.review_event_id, "COMMUNICATION_8")

    def test_goal_priority_is_bounded(self) -> None:
        with self.assertRaises(ValueError):
            GoalRecord("g1", "(ERU EXPLORE AREA)", GoalOrigin.USER_ASSIGNED, priority=1.1)


class AffectStateTests(unittest.TestCase):
    def test_affect_update_is_sourced_and_clamped(self) -> None:
        state = AffectState(curiosity=0.9)
        signal = AffectSignal(
            AffectDimension.CURIOSITY, 0.4, "EVENT_1",
            "A relevant unresolved question was observed.",
        )
        updated = state.apply(signal)
        self.assertEqual(updated.curiosity, 1.0)
        self.assertEqual(state.curiosity, 0.9)

    def test_affect_update_does_not_change_other_dimensions(self) -> None:
        state = AffectState(caution=0.7, frustration=0.2)
        updated = state.apply(AffectSignal(
            AffectDimension.CAUTION, -0.3, "EVENT_2", "Hazard was ruled out.",
        ))
        self.assertAlmostEqual(updated.caution, 0.4)
        self.assertEqual(updated.frustration, 0.2)

    def test_affect_values_are_bounded(self) -> None:
        with self.assertRaises(ValueError):
            AffectState(caution=1.01)



class CommandCompositionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.capabilities = CapabilityRegistry((
            CapabilitySpec("MOVE", EnvironmentScope.GAME, "1", risk_class=1),
            CapabilitySpec("LOOK", EnvironmentScope.GAME, "1", risk_class=0),
        ))
        self.actions = ActionRegistry((
            ActionSpec("STEP", "MOVE", EnvironmentScope.GAME),
            ActionSpec("OBSERVE", "LOOK", EnvironmentScope.GAME),
        ))
        self.commands = CommandRegistry((
            CommandSpec("NAVIGATE", EnvironmentScope.GAME, ("OBSERVE", "STEP")),
        ))
        self.policy = AgencyPolicy(EnvironmentScope.GAME, max_risk_class=1)
        self.coordinator = CommandCoordinator()

    def test_command_resolves_to_ordered_actions_without_executing_them(self) -> None:
        review = self.coordinator.review(
            CommandProposal("NAVIGATE", EnvironmentScope.GAME, True),
            self.commands, self.actions, self.capabilities, self.policy,
        )
        self.assertEqual(review.status, CommandReviewStatus.READY_FOR_ACTION_REVIEW)
        self.assertEqual(review.action_ids, ("OBSERVE", "STEP"))

    def test_command_with_unknown_action_is_blocked(self) -> None:
        commands = CommandRegistry((
            CommandSpec("BROKEN", EnvironmentScope.GAME, ("OBSERVE", "UNKNOWN")),
        ))
        review = self.coordinator.review(
            CommandProposal("BROKEN", EnvironmentScope.GAME, True),
            commands, self.actions, self.capabilities, self.policy,
        )
        self.assertEqual(review.status, CommandReviewStatus.BLOCKED)
        self.assertEqual(review.action_ids, ())

    def test_command_requires_authorization(self) -> None:
        review = self.coordinator.review(
            CommandProposal("NAVIGATE", EnvironmentScope.GAME, False),
            self.commands, self.actions, self.capabilities, self.policy,
        )
        self.assertEqual(review.status, CommandReviewStatus.BLOCKED)

    def test_command_respects_emergency_stop(self) -> None:
        review = self.coordinator.review(
            CommandProposal("NAVIGATE", EnvironmentScope.GAME, True),
            self.commands, self.actions, self.capabilities, self.policy,
            emergency_stop=True,
        )
        self.assertEqual(review.status, CommandReviewStatus.BLOCKED)
        self.assertIn("Emergency stop is active.", review.blockers)

class AgencyReviewTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = CapabilityRegistry((
            CapabilitySpec(
                "MOVE", EnvironmentScope.GAME, "1",
                required_observations=("player_position", "nearby_collision"),
                reversible=True, risk_class=1,
            ),
        ))
        self.policy = AgencyPolicy(
            EnvironmentScope.GAME, max_observation_lag=0,
            max_risk_class=1, allow_irreversible=False,
        )
        self.coordinator = AgencyCoordinator()

    def proposal(self, **changes: object) -> ActionProposal:
        values: dict[str, object] = {
            "action_id": "MOVE_TO",
            "environment": EnvironmentScope.GAME,
            "required_capabilities": ("MOVE",),
            "observation_sequence": 12,
            "current_sequence": 12,
            "available_observations": ("player_position", "nearby_collision"),
            "preconditions_met": True,
            "authorized": True,
            "risk_class": 1,
            "reversible": True,
        }
        values.update(changes)
        return ActionProposal(**values)  # type: ignore[arg-type]

    def test_valid_proposal_can_be_submitted_to_adapter(self) -> None:
        review = self.coordinator.review(self.proposal(), self.registry, self.policy)
        self.assertEqual(review.status, ProposalStatus.APPROVED_FOR_ADAPTER)
        self.assertTrue(review.may_submit_to_adapter)
        self.assertEqual(review.validated_capabilities, ("MOVE",))

    def test_emergency_stop_blocks_every_proposal(self) -> None:
        review = self.coordinator.review(
            self.proposal(), self.registry, self.policy, emergency_stop=True,
        )
        self.assertEqual(review.status, ProposalStatus.BLOCKED)
        self.assertFalse(review.may_submit_to_adapter)
        self.assertIn("Emergency stop is active.", review.blockers)

    def test_stale_observation_blocks_proposal(self) -> None:
        review = self.coordinator.review(
            self.proposal(current_sequence=13), self.registry, self.policy,
        )
        self.assertIn("Observation is stale under the active policy.", review.blockers)

    def test_missing_authorization_blocks_proposal(self) -> None:
        review = self.coordinator.review(
            self.proposal(authorized=False), self.registry, self.policy,
        )
        self.assertTrue(any("authorization" in item for item in review.blockers))

    def test_missing_capability_blocks_proposal(self) -> None:
        review = self.coordinator.review(
            self.proposal(required_capabilities=("DIG",)),
            self.registry, self.policy,
        )
        self.assertEqual(review.status, ProposalStatus.BLOCKED)
        self.assertEqual(review.validated_capabilities, ())

    def test_environment_mismatch_blocks_proposal(self) -> None:
        review = self.coordinator.review(
            self.proposal(environment=EnvironmentScope.REAL_WORLD),
            self.registry, self.policy,
        )
        self.assertTrue(any("environment" in item for item in review.blockers))

    def test_risk_above_policy_blocks_proposal(self) -> None:
        review = self.coordinator.review(
            self.proposal(risk_class=2), self.registry, self.policy,
        )
        self.assertTrue(any("risk class" in item for item in review.blockers))

    def test_irreversible_action_is_blocked_by_default(self) -> None:
        review = self.coordinator.review(
            self.proposal(reversible=False), self.registry, self.policy,
        )
        self.assertTrue(any("Irreversible" in item for item in review.blockers))


    def test_missing_required_observation_blocks_proposal(self) -> None:
        review = self.coordinator.review(
            self.proposal(available_observations=("player_position",)),
            self.registry, self.policy,
        )
        self.assertTrue(any("Required observations are missing" in item for item in review.blockers))

    def test_proposal_cannot_understate_capability_risk(self) -> None:
        review = self.coordinator.review(
            self.proposal(risk_class=0), self.registry, self.policy,
        )
        self.assertTrue(any("understates capability risk" in item for item in review.blockers))

    def test_unmet_preconditions_block_proposal(self) -> None:
        review = self.coordinator.review(
            self.proposal(preconditions_met=False), self.registry, self.policy,
        )
        self.assertTrue(any("preconditions" in item for item in review.blockers))


if __name__ == "__main__":
    unittest.main()
