from __future__ import annotations

import unittest
from importlib.util import find_spec

if find_spec("torch") is None:
    raise unittest.SkipTest("optional neural tests require PyTorch; install requirements-neural.txt")

import torch

from eru.neural.corpus_seq2seq import (
    BOS_ID,
    EOS_ID,
    PAD_ID,
    CorpusExample,
    CorpusSeq2Seq,
    Vocabulary,
    _beam_decode,
    _source_to_target_map,
    load_corpus,
    tokenize,
)


class CorpusSeq2SeqTests(unittest.TestCase):
    def test_tokenizer_and_vocabulary_preserve_target_format(self) -> None:
        text = "ACT:\nASSERTION\n\nGRAPH:\n(BEE)-[:CAN]->(FLY)"
        vocabulary = Vocabulary.from_texts([text])
        encoded = [BOS_ID, *vocabulary.encode(text), EOS_ID]
        self.assertEqual(vocabulary.decode(encoded), text)
        self.assertEqual("".join(tokenize(text)), text)

    def test_full_corpus_has_expected_splits_and_no_group_leakage(self) -> None:
        examples = load_corpus()
        self.assertEqual(len(examples), 20_000)
        self.assertEqual(
            {split: sum(example.split == split for example in examples) for split in ("train", "val", "test")},
            {"train": 17_990, "val": 1_001, "test": 1_009},
        )
        group_splits: dict[str, set[str]] = {}
        for example in examples:
            if example.group_id:
                group_splits.setdefault(example.group_id, set()).add(example.split)
        self.assertTrue(all(len(splits) == 1 for splits in group_splits.values()))

    def test_seq2seq_forward_returns_autoregressive_token_logits(self) -> None:
        model = CorpusSeq2Seq(
            source_vocab_size=12,
            target_vocab_size=15,
            model_dim=16,
            encoder_hidden_dim=8,
            dropout=0.0,
            max_length=16,
        )
        source = torch.tensor([[BOS_ID, 4, EOS_ID, PAD_ID]])
        decoder_input = torch.tensor([[BOS_ID, 5, 6]])
        logits = model(source, decoder_input)
        self.assertEqual(tuple(logits.shape), (1, 3, 15))
        with torch.no_grad():
            decoded = _beam_decode(model, source, max_tokens=3, beam_size=2)
        self.assertEqual(len(decoded), 1)
        self.assertLessEqual(len(decoded[0]), 3)

    def test_copy_map_canonicalizes_source_entities_to_eru_labels(self) -> None:
        source = Vocabulary.from_texts(["The shelf is dry."])
        target = Vocabulary.from_texts(["(SHELF)-[:HAS_PROPERTY]->(DRY)"])
        mapping = _source_to_target_map(source, target)
        source_ids = source.token_to_id
        target_ids = target.token_to_id
        self.assertEqual(mapping[source_ids["shelf"]], target_ids["SHELF"])
        self.assertEqual(mapping[source_ids["dry"]], target_ids["DRY"])

    def test_training_rejects_cross_split_minimal_pair_groups(self) -> None:
        from eru.neural.corpus_seq2seq import train

        examples = (
            CorpusExample("train-id", "A bee flies.", "test", "train", "A bee flies.", "target"),
            CorpusExample("val-id", "A bee can fly.", "test", "val", "A bee can fly.", "target"),
        )
        with self.assertRaisesRegex(ValueError, "crosses dataset splits"):
            train(examples, epochs=1)

    def test_training_runs_and_selects_a_validation_checkpoint(self) -> None:
        from eru.neural.corpus_seq2seq import train

        examples = (
            CorpusExample(
                "train-1", "A bee flies.", None, "train", "A bee flies.",
                "ACT:\nASSERTION\n\nGRAPH:\n(BEE)-[:FLY]->(FLY)\n",
            ),
            CorpusExample(
                "train-2", "A dog runs.", None, "train", "A dog runs.",
                "ACT:\nASSERTION\n\nGRAPH:\n(DOG)-[:RUN]->(RUN)\n",
            ),
            CorpusExample(
                "val-1", "A cat sleeps.", None, "val", "A cat sleeps.",
                "ACT:\nASSERTION\n\nGRAPH:\n(CAT)-[:SLEEP]->(SLEEP)\n",
            ),
        )
        result = train(examples, epochs=1, batch_size=2, patience=1)
        self.assertEqual(result.best_epoch, 1)
        self.assertTrue(torch.isfinite(torch.tensor(result.validation_losses[0])))


if __name__ == "__main__":
    unittest.main()
