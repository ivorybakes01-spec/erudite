from __future__ import annotations

import unittest

from eru.translation.ace_erg_adapter import (
    AnalyzerAlternative,
    adapt_mrs_alternatives,
)
from eru.translation.elr import SourceSpan


class FakeEP:
    def __init__(self, predicate, args, cfrom=None, cto=None):
        self.predicate = predicate
        self.args = args
        self.label = args.get("LBL")
        self.lnk = type("Link", (), {"cfrom": cfrom, "cto": cto})()


class FakeMRS:
    def __init__(self, tense="past"):
        self.rels = [
            FakeEP("_chase_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2"}, 4, 10),
            FakeEP("_dog_n_1", {"ARG0": "x1"}, 0, 3),
            FakeEP("_cat_n_1", {"ARG0": "x2"}, 11, 14),
        ]
        self.variables = {"e1": {"TENSE": tense, "PROG": "+"}}
        self.hcons = []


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
        self.assertEqual(
            [argument["analyzer_position"] for argument in event["arguments"]],
            ["ARG1", "ARG2"],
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
        self.assertEqual(event["source_spans"][0]["start"], 12)
        self.assertEqual(event["source_spans"][0]["end"], 18)
        self.assertEqual(event["span_precision"], "TOKEN_ALIGNED")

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


if __name__ == "__main__":
    unittest.main()
