from __future__ import annotations

import unittest
from importlib.util import find_spec

if find_spec("torch") is None:
    raise unittest.SkipTest("optional neural tests require PyTorch; install requirements-neural.txt")
import json
import tempfile
from pathlib import Path

from eru.neural.cbit_pointer import (
    MAX_FRAMES,
    NA,
    PointerFrame,
    PointerLink,
    PointerPrediction,
    PointerRecord,
    PointerSpanEvidence,
    PointerTranslator,
    RulebookAssembler,
    _char_encode_records,
    _find_span,
    _index_map,
    _make_schema,
    _make_targets,
    _normalize_quantity_value,
    _ordered_predicate_cues,
    _training_indices_for_epoch,
    generate_multiframe_data,
    generate_quantity_data,
    load_pointer_records,
    parse_pointer_target,
    split_english_document,
    tokenize_with_spans,
)
from eru.neural.generate_cbit_pointer_curriculum import (
    _correct_base_temporal_labels,
    build_training_examples,
    build_unknown_examples,
    _validate_pointer_alignment,
)


class CBitPointerPredicateCueTests(unittest.TestCase):
    def test_supported_coordination_verbs_are_returned_in_source_order(self) -> None:
        self.assertEqual(
            _ordered_predicate_cues(
                "Quinn reads the book, and Dakota writes the letter."
            ),
            ("READ", "WRITE"),
        )

    def test_multiword_verb_is_matched_as_one_predicate(self) -> None:
        self.assertEqual(
            _ordered_predicate_cues(
                "Avery listens to music, and Bailey carries a map."
            ),
            ("LISTEN", "CARRY"),
        )

    def test_unknown_second_predicate_is_not_guessed(self) -> None:
        self.assertEqual(
            _ordered_predicate_cues(
                "Quinn reads the book, and Dakota glorp the letter."
            ),
            ("READ",),
        )

    def test_predicate_alignment_preserves_other_frame_fields(self) -> None:
        first = PointerFrame("QUINN", "WRITE", "BOOK")
        second = PointerFrame("DAKOTA", "READ", "LETTER")
        cues = _ordered_predicate_cues(
            "Quinn reads the book, and Dakota writes the letter."
        )

        self.assertIsNotNone(cues)
        aligned = tuple(
            PointerFrame(frame.subject, cues[i], frame.object, frame.fourth, frame.modifier)
            for i, frame in enumerate((first, second))
        )
        self.assertEqual(
            aligned,
            (
                PointerFrame("QUINN", "READ", "BOOK"),
                PointerFrame("DAKOTA", "WRITE", "LETTER"),
            ),
        )


class CBitPointerDocumentTests(unittest.TestCase):
    def test_document_split_skips_headings_and_keeps_paragraph_sentences(self) -> None:
        self.assertEqual(
            split_english_document(
                "== History ==\nApollo was launched. The crew landed.\n\n"
                "== Mission ==\nThey returned safely."
            ),
            ("Apollo was launched.", "The crew landed.", "They returned safely."),
        )

    def test_document_translation_returns_pending_sentence_candidates(self) -> None:
        class StubTranslator(PointerTranslator):
            def translate(self, english: str) -> str:
                return f"candidate:{english}"

        translator = StubTranslator.__new__(StubTranslator)
        predictions = translator.translate_document("Avery reads a book. Bailey writes a letter.")

        self.assertEqual(
            [(item.sentence_number, item.english, item.candidate, item.review_status)
             for item in predictions],
            [
                (1, "Avery reads a book.", "candidate:Avery reads a book.", "pending"),
                (2, "Bailey writes a letter.", "candidate:Bailey writes a letter.", "pending"),
            ],
        )

    def test_document_translation_rejects_empty_text(self) -> None:
        translator = PointerTranslator.__new__(PointerTranslator)
        with self.assertRaisesRegex(ValueError, "at least one sentence"):
            translator.translate_document(" \n == Empty == \n ")


class CBitPointerAssemblyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.english = "Avery read the book yesterday."
        self.record = PointerRecord(
            "assembly-test",
            "train",
            "assembly-test",
            self.english,
            "ASSERTION",
            (PointerFrame("AVERY", "READ", "BOOK", NA, "PAST"),),
        )
        self.tokens = tokenize_with_spans(self.english)
        self.schema = _make_schema((self.record,))
        self.assembler = RulebookAssembler(self.schema)

    def test_assembler_renders_valid_pointer_evidence(self) -> None:
        subject = self.tokens[0]
        book = self.tokens[3]
        prediction = PointerPrediction(
            self.record,
            (
                PointerSpanEvidence(
                    0, "subject", 0, 0, subject[1], subject[2], subject[0], "AVERY"
                ),
                PointerSpanEvidence(
                    0, "object", 3, 3, book[1], book[2], book[0], "BOOK"
                ),
            ),
        )

        output = self.assembler.assemble(prediction)

        self.assertIn("FRAME 1\n(AVERY READ BOOK MODIFIER=PAST)", output)

    def test_assembler_rejects_pointer_evidence_that_does_not_match_source(self) -> None:
        subject = self.tokens[0]
        book = self.tokens[3]
        prediction = PointerPrediction(
            self.record,
            (
                PointerSpanEvidence(
                    0, "subject", 0, 0, subject[1], subject[2], "Morgan", "AVERY"
                ),
                PointerSpanEvidence(
                    0, "object", 3, 3, book[1], book[2], book[0], "BOOK"
                ),
            ),
        )

        with self.assertRaisesRegex(ValueError, "does not match the source"):
            self.assembler.assemble(prediction)

    def test_assembler_rejects_self_referential_links(self) -> None:
        invalid = PointerRecord(
            "self-link",
            "train",
            "self-link",
            self.english,
            "ASSERTION",
            (PointerFrame("AVERY", "READ", "BOOK"),),
            (PointerLink(0, "CONTENT", 0),),
        )
        assembler = RulebookAssembler(_make_schema((invalid,)))

        with self.assertRaisesRegex(ValueError, "cannot target its own frame"):
            assembler.assemble(PointerPrediction(invalid, ()))


