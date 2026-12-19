from __future__ import annotations

import unittest

from eru.dev.interface import CBitInput, DeveloperInterface
from eru.knowledge.core.semantic_core import PropositionAssessment
from eru.runtime.cbit_abduction import parse_abduction_rule
from eru.runtime.cbit_conversation import parse_cbit_tuple
from eru.runtime.cbit_imagination import imagine_from_cbit


class CBitImaginationTests(unittest.TestCase):
    def test_imagination_derives_only_hypothetical_consequences(self) -> None:
        interface = DeveloperInterface()
        interface.register_rule(parse_abduction_rule(
            interface,
            "wings-enable-flight "
            "(?BIRD HAS_PROPERTY WINGS) => (?BIRD CAN_FLY TRUE)",
        ))

        result = imagine_from_cbit(
            interface,
            'context="storybook" (ROBIN HAS_PROPERTY WINGS)',
        )

        self.assertEqual(
            result.assumption,
            'context="storybook" (ROBIN HAS_PROPERTY WINGS)',
        )
        self.assertEqual(
            [item.cbit for item in result.conclusions],
            ['context="storybook" (ROBIN CAN_FLY TRUE)'],
        )
        self.assertEqual(
            result.scenario.possibilities,
            ('context="storybook" (ROBIN CAN_FLY TRUE)',),
        )
        assumption = next(
            item
            for item in interface.workspace.reasoner.core.propositions()
            if item.predicate == "HAS_PROPERTY"
            and item.context == "storybook"
        )
        self.assertEqual(
            interface.workspace.reasoner.core.assessment_for(assumption.id),
            PropositionAssessment.UNKNOWN,
        )
        self.assertFalse(any(
            item.predicate == "CAN_FLY"
            for item in interface.workspace.reasoner.core.propositions()
        ))
        self.assertEqual(
            interface.workspace.reasoner.core.evidences(),
            (),
        )
        self.assertEqual(
            interface.workspace.creativity.scenarios,
            (result.scenario,),
        )

    def test_imagination_without_matching_rules_does_not_invent_results(self) -> None:
        interface = DeveloperInterface()

        result = imagine_from_cbit(interface, "(UNICORN OWNS MOON)")

        self.assertEqual(result.conclusions, ())
        self.assertEqual(
            result.scenario.possibilities,
            ("No additional CBITs followed from this assumption and the registered rules.",),
        )
        self.assertTrue(result.inference_run.converged)
        self.assertEqual(
            interface.workspace.reasoner.core.assessment_for(
                result.scenario.premise_ids[0]
            ),
            PropositionAssessment.UNKNOWN,
        )

    def test_imagination_replays_from_direct_evidence_not_stale_derivations(self) -> None:
        interface = DeveloperInterface()
        rule = parse_abduction_rule(
            interface,
            "wings-enable-flight "
            "(?BIRD HAS_PROPERTY WINGS) => (?BIRD CAN_FLY TRUE)",
        )
        interface.register_rule(rule)
        conclusion, _ = interface.assert_cbit(
            parse_cbit_tuple("(ROBIN CAN_FLY TRUE)"),
            source="test:fact",
        )
        unrelated, _ = interface.assert_cbit(
            CBitInput("ROBIN", "HAS_PROPERTY", "TAIL"),
            source="test:unrelated-premise",
        )
        interface.workspace.reasoner.core.create_derivation(
            conclusion.id,
            "obsolete-rule",
            (unrelated.id,),
        )

        result = imagine_from_cbit(interface, "(ROBIN HAS_PROPERTY WINGS)")

        self.assertIn("(ROBIN CAN_FLY TRUE)", [item.cbit for item in result.conclusions])
        self.assertEqual(
            interface.workspace.reasoner.core.assessment_for(conclusion.id),
            PropositionAssessment.SUPPORTED,
        )
        self.assertEqual(
            len(interface.workspace.reasoner.core.derivations_for(conclusion.id)),
            1,
        )


if __name__ == "__main__":
    unittest.main()
