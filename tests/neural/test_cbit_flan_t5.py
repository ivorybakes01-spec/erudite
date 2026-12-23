from __future__ import annotations

from contextlib import redirect_stdout
import io
import sys
import unittest
from importlib.util import find_spec

if find_spec("torch") is None:
    raise unittest.SkipTest("optional neural tests require PyTorch; install requirements-neural.txt")
from unittest.mock import patch

import torch

from eru.neural.cbit_flan_t5 import (
    MAX_INPUT_TOKENS,
    MAX_TARGET_TOKENS,
    PROMPT_PREFIX,
    TranslationExample,
    _examples,
    _format_generated_output,
    _normalize_generated_text,
    main,
    select_training_examples,
    select_validation_examples,
    translate_text,
)
from eru.neural.cbit_pointer import (
    PointerFrame,
    PointerRecord,
    parse_pointer_target,
)


class _FakeInputs(dict):
    def to(self, device):
        self.device = device
        return self


class _FakeTokenizer:
    def __init__(self) -> None:
        self.prompt = None
        self.tokenizer_options = None
        self.decoded_tokens = None
        self.skip_special_tokens = None

    def __call__(self, prompt, **kwargs):
        self.prompt = prompt
        self.tokenizer_options = kwargs
        return _FakeInputs(input_ids=[1, 2, 3])

    def decode(self, tokens, *, skip_special_tokens):
        self.decoded_tokens = tokens
        self.skip_special_tokens = skip_special_tokens
        return (
            "ACT: ASSERTION FRAMES: FRAME 1 SUBJECT=AVERY "
            "PREDICATE=READ OBJECT=BOOK"
        )


class _FakeModel:
    def __init__(self) -> None:
        self.generation_options = None

    def generate(self, **kwargs):
        self.generation_options = kwargs
        return [["generated", "tokens"]]


