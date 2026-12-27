"""Exploratory tests mapping CBit structure and typed reasoning boundaries.

These tests are intentionally descriptive: they establish which structures the
current contracts can represent, which distinctions survive parsing/storage,
and which operations are available without inventing semantic meaning from a
predicate label.
"""

from __future__ import annotations

import unittest
from decimal import Decimal

from eru.contracts.cbit import CBitInput
from eru.knowledge.core.quantitative_reasoning import (
    QuantityRelation,
    add_quantities,
    compare_quantities,
    ratio_quantities,
    subtract_quantities,
)
from eru.knowledge.core.semantic_core import (
    CBitSize,
    EvidenceId,
    PropositionId,
    QuantityMeasurement,
)
from eru.knowledge.core.structured_data import (
    StructuredData,
    equation_variables,
    evaluate_equation,
    parse_point,
    point_distance_from_origin,
)
from eru.dev.interface import DeveloperInterface
from eru.runtime.cbit_conversation import (
    find_matching_cbit_patterns,
    format_cbit,
    parse_cbit_query_pattern,
    parse_cbit_tuple,
)


class CBitShapeExplorationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.interface = DeveloperInterface()

    def test_triple_is_the_three_component_baseline(self) -> None:
        value = parse_cbit_tuple("(ALICE READ BOOK)")
        observation = self.interface.workspace.observe_cbit(
            value.subject, value.predicate, value.object
        )
        self.assertIs(observation.cbit.size, CBitSize.TRIPLE)
        self.assertEqual(len(observation.cbit.components), 3)

    def test_quad_adds_one_named_predicate_dependent_role(self) -> None:
        value = parse_cbit_tuple(
            "(ALICE GIVE BOOK FOURTH=RECIPIENT:BOB)"
        )
        observation = self.interface.workspace.observe_cbit(
            value.subject,
            value.predicate,
            value.object,
            fourth_component=value.extra_value,
            fourth_role=value.extra_role,
        )
        self.assertIs(observation.cbit.size, CBitSize.QUAD)
        self.assertEqual(observation.cbit.fourth_component.role, "RECIPIENT")
        self.assertEqual(
            str(observation.cbit.fourth_component.value),
            str(observation.cbit.proposition.referent_for_role("RECIPIENT")),
        )

    def test_penta_adds_modifier_after_named_fourth_component(self) -> None:
        value = parse_cbit_tuple(
            "(ALICE GIVE BOOK FOURTH=RECIPIENT:BOB MODIFIER=PAST)"
        )
        observation = self.interface.workspace.observe_cbit(
            value.subject,
            value.predicate,
            value.object,
            fourth_component=value.extra_value,
            fourth_role=value.extra_role,
            modifier=value.modifier,
        )
        self.assertIs(observation.cbit.size, CBitSize.PENTA)
        self.assertEqual(observation.cbit.fourth_component.role, "RECIPIENT")
        self.assertEqual(observation.cbit.modifier.role, "MODIFIER")

    def test_modifier_alone_does_not_become_a_fourth_semantic_role(self) -> None:
        value = parse_cbit_tuple("(ALICE READ BOOK MODIFIER=PAST)")
        observation = self.interface.workspace.observe_cbit(
            value.subject, value.predicate, value.object, modifier=value.modifier
        )
        self.assertIs(observation.cbit.size, CBitSize.QUAD)
        self.assertIsNone(observation.cbit.fourth_component)
        self.assertEqual(
            observation.cbit.modifier.value,
            self.interface.workspace.reasoner.entity("PAST").id,
        )

    def test_fourth_role_is_not_silently_replaced_by_a_universal_role(self) -> None:
        value = parse_cbit_tuple(
            "(ALICE GIVE BOOK FOURTH=RECIPIENT:BOB)"
        )
        self.assertEqual(value.extra_role, "RECIPIENT")
        self.assertNotEqual(value.extra_role, "LOCATION")
        self.assertNotEqual(value.extra_role, "AGENT")

    def test_unlabelled_fourth_component_is_explicitly_ambiguous(self) -> None:
        value = parse_cbit_tuple("(ALICE ACT THING FOURTH=BOB)")
        observation = self.interface.workspace.observe_cbit(
            value.subject,
            value.predicate,
            value.object,
            fourth_component=value.extra_value,
            fourth_role=value.extra_role,
        )
        self.assertTrue(observation.cbit.fourth_role_ambiguous)

    def test_shared_proposition_fourth_component_remains_a_nested_triple(self) -> None:
        value = parse_cbit_tuple(
            "(DOG SIMILAR WOLF "
            "FOURTH=SHARED_PROPOSITION:(DOG HAS_PROPERTY FUR))"
        )
        self.assertEqual(
            value.extra_proposition, ("DOG", "HAS_PROPERTY", "FUR")
        )

    def test_duplicate_optional_components_are_rejected(self) -> None:
        invalid = (
            "(ALICE READ BOOK MODIFIER=PAST MODIFIER=FUTURE)",
            "(ALICE READ BOOK FOURTH=RECIPIENT:BOB FOURTH=LOCATION:ROOM)",
            "(ALICE READ BOOK FREQUENCY=OFTEN FREQUENCY=RARELY)",
            "(ALICE READ BOOK PREVALENCE=MOSTLY PREVALENCE=MAINLY)",
        )
        for text in invalid:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_cbit_tuple(text)

    def test_reserved_roles_cannot_be_used_as_fourth_component_roles(self) -> None:
        for role in ("SUBJECT", "OBJECT", "MODIFIER", "FREQUENCY", "PREDICATE"):
            with self.subTest(role=role), self.assertRaises(ValueError):
                parse_cbit_tuple(
                    f"(ALICE READ BOOK FOURTH={role}:BOB)"
                )

    def test_fourth_component_and_shared_proposition_cannot_coexist(self) -> None:
        with self.assertRaises(ValueError):
            parse_cbit_tuple(
                "(DOG SIMILAR WOLF FOURTH=RECIPIENT:BOB "
                "FOURTH=SHARED_PROPOSITION:(DOG HAS_PROPERTY FUR))"
            )

    def test_context_is_preserved_as_a_separate_scope_marker(self) -> None:
        value = parse_cbit_tuple(
            'context="story one" (ALICE READ BOOK)'
        )
        self.assertEqual(value.context, "story one")
        self.assertEqual((value.subject, value.predicate, value.object),
                         ("ALICE", "READ", "BOOK"))

    def test_context_scopes_pattern_matching(self) -> None:
        self.interface.assert_cbit(
            parse_cbit_tuple('context="story one" (ALICE READ BOOK)'),
            source="test",
        )
        scoped = parse_cbit_query_pattern(
            'context="story one" (ALICE READ ?)'
        )
        unscoped = parse_cbit_query_pattern("(ALICE READ ?)")
        self.assertEqual(len(find_matching_cbit_patterns(self.interface, scoped)), 1)
        self.assertEqual(find_matching_cbit_patterns(self.interface, unscoped), ())

    def test_frequency_and_prevalence_are_distinct_components(self) -> None:
        frequency = parse_cbit_tuple(
            "(DOG BARK NOTAPPLICABLEPARTCBIT MODIFIER=PAST FREQUENCY=SOMETIMES)"
        )
        prevalence = parse_cbit_tuple(
            "(BIRD CAN_FLY FLY PREVALENCE=MOSTLY)"
        )
        self.assertEqual(frequency.frequency.value, "SOMETIMES")
        self.assertIsNone(frequency.prevalence)
        self.assertEqual(prevalence.prevalence.value, "MOSTLY")
        self.assertIsNone(prevalence.frequency)

    def test_data_annotation_does_not_consume_a_semantic_cbit_slot(self) -> None:
        value = parse_cbit_tuple(
            '(JOHN HAS_APPLE_COUNT SIX DATA=NUMBER:"6")'
        )
        self.assertEqual(
            (value.subject, value.predicate, value.object),
            ("JOHN", "HAS_APPLE_COUNT", "SIX"),
        )
        self.assertEqual(value.data.kind, "NUMBER")
        self.assertEqual(value.data.value, "6")


    def test_common_semantic_patterns_remain_three_slot_relations(self) -> None:
        examples = (
            "(DOG IS_A ANIMAL)",
            "(APPLE HAS_COLOR RED)",
            "(ALICE KNOWS BOB)",
            "(ALICE OWNS BOOK)",
            "(BOOK LOCATED_IN ROOM)",
            "(EVENT_A BEFORE EVENT_B)",
            "(RAIN CAUSES FLOOD)",
            "(TOWER TALLER_THAN BUILDING)",
        )
        for text in examples:
            with self.subTest(text=text):
                value = parse_cbit_tuple(text)
                self.assertIsNone(value.extra_role)
                self.assertIsNone(value.extra_value)
                self.assertIsNone(value.modifier)

    def test_predicate_specific_fourth_roles_are_preserved_across_domains(self) -> None:
        examples = (
            ("(ALICE GIVE BOOK FOURTH=RECIPIENT:BOB)", "RECIPIENT"),
            ("(ALICE PUT BOOK FOURTH=DESTINATION:SHELF)", "DESTINATION"),
            ("(ALICE CUT BREAD FOURTH=INSTRUMENT:KNIFE)", "INSTRUMENT"),
            ("(ALICE RECEIVE BOOK FOURTH=SOURCE:BOB)", "SOURCE"),
            ("(ALICE BUILD HOUSE FOURTH=LOCATION:LOT)", "LOCATION"),
            ("(ALICE BUY BOOK FOURTH=BENEFICIARY:BOB)", "BENEFICIARY"),
        )
        for text, expected_role in examples:
            with self.subTest(text=text):
                value = parse_cbit_tuple(text)
                self.assertEqual(value.extra_role, expected_role)

    def test_same_fourth_role_label_does_not_define_a_universal_relation(self) -> None:
        give = parse_cbit_tuple(
            "(ALICE GIVE BOOK FOURTH=RECIPIENT:BOB)"
        )
        send = parse_cbit_tuple(
            "(ALICE SEND PACKAGE FOURTH=RECIPIENT:BOB)"
        )
        self.assertEqual(give.extra_role, send.extra_role)
        self.assertNotEqual(give.predicate, send.predicate)
        # Parsing preserves the role; it does not install a semantic rule
        # connecting GIVE and SEND.

    def test_quantity_value_is_explicitly_typed_but_still_needs_binding(self) -> None:
        john = parse_cbit_tuple(
            '(JOHN HAS_APPLE_COUNT SIX DATA=NUMBER:"6")'
        )
        self.assertEqual(john.data.kind, "NUMBER")
        self.assertEqual(john.data.value, "6")
        self.assertEqual(john.object, "SIX")
        # The typed payload and symbolic object coexist. Neither alone
        # defines a general variable-binding or multiplication rule.

    def test_time_modifier_is_not_a_second_predicate(self) -> None:
        past = parse_cbit_tuple("(ALICE READ BOOK MODIFIER=PAST)")
        future = parse_cbit_tuple("(ALICE READ BOOK MODIFIER=FUTURE)")
        self.assertEqual(past.predicate, future.predicate)
        self.assertEqual(past.modifier, "PAST")
        self.assertEqual(future.modifier, "FUTURE")

    def test_distinct_contexts_do_not_change_the_base_triple_slots(self) -> None:
        first = parse_cbit_tuple(
            'context="real world" (ALICE OWNS BOOK)'
        )
        second = parse_cbit_tuple(
            'context="fiction" (ALICE OWNS BOOK)'
        )
        self.assertEqual(
            (first.subject, first.predicate, first.object),
            (second.subject, second.predicate, second.object),
        )
        self.assertNotEqual(first.context, second.context)

    def test_cbit_input_rejects_unpaired_fourth_role(self) -> None:
        with self.assertRaises(ValueError):
            CBitInput("ALICE", "GIVE", "BOOK", extra_role="RECIPIENT")

    def test_cbit_input_rejects_nested_nontriple_proposition(self) -> None:
        with self.assertRaises(ValueError):
            parse_cbit_tuple(
                "(DOG SIMILAR WOLF "
                "FOURTH=SHARED_PROPOSITION:(DOG HAS_PROPERTY FUR MODIFIER=PAST))"
            )

    def test_same_entity_label_reuses_one_referent_identity(self) -> None:
        left = self.interface.workspace.reasoner.entity("ALICE")
        right = self.interface.workspace.reasoner.entity("ALICE")
        self.assertEqual(left.id, right.id)

    def test_same_triple_content_has_one_canonical_proposition_identity(self) -> None:
        first = parse_cbit_tuple("(ALICE READ BOOK)")
        second = parse_cbit_tuple("(ALICE READ BOOK)")
        a = self.interface.assert_cbit(first, source="fixture:first")[0]
        b = self.interface.assert_cbit(second, source="fixture:second")[0]
        self.assertEqual(a.id, b.id)

    def test_modifier_changes_proposition_identity(self) -> None:
        plain = parse_cbit_tuple("(ALICE READ BOOK)")
        past = parse_cbit_tuple("(ALICE READ BOOK MODIFIER=PAST)")
        a = self.interface.assert_cbit(plain, source="fixture:plain")[0]
        b = self.interface.assert_cbit(past, source="fixture:past")[0]
        self.assertNotEqual(a.id, b.id)

    def test_format_round_trip_preserves_named_fourth_role_and_modifier(self) -> None:
        value = parse_cbit_tuple(
            "(ALICE GIVE BOOK FOURTH=RECIPIENT:BOB MODIFIER=PAST)"
        )
        observed, _ = self.interface.assert_cbit(value, source="fixture")
        formatted = format_cbit(
            self.interface.workspace.reasoner.core, observed.proposition
        )
        reparsed = parse_cbit_tuple(formatted)
        self.assertEqual(reparsed.extra_role, "RECIPIENT")
        self.assertEqual(reparsed.extra_value, "BOB")
        self.assertEqual(reparsed.modifier, "PAST")


