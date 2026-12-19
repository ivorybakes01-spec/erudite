"""Tests for the isolated Phase 2 communicative-act experiment."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import tempfile
import unittest
from importlib.util import find_spec

if find_spec("torch") is None:
    raise unittest.SkipTest("optional neural tests require PyTorch; install requirements-neural.txt")

import torch

from eru.neural.act_dataset import (
    ACTS,
    ActExample,
    EXAMPLES,
    SPLIT_EXAMPLES,
    build_dataset,
    examples_for,
    phase1_overlap,
)
from eru.neural.act_evaluation import (
    ActObservation,
    audit_data,
    score_observations,
    summarize_pairs,
)
from eru.neural.act_model import (
    CONFIDENCE_THRESHOLD,
    MARGIN_THRESHOLD,
    ActPrediction,
    ActSequenceClassifier,
    LoadedActModel,
    count_act_parameters,
    load_act_checkpoint,
    save_act_checkpoint,
)
from eru.neural.act_playground import format_prediction
from eru.neural.act_training import train_act_classifier
from eru.neural.vocabulary import Vocabulary


def _example(text: str, act: str, split: str, pair_id: str | None = None) -> ActExample:
    return ActExample(
        text=text,
        communicative_act=act,
        split=split,
        category="unit_test",
        subcategory="synthetic",
        domain="test",
        difficulty="easy",
        pair_id=pair_id,
        source="unit-test",
        punctuation_present=text.endswith((".", "!", "?")),
        syntactically_complete=True,
        contains_oov=False,
        contains_invented_words=False,
    )


class Phase2CorpusTests(unittest.TestCase):
    def test_corpus_is_balanced_unique_and_large(self) -> None:
        self.assertEqual(len(EXAMPLES), 24_000)
        self.assertGreaterEqual(len(EXAMPLES), 10_000)
        self.assertEqual(
            Counter(row.communicative_act for row in EXAMPLES),
            {act: 6_000 for act in ACTS},
        )
        self.assertEqual(len({row.text.casefold() for row in EXAMPLES}), len(EXAMPLES))
        self.assertEqual(set(row.communicative_act for row in EXAMPLES), set(ACTS))

    def test_split_sizes_are_balanced_and_exact_text_disjoint(self) -> None:
        self.assertEqual(
            {split: len(rows) for split, rows in SPLIT_EXAMPLES.items()},
            {"train": 14_400, "validation": 3_600, "test": 6_000},
        )
        text_sets = [
            {row.text.casefold() for row in examples_for(split)}
            for split in ("train", "validation", "test")
        ]
        self.assertFalse(text_sets[0] & text_sets[1])
        self.assertFalse(text_sets[0] & text_sets[2])
        self.assertFalse(text_sets[1] & text_sets[2])
        for rows in SPLIT_EXAMPLES.values():
            self.assertEqual(Counter(row.communicative_act for row in rows),
                             {act: len(rows) // len(ACTS) for act in ACTS})

    def test_generation_is_reproducible_and_template_groups_are_split(self) -> None:
        self.assertEqual(build_dataset(), EXAMPLES)
        keys = {
            split: {
                row.subcategory
                for row in examples_for(split)
                if row.source.startswith("seeded-template:")
            }
            for split in ("train", "validation", "test")
        }
        self.assertFalse(keys["train"] & keys["validation"])
        self.assertFalse(keys["train"] & keys["test"])
        self.assertFalse(keys["validation"] & keys["test"])

    def test_phase1_data_does_not_leak_into_phase2_or_its_test_set(self) -> None:
        self.assertEqual(phase1_overlap(), (0, 0))
        audit = audit_data()
        self.assertEqual(audit["duplicate_rows"], 0)
        self.assertEqual(audit["train_validation_overlap"], 0)
        self.assertEqual(audit["train_test_overlap"], 0)
        self.assertEqual(audit["validation_test_overlap"], 0)
        self.assertEqual(audit["phase1_test_overlap"], 0)
        self.assertEqual(audit["test_rows_used_for_optimization"], 0)

    def test_one_thousand_assertion_question_pairs_are_held_out(self) -> None:
        test_rows = examples_for("test")
        groups: dict[str, list[ActExample]] = {}
        for row in test_rows:
            if row.pair_id is not None:
                groups.setdefault(row.pair_id, []).append(row)
        self.assertEqual(len(groups), 1_000)
        for rows in groups.values():
            self.assertEqual(len(rows), 2)
            self.assertEqual(
                {row.communicative_act for row in rows},
                {"ASSERTION", "QUESTION"},
            )

    def test_oov_cases_are_reserved_for_test_and_have_metadata(self) -> None:
        self.assertEqual(
            sum(row.contains_invented_words for row in examples_for("train")), 0
        )
        self.assertEqual(
            sum(row.contains_invented_words for row in examples_for("validation")), 0
        )
        oov = [
            row for row in examples_for("test")
            if row.contains_invented_words
        ]
        self.assertGreaterEqual(len(oov), 100)
        self.assertTrue(all("oov" in row.evaluation_groups for row in oov))
        self.assertTrue(all(row.domain == "invented" for row in oov))
        training_vocabulary = Vocabulary.from_texts(
            tuple(row.text for row in examples_for("train"))
        )
        self.assertTrue(
            all(
                row.contains_oov == bool(training_vocabulary.unknown_tokens(row.text))
                for row in EXAMPLES
            )
        )
        self.assertTrue(all(row.contains_oov for row in oov))
        tags = {
            tag for row in examples_for("test") for tag in row.evaluation_groups
        }
        self.assertTrue(
            {
                "known_vocabulary_new_structure",
                "unfamiliar_vocabulary_familiar_structure",
                "unfamiliar_vocabulary_unfamiliar_structure",
                "punctuation",
                "word_order",
                "contraction",
                "long_sentence",
                "short_sentence",
                "malformed",
                "indirect_question",
                "polite_command",
                "negative_command",
                "fact_like_question",
                "minimal_pair",
            }
            <= tags
        )
        self.assertGreaterEqual(
            sum(
                "unfamiliar_vocabulary_unfamiliar_structure"
                in row.evaluation_groups
                for row in examples_for("test")
            ),
            50,
        )
        self.assertGreaterEqual(
            len({row.domain for row in examples_for("train")}),
            5,
        )
        meta_assertions = [
            row for row in examples_for("train")
            if row.category == "meta_language_assertion"
        ]
        self.assertIn(
            ("The word 'bee' refers to an animal.", "ASSERTION"),
            {(row.text, row.communicative_act) for row in meta_assertions},
        )
        self.assertTrue(
            all(row.communicative_act == "ASSERTION" for row in meta_assertions)
        )


class Phase2ModelTests(unittest.TestCase):
    def test_sequence_model_is_small_and_has_four_outputs(self) -> None:
        model = ActSequenceClassifier(vocabulary_size=300)
        self.assertEqual(model.output.out_features, 4)
        self.assertGreater(count_act_parameters(model), 0)
        self.assertLess(count_act_parameters(model), 100_000)

    def test_model_training_uses_only_train_and_validation_rows(self) -> None:
        train_rows = tuple(
            _example(f"{act.lower()} example {index}", act, "train")
            for act in ACTS
            for index in range(4)
        )
        validation_rows = tuple(
            _example(f"{act.lower()} validation {index}", act, "validation")
            for act in ACTS
            for index in range(2)
        )
        result = train_act_classifier(
            train_rows,
            validation_rows,
            epochs=1,
            batch_size=8,
            seed=71,
            patience=1,
        )
        self.assertEqual(len(result.training_losses), 1)
        self.assertEqual(len(result.validation_losses), 1)
        self.assertGreater(result.elapsed_seconds, 0)

        forbidden_test_rows = (
            _example("hidden test row", "OTHER", "test"),
        )
        with self.assertRaisesRegex(ValueError, "test examples"):
            train_act_classifier(
                (*train_rows, *forbidden_test_rows),
                validation_rows,
                epochs=1,
            )

    def test_prediction_confidence_abstention_and_checkpoint_roundtrip(self) -> None:
        vocabulary = Vocabulary.from_texts(["The observatory is open."])
        model = ActSequenceClassifier(len(vocabulary.tokens))
        for parameter in model.parameters():
            torch.nn.init.zeros_(parameter)
        loaded = LoadedActModel(
            model, vocabulary, ACTS, CONFIDENCE_THRESHOLD, MARGIN_THRESHOLD
        )
        prediction = loaded.predict("Zorvax glorbulator")
        self.assertTrue(prediction.abstained)
        self.assertIsNone(prediction.communicative_act)
        self.assertAlmostEqual(prediction.confidence, 0.25)
        self.assertAlmostEqual(sum(p for _, p in prediction.probabilities), 1.0)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "act.pt"
            save_act_checkpoint(path, model, vocabulary, ACTS)
            reloaded = load_act_checkpoint(path)
            self.assertEqual(reloaded.labels, ACTS)
            self.assertEqual(
                reloaded.predict("Zorvax glorbulator").abstained,
                prediction.abstained,
            )

    def test_manual_prediction_formatter_is_noninteractive_and_shows_oov(self) -> None:
        vocabulary = Vocabulary.from_texts(["The observatory is open."])
        model = ActSequenceClassifier(len(vocabulary.tokens))
        loaded = LoadedActModel(model, vocabulary, ACTS, 0.0, 0.0)
        report = format_prediction("Zorvax repaired the flarn.", loaded)
        self.assertIn("PREDICTED ACT:", report)
        self.assertIn("CONFIDENCE:", report)
        self.assertIn("Zorvax", report)
        self.assertIn("flarn", report)

    def test_evaluation_metrics_keep_abstention_and_act_errors_visible(self) -> None:
        probability_rows = (
            ActPrediction("ASSERTION", 0.91, 0.70, False, (("ASSERTION", 0.91),)),
            ActPrediction("ASSERTION", 0.88, 0.60, False, (("ASSERTION", 0.88),)),
            ActPrediction(None, 0.42, 0.02, True, (("OTHER", 0.42),)),
            ActPrediction("COMMAND", 0.77, 0.40, False, (("COMMAND", 0.77),)),
        )
        examples = (
            _example("A fact.", "ASSERTION", "test", "pair-1"),
            _example("A question?", "QUESTION", "test", "pair-1"),
            _example("A fragment.", "OTHER", "test"),
            _example("Open it.", "COMMAND", "test"),
        )
        observations = tuple(
            ActObservation(example, prediction)
            for example, prediction in zip(examples, probability_rows, strict=True)
        )
        score = score_observations(observations)
        self.assertEqual(score["total"], 4)
        self.assertEqual(score["correct"], 2)
        self.assertEqual(score["abstentions"], 1)
        self.assertEqual(score["accepted"], 3)
        pair_summary = summarize_pairs(observations)
        self.assertEqual(pair_summary.pair_count, 1)
        self.assertEqual(pair_summary.question_to_assertion, 1)


if __name__ == "__main__":
    unittest.main()
