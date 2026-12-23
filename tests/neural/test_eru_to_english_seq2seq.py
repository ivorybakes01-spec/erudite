import tempfile
import unittest
from importlib.util import find_spec

if find_spec("torch") is None:
    raise unittest.SkipTest("optional neural tests require PyTorch; install requirements-neural.txt")
from pathlib import Path

import torch

from eru.neural.eru_to_english_seq2seq import (
    AttentionalGRU,
    BOS_ID,
    EOS_ID,
    TranslationExample,
    Vocabulary,
    load_dataset,
    serialize_eru_input,
    train,
    save_checkpoint,
    EruToEnglishTranslator,
)
from eru.neural.eru_to_english_evaluation import bleu1, manual_inspection


class EruToEnglishSeq2SeqTests(unittest.TestCase):
    def test_structured_eru_input_round_trips_deterministically(self):
        value = {"act": "ASSERTION", "reified": {"form": "single", "statements": [{"subject": "Alice", "predicate": "LIKES", "object": "Bob"}]}}
        serialized = serialize_eru_input(value)
        self.assertEqual(serialized, serialize_eru_input(value))
        self.assertIn("LIKES", serialized)
        self.assertIn("BOB", serialized)

    def test_variant_dataset_loads_and_preserves_splits(self):
        examples = load_dataset()
        self.assertGreater(len(examples), 20_000)
        self.assertEqual({example.split for example in examples}, {"train", "val", "test"})
        self.assertGreater(len({example.record_id for example in examples}), 19_000)

    def test_random_model_accepts_source_and_decodes_shape(self):
        source_vocab = Vocabulary.from_texts(["ACT = ASSERTION SUBJECT = Alice"])
        target_vocab = Vocabulary.from_texts(["Alice likes Bob ."])
        model = AttentionalGRU(len(source_vocab.tokens), len(target_vocab.tokens), model_dim=16, hidden_dim=8, dropout=0.0, max_length=16)
        source = torch.tensor([[BOS_ID, *source_vocab.encode("ACT = ASSERTION SUBJECT = Alice"), EOS_ID]])
        decoder = torch.tensor([[BOS_ID, *target_vocab.encode("Alice likes Bob .")[:-1]]])
        logits = model(source, decoder)
        self.assertEqual(tuple(logits.shape), (1, decoder.shape[1], len(target_vocab.tokens)))

    def test_smoke_training_initializes_from_scratch(self):
        examples = (
            TranslationExample("1", "ACT = ASSERTION SUBJECT = Alice LIKES Bob", "Alice likes Bob .", "train", "simple", 0),
            TranslationExample("2", "ACT = ASSERTION SUBJECT = Alice LIKES Bob", "Alice likes Bob.", "train", "simple", 1),
            TranslationExample("3", "ACT = ASSERTION SUBJECT = Carol LIKES David", "Carol likes David .", "val", "simple", 0),
            TranslationExample("4", "ACT = ASSERTION SUBJECT = Carol LIKES David", "Carol likes David.", "val", "simple", 1),
        )
        result = train(examples, epochs=1, batch_size=2, seed=3)
        self.assertEqual(result.best_epoch, 1)
        self.assertEqual(result.parameter_count, sum(parameter.numel() for parameter in result.model.parameters()))

    def test_checkpoint_round_trips_and_max_tokens_is_honored(self):
        examples = (
            TranslationExample("1", "ACT = ASSERTION SUBJECT = Alice LIKES Bob", "Alice likes Bob .", "train", "simple", 0),
            TranslationExample("2", "ACT = ASSERTION SUBJECT = Carol LIKES David", "Carol likes David .", "val", "simple", 0),
        )
        result = train(examples, epochs=1, batch_size=2, seed=7)
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = save_checkpoint(result, Path(directory) / "model.pt", seed=7)
            translator = EruToEnglishTranslator(checkpoint)
            output = translator.translate({"act": "ASSERTION", "subject": "Alice", "predicate": "LIKES", "object": "Bob"}, max_tokens=3)
            self.assertLessEqual(len(output.split()), 3)
            self.assertTrue(manual_inspection(translator))

    def test_bleu1_is_bounded_and_prefers_overlapping_tokens(self):
        self.assertEqual(bleu1("Alice likes Bob", "Alice likes Bob"), 1.0)
        self.assertLess(bleu1("Alice likes Bob", "Alice runs home"), 1.0)


if __name__ == "__main__":
    unittest.main()
