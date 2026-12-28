from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from importlib.util import find_spec

if find_spec("torch") is None:
    raise unittest.SkipTest("optional neural tests require PyTorch; install requirements-neural.txt")
from unittest.mock import patch

from eru.neural.evaluate_cbit_benchmark import (
    _wilson_interval,
    evaluate,
    load_benchmark,
)
from eru.neural.cbit_pointer import parse_pointer_target


TARGET = (
    "ACT:\nASSERTION\n\nCBITS:\n"
    "SUBJECT=ALICE\n"
    "PREDICATE=READ\n"
    "OBJECT=BOOK\n"
    "FOURTH=NOTAPPLICABLEPARTCBIT\n"
    "MODIFIER=NOTAPPLICABLEPARTCBIT"
)


class CBitBenchmarkTests(unittest.TestCase):
    def test_review_set_is_reviewed_and_all_targets_parse(self) -> None:
        benchmark_path = (
            Path(__file__).resolve().parents[2]
            / "data"
            / "english_to_cbit_benchmark"
            / "review_set_v1.jsonl"
        )
        with patch("eru.neural.evaluate_cbit_benchmark.TRAINING_CORPORA", ()):
            rows = load_benchmark(benchmark_path)

        self.assertEqual(len(rows), 25)
        self.assertEqual(
            sum(row["review_status"] == "reviewed" for row in rows),
            25,
        )
        self.assertEqual(
            sum(row["review_status"] == "draft_pending_review" for row in rows),
            0,
        )
        arrival = next(row for row in rows if row["id"] == "review-v1-intransitive-003")
        arrival_record = parse_pointer_target(
            arrival["id"], "test", arrival["id"], arrival["english"], arrival["target"]
        )
        self.assertEqual(arrival_record.frames[0].modifier, "FUTURE")
        self.assertEqual((arrival_record.frames[1].predicate, arrival_record.frames[1].object),
                         ("TIME", "BEFORE_NOON"))
        self.assertEqual(arrival_record.links[0].role, "TIME")
        footbridge = next(row for row in rows if row["id"] == "review-v1-tense-001")
        footbridge_record = parse_pointer_target(
            footbridge["id"], "test", footbridge["id"], footbridge["english"], footbridge["target"]
        )
        self.assertEqual(footbridge_record.frames[0].object, "FOOTBRIDGE")
        self.assertEqual(footbridge_record.frames[0].modifier, "FUTURE")
        self.assertEqual(
            [(frame.predicate, frame.object) for frame in footbridge_record.frames[1:]],
            [("MATERIAL", "CEDAR"), ("TIME", "TOMORROW")],
        )
        self.assertEqual([link.role for link in footbridge_record.links],
                         ["PROPERTY_OF", "TIME"])
        bicycle = next(row for row in rows if row["id"] == "review-v1-tense-002")
        bicycle_record = parse_pointer_target(
            bicycle["id"], "test", bicycle["id"], bicycle["english"], bicycle["target"]
        )
        self.assertEqual(bicycle_record.frames[0].object, "BICYCLE")
        self.assertEqual(bicycle_record.frames[0].modifier, "PAST")
        self.assertEqual(
            [(frame.predicate, frame.object) for frame in bicycle_record.frames[1:]],
            [("AGE", "OLD"), ("TIME", "YESTERDAY")],
        )
        self.assertEqual([link.role for link in bicycle_record.links],
                         ["PROPERTY_OF", "TIME"])
        recording = next(row for row in rows if row["id"] == "review-v1-tense-003")
        recording_record = parse_pointer_target(
            recording["id"], "test", recording["id"], recording["english"], recording["target"]
        )
        self.assertEqual(recording_record.frames[0].object, "RECORDING")
        self.assertEqual(recording_record.frames[0].modifier, "PROGRESSIVE")
        self.assertEqual(
            [(frame.predicate, frame.object) for frame in recording_record.frames[1:]],
            [("TYPE", "FIELD"), ("TIME", "NOW")],
        )
        self.assertEqual([link.role for link in recording_record.links],
                         ["PROPERTY_OF", "TIME"])
        folded_map = next(row for row in rows if row["id"] == "review-v1-role-001")
        folded_map_record = parse_pointer_target(
            folded_map["id"], "test", folded_map["id"], folded_map["english"], folded_map["target"]
        )
        self.assertEqual(folded_map_record.frames[0].object, "MAP")
        self.assertEqual(folded_map_record.frames[0].fourth_role, "RECIPIENT")
        self.assertEqual(folded_map_record.frames[0].fourth_value, "NIKO")
        self.assertEqual((folded_map_record.frames[1].predicate, folded_map_record.frames[1].object),
                         ("STATE", "FOLDED"))
        self.assertEqual(folded_map_record.links[0].role, "PROPERTY_OF")
        silver_camera = next(row for row in rows if row["id"] == "review-v1-role-002")
        silver_camera_record = parse_pointer_target(
            silver_camera["id"], "test", silver_camera["id"], silver_camera["english"], silver_camera["target"]
        )
        self.assertEqual(silver_camera_record.frames[0].object, "CAMERA")
        self.assertEqual(silver_camera_record.frames[0].fourth_role, "SOURCE")
        self.assertEqual(silver_camera_record.frames[0].fourth_value, "LINA")
        self.assertEqual((silver_camera_record.frames[1].predicate, silver_camera_record.frames[1].object),
                         ("MATERIAL", "SILVER"))
        self.assertEqual(silver_camera_record.links[0].role, "PROPERTY_OF")
        woven_basket = next(row for row in rows if row["id"] == "review-v1-role-003")
        woven_basket_record = parse_pointer_target(
            woven_basket["id"], "test", woven_basket["id"], woven_basket["english"], woven_basket["target"]
        )
        self.assertEqual(woven_basket_record.frames[0].subject, "BASKET")
        self.assertEqual(
            (woven_basket_record.frames[1].predicate, woven_basket_record.frames[1].object),
            ("CONSTRUCTION", "WOVEN"),
        )
        self.assertEqual(woven_basket_record.links[0].target_endpoint, "SUBJECT")
        painted_mural = next(row for row in rows if row["id"] == "review-v1-role-004")
        painted_mural_record = parse_pointer_target(
            painted_mural["id"], "test", painted_mural["id"], painted_mural["english"], painted_mural["target"]
        )
        self.assertEqual(painted_mural_record.frames[0].fourth_role, "RESULT_COLOR")
        self.assertEqual(painted_mural_record.frames[0].fourth_value, "EMERALD")
        wool_glove = next(row for row in rows if row["id"] == "review-v1-question-001")
        wool_glove_record = parse_pointer_target(
            wool_glove["id"], "test", wool_glove["id"], wool_glove["english"], wool_glove["target"]
        )
        self.assertEqual(wool_glove_record.act, "QUESTION")
        self.assertEqual(wool_glove_record.frames[0].object, "GLOVE")
        self.assertEqual(wool_glove_record.frames[0].modifier, "PAST")
        self.assertEqual((wool_glove_record.frames[1].predicate, wool_glove_record.frames[1].object),
                         ("MATERIAL", "WOOL"))
        telescope = next(row for row in rows if row["id"] == "review-v1-question-002")
        telescope_record = parse_pointer_target(
            telescope["id"], "test", telescope["id"], telescope["english"], telescope["target"]
        )
        self.assertEqual(telescope_record.act, "QUESTION")
        self.assertEqual(telescope_record.frames[0].modifier, "FUTURE")
        self.assertEqual((telescope_record.frames[1].predicate, telescope_record.frames[1].object),
                         ("TIME", "TOMORROW"))
        self.assertEqual(telescope_record.links[0].role, "TIME")
        shutters = next(row for row in rows if row["id"] == "review-v1-question-003")
        shutters_record = parse_pointer_target(
            shutters["id"], "test", shutters["id"], shutters["english"], shutters["target"]
        )
        self.assertEqual(shutters_record.act, "QUESTION")
        self.assertEqual(shutters_record.frames[0].modifier, "PROGRESSIVE")
        self.assertEqual((shutters_record.frames[1].predicate, shutters_record.frames[1].object),
                         ("AMOUNTNUM", "MULTIPLE"))
        self.assertEqual((shutters_record.frames[2].predicate, shutters_record.frames[2].object),
                         ("TIME", "NOW"))
        self.assertEqual([link.role for link in shutters_record.links],
                         ["PROPERTY_OF", "TIME"])
        report = next(row for row in rows if row["id"] == "review-v1-content-001")
        report_record = parse_pointer_target(
            report["id"], "test", report["id"], report["english"], report["target"]
        )
        self.assertEqual(report_record.frames[0].predicate, "TELL")
        self.assertEqual(report_record.frames[1].predicate, "ARRIVE")
        self.assertEqual(report_record.links[0].role, "CONTENT")
        relative = next(row for row in rows if row["id"] == "review-v1-relative-001")
        relative_record = parse_pointer_target(
            relative["id"], "test", relative["id"], relative["english"], relative["target"]
        )
        self.assertEqual(relative_record.frames[0].object, "BIRD")
        self.assertEqual(
            [(frame.predicate, frame.object) for frame in relative_record.frames[1:]],
            [("SPECIES", "HERON"), ("CATCH", "FISH"), ("SPECIES", "MINNOW")],
        )
        self.assertEqual(
            [link.role for link in relative_record.links],
            ["PROPERTY_OF", "RELATIVE", "PROPERTY_OF"],
        )
        self.assertEqual(
            [link.target_endpoint for link in relative_record.links],
            ["OBJECT", "OBJECT", "OBJECT"],
        )
        coordination = next(row for row in rows if row["id"] == "review-v1-coordination-001")
        coordination_record = parse_pointer_target(
            coordination["id"], "test", coordination["id"], coordination["english"], coordination["target"]
        )
        self.assertEqual(
            [(frame.predicate, frame.object) for frame in coordination_record.frames],
            [("OPEN", "CABINET"), ("CARRY", "MAP"), ("STATE", "FOLDED")],
        )
        self.assertEqual([link.role for link in coordination_record.links],
                         ["COORDINATION", "PROPERTY_OF"])
        coordination_props = next(row for row in rows if row["id"] == "review-v1-coordination-002")
        coordination_props_record = parse_pointer_target(
            coordination_props["id"], "test", coordination_props["id"],
            coordination_props["english"], coordination_props["target"]
        )
        self.assertEqual(coordination_props_record.frames[0].object, "TABLE")
        self.assertEqual(
            (coordination_props_record.frames[2].predicate, coordination_props_record.frames[2].object),
            ("SIZE", "SMALL"),
        )
        self.assertEqual(coordination_props_record.frames[1].fourth_role, "RESULT_COLOR")
        self.assertEqual([link.role for link in coordination_props_record.links],
                         ["COORDINATION", "PROPERTY_OF"])
        conditional = next(row for row in rows if row["id"] == "review-v1-out-001")
        conditional_record = parse_pointer_target(
            conditional["id"], "test", conditional["id"], conditional["english"], conditional["target"]
        )
        self.assertEqual(conditional["expected_status"], "TRANSLATE")
        self.assertEqual(conditional_record.frames[0].predicate, "ARRIVE")
        self.assertEqual(conditional_record.frames[1].predicate, "OPEN")
        self.assertEqual(
            (conditional_record.frames[2].subject, conditional_record.frames[2].predicate),
            ("IF", "CONDITIONAL"),
        )
        self.assertEqual([link.role for link in conditional_record.links],
                         ["CONDITION", "RESULT"])
        negated = next(row for row in rows if row["id"] == "review-v1-out-002")
        negated_record = parse_pointer_target(
            negated["id"], "test", negated["id"], negated["english"], negated["target"]
        )
        self.assertEqual(negated["expected_status"], "TRANSLATE")
        self.assertEqual(negated_record.frames[0].predicate, "GLOW")
        self.assertEqual(negated_record.frames[0].modifier, "NEGATED")
        musician = next(row for row in rows if row["id"] == "review-v1-intransitive-002")
        record = parse_pointer_target(
            musician["id"], "test", musician["id"], musician["english"], musician["target"]
        )
        self.assertEqual(record.frames[0].subject, "MUSICIAN")
        self.assertEqual((record.frames[1].predicate, record.frames[1].object),
                         ("AMOUNTNUM", "MULTIPLE"))
        self.assertEqual(record.links[0].target_endpoint, "SUBJECT")

    def test_unreviewed_benchmark_requires_explicit_diagnostic_opt_in(self) -> None:
        row = {
            "id": "draft-1",
            "category": "active",
            "review_status": "draft_pending_review",
            "expected_status": "TRANSLATE",
            "english": "Alice reads a book.",
            "target": TARGET,
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark.jsonl"
            path.write_text(json.dumps(row) + "\n", encoding="utf-8")
            with patch(
                "eru.neural.evaluate_cbit_benchmark.TRAINING_CORPORA", ()
            ):
                with self.assertRaisesRegex(ValueError, "is not reviewed"):
                    load_benchmark(path)
                self.assertEqual(len(load_benchmark(path, allow_unreviewed=True)), 1)

    def test_unknown_diagnostic_set_is_disjoint_from_training_inputs(self) -> None:
        benchmark_path = (
            Path(__file__).resolve().parents[2]
            / "data"
            / "english_to_cbit_benchmark"
            / "unknown_set_v1.jsonl"
        )
        rows = load_benchmark(benchmark_path, allow_unreviewed=True)

        self.assertEqual(len(rows), 34)
        self.assertTrue(all(row["review_status"] == "draft_pending_review" for row in rows))
        self.assertTrue(all(row["author"] == "assistant-generated" for row in rows))

    def test_fresh_unknown_v2_set_is_unreviewed_and_parseable(self) -> None:
        benchmark_path = (
            Path(__file__).resolve().parents[2]
            / "data"
            / "english_to_cbit_benchmark"
            / "unknown_set_v2.jsonl"
        )
        rows = load_benchmark(benchmark_path, allow_unreviewed=True)

        self.assertEqual(len(rows), 20)
        self.assertTrue(all(row["review_status"] == "draft_pending_review" for row in rows))

    def test_evaluation_compares_parsed_meaning_not_wire_section_name(self) -> None:
        row = {
            "id": "reviewed-1",
            "category": "active",
            "review_status": "reviewed",
            "expected_status": "TRANSLATE",
            "english": "Alice reads a book.",
            "target": TARGET,
        }

        class FakeTranslator:
            def translate(self, english: str) -> str:
                return (
                    "ACT:\nASSERTION\n\nFRAMES:\n"
                    "FRAME 1\nSUBJECT=ALICE\nPREDICATE=READ\n"
                    "OBJECT=BOOK\nFOURTH=NOTAPPLICABLEPARTCBIT\n"
                    "MODIFIER=NOTAPPLICABLEPARTCBIT\n\nCONNECTIONS:"
                )

        report = evaluate(FakeTranslator(), (row,))  # type: ignore[arg-type]

        self.assertEqual(report["translate"]["exact"], 1)
        self.assertEqual(report["field_accuracy"]["predicate"]["correct"], 1)

    def test_wilson_interval_is_bounded_and_contains_observed_rate(self) -> None:
        low, high = _wilson_interval(8, 10)

        self.assertGreaterEqual(low, 0.0)
        self.assertLessEqual(high, 1.0)
        self.assertLessEqual(low, 0.8)
        self.assertGreaterEqual(high, 0.8)


if __name__ == "__main__":
    unittest.main()
