from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from eru.dev.cbit_builder import (
    CandidateEnvelope,
    CandidateFrame,
    FrameConnection,
    GuidedCBitBuilder,
    _predicate_specs,
    build_cbit,
    load_jsonl,
    save_jsonl,
)


class CBitBuilderTests(unittest.TestCase):
    def setUp(self):
        self.specs = {item.name: item for item in _predicate_specs()}

    def test_build_uses_existing_parser_and_preserves_qualifiers(self):
        text, readback = build_cbit(
            "Avery", self.specs["GIVE"], "scarf",
            fourth_role="RECIPIENT", fourth_value="Oren",
            modifier="PAST", frequency="OFTEN",
        )
        self.assertEqual(
            text,
            "(AVERY GIVE SCARF FOURTH=RECIPIENT:OREN MODIFIER=PAST FREQUENCY=OFTEN)",
        )
        self.assertIn("recipient", readback.lower())

    def test_unreviewed_predicate_is_not_in_catalogue(self):
        self.assertNotIn("INVENTED_PREDICATE", self.specs)

    def test_invalid_predicate_specific_role_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "not an allowed role"):
            build_cbit("A", self.specs["READ"], "B",
                       fourth_role="RECIPIENT", fourth_value="C")

    def test_invalid_modifier_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unsupported modifier"):
            build_cbit("A", self.specs["READ"], "B", modifier="MAYBE")

    def test_invalid_frequency_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unsupported frequency"):
            build_cbit("A", self.specs["READ"], "B", frequency="SOMETIMES_NEVER")

    def test_candidate_envelope_rejects_unknown_connection_endpoint(self):
        frame = CandidateFrame("FRAME_1", "(A READ B)", "A reads B")
        with self.assertRaisesRegex(ValueError, "endpoints"):
            CandidateEnvelope("id", "A reads B", (frame,),
                              (FrameConnection("FRAME_1", "CAUSE", "FRAME_2"),), ())

    def test_coordination_is_not_rewritten_as_cause(self):
        a = CandidateFrame("FRAME_1", "(A READ B)", "A reads B")
        b = CandidateFrame("FRAME_2", "(C READ D)", "C reads D")
        envelope = CandidateEnvelope("id", "A reads B and C reads D", (a, b),
            (FrameConnection("FRAME_1", "COORDINATION", "FRAME_2"),), ())
        self.assertEqual(envelope.connections[0].role, "COORDINATION")
        self.assertNotEqual(envelope.connections[0].role, "CAUSE")

    def test_candidate_is_not_asserted_or_promoted(self):
        frame = CandidateFrame("FRAME_1", "(A READ B)", "A reads B")
        envelope = CandidateEnvelope("id", "A reads B", (frame,), (), ())
        self.assertEqual(envelope.status, "CANDIDATE")
        self.assertFalse(hasattr(envelope, "evidence"))
        self.assertFalse(hasattr(envelope, "knowledge_status"))

    def test_whole_idea_is_one_jsonl_record_and_round_trips(self):
        frame1 = CandidateFrame("FRAME_1", "(A READ B)", "A reads B")
        frame2 = CandidateFrame("FRAME_2", "(B AT C)", "B is at C")
        envelope = CandidateEnvelope("id", "A reads B before B is at C",
            (frame1, frame2),
            (FrameConnection("FRAME_1", "BEFORE", "FRAME_2"),),
            ("The original sentence has an unresolved nuance.",))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            save_jsonl(path, envelope)
            save_jsonl(path, envelope)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            record = json.loads(lines[0])
            self.assertEqual(record["original_sentence"], envelope.original_sentence)
            self.assertEqual(len(record["frames"]), 2)
            self.assertEqual(record["connections"][0]["role"], "BEFORE")
            self.assertEqual(record["unresolved"][0], envelope.unresolved[0])
            self.assertEqual(len(load_jsonl(path)), 2)

    def test_malformed_existing_jsonl_is_not_silently_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            path.write_text('{"status":"CANDIDATE"}\nnot-json\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "line 2"):
                load_jsonl(path)

    def test_cancelled_input_saves_nothing(self):
        answers = iter(["A reads B", "q"])
        builder = GuidedCBitBuilder(input_fn=lambda _prompt: next(answers), output_fn=lambda _text: None)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ideas.jsonl"
            self.assertIsNone(builder.run(path))
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
