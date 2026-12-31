from __future__ import annotations

import unittest
import subprocess
import sys

from eru.translation.english_to_cbit import (
    CBit,
    PAD,
    event_modifier,
    event_polarity,
    label_from_predicate,
    make_draft_cbit,
    resolve_entity,
    select_parse_candidate,
    sentence_act,
)


class FakeEP:
    def __init__(self, predicate: str, args: dict[str, object]):
        self.predicate = predicate
        self.args = args
        self.label = args.get("LBL")


class FakeHCons:
    def __init__(self, hi: str, relation: str, lo: str):
        self.hi = hi
        self.relation = relation
        self.lo = lo


class FakeResult:
    def __init__(self, mrs: "FakeMRS"):
        self._mrs = mrs

    def mrs(self):
        return self._mrs


class FakeMRS:
    def __init__(self):
        self.rels = [
            FakeEP("_chase_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2"}),
            FakeEP("_dog_n_1", {"ARG0": "x1"}),
            FakeEP("_cat_n_1", {"ARG0": "x2"}),
        ]
        self.variables = {"e1": {"TENSE": "past"}}
        self.hcons = []

class TranslationTransferTests(unittest.TestCase):
    def test_predicate_label_removes_erg_morphology(self):
        self.assertEqual(label_from_predicate('"_chase_v_1_rel"'), "CHASE")

    def test_predicate_label_removes_textual_erg_sense_suffixes(self):
        self.assertEqual(label_from_predicate("_move_v_cause"), "MOVE")
        self.assertEqual(label_from_predicate("_box_n_of"), "BOX")
        self.assertEqual(label_from_predicate("_look_up_v_1"), "LOOK_UP")

    def test_cbit_rejects_padding_as_subject(self):
        self.assertTrue(any("subject and predicate" in issue for issue in CBit(PAD, "CHASE").validate()))

    def test_simple_event_becomes_draft_cbit(self):
        draft, warnings = make_draft_cbit(FakeMRS())
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(draft["tuple"], f"(DOG CHASE CAT FOURTH={PAD} MODIFIER=PAST)")
        self.assertTrue(any("LIMITED TRANSFER" in warning for warning in warnings))

    def test_embedded_event_becomes_content_linked_frames(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_want_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "h9", "LBL": "h1"}),
            FakeEP("_move_v_cause", {"ARG0": "e2", "ARG1": "x1", "ARG2": "x2", "LBL": "h10"}),
            FakeEP("named", {"ARG0": "x1", "CARG": "Zor"}),
            FakeEP("_box_n_of", {"ARG0": "x2"}),
        ]
        mrs.rels[0].label = "h1"
        mrs.rels[1].label = "h10"
        mrs.hcons = [FakeHCons("h9", "qeq", "h10")]
        mrs.variables = {"e1": {"TENSE": "pres"}, "e2": {"TENSE": "untensed"}}

        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["tuple"],
            "ACT:\nASSERTION\n\nFRAMES:\n"
            f"FRAME 1\n(ZOR WANT {PAD} FOURTH={PAD} MODIFIER={PAD})\n"
            f"FRAME 2\n(ZOR MOVE BOX FOURTH={PAD} MODIFIER={PAD})\n\n"
            "CONNECTIONS:\nFROM=FRAME 1\nROLE=CONTENT\nTO=FRAME 2",
        )
        self.assertEqual(
            draft["components"]["connections"],
            [{"from": 1, "role": "CONTENT", "to": 2}],
        )

    def test_conditional_operator_becomes_condition_and_result_links(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_move_v_cause", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2", "LBL": "h10"}),
            FakeEP("_open_v_1", {"ARG0": "e2", "ARG1": "x3", "LBL": "h20"}),
            FakeEP("_if_x_then", {"ARG0": "e3", "ARG1": "h4", "ARG2": "h5"}),
            FakeEP("named", {"ARG0": "x1", "CARG": "Zor"}),
            FakeEP("_box_n_of", {"ARG0": "x2"}),
            FakeEP("_door_n_1", {"ARG0": "x3"}),
        ]
        mrs.hcons = [
            FakeHCons("h4", "qeq", "h20"),
            FakeHCons("h5", "qeq", "h10"),
        ]
        mrs.variables = {
            "e1": {"TENSE": "pres"},
            "e2": {"TENSE": "fut"},
            "e3": {},
        }

        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(warnings, [])
        self.assertEqual(
            draft["tuple"],
            "ACT:\nASSERTION\n\nFRAMES:\n"
            f"FRAME 1\n(ZOR MOVE BOX FOURTH={PAD} MODIFIER={PAD})\n"
            f"FRAME 2\n(DOOR OPEN {PAD} FOURTH={PAD} MODIFIER=FUTURE)\n"
            f"FRAME 3\n(IF CONDITIONAL {PAD} FOURTH={PAD} MODIFIER={PAD})\n\n"
            "CONNECTIONS:\n"
            "FROM=FRAME 3\nROLE=CONDITION\nTO=FRAME 1\n"
            "FROM=FRAME 3\nROLE=RESULT\nTO=FRAME 2",
        )
        self.assertEqual(
            draft["components"]["connections"],
            [
                {"from": 3, "role": "CONDITION", "to": 1},
                {"from": 3, "role": "RESULT", "to": 2},
            ],
        )

    def test_before_operator_links_adjunct_event_before_matrix_event(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_open_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x3", "LBL": "h20"}),
            FakeEP("_move_v_cause", {"ARG0": "e2", "ARG1": "x1", "ARG2": "x2", "LBL": "h10"}),
            FakeEP("_before_x_h", {"ARG0": "e3", "ARG1": "h4", "ARG2": "h5"}),
            FakeEP("named", {"ARG0": "x1", "CARG": "Zor"}),
            FakeEP("_box_n_of", {"ARG0": "x2"}),
            FakeEP("_door_n_1", {"ARG0": "x3"}),
        ]
        mrs.hcons = [FakeHCons("h4", "qeq", "h20"), FakeHCons("h5", "qeq", "h10")]
        mrs.variables = {"e1": {"TENSE": "past"}, "e2": {"TENSE": "untensed"}}

        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["components"]["connections"],
            [{"from": 2, "role": "BEFORE", "to": 1}],
        )

    def test_after_operator_links_adjunct_event_before_matrix_event(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_move_v_cause", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2", "LBL": "h20"}),
            FakeEP("_open_v_1", {"ARG0": "e2", "ARG1": "x1", "ARG2": "x3", "LBL": "h10"}),
            FakeEP("_after_x_h", {"ARG0": "e3", "ARG1": "h4", "ARG2": "h5"}),
            FakeEP("named", {"ARG0": "x1", "CARG": "Zor"}),
            FakeEP("_box_n_of", {"ARG0": "x2"}),
            FakeEP("_door_n_1", {"ARG0": "x3"}),
        ]
        mrs.hcons = [FakeHCons("h4", "qeq", "h20"), FakeHCons("h5", "qeq", "h10")]
        mrs.variables = {"e1": {"TENSE": "past"}, "e2": {"TENSE": "untensed"}}

        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["components"]["connections"],
            [{"from": 2, "role": "BEFORE", "to": 1}],
        )

    def test_pronoun_without_coreference_link_is_not_resolved_from_nearby_noun(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_block_v_1", {"ARG0": "e1", "ARG1": "x2", "ARG2": "x3", "LBL": "h10"}),
            FakeEP("_move_v_cause", {"ARG0": "e2", "ARG1": "x1", "ARG2": "x4", "LBL": "h20"}),
            FakeEP("named", {"ARG0": "x1", "CARG": "Zor"}),
            FakeEP("_box_n_of", {"ARG0": "x4"}),
            FakeEP("_door_n_1", {"ARG0": "x3"}),
            FakeEP("pron", {"ARG0": "x2"}),
            FakeEP("pronoun_q", {"ARG0": "x2"}),
        ]
        mrs.hcons = []
        mrs.variables = {"e1": {"TENSE": "past"}, "e2": {"TENSE": "past"}}

        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNone(draft)
        self.assertTrue(any("Pronoun reference is unresolved" in warning for warning in warnings))

    def test_because_operator_links_cause_to_effect(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_move_v_cause", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2", "LBL": "h10"}),
            FakeEP("_block_v_1", {"ARG0": "e2", "ARG1": "x1", "ARG2": "x3", "LBL": "h20"}),
            FakeEP("_because_x", {"ARG0": "e3", "ARG1": "h4", "ARG2": "h5"}),
            FakeEP("named", {"ARG0": "x1", "CARG": "Zor"}),
            FakeEP("_box_n_of", {"ARG0": "x2"}),
            FakeEP("_door_n_1", {"ARG0": "x3"}),
        ]
        mrs.hcons = [
            FakeHCons("h4", "qeq", "h10"),
            FakeHCons("h5", "qeq", "h20"),
        ]
        mrs.variables = {
            "e1": {"TENSE": "past"},
            "e2": {"TENSE": "past"},
            "e3": {},
        }

        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(warnings, [])
        self.assertEqual(
            draft["tuple"],
            "ACT:\nASSERTION\n\nFRAMES:\n"
            f"FRAME 1\n(ZOR MOVE BOX FOURTH={PAD} MODIFIER=PAST)\n"
            f"FRAME 2\n(ZOR BLOCK DOOR FOURTH={PAD} MODIFIER=PAST)\n\n"
            "CONNECTIONS:\n"
            "FROM=FRAME 2\nROLE=CAUSE\nTO=FRAME 1",
        )
        self.assertEqual(
            draft["components"]["connections"],
            [{"from": 2, "role": "CAUSE", "to": 1}],
        )

    def test_because_operator_with_unresolved_endpoint_is_rejected(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_move_v_cause", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2", "LBL": "h10"}),
            FakeEP("_block_v_1", {"ARG0": "e2", "ARG1": "x1", "ARG2": "x3", "LBL": "h20"}),
            FakeEP("_because_x", {"ARG0": "e3", "ARG1": "h4", "ARG2": "h5"}),
            FakeEP("named", {"ARG0": "x1", "CARG": "Zor"}),
            FakeEP("_box_n_of", {"ARG0": "x2"}),
            FakeEP("_door_n_1", {"ARG0": "x3"}),
        ]
        mrs.hcons = [FakeHCons("h4", "qeq", "h10")]
        mrs.variables = {"e1": {"TENSE": "past"}, "e2": {"TENSE": "past"}}

        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNone(draft)
        self.assertTrue(any("Causal operator arguments" in warning for warning in warnings))

    def test_conditional_operator_with_unresolved_endpoint_is_rejected(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_move_v_cause", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2", "LBL": "h10"}),
            FakeEP("_open_v_1", {"ARG0": "e2", "ARG1": "x3", "LBL": "h20"}),
            FakeEP("_if_x_then", {"ARG0": "e3", "ARG1": "h4", "ARG2": "h5"}),
            FakeEP("named", {"ARG0": "x1", "CARG": "Zor"}),
            FakeEP("_box_n_of", {"ARG0": "x2"}),
            FakeEP("_door_n_1", {"ARG0": "x3"}),
        ]
        mrs.hcons = [FakeHCons("h4", "qeq", "h20")]
        mrs.variables = {"e1": {"TENSE": "pres"}, "e2": {"TENSE": "fut"}}

        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNone(draft)
        self.assertTrue(any("Conditional operator arguments" in warning for warning in warnings))

    def test_past_tense_modifier(self):
        mrs = FakeMRS()
        modifier, warnings = event_modifier(mrs, mrs.rels[0])
        self.assertEqual(modifier, "PAST")
        self.assertEqual(warnings, [])

    def test_modality_is_independent_of_modifier(self):
        cbit = CBit("ZOR", "MOVE", modifier="PAST", modality="CAPABILITY")
        self.assertEqual(
            cbit.render(),
            f"(ZOR MOVE {PAD} FOURTH={PAD} MODIFIER=PAST MODALITY=CAPABILITY)",
        )
        self.assertEqual(cbit.validate(), [])

    def test_invalid_modality_label_is_rejected(self):
        cbit = CBit("ZOR", "MOVE", modality="can move")
        self.assertTrue(any("modality" in issue for issue in cbit.validate()))

    def test_unknown_verb_is_preserved_as_lexical_label(self):
        mrs = FakeMRS()
        mrs.rels[0] = FakeEP(
            "_daxed/VBD_u_unknown",
            {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2"},
        )
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(draft["components"]["predicate"], "DAXED")
        self.assertEqual(draft["components"]["modifier"], "PAST")

    def test_unknown_noun_is_preserved_as_entity_label(self):
        mrs = FakeMRS()
        mrs.rels[1] = FakeEP("_dax/NN_u_unknown", {"ARG0": "x1"})
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(draft["components"]["subject"], "DAX")

    def test_unknown_noun_can_be_object(self):
        mrs = FakeMRS()
        mrs.rels[2] = FakeEP("_dax/NN_u_unknown", {"ARG0": "x2"})
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(draft["components"]["object"], "DAX")


    def test_event_scoped_negation_is_preserved_in_modifier(self):
        mrs = FakeMRS()
        mrs.variables["e1"]["TENSE"] = "pres"
        mrs.rels.append(FakeEP("neg", {"ARG0": "e1"}))
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(draft["tuple"], f"(DOG CHASE CAT FOURTH={PAD} MODIFIER=NEGATED)")
        self.assertEqual(draft["proposition"], {"polarity": "NEGATIVE"})
        self.assertEqual(event_polarity(mrs, mrs.rels[0]), ("NEGATIVE", []))

    def test_unattached_negation_is_rejected(self):
        mrs = FakeMRS()
        mrs.rels.append(FakeEP("neg", {"ARG0": "e99"}))
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNone(draft)
        self.assertTrue(any("not attached to exactly one event" in warning for warning in warnings))

    def test_negation_alias_is_transferred(self):
        mrs = FakeMRS()
        mrs.variables["e1"]["TENSE"] = "pres"
        mrs.rels.append(FakeEP("neg_rel", {"ARG0": "e1"}))
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(draft["proposition"], {"polarity": "NEGATIVE"})

    def test_multiple_negations_on_one_event_are_rejected(self):
        mrs = FakeMRS()
        mrs.rels.extend([
            FakeEP("neg", {"ARG0": "e1"}),
            FakeEP("neg_rel", {"ARG0": "e1"}),
        ])
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNone(draft)
        self.assertTrue(any("Multiple negation relations" in warning for warning in warnings))

    def test_event_polarity_is_independent_for_each_frame(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_want_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "h9", "LBL": "h1"}),
            FakeEP("_move_v_cause", {"ARG0": "e2", "ARG1": "x1", "ARG2": "x2", "LBL": "h10"}),
            FakeEP("named", {"ARG0": "x1", "CARG": "Zor"}),
            FakeEP("_box_n_of", {"ARG0": "x2"}),
            FakeEP("neg", {"ARG0": "e2"}),
        ]
        mrs.rels[0].label = "h1"
        mrs.rels[1].label = "h10"
        mrs.hcons = [FakeHCons("h9", "qeq", "h10")]
        mrs.variables = {"e1": {"TENSE": "pres"}, "e2": {"TENSE": "pres"}}
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        frames = draft["components"]["frames"]
        self.assertEqual(frames[0]["proposition"], {"polarity": "POSITIVE"})
        self.assertEqual(frames[1]["proposition"], {"polarity": "NEGATIVE"})
        self.assertEqual(frames[1]["cbit"]["modifier"], "NEGATED")

    def test_give_event_maps_arg3_to_predicate_specific_recipient(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_give_v_1", {
                "ARG0": "e1", "ARG1": "x1", "ARG2": "x2", "ARG3": "x3"
            }),
            FakeEP("named", {"ARG0": "x1", "CARG": "Asgore"}),
            FakeEP("_flower_n_1", {"ARG0": "x2"}),
            FakeEP("named", {"ARG0": "x3", "CARG": "Frisk"}),
        ]
        mrs.variables = {"e1": {"TENSE": "past"}}
        mrs.hcons = []

        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertTrue(any("LIMITED TRANSFER" in warning for warning in warnings))
        self.assertEqual(
            draft["tuple"],
            f"(ASGORE GIVE FLOWER FOURTH=RECIPIENT:FRISK MODIFIER=PAST)",
        )
        self.assertEqual(draft["components"]["fourth"], "RECIPIENT:FRISK")

    def test_unmapped_event_role_is_rejected(self):
        mrs = FakeMRS()
        mrs.rels[0].args["ARG3"] = "x3"
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNone(draft)
        self.assertTrue(any("ARG3" in warning for warning in warnings))

    def test_future_tense_maps_to_future_modifier(self):
        mrs = FakeMRS()
        mrs.variables["e1"]["TENSE"] = "fut"
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(draft["components"]["modifier"], "FUTURE")
        self.assertEqual(len(warnings), 1)
        self.assertIn("LIMITED TRANSFER", warnings[0])


    def test_first_person_pronoun_resolves_to_speaker_role(self):
        mrs = FakeMRS()
        mrs.rels = [FakeEP("pron", {"ARG0": "x9"})]
        mrs.variables = {"x9": {"PERS": "1", "NUM": "sg", "PT": "std"}}
        self.assertEqual(resolve_entity(mrs, "x9"), ("SPEAKER", []))

    def test_second_person_pronoun_resolves_to_hearer_role(self):
        mrs = FakeMRS()
        mrs.rels = [FakeEP("pron", {"ARG0": "x3"})]
        mrs.variables = {"x3": {"PERS": "2", "PT": "zero"}}
        self.assertEqual(resolve_entity(mrs, "x3"), ("HEARER", []))

    def test_third_person_pronoun_is_not_guessed(self):
        mrs = FakeMRS()
        mrs.rels = [FakeEP("pron", {"ARG0": "x4"})]
        mrs.variables = {"x4": {"PERS": "3", "NUM": "sg"}}
        entity, warnings = resolve_entity(mrs, "x4")
        self.assertIsNone(entity)
        self.assertTrue(any("Third-person reference" in warning for warning in warnings))

    def test_send_maps_arg3_to_recipient_and_preserves_deixis(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_send_v_1", {
                "ARG0": "e1", "ARG1": "x3", "ARG2": "x8", "ARG3": "x9"
            }),
            FakeEP("pron", {"ARG0": "x3"}),
            FakeEP("pron", {"ARG0": "x9"}),
            FakeEP("_file_n_of", {"ARG0": "x8"}),
        ]
        mrs.variables = {
            "e1": {"TENSE": "tensed"},
            "x3": {"PERS": "2", "PT": "zero"},
            "x8": {"PERS": "3", "NUM": "sg"},
            "x9": {"PERS": "1", "NUM": "sg", "PT": "std"},
        }
        mrs.hcons = []
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["tuple"],
            f"(HEARER SEND FILE FOURTH=RECIPIENT:SPEAKER MODIFIER={PAD})",
        )

    def test_now_temporal_adjunct_becomes_linked_time_frame(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_send_v_1", {
                "ARG0": "e2", "ARG1": "x3", "ARG2": "x8", "ARG3": "x9"
            }),
            FakeEP("pron", {"ARG0": "x3"}),
            FakeEP("pron", {"ARG0": "x9"}),
            FakeEP("_file_n_of", {"ARG0": "x8"}),
            FakeEP("loc_nonsp", {"ARG0": "e19", "ARG1": "e2", "ARG2": "x20"}),
            FakeEP("time_n", {"ARG0": "x20"}),
            FakeEP("def_implicit_q", {"ARG0": "x20"}),
            FakeEP("_now_a_1", {"ARG0": "e25", "ARG1": "x20"}),
        ]
        mrs.variables = {
            "e2": {"SF": "prop", "TENSE": "tensed"},
            "x3": {"PERS": "2", "PT": "zero"},
            "x8": {"PERS": "3", "NUM": "sg"},
            "x9": {"PERS": "1", "NUM": "sg", "PT": "std"},
            "x20": {"PERS": "3", "NUM": "sg"},
        }
        mrs.hcons = []
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["components"]["frames"][0]["cbit"]["subject"],
            "HEARER",
        )
        self.assertEqual(
            draft["components"]["frames"][1]["cbit"],
            CBit("HEARER", "TIME", "NOW").__dict__,
        )
        self.assertEqual(
            draft["components"]["connections"],
            [{"from": 2, "role": "TIME", "to": 1}],
        )

    def test_question_sentence_force_is_preserved(self):
        mrs = FakeMRS()
        mrs.variables["e1"]["SF"] = "ques"
        act, warnings = sentence_act(mrs, [mrs.rels[0]])
        self.assertEqual(act, "QUESTION")
        self.assertEqual(warnings, [])

    def test_command_sentence_force_is_not_mislabeled_as_assertion(self):
        mrs = FakeMRS()
        mrs.variables["e1"]["SF"] = "comm"
        act, warnings = sentence_act(mrs, [mrs.rels[0]])
        self.assertEqual(act, "UNSUPPORTED_COMMAND")
        self.assertTrue(any("COMMAND is not" in warning for warning in warnings))

    def test_conflicting_successful_parse_candidates_require_review(self):
        first = FakeMRS()
        second = FakeMRS()
        second.rels[0] = FakeEP(
            "_feed_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2"}
        )
        draft, warnings, selected_rank = select_parse_candidate([
            FakeResult(first), FakeResult(second)
        ])
        self.assertIsNone(draft)
        self.assertIsNone(selected_rank)
        self.assertTrue(any("different CBit meanings" in warning for warning in warnings))

    def test_equivalent_successful_parse_candidates_can_be_used(self):
        first = FakeMRS()
        second = FakeMRS()
        draft, warnings, selected_rank = select_parse_candidate([
            FakeResult(first), FakeResult(second)
        ])
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(selected_rank, 1)



    def test_progressive_aspect_maps_to_modifier(self):
        mrs = FakeMRS()
        mrs.variables["e1"].update({"TENSE": "pres", "PROG": "+"})
        modifier, warnings = event_modifier(mrs, mrs.rels[0])
        self.assertEqual(modifier, "PROGRESSIVE")
        self.assertEqual(warnings, [])

    def test_past_progressive_requires_review(self):
        mrs = FakeMRS()
        mrs.variables["e1"].update({"TENSE": "past", "PROG": "+"})
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNone(draft)
        self.assertTrue(any("cannot fit the single modifier slot" in warning for warning in warnings))
    def test_perfect_aspect_requires_review(self):
        mrs = FakeMRS()
        mrs.variables["e1"]["PERF"] = "+"
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNone(draft)
        self.assertTrue(any("Perfect aspect is not represented" in warning for warning in warnings))

    def test_negation_and_past_requires_review(self):
        mrs = FakeMRS()
        mrs.rels.append(FakeEP("neg", {"ARG0": "e1"}))
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNone(draft)
        self.assertTrue(any("Negation combined with tense/aspect" in warning for warning in warnings))



    def test_supported_adjective_becomes_property_frame_with_subject_endpoint(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_roll_v_1", {"ARG0": "e1", "ARG1": "x1"}),
            FakeEP("_dog_n_1", {"ARG0": "x1"}),
            FakeEP("_red_a_1", {"ARG0": "e2", "ARG1": "x1"}),
        ]
        mrs.variables = {
            "e1": {"SF": "prop", "TENSE": "past"},
            "e2": {"SF": "prop", "TENSE": "untensed"},
        }
        mrs.hcons = []
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(draft["components"]["frames"][1]["cbit"], {
            "subject": "DOG", "predicate": "COLOR", "object": "RED",
            "fourth": PAD, "modifier": PAD, "frequency": None,
            "prevalence": None, "modality": None,
        })
        self.assertEqual(
            draft["components"]["connections"],
            [{"from": 2, "role": "PROPERTY_OF", "to": 1, "to_endpoint": "SUBJECT"}],
        )
        self.assertIn("TO=FRAME 1.SUBJECT", draft["tuple"])

    def test_multiple_property_frames_can_share_one_participant(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_roll_v_1", {"ARG0": "e1", "ARG1": "x1"}),
            FakeEP("_dog_n_1", {"ARG0": "x1"}),
            FakeEP("_red_a_1", {"ARG0": "e2", "ARG1": "x1"}),
            FakeEP("_small_a_1", {"ARG0": "e3", "ARG1": "x1"}),
        ]
        mrs.variables = {
            "e1": {"SF": "prop", "TENSE": "past"},
            "e2": {"TENSE": "untensed"},
            "e3": {"TENSE": "untensed"},
        }
        mrs.hcons = []
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(len(draft["components"]["frames"]), 3)
        self.assertEqual(
            draft["components"]["connections"],
            [
                {"from": 2, "role": "PROPERTY_OF", "to": 1, "to_endpoint": "SUBJECT"},
                {"from": 3, "role": "PROPERTY_OF", "to": 1, "to_endpoint": "SUBJECT"},
            ],
        )

    def test_object_adjective_links_to_object_endpoint(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_push_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2"}),
            FakeEP("_dog_n_1", {"ARG0": "x1"}),
            FakeEP("_ball_n_1", {"ARG0": "x2"}),
            FakeEP("_blue_a_1", {"ARG0": "e2", "ARG1": "x2"}),
        ]
        mrs.variables = {
            "e1": {"SF": "prop", "TENSE": "past"},
            "e2": {"TENSE": "untensed"},
        }
        mrs.hcons = []
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["components"]["connections"],
            [{"from": 2, "role": "PROPERTY_OF", "to": 1, "to_endpoint": "OBJECT"}],
        )

    def test_unreviewed_adjective_is_not_silently_dropped(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_roll_v_1", {"ARG0": "e1", "ARG1": "x1"}),
            FakeEP("_dog_n_1", {"ARG0": "x1"}),
            FakeEP("_mysterious_a_1", {"ARG0": "e2", "ARG1": "x1"}),
        ]
        mrs.variables = {"e1": {"SF": "prop", "TENSE": "past"}, "e2": {}}
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNone(draft)
        self.assertTrue(any("_mysterious_a_1" in warning for warning in warnings))



    def test_command_keeps_semantic_candidate_but_selector_requires_review(self):
        mrs = FakeMRS()
        mrs.variables["e1"]["SF"] = "comm"
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(draft["act"], "UNSUPPORTED_COMMAND")
        self.assertIn("(DOG CHASE CAT", draft["tuple"])
        selected, selection_warnings, rank = select_parse_candidate([FakeResult(mrs)])
        self.assertIsNone(selected)
        self.assertIsNone(rank)
        self.assertTrue(any("semantic frames are retained" in warning for warning in selection_warnings))



    def test_borrow_maps_arg3_to_predicate_specific_source(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_borrow_v_1", {
                "ARG0": "e1", "ARG1": "x1", "ARG2": "x2", "ARG3": "x3"
            }),
            FakeEP("named", {"ARG0": "x1", "CARG": "Tarin"}),
            FakeEP("_key_n_1", {"ARG0": "x2"}),
            FakeEP("named", {"ARG0": "x3", "CARG": "Ivo"}),
        ]
        mrs.variables = {"e1": {"TENSE": "past"}}
        mrs.hcons = []
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["tuple"],
            f"(TARIN BORROW KEY FOURTH=SOURCE:IVO MODIFIER=PAST)",
        )

    def test_tell_preserves_recipient_and_embedded_content(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_tell_v_1", {
                "ARG0": "e1", "ARG1": "x1", "ARG2": "h9", "ARG3": "x3", "LBL": "h1"
            }),
            FakeEP("_leave_v_1", {"ARG0": "e2", "ARG1": "x1", "LBL": "h10"}),
            FakeEP("named", {"ARG0": "x1", "CARG": "John"}),
            FakeEP("named", {"ARG0": "x3", "CARG": "Mary"}),
        ]
        mrs.rels[0].label = "h1"
        mrs.rels[1].label = "h10"
        mrs.hcons = [FakeHCons("h9", "qeq", "h10")]
        mrs.variables = {
            "e1": {"TENSE": "past"},
            "e2": {"TENSE": "untensed"},
        }
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["components"]["frames"][0]["cbit"]["fourth"],
            "RECIPIENT:MARY",
        )
        self.assertEqual(
            draft["components"]["connections"],
            [{"from": 1, "role": "CONTENT", "to": 2}],
        )
    def test_unresolved_embedded_content_is_not_dropped(self):
        mrs = FakeMRS()
        mrs.rels[0].args["ARG2"] = "h99"
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNone(draft)
        self.assertTrue(any("content would otherwise be lost" in warning for warning in warnings))


    def test_send_me_the_file_now_retains_roles_and_time_for_review(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_send_v_1", {
                "ARG0": "e2", "ARG1": "x3", "ARG2": "x8", "ARG3": "x9"
            }),
            FakeEP("pron", {"ARG0": "x3"}),
            FakeEP("pron", {"ARG0": "x9"}),
            FakeEP("_file_n_of", {"ARG0": "x8"}),
            FakeEP("_the_q", {"ARG0": "x8"}),
            FakeEP("loc_nonsp", {"ARG0": "e19", "ARG1": "e2", "ARG2": "x20"}),
            FakeEP("time_n", {"ARG0": "x20"}),
            FakeEP("def_implicit_q", {"ARG0": "x20"}),
            FakeEP("_now_a_1", {"ARG0": "e25", "ARG1": "x20"}),
        ]
        mrs.variables = {
            "e2": {"SF": "comm", "TENSE": "tensed", "PROG": "-", "PERF": "-"},
            "x3": {"PERS": "2", "PT": "zero"},
            "x8": {"PERS": "3", "NUM": "sg"},
            "x9": {"PERS": "1", "NUM": "sg", "PT": "std"},
            "x20": {"PERS": "3", "NUM": "sg"},
        }
        mrs.hcons = []
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(draft["act"], "UNSUPPORTED_COMMAND")
        self.assertEqual(
            draft["components"]["frames"][0]["cbit"],
            CBit("HEARER", "SEND", "FILE", "RECIPIENT:SPEAKER").__dict__,
        )
        self.assertEqual(
            draft["components"]["frames"][1]["cbit"],
            CBit("HEARER", "TIME", "NOW").__dict__,
        )
        self.assertEqual(
            draft["components"]["frames"][2]["cbit"],
            CBit("FILE", "DETERMINER", "DEFINITE").__dict__,
        )
        selected, selection_warnings, rank = select_parse_candidate([FakeResult(mrs)])
        self.assertIsNone(selected)
        self.assertIsNone(rank)
        self.assertTrue(any("semantic frames are retained" in warning for warning in selection_warnings))



    def test_binary_event_conjunction_becomes_coordination_link(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_run_v_1", {"ARG0": "e1", "ARG1": "x1", "LBL": "h10"}),
            FakeEP("_walk_v_1", {"ARG0": "e2", "ARG1": "x2", "LBL": "h20"}),
            FakeEP("and", {"ARG0": "e3", "ARG1": "h4", "ARG2": "h5"}),
            FakeEP("named", {"ARG0": "x1", "CARG": "John"}),
            FakeEP("named", {"ARG0": "x2", "CARG": "Mary"}),
        ]
        mrs.rels[0].label = "h10"
        mrs.rels[1].label = "h20"
        mrs.hcons = [
            FakeHCons("h4", "qeq", "h10"),
            FakeHCons("h5", "qeq", "h20"),
        ]
        mrs.variables = {
            "e1": {"SF": "prop", "TENSE": "past"},
            "e2": {"SF": "prop", "TENSE": "past"},
        }
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["components"]["connections"],
            [{"from": 1, "role": "COORDINATION", "to": 2}],
        )



    def test_plural_noun_number_is_preserved_as_property_frame(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_bark_v_1", {"ARG0": "e1", "ARG1": "x1"}),
            FakeEP("_dog_n_1", {"ARG0": "x1"}),
            FakeEP("_the_q", {"ARG0": "x1"}),
        ]
        mrs.variables = {
            "e1": {"SF": "prop", "TENSE": "pres"},
            "x1": {"PERS": "3", "NUM": "pl"},
        }
        mrs.hcons = []
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["components"]["frames"][1]["cbit"],
            CBit("DOG", "DETERMINER", "DEFINITE").__dict__,
        )
        self.assertEqual(
            draft["components"]["frames"][2]["cbit"],
            CBit("DOG", "NUMBER", "PLURAL").__dict__,
        )
        self.assertEqual(
            draft["components"]["connections"],
            [
                {"from": 2, "role": "PROPERTY_OF", "to": 1, "to_endpoint": "SUBJECT"},
                {"from": 3, "role": "PROPERTY_OF", "to": 1, "to_endpoint": "SUBJECT"},
            ],
        )



    def test_indefinite_article_is_preserved_as_property_frame(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_bark_v_1", {"ARG0": "e1", "ARG1": "x1"}),
            FakeEP("_dog_n_1", {"ARG0": "x1"}),
            FakeEP("_a_q", {"ARG0": "x1"}),
        ]
        mrs.variables = {
            "e1": {"SF": "prop", "TENSE": "pres"},
            "x1": {"PERS": "3", "NUM": "sg"},
        }
        mrs.hcons = []
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["components"]["frames"][1]["cbit"],
            CBit("DOG", "DETERMINER", "INDEFINITE").__dict__,
        )



    def test_verb_with_adjective_lemma_is_not_misclassified_as_property(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_open_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2"}),
            FakeEP("named", {"ARG0": "x1", "CARG": "Zor"}),
            FakeEP("_door_n_1", {"ARG0": "x2"}),
        ]
        mrs.variables = {"e1": {"SF": "prop", "TENSE": "past"}}
        mrs.hcons = []
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["components"],
            CBit("ZOR", "OPEN", "DOOR", modifier="PAST").__dict__,
        )
        self.assertNotIn("frames", draft["components"])

    def test_adjective_pos_is_transferred_as_property_frame(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_open_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2"}),
            FakeEP("_red_a_1", {"ARG0": "e3", "ARG1": "x2"}),
            FakeEP("named", {"ARG0": "x1", "CARG": "Zor"}),
            FakeEP("_door_n_1", {"ARG0": "x2"}),
        ]
        mrs.variables = {"e1": {"SF": "prop", "TENSE": "past"}}
        mrs.hcons = []
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["components"]["frames"][1]["cbit"],
            CBit("DOOR", "COLOR", "RED").__dict__,
        )
        self.assertEqual(
            draft["components"]["connections"],
            [{"from": 2, "role": "PROPERTY_OF", "to": 1, "to_endpoint": "OBJECT"}],
        )




    def test_duplicate_determiner_ep_for_shared_participant_is_deduplicated(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_chase_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2", "LBL": "h1"}),
            FakeEP("_run_v_1", {"ARG0": "e2", "ARG1": "x2", "LBL": "h2"}),
            FakeEP("_dog_n_1", {"ARG0": "x1"}),
            FakeEP("_cat_n_1", {"ARG0": "x2"}),
            FakeEP("_the_q", {"ARG0": "x1"}),
            FakeEP("_the_q", {"ARG0": "x2"}),
            FakeEP("_the_q", {"ARG0": "x2"}),
            FakeEP("_because_x", {"ARG0": "e3", "ARG1": "h1", "ARG2": "h2"}),
        ]
        mrs.hcons = [FakeHCons("h1", "qeq", "h1"), FakeHCons("h2", "qeq", "h2")]
        mrs.variables = {"e1": {"TENSE": "past"}, "e2": {"TENSE": "past"}}
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        determiner_frames = [
            frame for frame in draft["components"]["frames"]
            if frame["cbit"]["predicate"] == "DETERMINER"
        ]
        self.assertEqual(len(determiner_frames), 2)
        self.assertEqual(
            sum(frame["cbit"]["subject"] == "CAT" for frame in determiner_frames),
            1,
        )

    def test_bare_plural_udef_binder_is_not_misread_as_indefinite_article(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_bark_v_1", {"ARG0": "e1", "ARG1": "x1"}),
            FakeEP("_dog_n_1", {"ARG0": "x1"}),
            FakeEP("udef_q", {"ARG0": "x1"}),
        ]
        mrs.variables = {
            "e1": {"SF": "prop", "TENSE": "pres"},
            "x1": {"PERS": "3", "NUM": "pl"},
        }
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        predicates = [
            frame["cbit"]["predicate"]
            for frame in draft["components"]["frames"]
        ]
        self.assertEqual(predicates, ["BARK", "NUMBER"])
        self.assertEqual(
            draft["components"]["frames"][1]["cbit"]["object"],
            "PLURAL",
        )

    def test_conflicting_determiners_for_one_entity_require_review(self):
        mrs = FakeMRS()
        mrs.rels.extend([
            FakeEP("_the_q", {"ARG0": "x1"}),
            FakeEP("_a_q", {"ARG0": "x1"}),
        ])
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNone(draft)
        self.assertTrue(any("Conflicting determiner values" in warning for warning in warnings))


    def test_predicative_adjective_becomes_entity_property_frame(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_large_a_1", {"ARG0": "e2", "ARG1": "x1"}),
            FakeEP("_dog_n_1", {"ARG0": "x1"}),
            FakeEP("_the_q", {"ARG0": "x1"}),
        ]
        mrs.variables = {"x1": {"PERS": "3", "NUM": "sg"}}
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(draft["act"], "ASSERTION")
        self.assertEqual(
            draft["components"]["frames"][0]["cbit"],
            CBit("DOG", "SIZE", "LARGE").__dict__,
        )
        self.assertEqual(
            draft["components"]["frames"][1]["cbit"],
            CBit("DOG", "DETERMINER", "DEFINITE").__dict__,
        )
        self.assertEqual(
            draft["components"]["connections"],
            [{"from": 2, "role": "PROPERTY_OF", "to": 1, "to_endpoint": "SUBJECT"}],
        )

    def test_predicative_adjective_mapping_preserves_quality_word(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_beautiful_a_1", {"ARG0": "e2", "ARG1": "x1"}),
            FakeEP("_flower_n_1", {"ARG0": "x1"}),
            FakeEP("_the_q", {"ARG0": "x1"}),
        ]
        mrs.variables = {"x1": {"PERS": "3", "NUM": "sg"}}
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["components"]["frames"][0]["cbit"],
            CBit("FLOWER", "QUALITY", "BEAUTIFUL").__dict__,
        )


    def test_negation_target_resolves_through_qeq_handle(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_chase_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2", "LBL": "h10"}),
            FakeEP("_dog_n_1", {"ARG0": "x1"}),
            FakeEP("_cat_n_1", {"ARG0": "x2"}),
            FakeEP("neg", {"ARG0": "e9", "ARG1": "h9"}),
        ]
        mrs.variables = {"e1": {"TENSE": "pres"}, "e9": {}}
        mrs.hcons = [FakeHCons("h9", "qeq", "h10")]
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(draft["proposition"], {"polarity": "NEGATIVE"})
        self.assertEqual(draft["components"]["modifier"], "NEGATED")

    def test_duplicate_property_ep_is_deduplicated(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_roll_v_1", {"ARG0": "e1", "ARG1": "x1"}),
            FakeEP("_dog_n_1", {"ARG0": "x1"}),
            FakeEP("_red_a_1", {"ARG0": "e2", "ARG1": "x1"}),
            FakeEP("_red_a_1", {"ARG0": "e3", "ARG1": "x1"}),
        ]
        mrs.variables = {
            "e1": {"SF": "prop", "TENSE": "past"},
            "e2": {"TENSE": "untensed"},
            "e3": {"TENSE": "untensed"},
        }
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        property_frames = [
            frame for frame in draft["components"]["frames"]
            if frame["cbit"]["predicate"] == "COLOR"
        ]
        self.assertEqual(len(property_frames), 1)

    def test_conflicting_property_values_require_review(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_roll_v_1", {"ARG0": "e1", "ARG1": "x1"}),
            FakeEP("_dog_n_1", {"ARG0": "x1"}),
            FakeEP("_red_a_1", {"ARG0": "e2", "ARG1": "x1"}),
            FakeEP("_blue_a_1", {"ARG0": "e3", "ARG1": "x1"}),
        ]
        mrs.variables = {
            "e1": {"SF": "prop", "TENSE": "past"},
            "e2": {"TENSE": "untensed"},
            "e3": {"TENSE": "untensed"},
        }
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNone(draft)
        self.assertTrue(any("Conflicting COLOR values" in warning for warning in warnings))

    def test_python_module_execution_has_no_eager_import_warning(self):
        result = subprocess.run(
            [
                sys.executable, "-m", "eru.translation.english_to_cbit",
                "--grammar", "/definitely/missing/erg.dat", "The dog chased the cat.",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotIn("RuntimeWarning", result.stderr)
        self.assertIn("ERG grammar file not found", result.stderr)


    def test_multiple_endpoint_links_between_same_frames_do_not_fake_cycle(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_chase_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x1"}),
            FakeEP("_dog_n_1", {"ARG0": "x1"}),
            FakeEP("_red_a_1", {"ARG0": "e2", "ARG1": "x1"}),
        ]
        mrs.variables = {
            "e1": {"SF": "prop", "TENSE": "past"},
            "e2": {"TENSE": "untensed"},
        }
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["components"]["connections"],
            [
                {"from": 2, "role": "PROPERTY_OF", "to": 1, "to_endpoint": "SUBJECT"},
                {"from": 2, "role": "PROPERTY_OF", "to": 1, "to_endpoint": "OBJECT"},
            ],
        )


    def test_predicative_adjective_question_preserves_question_force(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_open_a_1", {"ARG0": "e2", "ARG1": "x1"}),
            FakeEP("_door_n_1", {"ARG0": "x1"}),
            FakeEP("_the_q", {"ARG0": "x1"}),
        ]
        mrs.index = "e2"
        mrs.variables = {
            "e2": {"SF": "ques"},
            "x1": {"PERS": "3", "NUM": "sg"},
        }
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(draft["act"], "QUESTION")
        self.assertEqual(
            draft["components"]["frames"][0]["cbit"],
            CBit("DOOR", "STATE", "OPEN").__dict__,
        )


    def test_conjunction_resolves_direct_event_variable_arguments(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_run_v_1", {"ARG0": "e1", "ARG1": "x1"}),
            FakeEP("_walk_v_1", {"ARG0": "e2", "ARG1": "x2"}),
            FakeEP("and", {"ARG0": "e3", "ARG1": "e1", "ARG2": "e2"}),
            FakeEP("named", {"ARG0": "x1", "CARG": "John"}),
            FakeEP("named", {"ARG0": "x2", "CARG": "Mary"}),
        ]
        mrs.variables = {
            "e1": {"TENSE": "past"},
            "e2": {"TENSE": "past"},
        }
        draft, warnings = make_draft_cbit(mrs)
        self.assertIsNotNone(draft, warnings)
        self.assertEqual(
            draft["components"]["connections"],
            [{"from": 1, "role": "COORDINATION", "to": 2}],
        )

if __name__ == "__main__":
    unittest.main()

