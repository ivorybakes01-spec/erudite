from __future__ import annotations

import unittest

from eru.translation.ace_pipeline import (
    render_console_report,
    segment_document,
    translate_text,
)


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
            FakeEP("_chase_v_1", {"ARG0": "e1", "ARG1": "x1", "ARG2": "x2", "LBL": "h1"}, 8, 14),
            FakeEP("_dog_n_1", {"ARG0": "x1"}, 4, 7),
            FakeEP("_cat_n_1", {"ARG0": "x2"}, 19, 22),
            FakeEP("_the_q", {"ARG0": "x1"}),
            FakeEP("_the_q", {"ARG0": "x2"}),
        ]
        self.variables = {"e1": {"SF": "prop", "TENSE": tense, "MOOD": "indicative", "PROG": "-", "PERF": "-"}}
        self.hcons = [FakeHCons("h0", "qeq", "h1")]
        self.top = "h0"
        self.index = "e1"


class FakeResult:
    def __init__(self, mrs, score=None):
        self._mrs = mrs
        self._score = score

    def mrs(self):
        return self._mrs

    def get(self, key, default=None):
        return self._score if key == "score" else default


class FakeResponse:
    def __init__(self, results):
        self._results = results

    def results(self):
        return self._results


class FakeParser:
    def __init__(self, responses=None, error=None):
        self.responses = list(responses or [])
        self.error = error
        self.inputs = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def interact(self, text):
        self.inputs.append(text)
        if self.error is not None:
            raise self.error
        return self.responses.pop(0)