class CBitFlanT5SelectionTests(unittest.TestCase):
    def test_sft_targets_use_parenthesized_cbts(self) -> None:
        record = PointerRecord(
            "parenthesized-target",
            "train",
            "parenthesized-target",
            "Avery read the book.",
            "ASSERTION",
            (PointerFrame("AVERY", "READ", "BOOK", modifier="PAST"),),
        )

        example = _examples((record,))[0]

        self.assertIn("(AVERY READ BOOK MODIFIER=PAST)", example.target)
        self.assertTrue(PROMPT_PREFIX.startswith("Translate English into parenthesized"))

    def test_exact_match_normalization_ignores_newline_serialization(self) -> None:
        self.assertEqual(
            _normalize_generated_text("ACT:\nASSERTION\n\nFRAMES:\nFRAME 1"),
            _normalize_generated_text("ACT: ASSERTION FRAMES: FRAME 1"),
        )

    def test_selects_curriculum_and_multiframe_records_plus_bounded_base_sample(self) -> None:
        examples = (
            TranslationExample("cbit-a", "train", "base a", "target", 1),
            TranslationExample("cbit-b", "train", "base b", "target", 1),
            TranslationExample("curriculum-c", "train", "curriculum", "target", 1),
            TranslationExample("cbit-d", "train", "multiframe", "target", 2),
        )

        selected = select_training_examples(
            examples, max_base_examples=1, seed=7
        )

        self.assertEqual(len(selected), 3)
        selected_ids = {example.record_id for example in selected}
        self.assertIn("curriculum-c", selected_ids)
        self.assertIn("cbit-d", selected_ids)
        self.assertEqual(len(selected_ids & {"cbit-a", "cbit-b"}), 1)

    def test_selection_is_deterministic(self) -> None:
        examples = tuple(
            TranslationExample(f"cbit-{index}", "train", str(index), "target", 1)
            for index in range(20)
        )

        first = select_training_examples(
            examples, max_base_examples=5, seed=29
        )
        second = select_training_examples(
            examples, max_base_examples=5, seed=29
        )

        self.assertEqual(first, second)

    def test_negative_base_sample_limit_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "non-negative"):
            select_training_examples((), max_base_examples=-1, seed=1)

    def test_multiframe_repeat_oversamples_only_multiframe_examples(self) -> None:
        examples = (
            TranslationExample("cbit-single", "train", "single", "target", 1),
            TranslationExample("curriculum-single", "train", "curriculum", "target", 1),
            TranslationExample("cbit-multi", "train", "multi", "target", 2),
        )

        selected = select_training_examples(
            examples,
            max_base_examples=1,
            seed=1,
            multiframe_repeat=3,
        )

        self.assertEqual(len(selected), 5)
        self.assertEqual(
            sum(example.record_id == "cbit-multi" for example in selected),
            3,
        )
        self.assertEqual(
            sum(example.record_id == "curriculum-single" for example in selected),
            1,
        )

    def test_multiframe_repeat_must_be_positive(self) -> None:
        with self.assertRaisesRegex(ValueError, "at least one"):
            select_training_examples(
                (), max_base_examples=0, seed=1, multiframe_repeat=0
            )

    def test_validation_selection_is_balanced_over_all_frame_counts(self) -> None:
        examples = tuple(
            TranslationExample(
                f"record-{frame_count}-{index}",
                "val",
                f"input {frame_count} {index}",
                "target",
                frame_count,
            )
            for frame_count, size in ((1, 200), (2, 20), (3, 10), (4, 5))
            for index in range(size)
        )

        selected = select_validation_examples(examples, limit=32, seed=11)

        counts = {
            frame_count: sum(
                example.frame_count == frame_count for example in selected
            )
            for frame_count in range(1, 5)
        }
        self.assertEqual(len(selected), 32)
        self.assertEqual(counts, {1: 9, 2: 9, 3: 9, 4: 5})

    def test_validation_selection_is_deterministic(self) -> None:
        examples = tuple(
            TranslationExample(f"record-{index}", "val", str(index), "target", index % 3 + 1)
            for index in range(30)
        )

        first = select_validation_examples(examples, limit=12, seed=31)
        second = select_validation_examples(examples, limit=12, seed=31)

        self.assertEqual(first, second)

    def test_validation_limit_must_cover_each_present_frame_count(self) -> None:
        examples = (
            TranslationExample("one", "val", "one", "target", 1),
            TranslationExample("two", "val", "two", "target", 2),
        )

        with self.assertRaisesRegex(ValueError, "too small"):
            select_validation_examples(examples, limit=1, seed=1)

    def test_generated_flat_text_is_restored_and_parses(self) -> None:
        generated = (
            "ACT: ASSERTION FRAMES: FRAME 1 SUBJECT=AVERY PREDICATE=READ "
            "OBJECT=BOOK FOURTH=NOTAPPLICABLEPARTCBIT "
            "MODIFIER=NOTAPPLICABLEPARTCBIT CONNECTIONS:"
        )

        parsed = parse_pointer_target(
            "test",
            "val",
            "test",
            "Avery reads the book.",
            _format_generated_output(generated),
        )

        self.assertEqual(parsed.act, "ASSERTION")
        self.assertEqual(len(parsed.frames), 1)
        self.assertEqual(parsed.frames[0].predicate, "READ")

    def test_generated_flat_text_preserves_frame_references_in_connections(self) -> None:
        formatted = _format_generated_output(
            "ACT: ASSERTION FRAMES: FRAME 1 SUBJECT=AVERY PREDICATE=READ "
            "OBJECT=BOOK FOURTH=NOTAPPLICABLEPARTCBIT "
            "MODIFIER=NOTAPPLICABLEPARTCBIT FRAME 2 SUBJECT=BOOK "
            "PREDICATE=SIZE OBJECT=SMALL FOURTH=NOTAPPLICABLEPARTCBIT "
            "MODIFIER=NOTAPPLICABLEPARTCBIT CONNECTIONS: "
            "FROM=FRAME 2 ROLE=PROPERTY_OF TO=FRAME 1.OBJECT"
        )

        parsed = parse_pointer_target(
            "test",
            "val",
            "test",
            "Avery reads the small book.",
            formatted,
        )

        self.assertEqual(len(parsed.frames), 2)
        self.assertEqual(len(parsed.links), 1)
        self.assertEqual(parsed.links[0].source_frame, 1)
        self.assertEqual(parsed.links[0].target_frame, 0)

    def test_generated_flat_text_keeps_parenthesized_components_together(self) -> None:
        formatted = _format_generated_output(
            "ACT: ASSERTION FRAMES: FRAME 1 (SANA PAINT MURAL "
            "FOURTH=RESULT_COLOR:EMERALD MODIFIER=PAST) CONNECTIONS:"
        )

        parsed = parse_pointer_target(
            "test",
            "val",
            "test",
            "Sana painted the mural emerald.",
            formatted,
        )

        self.assertEqual(parsed.frames[0].fourth, "RESULT_COLOR:EMERALD")
        self.assertEqual(parsed.frames[0].modifier, "PAST")

    def test_translate_text_uses_trained_prompt_and_formats_output(self) -> None:
        model = _FakeModel()
        tokenizer = _FakeTokenizer()
        device = torch.device("cpu")

        translated = translate_text(
            "Avery reads the book.",
            model,
            tokenizer,
            device=device,
        )

        self.assertIn("FRAME 1", translated)
        self.assertEqual(
            tokenizer.prompt,
            PROMPT_PREFIX + "Avery reads the book.",
        )
        self.assertEqual(
            tokenizer.tokenizer_options,
            {
                "return_tensors": "pt",
                "truncation": True,
                "max_length": MAX_INPUT_TOKENS,
            },
        )
        self.assertEqual(
            model.generation_options["max_new_tokens"],
            MAX_TARGET_TOKENS,
        )
        self.assertEqual(model.generation_options["num_beams"], 1)
        self.assertEqual(tokenizer.decoded_tokens, ["generated", "tokens"])
        self.assertTrue(tokenizer.skip_special_tokens)

    def test_translate_text_rejects_empty_input(self) -> None:
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            translate_text(
                "  ",
                _FakeModel(),
                _FakeTokenizer(),
                device=torch.device("cpu"),
            )

    def test_translate_cli_loads_selected_adapter_and_prints_result(self) -> None:
        model = _FakeModel()
        tokenizer = _FakeTokenizer()
        output = io.StringIO()
        with (
            patch.object(
                sys,
                "argv",
                [
                    "cbit_flan_t5",
                    "--translate",
                    "Avery reads the book.",
                    "--output-dir",
                    "selected-adapter",
                ],
            ),
            patch(
                "eru.neural.cbit_flan_t5.load_finetuned_model",
                return_value=(model, tokenizer),
            ) as load_model,
            redirect_stdout(output),
        ):
            main()

        load_model.assert_called_once()
        self.assertEqual(str(load_model.call_args.args[0]), "selected-adapter")
        self.assertIn("FRAME 1", output.getvalue())


if __name__ == "__main__":
    unittest.main()
