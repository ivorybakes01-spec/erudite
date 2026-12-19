from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest
from importlib.util import find_spec

if find_spec("torch") is None:
    raise unittest.SkipTest("optional neural tests require PyTorch; install requirements-neural.txt")

from eru.neural.cbit_pointer import PointerFrame, PointerLink, PointerRecord
from eru.neural.cbit_pointer import (
    serialize_pointer_record,
    serialize_pointer_record_slots,
)
from eru.neural.cbit_rl_reward import (
    ReviewedReference,
    _schema_with_references,
    load_reviewed_references,
    score_candidate,
    validate_candidate_output,
)
from eru.neural.cbit_pointer import parse_pointer_target


_SCHEMA = {
    "acts": ("ASSERTION", "QUESTION"),
    "predicates": ("READ", "SIZE"),
    "fourth_roles": ("NONE", "PREDICATE_DEPENDENT"),
    "modifiers": ("NOTAPPLICABLEPARTCBIT", "PAST"),
    "links": ("NONE", "PROPERTY_OF"),
    "endpoints": ("NONE", "SUBJECT", "OBJECT", "FOURTH"),
}
_ENGLISH = "Avery read the small book."
_RECORD = PointerRecord(
    "reference-1",
    "train",
    "reference-1",
    _ENGLISH,
    "ASSERTION",
    (
        PointerFrame("AVERY", "READ", "BOOK", modifier="PAST"),
        PointerFrame("BOOK", "SIZE", "SMALL"),
    ),
    (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
)
_TARGET = serialize_pointer_record(
    _RECORD.act,
    _RECORD.frames,
    _RECORD.links,
)


class CBitRLRewardTests(unittest.TestCase):
    def test_valid_multiframe_output_matches_reference_and_gets_reward(self) -> None:
        candidate = validate_candidate_output(_ENGLISH, _TARGET, schema=_SCHEMA)
        reference = ReviewedReference(
            "reference-1",
            _ENGLISH,
            candidate,
            "user",
            "user",
            datetime.now(timezone.utc).isoformat(),
        )

        score = score_candidate(
            _ENGLISH,
            _TARGET,
            references={_ENGLISH: reference},
            schema=_SCHEMA,
        )

        self.assertTrue(score.structural_valid)
        self.assertEqual(score.semantic_status, "match")
        self.assertEqual(score.reward, 1.0)

    def test_parenthesized_cbts_round_trip_and_keep_sentence_metadata_outside(self) -> None:
        self.assertIn("(AVERY READ BOOK MODIFIER=PAST)", _TARGET)
        self.assertIn("CONNECTIONS:\nFROM=FRAME 2", _TARGET)
        parsed = parse_pointer_target("round-trip", "train", "round-trip", _ENGLISH, _TARGET)
        self.assertEqual(parsed.frames, _RECORD.frames)
        self.assertEqual(parsed.links, _RECORD.links)

    def test_legacy_named_frame_targets_remain_parseable(self) -> None:
        legacy = serialize_pointer_record_slots(
            _RECORD.act,
            _RECORD.frames,
            _RECORD.links,
        )
        parsed = parse_pointer_target(
            "legacy",
            "train",
            "legacy",
            _ENGLISH,
            legacy,
        )
        self.assertEqual(parsed.frames, _RECORD.frames)

    def test_valid_but_semantically_wrong_output_gets_no_reward(self) -> None:
        wrong_record = PointerRecord(
            "wrong",
            "train",
            "wrong",
            _ENGLISH,
            "ASSERTION",
            (
                PointerFrame("AVERY", "READ", "BOOK", modifier="PAST"),
                PointerFrame("BOOK", "SIZE", "LARGE"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
        )
        reference = ReviewedReference(
            "reference-1",
            _ENGLISH,
            _RECORD,
            "user",
            "user",
            datetime.now(timezone.utc).isoformat(),
        )

        score = score_candidate(
            _ENGLISH,
            serialize_pointer_record(
                wrong_record.act,
                wrong_record.frames,
                wrong_record.links,
            ),
            references={_ENGLISH: reference},
            schema=_SCHEMA,
        )

        self.assertTrue(score.structural_valid)
        self.assertEqual(score.semantic_status, "mismatch")
        self.assertEqual(score.reward, 0.0)

    def test_unparseable_candidate_is_rejected_before_semantic_scoring(self) -> None:
        score = score_candidate(
            _ENGLISH,
            "ACT: ASSERTION FRAMES: FRAME 1 SUBJECT=AVERY",
            references={},
            schema=_SCHEMA,
        )

        self.assertFalse(score.structural_valid)
        self.assertEqual(score.semantic_status, "not_evaluated")
        self.assertEqual(score.reward, 0.0)
        self.assertTrue(score.issues)

    def test_unknown_english_input_never_gets_a_heuristic_reward(self) -> None:
        score = score_candidate(
            "Avery read something.",
            _TARGET,
            references={},
            schema=_SCHEMA,
        )

        self.assertTrue(score.structural_valid)
        self.assertEqual(score.semantic_status, "unknown")
        self.assertEqual(score.reward, 0.0)

    def test_nonconsecutive_frame_numbers_are_rejected(self) -> None:
        bad_numbering = _TARGET.replace("FRAME 2\n", "FRAME 3\n", 1)

        with self.assertRaisesRegex(ValueError, "numbered consecutively"):
            validate_candidate_output(_ENGLISH, bad_numbering, schema=_SCHEMA)

    def test_unstructured_preamble_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "start with the ACT section"):
            validate_candidate_output(
                _ENGLISH,
                "Some note\n" + _TARGET,
                schema=_SCHEMA,
            )

    def test_property_link_must_attach_to_the_entity_it_describes(self) -> None:
        wrong_attachment = PointerRecord(
            "wrong-attachment",
            "train",
            "wrong-attachment",
            _ENGLISH,
            "ASSERTION",
            (
                PointerFrame("AVERY", "READ", "BOOK", modifier="PAST"),
                PointerFrame("CHAIR", "SIZE", "SMALL"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
        )

        with self.assertRaisesRegex(ValueError, "does not match the linked participant"):
            validate_candidate_output(
                _ENGLISH,
                serialize_pointer_record(
                    wrong_attachment.act,
                    wrong_attachment.frames,
                    wrong_attachment.links,
                ),
                schema=_SCHEMA,
            )

    def test_conditional_requires_both_condition_and_result_links(self) -> None:
        conditional_schema = {
            **_SCHEMA,
            "predicates": (*_SCHEMA["predicates"], "ARRIVE", "CONDITIONAL", "OPEN"),
            "links": (*_SCHEMA["links"], "CONDITION", "RESULT"),
        }
        incomplete = PointerRecord(
            "incomplete-conditional",
            "train",
            "incomplete-conditional",
            "If the ferry arrives, Niko opens the gate.",
            "ASSERTION",
            (
                PointerFrame("FERRY", "ARRIVE"),
                PointerFrame("NIKO", "OPEN", "GATE"),
                PointerFrame("IF", "CONDITIONAL"),
            ),
            (PointerLink(2, "CONDITION", 0),),
        )

        with self.assertRaisesRegex(ValueError, "requires CONDITION and RESULT"):
            validate_candidate_output(
                incomplete.english,
                serialize_pointer_record(
                    incomplete.act,
                    incomplete.frames,
                    incomplete.links,
                ),
                schema=conditional_schema,
            )

    def test_review_loader_rejects_pending_candidates(self) -> None:
        candidate_path = (
            Path(__file__).resolve().parents[2]
            / "data"
            / "english_to_cbit_rl"
            / "reward_candidates_v1.jsonl"
        )

        with self.assertRaisesRegex(ValueError, "review_status must be 'reviewed'"):
            load_reviewed_references(candidate_path, base_schema=_SCHEMA)

    def test_pending_candidate_packet_is_structurally_coherent_but_not_approved(self) -> None:
        candidate_path = (
            Path(__file__).resolve().parents[2]
            / "data"
            / "english_to_cbit_rl"
            / "reward_candidates_v1.jsonl"
        )
        rows = [
            json.loads(line)
            for line in candidate_path.read_text(encoding="utf-8").splitlines()
        ]
        records = tuple(
            parse_pointer_target(
                str(row["id"]),
                "train",
                str(row["id"]),
                str(row["english"]),
                str(row["target"]),
            )
            for row in rows
        )
        schema = _schema_with_references(_SCHEMA, records)

        for row in rows:
            with self.subTest(record_id=row["id"]):
                self.assertEqual(row["review_status"], "pending_review")
                validate_candidate_output(
                    str(row["english"]),
                    str(row["target"]),
                    schema=schema,
                    record_id=str(row["id"]),
                )

    def test_review_loader_requires_provenance_and_prevents_holdout_overlap(self) -> None:
        row = {
            "id": "reviewed-1",
            "english": _ENGLISH,
            "target": _TARGET,
            "expected_status": "TRANSLATE",
            "review_status": "reviewed",
            "review_actor": "user",
            "review_authority": "user",
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "references.jsonl"
            path.write_text(json.dumps(row) + "\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "overlaps a held-out or SFT set"):
                load_reviewed_references(
                    path,
                    base_schema=_SCHEMA,
                    forbidden_english=(_ENGLISH.upper(),),
                )

            base_schema = {
                **_SCHEMA,
                "predicates": ("READ",),
            }
            loaded = load_reviewed_references(path, base_schema=base_schema)

        self.assertEqual(len(loaded.references), 1)
        self.assertEqual(loaded.references[0].review_authority, "user")
        self.assertIn("SIZE", loaded.schema["predicates"])


if __name__ == "__main__":
    unittest.main()