class ACEPipelineTests(unittest.TestCase):
    def test_segmenter_preserves_paragraphs_and_absolute_sentence_spans(self):
        text = "Dr. Ada writes. She reads 3.14 pages!\n\nA second paragraph."
        paragraphs = segment_document(text)

        self.assertEqual(len(paragraphs), 2)
        self.assertEqual(
            [span.extract(text) for span in paragraphs[0].sentences],
            ["Dr. Ada writes.", "She reads 3.14 pages!"],
        )
        self.assertEqual(
            [span.extract(text) for span in paragraphs[1].sentences],
            ["A second paragraph."],
        )
        self.assertEqual(
            paragraphs[1].sentences[0].start,
            text.index("A second paragraph."),
        )

    def test_segmenter_keeps_unpunctuated_text_as_one_sentence(self):
        text = "A short heading\nwith a continuation"
        paragraphs = segment_document(text)
        self.assertEqual(len(paragraphs), 1)
        self.assertEqual(len(paragraphs[0].sentences), 1)
        self.assertEqual(paragraphs[0].sentences[0].extract(text), text)

    def test_end_to_end_pipeline_builds_valid_elr_and_cbit_draft(self):
        parser = FakeParser([FakeResponse([FakeResult(FakeMRS(), -1.25)])])

        report = translate_text(
            "The dog chased the cat.",
            grammar="/fake/erg.dat",
            ace_executable="/fake/ace",
            analyzer_factory=lambda grammar, executable: parser,
        )

        self.assertTrue(report.valid, report.validation_issues)
        self.assertIsNotNone(report.formatting)
        self.assertEqual(report.elr.document_id, "document-1")
        self.assertEqual(len(report.elr.sentences), 1)
        sentence = report.elr.sentences[0]
        self.assertEqual(sentence["analysis_status"], "COMPLETE")
        self.assertEqual(len(sentence["interpretations"]), 1)
        self.assertEqual(
            sentence["interpretations"][0]["parser_preference"]["rank"], 1
        )
        self.assertEqual(parser.inputs, ["The dog chased the cat."])

        formatting = report.formatting
        self.assertEqual(formatting.analysis_status, "COMPLETE")
        self.assertEqual(formatting.formatting_status, "COMPLETE")
        interpretation = formatting.sentences[0].interpretations[0]
        self.assertEqual(interpretation.status, "COMPLETE")
        self.assertEqual(len(interpretation.cbit_inputs), 1)
        cbit = interpretation.cbit_inputs[0]
        self.assertEqual(cbit.subject, "DOG")
        self.assertEqual(cbit.predicate, "CHASE")
        self.assertEqual(cbit.object, "CAT")
        self.assertEqual(cbit.modifier, "PAST")
        event_features = sentence["interpretations"][0]["clauses"][0]["predicates"][0]["features"]
        self.assertEqual(
            {item["name"]: item["value"] for item in event_features},
            {"SF": "prop", "TENSE": "past", "MOOD": "indicative", "PROG": "-", "PERF": "-"},
        )
        self.assertTrue(any(
            entry.element_type == "ANALYZER_ATTEMPT"
            for entry in formatting.accounting
        ))

    def test_all_ace_alternatives_are_preserved_without_selection(self):
        parser = FakeParser([FakeResponse([
            FakeResult(FakeMRS(), -1.0),
            FakeResult(FakeMRS("pres"), -2.0),
        ])])

        report = translate_text(
            "The dog chased the cat.",
            grammar="/fake/erg.dat",
            analyzer_factory=lambda grammar, executable: parser,
        )

        sentence = report.elr.sentences[0]
        self.assertEqual(len(sentence["interpretations"]), 2)
        self.assertEqual(
            [item["parser_preference"]["rank"] for item in sentence["interpretations"]],
            [1, 2],
        )
        self.assertEqual(
            [item["parser_preference"]["score"] for item in sentence["interpretations"]],
            [-1.0, -2.0],
        )
        self.assertEqual(len(report.formatting.sentences[0].interpretations), 2)

    def test_no_parse_is_reported_as_analysis_failure_not_fake_cbit(self):
        parser = FakeParser([FakeResponse([])])
        report = translate_text(
            "A sentence ACE cannot parse.",
            grammar="/fake/erg.dat",
            analyzer_factory=lambda grammar, executable: parser,
        )

        self.assertTrue(report.valid, report.validation_issues)
        sentence = report.elr.sentences[0]
        self.assertEqual(sentence["analysis_status"], "FAILED")
        self.assertEqual(sentence["interpretations"], [])
        self.assertEqual(
            report.elr.data["analyzer_metadata"][0]["outcome"],
            "FAILED",
        )
        self.assertIn(
            "ACE_NO_USABLE_PARSE",
            {item["code"] for item in sentence["diagnostics"]},
        )
        self.assertEqual(
            report.formatting.sentences[0].formatting_status,
            "UNREPRESENTABLE",
        )
        self.assertEqual(
            report.formatting.sentences[0].interpretations[0].cbit_inputs,
            (),
        )

    def test_sentence_level_analyzer_error_does_not_abort_other_sentences(self):
        parser = FakeParser([
            FakeResponse([FakeResult(FakeMRS())]),
            RuntimeError("synthetic parser failure"),
        ])

        class TwoSentenceParser(FakeParser):
            def interact(self, text):
                self.inputs.append(text)
                response = self.responses.pop(0)
                if isinstance(response, Exception):
                    raise response
                return response

        parser = TwoSentenceParser([
            FakeResponse([FakeResult(FakeMRS())]),
            RuntimeError("synthetic parser failure"),
        ])
        report = translate_text(
            "The dog chased the cat. The next sentence fails.",
            grammar="/fake/erg.dat",
            analyzer_factory=lambda grammar, executable: parser,
        )

        self.assertEqual(len(report.elr.sentences), 2)
        self.assertEqual(
            [item["analysis_status"] for item in report.elr.sentences],
            ["COMPLETE", "FAILED"],
        )
        self.assertEqual(
            [item.analysis_status for item in report.formatting.sentences],
            ["COMPLETE", "FAILED"],
        )

    def test_parser_startup_failure_is_recorded_for_every_sentence(self):
        def fail_to_start(grammar, executable):
            raise RuntimeError("ACE executable unavailable")

        report = translate_text(
            "First sentence. Second sentence.",
            grammar="/fake/erg.dat",
            analyzer_factory=fail_to_start,
        )

        self.assertTrue(report.valid, report.validation_issues)
        self.assertEqual(
            [item["analysis_status"] for item in report.elr.sentences],
            ["FAILED", "FAILED"],
        )
        self.assertEqual(len(report.elr.data["analyzer_metadata"]), 2)
        self.assertTrue(all(
            item["outcome"] == "FAILED"
            for item in report.elr.data["analyzer_metadata"]
        ))

    def test_empty_document_does_not_start_ace_and_remains_valid(self):
        def unexpected_start(grammar, executable):
            raise AssertionError("ACE should not start for empty input")

        report = translate_text(
            " \n\n ",
            grammar="/fake/erg.dat",
            analyzer_factory=unexpected_start,
        )

        self.assertTrue(report.valid, report.validation_issues)
        self.assertEqual(report.elr.sentences, [])
        self.assertEqual(report.elr.paragraphs, [])
        self.assertEqual(report.formatting.analysis_status, "UNKNOWN")

    def test_console_summary_shows_cbit_drafts_without_full_json(self):
        parser = FakeParser([FakeResponse([FakeResult(FakeMRS())])])
        report = translate_text(
            "The dog chased the cat.",
            grammar="/fake/erg.dat",
            analyzer_factory=lambda grammar, executable: parser,
        )
        summary = render_console_report(report, "The dog chased the cat.")
        self.assertIn("CBit formatting: COMPLETE", summary)
        self.assertIn("(DOG CHASE CAT MODIFIER=PAST)", summary)
        self.assertNotIn('"schema_version"', summary)

    def test_report_json_contains_elr_and_separate_formatting_status(self):
        parser = FakeParser([FakeResponse([FakeResult(FakeMRS())])])
        report = translate_text(
            "The dog chased the cat.",
            grammar="/fake/erg.dat",
            analyzer_factory=lambda grammar, executable: parser,
        )

        payload = report.to_dict()
        self.assertIn("elr", payload)
        self.assertIn("formatting", payload)
        self.assertIn("validation_issues", payload)
        self.assertEqual(
            payload["formatting"]["formatting_status"],
            "COMPLETE",
        )
        self.assertEqual(
            payload["formatting"]["sentences"][0]["formatting_status"],
            "COMPLETE",
        )


if __name__ == "__main__":
    unittest.main()