class CBitPointerPropertyFrameTests(unittest.TestCase):
    def test_generated_property_frames_link_to_the_action_object(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pairs.jsonl"
            row_count = generate_multiframe_data(path)
            items = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

        property_items = [item for item in items if item["group_id"].startswith("properties-")]
        relation_items = [item for item in items if item["group_id"].startswith("map-relation-")]
        self.assertEqual(row_count, 120)
        self.assertEqual(len(property_items), 24)
        self.assertEqual(len(relation_items), 24)

        records = tuple(
            parse_pointer_target(
                item["id"], item["split"], item["group_id"], item["english"], item["target"]
            )
            for item in property_items
        )
        self.assertTrue(all(len(record.frames) == 3 for record in records))
        self.assertTrue(all(len(record.links) == 2 for record in records))
        self.assertTrue(
            all(
                link.role == "PROPERTY_OF"
                and link.target_frame == 0
                and link.target_endpoint == "OBJECT"
                for record in records
                for link in record.links
            )
        )

        relations = tuple(
            parse_pointer_target(
                item["id"], item["split"], item["group_id"], item["english"], item["target"]
            )
            for item in relation_items
        )
        schema = _make_schema((*records, *relations))
        self.assertIn("SIZE", schema["predicates"])
        self.assertIn("MATERIAL", schema["predicates"])
        self.assertIn("PROPERTY_OF", schema["links"])
        self.assertIn("DEPICTS", schema["predicates"])
        self.assertIn("RELATION_OF", schema["links"])

        self.assertTrue(all(len(record.frames) == 2 for record in relations))
        self.assertTrue(
            all(
                record.frames[0].object == "MAP"
                and record.frames[1].predicate == "DEPICTS"
                and record.links == (PointerLink(1, "RELATION_OF", 0, "OBJECT"),)
                for record in relations
            )
        )


class CBitPointerQuantityTests(unittest.TestCase):
    def test_quantity_alignment_normalizes_plural_heads_and_amount_values(self) -> None:
        self.assertEqual(
            _find_span("MUSICIAN", ("The", "musicians", "laughed"), quantity_aware=True),
            (1, 1),
        )
        self.assertEqual(
            _find_span("CLOTHING", ("washed", "clothes"), quantity_aware=True),
            (1, 1),
        )
        self.assertEqual(
            _normalize_quantity_value("musicians", "subject", "AMOUNTNUM"),
            "MUSICIAN",
        )
        self.assertEqual(
            _normalize_quantity_value("clothes", "object", "AMOUNTNUM"),
            "MULTIPLE",
        )
        self.assertEqual(
            _normalize_quantity_value("three", "object", "AMOUNTNUM"),
            "THREE",
        )
        self.assertEqual(
            _normalize_quantity_value("Jules", "subject", "READ"),
            "JULES",
        )
        self.assertEqual(
            _normalize_quantity_value("mathematics", "object", "STUDY"),
            "MATHEMATICS",
        )
        self.assertEqual(
            _normalize_quantity_value("canvas", "object", "PAINT"),
            "CANVAS",
        )

    def test_separate_quantity_corpus_replaces_legacy_plural_rows(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            source_path = source / "pairs.jsonl"
            original = {
                "id": "legacy-plural-key",
                "split": "train",
                "group_id": "legacy-key-group",
                "english": "Mara found the keys.",
                "target": (
                    "ACT:\nASSERTION\n\nCBITS:\n"
                    "SUBJECT=MARA\n"
                    "PREDICATE=FIND\n"
                    "OBJECT=KEYS\n"
                    f"FOURTH={NA}\n"
                    "MODIFIER=PAST"
                ),
            }
            legacy_keys = {
                "id": "legacy-plural-keys-subject",
                "split": "train",
                "group_id": "legacy-keys-subject-group",
                "english": "The keys is inside the drawer.",
                "target": (
                    "ACT:\nASSERTION\n\nCBITS:\n"
                    "SUBJECT=KEYS\nPREDICATE=AT\nOBJECT=DRAWER\n"
                    f"FOURTH={NA}\nMODIFIER={NA}"
                ),
            }
            legacy_shoes = {
                "id": "legacy-plural-shoes-subject",
                "split": "train",
                "group_id": "legacy-shoes-subject-group",
                "english": "The shoes was beside the door yesterday.",
                "target": (
                    "ACT:\nASSERTION\n\nCBITS:\n"
                    "SUBJECT=SHOES\nPREDICATE=BESIDE\nOBJECT=DOOR\n"
                    f"FOURTH={NA}\nMODIFIER=PAST"
                ),
            }
            source_rows = (
                original,
                legacy_keys,
                legacy_shoes,
                {
                    "id": "validation-singular",
                    "split": "val",
                    "group_id": "validation-singular-group",
                    "english": "Oren reads the book.",
                    "target": (
                        "ACT:\nASSERTION\n\nCBITS:\n"
                        "SUBJECT=OREN\nPREDICATE=READ\nOBJECT=BOOK\n"
                        f"FOURTH={NA}\nMODIFIER={NA}"
                    ),
                },
                {
                    "id": "test-singular",
                    "split": "test",
                    "group_id": "test-singular-group",
                    "english": "Tavi opens the door.",
                    "target": (
                        "ACT:\nASSERTION\n\nCBITS:\n"
                        "SUBJECT=TAVI\nPREDICATE=OPEN\nOBJECT=DOOR\n"
                        f"FOURTH={NA}\nMODIFIER={NA}"
                    ),
                },
            )
            source_path.write_text(
                "".join(json.dumps(row) + "\n" for row in source_rows),
                encoding="utf-8",
            )
            quantity_path = root / "pairs_quantity_v1.jsonl"
            count = generate_quantity_data(quantity_path, corpus_dir=source)

            self.assertGreater(count, 20)
            self.assertEqual(
                [json.loads(line) for line in source_path.read_text(encoding="utf-8").splitlines()],
                list(source_rows),
            )
            quantity_rows = [
                json.loads(line)
                for line in quantity_path.read_text(encoding="utf-8").splitlines()
            ]
            revised = next(row for row in quantity_rows if row["id"] == original["id"])
            revised_record = parse_pointer_target(
                revised["id"], revised["split"], revised["group_id"],
                revised["english"], revised["target"]
            )
            self.assertEqual(revised_record.frames[0].object, "KEY")
            self.assertEqual(
                (revised_record.frames[1].predicate, revised_record.frames[1].object),
                ("AMOUNTNUM", "MULTIPLE"),
            )
            self.assertEqual(revised_record.links[0].target_endpoint, "OBJECT")
            keys_subject = next(
                row for row in quantity_rows if row["id"] == legacy_keys["id"]
            )
            shoes_subject = next(
                row for row in quantity_rows if row["id"] == legacy_shoes["id"]
            )
            self.assertEqual(keys_subject["english"], "The keys are inside the drawer.")
            self.assertEqual(shoes_subject["english"],
                             "The shoes were beside the door yesterday.")

            records = load_pointer_records(
                source, root / "missing_multiframe.jsonl", quantity_path
            )
            legacy_ids = [record.record_id for record in records
                          if record.record_id == original["id"]]
            self.assertEqual(legacy_ids, [original["id"]])
            revised_index = next(
                index for index, record in enumerate(records)
                if record.record_id == original["id"]
            )
            chars, mask, pointer, words, offsets = _char_encode_records(
                records, (revised_index,)
            )
            schema = _make_schema(records)
            targets = _make_targets(
                records, (revised_index,), words, offsets, _index_map(schema),
                MAX_FRAMES, quantity_aware=True
            )
            key_index = words[0].index("keys")
            self.assertEqual(int(targets["object_start"][0, 0]), key_index)
            self.assertEqual(int(targets["object_start"][0, 1]), key_index)


class CBitPointerCurriculumTests(unittest.TestCase):
    def test_curriculum_and_unknown_examples_are_parseable_and_pointer_aligned(self) -> None:
        training = build_training_examples()
        unknown = build_unknown_examples()
        training_inputs = {row["english"] for row in training}
        unknown_inputs = {row["english"] for row in unknown}

        self.assertGreaterEqual(len(training), 180)
        self.assertGreaterEqual(len(unknown), 30)
        self.assertFalse(training_inputs & unknown_inputs)
        for row in (*training, *unknown):
            _validate_pointer_alignment(row, quantity_aware=True)

        training_records = tuple(
            parse_pointer_target(
                row["id"], row.get("split", "test"), row.get("group_id", row["id"]),
                row["english"], row["target"]
            )
            for row in training
        )
        schema = _make_schema(training_records)
        self.assertTrue(
            {"AGE", "CONSTRUCTION", "TIME", "TYPE", "STATE", "AMOUNTNUM"}
            <= set(schema["predicates"])
        )
        self.assertTrue({"NEGATED"} <= set(schema["modifiers"]))
        self.assertTrue({"CONDITION", "RESULT", "TIME"} <= set(schema["links"]))
        self.assertGreaterEqual(sum(row["target"].startswith("ACT:\nQUESTION") for row in training), 48)
        passive = next(row for row in training if row["group_id"] == "passive-0")
        passive_record = parse_pointer_target(
            passive["id"], passive["split"], passive["group_id"],
            passive["english"], passive["target"]
        )
        self.assertEqual(passive_record.frames[0].modifier, "PAST")

    def test_curriculum_corrects_past_modifiers_in_relative_and_map_examples(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "base.jsonl"
            generate_multiframe_data(path)
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        corrected = _correct_base_temporal_labels(rows)

        relative = next(row for row in corrected if row["group_id"].startswith("relative-"))
        relative_record = parse_pointer_target(
            relative["id"], relative["split"], relative["group_id"],
            relative["english"], relative["target"]
        )
        self.assertEqual([frame.modifier for frame in relative_record.frames], ["PAST", "PAST"])

        map_relation = next(
            row for row in corrected if row["group_id"].startswith("map-relation-")
        )
        map_record = parse_pointer_target(
            map_relation["id"], map_relation["split"], map_relation["group_id"],
            map_relation["english"], map_relation["target"]
        )
        self.assertEqual(map_record.frames[0].modifier, "PAST")
        self.assertEqual(map_record.frames[1].modifier, NA)

    def test_epoch_sampling_rotates_single_frame_examples_deterministically(self) -> None:
        single = tuple(range(100))
        multi = (100, 101)
        first = _training_indices_for_epoch(
            single, multi, max_single_frames=20, multiframe_repeat=3, seed=7, epoch=1
        )
        second = _training_indices_for_epoch(
            single, multi, max_single_frames=20, multiframe_repeat=3, seed=7, epoch=2
        )
        repeat = _training_indices_for_epoch(
            single, multi, max_single_frames=20, multiframe_repeat=3, seed=7, epoch=1
        )

        first_single = {index for index in first if index < 100}
        second_single = {index for index in second if index < 100}
        self.assertEqual(first, repeat)
        self.assertEqual(len(first_single), 20)
        self.assertEqual(len(second_single), 20)
        self.assertNotEqual(first_single, second_single)
        self.assertEqual(first.count(100), 3)
        self.assertEqual(first.count(101), 3)


if __name__ == "__main__":
    unittest.main()