class TypedArithmeticExplorationTests(unittest.TestCase):
    @staticmethod
    def measurement(value: str, unit: str = "ITEM") -> QuantityMeasurement:
        return QuantityMeasurement(
            PropositionId("fixture-proposition"),
            EvidenceId("fixture-evidence"),
            Decimal(value),
            unit,
        )

    def test_explicit_equation_can_encode_three_times_six(self) -> None:
        result = evaluate_equation("3 * JOHN_COUNT = 18", {
            "JOHN_COUNT": Decimal("6")
        })
        self.assertEqual(result.left, Decimal("18"))
        self.assertEqual(result.right, Decimal("18"))
        self.assertTrue(result.equal)

    def test_equation_reports_its_symbolic_dependencies(self) -> None:
        self.assertEqual(
            equation_variables("3 * JOHN_COUNT = 18"),
            ("JOHN_COUNT",),
        )

    def test_equation_with_missing_operand_value_is_not_guessed(self) -> None:
        with self.assertRaisesRegex(ValueError, "no value was provided"):
            evaluate_equation("3 * JOHN_COUNT = 18")

    def test_equation_rejects_executable_or_non_arithmetic_syntax(self) -> None:
        for expression in (
            "__import__('os') = 1",
            "open(1) = 1",
            "x // 2 = 3",
            "x % 2 = 0",
        ):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                StructuredData("EQUATION", expression)

    def test_equation_does_not_claim_its_variables_are_known_facts(self) -> None:
        equation = StructuredData(
            "EQUATION", "SUSIE_COUNT = 3 * JOHN_COUNT"
        )
        self.assertEqual(
            equation_variables(equation.value),
            ("SUSIE_COUNT", "JOHN_COUNT"),
        )
        # A formula is a stored structure. It does not supply JOHN_COUNT.
        with self.assertRaises(ValueError):
            evaluate_equation(equation.value)

    def test_addition_of_compatible_quantities(self) -> None:
        result = add_quantities(self.measurement("6"), self.measurement("4"))
        self.assertEqual(result.value, Decimal("10"))
        self.assertEqual(result.unit, "ITEM")

    def test_subtraction_of_compatible_quantities(self) -> None:
        result = subtract_quantities(self.measurement("10"), self.measurement("4"))
        self.assertEqual(result.value, Decimal("6"))

    def test_ratio_of_compatible_quantities_is_dimensionless(self) -> None:
        result = ratio_quantities(self.measurement("18"), self.measurement("6"))
        self.assertEqual(result.value, Decimal("3"))
        self.assertEqual(result.dimension, "dimensionless")

    def test_quantity_comparison_returns_equal(self) -> None:
        result = compare_quantities(
            self.measurement("1", "M"),
            self.measurement("100", "CM"),
        )
        self.assertIs(result.relation, QuantityRelation.EQUAL)
        self.assertEqual(result.right_value, Decimal("1"))

    def test_quantity_comparison_returns_greater_after_unit_conversion(self) -> None:
        result = compare_quantities(
            self.measurement("2", "M"),
            self.measurement("150", "CM"),
        )
        self.assertIs(result.relation, QuantityRelation.GREATER)
        self.assertEqual(result.right_value, Decimal("1.50"))

    def test_addition_rejects_incompatible_dimensions(self) -> None:
        with self.assertRaisesRegex(ValueError, "incompatible units"):
            add_quantities(
                self.measurement("2", "M"),
                self.measurement("3", "S"),
            )

    def test_ratio_rejects_zero_denominator(self) -> None:
        with self.assertRaises(ZeroDivisionError):
            ratio_quantities(self.measurement("6"), self.measurement("0"))

    def test_point_data_keeps_coordinate_frame_and_unit(self) -> None:
        point = parse_point(
            '{"frame":"MAP","coordinates":[3,4],"unit":"M"}'
        )
        self.assertEqual(point.frame, "MAP")
        self.assertEqual(point.unit, "M")
        self.assertEqual(point_distance_from_origin(point), Decimal("5"))

    def test_point_distance_does_not_compare_different_frames(self) -> None:
        # A point is explicitly tied to a frame; this API has no implicit
        # transformation between MAP and WORLD coordinate systems.
        map_point = parse_point(
            '{"frame":"MAP","coordinates":[3,4],"unit":"M"}'
        )
        world_point = parse_point(
            '{"frame":"WORLD","coordinates":[3,4],"unit":"M"}'
        )
        self.assertNotEqual(map_point.frame, world_point.frame)


if __name__ == "__main__":
    unittest.main()
