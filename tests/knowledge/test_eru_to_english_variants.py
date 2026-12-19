import tempfile
import unittest
from pathlib import Path

from eru.knowledge.core.eru_to_english_variants import (
    build_dataset,
    generate_variants,
    validate_variants,
    write_dataset,
)


class EruToEnglishVariantTests(unittest.TestCase):
    def test_simple_assertion_variants_preserve_subject_predicate_object(self):
        record = {"english": "Alice likes Bob.", "act": "ASSERTION", "reified": {"form": "single"}}
        variants = generate_variants(record)
        self.assertIn("Alice likes Bob.", variants)
        self.assertIn("It is the case that alice likes Bob.", variants)

    def test_negation_is_not_dropped(self):
        variants = generate_variants({"english": "Alice does not like Bob.", "act": "ASSERTION"})
        self.assertTrue(all("not" in value or "n't" in value for value in variants))

    def test_modal_and_attitude_constructs_remain_distinct(self):
        modal = generate_variants({"english": "Alice can fly.", "act": "ASSERTION"})
        attitude = generate_variants({"english": "Alice believes Bob is a baker.", "act": "ASSERTION"})
        self.assertTrue(any("able to" in value for value in modal))
        self.assertTrue(any("believes" in value for value in attitude))

    def test_question_and_command_variants(self):
        question = generate_variants({"english": "Where does Alice live?", "act": "QUESTION"})
        command = generate_variants({"english": "Please open the door.", "act": "COMMAND"})
        self.assertTrue(any(value.endswith("?") for value in question))
        self.assertTrue(any(value.startswith(("Please ", "Kindly ", "Would you ")) for value in command))

    def test_empty_and_duplicate_variants_are_rejected(self):
        accepted, _ = validate_variants(
            {"english": "Alice is here."}, ["Alice is here.", "Alice is here.", ""]
        )
        self.assertEqual(accepted, ["Alice is here."])

    def test_build_has_complete_split_and_variant_counts(self):
        result = build_dataset("englisheruneural")
        manifest = result["manifest"]
        self.assertEqual(manifest["unique_eru_inputs"], 20_000)
        self.assertEqual(manifest["total_english_variants"], sum(len(item["english_variants"]) for item in result["examples"]))
        self.assertEqual(sum(manifest["input_counts_by_split"].values()), 20_000)
        self.assertEqual(len(result["examples"]), 20_000)

    def test_write_refuses_existing_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            write_dataset(output, "englisheruneural")
            with self.assertRaises(FileExistsError):
                write_dataset(output, "englisheruneural")


if __name__ == "__main__":
    unittest.main()
