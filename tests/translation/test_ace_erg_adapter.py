from __future__ import annotations

import unittest

from eru.translation.ace_erg_adapter import (
    AnalyzerAlternative,
    adapt_mrs_alternatives,
)
from eru.translation.elr import SourceSpan
from eru.translation.elr_to_cbit import format_sentence


class FakeEP:
    def __init__(self, predicate, args, cfrom=None, cto=None):
        self.predicate = predicate
        self.args = args
        self.label = args.get("LBL")
        self.lnk = type("Link", (), {"cfrom": cfrom, "cto": cto})()


class FakeHCons:
    def __init__(self, hi, relation, lo):
        self.hi = hi
        self.relation = relation
        self.lo = lo


class FakeMRS:
    def __init__(self, tense="past"):
        self.rels = [
            FakeEP("_chase_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2"}, 8, 13),
            FakeEP("_dog_n_1", {"ARG0": "x1"}, 4, 7),
            FakeEP("_cat_n_1", {"ARG0": "x2"}, 14, 17),
        ]
        self.variables = {"e1": {"TENSE": tense, "PROG": "+"}}
        self.hcons = []
        self.top = "h0"
        self.index = "e1"


class ACEERGAdapterTests(unittest.TestCase):
    def test_preserves_all_alternatives_and_parser_preferences(self):
        sentence, metadata = adapt_mrs_alternatives(
            sentence_id="s1",
            source_text="The dog chase cat.",
            sentence_span=SourceSpan(0, 18),
            alternatives=[
                AnalyzerAlternative(FakeMRS(), rank=1, score=-1.2, score_scale="ACE"),
                AnalyzerAlternative(FakeMRS("pres"), rank=2, score=-2.1, score_scale="ACE"),
            ],
        )
        self.assertEqual(len(sentence["interpretations"]), 2)
        self.assertEqual(
            [item["parser_preference"]["rank"] for item in sentence["interpretations"]],
            [1, 2],
        )
        self.assertEqual(len(metadata), 2)

    def test_preserves_event_arguments_and_grammatical_features(self):
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s1",
            source_text="The dog chase cat.",
            sentence_span=SourceSpan(0, 18),
            alternatives=[FakeMRS()],
        )
        interpretation = sentence["interpretations"][0]
        event = interpretation["clauses"][0]["predicates"][0]
        self.assertEqual(event["surface_form"], "_chase_v_1")
        self.assertEqual(event["analysis_category"], "EVENT")
        self.assertEqual(
            [argument["analyzer_position"] for argument in event["arguments"]],
            ["ARG1", "ARG2"],
        )
        self.assertEqual(
            [argument["role"]["name"] for argument in event["arguments"]],
            ["SUBJECT", "OBJECT"],
        )
        self.assertEqual(
            [argument["role"]["namespace"] for argument in event["arguments"]],
            ["ELR_CORE", "ELR_CORE"],
        )
        self.assertEqual(
            {feature["name"]: feature["value"] for feature in event["features"]},
            {"TENSE": "past", "PROG": "+"},
        )

    def test_sentence_relative_token_links_are_made_document_relative(self):
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s2",
            source_text="Prefix. The dog chase cat.",
            sentence_span=SourceSpan(8, 26),
            alternatives=[FakeMRS()],
        )
        event = sentence["interpretations"][0]["clauses"][0]["predicates"][0]
        self.assertEqual(event["source_spans"][0]["start"], 16)
        self.assertEqual(event["source_spans"][0]["end"], 21)
        self.assertEqual(event["span_precision"], "TOKEN_ALIGNED")

    def test_nested_quantifier_scope_is_preserved_in_adapter_output(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_chase_v_1", {"ARG0":"e1","ARG1":"x1","LBL":"h1"}),
            FakeEP("_dog_n_1", {"ARG0":"x1","ARG1":"x2","LBL":"h2"}),
            FakeEP("_cat_n_1", {"ARG0":"x2","LBL":"h3"}),
            FakeEP("_every_q", {"ARG0":"x1","RSTR":"h10","BODY":"h11","LBL":"h4"}),
            FakeEP("_a_q", {"ARG0":"x2","RSTR":"h12","BODY":"h13","LBL":"h5"}),
        ]
        mrs.top = "h0"
        mrs.hcons = [
            FakeHCons("h0","qeq","h1"), FakeHCons("h10","qeq","h2"),
            FakeHCons("h11","qeq","h1"), FakeHCons("h12","qeq","h3"),
            FakeHCons("h13","qeq","h2"),
        ]
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s1", source_text="Every dog that chased a cat.",
            sentence_span=SourceSpan(0, 29), alternatives=[mrs],
        )
        interpretation = sentence["interpretations"][0]
        self.assertEqual(interpretation["scope_resolution"]["status"], "COMPLETE")
        self.assertEqual(interpretation["scope_readings"][0]["tree"]["restriction"]["node_type"], "QUANTIFIER")

    def test_declares_known_analysis_coverage_limits_explicitly(self):
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s1",
            source_text="The dog chase cat.",
            sentence_span=SourceSpan(0, 18),
            alternatives=[AnalyzerAlternative(FakeMRS())],
        )
        coverage = {
            item["dimension"]: item
            for item in sentence["interpretations"][0]["analysis_coverage"]
        }

        self.assertEqual(
            coverage["DISCOURSE_REFERENCE_RESOLUTION"]["status"],
            "NOT_PROVIDED",
        )
        self.assertEqual(
            coverage["FULL_QUANTIFIER_SCOPE"]["status"],
            "PARTIAL",
        )
        self.assertEqual(
            coverage["QUANTIFIER_VARIABLE_BINDINGS"]["status"],
            "AVAILABLE",
        )
        self.assertEqual(
            coverage["INTERROGATIVE_FORCE"]["status"],
            "PARTIAL",
        )
        self.assertEqual(
            coverage["CROSS_SENTENCE_RELATIONSHIPS"]["status"],
            "NOT_PROVIDED",
        )
        self.assertEqual(
            coverage["FRAGMENT_AND_ELLIPSIS_ANALYSIS"]["status"],
            "NOT_PROVIDED",
        )

    def test_missing_analyses_is_explicit_failure(self):
        sentence, metadata = adapt_mrs_alternatives(
            sentence_id="s1",
            source_text="Hello.",
            sentence_span=SourceSpan(0, 6),
            alternatives=[],
        )
        self.assertEqual(sentence["analysis_status"], "FAILED")
        self.assertEqual(sentence["interpretations"], [])
        self.assertEqual(metadata, [])
        self.assertEqual(sentence["diagnostics"][0]["code"], "NO_ANALYZER_ALTERNATIVES")


    def test_preserves_mrs_scope_constraints_and_native_predication_identity(self):
        mrs = FakeMRS()
        mrs.rels[0].label = "h1"
        mrs.hcons = [FakeHCons("h0", "qeq", "h1")]
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s1",
            source_text="The dog chase cat.",
            sentence_span=SourceSpan(0, 18),
            alternatives=[mrs],
        )
        extension = sentence["interpretations"][0]["analyzer_extensions"]["ACE_ERG_MRS"]
        self.assertEqual(extension["top_handle"], "h0")
        self.assertEqual(extension["index_variable"], "e1")
        self.assertEqual(
            extension["handle_constraints"],
            [{"hi": "h0", "relation": "qeq", "lo": "h1"}],
        )
        self.assertEqual(extension["predications"][0]["label"], "h1")
        self.assertEqual(extension["predications"][0]["native_arguments"]["ARG0"], "e1")

    def test_normalizes_grounded_top_qeq_scope_constraint_into_elr(self):
        mrs = FakeMRS()
        mrs.top = "h0"
        mrs.rels[0].label = "h1"
        mrs.hcons = [FakeHCons("h0", "qeq", "h1")]
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s1",
            source_text="The dog chase cat.",
            sentence_span=SourceSpan(0, 18),
            alternatives=[mrs],
        )
        interpretation = sentence["interpretations"][0]
        self.assertEqual(len(interpretation["relationships"]), 1)
        relationship = interpretation["relationships"][0]
        self.assertEqual(relationship["type"]["name"], "SCOPE_QEQ")
        self.assertEqual(relationship["type"]["namespace"], "ELR_LINGUISTIC")
        self.assertEqual(
            relationship["endpoints"]["source"],
            {"object_type": "CLAUSE", "object_id": "s1.I1.C1"},
        )
        self.assertEqual(
            relationship["endpoints"]["target"],
            {"object_type": "PREDICATE", "object_id": "s1.I1.P1"},
        )
        self.assertEqual(
            relationship["scope_constraint"]["interpretation"],
            "HANDLE_SCOPE_CONSTRAINT_ONLY",
        )

    def test_unmatched_qeq_handles_remain_only_in_analyzer_extension(self):
        mrs = FakeMRS()
        mrs.hcons = [FakeHCons("h9", "qeq", "h8")]
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s1",
            source_text="The dog chase cat.",
            sentence_span=SourceSpan(0, 18),
            alternatives=[mrs],
        )
        interpretation = sentence["interpretations"][0]
        self.assertEqual(interpretation["relationships"], [])
        self.assertEqual(
            interpretation["analyzer_extensions"]["ACE_ERG_MRS"]["handle_constraints"],
            [{"hi": "h9", "relation": "qeq", "lo": "h8"}],
        )

    def test_pronouns_remain_unresolved_and_quantifier_is_not_a_mention(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_see_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2"}),
            FakeEP("named", {"ARG0": "x1", "CARG": "Alice"}),
            FakeEP("pron", {"ARG0": "x2"}),
            FakeEP("pronoun_q", {"ARG0": "x2"}),
        ]
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s1",
            source_text="Alice saw her.",
            sentence_span=SourceSpan(0, 14),
            alternatives=[mrs],
        )
        interpretation = sentence["interpretations"][0]
        self.assertEqual(len(interpretation["entity_mentions"]), 2)
        pronoun = next(
            item for item in interpretation["entity_mentions"]
            if item["mention_type"]["name"] == "PRONOUN"
        )
        self.assertEqual(pronoun["reference_status"], "UNRESOLVED")
        self.assertNotIn("entity_reference_id", pronoun)
        event = interpretation["clauses"][0]["predicates"][0]
        pronoun_argument = next(
            item for item in event["arguments"]
            if item["value"].get("kind") == "ENTITY_MENTION"
            and item["value"]["mention_id"] == pronoun["mention_id"]
        )
        self.assertEqual(pronoun_argument["resolution_status"], "RESOLVED")


    def test_predicate_specific_extra_role_is_preserved(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_give_v_1", {
                "ARG0": "e1", "ARG1": "x1", "ARG2": "x2", "ARG3": "x3"
            }),
            FakeEP("named", {"ARG0": "x1", "CARG": "Asgore"}),
            FakeEP("_flower_n_1", {"ARG0": "x2"}),
            FakeEP("named", {"ARG0": "x3", "CARG": "Frisk"}),
        ]
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s1",
            source_text="Asgore gave Frisk a flower.",
            sentence_span=SourceSpan(0, 27),
            alternatives=[mrs],
        )
        event = sentence["interpretations"][0]["clauses"][0]["predicates"][0]
        self.assertEqual(
            [(item["analyzer_position"], item["role"]["name"])
             for item in event["arguments"]],
            [("ARG1", "SUBJECT"), ("ARG2", "OBJECT"), ("ARG3", "RECIPIENT")],
        )

    def test_unreviewed_predicate_keeps_analyzer_positions_unmapped(self):
        mrs = FakeMRS()
        mrs.rels[0] = FakeEP(
            "_open_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2"}
        )
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s1",
            source_text="The dog opens the door.",
            sentence_span=SourceSpan(0, 23),
            alternatives=[mrs],
        )
        event = sentence["interpretations"][0]["clauses"][0]["predicates"][0]
        self.assertEqual(
            [item["role"]["name"] for item in event["arguments"]],
            ["ARG1", "ARG2"],
        )
        self.assertEqual(
            [item["role"]["namespace"] for item in event["arguments"]],
            ["ACE_ERG", "ACE_ERG"],
        )

    def test_normalizes_erg_lexical_identity_without_losing_native_form(self):
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s1",
            source_text="The dog chase cat.",
            sentence_span=SourceSpan(0, 18),
            alternatives=[FakeMRS()],
        )
        interpretation = sentence["interpretations"][0]
        event = interpretation["clauses"][0]["predicates"][0]
        self.assertEqual(event["lemma"], "chase")
        self.assertEqual(event["surface_form"], "_chase_v_1")
        self.assertEqual(event["analyzer_lexical_identity"], "_chase_v_1")
        noun = next(item for item in interpretation["entity_mentions"]
                    if item["normalized_form"] == "dog")
        self.assertEqual(noun["surface_form"], "dog")
        self.assertEqual(noun["normalized_form"], "dog")
        self.assertEqual(noun["source_predicate_id"], "s1.I1.P2")


    def test_ace_erg_to_elr_to_cbit_supported_case(self):
        mrs = FakeMRS()
        mrs.variables["e1"]["PROG"] = "-"
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s1",
            source_text="The dog chase cat.",
            sentence_span=SourceSpan(0, 18),
            alternatives=[mrs],
        )
        results = format_sentence(sentence)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].status, "COMPLETE")
        value = results[0].cbit_inputs[0]
        self.assertEqual((value.subject, value.predicate, value.object),
                         ("DOG", "CHASE", "CAT"))
        self.assertEqual(value.modifier, "PAST")

    def test_empty_mrs_is_partial_not_complete(self):
        empty = type("EmptyMRS", (), {"rels": [], "variables": {}, "hcons": []})()
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s1",
            source_text="Hello.",
            sentence_span=SourceSpan(0, 6),
            alternatives=[empty],
        )
        self.assertEqual(sentence["analysis_status"], "PARTIAL")
        self.assertEqual(sentence["interpretations"][0]["analysis_status"], "PARTIAL")


    def _two_event_mrs(self, operator, arg1, arg2, hcons=None):
        mrs = FakeMRS()
        first = FakeEP(
            "_leave_v_1",
            {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2", "LBL": "h1"},
        )
        second = FakeEP(
            "_arrive_v_1",
            {"ARG0": "e2", "ARG1": "x3", "ARG2": "x4", "LBL": "h2"},
        )
        op = FakeEP(
            operator,
            {"ARG0": "e3", "ARG1": arg1, "ARG2": arg2, "LBL": "h3"},
        )
        mrs.rels = [first, second, op]
        mrs.hcons = hcons or [
            FakeHCons("h10", "qeq", "h1"),
            FakeHCons("h20", "qeq", "h2"),
        ]
        mrs.variables.update({"e1": {"TENSE": "past"}, "e2": {"TENSE": "past"}})
        return mrs

    def _event_relationship(self, mrs, source_text="Two events."):
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s-rel",
            source_text=source_text,
            sentence_span=SourceSpan(0, len(source_text)),
            alternatives=[mrs],
        )
        return sentence["interpretations"][0]

    def test_normalizes_conditional_condition_to_result_direction(self):
        mrs = self._two_event_mrs("_if_x_then", "h10", "h20")
        interpretation = self._event_relationship(mrs)
        relation = next(
            item for item in interpretation["relationships"]
            if item["type"]["name"] == "CONDITION_RESULT"
        )
        self.assertEqual(
            relation["endpoints"]["source"]["object_id"], "s-rel.I1.P2"
        )
        self.assertEqual(
            relation["endpoints"]["target"]["object_id"], "s-rel.I1.P1"
        )

    def test_normalizes_cause_to_effect_direction(self):
        mrs = self._two_event_mrs("_because_x", "h10", "h20")
        interpretation = self._event_relationship(mrs)
        relation = next(
            item for item in interpretation["relationships"]
            if item["type"]["name"] == "CAUSES"
        )
        self.assertEqual(
            relation["endpoints"]["source"]["object_id"], "s-rel.I1.P2"
        )
        self.assertEqual(
            relation["endpoints"]["target"]["object_id"], "s-rel.I1.P1"
        )

    def test_normalizes_before_and_after_with_distinct_temporal_direction(self):
        before = self._event_relationship(
            self._two_event_mrs("_before_x_h", "h10", "h20")
        )
        before_relation = next(
            item for item in before["relationships"]
            if item["type"]["name"] == "BEFORE"
        )
        self.assertEqual(
            before_relation["endpoints"]["source"]["object_id"], "s-rel.I1.P1"
        )
        self.assertEqual(
            before_relation["endpoints"]["target"]["object_id"], "s-rel.I1.P2"
        )

        after = self._event_relationship(
            self._two_event_mrs("_after_x_h", "h10", "h20")
        )
        after_relation = next(
            item for item in after["relationships"]
            if item["type"]["name"] == "BEFORE"
        )
        self.assertEqual(
            after_relation["endpoints"]["source"]["object_id"], "s-rel.I1.P2"
        )
        self.assertEqual(
            after_relation["endpoints"]["target"]["object_id"], "s-rel.I1.P1"
        )

    def test_unresolved_event_operator_endpoints_are_reported_not_guessed(self):
        mrs = self._two_event_mrs(
            "_because_x",
            "h10",
            "h20",
            hcons=[
                FakeHCons("h10", "qeq", "h1"),
                FakeHCons("h10", "qeq", "h2"),
                FakeHCons("h20", "qeq", "h2"),
            ],
        )
        interpretation = self._event_relationship(mrs)
        self.assertFalse(any(
            item["type"]["name"] == "CAUSES"
            for item in interpretation["relationships"]
        ))
        self.assertTrue(any(
            item["code"] == "UNRESOLVED_EVENT_RELATIONSHIP"
            for item in interpretation["diagnostics"]
        ))

    def test_normalizes_embedded_event_argument_without_assigning_a_universal_role(self):
        mrs = FakeMRS()
        parent = FakeEP(
            "_say_v_1",
            {"ARG0": "e1", "ARG1": "x1", "ARG2": "h20", "LBL": "h1"},
        )
        child = FakeEP(
            "_arrive_v_1",
            {"ARG0": "e2", "ARG1": "x2", "ARG2": "x3", "LBL": "h2"},
        )
        mrs.rels = [parent, child]
        mrs.hcons = [FakeHCons("h20", "qeq", "h2")]
        interpretation = self._event_relationship(mrs)
        relation = next(
            item for item in interpretation["relationships"]
            if item["type"]["name"] == "EMBEDDED_EVENT_ARGUMENT"
        )
        self.assertEqual(
            relation["endpoints"]["source"]["object_id"], "s-rel.I1.P1"
        )
        self.assertEqual(
            relation["endpoints"]["target"]["object_id"], "s-rel.I1.P2"
        )
        self.assertEqual(relation["analyzer_argument_position"], "ARG2")


    def test_adapter_to_formatter_preserves_and_formats_two_causally_linked_events(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_chase_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2"}),
            FakeEP("_give_v_1", {"ARG0": "e2", "ARG1": "x3", "ARG2": "x4"}),
            FakeEP("_dog_n_1", {"ARG0": "x1"}),
            FakeEP("_cat_n_1", {"ARG0": "x2"}),
            FakeEP("_alice_n_1", {"ARG0": "x3"}),
            FakeEP("_book_n_1", {"ARG0": "x4"}),
            FakeEP("_because_x", {"ARG0": "e3", "ARG1": "e2", "ARG2": "e1"}),
        ]
        mrs.variables = {
            "e1": {"TENSE": "past", "PROG": "-"},
            "e2": {"TENSE": "past", "PROG": "-"},
        }
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s-cause",
            source_text="The dog chased the cat because Alice gave a book.",
            sentence_span=SourceSpan(0, 49),
            alternatives=[mrs],
        )
        result = format_sentence(sentence)[0]
        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual(len(result.cbit_inputs), 2)
        self.assertEqual(
            [value.predicate for value in result.cbit_inputs],
            ["CHASE", "GIVE"],
        )
        self.assertEqual(len(result.relationships), 1)
        self.assertEqual(result.relationships[0].relationship_type, "CAUSES")


    def test_quantifier_bindings_and_restriction_body_scope_constraints_are_explicit(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_bark_v_1", {"ARG0": "e1", "ARG1": "x1", "LBL": "h1"}),
            FakeEP("_dog_n_1", {"ARG0": "x1", "LBL": "h2"}),
            FakeEP("_every_q", {"ARG0": "x1", "RSTR": "h10", "BODY": "h11", "LBL": "h3"}),
        ]
        mrs.hcons = [
            FakeHCons("h0", "qeq", "h1"),
            FakeHCons("h10", "qeq", "h2"),
            FakeHCons("h11", "qeq", "h1"),
        ]
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s-quant",
            source_text="Every dog barks.",
            sentence_span=SourceSpan(0, 16),
            alternatives=[mrs],
        )
        interpretation = sentence["interpretations"][0]
        binding = interpretation["quantifier_bindings"][0]
        self.assertEqual(binding["quantifier_lexical_identity"], "_every_q")
        self.assertEqual(binding["bound_variable"], "x1")
        self.assertEqual(binding["bound_predicate_ids"], ["s-quant.I1.P2"])
        self.assertEqual(binding["binding_status"], "IDENTIFIED")
        quantifier_scope = [
            item for item in interpretation["relationships"]
            if item["type"]["name"] == "SCOPE_QEQ"
            and item["scope_constraint"].get("operator_type") == "QUANTIFIER"
        ]
        self.assertEqual(
            {item["scope_constraint"]["source_argument_role"] for item in quantifier_scope},
            {"RSTR", "BODY"},
        )
        self.assertTrue(all(
            item["scope_constraint"]["interpretation"] == "QUANTIFIER_HANDLE_CONSTRAINT_ONLY"
            for item in quantifier_scope
        ))

    def test_negation_scope_is_preserved_as_an_operator_link_not_a_positive_assertion(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_leave_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2", "LBL": "h1"}),
            FakeEP("neg", {"ARG0": "e2", "ARG1": "h20", "LBL": "h2"}),
        ]
        mrs.hcons = [FakeHCons("h20", "qeq", "h1")]
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s-neg",
            source_text="The person did not leave.",
            sentence_span=SourceSpan(0, 25),
            alternatives=[mrs],
        )
        interpretation = sentence["interpretations"][0]
        negation = next(
            item for item in interpretation["relationships"]
            if item["type"]["name"] == "NEGATION_SCOPE"
        )
        self.assertEqual(negation["endpoints"]["source"]["object_id"], "s-neg.I1.P2")
        self.assertEqual(negation["endpoints"]["target"]["object_id"], "s-neg.I1.P1")
        self.assertEqual(
            negation["scope_constraint"]["interpretation"],
            "UNDERSPECIFIED_OPERATOR_SCOPE_ONLY",
        )
        formatted = format_sentence(sentence)[0]
        self.assertEqual(formatted.status, "NEEDS_REVIEW")
        self.assertEqual(formatted.cbit_inputs, ())

    def test_direct_question_force_creates_interrogative_structure(self):
        mrs = FakeMRS()
        mrs.variables["e1"]["SF"] = "ques"
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s-question",
            source_text="Did the dog bark?",
            sentence_span=SourceSpan(0, 17),
            alternatives=[mrs],
        )
        clause = sentence["interpretations"][0]["clauses"][0]
        self.assertEqual(
            clause["interrogative_structure"]["question_type"],
            "UNKNOWN",
        )
        self.assertEqual(
            clause["interrogative_structure"]["scope"],
            {"object_type": "CLAUSE", "object_id": "s-question.I1.C1"},
        )
        self.assertFalse(clause["interrogative_structure"]["embedded"])
        self.assertEqual(clause["interrogative_structure"]["sentence_force"], "ques")
        formatted = format_sentence(sentence)[0]
        self.assertEqual(formatted.status, "NEEDS_REVIEW")
        self.assertIn("UNSUPPORTED_INTERROGATIVE", {issue.code for issue in formatted.issues})

    def test_modal_scope_is_preserved_without_becoming_a_cbit_qualifier(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_rain_v_1", {"ARG0": "e1", "ARG1": "i1", "LBL": "h1"}),
            FakeEP("_probable_a_1", {"ARG0": "e2", "ARG1": "h20", "LBL": "h2"}),
        ]
        mrs.hcons = [FakeHCons("h20", "qeq", "h1")]
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s-modal",
            source_text="It probably rains.",
            sentence_span=SourceSpan(0, len("It probably rains.")),
            alternatives=[mrs],
        )
        interpretation = sentence["interpretations"][0]
        modal_scope = next(
            item for item in interpretation["relationships"]
            if item["type"]["name"] == "MODALITY_SCOPE"
        )
        self.assertEqual(modal_scope["scope_constraint"]["operator_type"], "MODALITY")
        modal_predicate = next(
            item for item in interpretation["clauses"][0]["predicates"]
            if item["surface_form"] == "_probable_a_1"
        )
        self.assertEqual(modal_predicate["analysis_category"], "SCOPAL_OPERATOR")
        formatted = format_sentence(sentence)[0]
        self.assertEqual(formatted.status, "NEEDS_REVIEW")
        self.assertEqual(formatted.cbit_inputs, ())


    def test_wh_question_preserves_candidate_without_guessing_event_link(self):
        mrs = FakeMRS()
        mrs.variables["e1"]["SF"] = "ques"
        mrs.rels.append(FakeEP("which_q", {
            "ARG0": "x3", "RSTR": "h30", "BODY": "h31",
        }, 0, 5))
        sentence, _ = adapt_mrs_alternatives(
            sentence_id="s-wh",
            source_text="Which dog barked?",
            sentence_span=SourceSpan(0, 17),
            alternatives=[mrs],
        )
        structure = sentence["interpretations"][0]["clauses"][0]["interrogative_structure"]
        self.assertEqual(structure["question_type"], "UNKNOWN")
        self.assertEqual(len(structure["interrogative_elements"]), 1)
        self.assertEqual(
            structure["interrogative_elements"][0]["role"]["name"],
            "WH_QUANTIFIER",
        )
        self.assertIsNone(structure["interrogative_elements"][0]["answer_slot"])
        self.assertEqual(
            structure["interrogative_elements"][0]["resolution_status"],
            "UNRESOLVED",
        )



    def test_flat_quantifier_scope_enumerates_both_readings(self):
        mrs = FakeMRS()
        mrs.rels = [
            FakeEP("_chase_v_1", {"ARG0":"e1","ARG1":"x1","ARG2":"x2","LBL":"h1"}),
            FakeEP("_dog_n_1", {"ARG0":"x1","LBL":"h2"}),
            FakeEP("_cat_n_1", {"ARG0":"x2","LBL":"h3"}),
            FakeEP("_every_q", {"ARG0":"x1","RSTR":"h10","BODY":"h11","LBL":"h4"}),
            FakeEP("_a_q", {"ARG0":"x2","RSTR":"h12","BODY":"h13","LBL":"h5"}),
        ]
        mrs.hcons = [FakeHCons("h0","qeq","h1"),FakeHCons("h10","qeq","h2"),
            FakeHCons("h11","qeq","h1"),FakeHCons("h12","qeq","h3"),FakeHCons("h13","qeq","h1")]
        sentence,_=adapt_mrs_alternatives(sentence_id="s-quant-scope",
            source_text="Every dog chased a cat.",sentence_span=SourceSpan(0,len("Every dog chased a cat.")),alternatives=[mrs])
        result=sentence["interpretations"][0]
        self.assertEqual(result["scope_resolution"]["status"],"COMPLETE")
        self.assertTrue(result["scope_resolution"]["enumeration_complete"])
        self.assertEqual(len(result["scope_readings"]),2)
        self.assertEqual({tuple(x["quantifier_order"]) for x in result["scope_readings"]},
            {("s-quant-scope.I1.P4","s-quant-scope.I1.P5"),("s-quant-scope.I1.P5","s-quant-scope.I1.P4")})

    def test_unsupported_quantifier_scope_is_not_guessed(self):
        mrs=FakeMRS()
        mrs.rels=[FakeEP("_chase_v_1",{"ARG0":"e1","ARG1":"x1","LBL":"h1"}),
            FakeEP("_dog_n_1",{"ARG0":"x1","LBL":"h2"}),
            FakeEP("_every_q",{"ARG0":"x1","RSTR":"h10","BODY":"h11","LBL":"h3"}),
            FakeEP("_neg_a_1",{"ARG0":"e2","ARG1":"h20","LBL":"h4"})]
        mrs.hcons=[FakeHCons("h0","qeq","h1"),FakeHCons("h10","qeq","h2"),
            FakeHCons("h11","qeq","h1"),FakeHCons("h20","qeq","h1")]
        sentence,_=adapt_mrs_alternatives(sentence_id="s-quant-unsupported",
            source_text="Every dog did not chase.",sentence_span=SourceSpan(0,len("Every dog did not chase.")),alternatives=[mrs])
        result=sentence["interpretations"][0]
        self.assertEqual(result["scope_resolution"]["status"],"UNSUPPORTED_STRUCTURE")
        self.assertEqual(result["scope_readings"],[])
        self.assertIn("SCOPE_RESOLUTION_UNSUPPORTED",{x["code"] for x in result["diagnostics"]})

if __name__ == "__main__":
    unittest.main()
