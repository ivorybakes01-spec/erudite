from __future__ import annotations

import hashlib
import io
import json
import tempfile
import contextlib
import unittest
from pathlib import Path

from eru.runtime.cbit_conversation import parse_cbit_tuple

from eru.dev.cbit_builder import (
    CandidateEnvelope,
    CandidateFrame,
    FrameConnection,
    GuidedCBitBuilder,
    LINK_DESCRIPTIONS,
    LINK_ROLES,
    ROLE_DESCRIPTIONS,
    PredicateSpec,
    READBACK_VERBS,
    _predicate_specs,
    build_cbit,
    load_jsonl,
    main,
    save_jsonl,
)


class CBitBuilderTests(unittest.TestCase):
    def setUp(self):
        self.specs = {item.name: item for item in _predicate_specs()}

    def test_build_uses_existing_parser_and_preserves_qualifiers(self):
        text, readback = build_cbit(
            "Avery", self.specs["GIVE"], "scarf",
            fourth_role="RECIPIENT", fourth_value="Oren",
            modifier="PAST",
        )
        self.assertEqual(
            text,
            "(AVERY GIVE SCARF FOURTH=RECIPIENT:OREN MODIFIER=PAST)",
        )
        self.assertIn("recipient", readback.lower())
        _, simple_readback = build_cbit("Avery", self.specs["READ"], "Book")
        self.assertEqual(simple_readback, "AVERY reads BOOK.")
        bark, _ = build_cbit("Dog", self.specs["BARK"], "NONE", modifier="PAST", frequency="OFTEN")
        self.assertEqual(bark, "(DOG BARK NOTAPPLICABLEPARTCBIT MODIFIER=PAST FREQUENCY=OFTEN)")
        fly, _ = build_cbit("Bird", self.specs["FLY"], "South", fourth_role="SEASON",
                            fourth_value="Winter", modifier="PAST",
                            frequency="SOMETIMES", prevalence="MOSTLY")
        self.assertEqual(fly, "(BIRD FLY SOUTH FOURTH=SEASON:WINTER MODIFIER=PAST FREQUENCY=SOMETIMES PREVALENCE=MOSTLY)")

    def test_invalid_menu_choice_is_rejected_and_reprompted(self):
        answers = iter(["0", "2"])
        output = []
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=output.append)
        self.assertEqual(builder._choose("Options:", ("FIRST", "SECOND")), "SECOND")
        self.assertTrue(any("Invalid menu choice" in line for line in output))

    def test_invalid_entity_label_is_rejected_and_reprompted(self):
        answers = iter(["!!!", "A", "y"])
        output = []
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=output.append)
        self.assertEqual(builder._entity("Entity:"), "A")
        self.assertEqual(builder.entities, {"A": "A"})
        self.assertTrue(any("Invalid entity label" in line for line in output))

    def test_direct_cause_and_before_predicates_are_distinct_from_frame_links(self):
        cause, cause_readback = build_cbit("RAIN", self.specs["CAUSES"], "FLOOD")
        before, before_readback = build_cbit("EVENT_A", self.specs["BEFORE"], "EVENT_B")
        self.assertEqual(cause, "(RAIN CAUSES FLOOD)")
        self.assertIn("causes", cause_readback)
        self.assertEqual(before, "(EVENT_A BEFORE EVENT_B)")
        self.assertIn("occurs before", before_readback)
        self.assertIn("CAUSE", LINK_ROLES)
        self.assertIn("BEFORE", LINK_ROLES)

    def test_every_link_and_predicate_role_has_a_reviewed_description(self):
        self.assertEqual(set(LINK_ROLES), set(LINK_DESCRIPTIONS))
        roles = {role for spec in self.specs.values() for role in spec.roles}
        self.assertEqual(roles, set(ROLE_DESCRIPTIONS))

    def test_every_qualifier_has_a_plain_explanation(self):
        self.assertEqual(set(MODIFIERS), set(MODIFIER_DESCRIPTIONS))
        self.assertEqual(set(FREQUENCIES), set(FREQUENCY_DESCRIPTIONS))
        self.assertEqual(set(PREVALENCES), set(PREVALENCE_DESCRIPTIONS))

    def test_every_predicate_has_a_deterministic_readback_template(self):
        self.assertEqual(set(self.specs) - {"CONDITIONAL"}, set(READBACK_VERBS))

    def test_every_catalogue_example_passes_parser_and_candidate_validation(self):
        for spec in _predicate_specs():
            with self.subTest(predicate=spec.name):
                parsed = parse_cbit_tuple(spec.example)
                self.assertEqual(parsed.predicate, spec.name)
                if spec.name != "CONDITIONAL":
                    CandidateEnvelope("id", spec.example,
                        (CandidateFrame("FRAME 1", spec.example, spec.description),), (), ())

    def test_but_is_not_mislabeled_as_coordination(self):
        self.assertNotIn("BUT", LINK_ROLES)
        self.assertIn("COORDINATION", LINK_ROLES)

    def test_unreviewed_predicate_is_not_in_catalogue(self):
        self.assertNotIn("INVENTED_PREDICATE", self.specs)
        self.assertIn("COLOR", self.specs)  # documented property example
        self.assertNotIn("MOVE", self.specs)  # only reviewed example requires unsupported MODALITY



    def test_unreviewed_predicate_spec_cannot_bypass_catalogue(self):
        invented = PredicateSpec("INVENTED", "Invented meaning", "(A INVENTED B)")
        with self.assertRaisesRegex(ValueError, "reviewed catalogue"):
            build_cbit("A", invented, "B")

    def test_placeholder_cannot_be_fourth_component_value(self):
        with self.assertRaisesRegex(ValueError, "cannot be a fourth-component value"):
            build_cbit("A", self.specs["GIVE"], "ITEM",
                       fourth_role="RECIPIENT", fourth_value="NOTAPPLICABLEPARTCBIT")

    def test_invalid_predicate_specific_role_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "not an allowed role"):
            build_cbit("A", self.specs["READ"], "B",
                       fourth_role="RECIPIENT", fourth_value="C")

    def test_conditional_builder_requires_if_operator_form(self):
        with self.assertRaisesRegex(ValueError, "reviewed IF operator frame"):
            build_cbit("RAIN", self.specs["CONDITIONAL"], "WET")

    def test_no_object_marker_is_limited_to_reviewed_intransitive_forms(self):
        text, readback = build_cbit("Ferry", self.specs["ARRIVE"], "NONE")
        self.assertEqual(text, "(FERRY ARRIVE NOTAPPLICABLEPARTCBIT)")
        self.assertIn("no object", readback)
        with self.assertRaisesRegex(ValueError, "no reviewed intransitive"):
            build_cbit("Avery", self.specs["READ"], "NONE")

    def test_no_object_marker_cannot_be_subject(self):
        with self.assertRaisesRegex(ValueError, "cannot be a subject"):
            build_cbit("NOTAPPLICABLEPARTCBIT", self.specs["READ"], "BOOK")

    def test_simple_explicit_negation_uses_reviewed_modifier(self):
        cbit, readback = build_cbit("Avery", self.specs["READ"], "Book", modifier="NEGATED")
        self.assertEqual(cbit, "(AVERY READ BOOK MODIFIER=NEGATED)")
        self.assertIn("explicitly NEGATED", readback)
        self.assertNotIn("Qualifiers: NEGATED", readback)


    def test_modifier_is_only_available_for_reviewed_predicate_examples(self):
        with self.assertRaisesRegex(ValueError, "modifier is not reviewed for READ"):
            build_cbit("A", self.specs["READ"], "BOOK", modifier="PAST")
        ferry, _ = build_cbit("FERRY", self.specs["ARRIVE"], "NONE", modifier="FUTURE")
        self.assertEqual(ferry, "(FERRY ARRIVE NOTAPPLICABLEPARTCBIT MODIFIER=FUTURE)")

    def test_negation_cannot_be_combined_with_frequency_or_prevalence(self):
        with self.assertRaisesRegex(ValueError, "NEGATED cannot be combined"):
            build_cbit("DOG", self.specs["BARK"], "NONE", modifier="NEGATED", frequency="OFTEN")
        with self.assertRaisesRegex(ValueError, "FREQUENCY=NEVER conflicts"):
            build_cbit("BIRD", self.specs["FLY"], "SOUTH", fourth_role="SEASON",
                       fourth_value="WINTER", frequency="NEVER", prevalence="MOSTLY")

    def test_invalid_modifier_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "modifier is not reviewed for READ"):
            build_cbit("A", self.specs["READ"], "B", modifier="MAYBE")

    def test_qualifiers_are_not_offered_for_unreviewed_predicates(self):
        with self.assertRaisesRegex(ValueError, "frequency is not reviewed for READ"):
            build_cbit("A", self.specs["READ"], "B", frequency="OFTEN")
        with self.assertRaisesRegex(ValueError, "prevalence is not reviewed for BARK"):
            build_cbit("DOG", self.specs["BARK"], "NONE", prevalence="MOSTLY")

    def test_invalid_frequency_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "frequency is not reviewed for BARK"):
            build_cbit("A", self.specs["BARK"], "NONE", frequency="SOMETIMES_NEVER")

    def test_candidate_envelope_rejects_unknown_connection_endpoint(self):
        frame = CandidateFrame("FRAME 1", "(A READ B)", "A reads B")
        with self.assertRaisesRegex(ValueError, "endpoints"):
            CandidateEnvelope("id", "A reads B", (frame,),
                              (FrameConnection("FRAME 1", "CAUSE", "FRAME 2"),), ())

    def test_link_readback_preserves_direction_and_noncausal_coordination(self):
        frames = (
            CandidateFrame("FRAME 1", "(A READ B)", "A reads B"),
            CandidateFrame("FRAME 2", "(C READ D)", "C reads D"),
        )
        readback = GuidedCBitBuilder._connection_readback(
            FrameConnection("FRAME 1", "COORDINATION", "FRAME 2"), frames
        )
        self.assertIn("clause order: FRAME 1, then FRAME 2", readback)
        self.assertIn("not a causal claim", readback)
        self.assertIn("A reads B", readback)
        self.assertIn("C reads D", readback)
        cause = GuidedCBitBuilder._connection_readback(
            FrameConnection("FRAME 1", "CAUSE", "FRAME 2"), frames
        )
        self.assertIn("FRAME 1 is the cause and FRAME 2 is the effect", cause)

    def test_content_link_requires_reviewed_telling_predicate(self):
        tell = CandidateFrame("FRAME 1", "(JOHN TELL MARY MODIFIER=PAST)", "John tells Mary")
        leave = CandidateFrame("FRAME 2", "(MARY LEAVE NOTAPPLICABLEPARTCBIT MODIFIER=PAST)", "Mary leaves")
        envelope = CandidateEnvelope("id", "John told Mary that she left", (tell, leave),
            (FrameConnection("FRAME 1", "CONTENT", "FRAME 2"),), ())
        self.assertEqual(envelope.connections[0].role, "CONTENT")
        unrelated = CandidateFrame("FRAME 1", "(JOHN READ BOOK)", "John reads book")
        with self.assertRaisesRegex(ValueError, "speech or thought predicate"):
            CandidateEnvelope("id", "John reads a book about Mary leaving", (unrelated, leave),
                (FrameConnection("FRAME 1", "CONTENT", "FRAME 2"),), ())

    def test_relative_link_targets_exact_participant(self):
        main = CandidateFrame("FRAME 1", "(MARA SEE BIRD MODIFIER=PAST)", "Mara sees bird")
        relative = CandidateFrame("FRAME 2", "(BIRD CHASE FISH MODIFIER=PAST)", "Bird chases fish")
        envelope = CandidateEnvelope("id", "Mara sees the bird that chases fish", (main, relative),
            (FrameConnection("FRAME 2", "RELATIVE", "FRAME 1", target_argument="OBJECT"),), ())
        self.assertEqual(envelope.connections[0].role, "RELATIVE")

    def test_time_link_accepts_time_frame_to_whole_event(self):
        event = CandidateFrame("FRAME 1", "(FERRY ARRIVE NOTAPPLICABLEPARTCBIT MODIFIER=FUTURE)", "Ferry arrives")
        time = CandidateFrame("FRAME 2", "(FERRY TIME BEFORE_NOON)", "Ferry time is before noon")
        envelope = CandidateEnvelope("id", "Ferry will arrive before noon", (event, time),
            (FrameConnection("FRAME 2", "TIME", "FRAME 1"),), ())
        self.assertEqual(envelope.connections[0].role, "TIME")

    def test_relation_of_accepts_reviewed_relation_frame(self):
        depiction = CandidateFrame("FRAME 1", "(MAP DEPICTS RAVINE)", "Map depicts ravine")
        location = CandidateFrame("FRAME 2", "(MAP AT SHELF)", "Map is at shelf")
        envelope = CandidateEnvelope("id", "Map depicts ravine and is at shelf", (depiction, location),
            (FrameConnection("FRAME 2", "RELATION_OF", "FRAME 1", target_argument="SUBJECT"),), ())
        self.assertEqual(envelope.connections[0].role, "RELATION_OF")

    def test_cause_and_before_accept_two_reviewed_event_frames(self):
        earlier = CandidateFrame("FRAME 1", "(FOX RUN NOTAPPLICABLEPARTCBIT MODIFIER=PAST)", "Fox runs")
        later = CandidateFrame("FRAME 2", "(MARY LEAVE NOTAPPLICABLEPARTCBIT MODIFIER=PAST)", "Mary leaves")
        for role in ("CAUSE", "BEFORE"):
            envelope = CandidateEnvelope("id", "Fox runs before Mary leaves", (earlier, later),
                (FrameConnection("FRAME 1", role, "FRAME 2"),), ())
            self.assertEqual(envelope.connections[0].role, role)

    def test_coordination_is_not_rewritten_as_cause(self):
        a = CandidateFrame("FRAME 1", "(A READ B)", "A reads B")
        b = CandidateFrame("FRAME 2", "(C READ D)", "C reads D")
        envelope = CandidateEnvelope("id", "A reads B and C reads D", (a, b),
            (FrameConnection("FRAME 1", "COORDINATION", "FRAME 2"),), ())
        self.assertEqual(envelope.connections[0].role, "COORDINATION")
        self.assertNotEqual(envelope.connections[0].role, "CAUSE")

    def test_property_connection_preserves_exact_target_argument(self):
        a = CandidateFrame("FRAME 1", "(MARA READ COMPASS)", "Mara reads compass")
        b = CandidateFrame("FRAME 2", "(COMPASS SIZE SMALL)", "Compass has size small")
        envelope = CandidateEnvelope("id", "Mara cleans a small compass", (a, b),
            (FrameConnection("FRAME 2", "PROPERTY_OF", "FRAME 1",
                             target_argument="OBJECT"),), ())
        self.assertEqual(envelope.connections[0].target_argument, "OBJECT")

    def test_property_attachment_can_target_fourth_component_participant(self):
        transfer = CandidateFrame("FRAME 1", "(KIAN SEND FLAG FOURTH=RECIPIENT:ELIA MODIFIER=PAST)", "Kian sends flag to Elia")
        property_frame = CandidateFrame("FRAME 2", "(ELIA STATE READY)", "Elia is ready")
        envelope = CandidateEnvelope("id", "Kian sends Elia a ready flag", (transfer, property_frame),
            (FrameConnection("FRAME 2", "PROPERTY_OF", "FRAME 1", target_argument="FOURTH"),), ())
        self.assertEqual(envelope.connections[0].target_argument, "FOURTH")

    def test_property_attachment_requires_exact_participant_match(self):
        event = CandidateFrame("FRAME 1", "(MARA READ COMPASS)", "Mara reads compass")
        property_frame = CandidateFrame("FRAME 2", "(SHELL SIZE SMALL)", "Shell is small")
        with self.assertRaisesRegex(ValueError, "source subject must match"):
            CandidateEnvelope("id", "Mara reads compass with small shell", (event, property_frame),
                (FrameConnection("FRAME 2", "PROPERTY_OF", "FRAME 1", target_argument="OBJECT"),), ())

    def test_not_applicable_object_is_not_a_linkable_participant(self):
        event = CandidateFrame("FRAME 1", "(FOX RUN NOTAPPLICABLEPARTCBIT MODIFIER=PAST)", "Fox runs")
        property_frame = CandidateFrame("FRAME 2", "(FOX SIZE SMALL)", "Fox has size small")
        with self.assertRaisesRegex(ValueError, "target argument is not present"):
            CandidateEnvelope("id", "Fox runs and is small", (event, property_frame),
                (FrameConnection("FRAME 2", "PROPERTY_OF", "FRAME 1", target_argument="OBJECT"),), ())

    def test_property_attachment_requires_explicit_argument_endpoint(self):
        event = CandidateFrame("FRAME 1", "(MARA READ COMPASS)", "Mara reads compass")
        property_frame = CandidateFrame("FRAME 2", "(COMPASS SIZE SMALL)", "Compass is small")
        with self.assertRaisesRegex(ValueError, "must identify a participant endpoint"):
            CandidateEnvelope("id", "Mara reads a small compass", (event, property_frame),
                (FrameConnection("FRAME 2", "PROPERTY_OF", "FRAME 1"),), ())

    def test_frame_ids_must_be_consecutive(self):
        frame = CandidateFrame("FRAME 2", "(MARA READ COMPASS)", "Mara reads compass")
        with self.assertRaisesRegex(ValueError, "consecutive"):
            CandidateEnvelope("id", "Mara reads compass", (frame,), (), ())

    def test_builder_supports_more_than_four_linked_idea_frames(self):
        frames = tuple(
            CandidateFrame(f"FRAME {i}", f"(PERSON{i} READ BOOK{i})", f"Person {i} reads book {i}")
            for i in range(1, 6)
        )
        envelope = CandidateEnvelope("id", "Five people read five books", frames, (), ())
        self.assertEqual(len(envelope.frames), 5)

    def test_conditional_operator_must_use_reviewed_if_frame(self):
        invalid = CandidateFrame("FRAME 1", "(RAIN CONDITIONAL WET)", "Rain conditional wet")
        with self.assertRaisesRegex(ValueError, "reviewed IF operator frame"):
            CandidateEnvelope("id", "If rain then wet", (invalid,), (), ("unresolved",))

    def test_conditional_links_must_be_paired(self):
        operator = CandidateFrame("FRAME 1", "(IF CONDITIONAL NOTAPPLICABLEPARTCBIT)", "Conditional operator")
        antecedent = CandidateFrame("FRAME 2", "(FERRY ARRIVE NOTAPPLICABLEPARTCBIT)", "Ferry arrives")
        with self.assertRaisesRegex(ValueError, "requires exactly one CONDITION and one RESULT"):
            CandidateEnvelope("id", "If the ferry arrives, Niko will open the gate",
                (operator, antecedent),
                (FrameConnection("FRAME 1", "CONDITION", "FRAME 2"),), ())

    def test_cause_and_before_require_reviewed_event_frames(self):
        event = CandidateFrame("FRAME 1", "(A READ BOOK)", "A reads book")
        property_frame = CandidateFrame("FRAME 2", "(BOOK SIZE LARGE)", "Book is large")
        for role in ("CAUSE", "BEFORE"):
            with self.subTest(role=role):
                with self.assertRaisesRegex(ValueError, "reviewed event predicates"):
                    CandidateEnvelope("id", "A reads a large book", (event, property_frame),
                        (FrameConnection("FRAME 1", role, "FRAME 2"),), ())

    def test_property_of_requires_property_predicate(self):
        event = CandidateFrame("FRAME 1", "(SHELF READ BOOK)", "Shelf reads book")
        other = CandidateFrame("FRAME 2", "(BOOK AT SHELF)", "Book is at shelf")
        with self.assertRaisesRegex(ValueError, "reviewed property predicate"):
            CandidateEnvelope("id", "Shelf reads book", (event, other),
                (FrameConnection("FRAME 1", "PROPERTY_OF", "FRAME 2", target_argument="OBJECT"),), ())

    def test_time_link_requires_a_time_frame(self):
        event = CandidateFrame("FRAME 1", "(A READ BOOK)", "A reads book")
        other = CandidateFrame("FRAME 2", "(B AT SCHOOL)", "B is at school")
        with self.assertRaisesRegex(ValueError, "TIME connections must originate"):
            CandidateEnvelope("id", "A reads book at school", (event, other),
                (FrameConnection("FRAME 2", "TIME", "FRAME 1"),), ())

    def test_conditional_rejects_duplicate_condition_link(self):
        operator = CandidateFrame("FRAME 1", "(IF CONDITIONAL NOTAPPLICABLEPARTCBIT)", "Conditional operator")
        antecedent = CandidateFrame("FRAME 2", "(FERRY ARRIVE NOTAPPLICABLEPARTCBIT)", "Ferry arrives")
        consequence = CandidateFrame("FRAME 3", "(NIKO OPEN GATE MODIFIER=FUTURE)", "Niko opens gate")
        with self.assertRaisesRegex(ValueError, "exactly one CONDITION"):
            CandidateEnvelope("id", "If ferry arrives, Niko opens gate",
                (operator, antecedent, consequence),
                (FrameConnection("FRAME 1", "CONDITION", "FRAME 2"),
                 FrameConnection("FRAME 1", "CONDITION", "FRAME 3"),
                 FrameConnection("FRAME 1", "RESULT", "FRAME 3")), ())

    def test_conditional_rejects_multiple_condition_links_even_when_result_exists(self):
        operator = CandidateFrame("FRAME 1", "(IF CONDITIONAL NOTAPPLICABLEPARTCBIT)", "Conditional operator")
        first = CandidateFrame("FRAME 2", "(FERRY ARRIVE NOTAPPLICABLEPARTCBIT)", "Ferry arrives")
        second = CandidateFrame("FRAME 3", "(FOX RUN NOTAPPLICABLEPARTCBIT MODIFIER=PAST)", "Fox runs")
        result = CandidateFrame("FRAME 4", "(NIKO OPEN GATE MODIFIER=FUTURE)", "Niko opens gate")
        links = (
            FrameConnection("FRAME 1", "CONDITION", "FRAME 2"),
            FrameConnection("FRAME 1", "CONDITION", "FRAME 3"),
            FrameConnection("FRAME 1", "RESULT", "FRAME 4"),
        )
        with self.assertRaisesRegex(ValueError, "exactly one CONDITION and one RESULT"):
            CandidateEnvelope("id", "If ferry arrives and fox runs, Niko opens gate",
                (operator, first, second, result), links, ())

    def test_conditional_antecedent_and_result_stay_in_one_candidate_group(self):
        operator = CandidateFrame("FRAME 1", "(IF CONDITIONAL NOTAPPLICABLEPARTCBIT)", "Conditional operator")
        antecedent = CandidateFrame("FRAME 2", "(FERRY ARRIVE NOTAPPLICABLEPARTCBIT)", "Ferry arrives")
        consequence = CandidateFrame("FRAME 3", "(NIKO OPEN GATE MODIFIER=FUTURE)", "Niko opens gate")
        envelope = CandidateEnvelope("id", "If the ferry arrives, Niko will open the gate",
            (operator, antecedent, consequence),
            (FrameConnection("FRAME 1", "CONDITION", "FRAME 2"),
             FrameConnection("FRAME 1", "RESULT", "FRAME 3")), ())
        self.assertEqual(len(envelope.frames), 3)
        self.assertEqual({x.role for x in envelope.connections}, {"CONDITION", "RESULT"})

    def test_candidate_rejects_ambiguous_negation_and_qualifier_combinations(self):
        frame = CandidateFrame("FRAME 1",
            "(DOG BARK NOTAPPLICABLEPARTCBIT MODIFIER=NEGATED FREQUENCY=OFTEN)",
            "Dog does not bark.")
        with self.assertRaisesRegex(ValueError, "NEGATED cannot be combined"):
            CandidateEnvelope("id", "Dog does not often bark", (frame,), (), ())
        frame = CandidateFrame("FRAME 1",
            "(BIRD FLY SOUTH FOURTH=SEASON:WINTER FREQUENCY=NEVER PREVALENCE=MOSTLY)",
            "Bird never flies mostly.")
        with self.assertRaisesRegex(ValueError, "FREQUENCY=NEVER conflicts"):
            CandidateEnvelope("id", "Bird never mostly flies", (frame,), (), ())

    def test_candidate_rejects_unrepresented_context_data_and_nested_cbit(self):
        frame = CandidateFrame("FRAME 1", "context=ROOM (A READ B)", "A reads B")
        with self.assertRaisesRegex(ValueError, "context, DATA"):
            CandidateEnvelope("id", "A reads B", (frame,), (), ())
        frame = CandidateFrame("FRAME 1", "(A READ B DATA=JSON:{\"a\":1})", "A reads B")
        with self.assertRaisesRegex(ValueError, "context, DATA"):
            CandidateEnvelope("id", "A reads B", (frame,), (), ())

    def test_unsupported_schema_version_is_rejected(self):
        frame = CandidateFrame("FRAME 1", "(A READ B)", "A reads B")
        with self.assertRaisesRegex(ValueError, "schema version"):
            CandidateEnvelope("id", "A reads B", (frame,), (), (), schema_version=2)

    def test_empty_candidate_requires_unresolved_note(self):
        with self.assertRaisesRegex(ValueError, "needs an unresolved note"):
            CandidateEnvelope("id", "Something was said", (), (), ())

    def test_legacy_candidate_record_gets_verified_source_hash_on_load(self):
        envelope = CandidateEnvelope("legacy", "A reads B",
            (CandidateFrame("FRAME 1", "(A READ B)", "A reads B"),), (), ())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            save_jsonl(path, envelope)
            record = json.loads(path.read_text(encoding="utf-8"))
            record.pop("source_kind")
            record.pop("source_sha256")
            path.write_text(json.dumps(record) + "\n", encoding="utf-8")
            loaded = load_jsonl(path)
            self.assertEqual(loaded[0]["source_kind"], "USER_SUPPLIED")
            self.assertEqual(loaded[0]["source_sha256"], hashlib.sha256(b"A reads B").hexdigest())

    def test_source_provenance_hash_mismatch_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "source sentence hash"):
            CandidateEnvelope("id", "A reads B",
                (CandidateFrame("FRAME 1", "(A READ B)", "A reads B"),), (), (),
                source_sha256="0" * 64)
        with self.assertRaisesRegex(ValueError, "USER_SUPPLIED"):
            CandidateEnvelope("id", "A reads B",
                (CandidateFrame("FRAME 1", "(A READ B)", "A reads B"),), (), (),
                source_kind="EXTERNAL")

    def test_candidate_is_not_asserted_or_promoted(self):
        frame = CandidateFrame("FRAME 1", "(A READ B)", "A reads B")
        envelope = CandidateEnvelope("id", "A reads B", (frame,), (), ())
        self.assertEqual(envelope.status, "CANDIDATE")
        self.assertFalse(hasattr(envelope, "evidence"))
        self.assertFalse(hasattr(envelope, "knowledge_status"))

    def test_predicate_specific_role_is_guided_and_read_back(self):
        answers = iter([
            "Imani gives scarf to Oren", "ASSERTION", "a",
            "Imani", "y", "7", "Scarf", "y", "y", "1", "Oren", "y",
            "1", "1", "1", "r", "n", "y",
        ])
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            result = builder.run(Path(folder) / "ideas.jsonl")
            self.assertEqual(result.frames[0].cbit, "(IMANI GIVE SCARF FOURTH=RECIPIENT:OREN)")
            self.assertIn("recipient: OREN", result.frames[0].readback)

    def test_interactive_multi_cbit_coordination_is_read_back_and_saved_as_one_idea(self):
        answers = iter([
            "A reads B and C reads D", "ASSERTION",
            "a", "A", "y", "1", "B", "y", "1", "1", "1",
            "a", "C", "y", "1", "D", "y", "1", "1", "1",
            "l", "1", "3", "2",
            "r", "n", "y",
        ])
        output = []
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=output.append)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            result = builder.run(path)
            self.assertEqual(len(result.frames), 2)
            self.assertEqual(len(result.connections), 1)
            self.assertEqual(result.connections[0].role, "COORDINATION")
            self.assertEqual(len(load_jsonl(path)), 1)
            self.assertTrue(any("not a causal claim" in line for line in output))
            self.assertTrue(any("First clause -> second clause" in line for line in output))

    def test_whole_idea_is_one_jsonl_record_and_round_trips(self):
        frame1 = CandidateFrame("FRAME 1", "(A READ B)", "A reads B")
        frame2 = CandidateFrame("FRAME 2", "(B READ C)", "B reads C")
        envelope = CandidateEnvelope("id", "A reads B before B reads C",
            (frame1, frame2),
            (FrameConnection("FRAME 1", "BEFORE", "FRAME 2"),),
            ("The original sentence has an unresolved nuance.",))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            save_jsonl(path, envelope)
            second = CandidateEnvelope("id-2", envelope.original_sentence, envelope.frames,
                                       envelope.connections, envelope.unresolved)
            save_jsonl(path, second)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            record = json.loads(lines[0])
            self.assertEqual(record["original_sentence"], envelope.original_sentence)
            self.assertEqual(len(record["frames"]), 2)
            self.assertEqual(record["connections"][0]["role"], "BEFORE")
            self.assertEqual(record["unresolved"][0], envelope.unresolved[0])
            self.assertEqual(len(load_jsonl(path)), 2)

    def test_cli_check_validates_jsonl_without_entering_builder(self):
        envelope = CandidateEnvelope("check-id", "A reads B",
            (CandidateFrame("FRAME 1", "(A READ B)", "A reads B"),), (), ())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            save_jsonl(path, envelope)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(["--check", "--output", str(path)])
            self.assertEqual(code, 0)
            self.assertIn("Validated 1 candidate idea(s)", output.getvalue())

    def test_cli_check_reports_corrupt_jsonl_cleanly(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            path.write_text("not-json\\n", encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(["--check", "--output", str(path)])
            self.assertEqual(code, 1)
            self.assertIn("Not saved: malformed JSONL", output.getvalue())

    def test_duplicate_candidate_id_is_rejected(self):
        envelope = CandidateEnvelope("same-id", "A reads B",
            (CandidateFrame("FRAME 1", "(A READ B)", "A reads B"),), (), ())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            save_jsonl(path, envelope)
            with self.assertRaisesRegex(ValueError, "candidate ID already exists"):
                save_jsonl(path, envelope)
            self.assertEqual(len(load_jsonl(path)), 1)

    def test_duplicate_ids_in_existing_jsonl_are_rejected(self):
        envelope = CandidateEnvelope("duplicate", "A reads B",
            (CandidateFrame("FRAME 1", "(A READ B)", "A reads B"),), (), ())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            save_jsonl(path, envelope)
            line = path.read_text(encoding="utf-8")
            with path.open("a", encoding="utf-8") as stream:
                stream.write(line)
            with self.assertRaisesRegex(ValueError, "duplicate candidate ID at line 2"):
                load_jsonl(path)

    def test_malformed_existing_jsonl_is_not_silently_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            envelope = CandidateEnvelope("id", "A reads B",
                (CandidateFrame("FRAME 1", "(A READ B)", "A reads B"),), (), ())
            save_jsonl(path, envelope)
            with path.open("a", encoding="utf-8") as stream:
                stream.write("not-json\n")
            with self.assertRaisesRegex(ValueError, "line 2"):
                load_jsonl(path)
            with self.assertRaisesRegex(ValueError, "line 2"):
                save_jsonl(path, envelope)

    def test_unresolved_sentence_can_be_saved_without_invented_cbits(self):
        answers = iter(["A sentence with an unrepresentable meaning", "ASSERTION", "u",
                        "The predicate meaning is not in the reviewed catalogue.",
                        "r", "n", "y"])
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            result = builder.run(path)
            self.assertEqual(result.frames, ())
            self.assertEqual(result.original_sentence, "A sentence with an unrepresentable meaning")
            self.assertEqual(result.act, "ASSERTION")
            self.assertTrue(result.unresolved)
            self.assertEqual(len(load_jsonl(path)), 1)

    def test_completeness_review_reprompts_invalid_yes_no_answer(self):
        answers = iter(["A reads B", "ASSERTION", "u", "Unrepresented context", "r", "maybe", "n", "y"])
        output = []
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=output.append)
        with tempfile.TemporaryDirectory() as folder:
            result = builder.run(Path(folder) / "ideas.jsonl")
            self.assertEqual(result.frames, ())
            self.assertTrue(any("Please answer y or n" in line for line in output))

    def test_missing_meaning_requires_nonempty_unresolved_note(self):
        answers = iter(["A sentence with negation", "ASSERTION", "r", "y", "", "q"])
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            self.assertIsNone(builder.run(path))
            self.assertFalse(path.exists())

    def test_original_sentence_is_preserved_verbatim(self):
        source = "  Keep my wording exactly.  "
        answers = iter([source, "UNRESOLVED", "u", "Meaning not represented", "r", "n", "y"])
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            result = builder.run(Path(folder) / "ideas.jsonl")
            self.assertEqual(result.original_sentence, source)

    def test_question_act_is_preserved_separately_from_cbits(self):
        answers = iter(["Did Avery read a book?", "QUESTION", "u",
                        "Question scope not represented by current CBitInput.", "r", "n", "y"])
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            result = builder.run(Path(folder) / "ideas.jsonl")
            self.assertEqual(result.act, "QUESTION")
            self.assertEqual(result.frames, ())

    def test_new_entity_requires_confirmation(self):
        answers = iter(["A reads B", "ASSERTION", "a", "A", "n", "q", "q"])
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            self.assertIsNone(builder.run(path))
            self.assertEqual(builder.entities, {})
            self.assertFalse(path.exists())

    def test_existing_labels_are_shown_for_reuse(self):
        answers = iter(["A", "y", "A"])
        output = []
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=output.append)
        self.assertEqual(builder._entity("Subject:"), "A")
        self.assertEqual(builder._entity("Object:"), "A")
        self.assertTrue(any("Existing labels in this idea: A" in line for line in output))

    def test_confirmed_entities_can_be_reused(self):
        answers = iter(["A reads B", "ASSERTION", "a", "A", "y", "1", "B", "y",
                        "1", "1", "1", "r", "n", "y"])
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            result = builder.run(path)
            self.assertEqual(result.frames[0].cbit, "(A READ B)")
            self.assertEqual(set(builder.entities), {"A", "B"})

    def test_back_returns_to_idea_menu_without_partial_cbit(self):
        answers = iter(["A reads B", "ASSERTION", "a", "b", "q"])
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            self.assertIsNone(builder.run(path))
            self.assertFalse(path.exists())

    def test_back_returns_to_previous_field_instead_of_abandoning_addition(self):
        answers = iter([
            "A reads B", "ASSERTION", "a",
            "A", "y", "b",
            "C", "y", "1", "D", "y", "1", "1", "1",
            "r", "n", "y",
        ])
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            result = builder.run(Path(folder) / "ideas.jsonl")
            self.assertEqual(result.frames[0].cbit, "(C READ D)")

    def test_edit_reuses_guided_builder_and_revalidates(self):
        answers = iter(["A reads B", "ASSERTION", "a", "A", "y", "1", "B", "y",
                        "1", "1", "1", "e", "1", "A", "7", "B", "n",
                        "1", "1", "1", "r", "n", "y"])
        prompts = []
        builder = GuidedCBitBuilder(input_fn=lambda prompt: (prompts.append(prompt), next(answers))[1],
                                    output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            result = builder.run(path)
            self.assertEqual(result.frames[0].cbit, "(A GIVE B)")
            self.assertFalse(any("complete replacement CBit tuple" in prompt for prompt in prompts))

    def test_delete_removes_only_selected_unlinked_frame(self):
        answers = iter([
            "A and C read things", "ASSERTION",
            "a", "A", "y", "1", "B", "y", "1", "1", "1",
            "a", "C", "y", "1", "D", "y", "1", "1", "1",
            "d", "1", "r", "n", "y",
        ])
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            result = builder.run(Path(folder) / "ideas.jsonl")
            self.assertEqual(len(result.frames), 1)
            self.assertEqual(result.frames[0].frame_id, "FRAME 1")
            self.assertEqual(result.frames[0].cbit, "(C READ D)")

    def test_link_wizard_backtracks_and_rejects_self_target(self):
        answers = iter([
            "A and C read things", "ASSERTION",
            "a", "A", "y", "1", "B", "y", "1", "1", "1",
            "a", "C", "y", "1", "D", "y", "1", "1", "1",
            "l", "1", "b", "2", "3", "2", "1",
            "r", "n", "y",
        ])
        output = []
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=output.append)
        with tempfile.TemporaryDirectory() as folder:
            result = builder.run(Path(folder) / "ideas.jsonl")
            self.assertEqual(result.connections[0].source_frame, "FRAME 2")
            self.assertEqual(result.connections[0].target_frame, "FRAME 1")
            self.assertTrue(any("cannot connect to itself" in line for line in output))

    def test_deleting_unlinked_frame_remaps_remaining_connection_endpoints(self):
        answers = iter([
            "Three clauses", "ASSERTION",
            "a", "A", "y", "1", "B", "y", "1", "1", "1",
            "a", "C", "y", "1", "D", "y", "1", "1", "1",
            "a", "E", "y", "1", "F", "y", "1", "1", "1",
            "l", "2", "3", "3",
            "d", "1",
            "r", "n", "y",
        ])
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            result = builder.run(Path(folder) / "ideas.jsonl")
            self.assertEqual([frame.frame_id for frame in result.frames], ["FRAME 1", "FRAME 2"])
            self.assertEqual(result.connections[0].source_frame, "FRAME 1")
            self.assertEqual(result.connections[0].target_frame, "FRAME 2")

    def test_linked_frame_requires_unlink_before_deletion(self):
        answers = iter([
            "A and C read things", "ASSERTION",
            "a", "A", "y", "1", "B", "y", "1", "1", "1",
            "a", "C", "y", "1", "D", "y", "1", "1", "1",
            "l", "1", "3", "2",
            "d", "1",
            "x", "1",
            "d", "1",
            "r", "n", "y",
        ])
        output = []
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=output.append)
        with tempfile.TemporaryDirectory() as folder:
            result = builder.run(Path(folder) / "ideas.jsonl")
            self.assertEqual(len(result.frames), 1)
            self.assertEqual(result.frames[0].cbit, "(C READ D)")
            self.assertTrue(any("Remove links to this frame first" in line for line in output))

    def test_cancelled_cbit_add_preserves_previous_frames(self):
        answers = iter([
            "A reads B", "ASSERTION",
            "a", "A", "y", "1", "B", "y", "1", "1", "1",
            "a", "q",
            "r", "n", "y",
        ])
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            result = builder.run(Path(folder) / "ideas.jsonl")
            self.assertEqual(len(result.frames), 1)
            self.assertEqual(result.frames[0].cbit, "(A READ B)")

    def test_cancelled_link_creation_preserves_existing_frames(self):
        answers = iter([
            "A and C read things", "ASSERTION",
            "a", "A", "y", "1", "B", "y", "1", "1", "1",
            "a", "C", "y", "1", "D", "y", "1", "1", "1",
            "l", "1", "q",
            "r", "n", "y",
        ])
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            result = builder.run(Path(folder) / "ideas.jsonl")
            self.assertEqual(len(result.frames), 2)
            self.assertEqual(result.connections, ())

    def test_cancelled_input_saves_nothing(self):
        answers = iter(["A reads B", "ASSERTION", "q"])
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            self.assertIsNone(builder.run(path))
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
