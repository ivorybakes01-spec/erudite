from __future__ import annotations

from types import SimpleNamespace
import unittest
from importlib.util import find_spec

if find_spec("torch") is None:
    raise unittest.SkipTest("optional neural tests require PyTorch; install requirements-neural.txt")
from unittest.mock import patch

import torch
from torch import nn

from eru.neural.cbit_flan_t5_rl import _sample_sequences, _sequence_log_probabilities


class _ScoringModel(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.logits = nn.Parameter(
            torch.tensor(
                [
                    [
                        [0.0, 0.0, 2.0, 0.0],
                        [0.0, 1.0, 0.0, 0.0],
                        [1.0, 0.0, 0.0, 0.0],
                    ]
                ]
            )
        )

    def forward(self, **kwargs):
        return SimpleNamespace(
            logits=self.logits.expand(kwargs["decoder_input_ids"].shape[0], -1, -1)
        )


class _FakeTokenizer:
    pad_token_id = 0

    def __init__(self) -> None:
        self.batch_decode_size = 0

    def __call__(self, prompt, **kwargs):
        return {
            "input_ids": torch.tensor([[1, 2]]),
            "attention_mask": torch.tensor([[1, 1]]),
        }

    def batch_decode(self, sequences, *, skip_special_tokens):
        self.batch_decode_size = len(sequences)
        return ["ACT: ASSERTION FRAMES: FRAME 1"] * len(sequences)


class _GeneratingModel:
    def __init__(self) -> None:
        self.generate_args = None

    def generate(self, **kwargs):
        self.generate_args = kwargs
        return SimpleNamespace(
            sequences=torch.tensor(
                [
                    [0, 3, 4],
                    [0, 5, 6],
                    [0, 7, 8],
                ]
            )
        )


class CBitFlanT5RLTests(unittest.TestCase):
    def test_sequence_log_probability_is_differentiable_and_ignores_padding(self) -> None:
        model = _ScoringModel()
        sequences = torch.tensor([[0, 2, 1, 0]])
        inputs = {
            "input_ids": torch.tensor([[4, 5]]),
            "attention_mask": torch.tensor([[1, 1]]),
        }

        log_probabilities = _sequence_log_probabilities(
            model,
            inputs,
            sequences,
            pad_token_id=0,
        )
        log_probabilities.sum().backward()

        self.assertEqual(tuple(log_probabilities.shape), (1,))
        self.assertTrue(torch.isfinite(log_probabilities).all())
        self.assertIsNotNone(model.logits.grad)
        self.assertGreater(float(model.logits.grad.abs().sum().item()), 0.0)

    def test_sampling_generates_n_sequences_and_aligns_one_prompt_per_sample(self) -> None:
        model = _GeneratingModel()
        tokenizer = _FakeTokenizer()

        sequences, inputs, outputs = _sample_sequences(
            model,
            tokenizer,
            "Avery reads.",
            samples_per_prompt=3,
            device=torch.device("cpu"),
        )

        self.assertEqual(model.generate_args["input_ids"].shape[0], 1)
        self.assertEqual(model.generate_args["num_return_sequences"], 3)
        self.assertEqual(tuple(sequences.shape), (3, 3))
        self.assertEqual(tuple(inputs["input_ids"].shape), (3, 2))
        self.assertEqual(len(outputs), 3)
        self.assertEqual(tokenizer.batch_decode_size, 3)

    def test_generation_propagates_errors(self) -> None:
        model = _GeneratingModel()
        tokenizer = _FakeTokenizer()
        with patch.object(model, "generate", side_effect=RuntimeError("generation failed")):
            with self.assertRaisesRegex(RuntimeError, "generation failed"):
                _sample_sequences(
                    model,
                    tokenizer,
                    "Avery reads.",
                    samples_per_prompt=2,
                    device=torch.device("cpu"),
                )


if __name__ == "__main__":
    unittest.main()
