from __future__ import annotations

import unittest

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.semantic_core import PropositionAssessment
from eru.knowledge.core.triple_rules import RuleSafety
from eru.runtime.cbit_abduction import parse_abduction_rule
from eru.runtime.cbit_conversation import parse_cbit_tuple


class AbductionTests(unittest.TestCase):
    def test_registered_rule_proposes_missing_condition_without_asserting_it(self) -> None:
        interface = DeveloperInterface()
        effect, _ = interface.assert_cbit(
            parse_cbit_tuple("context=storm-7 (RAIN CAUSES FLOOD)"),
            source="observation:storm-7",
        )
        rule = parse_abduction_rule(
            interface,
            "rain-flood (?RAIN HAS_PROPERTY HEAVY) => (?RAIN CAUSES FLOOD)",
        )
        interface.register_rule(rule)
        before = len(interface.workspace.reasoner.core.propositions())

        candidates = interface.abduce(effect.id)

        self.assertEqual(len(candidates), 1)
        candidate = candidates[0]
        self.assertIs(candidate.hypothesis.status, HypothesisStatus.CANDIDATE)
        self.assertEqual(candidate.hypothesis.target_id, str(effect.id))
        self.assertEqual(candidate.hypothesis.context, "storm-7")
        self.assertEqual(candidate.rule_name, "rain-flood")
        self.assertEqual(candidate.conditions, ("(RAIN HAS_PROPERTY HEAVY)",))
        self.assertEqual(candidate.missing_conditions, candidate.conditions)
        self.assertEqual(len(interface.workspace.reasoner.core.propositions()), before)
        self.assertEqual(
            interface.inspect(effect.id).assessment,
            PropositionAssessment.SUPPORTED,
        )

    def test_abduction_reports_known_and_missing_conditions_separately(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("(RAIN HAS_PROPERTY HEAVY)"),
            source="measurement:1",
        )
        effect, _ = interface.assert_cbit(
            parse_cbit_tuple("(RAIN CAUSES FLOOD)"),
            source="observation:2",
        )
        interface.register_rule(parse_abduction_rule(
            interface,
            "rain-flood (?RAIN HAS_PROPERTY HEAVY) => (?RAIN CAUSES FLOOD)",
        ))

        candidates = interface.abduce(effect.id)

        self.assertEqual(len(candidates), 0)

    def test_unknown_or_inferred_effect_is_not_an_abduction_target(self) -> None:
        interface = DeveloperInterface()
        observed = interface.observe(
            parse_cbit_tuple("(RAIN CAUSES FLOOD)")
        ).cbit
        interface.register_rule(parse_abduction_rule(
            interface,
            "rain-flood (?RAIN HAS_PROPERTY HEAVY) => (?RAIN CAUSES FLOOD)",
        ))

        with self.assertRaisesRegex(ValueError, "directly supported"):
            interface.abduce(observed.id)

    def test_rule_parser_rejects_unbound_explanation_variables(self) -> None:
        interface = DeveloperInterface()
        with self.assertRaisesRegex(ValueError, "unbound variables"):
            parse_abduction_rule(
                interface,
                "invalid (?RAIN HAS_PROPERTY HEAVY) => (?RAIN CAUSES ?EFFECT)",
            )

    def test_rule_patterns_can_match_typed_frequency_and_prevalence(self) -> None:
        interface = DeveloperInterface()
        rule = parse_abduction_rule(
            interface,
            "seasonal-flight "
            "(?BIRD CAN_FLY FLY FREQUENCY=OFTEN PREVALENCE=MOSTLY) "
            "=> (?BIRD MIGRATE SOUTH)",
        )

        premise_roles = dict(rule.premises[0].roles)
        self.assertIn("FREQUENCY", premise_roles)
        self.assertIn("PREVALENCE", premise_roles)

    def test_registered_rules_and_candidates_survive_snapshot_round_trip(self) -> None:
        interface = DeveloperInterface()
        effect, _ = interface.assert_cbit(
            parse_cbit_tuple("(RAIN CAUSES FLOOD)"),
            source="observation",
        )
        rule = parse_abduction_rule(
            interface,
            "rain-flood (?RAIN HAS_PROPERTY HEAVY) => (?RAIN CAUSES FLOOD)",
        )
        self.assertIs(rule.safety, RuleSafety.DEFEASIBLE)
        interface.register_rule(rule)
        interface.abduce(effect.id)

        restored = DeveloperInterface.restore(interface.snapshot())

        self.assertEqual([item.name for item in restored.rules()], ["rain-flood"])
        self.assertEqual(len(restored.workspace.hypotheses.all()), 1)


if __name__ == "__main__":
    unittest.main()
