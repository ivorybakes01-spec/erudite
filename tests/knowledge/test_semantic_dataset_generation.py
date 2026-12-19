import importlib
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from eru.knowledge.core.semantic_dataset import (
    SemanticCanonicalizer,
    SUPPORTED_OPERATORS,
    generate_phase2_dataset,
)
from eru.knowledge.core.semantic_dataset_generation import (
    GenerationConfig,
    _audit_records,
    generate_phase2_result,
    write_phase2_dataset,
)


class SemanticDatasetGenerationTests(unittest.TestCase):
    def test_generation_is_deterministic_for_same_seed_and_config(self):
        config = GenerationConfig(target_examples=100, seed=41)
        first = generate_phase2_result(config)
        second = generate_phase2_result(config)

        self.assertEqual(
            [record.as_dict() for record in first.records],
            [record.as_dict() for record in second.records],
        )
        self.assertEqual(first.manifest, second.manifest)

    def test_seed_is_recorded_and_changes_generation_order(self):
        first = generate_phase2_result(GenerationConfig(target_examples=100, seed=1))
        second = generate_phase2_result(GenerationConfig(target_examples=100, seed=2))

        self.assertNotEqual(
            [record.id for record in first.records],
            [record.id for record in second.records],
        )
        first_note = json.loads(first.records[0].notes or "{}")
        second_note = json.loads(second.records[0].notes or "{}")
        self.assertEqual(first_note["seed"], 1)
        self.assertEqual(second_note["seed"], 2)

    def test_generation_has_expected_category_mix_and_valid_schema(self):
        result = generate_phase2_result(GenerationConfig(target_examples=200, seed=4))
        audit = result.manifest["audit"]

        self.assertEqual(audit["total_examples"], 200)
        self.assertEqual(audit["valid_examples"], 200)
        self.assertEqual(audit["rejected_examples"], 0)
        self.assertEqual(audit["duplicate_ids"], 0)
        self.assertEqual(audit["duplicate_surface_examples"], 0)
        self.assertEqual(
            audit["examples_by_communicative_act"],
            {
                "ASSERTION": 100,
                "COMMAND": 30,
                "OTHER": 10,
                "QUESTION": 60,
            },
        )
        self.assertEqual(sum(audit["examples_by_category"].values()), 200)
        self.assertEqual(audit["cross_split_equivalence_violations"], 0)
        self.assertEqual(audit["cross_split_paraphrase_family_violations"], 0)
        self.assertEqual(audit["self_grade_failures"], 0)
        self.assertEqual(audit["records_missing_generation_metadata"], 0)

        for record in result.records:
            self.assertIsNotNone(record.expression)
            self.assertTrue(
                {record.expression.operator} <= SUPPORTED_OPERATORS
            )
            note = json.loads(record.notes or "{}")
            self.assertEqual(note["generator_version"], result.manifest["generator_version"])
            self.assertEqual(note["schema_version"], result.manifest["schema_version"])
            self.assertTrue(note["template_id"])
            self.assertTrue(note["generation_rule"])

    def test_rejection_audit_reports_malformed_record_reason(self):
        result = generate_phase2_result(GenerationConfig(target_examples=20, seed=3))
        malformed = replace(
            result.records[0],
            graph=replace(result.records[0].graph, edges=()),
        )
        audit = _audit_records(
            (malformed,),
            {"train": (malformed,), "validation": (), "test": ()},
            {},
            Counter(),
        )

        self.assertEqual(audit["valid_examples"], 0)
        self.assertEqual(audit["rejected_examples"], 1)
        self.assertEqual(audit["invalid_examples"], 1)
        self.assertTrue(audit["rejection_reasons"])

    def test_audit_counts_duplicate_surface_and_semantic_examples(self):
        result = generate_phase2_result(GenerationConfig(target_examples=20, seed=3))
        first = result.records[0]
        second = replace(first, id=f"{first.id}-copy")
        audit = _audit_records(
            (first, second),
            {"train": (first, second), "validation": (), "test": ()},
            {},
            Counter(),
        )

        self.assertEqual(audit["duplicate_ids"], 0)
        self.assertEqual(audit["duplicate_surface_examples"], 1)
        self.assertEqual(audit["semantic_duplicate_examples"], 1)
        self.assertEqual(audit["unique_semantic_content_groups"], 1)

    def test_equivalent_and_paraphrase_groups_do_not_cross_splits(self):
        result = generate_phase2_result(
            GenerationConfig(target_examples=200, seed=9)
        )
        assignment = {
            record.id: split_name
            for split_name, records in result.splits.items()
            for record in records
        }
        semantic_splits: dict[tuple[object, ...], set[str]] = {}
        family_splits: dict[str, set[str]] = {}
        for record in result.records:
            semantic_splits.setdefault(
                SemanticCanonicalizer.content_key(record),
                set(),
            ).add(assignment[record.id])
            if record.paraphrase_group is not None:
                family_splits.setdefault(record.paraphrase_group, set()).add(
                    assignment[record.id]
                )
        self.assertTrue(all(len(splits) == 1 for splits in semantic_splits.values()))
        self.assertTrue(all(len(splits) == 1 for splits in family_splits.values()))
        self.assertEqual(
            {
                name: len(records)
                for name, records in result.splits.items()
            },
            result.manifest["audit"]["split_sizes"],
        )

    def test_output_is_explicit_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "phase2"
            result = write_phase2_dataset(
                output,
                GenerationConfig(target_examples=40, seed=8),
            )

            self.assertTrue((output / "dataset.jsonl").is_file())
            self.assertTrue((output / "manifest.json").is_file())
            manifest = json.loads((output / "manifest.json").read_text())
            self.assertEqual(manifest, result.manifest)
            lines = (output / "dataset.jsonl").read_text().splitlines()
            self.assertEqual(len(lines), 40)
            self.assertEqual(
                {json.loads(line)["SPLIT"] for line in lines},
                {"train", "validation", "test"},
            )
            with self.assertRaises(FileExistsError):
                write_phase2_dataset(output, GenerationConfig(target_examples=40, seed=8))

    def test_generation_module_import_is_side_effect_free(self):
        module = importlib.import_module(
            "eru.knowledge.core.semantic_dataset_generation"
        )
        self.assertTrue(callable(module.generate_phase2_result))
        self.assertTrue(callable(module.write_phase2_dataset))
        self.assertFalse(hasattr(module, "PHASE2_EXAMPLES"))

    def test_existing_explicit_generation_entrypoint_uses_phase2_pipeline(self):
        records = generate_phase2_dataset(20, seed=13)

        self.assertEqual(len(records), 20)
        self.assertTrue(all(record.notes for record in records))
        self.assertEqual(
            {json.loads(record.notes or "{}")["seed"] for record in records},
            {13},
        )

    def test_config_rejects_invalid_counts_and_split_ratios(self):
        with self.assertRaisesRegex(ValueError, "must be positive"):
            GenerationConfig(target_examples=0)
        with self.assertRaisesRegex(ValueError, "below 1.0"):
            GenerationConfig(validation_ratio=0.5, test_ratio=0.5)


if __name__ == "__main__":
    unittest.main()
