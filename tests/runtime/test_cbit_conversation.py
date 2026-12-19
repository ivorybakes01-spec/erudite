from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.semantic_core import EvidenceStance, PropositionAssessment
from eru.runtime.cbit_conversation import (
    find_explicit_causal_links,
    find_explicit_causal_paths,
    find_supported_temporal_cycles,
    find_matching_cbit_patterns,
    find_matching_cbits,
    format_cbit,
    parse_cbit_query_pattern,
    parse_cbit_tuple,
)
from eru.runtime.cbit_abduction import abduce_for_cbit
from eru.runtime.cbit_planning import parse_action_schema, parse_goal
from eru.runtime import interactive


class CBitConversationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.workspace_directory.cleanup)
        self.workspace_environment = patch.dict(
            os.environ,
            {
                "ERU_CBIT_WORKSPACE": str(
                    Path(self.workspace_directory.name) / "shell-workspace.json"
                )
            },
        )
        self.workspace_environment.start()
        self.addCleanup(self.workspace_environment.stop)

    def test_parser_reads_simple_and_extended_rulebook_tuples(self) -> None:
        simple = parse_cbit_tuple("(ALICE READ BOOK)")
        self.assertEqual((simple.subject, simple.predicate, simple.object),
                         ("ALICE", "READ", "BOOK"))

        contextual = parse_cbit_tuple('context="story 17" (ALICE READ BOOK)')
        self.assertEqual(contextual.context, "story 17")

        extended = parse_cbit_tuple(
            "(IMANI GIVE SCARF FOURTH=RECIPIENT:OREN MODIFIER=PAST)"
        )
        self.assertEqual(extended.extra_role, "RECIPIENT")
        self.assertEqual(extended.extra_value, "OREN")
        self.assertEqual(extended.modifier, "PAST")

    def test_frequency_and_prevalence_parse_round_trip_and_match_exactly(self) -> None:
        interface = DeveloperInterface()
        occasional = parse_cbit_tuple(
            "(DOG BARK NOTAPPLICABLEPARTCBIT MODIFIER=PAST FREQUENCY=SOMETIMES)"
        )
        mostly = parse_cbit_tuple("(BIRD CAN_FLY FLY PREVALENCE=MOSTLY)")
        interface.assert_cbit(occasional, source="fixture:frequency")
        interface.assert_cbit(mostly, source="fixture:prevalence")

        self.assertEqual(occasional.frequency.value, "SOMETIMES")
        self.assertEqual(mostly.prevalence.value, "MOSTLY")
        self.assertEqual(
            format_cbit(
                interface.workspace.reasoner.core,
                find_matching_cbits(interface, occasional)[0].proposition,
            ),
            "(DOG BARK NOTAPPLICABLEPARTCBIT MODIFIER=PAST FREQUENCY=SOMETIMES)",
        )
        self.assertEqual(len(find_matching_cbits(interface, occasional)), 1)
        self.assertEqual(
            find_matching_cbits(
                interface,
                parse_cbit_tuple(
                    "(DOG BARK NOTAPPLICABLEPARTCBIT FREQUENCY=OFTEN)"
                ),
            ),
            (),
        )
        self.assertEqual(len(find_matching_cbits(interface, mostly)), 1)

    def test_parser_reads_a_proposition_as_the_fourth_component(self) -> None:
        value = parse_cbit_tuple(
            'context="wildlife" '
            "(DOG SIMILAR WOLF "
            "FOURTH=SHARED_PROPOSITION:(DOG HAS_PROPERTY FUR))"
        )

        self.assertEqual((value.subject, value.predicate, value.object),
                         ("DOG", "SIMILAR", "WOLF"))
        self.assertEqual(value.extra_role, "SHARED_PROPOSITION")
        self.assertIsNone(value.extra_value)
        self.assertEqual(value.context, "wildlife")
        self.assertEqual(
            value.extra_proposition,
            ("DOG", "HAS_PROPERTY", "FUR"),
        )

    def test_parser_reads_typed_data_without_confusing_it_for_an_english_slot(self) -> None:
        value = parse_cbit_tuple(
            '(ROVER AT POSITION DATA=POINT:{"frame":"MAP","coordinates":[3,4],"unit":"M"})'
        )

        self.assertEqual((value.subject, value.predicate, value.object),
                         ("ROVER", "AT", "POSITION"))
        self.assertIsNotNone(value.data)
        self.assertEqual(value.data.kind, "POINT")
        self.assertEqual(
            value.data.value,
            '{"frame":"MAP","coordinates":["3","4"],"unit":"M"}',
        )

        equation = parse_cbit_tuple(
            '(EQUATION_1 HAS_VALUE FORMULA DATA=EQUATION:"2 * 2 = 4")'
        )
        self.assertEqual(equation.data.value, "2 * 2 = 4")
        self.assertEqual(
            parse_cbit_tuple(
                '(MATRIX_1 HAS_DATA MATRIX DATA=MATRIX:{"rows":[[1,2],[3,4]]})'
            ).data.kind,
            "MATRIX",
        )

    def test_parser_rejects_malformed_or_ambiguous_shape(self) -> None:
        for text in (
            "ALICE READ BOOK",
            "(alice READ BOOK)",
            "(ALICE READ BOOK UNKNOWN)",
            "(ALICE READ BOOK FOURTH=OBJECT:BOOK)",
            "(DOG SIMILAR WOLF FOURTH=SHARED_PROPOSITION:(DOG HAS_PROPERTY FUR MODIFIER=PAST))",
            "(ALICE READ BOOK MODIFIER=PAST MODIFIER=FUTURE)",
            "(ALICE READ BOOK FREQUENCY=RARELY FREQUENCY=OFTEN)",
            "(ALICE READ BOOK FREQUENCY=UNKNOWN)",
            "(ALICE READ BOOK PREVALENCE=UNKNOWN)",
            '(ALICE READ BOOK DATA=EQUATION:"__import__(\'os\')=0")',
            '(ALICE READ BOOK DATA=NUMBER:"not a number")',
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_cbit_tuple(text)

    def test_query_pattern_supports_one_missing_slot_and_exact_context(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple('context="story 17" (DOG IS_A ANIMAL)'),
            source="test",
        )

        pattern = parse_cbit_query_pattern(
            'context="story 17" (DOG IS_A ?)'
        )
        matches = find_matching_cbit_patterns(interface, pattern)
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].proposition.predicate, "IS_A")
        self.assertEqual(
            find_matching_cbit_patterns(
                interface, parse_cbit_query_pattern("(DOG IS_A ?)")
            ),
            (),
        )

    def test_query_pattern_accepts_multiple_wildcards_and_rejects_bad_input(self) -> None:
        for text in ("(? IS_A ?)", "(? ? ?)"):
            with self.subTest(text=text):
                pattern = parse_cbit_query_pattern(text)
                self.assertEqual(
                    (pattern.subject, pattern.predicate, pattern.object),
                    (None, None, None)
                    if text == "(? ? ?)"
                    else (None, "IS_A", None),
                )

        for text in (
            "DOG IS_A ?",
            "(DOG is_a ?)",
            "(DOG IS_A ANIMAL)",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_cbit_query_pattern(text)

    def test_observation_is_queryable_but_not_treated_as_truth(self) -> None:
        interface = DeveloperInterface()
        value = parse_cbit_tuple("(ALICE GLORP BOOK)")

        observation = interface.observe(value)
        records = find_matching_cbits(interface, value)

        self.assertEqual(observation.understanding.unknown_parts[0], "PREDICATE:GLORP")
        self.assertEqual(len(records), 1)
        self.assertIs(records[0].assessment, PropositionAssessment.UNKNOWN)
        self.assertEqual(records[0].evidence, ())

    def test_explicit_assertion_is_found_with_supporting_provenance(self) -> None:
        interface = DeveloperInterface()
        value = parse_cbit_tuple("(ALICE READ BOOK)")
        interface.assert_cbit(value, source="interactive:user-reported")

        records = find_matching_cbits(interface, value)

        self.assertEqual(len(records), 1)
        self.assertIs(records[0].assessment, PropositionAssessment.SUPPORTED)
        self.assertEqual(records[0].evidence[0].source, "interactive:user-reported")

    def test_unknown_query_does_not_create_a_proposition(self) -> None:
        interface = DeveloperInterface()
        value = parse_cbit_tuple("(ALICE READ BOOK)")

        self.assertEqual(find_matching_cbits(interface, value), ())
        self.assertEqual(interface.workspace.reasoner.core.propositions(), ())

    def test_tuple_shape_includes_optional_component_roles(self) -> None:
        interface = DeveloperInterface()
        with_role = parse_cbit_tuple(
            "(IMANI GIVE SCARF FOURTH=RECIPIENT:OREN MODIFIER=PAST)"
        )
        without_role = parse_cbit_tuple("(IMANI GIVE SCARF)")
        interface.assert_cbit(with_role, source="test")

        self.assertEqual(len(find_matching_cbits(interface, with_role)), 1)
        self.assertEqual(find_matching_cbits(interface, without_role), ())

    def test_nested_proposition_is_a_reference_not_automatic_evidence(self) -> None:
        interface = DeveloperInterface()
        value = parse_cbit_tuple(
            "(DOG SIMILAR WOLF "
            "FOURTH=SHARED_PROPOSITION:(DOG HAS_PROPERTY FUR))"
        )
        outer, _ = interface.assert_cbit(value, source="user similarity claim")

        nested_id = outer.fourth_component.value
        nested = interface.inspect(nested_id)
        self.assertIs(nested.assessment, PropositionAssessment.UNKNOWN)
        self.assertEqual(nested.evidence, ())
        matches = find_matching_cbits(interface, value)
        self.assertEqual(len(matches), 1)
        self.assertIs(matches[0].assessment, PropositionAssessment.SUPPORTED)

        interface.assert_cbit(
            parse_cbit_tuple("(DOG HAS_PROPERTY FUR)"),
            source="separate property report",
        )
        nested_after_support = interface.inspect(nested_id)
        self.assertIs(nested_after_support.assessment, PropositionAssessment.SUPPORTED)
        self.assertEqual(
            nested_after_support.evidence[0].source,
            "separate property report",
        )

    def test_exact_query_does_not_cross_context_boundaries(self) -> None:
        interface = DeveloperInterface()
        interface.assert_cbit(
            parse_cbit_tuple("context=story-a (ALICE READ BOOK)"),
            source="test",
        )

        self.assertEqual(
            len(find_matching_cbits(
                interface, parse_cbit_tuple("context=story-a (ALICE READ BOOK)")
            )),
            1,
        )
        self.assertEqual(
            find_matching_cbits(
                interface, parse_cbit_tuple("context=story-b (ALICE READ BOOK)")
            ),
            (),
        )
        self.assertEqual(
            find_matching_cbits(interface, parse_cbit_tuple("(ALICE READ BOOK)")),
            (),
        )

    def test_explicit_causal_lookup_is_direct_evidence_only_and_contextual(self) -> None:
        interface = DeveloperInterface()
        for value, source in (
            ("context=story-a (RAIN CAUSES FLOOD)", "witness:rain"),
            ("context=story-b (RAIN CAUSES FLOOD)", "witness:other-story"),
        ):
            interface.assert_cbit(parse_cbit_tuple(value), source=source)
        interface.observe(parse_cbit_tuple("context=story-a (WIND CAUSES DAMAGE)"))

        causes = find_explicit_causal_links(
            interface, "FLOOD", direction="causes", context="story-a"
        )
        effects = find_explicit_causal_links(
            interface, "RAIN", direction="effects", context="story-a"
        )
        missing_context = find_explicit_causal_links(
            interface, "FLOOD", direction="causes", context="story-c"
        )
        all_contexts_are_not_implicitly_merged = find_explicit_causal_links(
            interface, "FLOOD", direction="causes"
        )

        self.assertEqual(len(causes), 1)
        self.assertEqual(len(effects), 1)
        self.assertEqual(causes[0].evidence[0].source, "witness:rain")
        self.assertEqual(missing_context, ())
        self.assertEqual(all_contexts_are_not_implicitly_merged, ())

    def test_causal_lookup_omits_inferred_and_unsupported_links(self) -> None:
        interface = DeveloperInterface()
        observed = interface.observe(
            parse_cbit_tuple("(RAIN CAUSES FLOOD)")
        ).cbit
        self.assertEqual(
            find_explicit_causal_links(interface, "FLOOD", direction="causes"),
            (),
        )
        premise, _ = interface.assert_cbit(
            parse_cbit_tuple("(RAIN WET GROUND)"),
            source="test-premise",
        )
        interface.workspace.reasoner.core.create_derivation(
            observed.id, "test-rule", (premise.id,), confidence=1.0
        )
        self.assertEqual(
            find_explicit_causal_links(interface, "FLOOD", direction="causes"),
            (),
        )

    def test_explicit_causal_paths_chain_only_supported_links_in_one_context(self) -> None:
        interface = DeveloperInterface()
        for value in (
            'context="storm" (RAIN CAUSES FLOOD)',
            'context="storm" (FLOOD CAUSES DAMAGE)',
            'context="other" (RAIN CAUSES DAMAGE)',
        ):
            interface.assert_cbit(parse_cbit_tuple(value), source="witness")
        interface.assert_cbit(
            parse_cbit_tuple('context="storm" (WIND CAUSES DAMAGE)'),
            source="witness",
        )
        interface.add_evidence(
            find_matching_cbits(
                interface,
                parse_cbit_tuple('context="storm" (WIND CAUSES DAMAGE)'),
            )[0].proposition.id,
            EvidenceStance.CHALLENGES,
            "counterevidence",
            1.0,
        )

        result = find_explicit_causal_paths(
            interface,
            "RAIN",
            "DAMAGE",
            context="storm",
        )

        self.assertEqual(len(result.paths), 1)
        self.assertFalse(result.truncated)
        self.assertEqual(
            [
                (record.proposition.subject, record.proposition.object)
                for record in result.paths[0]
            ],
            [
                (
                    interface.workspace.reasoner.entity("RAIN").id,
                    interface.workspace.reasoner.entity("FLOOD").id,
                ),
                (
                    interface.workspace.reasoner.entity("FLOOD").id,
                    interface.workspace.reasoner.entity("DAMAGE").id,
                ),
            ],
        )

    def test_explicit_causal_path_search_is_bounded_and_avoids_cycles(self) -> None:
        interface = DeveloperInterface()
        for value in (
            "(A CAUSES B)",
            "(B CAUSES A)",
            "(B CAUSES C)",
            "(A CAUSES C)",
        ):
            interface.assert_cbit(parse_cbit_tuple(value), source="witness")

        too_shallow = find_explicit_causal_paths(
            interface,
            "A",
            "C",
            max_depth=1,
        )
        bounded = find_explicit_causal_paths(
            interface,
            "A",
            "C",
            max_paths=1,
        )

        self.assertEqual(len(too_shallow.paths), 1)
        self.assertEqual(len(too_shallow.paths[0]), 1)
        self.assertEqual(len(bounded.paths), 1)
        self.assertTrue(bounded.truncated)

    def test_temporal_cycle_search_keeps_contexts_separate_and_ignores_conflicts(self) -> None:
        interface = DeveloperInterface()
        for value in (
            'context="one" (A BEFORE B)',
            'context="one" (B BEFORE A)',
            'context="two" (C BEFORE D)',
            'context="two" (D BEFORE C)',
        ):
            interface.assert_cbit(parse_cbit_tuple(value), source="witness")
        disputed = find_matching_cbits(
            interface,
            parse_cbit_tuple('context="two" (D BEFORE C)'),
        )[0]
        interface.add_evidence(
            disputed.proposition.id,
            EvidenceStance.CHALLENGES,
            "counterevidence",
            1.0,
        )

        all_contexts = find_supported_temporal_cycles(
            interface,
            all_contexts=True,
        )
        first_context = find_supported_temporal_cycles(interface, context="one")
        second_context = find_supported_temporal_cycles(interface, context="two")

        self.assertEqual(len(all_contexts.cycles), 1)
        self.assertEqual(
            {record.proposition.context for record in all_contexts.cycles[0]},
            {"one"},
        )
        self.assertEqual(len(first_context.cycles), 1)
        self.assertEqual(second_context.cycles, ())
        self.assertFalse(all_contexts.truncated)

    def test_temporal_cycle_search_reports_depth_limit(self) -> None:
        interface = DeveloperInterface()
        for value in (
            "(A BEFORE B)",
            "(B BEFORE C)",
            "(C BEFORE A)",
        ):
            interface.assert_cbit(parse_cbit_tuple(value), source="witness")

        search = find_supported_temporal_cycles(interface, max_depth=2)

        self.assertEqual(search.cycles, ())
        self.assertTrue(search.truncated)

    def test_interactive_shell_routes_direct_cbit_actions_to_workspace(self) -> None:
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as directory:
            missing_dataset = Path(directory) / "missing.json.gz"
            snapshot_path = Path(directory) / "workspace.json"
            commands = [
                "askcbit (ALICE GLORP BOOK)",
                "observecbit (ALICE GLORP BOOK)",
                "askcbit (ALICE GLORP BOOK)",
                "assertcbit (ALICE READ BOOK)",
                "askcbit (ALICE READ BOOK)",
                f"cbitsave {snapshot_path}",
                f"cbitload {snapshot_path}",
                "askcbit (ALICE READ BOOK)",
                "quit",
            ]
            with (
                patch.object(interactive, "_NATIVE_DATASET", missing_dataset),
                patch("builtins.input", side_effect=commands),
                redirect_stdout(output),
            ):
                interactive.main()

        text = output.getvalue()
        self.assertIn("UNKNOWN: no exact matching CBIT", text)
        self.assertIn("Observed (ALICE GLORP BOOK)", text)
        self.assertIn("(ALICE GLORP BOOK) [UNKNOWN]", text)
        self.assertIn("Recorded user-reported support", text)
        self.assertIn("(ALICE READ BOOK) [SUPPORTED]", text)
        self.assertIn(f"Saved canonical CBIT workspace to {snapshot_path}", text)
        self.assertIn(f"Replaced canonical CBIT workspace from {snapshot_path}", text)

    def test_interactive_temporal_inference_respects_context_and_not_causation(self) -> None:
        output = io.StringIO()
        commands = [
            "assertcbit context=story-a (EVENT_A BEFORE EVENT_B)",
            "assertcbit context=story-a (EVENT_B BEFORE EVENT_C)",
            "assertcbit context=story-b (EVENT_B BEFORE EVENT_C)",
            "infercbit before",
            "askcbit context=story-a (EVENT_A BEFORE EVENT_C)",
            "askcbit context=story-b (EVENT_A BEFORE EVENT_C)",
            "askcbit context=story-a (EVENT_A CAUSES EVENT_C)",
            "quit",
        ]
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(
                    interactive, "_NATIVE_DATASET", Path(directory) / "missing.json.gz"
                ),
                patch("builtins.input", side_effect=commands),
                redirect_stdout(output),
            ):
                interactive.main()

        text = output.getvalue()
        self.assertIn("(EVENT_A BEFORE EVENT_C) [context=story-a] [INFERRED", text)
        self.assertIn("(EVENT_A BEFORE EVENT_C) [INFERRED]", text)
        self.assertIn("UNKNOWN: no exact matching CBIT", text)
        self.assertIn("rule=temporal precedence transitivity", text)

    def test_interactive_causal_lookup_reports_explicit_links_without_chaining(self) -> None:
        output = io.StringIO()
        commands = [
            "assertcbit context=story-a (RAIN CAUSES FLOOD)",
            "assertcbit context=story-a (FLOOD CAUSES DAMAGE)",
            "causes context=story-a DAMAGE",
            "effects context=story-a RAIN",
            "causes context=story-b DAMAGE",
            "quit",
        ]
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(
                    interactive, "_NATIVE_DATASET", Path(directory) / "missing.json.gz"
                ),
                patch("builtins.input", side_effect=commands),
                redirect_stdout(output),
            ):
                interactive.main()

        text = output.getvalue()
        self.assertIn("(FLOOD CAUSES DAMAGE) [SUPPORTED] [context=story-a]", text)
        self.assertIn("(RAIN CAUSES FLOOD) [SUPPORTED] [context=story-a]", text)
        self.assertIn("UNKNOWN: no explicitly supported CAUSES link found", text)
        self.assertNotIn("(RAIN CAUSES DAMAGE)", text)

    def test_interactive_abduction_creates_candidate_hypothesis_only(self) -> None:
        output = io.StringIO()
        commands = [
            "assertcbit context=storm-7 (RAIN CAUSES FLOOD)",
            "causalrule rain-flood (?RAIN HAS_PROPERTY HEAVY) => (?RAIN CAUSES FLOOD)",
            "abducecbit context=storm-7 (RAIN CAUSES FLOOD)",
            "askcbit context=storm-7 (RAIN HAS_PROPERTY HEAVY)",
            "quit",
        ]
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(
                    interactive, "_NATIVE_DATASET", Path(directory) / "missing.json.gz"
                ),
                patch("builtins.input", side_effect=commands),
                redirect_stdout(output),
            ):
                interactive.main()

        text = output.getvalue()
        self.assertIn("Registered defeasible explanation rule", text)
        self.assertIn("Candidate explanation", text)
        self.assertIn("(RAIN HAS_PROPERTY HEAVY) [missing]", text)
        self.assertIn("This is a hypothesis only", text)
        self.assertIn("UNKNOWN: no exact matching CBIT", text)

    def test_abduction_rejects_unknown_effect_target(self) -> None:
        interface = DeveloperInterface()
        with self.assertRaisesRegex(ValueError, "directly supported"):
            abduce_for_cbit(interface, "(RAIN CAUSES FLOOD)")

    def test_interactive_induction_reports_recurring_pattern_as_hypothesis(self) -> None:
        output = io.StringIO()
        commands = [
            "assertcbit (MIRA HAS_PROPERTY BRIGHT)",
            "assertcbit (NOOR HAS_PROPERTY BRIGHT)",
            "induce HAS_PROPERTY",
            "askcbit (KAI HAS_PROPERTY BRIGHT)",
            "quit",
        ]
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(
                    interactive, "_NATIVE_DATASET", Path(directory) / "missing.json.gz"
                ),
                patch("builtins.input", side_effect=commands),
                redirect_stdout(output),
            ):
                interactive.main()

        text = output.getvalue()
        self.assertIn("(?SUBJECT HAS_PROPERTY BRIGHT)", text)
        self.assertIn("[CANDIDATE; 2 examples; varying role=SUBJECT]", text)
        self.assertIn("no exact matching CBIT is stored", text)

    def test_interactive_planning_proposes_steps_without_asserting_effects(self) -> None:
        output = io.StringIO()
        commands = [
            "assertcbit context=quest-1 (MIRA HAS_KEY IRON_KEY)",
            "action unlock (?PERSON HAS_KEY IRON_KEY) => (?PERSON DOOR_OPEN GATE)",
            "action enter (?PERSON DOOR_OPEN GATE) => (?PERSON IN ROOM)",
            "plan context=quest-1 (MIRA IN ROOM)",
            "askcbit context=quest-1 (MIRA IN ROOM)",
            "quit",
        ]
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(
                    interactive, "_NATIVE_DATASET", Path(directory) / "missing.json.gz"
                ),
                patch("builtins.input", side_effect=commands),
                redirect_stdout(output),
            ):
                interactive.main()

        text = output.getvalue()
        self.assertIn("1. unlock [?PERSON=MIRA]", text)
        self.assertIn("2. enter [?PERSON=MIRA]", text)
        self.assertIn("would add (MIRA DOOR_OPEN GATE)", text)
        self.assertIn("no exact matching CBIT is stored", text)

    def test_action_and_goal_parsers_preserve_role_and_context(self) -> None:
        action = parse_action_schema(
            "deliver (?PERSON HAS_KEY ?KEY) AND "
            "(?PERSON KNOWS ?DESTINATION) => "
            "(?PERSON DELIVERS ?KEY FOURTH=RECIPIENT:?DESTINATION) "
            "DELETE (?PERSON HAS_KEY ?KEY)"
        )
        self.assertEqual(len(action.preconditions), 2)
        self.assertEqual(len(action.effects), 1)
        self.assertEqual(len(action.delete_effects), 1)
        self.assertIn("DESTINATION", action.preconditions[1].variables)
        self.assertIn("RECIPIENT", dict(action.effects[0].arguments))
        multi_effect = parse_action_schema(
            "open COST=2.5 (?PERSON HAS_KEY KEY) => "
            "(?PERSON DOOR_OPEN GATE) AND (?PERSON IN ROOM) "
            "DELETE (?PERSON HAS_KEY KEY) AND (?PERSON DOOR_CLOSED GATE)"
        )
        self.assertEqual(len(multi_effect.effects), 2)
        self.assertEqual(len(multi_effect.delete_effects), 2)
        self.assertEqual(multi_effect.cost, 2.5)
        for malformed in (
            "open COST=wat (?PERSON HAS_KEY KEY) => (?PERSON DOOR_OPEN GATE)",
            "open COST=-1 (?PERSON HAS_KEY KEY) => (?PERSON DOOR_OPEN GATE)",
            "open (?PERSON HAS_KEY KEY) => (?PERSON DOOR_OPEN GATE) DELETE",
            "open (?PERSON HAS_KEY KEY) => (?PERSON DOOR_OPEN GATE) DELETE AND "
            "(?PERSON HAS_KEY KEY)",
            "open (?PERSON HAS_KEY KEY) => (?PERSON DOOR_OPEN GATE) AND",
        ):
            with self.subTest(malformed=malformed), self.assertRaises(ValueError):
                parse_action_schema(malformed)
        goal, context = parse_goal('context="story 17" (MIRA IN ROOM)')
        self.assertEqual(context, "story 17")
        self.assertEqual(goal.predicate, "IN")

        qualified_action = parse_action_schema(
            "fly (?BIRD CAN_FLY FLY FREQUENCY=OFTEN "
            "PREVALENCE=MOSTLY) => (?BIRD MIGRATE SOUTH)"
        )
        self.assertIn("FREQUENCY", dict(qualified_action.preconditions[0].arguments))
        self.assertIn("PREVALENCE", dict(qualified_action.preconditions[0].arguments))
        qualified_goal, _ = parse_goal(
            "(BIRD CAN_FLY FLY MODIFIER=PAST "
            "FREQUENCY=OFTEN PREVALENCE=MOSTLY)"
        )
        self.assertEqual(
            dict(qualified_goal.arguments)["FREQUENCY"],
            "OFTEN",
        )
        self.assertEqual(
            dict(qualified_goal.arguments)["PREVALENCE"],
            "MOSTLY",
        )

    def test_plan_command_displays_add_and_delete_effects(self) -> None:
        output = io.StringIO()
        commands = [
            "assertcbit context=quest-1 (MIRA HAS_KEY IRON_KEY)",
            "action unlock (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON DOOR_OPEN GATE) DELETE (?PERSON HAS_KEY IRON_KEY)",
            "plan context=quest-1 (MIRA DOOR_OPEN GATE)",
            "quit",
        ]
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(
                    interactive, "_NATIVE_DATASET", Path(directory) / "missing.json.gz"
                ),
                patch("builtins.input", side_effect=commands),
                redirect_stdout(output),
            ):
                interactive.main()

        text = output.getvalue()
        self.assertIn("would add (MIRA DOOR_OPEN GATE)", text)
        self.assertIn("would remove (MIRA HAS_KEY IRON_KEY)", text)
        self.assertIn("total cost 1", text)

    def test_plan_command_enforces_total_cost_budget(self) -> None:
        output = io.StringIO()
        commands = [
            "assertcbit context=quest-1 (MIRA HAS_KEY IRON_KEY)",
            "action unlock COST=2 (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON DOOR_OPEN GATE)",
            "plan max-cost=1 context=quest-1 (MIRA DOOR_OPEN GATE)",
            "quit",
        ]
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(
                    interactive, "_NATIVE_DATASET", Path(directory) / "missing.json.gz"
                ),
                patch("builtins.input", side_effect=commands),
                redirect_stdout(output),
            ):
                interactive.main()

        text = output.getvalue()
        self.assertIn("max-cost=1", text)
        self.assertIn("reason=max_cost", text)

    def test_plan_command_accepts_conjunctive_goals(self) -> None:
        output = io.StringIO()
        commands = [
            "assertcbit context=quest-1 (MIRA HAS_KEY IRON_KEY)",
            "action open-gate (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON DOOR_OPEN GATE)",
            "action prepare-lantern (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON HAS LANTERN)",
            "plan context=quest-1 (MIRA DOOR_OPEN GATE) AND (MIRA HAS LANTERN)",
            "quit",
        ]
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(
                    interactive, "_NATIVE_DATASET", Path(directory) / "missing.json.gz"
                ),
                patch("builtins.input", side_effect=commands),
                redirect_stdout(output),
            ):
                interactive.main()

        text = output.getvalue()
        self.assertIn(
            "(MIRA DOOR_OPEN GATE) AND (MIRA HAS LANTERN)",
            text,
        )
        self.assertIn("1. open-gate", text)
        self.assertIn("2. prepare-lantern", text)

    def test_plan_command_displays_ranked_alternatives(self) -> None:
        output = io.StringIO()
        commands = [
            "assertcbit context=quest-1 (MIRA HAS_KEY IRON_KEY)",
            "action direct COST=3 (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON AT DESTINATION)",
            "action prepare COST=0.5 (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON IS_READY TRUE)",
            "action finish COST=0.5 (?PERSON IS_READY TRUE) => "
            "(?PERSON AT DESTINATION) DELETE (?PERSON IS_READY TRUE)",
            "plan max-plans=2 context=quest-1 (MIRA AT DESTINATION)",
            "quit",
        ]
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(
                    interactive, "_NATIVE_DATASET", Path(directory) / "missing.json.gz"
                ),
                patch("builtins.input", side_effect=commands),
                redirect_stdout(output),
            ):
                interactive.main()

        text = output.getvalue()
        self.assertIn("Plan 1 (total cost 1)", text)
        self.assertIn("Alternative 2 (total cost 3)", text)
        self.assertIn("1. direct [?PERSON=MIRA]", text)

    def test_plan_command_accepts_depth_and_state_limits(self) -> None:
        output = io.StringIO()
        commands = [
            "assertcbit context=quest-1 (MIRA HAS_KEY IRON_KEY)",
            "action unlock (?PERSON HAS_KEY IRON_KEY) => "
            "(?PERSON DOOR_OPEN GATE)",
            "action enter (?PERSON DOOR_OPEN GATE) => (?PERSON IN ROOM)",
            "plan max-depth=1 context=quest-1 (MIRA IN ROOM)",
            "plan max-states=1 context=quest-1 (MIRA IN ROOM)",
            "quit",
        ]
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(
                    interactive, "_NATIVE_DATASET", Path(directory) / "missing.json.gz"
                ),
                patch("builtins.input", side_effect=commands),
                redirect_stdout(output),
            ):
                interactive.main()

        text = output.getvalue()
        self.assertIn("max-depth=1; max-states=2000", text)
        self.assertIn("reason=max_depth", text)
        self.assertIn("max-depth=8; max-states=1", text)
        self.assertIn("reason=max_states", text)

    def test_plan_command_rejects_invalid_search_limits(self) -> None:
        output = io.StringIO()
        commands = [
            "plan max-depth=-1 (MIRA IN ROOM)",
            "plan max-depth=bad (MIRA IN ROOM)",
            "plan max-states=0 (MIRA IN ROOM)",
            "plan max-states=1.5 (MIRA IN ROOM)",
            "quit",
        ]
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(
                    interactive, "_NATIVE_DATASET", Path(directory) / "missing.json.gz"
                ),
                patch("builtins.input", side_effect=commands),
                redirect_stdout(output),
            ):
                interactive.main()

        text = output.getvalue()
        self.assertIn("maximum plan depth must be non-negative", text)
        self.assertIn("maximum plan depth must be a non-negative integer", text)
        self.assertIn("maximum searched states must be at least one", text)
        self.assertIn("maximum searched states must be a positive integer", text)


if __name__ == "__main__":
    unittest.main()
