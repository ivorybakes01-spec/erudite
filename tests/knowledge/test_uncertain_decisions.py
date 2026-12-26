"""Readable scenarios for Eru's decision-making under uncertainty.

Run:
    python -m unittest tests.knowledge.test_uncertain_decisions -v

These tests supply explicit outcome estimates. They do not claim that the
estimates are calibrated probabilities.
"""
import unittest

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.uncertain_decisions import (
    DecisionContext,
    DecisionOutcome,
    UncertainAction,
    UncertainDecisionPolicy,
    evaluate_uncertain_actions,
)


class UncertainDecisionTests(unittest.TestCase):
    def action(self, name, outcomes, basis="scenario estimate supplied by test"):
        return UncertainAction(
            name,
            tuple(DecisionOutcome(*item) for item in outcomes),
            basis,
        )

    def report(self, name, actions, result, expected):
        print("\n" + "=" * 76)
        print(f"UNCERTAIN DECISION SCENARIO: {name}")
        for action in actions:
            print(f"ACTION: {action.action_id}")
            print(f"  Estimate basis: {action.estimate_basis}")
            for outcome in action.outcomes:
                print(
                    f"  Possible outcome: {outcome.label}; "
                    f"estimated likelihood={outcome.probability:.3f}; "
                    f"utility={outcome.utility:.2f}"
                )
        print(f"EXPECTED: {expected}")
        print("EVALUATION:")
        for item in result.assessments:
            print(
                f"  {item.action.action_id}: expected utility={item.expected_utility:.3f}; "
                f"loss probability={item.loss_probability:.3f}; "
                f"score={item.score:.3f}; eligible={item.eligible}"
            )
        print(f"DECISION KIND: {result.decision_kind}")
        print(f"SELECTED ACTION: {result.selected_action}")
        print(f"STOP REASON: {result.stop_reason}")
        print(f"EXPLANATION: {result.explanation}")
        print("=" * 76, flush=True)

    def test_takes_a_leap_when_best_action_has_a_real_downside(self):
        actions = (
            self.action("cautious", [("small gain", 1.0, 2.0)]),
            self.action("bold", [("major gain", 0.7, 6.0), ("setback", 0.3, -5.0)]),
        )
        result = evaluate_uncertain_actions(actions)
        self.report(
            "U01 — Choose despite a meaningful chance of failure",
            actions, result,
            "Choose bold: expected utility 2.7 exceeds cautious utility 2.0.",
        )
        self.assertEqual(result.selected_action, "bold")
        self.assertEqual(result.decision_kind, "UNCERTAIN_CHOICE")
        self.assertAlmostEqual(result.selected.loss_probability, 0.3)
        self.assertIn("not a proven-safe action", result.explanation)

    def test_prefers_lower_expected_loss_when_reward_is_comparable(self):
        actions = (
            self.action("risky", [("win", 0.6, 5), ("loss", 0.4, -4)]),
            self.action("steady", [("gain", 0.9, 2), ("loss", 0.1, -1)]),
        )
        result = evaluate_uncertain_actions(actions)
        self.report(
            "U02 — Compare expected outcomes, not just best-case rewards",
            actions, result, "Choose steady: expected utility 1.7 versus 1.4.",
        )
        self.assertEqual(result.selected_action, "steady")

    def test_policy_can_reject_an_action_with_too_much_loss_risk(self):
        actions = (
            self.action("high-risk", [("gain", 0.6, 8), ("loss", 0.4, -2)]),
            self.action("low-risk", [("gain", 0.9, 2), ("loss", 0.1, -1)]),
        )
        policy = UncertainDecisionPolicy(maximum_loss_probability=0.2)
        result = evaluate_uncertain_actions(actions, policy=policy)
        self.report(
            "U03 — Respect an explicit risk ceiling",
            actions, result, "Reject high-risk and choose low-risk.",
        )
        self.assertEqual(result.selected_action, "low-risk")
        self.assertFalse(result.assessments[0].eligible)

    def test_abstains_when_every_action_violates_policy(self):
        actions = (
            self.action("dangerous", [("gain", 0.4, 5), ("loss", 0.6, -3)]),
        )
        result = evaluate_uncertain_actions(
            actions,
            policy=UncertainDecisionPolicy(maximum_loss_probability=0.2),
        )
        self.report(
            "U04 — Abstain when every option exceeds risk tolerance",
            actions, result, "ABSTAIN; no action meets the risk limit.",
        )
        self.assertIsNone(result.selected)
        self.assertEqual(result.stop_reason, "no_action_meets_policy")

    def test_abstains_on_an_exact_tie_instead_of_arbitrary_choice(self):
        actions = (
            self.action("alpha", [("good", 0.5, 4), ("bad", 0.5, 0)]),
            self.action("beta", [("good", 0.5, 4), ("bad", 0.5, 0)]),
        )
        result = evaluate_uncertain_actions(actions)
        self.report(
            "U05 — Equal evidence does not justify arbitrary preference",
            actions, result, "ABSTAIN because both actions score 2.0.",
        )
        self.assertIsNone(result.selected)
        self.assertEqual(result.stop_reason, "tied_best_options")

    def test_penalty_changes_the_choice_without_hiding_raw_risk(self):
        actions = (
            self.action("high-upside", [("gain", 0.8, 5), ("loss", 0.2, -2)]),
            self.action("stable", [("gain", 1.0, 3)]),
        )
        policy = UncertainDecisionPolicy(loss_probability_penalty=5.0)
        result = evaluate_uncertain_actions(actions, policy=policy)
        self.report(
            "U06 — Explicit risk aversion changes the preferred action",
            actions, result, "Choose stable after the declared risk penalty.",
        )
        self.assertEqual(result.selected_action, "stable")
        risky = next(x for x in result.assessments if x.action.action_id == "high-upside")
        self.assertAlmostEqual(risky.expected_utility, 3.6)
        self.assertAlmostEqual(risky.loss_probability, 0.2)
        self.assertAlmostEqual(risky.score, 2.6)

    def test_configured_stable_tie_breaker_allows_an_explicit_leap(self):
        actions = (
            self.action("cell-002", [("safe", 2 / 3, 1), ("mine", 1 / 3, -1)]),
            self.action("cell-001", [("safe", 2 / 3, 1), ("mine", 1 / 3, -1)]),
        )
        result = evaluate_uncertain_actions(
            actions,
            policy=UncertainDecisionPolicy(tie_breaker="stable_id"),
        )
        self.report(
            "U09 — Use an explicitly configured tie-breaker",
            actions, result,
            "Select cell-001 by stable ID; disclose that the tie-break is not evidence.",
        )
        self.assertEqual(result.selected_action, "cell-001")
        self.assertIn("not evidence", result.explanation)

    def test_rejects_missing_or_invalid_probability_models(self):
        print("\nU07 — Reject incomplete probability models", flush=True)
        with self.assertRaisesRegex(ValueError, "sum to 1.0"):
            self.action("bad-total", [("a", 0.4, 1), ("b", 0.4, -1)])
        with self.assertRaisesRegex(ValueError, "between 0 and 1"):
            DecisionOutcome("invalid", 1.2, 0)
        with self.assertRaisesRegex(ValueError, "estimate basis"):
            UncertainAction("no-basis", (DecisionOutcome("ok", 1, 1),), "")
        print("EXPECTED: invalid estimates are rejected, never silently normalized.")
        print("RESULT: invalid models rejected as expected.\n", flush=True)

    def test_developer_interface_exposes_decision_without_mutating_knowledge(self):
        interface = DeveloperInterface()
        before = interface.workspace.reasoner.core.propositions()
        actions = (
            self.action("take-chance", [("success", 0.8, 2), ("failure", 0.2, -1)]),
            self.action("wait", [("no-change", 1.0, 0)]),
        )

        result = interface.decide_under_uncertainty(actions)

        self.assertEqual(result.selected_action, "take-chance")
        self.assertEqual(interface.workspace.reasoner.core.propositions(), before)
        print("\nU08 — Developer interface exposes uncertain choice", flush=True)
        print("GIVEN: two actions with explicit estimated outcomes.", flush=True)
        print(f"EXPECTED: take-chance; ACTUAL: {result.selected_action}.", flush=True)
        print("KNOWLEDGE STATE: unchanged; choice was not asserted as fact.", flush=True)

    def test_uninformed_choice_permission_is_declared_by_context(self):
        self.assertTrue(DecisionContext.GAME.permits_uninformed_choice)
        self.assertFalse(DecisionContext.REAL_WORLD.permits_uninformed_choice)
        self.assertFalse(DecisionContext.UNKNOWN.permits_uninformed_choice)
        print("\\nU10 — Context controls uninformed exploration", flush=True)
        print("EXPECTED: GAME permits an uninformed exploratory choice; other contexts do not.", flush=True)
        print("ACTUAL: " + ", ".join(
            f"{context.value}={context.permits_uninformed_choice}"
            for context in DecisionContext
        ), flush=True)

    def test_rejects_duplicate_action_ids(self):
        actions = (
            self.action("same", [("ok", 1, 1)]),
            self.action("same", [("ok", 1, 1)]),
        )
        with self.assertRaisesRegex(ValueError, "unique"):
            evaluate_uncertain_actions(actions)


if __name__ == "__main__":
    unittest.main(verbosity=2)
